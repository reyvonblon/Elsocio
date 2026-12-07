#!/usr/bin/env python3
"""Orquestador del Motor de Reels v2 (`SerieSocio.tsx`) — HP-First con fallback automático al Mac.

Pipeline completo (modo preview, NUNCA publica en IG/FB):
  1. Blindaje confidencial (0 tokens): `filtro_confidencial.validar_o_abortar(props)` + sin precios/monedas.
  2. Locución humana (`voice_engine.py`, Giuseppe Multilingual +4% + master -14 LUFS + diseño sonoro)
     sincronizada a los 4 actos de `SerieSocio.tsx`.
  3. Render **HP-First** (patrón `llm_router.py`):
     - Comprueba la HP GPU (`192.168.1.40`) con timeout rápido de 2s.
     - Si responde, delega TODO el render de Remotion + ensamblaje MP4 (`h264_nvenc`) + portada
       `cover_piloto_01.jpg` (Frame 0) + `frame_medio.jpg` a `D:\\ElSocioWorker` en la HP.
     - Solo si la HP está apagada o inalcanzable hace fallback automático al Mac.
  4. Vision Gate (`vision_gate.py`): valida `cover_piloto_01.jpg` y `frame_medio.jpg` antes de aprobar.

Uso CLI:
    python3 scripts/render_serie_socio.py --piloto-01 --out redes/previews/piloto_01
    python3 scripts/render_serie_socio.py --props episodio.json --out redes/previews/ep_02
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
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
PREVIEW_PILOTO_01_DIR = PROJECT_ROOT / "redes" / "previews" / "piloto_01"
FPS = 30

# Bloqueo estricto de dinero/precios/pasarelas (permite métricas técnicas de caso como '4 idiomas' o '3% IA')
_RE_DINERO = re.compile(
    r"(?:\$\s*\d|\b(?:cop|usd|eur|pesos|dolares|dólares|euros|tarifa|precio|cotizacion|cotización|"
    r"anticipo|abono|nequi|bancolombia|pse|link de pago|transferencia|consignar)\b)",
    re.IGNORECASE,
)


def episodio_piloto_01_props(*, modo_anuncio: bool = False) -> dict[str, Any]:
    """Guion y props del Episodio Piloto #01 (Caso #01: libro en 4 idiomas, máx. 3% IA)."""
    return {
        "episodio_id": "piloto-01",
        "caso_id": "libro-4-idiomas",
        "nicho": "editorial-libros-kdp",
        "escenario": "terraza-nocturna",
        "color_fondo": "carbon",
        "modo_anuncio": bool(modo_anuncio),
        "duracionFrames": 810,  # 27.0s @ 30fps (se recalibra a la voz real entre 25 y 28s)

        # Acto 1 (0–3s) — Portada obligatoria en Frame 0 (opacity: 1)
        "badge_alerta": "CASO #01 · 00:00",
        "titular_portada": "Me llamaron a medianoche por un libro",
        "palabra_resaltada": "medianoche",
        "subtitulo_portada": "Cuatro idiomas. Una sola oportunidad.",
        "alerta_titulo": "ALERTA ROJA",
        "alerta_detalle": "Manuscrito rechazado · 94% IA",

        # Acto 2 (3–8s) — Caos del cliente anonimizado
        "caos_etiqueta": "EL DESASTRE DEL CLIENTE",
        "caos_metrica": "94% IA",
        "caos_sello": "RECHAZADO",
        "caos_detalle": "Traducción genérica, sin alma y bloqueada antes de salir.",
        "caos_chips": ["INGLÉS?", "FRANCÉS?", "PORTUGUÉS?", "ALEMÁN?"],

        # Acto 3 (8–21s) — El Socio opera la plataforma + resultado golpeando en pantalla
        "plataforma_titulo": "EL SOCIO · MOTOR EDITORIAL",
        "nodos": [
            {"id": "01", "etiqueta": "ORIGINAL ES", "detalle": "Estructura y tono preservados", "activo_en_s": 8.6},
            {"id": "02", "etiqueta": "4 IDIOMAS", "detalle": "EN · FR · PT · DE en paralelo", "activo_en_s": 10.6},
            {"id": "03", "etiqueta": "HUMANIZACIÓN", "detalle": "Cadencia editorial sin huella de IA", "activo_en_s": 12.6},
            {"id": "04", "etiqueta": "AUDITORÍA", "detalle": "Validación ZeroGPT y GPTZero", "activo_en_s": 14.5},
        ],
        "resultado_eyebrow": "ENTREGA VERIFICADA",
        "resultado_grande": "4 IDIOMAS",
        "resultado_secundario": "MÁX. 3% IA",
        "resultado_chips": ["EN ✓", "FR ✓", "PT ✓", "DE ✓"],

        # Acto 4 (21–27s) — Remate ácido estilo Lucifer + CTA corto + cierre limpio 1.5s con og-logo.png
        "remate_texto": "Seguir improvisando desgasta más que llamar a quien sí sabe.",
        "remate_resaltado": "quien sí sabe",
        "cta_corto": "Escríbenos tu caso por DM",
        "handle": "@elsociotuia",

        # Subtítulos + líneas habladas (4 actos, ADN hablado de Raymond + filo Lucifer)
        "cortes_actos_s": [3.0, 8.0, 21.0, 25.5],
        "subtitulos": [
            {
                "texto": "Me llamaron a medianoche por un libro en 4 idiomas.",
                "resaltar": "medianoche",
                "inicio_s": 0.15,
                "fin_s": 3.0,
            },
            {
                "texto": "Les entregaron un desastre marcado 94% IA.",
                "resaltar": "94% IA",
                "inicio_s": 3.1,
                "fin_s": 5.8,
            },
            {
                "texto": "Prosa robótica, meses tirados y lanzamiento frenado.",
                "resaltar": "robótica",
                "inicio_s": 5.85,
                "fin_s": 8.0,
            },
            {
                "texto": "Abrí la consola de El Socio y tomamos el control.",
                "resaltar": "El Socio",
                "inicio_s": 8.2,
                "fin_s": 11.4,
            },
            {
                "texto": "Inglés, francés, portugués y alemán con pulso humano real.",
                "resaltar": "pulso humano",
                "inicio_s": 11.5,
                "fin_s": 15.2,
            },
            {
                "texto": "Auditado capítulo a capítulo hasta quedar en máx. 3% IA.",
                "resaltar": "3% IA",
                "inicio_s": 15.3,
                "fin_s": 20.8,
            },
            {
                "texto": "Seguir improvisando desgasta más que llamar a quien sí sabe.",
                "resaltar": "quien sí sabe",
                "inicio_s": 21.1,
                "fin_s": 24.3,
            },
            {
                "texto": "Escríbenos tu caso por DM.",
                "resaltar": "DM",
                "inicio_s": 24.35,
                "fin_s": 25.5,
            },
        ],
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


def sintetizar_audio_serie(props: dict[str, Any], out_m4a: Path) -> dict[str, Any]:
    """Sintetiza la voz humana neuronal por líneas y sincroniza `subtitulos`, `cortes_actos_s` y `duracionFrames`."""
    subs = list(props.get("subtitulos") or [])
    if not subs:
        return {"ok": False, "motivo": "props sin subtítulos/líneas para narrar"}

    cfg_voz = voice_engine.cargar_config_voz()
    proveedor = voice_engine.elegir_proveedor(cfg_voz)
    if proveedor != "edge_neural":
        # En serie v2 priorizamos siempre la voz oficial aprobada (Giuseppe Multilingual) si no hay override
        proveedor = "edge_neural"
    voz = (cfg_voz.get("VOICE_NAME") or voice_engine.VOZ_EDGE_DEFECTO).strip()
    rate_base = (cfg_voz.get("VOICE_RATE") or "+4%").strip()
    pitch_base = (cfg_voz.get("VOICE_PITCH") or "+0Hz").strip()

    env = {**os.environ, "PATH": _path_mac_herramientas()}
    ff = shutil.which("ffmpeg", path=env["PATH"])
    if not ff:
        return {"ok": False, "motivo": "ffmpeg no encontrado en el Mac para masterizar la voz"}

    with tempfile.TemporaryDirectory(prefix="serie_voz_") as tmp_s:
        tmp = Path(tmp_s)
        segmentos: list[tuple[Path, float]] = []
        cursor = 0.16
        nuevos_subs: list[dict[str, Any]] = []

        for idx, sub in enumerate(subs):
            texto_crudo = str(sub.get("texto") or "").strip()
            texto_voz = texto_crudo.replace("máx.", "máximo").replace("Máx.", "Máximo").replace("DM", "mensaje directo")
            texto_voz = voice_engine.limpiar_para_locucion(texto_voz)

            # Cadencia dramática en 4 actos: acto 1 firme, acto 2 ágil, acto 3 preciso, acto 4 pausa seca
            delta = 0 if idx == 0 else (3 if idx in (1, 2) else (1 if idx in (3, 4, 5) else -5))
            rate = voice_engine.ajustar_rate_relativo(rate_base, delta)

            mp3_seg = tmp / f"seg_{idx:02d}.mp3"
            wav_seg = tmp / f"seg_{idx:02d}.wav"
            mp3_bytes, _ = voice_engine.sintetizar_edge_con_marcas(
                texto_voz, cfg_voz, rate_override=rate, pitch_override=pitch_base
            )
            mp3_seg.write_bytes(mp3_bytes)

            # Convertir a PCM 24kHz mono y recortar silencios largos de cola/inicio
            subprocess.run(
                [ff, "-y", "-v", "error", "-i", str(mp3_seg),
                 "-af", "silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB,"
                        "areverse,silenceremove=start_periods=1:start_silence=0.08:start_threshold=-45dB,areverse",
                 "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(wav_seg)],
                check=True, capture_output=True, timeout=30, env=env,
            )
            import wave as _wave

            def _dur_wav(p: Path) -> float:
                with _wave.open(str(p), "rb") as wf:
                    rate_hz = wf.getframerate() or 24000
                    return wf.getnframes() / float(rate_hz)

            dur = _dur_wav(wav_seg)
            if dur <= 0.15:
                # Si silenceremove recortó de más, decodificar sin recorte
                subprocess.run(
                    [ff, "-y", "-v", "error", "-i", str(mp3_seg),
                     "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(wav_seg)],
                    check=True, capture_output=True, timeout=30, env=env,
                )
                dur = _dur_wav(wav_seg)

            inicio_s = round(cursor, 2)
            fin_s = round(cursor + dur, 2)
            nuevos_subs.append({**sub, "inicio_s": inicio_s, "fin_s": fin_s})
            segmentos.append((wav_seg, inicio_s))

            # Pausa natural entre líneas (ligeramente más marcada al cambiar de acto)
            pausa = 0.34 if idx in (0, 2, 5) else (0.28 if idx == 6 else 0.18)
            cursor += dur + pausa

        # Total del video = fin de locución + 1.5s de cierre limpio con og-logo.png (mín. 25s, máx. 28.5s)
        fin_voz = nuevos_subs[-1]["fin_s"]
        inicio_logo = max(23.5, fin_voz + 0.35)
        dur_total = min(28.5, max(25.0, inicio_logo + 1.5))
        inicio_logo = round(dur_total - 1.5, 2)

        # Cortes de actos sincronizados al audio real:
        #   Acto 1 termina al terminar la línea 0 (~3.0s)
        #   Acto 2 termina al terminar la línea 2 (~8.0s)
        #   Acto 3 termina al terminar la línea 5 (~21.0s)
        #   Acto 4 termina con 1.5s de logo final
        corte1 = round(max(2.6, nuevos_subs[0]["fin_s"] + 0.15), 2)
        corte2 = round(max(corte1 + 3.2, nuevos_subs[min(2, len(nuevos_subs) - 1)]["fin_s"] + 0.18), 2)
        corte3 = round(max(corte2 + 8.0, nuevos_subs[min(5, len(nuevos_subs) - 1)]["fin_s"] + 0.2), 2)
        if corte3 > inicio_logo - 2.6:
            corte3 = round(inicio_logo - 2.6, 2)

        # Recalibrar tiempos de activación de los nodos del Acto 3 dentro de [corte2, corte3]
        nodos = list(props.get("nodos") or [])
        if nodos:
            span_nodos = max(4.0, (corte3 - corte2) * 0.56)
            paso = span_nodos / max(1, len(nodos))
            for i_n, nd in enumerate(nodos):
                nd["activo_en_s"] = round(corte2 + 0.45 + i_n * paso, 2)

        # Ensamblar pista de voz única en PCM 24kHz y mezclar con diseño sonoro sutil (-14 LUFS)
        voz_wav = tmp / "voz_completa.wav"
        sfx_wav = tmp / "sfx_cama.wav"

        inputs = []
        filtros = []
        etiquetas = []
        for idx, (wpath, inicio_s) in enumerate(segmentos):
            inputs.extend(["-i", str(wpath)])
            delay_ms = max(0, int(round(inicio_s * 1000)))
            filtros.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms}[a{idx}]")
            etiquetas.append(f"[a{idx}]")
        filtros.append(f"{''.join(etiquetas)}amix=inputs={len(segmentos)}:normalize=0:dropout_transition=0,apad=whole_dur={dur_total:.3f}[vout]")

        subprocess.run(
            [ff, "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filtros),
             "-map", "[vout]", "-t", f"{dur_total:.3f}", "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(voz_wav)],
            check=True, capture_output=True, timeout=45, env=env,
        )

        voice_engine.generar_diseno_sonoro_wav(sfx_wav, dur_total, [corte1, corte2, corte3], inicio_logo)

        out_m4a.parent.mkdir(parents=True, exist_ok=True)
        # Cadena vocal podcast + ducking sutil de cama SFX + master -14 LUFS
        filtro_mix = (
            f"[0:a]{voice_engine.FILTRO_CADENA_VOZ}[voz];"
            f"[1:a]volume=0.55[sfx];"
            f"[voz][sfx]amix=inputs=2:duration=first:normalize=0,"
            f"{voice_engine.FILTRO_MASTER_LUFS}[mix]"
        )
        subprocess.run(
            [ff, "-y", "-v", "error", "-i", str(voz_wav), "-i", str(sfx_wav),
             "-filter_complex", filtro_mix, "-map", "[mix]",
             "-t", f"{dur_total:.3f}", "-c:a", "aac", "-b:a", "192k", str(out_m4a)],
            check=True, capture_output=True, timeout=45, env=env,
        )

    props_sync = dict(props)
    props_sync["subtitulos"] = nuevos_subs
    props_sync["nodos"] = nodos
    props_sync["cortes_actos_s"] = [corte1, corte2, corte3, inicio_logo]
    props_sync["duracionFrames"] = int(round(dur_total * FPS))

    return {
        "ok": True,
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
    nombre_mp4: str = "episodio_01_piloto.mp4",
    nombre_cover: str = "cover_piloto_01.jpg",
    nombre_medio: str = "frame_medio.jpg",
    frame_medio_idx: int = 450,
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
    nombre_mp4: str = "episodio_01_piloto.mp4",
    nombre_cover: str = "cover_piloto_01.jpg",
    nombre_medio: str = "frame_medio.jpg",
    con_voz: bool = True,
    forzar_mac: bool = False,
    vision_offline: bool = False,
) -> dict[str, Any]:
    """Ejecuta el pipeline completo (confidencialidad -> voz -> HP-first/Mac -> Vision Gate)."""
    out_path = Path(out_dir).expanduser().resolve()
    out_path.mkdir(parents=True, exist_ok=True)

    # 1) Blindaje de confidencialidad (0 tokens) — ABORTA antes de gastar nada
    filtro_confidencial.validar_o_abortar(props)
    errores_dinero = _revisar_sin_dinero(props)
    if errores_dinero:
        raise ValueError("PROHIBIDO DINERO/PRECIOS: " + "; ".join(errores_dinero))

    # 2) Voz humana + sincronía de 4 actos
    props_final = dict(props)
    audio_file: Path | None = None
    info_voz: dict[str, Any] = {"ok": False, "omitida": not con_voz}
    if con_voz:
        audio_target = out_path / "locucion_piloto.m4a"
        info_voz = sintetizar_audio_serie(props_final, audio_target)
        if not info_voz.get("ok"):
            return {"ok": False, "paso": "voz", "motivo": info_voz.get("motivo", "error_voz")}
        props_final = info_voz["props_sync"]
        audio_file = audio_target

    # Guardar props finales para trazabilidad
    (out_path / "episodio_props.json").write_text(
        json.dumps(props_final, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Frame medio: aterrizado justo cuando ya golpeó la tarjeta de resultado en Acto 3 (~60% del video)
    total_frames = int(props_final.get("duracionFrames") or 810)
    cortes = props_final.get("cortes_actos_s") or [3.0, 8.0, 21.0, 25.5]
    medio_s = max(15.2, (float(cortes[1]) + float(cortes[2])) * 0.54)
    frame_medio_idx = min(total_frames - 90, int(round(medio_s * FPS)))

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
        "mp4": render_res.get("mp4"),
        "cover": render_res.get("cover"),
        "frame_medio": render_res.get("frame_medio"),
        "duracion_s": info_voz.get("duracion_s", round(total_frames / FPS, 2)),
        "vision_gate": gate,
        "render": render_res,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Renderizador HP-First de SerieSocio (modo preview, SIN publicar).")
    ap.add_argument("--piloto-01", action="store_true", help="Renderiza el Episodio Piloto #01 (Caso #01).")
    ap.add_argument("--props", default="", help="Archivo JSON alternativo de props para SerieSocio.")
    ap.add_argument("--out", default=str(PREVIEW_PILOTO_01_DIR), help="Carpeta destino del preview.")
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
        con_voz=not args.sin_voz,
        forzar_mac=args.forzar_mac,
        vision_offline=args.vision_offline,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
