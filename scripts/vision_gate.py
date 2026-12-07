#!/usr/bin/env python3
"""Vision Gate para validar renders de Reels (`SerieSocio`) antes de aprobarlos.

Valida SIEMPRE dos frames clave:
  1. `frame_0.jpg` (portada oficial 9:16 que irá a `cover_url` en Meta)
  2. `frame_medio.jpg` (fotograma intermedio del desarrollo / consola de resultados)

Dos capas obligatorias:
  - Capa 1 (0 tokens, determinista): verifica existencia, formato imagen válido, relación 9:16
    (1080×1920), anti-pantalla-negra (luminancia media y desviación estándar sobre píxeles reales
    vía Pillow o `ffmpeg` si Pillow no está en el Python activo) y señal de contraste.
  - Capa 2 (Visión LLM con Claude Vision vía `ANTHROPIC_API_KEY`, opcional `--offline`):
    inspecciona ambos frames en base64 y evalúa:
      * pantalla_negra (debe ser false)
      * portada_visible_frame_0 (debe ser true)
      * legible_en_celular (debe ser true)
      * texto_cortado (debe ser false)
      * aprobado (debe ser true)

Uso CLI:
    python3 scripts/vision_gate.py --frame0 redes/previews/piloto_01/cover_piloto_01.jpg \
                                   --medio  redes/previews/piloto_01/frame_medio.jpg
    python3 scripts/vision_gate.py --frame0 ... --medio ... --offline
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
VISION_MODEL_DEFECTO = "claude-haiku-4-5"

MIN_LUMINANCIA_MEDIA = 12.0     # Frame puramente negro (#000000) o casi negro falla aquí
MIN_DESVIACION_LUMA = 14.0      # Frame plano monocromático sin tipografía/gráficos falla aquí
MIN_PCT_NO_OSCURO = 0.04        # Al menos 4% de píxeles con luminancia > 35 (texto/personaje/cards)


def _path_con_herramientas() -> str:
    partes = [
        str(Path.home() / ".local" / "bin"),
        "/usr/local/bin",
        "/opt/homebrew/bin",
        "/usr/bin",
        "/bin",
    ]
    actual = os.environ.get("PATH", "")
    return ":".join(partes + ([actual] if actual else []))


def _cargar_api_key(cfg: dict[str, str] | None = None) -> str:
    if cfg and cfg.get("ANTHROPIC_API_KEY"):
        return str(cfg["ANTHROPIC_API_KEY"]).strip()
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"].strip()
    env_file = PROJECT_ROOT / ".env"
    if env_file.is_file():
        for linea in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            s = linea.strip()
            if s.startswith("ANTHROPIC_API_KEY="):
                return s.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _dimensiones_imagen(ruta: Path) -> tuple[int, int]:
    """Lee ancho×alto de JPEG o PNG usando solo stdlib (sin requerir Pillow)."""
    data = ruta.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    if data[:2] == b"\xff\xd8":
        i = 2
        n = len(data)
        while i + 9 < n:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            while marker == 0xFF and i + 2 < n:
                i += 1
                marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return int(w), int(h)
            if i + 4 > n:
                break
            seg_len = struct.unpack(">H", data[i + 2:i + 4])[0]
            if seg_len < 2:
                break
            i += 2 + seg_len
    return 0, 0


def _estadisticas_pixeles(ruta: Path) -> dict[str, float]:
    """Calcula luminancia media, desviación estándar y % de píxeles luminosos (PIL o ffmpeg)."""
    try:
        from PIL import Image  # type: ignore
        with Image.open(ruta) as im:
            gray = im.convert("L").resize((180, 320))
            pix = list(gray.getdata())
            n = max(1, len(pix))
            media = sum(pix) / n
            var = sum((p - media) ** 2 for p in pix) / n
            no_oscuros = sum(1 for p in pix if p > 35) / n
            return {
                "luma_media": round(media, 2),
                "luma_std": round(math.sqrt(var), 2),
                "pct_no_oscuro": round(no_oscuros, 4),
            }
    except Exception:
        pass

    # Fallback con ffmpeg (extrae raw gray 90x160 en stdout)
    env = {**os.environ, "PATH": _path_con_herramientas()}
    ff = shutil.which("ffmpeg", path=env["PATH"])
    if ff:
        try:
            proc = subprocess.run(
                [ff, "-v", "error", "-i", str(ruta), "-vf", "scale=90:160,format=gray",
                 "-f", "rawvideo", "pipe:1"],
                capture_output=True, timeout=15, check=True, env=env,
            )
            pix = proc.stdout
            if pix:
                n = len(pix)
                media = sum(pix) / n
                var = sum((p - media) ** 2 for p in pix) / n
                no_oscuros = sum(1 for p in pix if p > 35) / n
                return {
                    "luma_media": round(media, 2),
                    "luma_std": round(math.sqrt(var), 2),
                    "pct_no_oscuro": round(no_oscuros, 4),
                }
        except Exception:
            pass

    return {"luma_media": -1.0, "luma_std": -1.0, "pct_no_oscuro": -1.0}


def verificar_frame_local(ruta: Path, *, etiqueta: str = "frame") -> dict[str, Any]:
    """Verificación determinista (0 tokens) de un frame JPEG/PNG."""
    p = Path(ruta)
    errores: list[str] = []
    if not p.is_file():
        return {"ok": False, "etiqueta": etiqueta, "errores": [f"no existe el archivo: {p}"]}
    tam = p.stat().st_size
    if tam < 1500:
        errores.append(f"archivo demasiado pequeño ({tam} bytes): posible frame corrupto o vacío")

    w, h = _dimensiones_imagen(p)
    if w <= 0 or h <= 0:
        errores.append("no se pudieron leer dimensiones de imagen (JPEG/PNG inválido)")
    else:
        ratio = w / float(h)
        if abs(ratio - (9.0 / 16.0)) > 0.03:
            errores.append(f"aspect ratio fuera de 9:16 ({w}x{h})")

    stats = _estadisticas_pixeles(p)
    luma_m = stats["luma_media"]
    luma_s = stats["luma_std"]
    pct_vis = stats["pct_no_oscuro"]
    if luma_m >= 0:
        if luma_m < MIN_LUMINANCIA_MEDIA or pct_vis < MIN_PCT_NO_OSCURO:
            errores.append(
                f"pantalla negra o casi negra detectada (luma_media={luma_m}, pct_no_oscuro={pct_vis})"
            )
        if luma_s < MIN_DESVIACION_LUMA:
            errores.append(f"frame plano sin contraste visual suficiente (luma_std={luma_s})")

    return {
        "ok": len(errores) == 0,
        "etiqueta": etiqueta,
        "archivo": str(p),
        "bytes": tam,
        "dimensiones": f"{w}x{h}",
        "stats": stats,
        "errores": errores,
    }


def _mime_de(ruta: Path) -> str:
    return "image/png" if ruta.suffix.lower() == ".png" else "image/jpeg"


def llamar_claude_vision(
    frame0: Path,
    frame_medio: Path,
    *,
    api_key: str,
    modelo: str = VISION_MODEL_DEFECTO,
    timeout: int = 45,
) -> dict[str, Any]:
    """Envía `frame_0.jpg` y `frame_medio.jpg` a Claude Vision y devuelve veredicto JSON estricto."""
    b64_0 = base64.b64encode(frame0.read_bytes()).decode("ascii")
    b64_m = base64.b64encode(frame_medio.read_bytes()).decode("ascii")

    prompt = (
        "Eres el auditor visual (Vision Gate) de Reels verticales 9:16 para Instagram de El Socio.\n"
        "Imagen 1 = FRAME 0 (portada obligatoria del Reel).\n"
        "Imagen 2 = FRAME MEDIO (desarrollo / plataforma de resultados).\n\n"
        "Evalúa con rigor si ambos frames pasan para pantalla de celular:\n"
        "1. ¿Hay pantalla negra o fade-in oscuro en Frame 0 o Frame medio?\n"
        "2. ¿La portada en Frame 0 muestra titular grande legible y personaje/escena visible al 100%?\n"
        "3. ¿Todo el texto es legible en un iPhone (alto contraste, sin solapamientos)?\n"
        "4. ¿Hay algún texto cortado en los bordes izquierdo/derecho/superior/inferior?\n\n"
        "Responde ÚNICAMENTE un JSON válido sin markdown ni texto adicional con estas claves exactas:\n"
        '{"pantalla_negra": false, "portada_visible_frame_0": true, "legible_en_celular": true, '
        '"texto_cortado": false, "aprobado": true, "resumen": "...", "hallazgos": []}'
    )

    payload = {
        "model": modelo,
        "max_tokens": 700,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": _mime_de(frame0), "data": b64_0},
                    },
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": _mime_de(frame_medio), "data": b64_m},
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ],
    }

    req = urllib.request.Request(
        ANTHROPIC_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": ANTHROPIC_VERSION,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    texto = ""
    for bloque in data.get("content") or []:
        if bloque.get("type") == "text":
            texto += str(bloque.get("text") or "")

    limpio = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip(), flags=re.IGNORECASE).strip()
    m = re.search(r"\{.*\}", limpio, re.S)
    if not m:
        raise ValueError(f"Claude Vision no devolvió JSON válido: {limpio[:200]}")
    veredicto = json.loads(m.group(0))
    veredicto["_modelo"] = modelo
    veredicto["_usage"] = data.get("usage") or {}
    return veredicto


def evaluar_render(
    frame0: Path,
    frame_medio: Path,
    *,
    offline: bool = False,
    modelo: str = VISION_MODEL_DEFECTO,
    cfg: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Ejecuta Vision Gate completo (capa determinista + Claude Vision si no está offline)."""
    p0 = Path(frame0)
    pm = Path(frame_medio)
    check0 = verificar_frame_local(p0, etiqueta="frame_0")
    checkm = verificar_frame_local(pm, etiqueta="frame_medio")

    errores_locales = list(check0["errores"]) + list(checkm["errores"])
    resultado: dict[str, Any] = {
        "aprobado": False,
        "modo": "offline" if offline else "vision_llm",
        "frame_0": check0,
        "frame_medio": checkm,
        "vision": None,
        "errores": errores_locales,
    }

    if errores_locales:
        return resultado

    if offline:
        resultado["aprobado"] = True
        return resultado

    api_key = _cargar_api_key(cfg)
    if not api_key:
        resultado["errores"].append("falta ANTHROPIC_API_KEY para Vision Gate (usa --offline en pruebas)")
        return resultado

    try:
        veredicto = llamar_claude_vision(p0, pm, api_key=api_key, modelo=modelo)
    except (urllib.error.URLError, ValueError, OSError, json.JSONDecodeError) as exc:
        resultado["errores"].append(f"error llamando Claude Vision: {exc}")
        return resultado

    resultado["vision"] = veredicto
    fallos_vision: list[str] = []
    if veredicto.get("pantalla_negra") is True:
        fallos_vision.append("vision: pantalla negra detectada")
    if veredicto.get("portada_visible_frame_0") is False:
        fallos_vision.append("vision: portada no visible en frame 0")
    if veredicto.get("legible_en_celular") is False:
        fallos_vision.append("vision: texto poco legible en celular")
    if veredicto.get("texto_cortado") is True:
        fallos_vision.append("vision: texto cortado en bordes")
    if veredicto.get("aprobado") is not True:
        fallos_vision.append("vision: rechazado por auditoría visual")

    resultado["errores"].extend(fallos_vision)
    resultado["aprobado"] = len(resultado["errores"]) == 0
    return resultado


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Vision Gate para portada Frame 0 + frame medio de Reels.")
    ap.add_argument("--frame0", required=True, help="Ruta a frame_0.jpg / cover JPG 9:16.")
    ap.add_argument("--medio", required=True, help="Ruta a frame_medio.jpg.")
    ap.add_argument("--offline", action="store_true", help="Solo verificación determinista local (0 tokens).")
    ap.add_argument("--modelo", default=VISION_MODEL_DEFECTO, help="Modelo Claude Vision.")
    ap.add_argument("--out-json", default="", help="Guardar reporte JSON en archivo.")
    args = ap.parse_args(argv)

    res = evaluar_render(Path(args.frame0), Path(args.medio), offline=args.offline, modelo=args.modelo)
    texto = json.dumps(res, ensure_ascii=False, indent=2)
    if args.out_json:
        Path(args.out_json).write_text(texto + "\n", encoding="utf-8")
    print(texto)
    return 0 if res["aprobado"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
