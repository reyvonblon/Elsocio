#!/usr/bin/env python3
"""Renderizador Nativo Ligero estilo ReelSocio en el Galaxy S5 (Pillow + FFmpeg + Voz + SFX).

Soporta:
  - Posts (1080x1350), Historias (1080x1920), Carruseles (1080x1350)
  - Reels hablados (1080x1920 MP4 H.264+AAC) interpretando el storyboard real de `ReelSocio`:
      vistas `palabra`, `dato`, `barras`, `chat`, `bandeja`, `agenda`, `partido`, `lista`, `pieza`, `sello`
    + subtítulo en zona segura superior con palabra clave (`marca`) resaltada
    + micro-animación en 3 fases por bloque y toques sonoros suaves (SFX) entre escenas.

Todo 100% nativo en el Galaxy S5 sin Chrome, Node ni Remotion y con consumo mínimo de RAM.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import textwrap
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ICONO_PATH = PROJECT_ROOT / "panel" / "assets" / "icono-512.png"
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import voz_nativa_s5  # noqa: E402

_LOGO_CACHE: Image.Image | None = None


def _cargar_logo(alto: int = 190) -> Image.Image | None:
    global _LOGO_CACHE
    if _LOGO_CACHE is None and ICONO_PATH.is_file():
        try:
            _LOGO_CACHE = Image.open(str(ICONO_PATH)).convert("RGBA")
        except Exception:
            _LOGO_CACHE = None
    if _LOGO_CACHE is None:
        return None
    w0, h0 = _LOGO_CACHE.size
    ancho = max(1, int(w0 * (alto / max(1, h0))))
    return _LOGO_CACHE.resize((ancho, alto), Image.Resampling.LANCZOS)

FONT_PATHS = {
    "black": "/system/fonts/Roboto-Black.ttf",
    "bold": "/system/fonts/Roboto-Bold.ttf",
    "medium": "/system/fonts/Roboto-Medium.ttf",
    "regular": "/system/fonts/Roboto-Regular.ttf",
    "mono": "/system/fonts/DroidSansMono.ttf",
}

PALETAS = {
    "oscuro": {
        "bg": (12, 12, 16),
        "bg2": (20, 20, 26),
        "card": (24, 25, 32),
        "card2": (34, 35, 44),
        "border": (56, 54, 66),
        "text": (245, 240, 232),
        "muted": (170, 164, 158),
        "accent": (176, 36, 80),
        "accent2": (232, 185, 62),
        "accent_soft": (58, 20, 35),
        "green": (40, 148, 92),
        "green_soft": (24, 58, 42),
        "pill_text": (255, 248, 244),
        "grid": (26, 26, 34),
    },
    "crema": {
        "bg": (244, 239, 230),
        "bg2": (234, 227, 215),
        "card": (255, 252, 247),
        "card2": (244, 238, 228),
        "border": (210, 200, 188),
        "text": (20, 20, 24),
        "muted": (105, 98, 92),
        "accent": (145, 28, 66),
        "accent2": (201, 140, 24),
        "accent_soft": (238, 215, 222),
        "green": (28, 125, 76),
        "green_soft": (214, 238, 224),
        "pill_text": (255, 252, 248),
        "grid": (230, 223, 212),
    },
}


def _font(estilo: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    ruta = FONT_PATHS.get(estilo) or FONT_PATHS["bold"]
    if Path(ruta).is_file():
        try:
            return ImageFont.truetype(ruta, size=size)
        except Exception:
            pass
    for alt in ("/system/fonts/DroidSans-Bold.ttf", "/system/fonts/DroidSans.ttf"):
        if Path(alt).is_file():
            try:
                return ImageFont.truetype(alt, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _wrap_fit(
    draw: ImageDraw.ImageDraw,
    texto: str,
    *,
    estilo: str,
    max_width: int,
    max_height: int,
    start_size: int,
    min_size: int = 24,
    line_spacing_ratio: float = 1.22,
) -> tuple[ImageFont.FreeTypeFont | ImageFont.ImageFont, list[str], int]:
    texto = " ".join((texto or "").strip().split())
    if not texto:
        f = _font(estilo, min_size)
        return f, [""], int(min_size * line_spacing_ratio)

    for size in range(start_size, min_size - 1, -4):
        font = _font(estilo, size)
        bbox_m = draw.textbbox((0, 0), "AgM", font=font)
        avg_w = max(8.0, (bbox_m[2] - bbox_m[0]) / 3.0)
        est_chars = max(10, int(max_width / (avg_w * 0.92)))
        words = texto.split(" ")
        lines: list[str] = []
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip() if cur else w
            bb = draw.textbbox((0, 0), cand, font=font)
            if (bb[2] - bb[0]) <= max_width:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                if len(w) > est_chars + 4:
                    lines.extend(textwrap.wrap(w, width=max(8, est_chars)))
                    cur = ""
                else:
                    cur = w
        if cur:
            lines.append(cur)

        line_h = int(size * line_spacing_ratio)
        if len(lines) * line_h <= max_height:
            return font, lines, line_h

    font = _font(estilo, min_size)
    return font, textwrap.wrap(texto, width=28), int(min_size * line_spacing_ratio)


def _dibujar_fondo_editorial(img: Image.Image, draw: ImageDraw.ImageDraw, pal: dict, variante: int = 0) -> None:
    w, h = img.size
    step = 90
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=pal["grid"], width=1)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=pal["grid"], width=1)

    if variante % 2 == 0:
        draw.rounded_rectangle([w - 260, -90, w + 90, 260], radius=140, outline=pal["accent_soft"], width=4)
        draw.rounded_rectangle([-100, h - 260, 260, h + 100], radius=140, outline=pal["accent_soft"], width=4)
    else:
        draw.rectangle([0, 0, 14, h], fill=pal["accent"])
        draw.rounded_rectangle([w - 210, h - 210, w + 70, h + 70], radius=110, fill=pal["accent_soft"])


def _dibujar_pill(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    texto: str,
    *,
    fill: tuple[int, int, int],
    text_color: tuple[int, int, int],
    font_size: int = 26,
    pad_x: int = 24,
    pad_y: int = 10,
) -> tuple[int, int]:
    f = _font("bold", font_size)
    t = (texto or "EL SOCIO").strip().upper()
    bb = draw.textbbox((0, 0), t, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pw, ph = tw + pad_x * 2, th + pad_y * 2
    draw.rounded_rectangle([x, y, x + pw, y + ph], radius=ph // 2, fill=fill)
    draw.text((x + pad_x, y + pad_y - 3), t, font=f, fill=text_color)
    return pw, ph


def _dibujar_lineas(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    x: int,
    y: int,
    font,
    fill: tuple[int, int, int],
    line_h: int,
) -> int:
    cy = y
    for ln in lines:
        draw.text((x, cy), ln, font=font, fill=fill)
        cy += line_h
    return cy


def _dibujar_footer(draw: ImageDraw.ImageDraw, w: int, h: int, pal: dict, extra: str = "") -> None:
    y_line = h - 118
    draw.line([(84, y_line), (w - 84, y_line)], fill=pal["border"], width=2)
    f_brand = _font("bold", 26)
    f_sub = _font("mono", 22)
    draw.text((84, y_line + 26), "EL SOCIO", font=f_brand, fill=pal["accent"])
    etiqueta = extra or "@elsociotuia"
    bb = draw.textbbox((0, 0), etiqueta, font=f_sub)
    draw.text((w - 84 - (bb[2] - bb[0]), y_line + 28), etiqueta, font=f_sub, fill=pal["muted"])


# --- POST, HISTORIA Y CARRUSEL ---

def render_post(
    frase: str,
    salida: Path,
    *,
    subtexto: str = "",
    badge: str = "EL SOCIO",
    tema: str = "crema",
    nicho: str = "",
    variante: int = 0,
) -> Path:
    pal = PALETAS["oscuro" if tema == "oscuro" else "crema"]
    w, h = 1080, 1350
    img = Image.new("RGB", (w, h), pal["bg"])
    draw = ImageDraw.Draw(img)
    _dibujar_fondo_editorial(img, draw, pal, variante)

    _dibujar_pill(draw, 84, 88, badge or nicho or "EL SOCIO", fill=pal["accent"], text_color=pal["pill_text"])
    card_top, card_bot = 200, h - 165
    draw.rounded_rectangle([72, card_top, w - 72, card_bot], radius=34, fill=pal["card"], outline=pal["border"], width=2)
    draw.rounded_rectangle([110, card_top + 48, 122, card_top + 148], radius=6, fill=pal["accent"])

    max_h_main = 520 if subtexto else 760
    f_main, lines_main, lh_main = _wrap_fit(
        draw, frase, estilo="black", max_width=w - 250, max_height=max_h_main, start_size=76, min_size=40
    )
    y_after = _dibujar_lineas(draw, lines_main, 152, card_top + 52, f_main, pal["text"], lh_main)

    if subtexto:
        f_sub, lines_sub, lh_sub = _wrap_fit(
            draw, subtexto, estilo="regular", max_width=w - 240, max_height=card_bot - y_after - 70, start_size=40, min_size=26
        )
        _dibujar_lineas(draw, lines_sub, 120, y_after + 44, f_sub, pal["muted"], lh_sub)

    _dibujar_footer(draw, w, h, pal, nicho.upper() if nicho else "@elsociotuia")
    salida.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(salida), format="PNG", optimize=True)
    return salida


def render_historia(
    gancho: str,
    salida: Path,
    *,
    subtexto: str = "",
    cierre: str = "Responde esta historia con tu caso",
    badge: str = "HISTORIA",
    tema: str = "oscuro",
    nicho: str = "",
    variante: int = 0,
) -> Path:
    pal = PALETAS["crema" if tema == "crema" else "oscuro"]
    w, h = 1080, 1920
    img = Image.new("RGB", (w, h), pal["bg"])
    draw = ImageDraw.Draw(img)
    _dibujar_fondo_editorial(img, draw, pal, variante)

    _dibujar_pill(draw, 84, 150, badge or nicho or "EL SOCIO", fill=pal["accent"], text_color=pal["pill_text"], font_size=30)
    f_hook, lines_hook, lh_hook = _wrap_fit(
        draw, gancho, estilo="black", max_width=w - 168, max_height=620, start_size=84, min_size=44
    )
    y_after = _dibujar_lineas(draw, lines_hook, 84, 300, f_hook, pal["text"], lh_hook)

    if subtexto:
        box_y = max(y_after + 55, 860)
        box_h = min(460, h - 420 - box_y)
        if box_h > 140:
            draw.rounded_rectangle([84, box_y, w - 84, box_y + box_h], radius=30, fill=pal["card"], outline=pal["border"], width=2)
            f_sub, lines_sub, lh_sub = _wrap_fit(
                draw, subtexto, estilo="medium", max_width=w - 236, max_height=box_h - 70, start_size=44, min_size=28
            )
            _dibujar_lineas(draw, lines_sub, 120, box_y + 42, f_sub, pal["muted"], lh_sub)

    cta = (cierre or "Responde esta historia con tu caso").strip()
    f_cta, lines_cta, lh_cta = _wrap_fit(
        draw, cta, estilo="bold", max_width=w - 240, max_height=150, start_size=36, min_size=26
    )
    cta_y = h - 340
    draw.rounded_rectangle([84, cta_y, w - 84, cta_y + 135], radius=28, fill=pal["accent_soft"], outline=pal["accent"], width=2)
    _dibujar_lineas(draw, lines_cta, 120, cta_y + 34, f_cta, pal["text"], lh_cta)

    _dibujar_footer(draw, w, h, pal, "@elsociotuia")
    salida.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(salida), format="PNG", optimize=True)
    return salida


def render_carrusel(props: dict, out_dir: Path, nombre: str) -> list[Path]:
    laminas = [str(x).strip() for x in (props.get("laminas") or []) if str(x).strip()] or ["El Socio"]
    tema = str(props.get("tema") or "crema")
    pal = PALETAS["oscuro" if tema == "oscuro" else "crema"]
    badge = str(props.get("badge") or "EL SOCIO")
    nicho = str(props.get("nicho") or "")
    variante = int(props.get("variante") or 0)

    total = len(laminas)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob(f"{nombre}_[0-9][0-9].png"):
        old.unlink(missing_ok=True)

    archivos: list[Path] = []
    w, h = 1080, 1350
    for idx, texto in enumerate(laminas, start=1):
        img = Image.new("RGB", (w, h), pal["bg"])
        draw = ImageDraw.Draw(img)
        _dibujar_fondo_editorial(img, draw, pal, variante + idx)

        _dibujar_pill(draw, 84, 88, badge, fill=pal["accent"], text_color=pal["pill_text"])
        num_txt = f"{idx:02d} / {total:02d}"
        f_num = _font("mono", 30)
        bb_n = draw.textbbox((0, 0), num_txt, font=f_num)
        draw.text((w - 84 - (bb_n[2] - bb_n[0]), 98), num_txt, font=f_num, fill=pal["muted"])

        es_portada = idx == 1
        es_cierre = idx == total and total > 1
        fill_card = pal["accent_soft"] if es_cierre else pal["card"]
        border_card = pal["accent"] if (es_portada or es_cierre) else pal["border"]
        draw.rounded_rectangle([72, 200, w - 72, h - 180], radius=34, fill=fill_card, outline=border_card, width=3 if es_portada else 2)

        f_txt, lines, lh = _wrap_fit(
            draw,
            texto,
            estilo="black" if es_portada else "bold",
            max_width=w - 236,
            max_height=760,
            start_size=74 if es_portada else 58,
            min_size=34,
        )
        _dibujar_lineas(draw, lines, 120, 290, f_txt, pal["text"], lh)

        hint = "DESLIZA →" if idx < total else (nicho.upper() if nicho else "ESCRÍBENOS POR DM")
        _dibujar_footer(draw, w, h, pal, hint)

        out_path = out_dir / f"{nombre}_{idx:02d}.png"
        img.save(str(out_path), format="PNG", optimize=True)
        archivos.append(out_path)
    return archivos


# --- VISTAS DE REELSOCIO EN PILLOW (con fases de micro-animación 0, 1, 2) ---

def _ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def _interpolar_dato(desde: str, valor: str, prog: float) -> str:
    """Interpola números suavemente (ej. '12%' -> '68%') durante la entrada."""
    import re as _re
    m_d = _re.search(r"-?\d+(?:\.\d+)?", desde or "")
    m_v = _re.search(r"-?\d+(?:\.\d+)?", valor or "")
    if not m_d or not m_v:
        return valor
    n0 = float(m_d.group(0))
    n1 = float(m_v.group(0))
    cur = n0 + (n1 - n0) * prog
    if "." not in m_v.group(0) and "." not in m_d.group(0):
        txt_num = str(int(round(cur)))
    else:
        txt_num = f"{cur:.1f}"
    return valor[:m_v.start()] + txt_num + valor[m_v.end():]


def _inferir_vista_contexto(frase: str, *, es_gancho: bool = False, es_cierre: bool = False, remate: str = "") -> dict:
    """Construye una vista visual acorde al contexto hablado cuando no viene storyboard explícito."""
    import re as _re
    low = (frase or "").lower()
    if es_cierre:
        return {"k": "sello", "texto": "EL SOCIO", "pie": remate or frase}
    m_num = _re.search(r"(\d+\s*%|\$\s*\d[\d.,]*|\b\d+\s+(?:horas?|minutos?|segundos?|d[ií]as?|correos?|mensajes?|chats?))", low)
    if m_num:
        return {"k": "dato", "valor": m_num.group(1).upper(), "desde": "0", "pie": frase}
    if any(k in low for k in ("whatsapp", "chat", "mensaje", "responde", "contesta", "escribe")):
        return {
            "k": "chat",
            "contacto": "Cliente nuevo",
            "estado": "en línea",
            "mensajes": [
                {"de": "ellos", "texto": "Hola, me das info porfa?"},
                {"de": "socio", "texto": "Claro, aquí tienes las opciones disponibles ahora."},
            ],
        }
    if any(k in low for k in ("correo", "bandeja", "inbox", "sin leer")):
        return {"k": "bandeja", "filas": 5, "sinLeer": 3, "etiqueta": "BANDEJA DE ENTRADA"}
    if any(k in low for k in ("agenda", "cita", "reunion", "horario", "calendario")):
        return {"k": "agenda", "ocupados": [1, 3, 8, 10], "nuevos": [4, 11, 15], "etiqueta": "CITAS EN ORDEN"}
    if any(k in low for k in ("antes", "tarde", "otro lado", "competencia", "pierdes", "lento")):
        return {
            "k": "partido",
            "a": {"titulo": "Sin orden", "pie": "Demora y clientes perdidos"},
            "b": {"titulo": "Con El Socio", "pie": "Respuesta y seguimiento al instante"},
            "gana": "b",
        }
    if es_gancho:
        return {"k": "palabra", "texto": frase}
    return {"k": "lista", "titulo": "EN CONTEXTO", "items": [frase], "marcado": 0}


def _dibujar_subtitulo_superior(
    draw: ImageDraw.ImageDraw,
    frase: str,
    marca: str,
    pal: dict,
    *,
    prog: float,
    voz_prog: float = 1.0,
) -> None:
    """Subtítulo arriba en zona segura sincronizado con el avance real de la voz (`voz_prog`)."""
    if not frase:
        return
    f = _font("bold", 42)
    max_w = 900
    words = frase.split()
    marca_clean = (marca or "").lower().strip(" .,;:!?")
    lines: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    for idx_w, w in enumerate(words):
        cand = " ".join([*(x[1] for x in cur), w])
        bb = draw.textbbox((0, 0), cand, font=f)
        if (bb[2] - bb[0]) <= max_w or not cur:
            cur.append((idx_w, w))
        else:
            lines.append(cur)
            cur = [(idx_w, w)]
    if cur:
        lines.append(cur)

    total_w = max(1, len(words))
    # Índice de palabra alcanzada según el tiempo real hablado
    palabras_dichas = max(1, int(math.ceil(max(0.05, voz_prog) * total_w)))
    y = 248 + int((1.0 - _ease_out(min(1.0, prog * 2.2))) * 14)

    for ln_words in lines[:3]:
        total_txt = " ".join(x[1] for x in ln_words)
        bb_full = draw.textbbox((0, 0), total_txt, font=f)
        x = (1080 - (bb_full[2] - bb_full[0])) // 2
        for idx_w, w in ln_words:
            w_clean = w.lower().strip(" .,;:!?")
            bb_w = draw.textbbox((0, 0), w, font=f)
            ww = bb_w[2] - bb_w[0]
            es_marca = bool(marca_clean) and (w_clean in marca_clean.split() or marca_clean in w_clean)
            ya_dicha = idx_w < palabras_dichas
            activa_ahora = idx_w == min(total_w - 1, palabras_dichas - 1) and voz_prog < 0.96

            if (es_marca and ya_dicha) or (not marca_clean and activa_ahora):
                draw.rounded_rectangle([x - 8, y - 4, x + ww + 8, y + 48], radius=10, fill=pal["accent"])
                draw.text((x, y), w, font=f, fill=pal["pill_text"])
            else:
                col_w = pal["text"] if ya_dicha else pal["muted"]
                draw.text((x, y), w, font=f, fill=col_w)
            sp = draw.textbbox((0, 0), w + " ", font=f)
            x += sp[2] - sp[0]
        y += 56


def _dibujar_icono_pieza(draw: ImageDraw.ImageDraw, pieza_id: str, cx: int, cy: int, size: int, pal: dict) -> None:
    """Dibuja un ícono geométrico limpio representativo de la pieza."""
    r = size // 2
    p = (pieza_id or "ficha").lower()
    draw.rounded_rectangle([cx - r, cy - r, cx + r, cy + r], radius=36, fill=pal["card2"], outline=pal["accent"], width=3)
    if "agenda" in p or "calendario" in p:
        draw.rounded_rectangle([cx - 75, cy - 65, cx + 75, cy + 75], radius=18, outline=pal["text"], width=4)
        draw.rectangle([cx - 75, cy - 65, cx + 75, cy - 30], fill=pal["accent"])
        for row in range(2):
            for col in range(3):
                bx = cx - 48 + col * 38
                by = cy - 8 + row * 34
                fill_b = pal["accent"] if (row == 1 and col == 1) else pal["border"]
                draw.rounded_rectangle([bx, by, bx + 24, by + 22], radius=5, fill=fill_b)
    elif "bandeja" in p or "correo" in p:
        draw.rounded_rectangle([cx - 82, cy - 55, cx + 82, cy + 55], radius=16, outline=pal["text"], width=4)
        draw.line([(cx - 80, cy - 48), (cx, cy + 12), (cx + 80, cy - 48)], fill=pal["accent"], width=5)
    elif "telefono" in p or "pantalla" in p:
        draw.rounded_rectangle([cx - 48, cy - 84, cx + 48, cy + 84], radius=20, outline=pal["text"], width=4)
        draw.rounded_rectangle([cx - 32, cy - 56, cx + 32, cy + 48], radius=8, fill=pal["accent_soft"])
        draw.ellipse([cx - 8, cy + 58, cx + 8, cy + 74], fill=pal["accent"])
    elif "reloj" in p:
        draw.ellipse([cx - 72, cy - 72, cx + 72, cy + 72], outline=pal["text"], width=5)
        draw.line([(cx, cy), (cx, cy - 44)], fill=pal["accent"], width=6)
        draw.line([(cx, cy), (cx + 36, cy + 18)], fill=pal["text"], width=5)
    elif "local" in p or "casa" in p or "edificio" in p:
        draw.polygon([(cx, cy - 78), (cx - 78, cy - 12), (cx + 78, cy - 12)], fill=pal["accent"])
        draw.rectangle([cx - 62, cy - 12, cx + 62, cy + 72], outline=pal["text"], width=4)
        draw.rectangle([cx - 18, cy + 16, cx + 18, cy + 72], fill=pal["accent_soft"], outline=pal["accent"], width=3)
    else:
        draw.rounded_rectangle([cx - 66, cy - 82, cx + 66, cy + 82], radius=16, outline=pal["text"], width=4)
        draw.rectangle([cx - 42, cy - 50, cx + 42, cy - 34], fill=pal["accent"])
        for i in range(3):
            yy = cy - 8 + i * 28
            draw.rounded_rectangle([cx - 42, yy, cx + (28 if i == 2 else 42), yy + 12], radius=6, fill=pal["muted"])


def _dibujar_vista_bloque(
    draw: ImageDraw.ImageDraw,
    ve: dict,
    anim: str,
    pal: dict,
    *,
    prog: float,
    voz_prog: float = 1.0,
    remate: str = "",
    es_cierre: bool = False,
    img_canvas: Image.Image | None = None,
) -> None:
    """Renderiza cualquiera de las 10 vistas reales de ReelSocio sincronizadas con voz_prog."""
    k = str(ve.get("k") or "palabra")
    x1, y1, x2, y2 = 76, 470, 1004, 1450
    cx = (x1 + x2) // 2
    cy = (y1 + y2) // 2
    e = _ease_out(prog)
    dy_intro = int((1.0 - e) * 48)
    sync = max(prog, voz_prog)

    card_bg = pal["accent_soft"] if es_cierre else pal["card"]
    card_border = pal["accent"] if (es_cierre or voz_prog >= 0.85) else pal["border"]
    draw.rounded_rectangle([x1, y1 + dy_intro, x2, y2 + dy_intro], radius=38, fill=card_bg, outline=card_border, width=3)

    if k == "dato":
        valor = str(ve.get("valor") or "0")
        pie = str(ve.get("pie") or "")
        desde = str(ve.get("desde") or "")
        mostrar = _interpolar_dato(desde, valor, e) if desde else valor
        f_val, lines_val, lh_val = _wrap_fit(
            draw, mostrar, estilo="black", max_width=820, max_height=340, start_size=148, min_size=68
        )
        vy = y1 + 210 + dy_intro
        for ln in lines_val:
            bb = draw.textbbox((0, 0), ln, font=f_val)
            draw.text((cx - (bb[2] - bb[0]) // 2, vy), ln, font=f_val, fill=pal["accent2"] if prog >= 0.4 else pal["accent"])
            vy += lh_val
        draw.line([(200, vy + 24), (880, vy + 24)], fill=pal["border"], width=3)
        if pie:
            f_p, lines_p, lh_p = _wrap_fit(draw, pie, estilo="bold", max_width=800, max_height=280, start_size=48, min_size=28)
            py = vy + 64
            for ln in lines_p:
                bb = draw.textbbox((0, 0), ln, font=f_p)
                draw.text((cx - (bb[2] - bb[0]) // 2, py), ln, font=f_p, fill=pal["text"])
                py += lh_p
        return

    if k == "barras":
        items = list(ve.get("items") or [])[:5]
        pie = str(ve.get("pie") or "")
        factor = 0.15 + 0.85 * e
        by = y1 + 110 + dy_intro
        f_et = _font("bold", 34)
        f_v = _font("mono", 28)
        for it in items:
            et = str(it.get("et") or "")
            val_num = max(0.06, min(1.0, float(it.get("v") or 0.5))) * factor
            marcado = bool(it.get("marcado")) and voz_prog >= 0.45
            val_txt = str(it.get("valor") or f"{int(float(it.get('v') or 0.5)*100)}%")
            draw.text((132, by), et, font=f_et, fill=pal["text"])
            bb_v = draw.textbbox((0, 0), val_txt, font=f_v)
            draw.text((948 - (bb_v[2] - bb_v[0]), by + 4), val_txt, font=f_v, fill=pal["accent"] if marcado else pal["muted"])
            bar_y = by + 50
            draw.rounded_rectangle([132, bar_y, 948, bar_y + 38], radius=19, fill=pal["card2"])
            bar_w = max(38, int((948 - 132) * val_num))
            draw.rounded_rectangle([132, bar_y, 132 + bar_w, bar_y + 38], radius=19, fill=pal["accent"] if marcado else pal["muted"])
            by += 138
        if pie:
            f_p = _font("medium", 30)
            bb_p = draw.textbbox((0, 0), pie, font=f_p)
            draw.text((cx - (bb_p[2] - bb_p[0]) // 2, y2 - 110), pie, font=f_p, fill=pal["muted"])
        return

    if k == "chat":
        contacto = str(ve.get("contacto") or "Cliente")
        estado = str(ve.get("estado") or "en línea")
        msgs = list(ve.get("mensajes") or [])[:4]
        draw.rounded_rectangle([x1 + 24, y1 + 24 + dy_intro, x2 - 24, y1 + 148 + dy_intro], radius=24, fill=pal["card2"])
        draw.ellipse([x1 + 52, y1 + 46 + dy_intro, x1 + 126, y1 + 120 + dy_intro], fill=pal["accent"])
        draw.text((x1 + 76, y1 + 60 + dy_intro), contacto[:1].upper(), font=_font("black", 36), fill=pal["pill_text"])
        draw.text((x1 + 148, y1 + 48 + dy_intro), contacto[:24], font=_font("bold", 34), fill=pal["text"])
        draw.text((x1 + 148, y1 + 92 + dy_intro), estado[:30], font=_font("regular", 24), fill=pal["green"])

        # Sincronizado con la voz: primer mensaje al entrar, los siguientes conforme avanza el audio
        cuantos = 1 if voz_prog < 0.45 else max(1, min(len(msgs), 1 + int(round((voz_prog - 0.35) / 0.65 * len(msgs)))))
        my = y1 + 184 + dy_intro
        for m in msgs[:cuantos]:
            de = str(m.get("de") or "ellos")
            txt = str(m.get("texto") or "")
            if m.get("audio"):
                txt = f"▶ Nota de voz · {m.get('audio')}"
            elif m.get("foto") and not txt:
                txt = "[Foto adjunta]"
            f_m, lns, lh_m = _wrap_fit(draw, txt, estilo="medium", max_width=560, max_height=180, start_size=34, min_size=24)
            bw = min(640, max(240, max(draw.textbbox((0, 0), ln, font=f_m)[2] for ln in lns) + 64))
            bh = len(lns) * lh_m + 38
            if de == "ellos":
                bx1, bx2 = x1 + 46, x1 + 46 + bw
                bfill = pal["card2"]
            else:
                bx2, bx1 = x2 - 46, x2 - 46 - bw
                bfill = pal["green_soft"] if de == "socio" else pal["accent_soft"]
            draw.rounded_rectangle([bx1, my, bx2, my + bh], radius=24, fill=bfill, outline=pal["border"], width=2)
            _dibujar_lineas(draw, lns, bx1 + 28, my + 20, f_m, pal["text"], lh_m)
            my += bh + 22
        if ve.get("escribiendo") and voz_prog >= 0.45 and my < y2 - 80:
            draw.rounded_rectangle([x1 + 46, my, x1 + 250, my + 58], radius=24, fill=pal["card2"])
            draw.text((x1 + 78, my + 12), "escribiendo…", font=_font("regular", 26), fill=pal["muted"])
        return

    if k == "bandeja":
        filas = min(6, max(2, int(ve.get("filas") or 5)))
        sin_leer = min(filas, int(ve.get("sinLeer") or 3))
        etiq = str(ve.get("etiqueta") or f"{sin_leer} SIN RESPONDER")
        _dibujar_pill(draw, x1 + 48, y1 + 44 + dy_intro, etiq, fill=pal["accent"], text_color=pal["pill_text"])
        ry = y1 + 145 + dy_intro
        for i in range(filas):
            unread = i < sin_leer
            draw.rounded_rectangle(
                [x1 + 48, ry, x2 - 48, ry + 112],
                radius=22,
                fill=pal["card2"] if unread else pal["bg2"],
                outline=pal["accent"] if (unread and sync >= 0.45) else pal["border"],
                width=2,
            )
            if unread:
                draw.ellipse([x1 + 78, ry + 42, x1 + 106, ry + 70], fill=pal["accent"])
            draw.rounded_rectangle([x1 + 132, ry + 32, x1 + 460, ry + 52], radius=8, fill=pal["text"] if unread else pal["muted"])
            draw.rounded_rectangle([x1 + 132, ry + 66, x2 - 120, ry + 82], radius=6, fill=pal["muted"] if unread else pal["border"])
            ry += 132
        return

    if k == "agenda":
        ocupados = set(int(x) for x in (ve.get("ocupados") or []))
        nuevos_list = sorted(int(x) for x in (ve.get("nuevos") or []))
        activos_n = set(nuevos_list[: max(0, int(round(voz_prog * len(nuevos_list))))])
        etiq = str(ve.get("etiqueta") or "AGENDA DE LA SEMANA")
        _dibujar_pill(draw, x1 + 48, y1 + 44 + dy_intro, etiq, fill=pal["accent"], text_color=pal["pill_text"])
        dias = ["L", "M", "X", "J", "V", "S", "D"]
        col_w = 112
        gx = x1 + 68
        for d_idx, d in enumerate(dias):
            draw.text((gx + d_idx * col_w + 38, y1 + 138 + dy_intro), d, font=_font("bold", 30), fill=pal["muted"])
        for slot in range(21):
            r_idx = slot // 7
            c_idx = slot % 7
            sx = gx + c_idx * col_w
            sy = y1 + 195 + r_idx * 170 + dy_intro
            es_nuevo = slot in activos_n
            es_oc = slot in ocupados
            fill_s = pal["accent"] if es_nuevo else (pal["green_soft"] if es_oc else pal["card2"])
            out_s = pal["accent2"] if es_nuevo else (pal["green"] if es_oc else pal["border"])
            draw.rounded_rectangle([sx + 8, sy, sx + col_w - 8, sy + 140], radius=18, fill=fill_s, outline=out_s, width=3 if es_nuevo else 2)
        return

    if k == "partido":
        a = ve.get("a") or {}
        b = ve.get("b") or {}
        gana = ve.get("gana")
        mid = (y1 + y2) // 2 + dy_intro
        for lado, box_y1, box_y2, clave in [
            (a, y1 + 40 + dy_intro, mid - 22, "a"),
            (b, mid + 22, y2 - 40 + dy_intro, "b"),
        ]:
            # Primera mitad del audio resalta 'a', segunda mitad resalta el ganador 'b'
            es_win = gana == clave and voz_prog >= 0.48
            es_lose = gana and gana != clave and voz_prog >= 0.48
            fill_b = pal["green_soft"] if es_win else pal["card2"]
            out_b = pal["green"] if es_win else (pal["border"] if not es_lose else pal["accent"])
            draw.rounded_rectangle([x1 + 36, box_y1, x2 - 36, box_y2], radius=28, fill=fill_b, outline=out_b, width=3 if es_win else 2)
            _dibujar_pill(
                draw,
                x1 + 64,
                box_y1 + 28,
                "ANTES" if clave == "a" else "CON EL SOCIO",
                fill=pal["green"] if es_win else pal["accent"],
                text_color=pal["pill_text"],
                font_size=22,
            )
            tit = str(lado.get("titulo") or "")
            pie = str(lado.get("pie") or "")
            f_t, lns_t, lh_t = _wrap_fit(draw, tit, estilo="black", max_width=760, max_height=180, start_size=50, min_size=30)
            y_desp = _dibujar_lineas(draw, lns_t, x1 + 64, box_y1 + 100, f_t, pal["muted"] if es_lose else pal["text"], lh_t)
            if pie:
                f_p, lns_p, lh_p = _wrap_fit(draw, pie, estilo="regular", max_width=760, max_height=110, start_size=32, min_size=22)
                _dibujar_lineas(draw, lns_p, x1 + 64, y_desp + 16, f_p, pal["muted"], lh_p)
        return

    if k == "lista":
        titulo = str(ve.get("titulo") or "EN ORDEN")
        items = list(ve.get("items") or [])[:5]
        marcado = ve.get("marcado")
        _dibujar_pill(draw, x1 + 48, y1 + 44 + dy_intro, titulo, fill=pal["accent"], text_color=pal["pill_text"])
        ly = y1 + 150 + dy_intro
        visibles = max(1, min(len(items), 1 + int(voz_prog * len(items))))
        for idx, it in enumerate(items[:visibles]):
            activo = (marcado is not None and idx == int(marcado) and voz_prog >= 0.5)
            draw.rounded_rectangle(
                [x1 + 48, ly, x2 - 48, ly + 135],
                radius=22,
                fill=pal["accent_soft"] if activo else pal["card2"],
                outline=pal["accent"] if activo else pal["border"],
                width=3 if activo else 2,
            )
            draw.text((x1 + 78, ly + 42), f"0{idx + 1}", font=_font("mono", 34), fill=pal["accent"] if activo else pal["muted"])
            f_it, lns_it, lh_it = _wrap_fit(draw, str(it), estilo="bold", max_width=680, max_height=105, start_size=36, min_size=24)
            _dibujar_lineas(draw, lns_it, x1 + 158, ly + 36, f_it, pal["text"], lh_it)
            ly += 156
        return

    if k == "pieza":
        pid = str(ve.get("id") or "ficha")
        etiq = str(ve.get("etiqueta") or pid).upper()
        sz = 230 + int(75 * e)
        _dibujar_icono_pieza(draw, pid, cx, cy - 55 + dy_intro, sz, pal)
        f_et = _font("mono", 32)
        bb = draw.textbbox((0, 0), etiq, font=f_et)
        draw.text((cx - (bb[2] - bb[0]) // 2, cy + 155 + dy_intro), etiq, font=f_et, fill=pal["accent"])
        return

    if k == "sello":
        texto = str(ve.get("texto") or "EL SOCIO").upper()
        pie = str(ve.get("pie") or remate or "")
        logo = _cargar_logo(170)
        if logo is not None and img_canvas is not None:
            img_canvas.paste(logo, (cx - logo.width // 2, y1 + 85 + dy_intro), logo)
            box_top = y1 + 290 + dy_intro
        else:
            box_top = cy - 170 + dy_intro
        pad = int((1.0 - e) * 32)
        draw.rounded_rectangle([x1 + 75 - pad, box_top, x2 - 75 + pad, box_top + 230], radius=28, fill=pal["accent_soft"], outline=pal["accent"], width=6)
        f_s, lns_s, lh_s = _wrap_fit(draw, texto, estilo="black", max_width=700, max_height=180, start_size=68, min_size=36)
        sy = box_top + 48
        for ln in lns_s:
            bb = draw.textbbox((0, 0), ln, font=f_s)
            draw.text((cx - (bb[2] - bb[0]) // 2, sy), ln, font=f_s, fill=pal["text"])
            sy += lh_s
        if pie:
            f_p, lns_p, lh_p = _wrap_fit(draw, pie, estilo="medium", max_width=760, max_height=140, start_size=34, min_size=24)
            py = box_top + 265
            for ln in lns_p:
                bb = draw.textbbox((0, 0), ln, font=f_p)
                draw.text((cx - (bb[2] - bb[0]) // 2, py), ln, font=f_p, fill=pal["muted"])
                py += lh_p
        return

    # Vista por defecto: `palabra`
    texto = str(ve.get("texto") or "")
    sub = str(ve.get("sub") or "")
    tachado = str(ve.get("tachado") or "")
    draw.rounded_rectangle([112, y1 + 56 + dy_intro, 126, y1 + 206 + dy_intro], radius=7, fill=pal["accent"])
    f_main, lines_m, lh_m = _wrap_fit(draw, texto, estilo="black", max_width=780, max_height=560, start_size=82, min_size=38)
    start_y = y1 + max(80, (y2 - y1 - len(lines_m) * lh_m) // 2 - (40 if sub or tachado else 0)) + dy_intro
    y_after = _dibujar_lineas(draw, lines_m, 160, start_y, f_main, pal["text"], lh_m)

    if tachado:
        f_tach = _font("bold", 42)
        draw.text((160, y_after + 34), tachado, font=f_tach, fill=pal["muted"])
        if anim == "tacha" and prog >= 0.25:
            bb_t = draw.textbbox((160, y_after + 34), tachado, font=f_tach)
            mid_y = (bb_t[1] + bb_t[3]) // 2
            pct_line = min(1.0, (prog - 0.25) / 0.55)
            end_x = 160 + int((bb_t[2] - 160) * pct_line)
            draw.line([(155, mid_y), (end_x + 5, mid_y)], fill=pal["accent"], width=7)
        y_after += 90
    if sub:
        f_sub, lns_s, lh_s = _wrap_fit(draw, sub, estilo="medium", max_width=760, max_height=200, start_size=38, min_size=26)
        _dibujar_lineas(draw, lns_s, 160, y_after + 30, f_sub, pal["muted"], lh_s)


def _render_frame_reel(
    frase: str,
    ve: dict,
    anim: str,
    marca: str,
    *,
    indice: int,
    total: int,
    prog: float,
    voz_prog: float,
    badge: str,
    remate: str,
    es_cierre: bool,
    salida_png: Path,
    tema: str = "oscuro",
) -> None:
    pal = PALETAS["crema" if tema == "crema" else "oscuro"]
    w, h = 1080, 1920
    img = Image.new("RGB", (w, h), pal["bg"])
    draw = ImageDraw.Draw(img)
    _dibujar_fondo_editorial(img, draw, pal, indice)

    seg_gap = 12
    margen_x = 84
    ancho_util = w - 2 * margen_x - seg_gap * max(0, total - 1)
    seg_w = max(24, ancho_util // max(1, total))
    for i in range(total):
        sx = margen_x + i * (seg_w + seg_gap)
        color_seg = pal["accent"] if i <= indice else pal["border"]
        draw.rounded_rectangle([sx, 110, sx + seg_w, 122], radius=6, fill=color_seg)

    _dibujar_pill(draw, 84, 155, badge or "EL SOCIO", fill=pal["accent"], text_color=pal["pill_text"], font_size=24)
    ep_txt = f"{indice + 1:02d}/{total:02d}"
    f_ep = _font("mono", 24)
    bb_ep = draw.textbbox((0, 0), ep_txt, font=f_ep)
    draw.text((w - 84 - (bb_ep[2] - bb_ep[0]), 164), ep_txt, font=f_ep, fill=pal["muted"])

    _dibujar_subtitulo_superior(draw, frase, marca, pal, prog=prog, voz_prog=voz_prog)
    _dibujar_vista_bloque(
        draw, ve, anim, pal, prog=prog, voz_prog=voz_prog, remate=remate, es_cierre=es_cierre, img_canvas=img
    )

    if es_cierre and remate:
        f_rem, lns_rem, lh_rem = _wrap_fit(draw, remate, estilo="medium", max_width=900, max_height=160, start_size=32, min_size=24)
        _dibujar_lineas(draw, lns_rem, 84, 1510, f_rem, pal["muted"], lh_rem)

    _dibujar_footer(draw, w, h, pal, "@elsociotuia")
    img.save(str(salida_png), format="PNG")


def _render_tarjeta_cierre_oficial(
    remate: str,
    *,
    prog: float,
    salida_png: Path,
    tema: str = "oscuro",
) -> None:
    """Tarjeta final oficial con el logo real de El Socio, EL SOCIO y @elsociotuia."""
    pal = PALETAS["crema" if tema == "crema" else "oscuro"]
    w, h = 1080, 1920
    cx = w // 2
    img = Image.new("RGB", (w, h), pal["bg"])
    draw = ImageDraw.Draw(img)
    _dibujar_fondo_editorial(img, draw, pal, 0)

    e = _ease_out(prog)
    dy = int((1.0 - e) * 44)

    # Barra superior completa llena
    draw.rounded_rectangle([84, 110, w - 84, 122], radius=6, fill=pal["accent"])

    # Tarjeta central oficial
    draw.rounded_rectangle([84, 410 + dy, w - 84, 1490 + dy], radius=42, fill=pal["card"], outline=pal["accent"], width=3)
    draw.rounded_rectangle([cx - 70, 480 + dy, cx + 70, 488 + dy], radius=4, fill=pal["accent"])

    # Logo oficial de El Socio (sombrero, gafas, mostacho, corbata roja)
    logo = _cargar_logo(270)
    y_cursor = 540 + dy
    if logo is not None:
        img.paste(logo, (cx - logo.width // 2, y_cursor), logo)
        y_cursor += logo.height + 36

    # Marca EL SOCIO
    f_marca = _font("black", 86)
    bb_m = draw.textbbox((0, 0), "EL SOCIO", font=f_marca)
    draw.text((cx - (bb_m[2] - bb_m[0]) // 2, y_cursor), "EL SOCIO", font=f_marca, fill=pal["text"])
    y_cursor += 110

    # Remate
    txt_rem = (remate or "Orden operativo para negocios reales").strip()
    f_rem, lns_rem, lh_rem = _wrap_fit(draw, txt_rem, estilo="medium", max_width=760, max_height=180, start_size=40, min_size=28)
    for ln in lns_rem:
        bb_r = draw.textbbox((0, 0), ln, font=f_rem)
        draw.text((cx - (bb_r[2] - bb_r[0]) // 2, y_cursor), ln, font=f_rem, fill=pal["muted"])
        y_cursor += lh_rem

    # @elsociotuia destacado
    y_at = max(y_cursor + 34, 1340 + dy)
    f_at = _font("bold", 42)
    bb_at = draw.textbbox((0, 0), "@elsociotuia", font=f_at)
    pw = (bb_at[2] - bb_at[0]) + 64
    draw.rounded_rectangle([cx - pw // 2, y_at, cx + pw // 2, y_at + 78], radius=39, fill=pal["accent"])
    draw.text((cx - (bb_at[2] - bb_at[0]) // 2, y_at + 14), "@elsociotuia", font=f_at, fill=pal["pill_text"])

    img.save(str(salida_png), format="PNG")


def _generar_tick_sfx(wav_path: Path, freq: float = 680.0, dur: float = 0.055) -> None:
    """Genera un pulso suave tipo diseño sonoro de transición."""
    sr = 24000
    n = int(sr * dur)
    buf = bytearray()
    for i in range(n):
        t = i / sr
        env = math.sin(min(1.0, t / 0.008) * math.pi * 0.5) * math.exp(-t * 48.0)
        val = int(max(-1.0, min(1.0, math.sin(2.0 * math.pi * freq * t) * 0.16 * env)) * 32767)
        buf += struct.pack("<h", val)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(buf))


def _generar_cierre_wav(wav_path: Path, dur: float = 2.0) -> None:
    """Genera 2.0s de audio limpio con un acorde cálido de cierre de marca."""
    sr = 24000
    n = int(sr * dur)
    buf = bytearray()
    for i in range(n):
        t = i / sr
        if t < 0.45:
            env = math.sin(min(1.0, t / 0.02) * math.pi * 0.5) * math.exp(-t * 9.0)
            s = (math.sin(2.0 * math.pi * 440.0 * t) + 0.65 * math.sin(2.0 * math.pi * 659.25 * t)) * 0.11 * env
            val = int(max(-1.0, min(1.0, s)) * 32767)
        else:
            val = 0
        buf += struct.pack("<h", val)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(buf))


def _duracion_wav(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate() or 24000)


def _normalizar_a_wav24k(src_bytes: bytes, out_wav: Path, sfx_wav: Path | None = None) -> float:
    raw_path = out_wav.with_suffix(".rawbin")
    raw_path.write_bytes(src_bytes)
    try:
        res = subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(raw_path),
                "-ac", "1", "-ar", "24000", "-sample_fmt", "s16",
                "-af", "apad=pad_dur=0.22",
                str(out_wav),
            ],
            capture_output=True,
            timeout=25,
            check=False,
        )
        if res.returncode == 0 and out_wav.is_file() and out_wav.stat().st_size > 1000:
            if sfx_wav and sfx_wav.is_file():
                mix_wav = out_wav.with_suffix(".mix.wav")
                res2 = subprocess.run(
                    [
                        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                        "-i", str(out_wav), "-i", str(sfx_wav),
                        "-filter_complex", "amix=inputs=2:duration=first:normalize=0",
                        str(mix_wav),
                    ],
                    capture_output=True,
                    timeout=20,
                    check=False,
                )
                if res2.returncode == 0 and mix_wav.is_file() and mix_wav.stat().st_size > 1000:
                    mix_wav.replace(out_wav)
                else:
                    mix_wav.unlink(missing_ok=True)
            return _duracion_wav(out_wav)
    finally:
        raw_path.unlink(missing_ok=True)
    return 0.0


def render_reel(props: dict, salida_mp4: Path, *, sin_voz: bool = False) -> Path:
    gancho = str(props.get("gancho") or "").strip()
    bloques = [str(b).strip() for b in (props.get("bloques") or []) if str(b).strip()]
    cierre = str(props.get("cierre") or "").strip()
    nicho = str(props.get("nicho") or "").strip()
    remate = str(props.get("remate") or "").strip()
    plan = props.get("plan") if isinstance(props.get("plan"), dict) else {}
    tema = "crema" if (plan.get("formato") == "papel" or int(props.get("numero") or 0) % 2 == 1) else "oscuro"

    frases: list[str] = []
    if gancho:
        frases.append(gancho)
    frases.extend(bloques)
    if cierre:
        frases.append(cierre)
    if not frases:
        raise RuntimeError("El reel no tiene frases para renderizar.")

    visuales = props.get("visuales") if isinstance(props.get("visuales"), list) else []
    animaciones = props.get("animaciones") if isinstance(props.get("animaciones"), list) else []
    marcas = props.get("marcas") if isinstance(props.get("marcas"), list) else []

    badge = (nicho or "EL SOCIO").upper()[:22]
    salida_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="reel_s5_") as tmp_dir:
        tmp = Path(tmp_dir)
        sfx_wav = tmp / "tick.wav"
        _generar_tick_sfx(sfx_wav)

        wavs: list[Path] = []
        concat_entries: list[tuple[Path, float]] = []

        for idx, frase in enumerate(frases):
            es_cierre = idx == len(frases) - 1 and bool(cierre)
            if idx < len(visuales) and isinstance(visuales[idx], dict):
                ve = visuales[idx]
            else:
                ve = _inferir_vista_contexto(frase, es_gancho=(idx == 0), es_cierre=es_cierre, remate=remate)
            anim = str(animaciones[idx]) if idx < len(animaciones) and animaciones[idx] else "entra"
            marca = str(marcas[idx]) if idx < len(marcas) and marcas[idx] else ""

            if sin_voz:
                dur = max(2.2, min(4.8, len(frase.split()) * 0.42))
            else:
                audio_raw = voz_nativa_s5.sintetizar_voz_bytes(frase)
                if not audio_raw:
                    raise RuntimeError(f"No se pudo sintetizar voz TTS para: {frase[:40]}")
                wav_seg = tmp / f"voz_{idx:02d}.wav"
                dur = _normalizar_a_wav24k(audio_raw, wav_seg, sfx_wav=sfx_wav if idx > 0 else None)
                if dur <= 0.2:
                    raise RuntimeError(f"Audio inválido para segmento {idx}")
                wavs.append(wav_seg)

            # Entrada fluida (5 pasos en ~0.32s) + 4 momentos sincronizados con la locución real
            intro_total = min(0.35, dur * 0.25)
            intro_progs = [0.06, 0.28, 0.56, 0.82, 1.0]
            step_intro = max(0.05, intro_total / len(intro_progs))
            resto_dur = max(0.4, dur - step_intro * len(intro_progs))
            voz_steps = [0.35, 0.58, 0.82, 1.0]
            step_voz = resto_dur / len(voz_steps)

            cronograma: list[tuple[float, float, float]] = []
            for p_in in intro_progs:
                cronograma.append((p_in, max(0.08, p_in * 0.22), step_intro))
            for vp in voz_steps:
                cronograma.append((1.0, vp, step_voz))

            for step_i, (prog, v_prog, d_step) in enumerate(cronograma):
                frame_png = tmp / f"frame_{idx:02d}_{step_i}.png"
                _render_frame_reel(
                    frase,
                    ve,
                    anim,
                    marca,
                    indice=idx,
                    total=len(frases),
                    prog=prog,
                    voz_prog=v_prog,
                    badge=badge,
                    remate=remate,
                    es_cierre=es_cierre,
                    salida_png=frame_png,
                    tema=tema,
                )
                concat_entries.append((frame_png, d_step))

        # Tarjeta final oficial de marca (2.0s) con el logo real + EL SOCIO + @elsociotuia
        cierre_dur = 2.0
        cierre_progs = [0.1, 0.35, 0.65, 0.9, 1.0]
        c_step = 0.065
        for c_i, cp in enumerate(cierre_progs):
            c_png = tmp / f"cierre_final_{c_i}.png"
            _render_tarjeta_cierre_oficial(remate, prog=cp, salida_png=c_png, tema=tema)
            d_c = (cierre_dur - c_step * (len(cierre_progs) - 1)) if c_i == len(cierre_progs) - 1 else c_step
            concat_entries.append((c_png, max(0.06, d_c)))

        if not sin_voz:
            cierre_wav = tmp / "cierre_final.wav"
            _generar_cierre_wav(cierre_wav, dur=cierre_dur)
            wavs.append(cierre_wav)

        concat_txt = tmp / "slides.txt"
        lines_concat = []
        for f_path, f_dur in concat_entries:
            lines_concat.append(f"file '{f_path.as_posix()}'")
            lines_concat.append(f"duration {f_dur:.3f}")
        lines_concat.append(f"file '{concat_entries[-1][0].as_posix()}'")
        concat_txt.write_text("\n".join(lines_concat) + "\n", encoding="utf-8")

        if sin_voz:
            cmd = [
                "nice", "-n", "10",
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-threads", "1",
                "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-vf", "fps=24,format=yuv420p",
                "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-crf", "23",
                "-threads", "1",
                "-movflags", "+faststart",
                str(salida_mp4),
            ]
        else:
            audio_concat_txt = tmp / "audio.txt"
            audio_concat_txt.write_text(
                "".join(f"file '{w.as_posix()}'\n" for w in wavs),
                encoding="utf-8",
            )
            voz_completa = tmp / "voz_completa.wav"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "concat", "-safe", "0", "-i", str(audio_concat_txt),
                    "-c", "copy", str(voz_completa),
                ],
                check=True,
                timeout=30,
            )
            cmd = [
                "nice", "-n", "10",
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-threads", "1",
                "-f", "concat", "-safe", "0", "-i", str(concat_txt),
                "-i", str(voz_completa),
                "-vf", "fps=24,format=yuv420p",
                "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-crf", "23",
                "-threads", "1",
                "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart", "-shortest",
                str(salida_mp4),
            ]

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240, check=False)
        if proc.returncode != 0 or not salida_mp4.is_file() or salida_mp4.stat().st_size < 10000:
            raise RuntimeError(f"Error ffmpeg al renderizar reel: {(proc.stderr or proc.stdout)[-300:]}")

    return salida_mp4


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Renderizador nativo ligero estilo ReelSocio en Galaxy S5.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_post = sub.add_parser("post")
    p_post.add_argument("--frase", required=True)
    p_post.add_argument("--nombre", required=True)
    p_post.add_argument("--subtexto", default="")
    p_post.add_argument("--badge", default="EL SOCIO")
    p_post.add_argument("--tema", default="crema")
    p_post.add_argument("--nicho", default="")
    p_post.add_argument("--variante", type=int, default=0)

    p_hist = sub.add_parser("historia")
    p_hist.add_argument("--gancho", required=True)
    p_hist.add_argument("--nombre", required=True)
    p_hist.add_argument("--subtexto", default="")
    p_hist.add_argument("--cierre", default="Responde esta historia con tu caso")
    p_hist.add_argument("--badge", default="HISTORIA")
    p_hist.add_argument("--tema", default="oscuro")
    p_hist.add_argument("--nicho", default="")
    p_hist.add_argument("--variante", type=int, default=0)

    p_car = sub.add_parser("carrusel")
    p_car.add_argument("--props", required=True)
    p_car.add_argument("--nombre", required=True)

    p_reel = sub.add_parser("reel")
    p_reel.add_argument("--props", required=True)
    p_reel.add_argument("--nombre", required=True)
    p_reel.add_argument("--sin-voz", action="store_true")

    args = parser.parse_args(argv)
    redes = PROJECT_ROOT / "redes"

    if args.cmd == "post":
        out = render_post(
            args.frase,
            redes / "posts" / f"{args.nombre}.png",
            subtexto=args.subtexto,
            badge=args.badge,
            tema=args.tema,
            nicho=args.nicho,
            variante=args.variante,
        )
        print(f"Listo: {out}")
        return 0

    if args.cmd == "historia":
        out = render_historia(
            args.gancho,
            redes / "historias" / f"{args.nombre}.png",
            subtexto=args.subtexto,
            cierre=args.cierre,
            badge=args.badge,
            tema=args.tema,
            nicho=args.nicho,
            variante=args.variante,
        )
        print(f"Listo: {out}")
        return 0

    if args.cmd == "carrusel":
        props = json.loads(args.props)
        outs = render_carrusel(props, redes / "carruseles", args.nombre)
        print(f"Listo: {len(outs)} láminas en {redes / 'carruseles'}")
        return 0

    if args.cmd == "reel":
        props = json.loads(args.props)
        out = render_reel(props, redes / "video-logo" / "out" / f"{args.nombre}.mp4", sin_voz=args.sin_voz)
        print(f"Listo: {out}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
