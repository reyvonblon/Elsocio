#!/usr/bin/env python3
"""Orquestador completo del Episodio Piloto #1 — "La llamada del dueño sin sistema" (26–30s · 24fps · 1080×1920).

Pipeline 100% a $0 y 100% aislado en D:\\ElSocioWorker (cero escrituras en C:):
  1. Sintetiza/reutiliza los 4 diálogos:
     - 01_socio_alo.wav      : Enceladus v3 APROBADA (reutiliza prueba_enceladus_v3/01_alo_trago.wav).
     - 02_cliente_pauta.wav  : es-CO-SalomeNeural + filtro telefónico paso-banda 300–3400 Hz + ruido sutil de línea.
     - 03_socio_libreta98.wav: Enceladus v3 (dirección Lucifer).
     - 04_socio_cta.wav      : Enceladus v3 (dirección Lucifer, remate + CTA).
  2. Calcula un `timeline.json` exacto a 24 fps a partir de las duraciones reales de los 4 WAVs.
  3. Renderiza la placa CTA Noir/Art-Deco en PNG transparente 1080×1920 (HTML/CSS/SVG + Playwright).
  4. Ejecuta Blender 4.5 EEVEE Next en la HP GPU (Set 3D #1 + Rig 3D pulido + NLA + lip-sync +55%),
     verifica VRAM=0 MiB tras salir y limpia el directorio temporal remoto.
  5. Aplica postproceso dark-luxury, quema subtítulos Cómic Noir (.ass en zona segura 72%–78% respetando
     margen derecho), compone la placa CTA Art-Deco con fade-in, mezcla audio (-14 LUFS + ducking jazz-noir)
     y entrega `redes/previews/piloto_ep01/piloto_ep01.mp4` + copia en `~/Desktop/piloto_ep01.mp4` + 4 stills.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import wave
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import hp_worker  # noqa: E402
import render_serie_socio  # noqa: E402
import voz_socio_s5  # noqa: E402

OUT_DEFECTO = PROJECT_ROOT / "redes" / "previews" / "piloto_ep01"
BLENDER_PILOTO = PROJECT_ROOT / "scripts" / "blender_piloto_ep01.py"
BLENDER_SET1 = PROJECT_ROOT / "scripts" / "blender_terraza_noir.py"
RIG_SCRIPT = PROJECT_ROOT / "scripts" / "blender_socio_rig.py"
VOZ_APROBADA_01 = PROJECT_ROOT / "redes" / "previews" / "prueba_enceladus_v3" / "01_alo_trago.wav"

PLAYWRIGHT_PY = Path("/Users/raymondvonblon/Desktop/Proyectos_IA/VideoStudio/.venv/bin/python")
RENDER_VISUAL = Path("/Users/raymondvonblon/.gemini/config/skills/direccion-visual-pro/scripts/render_visual.py")
RENDER_VISUAL_ALT = Path("/Users/raymondvonblon/Desktop/Proyectos_IA/.agents/skills/direccion-visual-pro/scripts/render_visual.py")

FPS = 24

FILTRO_CINE_NOIR = (
    "eq=contrast=1.06:brightness=-0.01:saturation=0.96,"
    "vignette=PI/4.6,"
    "noise=alls=4:allf=t+u"
)

# Dirección actoral ágil estilo Lucifer compartida con voz_socio_s5 (atempo suave máx 1.10x)
DIRECCION_LUCIFER_UNIFICADA = voz_socio_s5.DIRECCION_ACTORAL_EL_SOCIO
ATEMPO_MAX_LUCIFER = voz_socio_s5.ATEMPO_MAX_SOCIO

# Guion exacto del Episodio Piloto #1 (texto TTS 100% alineado palabra por palabra con subtítulos cortos 3–5 palabras)
# Cada bloque: (texto_visual, palabra_clave, fraccion_inicio, fraccion_fin)
GUION_EP01: list[dict[str, Any]] = [
    {
        "id": "01_socio_alo",
        "rol": "socio",
        "texto_tts": "¿Aló? Espero que esto valga interrumpirme el trago.",
        "bloques_sub": [
            ("¿Aló?", "Aló", 0.000, 0.275),
            ("Espero que esto valga", "valga", 0.295, 0.635),
            ("interrumpirme el trago.", "trago", 0.635, 1.000),
        ],
    },
    {
        "id": "02_cliente_pauta",
        "rol": "cliente",
        "texto_tts": (
            "Socio, ayúdame... pago pauta todos los días, me escriben clientes "
            "y como no alcanzo a responderles se van con la competencia."
        ),
        "bloques_sub": [
            ("Socio, ayúdame...", "ayúdame", 0.000, 0.215),
            ("pago pauta todos los días,", "pauta", 0.221, 0.450),
            ("me escriben clientes", "clientes", 0.465, 0.612),
            ("y como no alcanzo", "alcanzo", 0.612, 0.735),
            ("a responderles, se van", "responderles", 0.735, 0.868),
            ("con la competencia.", "competencia", 0.868, 1.000),
        ],
    },
    {
        "id": "03_socio_libreta98",
        "rol": "socio",
        "texto_tts": (
            "Qué ternura... sostén mi vaso. "
            "Tienes negocio del dos mil veintiséis operando con libreta del noventa y ocho. "
            "Mientras tú duermes, mi sistema responde, filtra y te deja la cita agendada "
            "sin rogarte atención."
        ),
        "bloques_sub": [
            ("Qué ternura...", "ternura", 0.000, 0.192),
            ("sostén mi vaso.", "vaso", 0.198, 0.252),
            ("Tienes negocio del 2026", "2026", 0.256, 0.420),
            ("operando con libreta del 98.", "98", 0.420, 0.585),
            ("Mientras tú duermes,", "duermes", 0.590, 0.683),
            ("mi sistema responde,", "responde", 0.683, 0.758),
            ("filtra y te deja", "filtra", 0.761, 0.836),
            ("la cita agendada", "agendada", 0.836, 0.914),
            ("sin rogarte atención.", "atención", 0.914, 1.000),
        ],
    },
    {
        "id": "04_socio_cta",
        "rol": "socio",
        "texto_tts": (
            "Deja de perseguir leads como si tuvieras tiempo de sobra. "
            "El enlace está en mi perfil... si todavía quieres salvar tu semana."
        ),
        "bloques_sub": [
            ("Deja de perseguir leads", "leads", 0.000, 0.181),
            ("como si tuvieras", "tuvieras", 0.181, 0.296),
            ("tiempo de sobra.", "sobra", 0.296, 0.423),
            ("El enlace está", "enlace", 0.481, 0.580),
            ("en mi perfil...", "perfil", 0.580, 0.692),
            ("si todavía quieres", "todavía", 0.727, 0.861),
            ("salvar tu semana.", "semana", 0.861, 1.000),
        ],
    },
]


def _duracion_wav(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return round(wf.getnframes() / float(wf.getframerate() or 1), 3)


def _sintetizar_cliente_telefono(texto: str, out_wav: Path) -> dict[str, Any]:
    """Sintetiza cliente en `es-CO-SalomeNeural` + filtro paso-banda 300–3400 Hz + ruido sutil de línea (-14 LUFS)."""
    ff = hp_worker._ffmpeg_local()
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cliente_tel_") as tmp_s:
        tmp = Path(tmp_s)
        raw_wav = tmp / "salome_raw.wav"
        clean_wav = tmp / "salome_clean.wav"

        r_edge = hp_worker.sintetizar_edge_fallback(
            texto,
            raw_wav,
            voz="es-CO-SalomeNeural",
            rate="+10%",
            pitch="+1Hz",
            filtro="anull",
        )
        if not r_edge.get("ok") or not raw_wav.is_file():
            raise RuntimeError(f"Error sintetizando SalomeNeural: {r_edge}")

        # Recortar silencios muertos (bordes y pausas >180ms) y pasar a 48 kHz mono
        subprocess.run(
            [
                ff, "-y", "-v", "error", "-i", str(raw_wav),
                "-af", (
                    "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-44dB,"
                    "silenceremove=stop_periods=-1:stop_duration=0.18:stop_threshold=-38dB,"
                    "areverse,silenceremove=start_periods=1:start_silence=0.06:start_threshold=-44dB,areverse"
                ),
                "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(clean_wav),
            ],
            check=True, capture_output=True, timeout=30,
        )
        dur = _duracion_wav(clean_wav)

        # Filtro telefónico real (paso-banda 300–3400 Hz + leve saturación/compresión + ruido sutil de línea -38 dB)
        fc = (
            "[0:a]highpass=f=300:poles=2,lowpass=f=3400:poles=2,"
            "equalizer=f=1450:t=q:w=1.4:g=3.0,"
            "acompressor=threshold=-20dB:ratio=3.8:attack=6:release=90[v];"
            f"anoisesrc=c=pink:r=48000:a=0.011:d={dur + 0.05:.3f},"
            "highpass=f=420:poles=2,lowpass=f=2700:poles=2,volume=0.22[hiss];"
            "[v][hiss]amix=inputs=2:duration=first:normalize=0,"
            "afade=t=in:st=0:d=0.025,afade=t=out:st="
            f"{max(0.05, dur - 0.03):.3f}:d=0.03,"
            "loudnorm=I=-14:TP=-1.0:LRA=8[out]"
        )
        subprocess.run(
            [
                ff, "-y", "-v", "error", "-i", str(clean_wav),
                "-filter_complex", fc, "-map", "[out]",
                "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav),
            ],
            check=True, capture_output=True, timeout=30,
        )
    return {"ok": True, "wav": str(out_wav), "dur_s": _duracion_wav(out_wav), "voz": "es-CO-SalomeNeural+EQ300-3400+hiss"}


def generar_voces_ep01(voces_dir: Path, *, regenerar: bool = False) -> dict[str, dict[str, Any]]:
    """Genera o reutiliza en caché los 4 WAVs del Episodio Piloto #1 unificando 03+04 en UNA sola llamada TTS Lucifer."""
    voces_dir.mkdir(parents=True, exist_ok=True)
    res: dict[str, dict[str, Any]] = {}

    # 1) Bloque 01 (aprobado v3) y Bloque 02 (SalomeNeural teléfono)
    for item in GUION_EP01[:2]:
        vid = item["id"]
        dst = voces_dir / f"{vid}.wav"
        if vid == "01_socio_alo" and VOZ_APROBADA_01.is_file() and (regenerar or not dst.is_file()):
            shutil.copy2(VOZ_APROBADA_01, dst)
            res[vid] = {"ok": True, "wav": str(dst), "dur_s": _duracion_wav(dst), "origen": "aprobada_v3_cache"}
            continue
        if dst.is_file() and dst.stat().st_size > 8000 and not regenerar:
            res[vid] = {"ok": True, "wav": str(dst), "dur_s": _duracion_wav(dst), "origen": "cache"}
            continue
        if item["rol"] == "cliente":
            res[vid] = _sintetizar_cliente_telefono(item["texto_tts"], dst)
        else:
            r = voz_socio_s5.sintetizar_voz_enceladus(
                item["texto_tts"], dst, direccion=DIRECCION_LUCIFER_UNIFICADA,
                masterizar=True, normalizar_ritmo=True, max_tempo=ATEMPO_MAX_LUCIFER,
            )
            if not r.get("ok"):
                raise RuntimeError(f"Error sintetizando {vid}: {r}")
            res[vid] = {"ok": True, "wav": str(dst), "dur_s": _duracion_wav(dst), "origen": str(r.get("origen", ""))}

    # 2) Bloques 03 + 04 consecutivos de El Socio: UNA sola llamada TTS para igualar brillo y ritmo hasta el cierre
    bloques_consec = GUION_EP01[2:]
    todos_en_cache = all(
        (voces_dir / f"{b['id']}.wav").is_file() and (voces_dir / f"{b['id']}.wav").stat().st_size > 8000
        for b in bloques_consec
    )
    if todos_en_cache and not regenerar:
        for b in bloques_consec:
            dst = voces_dir / f"{b['id']}.wav"
            res[b["id"]] = {"ok": True, "wav": str(dst), "dur_s": _duracion_wav(dst), "origen": "cache"}
        return res

    r_unif = voz_socio_s5.sintetizar_bloques_socio_unificados(
        [{"id": b["id"], "texto": b["texto_tts"]} for b in bloques_consec],
        voces_dir,
        direccion=DIRECCION_LUCIFER_UNIFICADA,
        target_wps=voz_socio_s5.TARGET_WPS_SOCIO,
        max_tempo=ATEMPO_MAX_LUCIFER,
    )
    if not r_unif.get("ok"):
        raise RuntimeError(f"Error sintetizando bloques 03+04 unificados: {r_unif}")
    bloques_out = dict(r_unif.get("bloques") or {})
    for b in bloques_consec:
        res[b["id"]] = dict(bloques_out[b["id"]])
    return res


def construir_timeline_ep01(voces: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Construye timeline exacto a 24 fps sincronizado al milisegundo con los 4 WAVs reales."""
    d1 = float(voces["01_socio_alo"]["dur_s"])
    d2 = float(voces["02_cliente_pauta"]["dur_s"])
    d3 = float(voces["03_socio_libreta98"]["dur_s"])
    d4 = float(voces["04_socio_cta"]["dur_s"])

    # Gancho hablado entrando en 1.26 s (< 1.5 s obligatorios!) — 0.00–4.80s INTACTO
    t1_ini = 1.26
    t1_fin = round(t1_ini + d1, 3)

    t2_ini = round(t1_fin + 0.16, 3)
    t2_fin = round(t2_ini + d2, 3)

    t3_ini = round(t2_fin + 0.16, 3)
    t3_fin = round(t3_ini + d3, 3)

    t4_ini = round(t3_fin + 0.18, 3)
    t4_fin = round(t4_ini + d4, 3)

    # Cola elegante de 0.85 s tras última palabra para respirar la placa CTA + brindis con vaso lowball
    t_total = round(t4_fin + 0.85, 3)
    total_frames = int(math.ceil(t_total * FPS))

    def _f(t_s: float) -> int:
        return max(1, min(total_frames, int(round(t_s * FPS)) + 1))

    f_phone_cut = _f(0.62)
    f1_ini = _f(t1_ini)
    f1_end_shot = _f(t2_ini) - 1

    # Durante la cliente: 56% primer plano del teléfono pulsando, 44% contraplano reacción de El Socio
    t2_react = round(t2_ini + d2 * 0.56, 3)
    f2_ini = _f(t2_ini)
    f2_react = _f(t2_react)
    f2_end_shot = _f(t3_ini) - 1

    # Bloque 03: corte de cámara exacto en "Tienes negocio del 2026 operando con libreta del 98" (~00:14–15)
    # y retorno a dolly-in en "Mientras tú duermes..." para erradicar planos estáticos largos
    f3_ini = _f(t3_ini)
    t3_cut1 = round(t3_ini + d3 * 0.256, 3)
    t3_cut2 = round(t3_ini + d3 * 0.588, 3)
    f3_cut1 = _f(t3_cut1)
    f3_cut2 = _f(t3_cut2)
    f3_end_shot = _f(t4_ini) - 1

    f4_ini = _f(t4_ini)

    # Placa CTA entra justo en "El enlace está en mi perfil..." (~47.5% de 04_socio_cta)
    t_cta_ini = round(t4_ini + d4 * 0.472, 3)

    # Cortes de cámara limpios
    shots = [
        {"nombre": "01_wide_intro",          "preset": "wide_intro",           "inicio": 1,           "fin": f_phone_cut - 1},
        {"nombre": "02_phone_ring",          "preset": "phone_ring",           "inicio": f_phone_cut, "fin": f1_ini - 1},
        {"nombre": "03_socio_hook",          "preset": "socio_medium_open",    "inicio": f1_ini,      "fin": f1_end_shot},
        {"nombre": "04_phone_client",        "preset": "phone_client",         "inicio": f2_ini,      "fin": f2_react - 1},
        {"nombre": "05_socio_react",         "preset": "socio_react",          "inicio": f2_react,    "fin": f2_end_shot},
        {"nombre": "06a_socio_monologo_ini", "preset": "socio_medium_open",    "inicio": f3_ini,      "fin": f3_cut1 - 1},
        {"nombre": "06b_socio_monologo_34",  "preset": "socio_medio_corto_34", "inicio": f3_cut1,     "fin": f3_cut2 - 1},
        {"nombre": "06c_socio_monologo_fin", "preset": "socio_dolly_in",       "inicio": f3_cut2,     "fin": f3_end_shot},
        {"nombre": "07_socio_cta_brindis",   "preset": "socio_cta_brindis",    "inicio": f4_ini,      "fin": total_frames},
    ]

    # Coreografía NLA con clips In Place con movimiento real de manos y crossfades limpios (cero salto en 00:11)
    dur_f1 = max(30, f1_end_shot - f1_ini)
    f1_mid = f1_ini + int(dur_f1 * 0.52)

    dur_react = max(24, f2_end_shot - f2_react)
    f2_react_mid = f2_react + int(dur_react * 0.48)

    f3_s4 = f3_cut2 + max(48, int((f3_end_shot - f3_cut2) * 0.54))

    nla = [
        # Pista 0: base respirando todo el episodio (garantiza continuidad sin huecos)
        {"clip": "idle_terraza",       "track": 0, "inicio": 1,                "fin": total_frames + 8, "blend_in": 0,  "blend_out": 0,  "extrapolation": "HOLD"},
        # Turno 1 El Socio (gancho 0.00–4.80s intacto): being_cocky -> sarcastic_head_nod
        {"clip": "being_cocky",        "track": 1, "inicio": max(1, f1_ini-4), "fin": f1_mid + 6,       "blend_in": 6,  "blend_out": 6,  "extrapolation": "NOTHING"},
        {"clip": "sarcastic_head_nod", "track": 2, "inicio": f1_mid,           "fin": f1_end_shot + 4,  "blend_in": 6,  "blend_out": 6,  "extrapolation": "NOTHING"},
        # Reacción El Socio durante cliente: annoyed_head_shake (t1) -> dismissing_gesture (t2, fundido limpio a Bloque 03)
        {"clip": "annoyed_head_shake", "track": 1, "inicio": max(1, f2_react-4),"fin": f2_react_mid + 8,"blend_in": 6,  "blend_out": 0,  "extrapolation": "NOTHING"},
        {"clip": "dismissing_gesture", "track": 2, "inicio": f2_react_mid,     "fin": f3_ini + 10,      "blend_in": 8,  "blend_out": 10, "extrapolation": "NOTHING"},
        # Monólogo Lucifer: 100% animaciones con manos activas desde 00:11 (sin weight_shift ni brazos pegados)
        {"clip": "gesto_sobrado",      "track": 1, "inicio": f3_ini,           "fin": f3_cut1 + 10,     "blend_in": 0,  "blend_out": 0,  "extrapolation": "NOTHING"},
        {"clip": "dismissing_gesture", "track": 2, "inicio": f3_cut1,          "fin": f3_cut2 + 10,     "blend_in": 10, "blend_out": 10, "extrapolation": "NOTHING"},
        {"clip": "happy_hand_gesture", "track": 1, "inicio": f3_cut2,          "fin": f3_s4 + 10,       "blend_in": 0,  "blend_out": 0,  "extrapolation": "NOTHING"},
        {"clip": "gesto_sobrado2",     "track": 2, "inicio": f3_s4,            "fin": f3_end_shot + 6,  "blend_in": 10, "blend_out": 8,  "extrapolation": "NOTHING"},
        # Remate + CTA: drinking con vaso lowball (vidrio + whisky ámbar + hielo) emparentado a LeftHand
        {"clip": "drinking",           "track": 3, "inicio": max(1, f4_ini-4), "fin": max(1, f4_ini-4) + 212, "blend_in": 8,  "blend_out": 0,  "extrapolation": "HOLD_FORWARD"},
    ]

    return {
        "fps": FPS,
        "total_s": t_total,
        "total_frames": total_frames,
        "frame_altavoz": _f(1.22),
        "ring_windows": [[2, 15], [17, 28]],
        "t_cta_ini": t_cta_ini,
        "vaso_brindis": {
            "activo": True,
            "frame_inicio": f4_ini,
            "frame_ref": min(total_frames, f4_ini + 24),
        },
        "dialogos": [
            {"id": "01_socio_alo",       "rol": "socio",   "wav": "01_socio_alo.wav",       "t_ini": t1_ini, "t_fin": t1_fin, "dur_s": d1, "frame_inicio": f1_ini},
            {"id": "02_cliente_pauta",   "rol": "cliente", "wav": "02_cliente_pauta.wav",   "t_ini": t2_ini, "t_fin": t2_fin, "dur_s": d2, "frame_inicio": f2_ini},
            {"id": "03_socio_libreta98", "rol": "socio",   "wav": "03_socio_libreta98.wav", "t_ini": t3_ini, "t_fin": t3_fin, "dur_s": d3, "frame_inicio": f3_ini},
            {"id": "04_socio_cta",       "rol": "socio",   "wav": "04_socio_cta.wav",       "t_ini": t4_ini, "t_fin": t4_fin, "dur_s": d4, "frame_inicio": f4_ini},
        ],
        "lipsync_socio": [
            {"wav": "01_socio_alo.wav",       "frame_inicio": f1_ini},
            {"wav": "03_socio_libreta98.wav", "frame_inicio": f3_ini},
            {"wav": "04_socio_cta.wav",       "frame_inicio": f4_ini},
        ],
        "cliente_telefono": {"wav": "02_cliente_pauta.wav", "frame_inicio": f2_ini},
        "shots": shots,
        "nla": nla,
        "stills_export": {
            "f01_hook.jpg": min(total_frames, f1_ini + 22),
            "f02_cliente.jpg": min(total_frames, f2_ini + 24),
            "f03_monologo.jpg": min(total_frames, f3_cut1 + 28),
            "f04_cta.jpg": min(total_frames, total_frames - 24),
        },
    }


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60.0
    return f"{h}:{m:02d}:{s:05.2f}"


def generar_subtitulos_ass(timeline: dict[str, Any], out_ass: Path) -> Path:
    """Genera subtítulos Cómic Noir (.ass) en zona segura (y ≈ 74–78%, margen derecho 175px libre)."""
    t_cta_ini = float(timeline["t_cta_ini"])
    mapa_bloques = {g["id"]: g["bloques_sub"] for g in GUION_EP01}

    # Colores ASS en formato &HAABBGGRR:
    # Hueso #F4F2EC -> &H00ECF2F4 | Carbón #0B0B0D -> &H000D0B0B
    # Rojo vino luminoso legible sobre oscuro #D82B36 -> &H00362BD8 | Plata cliente #D5DBE3 -> &H00E3DBD5
    header = """[Script Info]
Title: El Socio - Episodio Piloto 01
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: SocioNoir,Helvetica Neue,66,&H00ECF2F4,&H00362BD8,&H000D0B0B,&HA80B0B0D,-1,0,0,0,100,100,0.5,0,1,5.0,2.5,2,72,175,435,1
Style: SocioNoirAlto,Helvetica Neue,62,&H00ECF2F4,&H00362BD8,&H000D0B0B,&HA80B0B0D,-1,0,0,0,100,100,0.5,0,1,5.0,2.5,2,72,175,685,1
Style: ClienteTel,Helvetica Neue,56,&H00E3DBD5,&H00362BD8,&H000D0B0B,&HA80B0B0D,-1,-1,0,0,100,100,0.4,0,1,4.5,2.2,2,72,175,435,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lineas: list[str] = [header]

    for dlg in timeline["dialogos"]:
        did = dlg["id"]
        rol = dlg["rol"]
        t0 = float(dlg["t_ini"])
        dur = float(dlg["dur_s"])
        bloques = mapa_bloques.get(did, [])
        if not bloques:
            continue

        tiene_fracs = all(len(b) >= 4 for b in bloques)
        pesos = [max(3, len(re.sub(r"\s+", "", b[0]))) + (4 if ("..." in b[0] or "." in b[0]) else 0) for b in bloques]
        suma = float(sum(pesos)) or 1.0
        cursor = t0

        for idx_b, (bloque, peso) in enumerate(zip(bloques, pesos)):
            txt, kw = bloque[0], bloque[1]
            if tiene_fracs:
                s_ini = t0 + dur * float(bloque[2])
                s_fin = t0 + dur * float(bloque[3])
            else:
                seg_d = dur * (peso / suma)
                s_ini = cursor
                s_fin = cursor + seg_d
                cursor = s_fin
            # Pequeño respiro de 20 ms entre golpes para lectura nítida
            s_fin_vis = max(s_ini + 0.18, s_fin - (0.02 if idx_b < len(bloques) - 1 else 0.0))

            # Resaltar palabra clave en rojo vino luminoso (#D82B36) + leve énfasis de tamaño
            txt_fmt = txt
            if kw:
                pat = re.compile(rf"({re.escape(kw)})", re.IGNORECASE)
                if rol == "socio":
                    txt_fmt = pat.sub(r"{\\c&H362BD8&\\fscx108\\fscy108}\1{\\r}", txt_fmt, count=1)
                else:
                    txt_fmt = pat.sub(r"{\\c&H4235E2&\\b1}\1{\\r}", txt_fmt, count=1)

            if rol == "cliente":
                estilo = "ClienteTel"
                if idx_b == 0:
                    txt_fmt = r"{\fs36\c&H362BD8&\i0\b1}● ALTAVOZ{\r}\N" + txt_fmt
            else:
                # Si coincide con la placa CTA del tercio inferior, sube limpiamente arriba de la placa
                estilo = "SocioNoirAlto" if s_fin_vis > t_cta_ini - 0.05 else "SocioNoir"

            lineas.append(
                f"Dialogue: 0,{_fmt_ass_time(s_ini)},{_fmt_ass_time(s_fin_vis)},{estilo},,0,0,0,,{txt_fmt}\n"
            )

    out_ass.write_text("".join(lineas), encoding="utf-8")
    return out_ass


def generar_placa_cta_png(out_png: Path) -> Path:
    """Genera la placa final Noir/Art-Deco transparente 1080×1920 vía Playwright (direccion-visual-pro)."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    html_path = out_png.with_suffix(".html")

    html_doc = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 1080px;
    height: 1920px;
    background: transparent;
    overflow: hidden;
    font-family: "Helvetica Neue", "Avenir Next", -apple-system, BlinkMacSystemFont, sans-serif;
  }
  .cta-wrap {
    position: absolute;
    left: 72px;
    right: 175px;
    bottom: 405px;
    padding: 28px 34px 26px 34px;
    background: linear-gradient(155deg, rgba(11, 11, 13, 0.92) 0%, rgba(18, 15, 19, 0.88) 100%);
    border: 2px solid rgba(244, 242, 236, 0.82);
    box-shadow: 0 22px 48px rgba(0, 0, 0, 0.72), inset 0 0 0 6px rgba(11, 11, 13, 0.92), inset 0 0 0 7.5px rgba(158, 27, 36, 0.85);
  }
  .corner {
    position: absolute;
    width: 18px;
    height: 18px;
    border-color: #9E1B24;
    border-style: solid;
  }
  .tl { top: -2px; left: -2px; border-width: 4px 0 0 4px; }
  .tr { top: -2px; right: -2px; border-width: 4px 4px 0 0; }
  .bl { bottom: -2px; left: -2px; border-width: 0 0 4px 4px; }
  .br { bottom: -2px; right: -2px; border-width: 0 4px 4px 0; }
  .kicker-row {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 10px;
  }
  .dot {
    width: 10px;
    height: 10px;
    background: #C8242D;
    transform: rotate(45deg);
    flex-shrink: 0;
  }
  .kicker {
    font-size: 21px;
    font-weight: 700;
    letter-spacing: 0.24em;
    color: #C5C9CE;
    text-transform: uppercase;
  }
  .headline {
    font-size: 42px;
    font-weight: 800;
    letter-spacing: -0.02em;
    line-height: 1.08;
    color: #F4F2EC;
    margin-bottom: 12px;
    white-space: nowrap;
  }
  .headline span {
    color: #D82B36;
  }
  .divider {
    height: 2px;
    width: 100%;
    background: linear-gradient(90deg, #9E1B24 0%, rgba(244, 242, 236, 0.35) 65%, transparent 100%);
    margin-bottom: 12px;
  }
  .sub {
    font-size: 25px;
    font-weight: 500;
    letter-spacing: 0.04em;
    color: #C5C9CE;
  }
</style>
</head>
<body>
  <div class="cta-wrap">
    <div class="corner tl"></div>
    <div class="corner tr"></div>
    <div class="corner bl"></div>
    <div class="corner br"></div>
    <div class="kicker-row">
      <div class="dot"></div>
      <div class="kicker">EL SOCIO &middot; SISTEMA 24/7</div>
    </div>
    <div class="headline">EL ENLACE ESTÁ <span>EN MI PERFIL</span></div>
    <div class="divider"></div>
    <div class="sub">Responde &middot; Filtra &middot; Agenda citas sin rogarte atención</div>
  </div>
</body>
</html>
"""
    html_path.write_text(html_doc, encoding="utf-8")

    render_script = RENDER_VISUAL if RENDER_VISUAL.is_file() else RENDER_VISUAL_ALT
    if PLAYWRIGHT_PY.is_file() and render_script.is_file():
        subprocess.run(
            [str(PLAYWRIGHT_PY), str(render_script), str(html_path), str(out_png), "--preset", "reel-overlay"],
            check=True, capture_output=True, timeout=45,
        )
    else:
        raise RuntimeError(f"No se encontró Playwright/render_visual.py ({PLAYWRIGHT_PY}, {render_script})")
    html_path.unlink(missing_ok=True)
    return out_png


def mezclar_audio_ep01(timeline: dict[str, Any], voces_dir: Path, out_m4a: Path) -> dict[str, Any]:
    """Mezcla 4 voces (-14 LUFS) + SFX sincronizados al frame + bajo jazz-noir (+3.5 dB) con ducking automático."""
    ff = hp_worker._ffmpeg_local()
    dur_s = float(timeline["total_s"])
    t_cta = float(timeline["t_cta_ini"])
    t3_ini = float(timeline["dialogos"][2]["t_ini"])

    with tempfile.TemporaryDirectory(prefix="ep01_audio_") as tmp_s:
        tmp = Path(tmp_s)
        sfx_wav = tmp / "sfx.wav"
        bed_wav = tmp / "bed.wav"
        voces_wav = tmp / "voces_mix.wav"

        # 1) Pista de SFX: 2 timbres RING-RING! cortos + clic altavoz (1.22s) + micro-clic placa CTA
        n_total = int(round(dur_s * render_serie_socio.SR_MIX))
        sfx_buf = [0.0] * n_total
        render_serie_socio._add_buf(sfx_buf, 0.06, render_serie_socio._sfx_ring(0.55), gain=0.52)
        render_serie_socio._add_buf(sfx_buf, 0.68, render_serie_socio._sfx_ring(0.46), gain=0.58)
        render_serie_socio._add_buf(sfx_buf, 1.22, render_serie_socio._sfx_click(0.10, 1080.0), gain=0.60)
        render_serie_socio._add_buf(sfx_buf, max(0.2, t3_ini - 0.14), render_serie_socio._sfx_click(0.08, 320.0), gain=0.26)
        render_serie_socio._add_buf(sfx_buf, t_cta, render_serie_socio._sfx_click(0.07, 740.0), gain=0.22)

        dummy_sfx = tmp / "dummy_sfx.wav"
        render_serie_socio._generar_cama_jazz_noir_y_sfx(
            dummy_sfx,
            bed_wav,
            dur_s,
            {
                "descolgar": 1.22, "whip_e2": 99.0, "sello_94": 99.0,
                "vaso_thud": 99.0, "sprint": 99.0, "palanca": 99.0,
                "campana_3": 99.0, "hielos": 99.0,
            },
        )
        import array as _arr
        pcm = _arr.array("h", (max(-32767, min(32767, int(v * 32000.0))) for v in sfx_buf))
        with wave.open(str(sfx_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(render_serie_socio.SR_MIX)
            wf.writeframes(pcm.tobytes())

        # 2) Posicionar los 4 diálogos en la línea de tiempo exacta (adelay en ms)
        cmd_v = [ff, "-y", "-v", "error"]
        f_parts: list[str] = []
        v_labels: list[str] = []
        for idx, dlg in enumerate(timeline["dialogos"]):
            wp = voces_dir / dlg["wav"]
            cmd_v += ["-i", str(wp)]
            ms = int(round(float(dlg["t_ini"]) * 1000.0))
            gain = 1.05 if dlg["rol"] == "socio" else 0.94
            f_parts.append(f"[{idx}:a]adelay={ms}|{ms},volume={gain:.2f}[v{idx}]")
            v_labels.append(f"[v{idx}]")
        f_parts.append(
            f"{''.join(v_labels)}amix=inputs={len(v_labels)}:duration=longest:normalize=0,"
            f"apad=whole_dur={dur_s:.3f},atrim=0:{dur_s:.3f}[vmix]"
        )
        subprocess.run(
            cmd_v + ["-filter_complex", ";".join(f_parts), "-map", "[vmix]",
                     "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(voces_wav)],
            check=True, capture_output=True, timeout=45,
        )

        # 3) Ducking real del bajo jazz-noir (+3.5 dB sobre 0.19 -> 0.284) bajo voces + SFX + Master -14 LUFS
        fc_master = (
            f"[0:a]volume=0.19,volume=+3.5dB,afade=t=in:st=0:d=0.35,afade=t=out:st={max(0.5, dur_s - 1.2):.3f}:d=1.2[bed];"
            "[2:a]asplit=2[v_main][v_sc];"
            "[bed][v_sc]sidechaincompress=threshold=0.015:ratio=6:attack=45:release=360:makeup=1[bed_duck];"
            "[1:a]volume=0.82[sfx];"
            "[bed_duck][sfx][v_main]amix=inputs=3:duration=first:normalize=0,"
            "loudnorm=I=-14:TP=-1.0:LRA=9[out]"
        )
        subprocess.run(
            [
                ff, "-y", "-v", "error",
                "-i", str(bed_wav),
                "-i", str(sfx_wav),
                "-i", str(voces_wav),
                "-filter_complex", fc_master, "-map", "[out]",
                "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k", str(out_m4a),
            ],
            check=True, capture_output=True, timeout=60,
        )

    return {"ok": True, "audio_m4a": str(out_m4a), "dur_s": dur_s}


def ejecutar_piloto_ep01(
    out_dir: Path,
    *,
    samples: int = 6,
    regenerar_voces: bool = False,
    copiar_desktop: bool = True,
) -> dict[str, Any]:
    t0 = time.monotonic()
    out_local = Path(out_dir).expanduser().resolve()
    out_local.mkdir(parents=True, exist_ok=True)
    voces_dir = out_local / "voces"

    if not hp_worker.hp_disponible(timeout=2.0):
        return {"ok": False, "motivo": "HP GPU apagada o inaccesible por SSH."}

    bins = hp_worker._detectar_herramientas_remotas()
    blender_exe = bins.get("blender", "")
    ffmpeg_exe = bins.get("ffmpeg", "")
    if not blender_exe or not ffmpeg_exe:
        return {"ok": False, "motivo": f"Faltan binarios en D:\\ElSocioWorker ({bins})"}

    # 1) Voces reales
    voces = generar_voces_ep01(voces_dir, regenerar=regenerar_voces)
    timeline = construir_timeline_ep01(voces)
    tl_local = out_local / "timeline.json"
    tl_local.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2) Subtítulos Cómic Noir (.ass) + Placa CTA Noir/Art-Deco transparente (.png)
    ass_local = generar_subtitulos_ass(timeline, out_local / "piloto_ep01.ass")
    cta_png = generar_placa_cta_png(out_local / "placa_cta_artdeco.png")

    # 3) Mezcla de audio master -14 LUFS con ducking jazz-noir
    audio_m4a = out_local / ".piloto_audio.m4a"
    mezclar_audio_ep01(timeline, voces_dir, audio_m4a)

    # 4) Subir escena + rig + timeline + 4 WAVs (para lip-sync socio y pulso teléfono cliente) a HP GPU
    job_id = f"piloto_ep01_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    job_win = f"{hp_worker.BLENDER_JOBS_WIN}\\{job_id}"
    job_scp = f"D:/ElSocioWorker/blender_jobs/{job_id}"

    ok_mk, _, err_mk = hp_worker._ssh_ps(
        f"New-Item -ItemType Directory -Force -Path '{job_win}','{job_win}\\frames' | Out-Null",
        timeout=15,
    )
    if not ok_mk:
        return {"ok": False, "motivo": f"No se pudo crear carpeta remota: {err_mk}"}

    archivos_subir = [
        (BLENDER_PILOTO, "blender_piloto_ep01.py"),
        (BLENDER_SET1, "blender_terraza_noir.py"),
        (RIG_SCRIPT, "blender_socio_rig.py"),
        (tl_local, "timeline.json"),
    ]
    for dlg in timeline["dialogos"]:
        archivos_subir.append((voces_dir / dlg["wav"], dlg["wav"]))

    for src_f, dst_name in archivos_subir:
        up = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", str(src_f), f"{hp_worker.HP_HOST}:{job_scp}/{dst_name}"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=45, check=False,
        )
        if up.returncode != 0:
            return {"ok": False, "motivo": f"Error scp subiendo {dst_name}: {(up.stderr or up.stdout)[:200]}"}

    ps_run = rf"""
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
$root = "D:\ElSocioWorker"
$env:TEMP = "$root\tmp"
$env:TMP = "$root\tmp"
$env:LOCALAPPDATA = "$root\cache"
$env:APPDATA = "$root\cache"

$job = "{job_win}"
$sw = [System.Diagnostics.Stopwatch]::StartNew()
& "{blender_exe}" -b -P "$job\blender_piloto_ep01.py" -- --out "$job" --timeline "$job\timeline.json" --samples {int(samples)}
$rcB = $LASTEXITCODE
$sw.Stop()
$renderSec = [math]::Round($sw.Elapsed.TotalSeconds, 2)
if ($rcB -ne 0) {{ Write-Error "Blender fallo con codigo $rcB"; exit $rcB }}

$vramPost = (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1).Trim()

$vf = "{FILTRO_CINE_NOIR}"
& "{ffmpeg_exe}" -y -v error -framerate {FPS} -i "$job\frames\frame_%04d.png" -vf $vf -c:v libx264 -crf 17 -pix_fmt yuv420p -movflags +faststart "$job\piloto_raw.mp4"
if ($LASTEXITCODE -ne 0) {{ Write-Error "FFmpeg fallo codificando raw"; exit $LASTEXITCODE }}

Write-Output "HP_PILOTO_OK|render_s=$renderSec|vram_post_mb=$vramPost"
"""
    ps_local = out_local / f".{job_id}.ps1"
    ps_local.write_text(ps_run, encoding="utf-8")
    try:
        subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", str(ps_local), f"{hp_worker.HP_HOST}:{job_scp}/run_piloto.ps1"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=30, check=True,
        )
    finally:
        ps_local.unlink(missing_ok=True)

    ok_r, out_r, err_r = hp_worker._ssh(
        f'powershell -NoProfile -ExecutionPolicy Bypass -File "{job_win}\\run_piloto.ps1"',
        timeout=1500,
    )
    if not ok_r or "HP_PILOTO_OK" not in out_r:
        hp_worker._ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)
        return {
            "ok": False,
            "motivo": "Falló render Blender Piloto EP01 en HP GPU",
            "stderr": (err_r or out_r)[-1000:],
        }

    render_s = 0.0
    vram_post_mb = ""
    rig_info: dict[str, Any] = {}
    for ln in out_r.splitlines():
        if ln.startswith("HP_PILOTO_OK|"):
            for p in ln.split("|")[1:]:
                if p.startswith("render_s="):
                    try:
                        render_s = float(p.split("=", 1)[1].strip())
                    except ValueError:
                        pass
                elif p.startswith("vram_post_mb="):
                    vram_post_mb = p.split("=", 1)[1].strip()
        elif ln.startswith("PILOTO_RIG_OK|"):
            try:
                rig_info = json.loads(ln.split("|", 1)[1])
            except Exception:
                pass

    raw_mp4 = out_local / ".piloto_raw.mp4"
    subprocess.run(
        ["scp", "-q", "-o", "BatchMode=yes", f"{hp_worker.HP_HOST}:{job_scp}/piloto_raw.mp4", str(raw_mp4)],
        capture_output=True, encoding="utf-8", errors="replace", timeout=180, check=True,
    )
    hp_worker._ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)

    res_c = _componer_final_mac(
        out_local, timeline, raw_mp4, ass_local, cta_png, audio_m4a,
        copiar_desktop=copiar_desktop, limpiar_temporales=True, rig_info=rig_info,
    )
    n_frames = int(timeline["total_frames"])
    dur_s = float(timeline["total_s"])
    return {
        "ok": Path(res_c["mp4"]).is_file(),
        "motor": "hp_gpu_blender_eevee_next",
        "episodio": "Piloto #1 — La llamada del dueño sin sistema",
        "frames": n_frames,
        "fps": FPS,
        "duracion_video_s": dur_s,
        "render_blender_s": render_s,
        "sec_por_frame": round(render_s / max(1, n_frames), 3),
        "duracion_total_s": round(time.monotonic() - t0, 2),
        "vram_post_proceso_mb": vram_post_mb,
        "voces": {k: {"dur_s": v["dur_s"], "origen": v.get("origen", v.get("voz", ""))} for k, v in voces.items()},
        "rig_info": rig_info,
        "subtitulos_ass": str(ass_local),
        "placa_cta_png": str(cta_png),
        **res_c,
    }


def _componer_final_mac(
    out_local: Path,
    timeline: dict[str, Any],
    raw_mp4: Path,
    ass_local: Path,
    cta_png: Path,
    audio_m4a: Path,
    *,
    copiar_desktop: bool = True,
    limpiar_temporales: bool = True,
    rig_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Quema subtítulos Cómic Noir (.ass), compone placa CTA Art-Deco con fade-in, mezcla audio y extrae stills."""
    ff = hp_worker._ffmpeg_local()
    final_mp4 = out_local / "piloto_ep01.mp4"
    t_cta = float(timeline["t_cta_ini"])
    dur_s = float(timeline["total_s"])
    ass_esc = str(ass_local).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")

    # 1) Extraer frames 3D LIMPIOS (sin subtítulos ni placa CTA) para Stories derivadas + pico del sorbo
    clean_stills: dict[str, str] = {}
    stills_map = dict(timeline.get("stills_export") or {})
    f_hook_clean = int(stills_map.get("f01_hook.jpg", 53))
    f_cta_clean = int(stills_map.get("f04_cta.jpg", max(1, int(timeline["total_frames"]) - 24)))
    vaso_rig = (rig_info or {}).get("vaso_brindis") or {}
    f_sorbo_pico = int(vaso_rig.get("frame_pico_sorbo") or ((timeline.get("vaso_brindis") or {}).get("frame_inicio", 1) + 92))
    f_sorbo_pico = max(1, min(int(timeline["total_frames"]), f_sorbo_pico))

    for cname, f_num in (
        ("clean_f_hook.jpg", f_hook_clean),
        ("clean_f_cta.jpg", f_cta_clean),
        ("f_sorbo_pico.jpg", f_sorbo_pico),
    ):
        t_st = max(0.0, (int(f_num) - 1) / float(FPS))
        dst_clean = out_local / cname
        subprocess.run(
            [ff, "-y", "-v", "error", "-ss", f"{t_st:.3f}", "-i", str(raw_mp4), "-frames:v", "1", "-q:v", "2", str(dst_clean)],
            check=True, capture_output=True, timeout=30,
        )
        clean_stills[cname] = str(dst_clean)

    fc_video = (
        f"[0:v]ass='{ass_esc}'[vsub];"
        f"[1:v]format=rgba,fade=t=in:st={t_cta:.3f}:d=0.35:alpha=1[cta];"
        f"[vsub][cta]overlay=0:0:enable='gte(t,{t_cta:.3f})'[vout]"
    )
    subprocess.run(
        [
            ff, "-y", "-v", "error",
            "-i", str(raw_mp4),
            "-framerate", str(FPS), "-loop", "1", "-t", f"{dur_s:.3f}", "-i", str(cta_png),
            "-i", str(audio_m4a),
            "-filter_complex", fc_video,
            "-map", "[vout]", "-map", "2:a",
            "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(final_mp4),
        ],
        check=True, capture_output=True, timeout=420,
    )
    if limpiar_temporales:
        raw_mp4.unlink(missing_ok=True)
        audio_m4a.unlink(missing_ok=True)

    stills_out: dict[str, str] = {}
    for s_name, f_num in timeline["stills_export"].items():
        t_st = max(0.0, (int(f_num) - 1) / float(FPS))
        dst_jpg = out_local / s_name
        subprocess.run(
            [ff, "-y", "-v", "error", "-ss", f"{t_st:.3f}", "-i", str(final_mp4), "-frames:v", "1", "-q:v", "2", str(dst_jpg)],
            check=True, capture_output=True, timeout=30,
        )
        stills_out[s_name] = str(dst_jpg)

    desktop_mp4 = ""
    if copiar_desktop:
        desk_p = Path.home() / "Desktop" / "piloto_ep01.mp4"
        shutil.copy2(final_mp4, desk_p)
        desktop_mp4 = str(desk_p)

    return {
        "mp4": str(final_mp4),
        "desktop_mp4": desktop_mp4,
        "stills": stills_out,
        "clean_stills": clean_stills,
        "frame_pico_sorbo": f_sorbo_pico,
    }


def _finalizar_desde_raw(
    out_local: Path,
    timeline: dict[str, Any],
    raw_mp4: Path,
    ass_local: Path,
    cta_png: Path,
    audio_m4a: Path,
    *,
    copiar_desktop: bool = True,
) -> dict[str, Any]:
    return _componer_final_mac(
        out_local, timeline, raw_mp4, ass_local, cta_png, audio_m4a,
        copiar_desktop=copiar_desktop, limpiar_temporales=True,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Produce Episodio Piloto #1 completo de El Socio (Blender 3D + Mixamo + Audio + ASS + CTA).")
    ap.add_argument("--out", default=str(OUT_DEFECTO), help="Carpeta de salida en el Mac.")
    ap.add_argument("--samples", type=int, default=6, help="Samples TAA EEVEE Next (default 6).")
    ap.add_argument("--regenerar-voces", action="store_true", help="Forzar regeneración de voces TTS.")
    ap.add_argument("--solo-preparar", action="store_true", help="Solo genera voces, timeline, ASS y placa CTA (sin render 3D).")
    ap.add_argument("--solo-componer", action="store_true", help="Compone el MP4 final desde .piloto_raw.mp4 ya descargado.")
    args = ap.parse_args()

    out_local = Path(args.out).expanduser().resolve()
    out_local.mkdir(parents=True, exist_ok=True)

    if args.solo_preparar:
        voces = generar_voces_ep01(out_local / "voces", regenerar=args.regenerar_voces)
        tl = construir_timeline_ep01(voces)
        (out_local / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
        ass = generar_subtitulos_ass(tl, out_local / "piloto_ep01.ass")
        cta = generar_placa_cta_png(out_local / "placa_cta_artdeco.png")
        print(json.dumps({"ok": True, "voces": voces, "total_s": tl["total_s"], "total_frames": tl["total_frames"], "ass": str(ass), "cta": str(cta)}, ensure_ascii=False, indent=2))
        return 0

    if args.solo_componer:
        tl = json.loads((out_local / "timeline.json").read_text(encoding="utf-8"))
        ass = generar_subtitulos_ass(tl, out_local / "piloto_ep01.ass")
        cta = out_local / "placa_cta_artdeco.png"
        if not cta.is_file():
            generar_placa_cta_png(cta)
        audio_m4a = out_local / ".piloto_audio.m4a"
        if not audio_m4a.is_file():
            mezclar_audio_ep01(tl, out_local / "voces", audio_m4a)
        res_c = _componer_final_mac(
            out_local, tl, out_local / ".piloto_raw.mp4", ass, cta, audio_m4a,
            copiar_desktop=True, limpiar_temporales=True,
        )
        print(json.dumps({"ok": True, "frames": tl["total_frames"], "duracion_video_s": tl["total_s"], **res_c}, ensure_ascii=False, indent=2))
        return 0

    res = ejecutar_piloto_ep01(out_local, samples=args.samples, regenerar_voces=args.regenerar_voces)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
