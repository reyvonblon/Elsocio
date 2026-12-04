#!/usr/bin/env python3
"""Motor de Voz e Inteligencia Conversacional 100% Nativo en el Galaxy S5.

Velocidad y naturalidad nivel Jarvis / Alfred:
  - Transcripción directa en RAM (`SpeechRecognition` es-CO con WAV normalizado en memoria).
  - Inteligencia conversacional en ~1.0s con **`gemini-3.5-flash-lite`** y memoria de los últimos
    8 turnos (habla fluido como una persona real, SIN tocar jamás `ANTHROPIC_API_KEY`).
  - Voz cinematográfica **`Enceladus`** con **`gemini-3.8-flash-lite-tts`** (respaldo `2.5-flash-preview-tts`
    y `edge-tts`) + caché en disco (`data/tts_cache/`) para respuestas instantáneas en 0.01s.
  - Comandos de oficina y estado de El Socio en 0.01s (0 tokens).
  - Comandos específicos del Mac (música, volumen, reposo, apps) delegados al Mac en 0.2s.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import time
import unicodedata
import urllib.request
import wave
from pathlib import Path

import alertas_lui
import lui_asistente
import oficina_estado

try:
    import edge_tts
except Exception:
    edge_tts = None  # type: ignore[assignment]

try:
    import speech_recognition as sr
except Exception:
    sr = None  # type: ignore[assignment]

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
TTS_CACHE_DIR = PROJECT_ROOT / "data" / "tts_cache"
PUENTE_MAC_URL = os.environ.get("PUENTE_MAC_URL", "http://192.168.1.44:8799").rstrip("/")
FALLBACK_VOICE = os.environ.get("LUI_FALLBACK_VOICE", "es-MX-JorgeNeural")

WAKE_PATTERNS = [
    r"\b(?:oye|hey|ey|ei|hola|que mas|dime|escucha|epa)\s+(?:lu(?:i|is|ie|y|igi)?|loui(?:s)?|el\s+socio|socio)\b",
    r"\b(?:lu(?:i|is|ie|y|igi)|loui(?:s)?)\b",
    r"\bel\s+socio\b",
    r"\bsocio\b",
]

# Memoria conversacional en RAM (últimos 8 turnos, se reinicia tras 4 min de silencio)
_HISTORIAL: list[dict] = []
_ULTIMO_TURNO_TS = 0.0


def _leer_env_var(nombre: str, default: str = "") -> str:
    val = os.environ.get(nombre)
    if val:
        return val.strip()
    if ENV_FILE.is_file():
        try:
            for linea in ENV_FILE.read_text(encoding="utf-8").splitlines():
                s = linea.strip()
                if s.startswith(f"{nombre}="):
                    return s.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
    return default


def _normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFD", (texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip()


def extraer_orden_wake(texto_raw: str, *, forzar: bool = False) -> tuple[bool, str]:
    norm = _normalizar(texto_raw)
    if not norm:
        return False, ""
    if forzar:
        for pat in WAKE_PATTERNS:
            m = re.search(pat, norm)
            if m:
                resto = norm[m.end():].strip(" ,.:;!?¿¡-")
                return True, resto or texto_raw.strip()
        return True, texto_raw.strip()
    for pat in WAKE_PATTERNS:
        m = re.search(pat, norm)
        if m:
            resto = norm[m.end():].strip(" ,.:;!?¿¡-")
            return True, resto
    return False, ""


def _pcm24k_a_wav_bytes(pcm: bytes) -> bytes:
    """Empaqueta PCM 24kHz en WAV recortando cualquier estática final + fade-in/out y cola de silencio."""
    import math as _m
    import struct as _st

    n = len(pcm) // 2
    if n > 0:
        samples = list(_st.unpack(f"<{n}h", pcm[: n * 2]))
        win = 1800
        if n > win * 12:
            tail_start = max(0, n - win * 10)
            blocks = []
            for pos in range(tail_start, n - win + 1, win):
                chunk = samples[pos : pos + win]
                r = _m.sqrt(sum(x * x for x in chunk) / win)
                blocks.append((pos, r))
            for idx in range(len(blocks) - 2, 0, -1):
                if blocks[idx][1] < 90 and max(b[1] for b in blocks[idx + 1 :]) > 900:
                    cut = blocks[idx][0]
                    samples = samples[:cut]
                    n = len(samples)
                    break

        fade_in = min(600, n // 8)
        fade_out = min(1200, n // 4)
        for i in range(fade_in):
            samples[i] = int(samples[i] * (i / max(1, fade_in)))
        for i in range(fade_out):
            idx = n - 1 - i
            samples[idx] = int(samples[idx] * (i / max(1, fade_out)))
        pcm_suave = (b"\x00\x00" * 1440) + _st.pack(f"<{n}h", *samples) + (b"\x00\x00" * 8400)
    else:
        pcm_suave = pcm

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(pcm_suave)
    return buf.getvalue()


_TTS_MODELS_POOL = [
    ("gemini-3.1-flash-tts-preview", False),
    ("gemini-3.8-flash-tts", False),
    ("gemini-3.8-flash-lite-tts", False),
    ("gemini-2.5-flash-preview-tts", True),
]
_TTS_RR_IDX = 0


def _tts_gemini_wav_bytes(texto: str) -> bytes:
    global _TTS_RR_IDX
    api_key = _leer_env_var("GEMINI_TTS_API_KEY")
    if not api_key:
        return b""
    voz = _leer_env_var("LUI_GEMINI_VOICE", "Enceladus")
    limpio = re.sub(r"[*_`#]", "", (texto or "").strip())[:280]
    if not limpio:
        return b""

    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_key = hashlib.md5(f"v5|{voz}|{limpio}".encode("utf-8")).hexdigest()[:16]
    cache_file = TTS_CACHE_DIR / f"{cache_key}.wav"
    if cache_file.is_file() and cache_file.stat().st_size > 2000:
        return cache_file.read_bytes()

    start_idx = _TTS_RR_IDX % len(_TTS_MODELS_POOL)
    _TTS_RR_IDX += 1
    orden = [_TTS_MODELS_POOL[(start_idx + i) % len(_TTS_MODELS_POOL)] for i in range(len(_TTS_MODELS_POOL))]

    for model, usa_instruccion in orden:
        txt_envio = (
            f"Di esto en español natural a ritmo ágil de conversación: {limpio}"
            if usa_instruccion
            else limpio
        )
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
            with urllib.request.urlopen(req, timeout=16) as r:
                data = json.loads(r.read().decode("utf-8"))
            b64_pcm = data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
            wav_bytes = _pcm24k_a_wav_bytes(base64.b64decode(b64_pcm))
            try:
                archivos = sorted(TTS_CACHE_DIR.glob("*.wav"), key=lambda f: f.stat().st_mtime)
                for viejo in archivos[:-49]:
                    viejo.unlink(missing_ok=True)
                cache_file.write_bytes(wav_bytes)
            except Exception:
                pass
            return wav_bytes
        except Exception as exc:
            print(f"[Gemini TTS {model} error] {exc}", flush=True)
    return b""


async def _tts_edge_bytes_async(texto: str) -> bytes:
    if edge_tts is None:
        return b""
    limpio = re.sub(r"[*_`#]", "", (texto or "").strip())[:420]
    if not limpio:
        return b""
    comm = edge_tts.Communicate(limpio, voice=FALLBACK_VOICE, rate="+4%", pitch="+0Hz")
    chunks: list[bytes] = []
    async for chunk in comm.stream():
        if chunk.get("type") == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def sintetizar_voz_bytes(texto: str) -> bytes:
    wav = _tts_gemini_wav_bytes(texto)
    if wav:
        return wav
    if edge_tts is not None:
        try:
            raw = asyncio.run(_tts_edge_bytes_async(texto))
            if raw:
                return raw
        except Exception as exc:
            print(f"[S5 Edge TTS error] {exc}", flush=True)
    return b""


def sintetizar_voz_b64(texto: str) -> str:
    raw = sintetizar_voz_bytes(texto)
    return base64.b64encode(raw).decode("ascii") if raw else ""


def _asegurar_wav_16k(audio_bytes: bytes) -> bytes:
    if len(audio_bytes) >= 4 and audio_bytes[:4] == b"RIFF":
        return audio_bytes
    with tempfile.TemporaryDirectory(prefix="lui_stt_") as tmp:
        in_p = Path(tmp) / "in.bin"
        out_p = Path(tmp) / "out.wav"
        in_p.write_bytes(audio_bytes)
        res = subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(in_p), "-ac", "1", "-ar", "16000", str(out_p)],
            capture_output=True,
            timeout=12,
            check=False,
        )
        if res.returncode == 0 and out_p.is_file() and out_p.stat().st_size > 100:
            return out_p.read_bytes()
    return audio_bytes


def transcribir_wav_con_estado(audio_bytes: bytes) -> tuple[str, str]:
    """Transcribe WAV/WebM/MP4 en RAM con 1 reintento si la red tarda. Devuelve (texto, estado)."""
    if not audio_bytes or len(audio_bytes) < 500 or sr is None:
        return "", "silencio"

    wav_bytes = _asegurar_wav_16k(audio_bytes)
    for intento in range(2):
        try:
            rec = sr.Recognizer()
            rec.operation_timeout = 8
            with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
                audio = rec.record(source)
            txt = rec.recognize_google(audio, language="es-CO").strip()
            return txt, "ok"
        except sr.UnknownValueError:
            return "", "silencio"
        except Exception as exc:
            print(f"[S5 STT error intento {intento + 1}] {exc}", flush=True)
            if intento == 0:
                time.sleep(0.25)
    return "", "timeout_red"


def transcribir_wav(audio_bytes: bytes) -> str:
    txt, _ = transcribir_wav_con_estado(audio_bytes)
    return txt


def _es_comando_del_mac(norm: str) -> bool:
    tiene_pc = any(t in norm for t in ("mac", "computador", "computadora", "pc", "equipo", "portatil", "pantalla"))
    if tiene_pc and any(v in norm for v in ("reinici", "apag", "bloque", "duerm", "dormir", "reposo", "silenci")):
        return True
    if any(k in norm for k in ("cancion ", "musica de ", "tema de ", "ponme ", "pon una cancion", "pon algo de ", "reproduce ")):
        return True
    claves_mac = (
        "pausa la musica", "para la musica", "deten la musica", "quita la musica",
        "pausame la musica", "parame la musica", "pon musica", "pon la musica",
        "sigue la musica", "siguiente cancion", "cambia la cancion", "pasa la cancion",
        "siguiente tema", "cancion anterior", "devuelve la cancion", "tema anterior",
        "sube el volumen", "subele el volumen", "baja el volumen", "bajale el volumen",
        "quita el silencio", "desmutea",
        "abre capcut", "abreme capcut", "abre chrome",
        "abre safari", "abre finder", "abre notas", "abre spotify", "abre terminal",
    )
    return any(k in norm for k in claves_mac)


def _delegar_al_mac(texto_usuario: str) -> dict | None:
    try:
        payload = json.dumps({"texto": texto_usuario, "forzar": True}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{PUENTE_MAC_URL}/voz",
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        with urllib.request.urlopen(req, timeout=7) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def _conversar_gemini_rapido(orden_raw: str) -> str:
    """Conversación humana rápida (~1s) con memoria y contexto REAL de El Socio."""
    global _HISTORIAL, _ULTIMO_TURNO_TS

    api_key = _leer_env_var("GEMINI_TTS_API_KEY")
    if not api_key:
        return "Falta configurar la clave de Gemini en el celular."

    ahora = time.time()
    if ahora - _ULTIMO_TURNO_TS > 240:
        _HISTORIAL = []

    snap = lui_asistente.obtener_snapshot_completo()
    reporte_vivo = lui_asistente.construir_contexto_ia(snap)

    sys_prompt = (
        "Eres Lui, la mano derecha y socio de confianza de Raymond. Tu tono es como Jarvis o Alfred hablando en confianza: "
        "culto, calmado, agudo, natural y relajado.\n\n"
        f"REPORTE EN VIVO (100% REAL):\n{reporte_vivo}\n\n"
        "CAPACIDADES REALES QUE SÍ TIENES:\n"
        "- Tienes puente directo y cola remota hacia el Mac para buscar archivos/videos/fotos en Desktop, Documents, Downloads o Pictures.\n"
        "- Si Raymond te pide un archivo, documento, video o foto del Mac, incluye al final exactamente la etiqueta [[BUSCAR_MAC: palabra_clave]] para encolarlo de verdad.\n"
        "- PROHIBIDO decir que ya pediste un archivo o que estás esperando al Mac si NO emites [[BUSCAR_MAC: ...]] y no figura en 'Últimas tareas del Mac' del REPORTE EN VIVO.\n\n"
        "REGLAS ESTRICTAS:\n"
        "1) CERO ALUCINACIONES: si hablas de correos, reels, posts, leads, dinero o el Mac, usa ÚNICAMENTE las cifras del REPORTE EN VIVO. "
        "Si un dato no aparece ahí, dilo directo.\n"
        "2) PROHIBIDO repetir 'Raymond', 'señor' o 'jefe' en tus respuestas: habla directo.\n"
        "3) PROHIBIDO sonar a IA ('sistemas en línea', 'a tu disposición', 'claro que sí').\n"
        "4) Responde en 1 o 2 frases cortas naturales (máximo 28 palabras), sin markdown ni emojis."
    )

    contents = list(_HISTORIAL[-6:])
    contents.append({"role": "user", "parts": [{"text": orden_raw}]})

    payload = json.dumps({
        "systemInstruction": {"parts": [{"text": sys_prompt}]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": 95, "temperature": 0.4},
    }).encode("utf-8")

    for model in ("gemini-3.5-flash-lite", "gemini-flash-lite-latest"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=payload, method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                d = json.loads(r.read().decode("utf-8"))
            txt = d["candidates"][0]["content"]["parts"][0]["text"].strip()
            txt = re.sub(r"[*_`#]", "", txt)
            if txt:
                _HISTORIAL.append({"role": "user", "parts": [{"text": orden_raw}]})
                _HISTORIAL.append({"role": "model", "parts": [{"text": txt}]})
                _HISTORIAL = _HISTORIAL[-8:]
                _ULTIMO_TURNO_TS = ahora
                return txt[:260]
        except Exception as exc:
            print(f"[Gemini Chat {model} error] {exc}", flush=True)

    return "Se cortó un segundo la señal, ¿me lo repites?"


def saludo_json() -> dict:
    texto = "Todo listo por aquí, ya te estoy escuchando."
    return {
        "ok": True,
        "respuesta": texto,
        "audio_b64": sintetizar_voz_b64(texto),
    }


def hablar_json(texto: str) -> dict:
    t = (texto or "").strip()
    if not t:
        return {"ok": False, "error": "texto vacío"}
    return {
        "ok": True,
        "respuesta": t,
        "audio_b64": sintetizar_voz_b64(t),
    }


def resolver_orden(texto_usuario: str, orden_raw: str) -> dict:
    """Resuelve la orden en vivo (0.01s datos reales locales, LAN/cola Mac, o Gemini Flash Lite)."""
    norm = _normalizar(orden_raw)

    if not norm or norm in ("hola", "que mas", "estas ahi", "despierta", "buenas", "ey", "dime"):
        return {
            "respuesta": "Dime.",
            "accion_oficina": None,
            "seguir_charla": True,
        }

    if norm in ("chao", "adios", "eso es todo", "nada mas", "descansa", "gracias lui", "listo gracias"):
        return {
            "respuesta": "Listo, aquí quedo pendiente.",
            "accion_oficina": None,
            "seguir_charla": False,
        }

    # Confirmación de alertas por voz
    if any(k in norm for k in ("listo", "entendido", "ya vi", "ya te escuche", "ya escuche", "recibido", "gracias", "ok", "vale")):
        atendidas = alertas_lui.marcar_atendida(None)
        if atendidas:
            return {
                "respuesta": "Entendido. Marco la alerta como vista y cancelo las notificaciones.",
                "accion_oficina": None,
                "seguir_charla": False,
            }
        if norm in ("listo", "entendido", "ya te escuche", "ya escuche", "recibido", "gracias", "ok", "vale"):
            return {
                "respuesta": "Listo, aquí sigo atento.",
                "accion_oficina": None,
                "seguir_charla": False,
            }

    if any(k in norm for k in ("prueba alerta", "prueba una alerta", "probar alerta", "simula un error")):
        alertas_lui.crear_alerta(
            "prueba_alerta",
            "Lui te necesita (Prueba)",
            "Raymond, esta es una alerta de prueba. Dime Oye Lui listo o toca el botón para confirmarla.",
            mensaje_notif="Alerta de prueba desde La Oficina de Lui (sin respuesta por voz).",
            timeout_seg=45,
            forzar=True,
        )
        return {
            "respuesta": "Listo, acabo de disparar la alerta de prueba.",
            "accion_oficina": None,
            "seguir_charla": False,
        }

    # Comandos de la Oficina Visual (0 tokens)
    if any(k in norm for k in ("terraza", "coge aire", "sal a coger aire", "sal afuera", "mira medellin")):
        return {"respuesta": "Ya abro la puerta y salgo a la terraza.", "accion_oficina": "terraza", "seguir_charla": False}
    if any(k in norm for k in ("fuma", "porro", "weed", "marihuana", "prendete uno", "parchate")):
        return {"respuesta": "Paso al sillón a relajarme un rato.", "accion_oficina": "weed", "seguir_charla": False}
    if any(k in norm for k in ("juega", "videojuego", "consola", "partidita")):
        return {"respuesta": "Echo una partida corta mientras llega el próximo ciclo.", "accion_oficina": "jugando", "seguir_charla": False}
    if any(k in norm for k in ("fiesta", "rumba", "trae a los parceros", "afterparty")):
        return {"respuesta": "Enciendo las luces y armo la fiesta en la oficina.", "accion_oficina": "fiesta", "seguir_charla": False}
    if any(k in norm for k in ("ve a dormir", "duerme", "acuestate")):
        return {"respuesta": "Tomo una siesta en el sillón; si me necesitas solo llámame.", "accion_oficina": "durmiendo", "seguir_charla": False}
    if any(k in norm for k in ("a trabajar", "ponte a trabajar", "vuelve al escritorio")):
        return {"respuesta": "Regreso al escritorio a producir.", "accion_oficina": "trabajando", "seguir_charla": False}
    if any(k in norm for k in ("modo automatico", "haz lo tuyo", "libre")):
        return {"respuesta": "Retomo el modo automático en la oficina.", "accion_oficina": "auto", "seguir_charla": False}

    # Acciones reales en vivo (latido, métricas, WoL Mac, envío archivo Mac)
    snap = lui_asistente.obtener_snapshot_completo()
    accion_res = lui_asistente.ejecutar_accion_conversacional(norm, texto_usuario, snap=snap)
    if accion_res:
        return {
            "respuesta": accion_res["respuesta"],
            "accion_oficina": accion_res.get("accion_oficina"),
            "seguir_charla": True,
            "job_id": accion_res.get("job_id") or "",
        }

    # Consultas directas 100% reales (0 tokens, 0 inventos)
    resp_directa = lui_asistente.responder_consulta_directa(norm, snap=snap)
    if resp_directa:
        return {"respuesta": resp_directa, "accion_oficina": None, "seguir_charla": True}

    # Estado general de El Socio (0 tokens)
    if any(k in norm for k in ("como va el socio", "cuantos leads", "reporte", "como vamos", "estado de la oficina")):
        c = snap["correos"]
        ct = snap["contenido"]
        return {
            "respuesta": (
                f"En correos van {c['enviados_hoy']} de {c['tope_diario']} hoy; "
                f"en Instagram {ct['publicados_hoy_total']} de {ct['tope_ig_total']}."
            ),
            "accion_oficina": None,
            "seguir_charla": True,
        }

    # Comandos específicos del Mac (LAN directa primero; si estás de viaje, va a la cola remota del Mac)
    if _es_comando_del_mac(norm):
        remoto = _delegar_al_mac(orden_raw or texto_usuario)
        if remoto and remoto.get("respuesta"):
            return {
                "respuesta": str(remoto["respuesta"]),
                "accion_oficina": remoto.get("accion_oficina"),
                "seguir_charla": True,
            }
        job = lui_asistente.encolar_orden_mac("comando_voz", {"texto": orden_raw or texto_usuario}, origen="voz")
        return {
            "respuesta": f"El Mac no respondió directo en red local, pero dejé la orden #{job['id']} en cola por si está conectado por túnel.",
            "accion_oficina": None,
            "seguir_charla": True,
            "job_id": job["id"],
        }

    # Conversación abierta humana con reporte real inyectado (~1s)
    resp = _conversar_gemini_rapido(orden_raw)
    job_id_gen = ""
    m_mac_tag = re.search(r"\[\[BUSCAR_MAC:\s*([^\]]+)\]\]", resp)
    if m_mac_tag:
        consulta_tag = m_mac_tag.group(1).strip(" ,.!?\"'")
        resp = re.sub(r"\[\[BUSCAR_MAC:[^\]]*\]\]", "", resp).strip()
        if len(consulta_tag) >= 2:
            job = lui_asistente.encolar_orden_mac("enviar_archivo", {"consulta": consulta_tag, "destino": ""}, origen="gemini")
            job_id_gen = job["id"]
            if not resp:
                resp = f"Ya le pedí al Mac que busque '{consulta_tag}'."
    return {"respuesta": resp, "accion_oficina": None, "seguir_charla": True, "job_id": job_id_gen}


def _registrar_log_chat(usuario: str, respuesta: str, job_id: str = "") -> None:
    try:
        from datetime import datetime as _dt
        log_f = PROJECT_ROOT / "data" / "lui_chat.log"
        log_f.parent.mkdir(parents=True, exist_ok=True)
        ts = _dt.now().strftime("%Y-%m-%d %H:%M:%S")
        linea = f"[{ts}] U: {usuario!r} -> L: {respuesta!r}" + (f" [job={job_id}]" if job_id else "") + "\n"
        with log_f.open("a", encoding="utf-8") as fh:
            fh.write(linea)
    except Exception:
        pass


def procesar_voz(audio_bytes: bytes, *, texto_directo: str = "", forzar: bool = False, con_voz: bool = True) -> dict:
    texto_usuario = (texto_directo or "").strip()
    estado_stt = "ok"
    if not texto_usuario:
        texto_usuario, estado_stt = transcribir_wav_con_estado(audio_bytes)
    if not texto_usuario:
        return {"ok": True, "ignorado": True, "motivo": estado_stt}

    activado, orden = extraer_orden_wake(texto_usuario, forzar=forzar)
    if not activado:
        return {"ok": True, "ignorado": True, "texto_usuario": texto_usuario}

    res = resolver_orden(texto_usuario, orden)
    resp = str(res["respuesta"])
    job_id = str(res.get("job_id") or "")
    _registrar_log_chat(texto_usuario, resp, job_id)
    return {
        "ok": True,
        "ignorado": False,
        "texto_usuario": texto_usuario,
        "orden": orden,
        "respuesta": resp,
        "accion_oficina": res.get("accion_oficina"),
        "seguir_charla": bool(res.get("seguir_charla", True)),
        "job_id": job_id,
        "audio_b64": sintetizar_voz_b64(resp) if con_voz else "",
    }

