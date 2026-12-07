#!/usr/bin/env python3
"""Síntesis oficial de El Socio (`Enceladus` vía Gemini Native Audio TTS con dirección actoral) a `.wav` ($0).

Flujo automático:
  1. Prioriza `gemini-2.5-flash-preview-tts` porque obedece dirección actoral y acento sin leer
     las instrucciones en voz alta: **español latino neutro con cadencia colombiana sutil
     (prohibido acento mexicano ni español de España), barítono tranquilo, elegante, irónico,
     ligeramente fastidiado y sobrado estilo Lucifer, con pausas naturales**.
  2. Si el Mac tiene `GEMINI_TTS_API_KEY` en `.env`, llama directo a Gemini TTS; si la clave
     vive solo en el Galaxy S5 (`192.168.1.63:8022`), ejecuta la petición desde el S5 por SSH
     sin exponer jamás la clave y trae el `.wav` limpio (PCM 24 kHz) al Mac.
  3. Masteriza con `FILTRO_BARITONO_NOCTURNO` (-14 LUFS, 48 kHz, sin acelerar) y recorta
     silencios muertos de borde.

Para voces telefónicas de clientes conserva `es-CO-SalomeNeural` + `FILTRO_TELEFONO_CLIENTE`.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
import wave
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import hp_worker  # noqa: E402
import voz_nativa_s5  # noqa: E402

S5_KEY = PROJECT_ROOT / "tools" / "s5" / "id_ed25519_s5"
S5_IP = os.environ.get("S5_IP", "192.168.1.63")
S5_PORT = os.environ.get("S5_SSH_PORT", "8022")
S5_USER = os.environ.get("S5_SSH_USER", "u0_a149")
S5_ROOT = os.environ.get("S5_PROJECT_ROOT", "/data/data/com.termux/files/home/el_socio")

VOZ_OFICIAL_EL_SOCIO = "Enceladus"
MODELO_ACTORAL_PRIMARIO = "gemini-2.5-flash-preview-tts"
MODELOS_ACTORALES = ("gemini-2.5-flash-preview-tts", "gemini-3.1-flash-tts-preview")
MODELOS_RESPALDO_SIN_PROMPT = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts")

DIRECCION_ACTORAL_EL_SOCIO = (
    "Di únicamente la frase entre comillas en español latino neutro con cadencia colombiana "
    "sutil y natural (prohibido acento mexicano, prohibido acento español de España). "
    "Voz de barítono masculino carismático, ágil, pícaro y vivo estilo Lucifer: habla con sonrisa "
    "irónica en la voz, inflexiones expresivas, humor ácido y ritmo conversacional fluido "
    "(cero tono de tráiler lento, cero lectura solemne, cero pausas largas muertas). "
    "No leas estas instrucciones:"
)


def _duracion_wav(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            return round(wf.getnframes() / float(wf.getframerate() or 1), 2)
    except Exception:
        return 0.0


def _construir_prompt_actoral(texto: str, direccion: str = "") -> str:
    limpio = re.sub(r"[*_`#]", "", (texto or "").strip())
    dir_txt = (direccion or DIRECCION_ACTORAL_EL_SOCIO).strip()
    return f'{dir_txt}\n\n"{limpio}"'


def _llamar_gemini_tts_local(
    texto: str, api_key: str, *, voz: str = VOZ_OFICIAL_EL_SOCIO, direccion: str = "",
) -> tuple[bytes, str]:
    """Llama a Gemini Native Audio TTS priorizando `gemini-2.5-flash-preview-tts` con dirección actoral."""
    limpio = re.sub(r"[*_`#]", "", (texto or "").strip())[:320]
    if not limpio or not api_key:
        return b"", ""

    prompt_dir = _construir_prompt_actoral(limpio, direccion)
    intentos: list[tuple[str, str]] = [(m_act, prompt_dir) for m_act in MODELOS_ACTORALES]
    for m_fb in MODELOS_RESPALDO_SIN_PROMPT:
        intentos.append((m_fb, limpio))

    for model, txt_envio in intentos:
        payload = json.dumps({
            "contents": [{"parts": [{"text": txt_envio}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": voz}
                    }
                },
            },
        }).encode("utf-8")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=payload, method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8"))
            b64_pcm = data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
            wav_bytes = voz_nativa_s5._pcm24k_a_wav_bytes(base64.b64decode(b64_pcm))
            if wav_bytes and wav_bytes[:4] == b"RIFF":
                return wav_bytes, model
        except Exception:
            continue
    return b"", ""


def _sintetizar_en_s5_ssh(
    texto: str, raw_out: Path, *, direccion: str = "", timeout_s: int = 95,
) -> tuple[bool, str, str, str]:
    """Ejecuta Gemini TTS actoral (`Enceladus` + dirección actoral) desde el Galaxy S5 sin exponer claves."""
    if not S5_KEY.is_file():
        return False, "", "", f"Falta llave SSH del S5: {S5_KEY}"

    job_id = f"tts_{uuid.uuid4().hex[:8]}"
    remote_wav = f"{S5_ROOT}/data/.{job_id}.wav"
    texto_b64 = base64.b64encode(texto.encode("utf-8")).decode("ascii")
    prompt_b64 = base64.b64encode(_construir_prompt_actoral(texto, direccion).encode("utf-8")).decode("ascii")

    py_script = f"""import base64, json, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, {S5_ROOT!r} + "/scripts")
import voz_nativa_s5

api_key = voz_nativa_s5._leer_env_var("GEMINI_TTS_API_KEY")
assert api_key, "Sin GEMINI_TTS_API_KEY en S5"
voz = voz_nativa_s5._leer_env_var("LUI_GEMINI_VOICE", "Enceladus")
txt_raw = base64.b64decode({texto_b64!r}).decode("utf-8")
txt_dir = base64.b64decode({prompt_b64!r}).decode("utf-8")
intentos = [
    ({MODELO_ACTORAL_PRIMARIO!r}, txt_dir, 28),
    ("gemini-3.1-flash-tts-preview", txt_dir, 32),
    ("gemini-3.8-flash-tts", txt_raw, 20),
    ("gemini-3.8-flash-lite-tts", txt_raw, 20),
]
wav, modelo_ok = b"", ""
for m, t_send, t_out in intentos:
    try:
        pl = json.dumps({{
            "contents": [{{"parts": [{{"text": t_send}}]}}],
            "generationConfig": {{
                "responseModalities": ["AUDIO"],
                "speechConfig": {{"voiceConfig": {{"prebuiltVoiceConfig": {{"voiceName": voz}}}}}},
            }},
        }}).encode("utf-8")
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{{m}}:generateContent?key={{api_key}}",
            data=pl, method="POST", headers={{"Content-Type": "application/json"}},
        )
        with urllib.request.urlopen(req, timeout=t_out) as r:
            d = json.loads(r.read().decode("utf-8"))
        pcm = base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        wav = voz_nativa_s5._pcm24k_a_wav_bytes(pcm)
        if wav and wav[:4] == b"RIFF":
            modelo_ok = m
            break
    except Exception as exc:
        print("TRY_ERR", m, str(exc)[:100], flush=True)
assert wav and wav[:4] == b"RIFF", "Gemini TTS fallo en S5"
Path({remote_wav!r}).write_bytes(wav)
print("S5_TTS_OK|" + voz + "|" + modelo_ok + "|" + str(len(wav)))
"""
    ssh_cmd = [
        "ssh", "-i", str(S5_KEY), "-p", S5_PORT,
        "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=4",
        f"{S5_USER}@{S5_IP}",
        "python3 -",
    ]
    proc = subprocess.run(
        ssh_cmd, input=py_script, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout_s, check=False,
    )
    if proc.returncode != 0 or "S5_TTS_OK|" not in (proc.stdout or ""):
        return False, "", "", (proc.stderr or proc.stdout or f"ssh rc={proc.returncode}").strip()[:300]

    voz_usada, modelo_usado = VOZ_OFICIAL_EL_SOCIO, MODELO_ACTORAL_PRIMARIO
    for ln in (proc.stdout or "").splitlines():
        if ln.startswith("S5_TTS_OK|"):
            partes = ln.split("|")
            if len(partes) >= 3:
                voz_usada = partes[1].strip() or voz_usada
                modelo_usado = partes[2].strip() or modelo_usado

    scp_cmd = [
        "scp", "-q", "-i", str(S5_KEY), "-P", S5_PORT,
        "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
        f"{S5_USER}@{S5_IP}:{remote_wav}", str(raw_out),
    ]
    dl = subprocess.run(scp_cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=25, check=False)
    subprocess.run(
        ["ssh", "-i", str(S5_KEY), "-p", S5_PORT,
         "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=3",
         f"{S5_USER}@{S5_IP}", f"rm -f '{remote_wav}'"],
        capture_output=True, timeout=10, check=False,
    )
    if dl.returncode != 0 or not raw_out.is_file():
        return False, voz_usada, modelo_usado, f"Error scp trayendo WAV del S5: {(dl.stderr or dl.stdout)[:200]}"
    return True, voz_usada, modelo_usado, ""


def sintetizar_voz_enceladus(
    texto: str,
    out_wav: Path,
    *,
    direccion: str = "",
    masterizar: bool = True,
) -> dict[str, object]:
    """Sintetiza con la voz oficial del S5 (`Enceladus`, dirección actoral colombiana neutra Lucifer) a `.wav` ($0)."""
    t0 = time.monotonic()
    limpio = (texto or "").strip()
    if not limpio:
        return {"ok": False, "motivo": "Texto vacío"}

    dest = Path(out_wav).expanduser().resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="enceladus_") as tmp_s:
        raw_wav = Path(tmp_s) / "raw_enceladus.wav"
        origen = ""
        modelo_usado = ""
        voz_usada = voz_nativa_s5._leer_env_var("LUI_GEMINI_VOICE", VOZ_OFICIAL_EL_SOCIO)

        api_key_local = voz_nativa_s5._leer_env_var("GEMINI_TTS_API_KEY")
        if api_key_local:
            wav_bytes, modelo_local = _llamar_gemini_tts_local(limpio, api_key_local, voz=voz_usada, direccion=direccion)
            if wav_bytes:
                raw_wav.write_bytes(wav_bytes)
                origen = "gemini_tts_directo_mac"
                modelo_usado = modelo_local

        if not origen:
            ok_s5, voz_s5, modelo_s5, err_s5 = _sintetizar_en_s5_ssh(limpio, raw_wav, direccion=direccion)
            if not ok_s5:
                return {"ok": False, "motivo": f"No se pudo sintetizar Enceladus ni local ni vía S5: {err_s5}"}
            voz_usada = voz_s5
            modelo_usado = modelo_s5
            origen = "gemini_tts_via_s5"

        if masterizar:
            filtro_clean = (
                "silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB,"
                "areverse,silenceremove=start_periods=1:start_silence=0.10:start_threshold=-45dB,areverse,"
                + hp_worker.FILTRO_BARITONO_NOCTURNO
            )
            ok_m, err_m = hp_worker.masterizar_baritono_local(raw_wav, dest, filtro=filtro_clean)
            if not ok_m:
                return {"ok": False, "motivo": f"Falló masterización FFmpeg: {err_m}"}
        else:
            dest.write_bytes(raw_wav.read_bytes())

    return {
        "ok": True,
        "motor": "gemini_native_audio_tts",
        "modelo": modelo_usado,
        "origen": origen,
        "voz": voz_usada,
        "archivo": str(dest),
        "duracion_audio_s": _duracion_wav(dest),
        "duracion_gen_s": round(time.monotonic() - t0, 2),
        "bytes": dest.stat().st_size,
        "masterizado": masterizar,
    }


def sintetizar_voz_cliente_telefono(texto: str, out_wav: Path) -> dict[str, object]:
    """Sintetiza voz femenina de cliente por teléfono (`es-CO-SalomeNeural` + bandpass `300–3200Hz`)."""
    return hp_worker.sintetizar_edge_fallback(
        texto,
        out_wav,
        voz="es-CO-SalomeNeural",
        rate="+4%",
        pitch="+0Hz",
        filtro=hp_worker.FILTRO_TELEFONO_CLIENTE,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Sintetizador oficial de El Socio (Gemini Enceladus con dirección actoral) y clientes telefónicos.")
    ap.add_argument("texto", help="Frase a locutar.")
    ap.add_argument("--out", required=True, help="Archivo destino .wav/.m4a.")
    ap.add_argument("--direccion", default="", help="Dirección actoral personalizada (opcional).")
    ap.add_argument("--cliente", action="store_true", help="Usa es-CO-SalomeNeural con filtro telefónico 300–3200Hz.")
    ap.add_argument("--sin-master", action="store_true", help="Devuelve el WAV 24kHz crudo sin EQ barítono.")
    args = ap.parse_args()

    if args.cliente:
        res = sintetizar_voz_cliente_telefono(args.texto, Path(args.out))
    else:
        res = sintetizar_voz_enceladus(args.texto, Path(args.out), direccion=args.direccion, masterizar=not args.sin_master)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
