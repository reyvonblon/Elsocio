#!/usr/bin/env python3
"""Síntesis limpia de la voz oficial del Galaxy S5 (`Enceladus` vía Gemini Native Audio TTS) a `.wav` ($0).

Flujo automático:
  1. Si el Mac tiene `GEMINI_TTS_API_KEY` en `.env`, llama directo a la API REST de Gemini Native Audio TTS
     (pool: `gemini-3.1-flash-tts-preview`, `gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts`,
     `gemini-2.5-flash-preview-tts`) con la voz `Enceladus` (o `LUI_GEMINI_VOICE`) -> PCM 24kHz -> WAV.
  2. Si la clave solo vive en el Galaxy S5 (`192.168.1.63:8022`), ejecuta `voz_nativa_s5._tts_gemini_wav_bytes`
     en el S5 por SSH (sin exponer jamás la clave) y descarga el `.wav` limpio al Mac.
  3. Opcionalmente aplica la cadena `FILTRO_BARITONO_NOCTURNO` (-14 LUFS) de `hp_worker.py`.

Para voces telefónicas de clientes conserva `es-CO-SalomeNeural` + `FILTRO_TELEFONO_CLIENTE`.
Prohibido usar `it-IT-GiuseppeMultilingualNeural` o voces robóticas.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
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


def _duracion_wav(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            return round(wf.getnframes() / float(wf.getframerate() or 1), 2)
    except Exception:
        return 0.0


def _sintetizar_en_s5_ssh(texto: str, raw_out: Path, *, timeout_s: int = 30) -> tuple[bool, str, str]:
    """Ejecuta `voz_nativa_s5._tts_gemini_wav_bytes` en el Galaxy S5 por SSH y trae el WAV sin exponer claves."""
    if not S5_KEY.is_file():
        return False, "", f"Falta llave SSH del S5: {S5_KEY}"

    job_id = f"tts_{uuid.uuid4().hex[:8]}"
    remote_wav = f"{S5_ROOT}/data/.{job_id}.wav"
    texto_b64 = base64.b64encode(texto.encode("utf-8")).decode("ascii")

    py_cmd = (
        f"import base64, sys; from pathlib import Path; "
        f"sys.path.insert(0, '{S5_ROOT}/scripts'); "
        f"import voz_nativa_s5; "
        f"txt = base64.b64decode('{texto_b64}').decode('utf-8'); "
        f"voz = voz_nativa_s5._leer_env_var('LUI_GEMINI_VOICE', 'Enceladus'); "
        f"wav = voz_nativa_s5._tts_gemini_wav_bytes(txt); "
        f"assert wav and wav[:4] == b'RIFF', 'Gemini TTS devolvio vacio en S5'; "
        f"Path('{remote_wav}').write_bytes(wav); "
        f"print('S5_TTS_OK|' + voz + '|' + str(len(wav)))"
    )
    ssh_cmd = [
        "ssh", "-i", str(S5_KEY), "-p", S5_PORT,
        "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=4",
        f"{S5_USER}@{S5_IP}",
        f'python3 -c "{py_cmd}"',
    ]
    proc = subprocess.run(ssh_cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout_s, check=False)
    if proc.returncode != 0 or "S5_TTS_OK|" not in (proc.stdout or ""):
        return False, "", (proc.stderr or proc.stdout or f"ssh rc={proc.returncode}").strip()[:280]

    voz_usada = "Enceladus"
    for ln in (proc.stdout or "").splitlines():
        if ln.startswith("S5_TTS_OK|"):
            partes = ln.split("|")
            if len(partes) >= 2 and partes[1].strip():
                voz_usada = partes[1].strip()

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
        return False, voz_usada, f"Error scp trayendo WAV del S5: {(dl.stderr or dl.stdout)[:200]}"
    return True, voz_usada, ""


def sintetizar_voz_enceladus(
    texto: str,
    out_wav: Path,
    *,
    masterizar: bool = True,
) -> dict[str, object]:
    """Sintetiza con la voz oficial del S5 (`Enceladus`, Gemini Native Audio TTS) directo a `.wav` ($0)."""
    t0 = time.monotonic()
    limpio = (texto or "").strip()
    if not limpio:
        return {"ok": False, "motivo": "Texto vacío"}

    dest = Path(out_wav).expanduser().resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="enceladus_") as tmp_s:
        raw_wav = Path(tmp_s) / "raw_enceladus.wav"
        origen = ""
        voz_usada = voz_nativa_s5._leer_env_var("LUI_GEMINI_VOICE", "Enceladus")

        # 1) Intento directo en Mac si GEMINI_TTS_API_KEY está en el .env local
        if voz_nativa_s5._leer_env_var("GEMINI_TTS_API_KEY"):
            wav_bytes = voz_nativa_s5._tts_gemini_wav_bytes(limpio)
            if wav_bytes and wav_bytes[:4] == b"RIFF":
                raw_wav.write_bytes(wav_bytes)
                origen = "gemini_tts_directo_mac"

        # 2) Delegación limpia al Galaxy S5 por SSH (donde vive la clave en producción)
        if not origen:
            ok_s5, voz_s5, err_s5 = _sintetizar_en_s5_ssh(limpio, raw_wav)
            if not ok_s5:
                return {"ok": False, "motivo": f"No se pudo sintetizar Enceladus ni local ni vía S5: {err_s5}"}
            voz_usada = voz_s5
            origen = "gemini_tts_via_s5"

        if masterizar:
            ok_m, err_m = hp_worker.masterizar_baritono_local(raw_wav, dest)
            if not ok_m:
                return {"ok": False, "motivo": f"Falló masterización FFmpeg: {err_m}"}
        else:
            dest.write_bytes(raw_wav.read_bytes())

    return {
        "ok": True,
        "motor": "gemini_native_audio_tts",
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
    ap = argparse.ArgumentParser(description="Sintetizador oficial de la voz del S5 (Gemini Enceladus) y clientes telefónicos.")
    ap.add_argument("texto", help="Frase a locutar.")
    ap.add_argument("--out", required=True, help="Archivo destino .wav/.m4a.")
    ap.add_argument("--cliente", action="store_true", help="Usa es-CO-SalomeNeural con filtro telefónico 300–3200Hz.")
    ap.add_argument("--sin-master", action="store_true", help="Devuelve el WAV 24kHz crudo de Enceladus sin EQ barítono.")
    args = ap.parse_args()

    if args.cliente:
        res = sintetizar_voz_cliente_telefono(args.texto, Path(args.out))
    else:
        res = sintetizar_voz_enceladus(args.texto, Path(args.out), masterizar=not args.sin_master)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
