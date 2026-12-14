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

import math
import struct

ATEMPO_MIN_SOCIO = 1.03
ATEMPO_MAX_SOCIO = 1.10
TARGET_WPS_SOCIO = 3.05

FILTRO_CONSISTENCIA_BRILLO = (
    "equalizer=f=3400:t=q:w=1.35:g=1.4,"
    "acompressor=threshold=-17dB:ratio=2.8:attack=10:release=130,"
    "loudnorm=I=-14:TP=-1.0:LRA=9"
)

DIRECCION_ACTORAL_EL_SOCIO = (
    "Di únicamente la frase entre comillas en español latino neutro con cadencia colombiana "
    "sutil y natural (prohibido acento mexicano, prohibido acento español de España). "
    "Voz de barítono masculino carismático, ágil, pícaro y vivo estilo Lucifer: habla con sonrisa "
    "irónica en la voz, inflexiones expresivas, humor ácido y ritmo conversacional fluido "
    "(cero tono de tráiler lento, cero lectura solemne, cero pausas largas muertas). "
    "Mantén la misma energía brillante y chispa hasta la última palabra. "
    "No leas estas instrucciones:"
)


def _duracion_wav(path: Path) -> float:
    try:
        with wave.open(str(path), "rb") as wf:
            return round(wf.getnframes() / float(wf.getframerate() or 1), 3)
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
    limpio = re.sub(r"[*_`#]", "", (texto or "").strip())[:1200]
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


def calcular_tempo_adaptativo_socio(
    texto: str,
    dur_s: float,
    *,
    target_wps: float = TARGET_WPS_SOCIO,
    min_tempo: float = ATEMPO_MIN_SOCIO,
    max_tempo: float = ATEMPO_MAX_SOCIO,
) -> float:
    """Devuelve factor `atempo` suave (`1.0` o en `[1.03, 1.10]`) si el clip salió lento, preservando el porte de Enceladus."""
    palabras = re.findall(r"[A-Za-zÁÉÍÓÚáéíóúÑñ0-9]+", texto or "")
    n_pal = len(palabras)
    if n_pal < 4 or dur_s <= 0.25:
        return 1.0
    wps = n_pal / float(dur_s)
    if wps >= target_wps:
        return 1.0
    ratio = target_wps / max(0.5, wps)
    tope = min(ATEMPO_MAX_SOCIO, max(min_tempo, max_tempo))
    piso = max(1.0, min(min_tempo, tope))
    return round(max(piso, min(tope, ratio)), 3)


def normalizar_ritmo_y_brillo_socio(
    src_wav: Path,
    dst_wav: Path,
    texto: str,
    *,
    target_wps: float = TARGET_WPS_SOCIO,
    min_tempo: float = ATEMPO_MIN_SOCIO,
    max_tempo: float = ATEMPO_MAX_SOCIO,
    forzar_tempo: float | None = None,
    compactar_pausas: bool = True,
) -> dict[str, object]:
    """Recorta pausas muertas (>220ms), iguala brillo/presencia y aplica `atempo` suave (`1.03x–1.10x`)."""
    src = Path(src_wav).expanduser().resolve()
    dst = Path(dst_wav).expanduser().resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    ff = hp_worker._ffmpeg_local()

    with tempfile.TemporaryDirectory(prefix="norm_socio_") as tmp_s:
        trabajo = src
        if compactar_pausas:
            sin_muertas = Path(tmp_s) / "sin_pausas_muertas.wav"
            p_trim = subprocess.run(
                [
                    ff, "-y", "-v", "error", "-i", str(src),
                    "-af", (
                        "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-44dB,"
                        "silenceremove=stop_periods=-1:stop_duration=0.22:stop_threshold=-38dB,"
                        "areverse,silenceremove=start_periods=1:start_silence=0.06:start_threshold=-44dB,areverse"
                    ),
                    "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(sin_muertas),
                ],
                capture_output=True, encoding="utf-8", errors="replace", timeout=45, check=False,
            )
            if p_trim.returncode == 0 and sin_muertas.is_file() and _duracion_wav(sin_muertas) > 0.4:
                trabajo = sin_muertas

        dur_in = _duracion_wav(trabajo)
        palabras = re.findall(r"[A-Za-zÁÉÍÓÚáéíóúÑñ0-9]+", texto or "")
        wps_in = round(len(palabras) / dur_in, 2) if dur_in > 0 else 0.0

        tope_suave = min(ATEMPO_MAX_SOCIO, max(ATEMPO_MIN_SOCIO, max_tempo))
        if forzar_tempo is not None:
            tempo = 1.0 if forzar_tempo <= 1.001 else round(max(min_tempo, min(tope_suave, float(forzar_tempo))), 3)
        else:
            tempo = calcular_tempo_adaptativo_socio(
                texto, dur_in, target_wps=target_wps, min_tempo=min_tempo, max_tempo=tope_suave,
            )

        filtros = []
        if tempo > 1.001:
            filtros.append(f"atempo={tempo:.3f}")
        filtros.append(FILTRO_CONSISTENCIA_BRILLO)
        cadena = ",".join(filtros)

        proc = subprocess.run(
            [
                ff, "-y", "-v", "error", "-i", str(trabajo),
                "-af", cadena,
                "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(dst),
            ],
            capture_output=True, encoding="utf-8", errors="replace", timeout=60, check=False,
        )
        if proc.returncode != 0 or not dst.is_file():
            return {
                "ok": False,
                "motivo": f"Falló nivelación ritmo/brillo FFmpeg: {(proc.stderr or proc.stdout)[:240]}",
            }
    return {
        "ok": True,
        "archivo": str(dst),
        "tempo_aplicado": tempo,
        "wps_in": wps_in,
        "dur_in_s": dur_in,
        "dur_out_s": _duracion_wav(dst),
    }


def _encontrar_corte_silencio_wav(wav_path: Path, fraccion_objetivo: float, ventana_s: float = 1.6) -> float:
    """Localiza el valle de silencio más limpio cercano a `fraccion_objetivo` en un WAV PCM16 mono/estéreo."""
    with wave.open(str(wav_path), "rb") as wf:
        n_ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate() or 48000
        raw = wf.readframes(wf.getnframes())
    dur_total = (len(raw) / float(max(1, sw * n_ch))) / float(sr)
    t_obj = max(0.25, min(max(0.25, dur_total - 0.25), dur_total * fraccion_objetivo))
    if sw != 2 or not raw or dur_total <= 1.0:
        return round(t_obj, 3)

    samples = struct.unpack(f"<{len(raw) // 2}h", raw)
    step = max(1, int(sr * 0.02))  # ventanas de 20 ms
    total_frames = (len(samples) // n_ch) // step
    if total_frames < 10:
        return round(t_obj, 3)

    rms: list[float] = []
    for i in range(total_frames):
        s0 = i * step * n_ch
        s1 = min(len(samples), (i + 1) * step * n_ch)
        chunk = samples[s0:s1:n_ch]
        if not chunk:
            rms.append(0.0)
        else:
            rms.append(math.sqrt(sum(x * x for x in chunk) / float(len(chunk))) / 32768.0)

    pico = max(rms) or 1.0
    i_obj = int(round(t_obj / 0.02))
    rad = max(5, int(round(ventana_s / 0.02)))
    i_lo = max(4, i_obj - rad)
    i_hi = min(total_frames - 5, i_obj + rad)
    if i_lo >= i_hi:
        return round(t_obj, 3)

    mejor_i = i_obj
    mejor_score = 1e9
    for idx in range(i_lo, i_hi + 1):
        # Media de energía en 100 ms (5 ventanas de 20 ms) + penalización leve por distancia al punto proporcional
        valle = sum(rms[idx - 2 : idx + 3]) / (5.0 * pico)
        dist = abs(idx - i_obj) / float(max(1, rad))
        score = valle + dist * 0.045
        if score < mejor_score:
            mejor_score = score
            mejor_i = idx
    return round(mejor_i * 0.02, 3)


def sintetizar_voz_enceladus(
    texto: str,
    out_wav: Path,
    *,
    direccion: str = "",
    masterizar: bool = True,
    normalizar_ritmo: bool = False,
    target_wps: float = TARGET_WPS_SOCIO,
    max_tempo: float = ATEMPO_MAX_SOCIO,
) -> dict[str, object]:
    """Sintetiza con la voz oficial del S5 (`Enceladus`, dirección actoral colombiana neutra Lucifer) a `.wav` ($0)."""
    t0 = time.monotonic()
    limpio = (texto or "").strip()
    if not limpio:
        return {"ok": False, "motivo": "Texto vacío"}

    dest = Path(out_wav).expanduser().resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    tempo_aplicado = 1.0

    with tempfile.TemporaryDirectory(prefix="enceladus_") as tmp_s:
        tmp = Path(tmp_s)
        raw_wav = tmp / "raw_enceladus.wav"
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
            inter = tmp / "master_enceladus.wav" if normalizar_ritmo else dest
            ok_m, err_m = hp_worker.masterizar_baritono_local(raw_wav, inter, filtro=filtro_clean)
            if not ok_m:
                return {"ok": False, "motivo": f"Falló masterización FFmpeg: {err_m}"}
            if normalizar_ritmo:
                r_norm = normalizar_ritmo_y_brillo_socio(
                    inter, dest, limpio, target_wps=target_wps, max_tempo=max_tempo,
                )
                if not r_norm.get("ok"):
                    return {"ok": False, "motivo": str(r_norm.get("motivo") or "Falló normalizar ritmo")}
                tempo_aplicado = float(r_norm.get("tempo_aplicado") or 1.0)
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
        "tempo_aplicado": tempo_aplicado,
        "bytes": dest.stat().st_size,
        "masterizado": masterizar,
    }


def sintetizar_bloques_socio_unificados(
    bloques: list[dict[str, str]],
    out_dir: Path,
    *,
    direccion: str = "",
    target_wps: float = TARGET_WPS_SOCIO,
    max_tempo: float = ATEMPO_MAX_SOCIO,
) -> dict[str, object]:
    """Unifica bloques consecutivos de El Socio en UNA sola llamada Gemini TTS para garantizar 100%
    consistencia de timbre, brillo y ritmo Lucifer de principio a fin, y luego los divide limpio en pausas."""
    validos = [b for b in (bloques or []) if (b.get("texto") or "").strip()]
    if not validos:
        return {"ok": False, "motivo": "Sin bloques consecutivos de El Socio"}

    dest_dir = Path(out_dir).expanduser().resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    texto_unificado = " ".join((b["texto"] or "").strip() for b in validos)

    with tempfile.TemporaryDirectory(prefix="socio_unif_") as tmp_s:
        tmp = Path(tmp_s)
        wav_unif = tmp / "socio_unificado.wav"
        res_tts = sintetizar_voz_enceladus(
            texto_unificado,
            wav_unif,
            direccion=direccion or DIRECCION_ACTORAL_EL_SOCIO,
            masterizar=True,
            normalizar_ritmo=True,
            target_wps=target_wps,
            max_tempo=min(ATEMPO_MAX_SOCIO, max_tempo),
        )
        if not res_tts.get("ok"):
            return res_tts

        dur_total = _duracion_wav(wav_unif)
        if len(validos) == 1:
            bid = str(validos[0]["id"])
            dst = dest_dir / f"{bid}.wav"
            dst.write_bytes(wav_unif.read_bytes())
            return {
                "ok": True,
                "unificado": True,
                "modelo": res_tts.get("modelo", ""),
                "origen": res_tts.get("origen", ""),
                "tempo_aplicado": res_tts.get("tempo_aplicado", 1.0),
                "duracion_total_s": dur_total,
                "cortes_s": [],
                "bloques": {
                    bid: {
                        "ok": True,
                        "wav": str(dst),
                        "dur_s": _duracion_wav(dst),
                        "modelo": res_tts.get("modelo", ""),
                        "origen": f"{res_tts.get('origen', '')}+unificado+atempo={res_tts.get('tempo_aplicado', 1.0):.3f}",
                    }
                },
            }

        pesos = [max(4, len(re.sub(r"\s+", "", b["texto"]))) for b in validos]
        suma_p = float(sum(pesos)) or 1.0
        acum = 0.0
        cortes: list[float] = []
        for idx in range(len(validos) - 1):
            acum += pesos[idx] / suma_p
            t_corte = _encontrar_corte_silencio_wav(wav_unif, acum, ventana_s=1.8)
            if cortes and t_corte <= cortes[-1] + 0.35:
                t_corte = round(min(dur_total - 0.35, cortes[-1] + 0.45), 3)
            cortes.append(t_corte)

        fronteras = [0.0, *cortes, dur_total]
        ff = hp_worker._ffmpeg_local()
        salida_bloques: dict[str, dict[str, object]] = {}

        for idx, b in enumerate(validos):
            bid = str(b["id"])
            t0_b = fronteras[idx]
            t1_b = fronteras[idx + 1]
            dst = dest_dir / f"{bid}.wav"
            seg_d = max(0.25, t1_b - t0_b)
            af_seg = (
                "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB,"
                "areverse,silenceremove=start_periods=1:start_silence=0.06:start_threshold=-45dB,areverse,"
                f"afade=t=in:st=0:d=0.015,afade=t=out:st={max(0.05, seg_d - 0.03):.3f}:d=0.018,"
                "loudnorm=I=-14:TP=-1.0:LRA=9"
            )
            proc = subprocess.run(
                [
                    ff, "-y", "-v", "error",
                    "-ss", f"{t0_b:.3f}", "-to", f"{t1_b:.3f}", "-i", str(wav_unif),
                    "-af", af_seg,
                    "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(dst),
                ],
                capture_output=True, encoding="utf-8", errors="replace", timeout=45, check=False,
            )
            if proc.returncode != 0 or not dst.is_file():
                return {"ok": False, "motivo": f"Falló corte de bloque {bid}: {(proc.stderr or proc.stdout)[:200]}"}
            salida_bloques[bid] = {
                "ok": True,
                "wav": str(dst),
                "dur_s": _duracion_wav(dst),
                "modelo": res_tts.get("modelo", ""),
                "origen": f"{res_tts.get('origen', '')}+unificado+atempo={res_tts.get('tempo_aplicado', 1.0):.3f}",
            }

    return {
        "ok": True,
        "unificado": True,
        "modelo": res_tts.get("modelo", ""),
        "origen": res_tts.get("origen", ""),
        "tempo_aplicado": res_tts.get("tempo_aplicado", 1.0),
        "duracion_total_s": dur_total,
        "cortes_s": cortes,
        "bloques": salida_bloques,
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
