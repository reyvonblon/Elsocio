#!/usr/bin/env python3
"""Orquestador del Motor de Reels v2 (`SerieSocio.tsx`) — Caricatura Noir HP-First.

Pipeline completo (modo preview, NUNCA publica en IG/FB):
  1. Blindaje confidencial (0 tokens): `filtro_confidencial.validar_o_abortar(props)` + sin precios/monedas.
  2. Locución multi-voz 100% español nativo (PROHIBIDO `Giuseppe`):
     - El Socio: `es-AR-TomasNeural` (o override `--voz-socio`, pitch `-3Hz`, EQ barítono nocturno)
     - Cliente teléfono: `es-CO-SalomeNeural` (`+4%`, filtro telefónico realista `300–3200 Hz`)
     - Diseño sonoro completo sincronizado al milisegundo (timbre `RING-RING!`, clic al descolgar,
       *whoosh* en whip-pan y carrera, golpe de sello `94% IA`, golpe de vaso, palanca/clics de máquina,
       campana `3% IA`, hielos tintineando) + loop jazz-noir de bajo caminante (`-21 dB`), master `-14 LUFS`.
  3. Render **HP-First** (timeout rápido de 2s hacia `192.168.1.40` / `D:\\ElSocioWorker`, fallback automático Mac).
  4. Vision Gate (`vision_gate.py`): valida portada Frame 0 y frame medio antes de aprobar.

Uso CLI:
    python3 scripts/render_serie_socio.py --piloto-01 --out redes/previews/piloto_01_v2 \
        --nombre-mp4 episodio_01_piloto_v2.mp4 --nombre-cover cover_piloto_01_v2.jpg
"""

from __future__ import annotations

import argparse
import array
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import filtro_confidencial  # noqa: E402
import hp_worker  # noqa: E402
import vision_gate  # noqa: E402
import voice_engine  # noqa: E402

VIDEO_LOGO_DIR = PROJECT_ROOT / "redes" / "video-logo"
PREVIEW_PILOTO_01_DIR = PROJECT_ROOT / "redes" / "previews" / "piloto_01_v2"
FPS = 30
SR_MIX = 48000

VOZ_SOCIO_PROVISIONAL = "es-AR-TomasNeural"
VOZ_SOCIO_PITCH = "-3Hz"
VOZ_CLIENTE_TELEFONO = "es-CO-SalomeNeural"
VOZ_CLIENTE_RATE = "+4%"

# Bloqueo estricto de dinero/precios/pasarelas (permite métricas técnicas como '4 idiomas' o '3% IA')
_RE_DINERO = re.compile(
    r"(?:\$\s*\d|\b(?:cop|usd|eur|pesos|dolares|dólares|euros|tarifa|precio|cotizacion|cotización|"
    r"anticipo|abono|nequi|bancolombia|pse|link de pago|transferencia|consignar)\b)",
    re.IGNORECASE,
)


def episodio_piloto_01_props(*, modo_anuncio: bool = False) -> dict[str, Any]:
    """Guion de acción y props del Episodio Piloto #01 v2 (caricatura noir rápida, 25–26s)."""
    return {
        "episodio_id": "piloto-01-v2",
        "caso_id": "libro-4-idiomas",
        "nicho": "editorial-libros-kdp",
        "escenario": "terraza-nocturna",
        "color_fondo": "carbon",
        "modo_anuncio": bool(modo_anuncio),
        "duracionFrames": 780,  # ~26.0s @ 30fps (se recalibra al milisegundo con los diálogos reales)

        # Escena 1 — Portada viva en Frame 0 (opacity: 1, cero subtítulo duplicando este titular)
        "titular_portada": "Me llamaron a medianoche",
        "palabra_resaltada": "medianoche",

        # Escena 2 — Llamada real con voz femenina telefónica + golpe de sello
        "sello_problema": "94% IA",
        "sello_problema_sub": "RECHAZADO",

        # Escena 3 — Máquina física de El Socio (cero checklists)
        "libros_etiquetas": ["EN", "FR", "PT", "DE"],
        "sello_resultado": "4 IDIOMAS · 3% IA",

        # Escena 4 + Outro limpio 1.5s con og-logo.png directo sobre #0B0B0D
        "handle": "@elsociotuia",

        # Guion por intervenciones (se sincroniza y trocea automáticamente en subtítulos de 3–4 palabras)
        "dialogos": [
            {
                "escena": 1,
                "hablante": "socio",
                "texto": "¿Aló? Espero que esto valga interrumpirme el trago.",
                "golpes": [
                    {"texto": "¿Aló?", "resaltar": "¿Aló?"},
                    {"texto": "Espero que esto valga", "resaltar": "valga"},
                    {"texto": "interrumpirme el trago.", "resaltar": "el trago."},
                ],
            },
            {
                "escena": 2,
                "hablante": "cliente",
                "texto": "¡Socio, ayúdame! Traduje mi libro con IA y parece manual de microondas. ¡Me lo rechazaron!",
                "golpes": [
                    {"texto": "¡Socio, ayúdame!", "resaltar": "ayúdame!"},
                    {"texto": "Traduje mi libro con IA", "resaltar": "con IA"},
                    {"texto": "y parece manual de microondas.", "resaltar": "microondas."},
                    {"texto": "¡Me lo rechazaron!", "resaltar": "rechazaron!"},
                ],
            },
            {
                "escena": 3,
                "subescena": "vaso",
                "hablante": "socio",
                "texto": "Qué ternura. Sostén mi vaso.",
                "golpes": [
                    {"texto": "Qué ternura.", "resaltar": "ternura."},
                    {"texto": "Sostén mi vaso.", "resaltar": "mi vaso."},
                ],
            },
            {
                "escena": 3,
                "subescena": "maquina",
                "hablante": "socio",
                "texto": "Usar inteligencia artificial a lo bruto es de novatos. El chiste es saber armar la máquina.",
                "golpes": [
                    {"texto": "Usar IA a lo bruto", "resaltar": "a lo bruto"},
                    {"texto": "es de novatos.", "resaltar": "novatos."},
                    {"texto": "El chiste es saber", "resaltar": "saber"},
                    {"texto": "armar la máquina.", "resaltar": "la máquina."},
                ],
            },
            {
                "escena": 4,
                "hablante": "socio",
                "texto": "Otro incendio apagado antes de la segunda ronda. ¿Cuál te apago hoy?",
                "golpes": [
                    {"texto": "Otro incendio apagado", "resaltar": "incendio"},
                    {"texto": "antes de la segunda ronda.", "resaltar": "segunda ronda."},
                    {"texto": "¿Cuál te apago hoy?", "resaltar": "apago hoy?"},
                ],
            },
        ],

        "descolgar_s": 1.55,
        "cortes_actos_s": [4.6, 10.6, 20.2, 24.5],
        "subtitulos": [],
    }


def _revisar_sin_dinero(props: dict[str, Any]) -> list[str]:
    hallazgos: list[str] = []
    for txt in filtro_confidencial._extraer_cadenas(props):
        m = _RE_DINERO.search(txt)
        if m:
            hallazgos.append(f"término de dinero/precio prohibido: '{m.group(0)}'")
    return hallazgos


def _path_mac_herramientas() -> str:
    partes = [
        str(Path.home() / ".local" / "bin"),
        "/usr/local/bin",
        "/opt/homebrew/bin",
        "/usr/bin",
        "/bin",
    ]
    nvm_dir = Path.home() / ".nvm" / "versions" / "node"
    if nvm_dir.is_dir():
        for v in sorted(nvm_dir.iterdir(), reverse=True):
            b = v / "bin"
            if b.is_dir():
                partes.insert(0, str(b))
    actual = os.environ.get("PATH", "")
    return ":".join(partes + ([actual] if actual else []))


def _repartir_golpes(
    golpes: list[dict[str, Any]], inicio_s: float, dur_s: float, hablante: str,
) -> list[dict[str, Any]]:
    """Reparte los golpes de subtítulo (máx. 3–4 palabras) proporcionalmente al peso silábico."""
    if not golpes:
        return []
    pesos = [max(3, len(str(g.get("texto") or "").strip())) for g in golpes]
    total_peso = float(sum(pesos)) or 1.0
    cursor = inicio_s
    salida: list[dict[str, Any]] = []
    for idx, (g, peso) in enumerate(zip(golpes, pesos)):
        frac = (peso / total_peso) * dur_s
        fin = inicio_s + dur_s if idx == len(golpes) - 1 else cursor + frac
        salida.append({
            "texto": str(g.get("texto") or "").strip(),
            "resaltar": str(g.get("resaltar") or "").strip(),
            "hablante": hablante,
            "inicio_s": round(cursor, 2),
            "fin_s": round(max(cursor + 0.25, fin - 0.02), 2),
        })
        cursor = fin
    return salida


# ============================================================================
# DISEÑO SONORO PROCEDURAL (48 kHz, 100% STDLIB, $0)
# ============================================================================

def _add_buf(buf: list[float], start_s: float, samples: list[float], gain: float = 1.0) -> None:
    start_i = max(0, int(round(start_s * SR_MIX)))
    n_buf = len(buf)
    for i, val in enumerate(samples):
        idx = start_i + i
        if idx >= n_buf:
            break
        buf[idx] += val * gain


def _sfx_ring(dur_s: float = 0.52) -> list[float]:
    """Timbre metálico clásico de teléfono retro (440+480 Hz modulado a 20 Hz + armónico campana)."""
    n = int(dur_s * SR_MIX)
    out = [0.0] * n
    for i in range(n):
        t = i / SR_MIX
        env = min(1.0, t / 0.012) * min(1.0, (dur_s - t) / 0.04)
        trem = 0.55 + 0.45 * math.sin(2.0 * math.pi * 20.0 * t)
        bell = (
            0.45 * math.sin(2.0 * math.pi * 440.0 * t)
            + 0.42 * math.sin(2.0 * math.pi * 480.0 * t)
            + 0.22 * math.sin(2.0 * math.pi * 1360.0 * t)
            + 0.14 * math.sin(2.0 * math.pi * 2140.0 * t)
        )
        out[i] = bell * trem * env
    return out


def _sfx_click(dur_s: float = 0.09, freq: float = 950.0) -> list[float]:
    """Clic táctil seco (descolgar auricular / engranaje / palanca)."""
    n = int(dur_s * SR_MIX)
    rng = random.Random(int(freq))
    out = [0.0] * n
    for i in range(n):
        t = i / SR_MIX
        env = math.exp(-t * 48.0)
        tone = math.sin(2.0 * math.pi * freq * t) + 0.5 * math.sin(2.0 * math.pi * (freq * 0.42) * t)
        noise = (rng.random() * 2.0 - 1.0) * 0.45
        out[i] = (tone * 0.65 + noise) * env
    return out


def _sfx_whoosh(dur_s: float = 0.34, pitch_lo: float = 180.0, pitch_hi: float = 920.0) -> list[float]:
    """Barrido suave de aire (whip-pan / sprint corriendo)."""
    n = int(dur_s * SR_MIX)
    rng = random.Random(42)
    out = [0.0] * n
    lp = 0.0
    for i in range(n):
        p = i / max(1, n - 1)
        env = math.sin(math.pi * p) ** 1.35
        cutoff = pitch_lo + (pitch_hi - pitch_lo) * math.sin(math.pi * p)
        alpha = min(0.9, (2.0 * math.pi * cutoff) / SR_MIX)
        raw = rng.random() * 2.0 - 1.0
        lp = lp + alpha * (raw - lp)
        # Resonancia grave sutil acompañando el barrido
        sub = 0.25 * math.sin(2.0 * math.pi * (95.0 + 130.0 * p) * (i / SR_MIX))
        out[i] = (lp * 1.6 + sub) * env
    return out


def _sfx_stamp(dur_s: float = 0.32) -> list[float]:
    """Golpe pesado de sello (sub-impacto + chasquido seco)."""
    n = int(dur_s * SR_MIX)
    rng = random.Random(94)
    out = [0.0] * n
    phase = 0.0
    for i in range(n):
        t = i / SR_MIX
        freq = 128.0 * math.exp(-t * 14.0) + 42.0
        phase += 2.0 * math.pi * freq / SR_MIX
        sub = math.sin(phase) * math.exp(-t * 11.0)
        slap = (rng.random() * 2.0 - 1.0) * math.exp(-t * 52.0) * 0.75
        out[i] = (sub * 0.95 + slap)
    return out


def _sfx_glass_thud(dur_s: float = 0.24) -> list[float]:
    """Vaso apoyándose en mesa de madera con ligero eco de cristal."""
    n = int(dur_s * SR_MIX)
    out = [0.0] * n
    for i in range(n):
        t = i / SR_MIX
        wood = math.sin(2.0 * math.pi * 145.0 * t) * math.exp(-t * 22.0)
        glass = (
            0.35 * math.sin(2.0 * math.pi * 1820.0 * t)
            + 0.22 * math.sin(2.0 * math.pi * 2680.0 * t)
        ) * math.exp(-t * 28.0)
        out[i] = wood * 0.85 + glass
    return out


def _sfx_bell_ding(dur_s: float = 0.75) -> list[float]:
    """Campana metálica limpia y elegante para el resultado `4 IDIOMAS · 3% IA`."""
    n = int(dur_s * SR_MIX)
    out = [0.0] * n
    for i in range(n):
        t = i / SR_MIX
        env = min(1.0, t / 0.005) * math.exp(-t * 5.2)
        bell = (
            0.65 * math.sin(2.0 * math.pi * 880.0 * t)
            + 0.32 * math.sin(2.0 * math.pi * 1760.0 * t)
            + 0.16 * math.sin(2.0 * math.pi * 2640.0 * t)
        )
        out[i] = bell * env
    return out


def _sfx_ice_clink(dur_s: float = 0.45) -> list[float]:
    """Hielos tintineando suavemente en el vaso de whisky."""
    n = int(dur_s * SR_MIX)
    out = [0.0] * n
    hits = [(0.0, 2950.0, 0.55), (0.09, 3680.0, 0.45), (0.19, 3220.0, 0.32)]
    for t0, f0, amp in hits:
        s0 = int(t0 * SR_MIX)
        for i in range(int(0.18 * SR_MIX)):
            if s0 + i >= n:
                break
            t = i / SR_MIX
            env = math.exp(-t * 32.0)
            sig = (
                math.sin(2.0 * math.pi * f0 * t)
                + 0.45 * math.sin(2.0 * math.pi * (f0 * 1.41) * t)
            ) * env * amp
            out[s0 + i] += sig
    return out


def _generar_cama_jazz_noir_y_sfx(
    out_sfx_wav: Path,
    out_bed_wav: Path,
    dur_total: float,
    eventos: dict[str, float],
) -> None:
    """Genera 2 pistas limpias a 48 kHz: (1) SFX puntuales sincronizados y (2) loop bajo jazz-noir."""
    n_total = max(SR_MIX, int(round(dur_total * SR_MIX)))
    sfx_buf = [0.0] * n_total
    bed_buf = [0.0] * n_total

    # 1) SFX sincronizados al milisegundo
    _add_buf(sfx_buf, 0.10, _sfx_ring(0.50), gain=0.46)
    _add_buf(sfx_buf, 0.82, _sfx_ring(0.50), gain=0.46)
    _add_buf(sfx_buf, eventos["descolgar"] - 0.05, _sfx_click(0.09, 1050.0), gain=0.55)
    _add_buf(sfx_buf, eventos["whip_e2"] - 0.06, _sfx_whoosh(0.32), gain=0.48)
    _add_buf(sfx_buf, eventos["sello_94"], _sfx_stamp(0.34), gain=0.72)
    _add_buf(sfx_buf, eventos["vaso_thud"], _sfx_glass_thud(0.24), gain=0.62)
    _add_buf(sfx_buf, eventos["sprint"] - 0.05, _sfx_whoosh(0.45, 160.0, 1100.0), gain=0.52)
    _add_buf(sfx_buf, eventos["palanca"], _sfx_click(0.14, 420.0), gain=0.68)
    for k in range(4):
        _add_buf(sfx_buf, eventos["palanca"] + 0.35 + k * 0.42, _sfx_click(0.08, 720.0 + k * 90.0), gain=0.38)
    _add_buf(sfx_buf, eventos["campana_3"], _sfx_bell_ding(0.75), gain=0.48)
    _add_buf(sfx_buf, eventos["hielos"], _sfx_ice_clink(0.45), gain=0.52)

    # 2) Loop de bajo nocturno jazz-noir (walking bass en Re menor + pad cálido terciopelo + escobilla suave)
    # 92 BPM -> cada negra = 0.6522s
    beat_s = 60.0 / 92.0
    walking_notes = [
        73.42,  # D2
        87.31,  # F2
        110.00, # A2
        98.00,  # G2
        116.54, # Bb2
        110.00, # A2
        98.00,  # G2
        82.41,  # E2
    ]
    # Acordes suaves (Dm9 / Gm7 / A7alt) muy tenues de fondo
    chord_freqs = [
        (146.83, 220.00, 261.63, 329.63),  # Dm9
        (196.00, 233.08, 293.66, 349.23),  # Gm7
    ]
    rng = random.Random(7)
    n_beats = int(dur_total / beat_s) + 2
    for b in range(n_beats):
        t0 = b * beat_s
        f_bass = walking_notes[b % len(walking_notes)]
        s0 = int(t0 * SR_MIX)
        note_len = int(beat_s * 0.96 * SR_MIX)
        for i in range(note_len):
            idx = s0 + i
            if idx >= n_total:
                break
            lt = i / SR_MIX
            # Contrabajo acústico cálido (ataque suave + decaimiento natural)
            env = min(1.0, lt / 0.018) * math.exp(-lt * 3.1)
            bass = (
                0.78 * math.sin(2.0 * math.pi * f_bass * lt)
                + 0.24 * math.sin(2.0 * math.pi * (f_bass * 2.0) * lt)
                + 0.08 * math.sin(2.0 * math.pi * (f_bass * 3.0) * lt)
            ) * env
            # Escobilla jazz ultra sutil en tiempos pares (swing)
            brush = 0.0
            if b % 2 == 1 and lt < 0.085:
                brush = (rng.random() * 2.0 - 1.0) * math.exp(-lt * 38.0) * 0.09
            bed_buf[idx] += bass * 0.58 + brush

        # Pad nocturno terciopelo cada 4 tiempos
        if b % 4 == 0:
            chord = chord_freqs[(b // 4) % len(chord_freqs)]
            pad_len = int(beat_s * 4.0 * SR_MIX)
            for i in range(pad_len):
                idx = s0 + i
                if idx >= n_total:
                    break
                lt = i / SR_MIX
                env = min(1.0, lt / 0.35) * min(1.0, max(0.0, (beat_s * 4.0 - lt) / 0.45))
                chord_val = sum(math.sin(2.0 * math.pi * cf * lt) for cf in chord) / len(chord)
                bed_buf[idx] += chord_val * env * 0.14

    # Fades limpios de entrada (0.25s) y salida (0.95s) en el loop jazz-noir
    fade_in_n = int(0.25 * SR_MIX)
    fade_out_n = int(0.95 * SR_MIX)
    for i in range(min(fade_in_n, n_total)):
        bed_buf[i] *= i / max(1, fade_in_n)
    for i in range(min(fade_out_n, n_total)):
        bed_buf[n_total - 1 - i] *= i / max(1, fade_out_n)

    def _escribir_wav(path: Path, samples: list[float]) -> None:
        pcm = array.array("h", (max(-32767, min(32767, int(v * 32000.0))) for v in samples))
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SR_MIX)
            wf.writeframes(pcm.tobytes())

    _escribir_wav(out_sfx_wav, sfx_buf)
    _escribir_wav(out_bed_wav, bed_buf)


# ============================================================================
# SÍNTESIS MULTI-VOZ + MEZCLA FINAL -14 LUFS
# ============================================================================

def sintetizar_audio_serie(
    props: dict[str, Any],
    out_m4a: Path,
    *,
    voz_socio: str = VOZ_SOCIO_PROVISIONAL,
) -> dict[str, Any]:
    """Sintetiza diálogos nativos (Socio + Cliente teléfono), SFX y cama jazz-noir (-21 dB), master -14 LUFS."""
    dialogos = list(props.get("dialogos") or [])
    if not dialogos:
        return {"ok": False, "motivo": "props sin 'dialogos' para narrar"}

    # Prohibición estricta de Giuseppe (evita cambios de idioma a mitad del video)
    voz_socio_ok = voice_engine.validar_voz_permitida(voz_socio)
    voz_cliente_ok = voice_engine.validar_voz_permitida(VOZ_CLIENTE_TELEFONO)

    env = {**os.environ, "PATH": _path_mac_herramientas()}
    ff = shutil.which("ffmpeg", path=env["PATH"])
    if not ff:
        return {"ok": False, "motivo": "ffmpeg no encontrado en el Mac para masterizar la mezcla"}

    with tempfile.TemporaryDirectory(prefix="serie_v2_voz_") as tmp_s:
        tmp = Path(tmp_s)
        segmentos: list[tuple[Path, float]] = []
        subtitulos_sync: list[dict[str, Any]] = []

        # Escena 1 abre con 1.48s de RING-RING! puro (portada viva, cero voz encima del titular)
        descolgar_s = 1.48
        cursor = descolgar_s + 0.14
        tiempos_dialogo: list[dict[str, Any]] = []

        for idx, dlg in enumerate(dialogos):
            hablante = str(dlg.get("hablante") or "socio").strip().lower()
            texto_crudo = str(dlg.get("texto") or "").strip()
            texto_voz = voice_engine.limpiar_para_locucion(texto_crudo)

            if hablante == "cliente":
                cfg_d = {"VOICE_NAME": voz_cliente_ok, "VOICE_RATE": VOZ_CLIENTE_RATE, "VOICE_PITCH": "+0Hz"}
                rate_use, pitch_use = VOZ_CLIENTE_RATE, "+0Hz"
                filtro_seg = hp_worker.FILTRO_TELEFONO_CLIENTE
            else:
                cfg_d = {"VOICE_NAME": voz_socio_ok, "VOICE_RATE": "+0%", "VOICE_PITCH": VOZ_SOCIO_PITCH}
                rate_use, pitch_use = "+0%", VOZ_SOCIO_PITCH
                filtro_seg = hp_worker.FILTRO_BARITONO_NOCTURNO

            mp3_seg = tmp / f"dlg_{idx:02d}.mp3"
            wav_seg = tmp / f"dlg_{idx:02d}.wav"
            mp3_bytes, _ = voice_engine.sintetizar_edge_con_marcas(
                texto_voz, cfg_d, rate_override=rate_use, pitch_override=pitch_use,
            )
            mp3_seg.write_bytes(mp3_bytes)

            # Recorte quirúrgico de silencios muertos + filtro individual (barítono o teléfono) a 48 kHz mono
            af_trim = (
                "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,"
                "areverse,silenceremove=start_periods=1:start_silence=0.06:start_threshold=-45dB,areverse,"
                + filtro_seg
            )
            subprocess.run(
                [ff, "-y", "-v", "error", "-i", str(mp3_seg), "-af", af_trim,
                 "-ar", str(SR_MIX), "-ac", "1", "-c:a", "pcm_s16le", str(wav_seg)],
                check=True, capture_output=True, timeout=35, env=env,
            )

            with wave.open(str(wav_seg), "rb") as wf:
                dur = wf.getnframes() / float(wf.getframerate() or SR_MIX)

            # Dejar respiro visual para el sprint corriendo entre "Sostén mi vaso" y "Usar IA a lo bruto"
            if dlg.get("subescena") == "maquina":
                cursor += 1.55

            inicio_s = round(cursor, 2)
            fin_s = round(cursor + dur, 2)
            segmentos.append((wav_seg, inicio_s))
            tiempos_dialogo.append({**dlg, "inicio_s": inicio_s, "fin_s": fin_s, "dur_s": round(dur, 2)})

            golpes = list(dlg.get("golpes") or [{"texto": texto_crudo, "resaltar": ""}])
            subtitulos_sync.extend(_repartir_golpes(golpes, inicio_s, dur, hablante))

            pausa = 0.28 if idx in (0, 1, 3) else 0.22
            cursor = fin_s + pausa

        # Calcular fronteras exactas de las 4 escenas + 1.5s de outro limpio con og-logo.png
        t1 = round(tiempos_dialogo[0]["fin_s"] + 0.16, 2)
        t2 = round(tiempos_dialogo[1]["fin_s"] + 0.22, 2)
        t3 = round(tiempos_dialogo[3]["fin_s"] + 0.30, 2)
        t_outro = round(tiempos_dialogo[-1]["fin_s"] + 0.35, 2)
        dur_total = round(t_outro + 1.50, 2)

        dur_e3 = max(4.0, t3 - t2)
        t3b = t2 + dur_e3 * 0.24
        t3c = t2 + dur_e3 * 0.44
        t3d = t2 + dur_e3 * 0.74

        eventos_sfx = {
            "descolgar": descolgar_s,
            "whip_e2": t1,
            "sello_94": t1 + (t2 - t1) * 0.45,
            "vaso_thud": t2 + (t3b - t2) * 0.56,
            "sprint": t3b,
            "palanca": t3c + 0.18,
            "campana_3": t3d + 0.04,
            "hielos": t3 + 0.42,
        }

        voz_wav = tmp / "voces_mix.wav"
        sfx_wav = tmp / "sfx_mix.wav"
        bed_wav = tmp / "jazz_noir_bed.wav"

        # Ensamblar pista de voces sincronizadas
        inputs = []
        filtros = []
        etiquetas = []
        for idx, (wpath, inicio_s) in enumerate(segmentos):
            inputs.extend(["-i", str(wpath)])
            delay_ms = max(0, int(round(inicio_s * 1000)))
            filtros.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms}[a{idx}]")
            etiquetas.append(f"[a{idx}]")
        filtros.append(
            f"{''.join(etiquetas)}amix=inputs={len(segmentos)}:normalize=0:dropout_transition=0,"
            f"apad=whole_dur={dur_total:.3f}[vout]"
        )
        subprocess.run(
            [ff, "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filtros),
             "-map", "[vout]", "-t", f"{dur_total:.3f}", "-ar", str(SR_MIX), "-ac", "1", "-c:a", "pcm_s16le", str(voz_wav)],
            check=True, capture_output=True, timeout=45, env=env,
        )

        _generar_cama_jazz_noir_y_sfx(sfx_wav, bed_wav, dur_total, eventos_sfx)

        # Mezcla final: Voces al frente + SFX claros (-5 dB) + Jazz-noir bass (-21 dB) -> Master -14 LUFS
        out_m4a.parent.mkdir(parents=True, exist_ok=True)
        filtro_final = (
            "[0:a]volume=1.0[voz];"
            "[1:a]volume=0.58[sfx];"
            "[2:a]volume=-21dB[bed];"
            "[voz][sfx][bed]amix=inputs=3:duration=first:normalize=0,"
            "loudnorm=I=-14:TP=-1.0:LRA=9[mix]"
        )
        subprocess.run(
            [ff, "-y", "-v", "error", "-i", str(voz_wav), "-i", str(sfx_wav), "-i", str(bed_wav),
             "-filter_complex", filtro_final, "-map", "[mix]",
             "-t", f"{dur_total:.3f}", "-ar", str(SR_MIX), "-ac", "2", "-c:a", "aac", "-b:a", "192k", str(out_m4a)],
            check=True, capture_output=True, timeout=45, env=env,
        )

    props_sync = dict(props)
    props_sync["descolgar_s"] = round(descolgar_s, 2)
    props_sync["cortes_actos_s"] = [t1, t2, t3, t_outro]
    props_sync["subtitulos"] = subtitulos_sync
    props_sync["duracionFrames"] = int(round(dur_total * FPS))

    return {
        "ok": True,
        "voz_socio": voz_socio_ok,
        "voz_cliente": voz_cliente_ok,
        "audio": str(out_m4a),
        "duracion_s": round(dur_total, 2),
        "frames": props_sync["duracionFrames"],
        "props_sync": props_sync,
        "cortes_actos_s": props_sync["cortes_actos_s"],
    }


def _render_fallback_mac(
    props: dict[str, Any],
    out_dir: Path,
    *,
    audio_path: Path | None = None,
    nombre_mp4: str = "episodio_01_piloto_v2.mp4",
    nombre_cover: str = "cover_piloto_01_v2.jpg",
    nombre_medio: str = "frame_medio.jpg",
    frame_medio_idx: int = 510,
) -> dict[str, Any]:
    """Fallback local al Mac (Remotion --sequence PNG + ffmpeg libx264) si la HP GPU está apagada."""
    t0 = time.monotonic()
    env = {**os.environ, "PATH": _path_mac_herramientas()}
    npx = shutil.which("npx", path=env["PATH"])
    ff = shutil.which("ffmpeg", path=env["PATH"])
    if not npx or not ff:
        return {"ok": False, "motor": "mac_fallback", "motivo": "Faltan npx o ffmpeg en el Mac."}

    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="serie_mac_") as tmp_s:
        tmp = Path(tmp_s)
        props_file = tmp / "props.json"
        frames_dir = tmp / "frames"
        props_file.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")

        cmd = [
            npx, "remotion", "render", "SerieSocio", str(frames_dir),
            "--sequence", "--image-format=png",
            f"--props={props_file}",
            "--browser-executable=/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "--is-production=false", "--gl=swiftshader", "--concurrency=1",
        ]
        proc = subprocess.run(cmd, cwd=str(VIDEO_LOGO_DIR), capture_output=True, text=True, timeout=1800, env=env)
        if proc.returncode != 0:
            return {"ok": False, "motor": "mac_fallback", "motivo": "Falló Remotion en Mac", "stderr": (proc.stderr or proc.stdout)[-500:]}

        pngs = sorted(frames_dir.glob("*.png"))
        if not pngs:
            return {"ok": False, "motor": "mac_fallback", "motivo": "Remotion no generó frames PNG en Mac"}

        first = pngs[0]
        base = first.stem
        prefix, num_txt = base.rsplit("-", 1)
        pattern = str(frames_dir / f"{prefix}-%0{len(num_txt)}d.png")
        start_num = int(num_txt)

        cover_out = out_dir / nombre_cover
        medio_out = out_dir / nombre_medio
        mp4_out = out_dir / nombre_mp4

        medio_src = pngs[min(len(pngs) - 1, max(0, frame_medio_idx))]
        subprocess.run([ff, "-y", "-v", "error", "-i", str(first), "-q:v", "2", str(cover_out)], check=True, env=env)
        subprocess.run([ff, "-y", "-v", "error", "-i", str(medio_src), "-q:v", "2", str(medio_out)], check=True, env=env)

        ff_cmd = [ff, "-y", "-v", "error", "-framerate", str(FPS), "-start_number", str(start_num), "-i", pattern]
        if audio_path and audio_path.is_file():
            ff_cmd.extend(["-i", str(audio_path)])
        ff_cmd.extend(["-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p"])
        if audio_path and audio_path.is_file():
            ff_cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest"])
        ff_cmd.extend(["-movflags", "+faststart", str(mp4_out)])
        subprocess.run(ff_cmd, check=True, env=env)

        return {
            "ok": True,
            "motor": "mac_fallback",
            "codec": "libx264",
            "frames": len(pngs),
            "duracion_s": round(time.monotonic() - t0, 2),
            "mp4": str(mp4_out),
            "cover": str(cover_out),
            "frame_medio": str(medio_out),
        }


def producir_episodio(
    props: dict[str, Any],
    out_dir: Path,
    *,
    nombre_mp4: str = "episodio_01_piloto_v2.mp4",
    nombre_cover: str = "cover_piloto_01_v2.jpg",
    nombre_medio: str = "frame_medio.jpg",
    voz_socio: str = VOZ_SOCIO_PROVISIONAL,
    con_voz: bool = True,
    forzar_mac: bool = False,
    vision_offline: bool = False,
) -> dict[str, Any]:
    """Ejecuta el pipeline completo (confidencialidad -> voz+SFX -> HP-first/Mac -> Vision Gate)."""
    out_path = Path(out_dir).expanduser().resolve()
    out_path.mkdir(parents=True, exist_ok=True)

    # 1) Blindaje de confidencialidad (0 tokens) — ABORTA antes de gastar nada
    filtro_confidencial.validar_o_abortar(props)
    errores_dinero = _revisar_sin_dinero(props)
    if errores_dinero:
        raise ValueError("PROHIBIDO DINERO/PRECIOS: " + "; ".join(errores_dinero))

    # 2) Voz multi-actor + SFX + cama jazz-noir (-21 dB) + sincronía de escenas
    props_final = dict(props)
    audio_file: Path | None = None
    info_voz: dict[str, Any] = {"ok": False, "omitida": not con_voz}
    if con_voz:
        audio_target = out_path / "locucion_piloto_v2.m4a"
        info_voz = sintetizar_audio_serie(props_final, audio_target, voz_socio=voz_socio)
        if not info_voz.get("ok"):
            return {"ok": False, "paso": "voz", "motivo": info_voz.get("motivo", "error_voz")}
        props_final = info_voz["props_sync"]
        audio_file = audio_target

    # Guardar props finales para trazabilidad
    (out_path / "episodio_props.json").write_text(
        json.dumps(props_final, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Frame medio: aterrizado justo en Cut 3D cuando los 4 libros + sello `4 IDIOMAS · 3% IA` brillan
    total_frames = int(props_final.get("duracionFrames") or 780)
    cortes = props_final.get("cortes_actos_s") or [4.6, 10.6, 20.2, 24.5]
    t2, t3 = float(cortes[1]), float(cortes[2])
    medio_s = t2 + (t3 - t2) * 0.84
    frame_medio_idx = min(total_frames - 90, max(30, int(round(medio_s * FPS))))

    # 3) Render HP-first (timeout 2s) con fallback automático al Mac
    render_res: dict[str, Any]
    hp_online = (not forzar_mac) and hp_worker.hp_disponible(timeout=2.0)
    if hp_online:
        render_res = hp_worker.render_serie_remoto(
            props_final,
            out_path,
            audio_path=audio_file,
            composicion="SerieSocio",
            nombre_mp4=nombre_mp4,
            nombre_cover=nombre_cover,
            nombre_medio=nombre_medio,
            frame_medio_idx=frame_medio_idx,
        )
        if not render_res.get("ok") and render_res.get("fallback_mac"):
            render_res_mac = _render_fallback_mac(
                props_final,
                out_path,
                audio_path=audio_file,
                nombre_mp4=nombre_mp4,
                nombre_cover=nombre_cover,
                nombre_medio=nombre_medio,
                frame_medio_idx=frame_medio_idx,
            )
            render_res_mac["hp_fallback_motivo"] = render_res.get("motivo", "")
            render_res = render_res_mac
    else:
        render_res = _render_fallback_mac(
            props_final,
            out_path,
            audio_path=audio_file,
            nombre_mp4=nombre_mp4,
            nombre_cover=nombre_cover,
            nombre_medio=nombre_medio,
            frame_medio_idx=frame_medio_idx,
        )
        if not forzar_mac:
            render_res["hp_fallback_motivo"] = "hp_apagada_o_timeout_2s"

    if not render_res.get("ok"):
        return {"ok": False, "paso": "render", "render": render_res, "voz": info_voz}

    # 4) Vision Gate sobre cover (frame 0) + frame medio
    gate = vision_gate.evaluar_render(
        Path(render_res["cover"]),
        Path(render_res["frame_medio"]),
        offline=vision_offline,
    )
    (out_path / "vision_gate_report.json").write_text(
        json.dumps(gate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    return {
        "ok": bool(gate.get("aprobado")),
        "publicado": False,
        "modo_preview": True,
        "motor_render": render_res.get("motor"),
        "codec": render_res.get("codec"),
        "voz_socio": info_voz.get("voz_socio", voz_socio),
        "voz_cliente": info_voz.get("voz_cliente", VOZ_CLIENTE_TELEFONO),
        "mp4": render_res.get("mp4"),
        "cover": render_res.get("cover"),
        "frame_medio": render_res.get("frame_medio"),
        "duracion_s": info_voz.get("duracion_s", round(total_frames / FPS, 2)),
        "vision_gate": gate,
        "render": render_res,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Renderizador HP-First de SerieSocio v2 (modo preview, SIN publicar).")
    ap.add_argument("--piloto-01", action="store_true", help="Renderiza el Episodio Piloto #01 v2 (Caso #01).")
    ap.add_argument("--props", default="", help="Archivo JSON alternativo de props para SerieSocio.")
    ap.add_argument("--out", default=str(PREVIEW_PILOTO_01_DIR), help="Carpeta destino del preview.")
    ap.add_argument("--nombre-mp4", default="episodio_01_piloto_v2.mp4", help="Nombre del archivo MP4 final.")
    ap.add_argument("--nombre-cover", default="cover_piloto_01_v2.jpg", help="Nombre de la portada JPG Frame 0.")
    ap.add_argument("--voz-socio", default=VOZ_SOCIO_PROVISIONAL, help="Voz nativa española para El Socio (prohibido Giuseppe).")
    ap.add_argument("--modo-anuncio", action="store_true", help="Cambia cigarrillo/trago por taza de café.")
    ap.add_argument("--sin-voz", action="store_true", help="Renderiza sin locución (solo pruebas visuales).")
    ap.add_argument("--forzar-mac", action="store_true", help="Omite la HP y renderiza directo en el Mac.")
    ap.add_argument("--vision-offline", action="store_true", help="Vision Gate solo determinista (0 tokens).")
    args = ap.parse_args(argv)

    if args.props:
        props = json.loads(Path(args.props).read_text(encoding="utf-8"))
        if args.modo_anuncio:
            props["modo_anuncio"] = True
    else:
        props = episodio_piloto_01_props(modo_anuncio=args.modo_anuncio)

    res = producir_episodio(
        props,
        Path(args.out),
        nombre_mp4=args.nombre_mp4,
        nombre_cover=args.nombre_cover,
        voz_socio=args.voz_socio,
        con_voz=not args.sin_voz,
        forzar_mac=args.forzar_mac,
        vision_offline=args.vision_offline,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
