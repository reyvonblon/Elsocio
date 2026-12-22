#!/usr/bin/env python3
"""Motor reutilizable: Rama 'Showcase de Evidencia' (iPhone 16 Pro Studio).

Produce Reels 1080x1920 @ 30fps de calidad agencia cuando existe evidencia visual
real (web, app, demo en vivo, antes/despues, dashboard o caso de cliente):
  1. Sintetiza voz PRO unificada (voz_socio_s5) bloqueada al frame por escena.
  2. Graba clips reales 1.0x (430x860 nativo sin recortes) via Playwright, o usa
     clips .mp4 pregrabados si se indican en el spec JSON.
  3. Genera capas editoriales limpias en Chromium (fondo obsidiana sin cuadrícula,
     sin burbuja superior, marco Titanium iPhone 16 Pro con Dynamic Island,
     subtítulos cinéticos de 2-3 palabras con acento carmesí, cierre editorial).
  4. Une escenas con xfade sincronizado a SFX (whooshes + sub-bass impact en
     escena clímax + cama musical con ducking a -14 LUFS).

Uso:
  /Users/raymondvonblon/Desktop/Proyectos_IA/VideoStudio/.venv/bin/python \
    scripts/render_reel_showcase_evidencia.py \
    --spec redes/previews/promo_web_pro/spec_web_launch.json \
    --out redes/previews/promo_web_pro/el_socio_web_launch_pro.mp4
"""

from __future__ import annotations

import argparse
import array
import http.server
import json
import math
import random
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import render_serie_socio
import voz_socio_s5

FF = "/opt/homebrew/bin/ffmpeg"
if not Path(FF).exists():
    FF = "ffmpeg"

FPS = 30
SR = 48000
CAPTURE_W, CAPTURE_H = 430, 860
OLED_W, OLED_H = 524, 1048
OLED_X, OLED_Y = 278, 306
BEZEL = 13
PHONE_W, PHONE_H = OLED_W + 2 * BEZEL, OLED_H + 2 * BEZEL
PHONE_X, PHONE_Y = OLED_X - BEZEL, OLED_Y - BEZEL

FONT_IMPORT = """
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600&family=Plus+Jakarta+Sans:wght@500;600;700;800&display=swap');
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: 1080px; height: 1920px; overflow: hidden; background: transparent; }
"""


def wav_duration(p: Path) -> float:
    with wave.open(str(p), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def sfx_whoosh(dur_s: float = 0.32, sr: int = SR) -> list[float]:
    n = int(dur_s * sr)
    rng = random.Random(42)
    out = [0.0] * n
    lp1 = lp2 = 0.0
    for i in range(n):
        u = i / float(max(1, n - 1))
        env = math.sin(math.pi * (u ** 0.85)) ** 1.7
        fc = 160.0 + 780.0 * math.sin(math.pi * u) ** 1.4
        alpha = min(0.9, (2.0 * math.pi * fc) / (sr + 2.0 * math.pi * fc))
        noise = rng.uniform(-1.0, 1.0)
        lp1 += alpha * (noise - lp1)
        lp2 += alpha * (lp1 - lp2)
        tone = 0.18 * math.sin(2.0 * math.pi * (95.0 + 60.0 * math.sin(math.pi * u)) * (i / float(sr)))
        out[i] = (lp2 * 2.4 + tone) * env * 0.45
    return out


def sfx_sub_impact(dur_s: float = 0.72, sr: int = SR) -> list[float]:
    n = int(dur_s * sr)
    out = [0.0] * n
    phase = 0.0
    for i in range(n):
        t = i / float(sr)
        u = i / float(max(1, n - 1))
        freq = 32.0 + 60.0 * math.exp(-t * 9.5)
        phase += 2.0 * math.pi * freq / float(sr)
        attack = min(1.0, t / 0.008)
        decay = math.exp(-t * 4.2) * (1.0 - u * 0.3)
        punch = math.sin(phase) + 0.25 * math.sin(phase * 2.0) * math.exp(-t * 14.0)
        out[i] = math.tanh(punch * 1.4) * attack * decay * 0.78
    return out


def sfx_soft_pop(dur_s: float = 0.08, sr: int = SR) -> list[float]:
    n = int(dur_s * sr)
    out = [0.0] * n
    for i in range(n):
        t = i / float(sr)
        env = math.exp(-t * 52.0)
        freq = 540.0 + 260.0 * math.exp(-t * 60.0)
        out[i] = math.sin(2.0 * math.pi * freq * t) * env * 0.32
    return out


def add_buf(buf: list[float], t_s: float, samples: list[float], gain: float = 1.0) -> None:
    i0 = int(round(t_s * SR))
    for k, v in enumerate(samples):
        idx = i0 + k
        if 0 <= idx < len(buf):
            buf[idx] += v * gain


def build_word_chunks(texto: str, t_ini: float, t_fin: float, highlights: list[str]) -> list[dict[str, Any]]:
    words = texto.split()
    chunks_raw: list[list[str]] = []
    cur: list[str] = []
    for w in words:
        cur.append(w)
        ends_clause = w.endswith((".", ",", ":", "?", "!"))
        if len(cur) >= 3 or (ends_clause and len(cur) >= 2):
            chunks_raw.append(cur)
            cur = []
    if cur:
        if len(cur) == 1 and chunks_raw and len(chunks_raw[-1]) <= 2:
            chunks_raw[-1].extend(cur)
        else:
            chunks_raw.append(cur)

    weights = []
    for ch in chunks_raw:
        s = " ".join(ch)
        w_val = sum(max(1, len(x.strip(".,:?!"))) for x in ch)
        if s.endswith("."):
            w_val += 4
        elif s.endswith((",", ":")):
            w_val += 2
        weights.append(w_val)

    total_w = float(sum(weights))
    dur = max(0.3, t_fin - t_ini)
    hl_set = {h.lower() for h in highlights}
    out = []
    acc = t_ini
    for ch, w_val in zip(chunks_raw, weights):
        cdur = dur * (w_val / total_w)
        hl_idx = -1
        for idx, tok in enumerate(ch):
            if tok.lower() in hl_set:
                hl_idx = idx
                break
        out.append({
            "words": ch,
            "highlightIndex": hl_idx,
            "t0": acc,
            "t1": acc + cdur,
        })
        acc += cdur
    if out:
        out[-1]["t1"] = t_fin
    return out


def render_html_png(page, html_body: str, out_png: Path, transparent: bool = True) -> None:
    full_html = f"<!doctype html><html><head><meta charset='utf-8'><style>{FONT_IMPORT}</style></head><body>{html_body}</body></html>"
    page.set_content(full_html, wait_until="networkidle")
    page.evaluate("() => document.fonts.ready")
    page.wait_for_timeout(80)
    page.screenshot(path=str(out_png), omit_background=transparent)


def produce_showcase(spec_path: Path, out_mp4: Path, work_dir: Path | None = None, regen_voice: bool = False) -> Path:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    scenes_in: list[dict[str, Any]] = spec["scenes"]
    endcard_cfg: dict[str, Any] = spec.get("endcard", {})
    if work_dir is None:
        work_dir = out_mp4.parent / f"_work_{out_mp4.stem}"
    work_dir.mkdir(parents=True, exist_ok=True)
    voces_dir = work_dir / "voces"
    clips_dir = work_dir / "clips"
    assets_dir = work_dir / "assets"
    for d in (voces_dir, clips_dir, assets_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1) Synthesize unified PRO voiceover
    all_cached = (not regen_voice) and all(
        (voces_dir / f"{s['id']}.wav").is_file() and (voces_dir / f"{s['id']}.wav").stat().st_size > 8000
        for s in scenes_in
    )
    if not all_cached:
        r = voz_socio_s5.sintetizar_bloques_socio_unificados(
            [{"id": s["id"], "texto": s["texto"]} for s in scenes_in],
            voces_dir,
            direccion=voz_socio_s5.DIRECCION_ACTORAL_EL_SOCIO,
            target_wps=voz_socio_s5.TARGET_WPS_SOCIO,
            max_tempo=voz_socio_s5.ATEMPO_MAX_SOCIO,
        )
        if not r.get("ok"):
            raise RuntimeError(f"Error TTS: {r}")

    # 2) Compute frame-locked timeline
    t_cursor = 0.25
    scenes_meta: list[dict[str, Any]] = []
    for idx, s in enumerate(scenes_in):
        wp = voces_dir / f"{s['id']}.wav"
        dur_v = wav_duration(wp)
        t_v0 = t_cursor
        t_v1 = t_cursor + dur_v
        t_s0 = 0.0 if idx == 0 else max(0.0, t_v0 - 0.14)
        is_last = (idx == len(scenes_in) - 1)
        breath = 1.05 if is_last else (0.35 if s.get("climax") else 0.22)
        t_next = t_v1 + breath
        scenes_meta.append({
            **s,
            "wav": str(wp),
            "t_voice_ini": round(t_v0, 3),
            "t_voice_fin": round(t_v1, 3),
            "t_scene_ini": round(t_s0, 3),
            "t_scene_fin": round(t_next, 3),
            "chunks": build_word_chunks(s["texto"], t_v0, t_v1, s.get("highlight_words", [])),
        })
        t_cursor = t_next

    for i in range(len(scenes_meta) - 1):
        scenes_meta[i]["t_scene_fin"] = scenes_meta[i + 1]["t_scene_ini"]

    total_s = float(scenes_meta[-1]["t_scene_fin"])
    video_scenes = [s for s in scenes_meta if not s.get("is_endcard")]
    cta_scene = next((s for s in scenes_meta if s.get("is_endcard")), scenes_meta[-1])
    t_cta_start = float(cta_scene["t_scene_ini"])

    climax_scene = next((s for s in video_scenes if s.get("climax")), None)
    t_boom = (float(climax_scene["t_scene_ini"]) + float(climax_scene.get("climax_offset_s", 1.85))) if climax_scene else -10.0

    # 3) Record live 1x web clips via Playwright if clip_file not provided
    local_root = spec.get("local_docs_dir")
    server = None
    base_url = spec.get("base_url", "")
    if local_root:
        root_path = Path(local_root)
        if not root_path.is_absolute():
            root_path = (REPO / root_path).resolve()

        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(root_path), **kwargs)
            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), QuietHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base_url = f"http://127.0.0.1:{server.server_address[1]}/index.html"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for s in video_scenes:
            if s.get("clip_file") and Path(s["clip_file"]).is_file():
                s["_clip_mp4"] = str(Path(s["clip_file"]).resolve())
                continue
            dst_mp4 = clips_dir / f"{s['id']}.mp4"
            dur_req = max(2.5, (s["t_scene_fin"] - s["t_scene_ini"]) + 0.9)
            raw_dir = clips_dir / f"_raw_{s['id']}"
            raw_dir.mkdir(parents=True, exist_ok=True)
            for f in raw_dir.glob("*"):
                f.unlink()

            t0_ctx = time.monotonic()
            ctx = browser.new_context(
                viewport={"width": CAPTURE_W, "height": CAPTURE_H},
                device_scale_factor=1,
                has_touch=True,
                is_mobile=True,
                record_video_dir=str(raw_dir),
                record_video_size={"width": CAPTURE_W, "height": CAPTURE_H},
            )
            page = ctx.new_page()
            target_url = s.get("url") or base_url
            page.goto(target_url, wait_until="networkidle")
            page.wait_for_timeout(500)

            pre_js = s.get("pre_scroll_js")
            if pre_js:
                page.evaluate(pre_js)
                page.wait_for_timeout(350)

            sel = s.get("selector")
            offset = float(s.get("viewport_offset", 0.28))
            if sel and not s.get("smooth_reveal"):
                page.evaluate(f"""() => {{
                  const el = document.querySelector({json.dumps(sel)});
                  if (el) {{
                    const r = el.getBoundingClientRect();
                    window.scrollTo(0, Math.max(0, window.scrollY + r.top - window.innerHeight * {offset}));
                  }}
                }}""")
                page.wait_for_timeout(350)
                t_mark = time.monotonic() - t0_ctx
                page.wait_for_timeout(int(dur_req * 1000))
            elif sel and s.get("smooth_reveal"):
                page.evaluate(f"""() => {{
                  const el = document.querySelector({json.dumps(sel)});
                  if (el) {{
                    const r = el.getBoundingClientRect();
                    window.scrollTo(0, Math.max(0, window.scrollY + r.top - window.innerHeight * 0.92));
                  }}
                }}""")
                page.wait_for_timeout(450)
                t_mark = time.monotonic() - t0_ctx
                page.evaluate(f"""() => {{
                  const el = document.querySelector({json.dumps(sel)});
                  if (el) {{
                    const r = el.getBoundingClientRect();
                    window.scrollTo({{ top: Math.max(0, window.scrollY + r.top - window.innerHeight * {offset}), behavior: 'smooth' }});
                  }}
                }}""")
                page.wait_for_timeout(int(dur_req * 1000))
            else:
                t_mark = time.monotonic() - t0_ctx
                page.wait_for_timeout(int(dur_req * 1000))

            video = page.video
            page.close()
            ctx.close()
            subprocess.run([
                FF, "-y", "-v", "error",
                "-ss", f"{max(0.0, t_mark):.3f}",
                "-i", str(video.path()),
                "-t", f"{dur_req:.3f}",
                "-r", str(FPS),
                "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p", "-an",
                str(dst_mp4),
            ], check=True)
            for f in raw_dir.glob("*"):
                f.unlink()
            raw_dir.rmdir()
            s["_clip_mp4"] = str(dst_mp4)

        # 4) Render clean studio HTML/CSS layers (NO top bubble, NO background grid)
        ctx_ui = browser.new_context(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        page_ui = ctx_ui.new_page()

        render_html_png(
            page_ui,
            """<div style="position:relative;width:1080px;height:1920px;background:#070709;overflow:hidden;">
              <div style="position:absolute;top:240px;left:50%;transform:translateX(-50%);width:960px;height:960px;border-radius:50%;background:radial-gradient(circle,rgba(225,45,63,0.18) 0%,rgba(166,28,43,0.05) 48%,transparent 72%);filter:blur(48px);"></div>
              <div style="position:absolute;inset:0;background:radial-gradient(ellipse at 50% 48%,transparent 52%,rgba(0,0,0,0.65) 100%);"></div>
            </div>""",
            assets_dir / "stage_bg.png",
            transparent=False,
        )

        render_html_png(
            page_ui,
            """<div style="position:relative;width:1080px;height:1920px;background:transparent;overflow:hidden;">
              <div style="position:absolute;top:210px;left:50%;transform:translateX(-50%);width:1060px;height:1060px;border-radius:50%;background:radial-gradient(circle,rgba(225,45,63,0.44) 0%,rgba(225,45,63,0.14) 48%,transparent 74%);filter:blur(36px);"></div>
              <div style="position:absolute;top:410px;left:50%;transform:translateX(-50%);width:840px;height:840px;border-radius:50%;border:3px solid rgba(225,45,63,0.48);box-shadow:0 0 70px rgba(225,45,63,0.55);"></div>
            </div>""",
            assets_dir / "boom_glow.png",
            transparent=True,
        )

        rx_outer, rx_inner = 66, 53
        phone_svg = f"""
        <svg width="1080" height="1920" viewBox="0 0 1080 1920" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="ti" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#585862"/><stop offset="30%" stop-color="#1E1E24"/>
              <stop offset="68%" stop-color="#111115"/><stop offset="100%" stop-color="#3E3E48"/>
            </linearGradient>
            <linearGradient id="sheen" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#ffffff" stop-opacity="0.11"/>
              <stop offset="32%" stop-color="#ffffff" stop-opacity="0.0"/>
              <stop offset="100%" stop-color="#ffffff" stop-opacity="0.0"/>
            </linearGradient>
            <filter id="shadow" x="-30%" y="-20%" width="160%" height="150%">
              <feDropShadow dx="0" dy="38" stdDeviation="36" flood-color="#000000" flood-opacity="0.88"/>
            </filter>
            <mask id="oledCutout">
              <rect x="0" y="0" width="1080" height="1920" fill="white"/>
              <rect x="{OLED_X}" y="{OLED_Y}" width="{OLED_W}" height="{OLED_H}" rx="{rx_inner}" ry="{rx_inner}" fill="black"/>
            </mask>
            <clipPath id="oledClip">
              <rect x="{OLED_X}" y="{OLED_Y}" width="{OLED_W}" height="{OLED_H}" rx="{rx_inner}" ry="{rx_inner}"/>
            </clipPath>
          </defs>
          <rect x="{PHONE_X + PHONE_W - 1}" y="{PHONE_Y + 235}" width="5" height="92" rx="2.5" fill="#4A4A54"/>
          <rect x="{PHONE_X - 4}" y="{PHONE_Y + 200}" width="5" height="58" rx="2.5" fill="#4A4A54"/>
          <rect x="{PHONE_X - 4}" y="{PHONE_Y + 276}" width="5" height="58" rx="2.5" fill="#4A4A54"/>
          <g mask="url(#oledCutout)" filter="url(#shadow)">
            <rect x="{PHONE_X}" y="{PHONE_Y}" width="{PHONE_W}" height="{PHONE_H}" rx="{rx_outer}" ry="{rx_outer}" fill="url(#ti)"/>
            <rect x="{PHONE_X + 1.5}" y="{PHONE_Y + 1.5}" width="{PHONE_W - 3}" height="{PHONE_H - 3}" rx="{rx_outer - 1.5}" ry="{rx_outer - 1.5}" fill="none" stroke="rgba(255,255,255,0.18)" stroke-width="2"/>
          </g>
          <rect x="{OLED_X - 2}" y="{OLED_Y - 2}" width="{OLED_W + 4}" height="{OLED_H + 4}" rx="{rx_inner + 2}" ry="{rx_inner + 2}" fill="none" stroke="#000000" stroke-width="5"/>
          <rect x="{OLED_X}" y="{OLED_Y}" width="{OLED_W}" height="{OLED_H}" fill="url(#sheen)" clip-path="url(#oledClip)"/>
          <rect x="{OLED_X + (OLED_W - 120)//2}" y="{OLED_Y + 14}" width="120" height="30" rx="15" ry="15" fill="#050506" stroke="rgba(255,255,255,0.08)" stroke-width="1"/>
        </svg>"""
        render_html_png(page_ui, phone_svg, assets_dir / "phone_bezel.png", transparent=True)

        page_ui.set_viewport_size({"width": OLED_W, "height": OLED_H})
        render_html_png(
            page_ui,
            f"""<svg width="{OLED_W}" height="{OLED_H}" viewBox="0 0 {OLED_W} {OLED_H}" xmlns="http://www.w3.org/2000/svg">
              <rect x="0" y="0" width="{OLED_W}" height="{OLED_H}" fill="black"/>
              <rect x="0" y="0" width="{OLED_W}" height="{OLED_H}" rx="{rx_inner}" ry="{rx_inner}" fill="white"/>
            </svg>""",
            assets_dir / "oled_mask.png",
            transparent=False,
        )
        page_ui.set_viewport_size({"width": 1080, "height": 1920})

        ec_kicker = endcard_cfg.get("kicker", "EL SOCIO · EVIDENCIA REAL")
        ec_line1 = endcard_cfg.get("line1", "Tu problema,")
        ec_line2 = endcard_cfg.get("line2", "resuelto.")
        ec_cta = endcard_cfg.get("cta", "LINK EN EL PERFIL")
        ec_sub = endcard_cfg.get("sub", "Entra, mírala tú mismo y escríbenos.")
        render_html_png(
            page_ui,
            f"""<div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:0 88px 180px 88px;">
              <div style="display:flex;align-items:center;gap:12px;margin-bottom:30px;">
                <div style="width:10px;height:10px;background:#E12D3F;transform:rotate(45deg);box-shadow:0 0 18px #E12D3F;"></div>
                <span style="font-family:'JetBrains Mono',monospace;font-size:22px;font-weight:600;letter-spacing:0.26em;color:rgba(250,248,245,0.72);text-transform:uppercase;">{ec_kicker}</span>
              </div>
              <div style="font-family:'Plus Jakarta Sans',sans-serif;font-size:90px;font-weight:800;line-height:1.02;letter-spacing:-0.04em;text-align:center;color:#FAF8F5;margin-bottom:34px;">
                {ec_line1}<br/><span style="color:#E12D3F;">{ec_line2}</span>
              </div>
              <div style="width:220px;height:3px;background:linear-gradient(90deg,transparent,#E12D3F,transparent);margin-bottom:44px;"></div>
              <div style="padding:26px 56px;border-radius:999px;background:linear-gradient(135deg,#E12D3F 0%,#A61C2B 100%);box-shadow:0 22px 64px rgba(225,45,63,0.46),0 0 0 1px rgba(255,255,255,0.2) inset;font-family:'Plus Jakarta Sans',sans-serif;font-size:30px;font-weight:800;letter-spacing:0.08em;color:#FFFFFF;text-transform:uppercase;margin-bottom:26px;">
                {ec_cta}
              </div>
              <div style="font-family:'Plus Jakarta Sans',sans-serif;font-size:28px;font-weight:500;color:rgba(250,248,245,0.64);text-align:center;letter-spacing:-0.01em;">
                {ec_sub}
              </div>
            </div>""",
            assets_dir / "endcard.png",
            transparent=True,
        )

        sub_items = []
        sub_idx = 0
        for sc in scenes_meta:
            y_top = 1385 if sc.get("is_endcard") else 1428
            for ch in sc["chunks"]:
                spans = []
                for wi, word in enumerate(ch["words"]):
                    if wi == ch["highlightIndex"]:
                        spans.append(f'<span style="color:#E12D3F;transform:scale(1.06);display:inline-block;text-shadow:0 6px 28px rgba(225,45,63,0.5),0 2px 10px rgba(0,0,0,0.95);">{word}</span>')
                    else:
                        spans.append(f'<span style="color:#FAF8F5;text-shadow:0 4px 20px rgba(0,0,0,0.95);">{word}</span>')
                png_path = assets_dir / f"sub_{sub_idx:03d}.png"
                render_html_png(
                    page_ui,
                    f"""<div style="position:absolute;top:{y_top}px;left:72px;right:72px;display:flex;justify-content:center;align-items:center;flex-wrap:wrap;gap:12px 16px;font-family:'Plus Jakarta Sans',sans-serif;font-size:56px;font-weight:800;letter-spacing:-0.03em;line-height:1.08;">{''.join(spans)}</div>""",
                    png_path,
                    transparent=True,
                )
                sub_items.append({"png": png_path, "t0": ch["t0"], "t1": ch["t1"]})
                sub_idx += 1

        browser.close()
    if server:
        server.shutdown()

    # 5) Mix -14 LUFS master audio (PRO voice + ducked music + whooshes + sub-impact)
    master_audio = work_dir / "master_audio.m4a"
    with tempfile.TemporaryDirectory(prefix="showcase_audio_") as tmp_s:
        tmp = Path(tmp_s)
        sfx_wav, bed_wav, voces_wav = tmp / "sfx.wav", tmp / "bed.wav", tmp / "voces.wav"
        n_total = int(round(total_s * SR))
        sfx_buf = [0.0] * n_total
        add_buf(sfx_buf, 0.06, sfx_sub_impact(0.45), gain=0.45)
        whoosh_s = sfx_whoosh(0.32)
        for i in range(1, len(scenes_meta)):
            add_buf(sfx_buf, max(0.0, scenes_meta[i]["t_scene_ini"] - 0.12), whoosh_s, gain=0.68)
        if t_boom > 0:
            add_buf(sfx_buf, t_boom, sfx_sub_impact(0.75), gain=0.88)
        add_buf(sfx_buf, t_cta_start + 0.15, sfx_soft_pop(0.09), gain=0.65)

        pcm = array.array("h", (max(-32767, min(32767, int(v * 32000.0))) for v in sfx_buf))
        with wave.open(str(sfx_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SR)
            wf.writeframes(pcm.tobytes())

        render_serie_socio._generar_cama_jazz_noir_y_sfx(
            tmp / "dummy.wav", bed_wav, total_s,
            {"descolgar": 99.0, "whip_e2": 99.0, "sello_94": 99.0, "vaso_thud": 99.0,
             "sprint": 99.0, "palanca": 99.0, "campana_3": 99.0, "hielos": 99.0},
        )

        cmd_v = [FF, "-y", "-v", "error"]
        f_parts, v_labels = [], []
        for idx, sm in enumerate(scenes_meta):
            cmd_v += ["-i", sm["wav"]]
            ms = int(round(sm["t_voice_ini"] * 1000.0))
            f_parts.append(f"[{idx}:a]adelay={ms}|{ms},volume=1.06[v{idx}]")
            v_labels.append(f"[v{idx}]")
        f_parts.append(
            f"{''.join(v_labels)}amix=inputs={len(v_labels)}:duration=longest:normalize=0,"
            f"highpass=f=85,equalizer=f=300:t=q:w=1.2:g=-1.8,equalizer=f=4200:t=q:w=1.4:g=2.0,"
            f"apad=whole_dur={total_s:.3f},atrim=0:{total_s:.3f}[vmix]"
        )
        subprocess.run(
            cmd_v + ["-filter_complex", ";".join(f_parts), "-map", "[vmix]",
                     "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(voces_wav)],
            check=True,
        )

        dip_expr = (
            f"volume='if(between(t,{max(0.5, t_boom - 0.18):.3f},{t_boom + 0.04:.3f}),0.18,1.0)':eval=frame,"
            if t_boom > 0 else ""
        )
        fc_master = (
            f"[0:a]volume=0.22,volume=+2.5dB,{dip_expr}"
            f"afade=t=in:st=0:d=0.45,afade=t=out:st={max(0.5, total_s - 1.1):.3f}:d=1.1[bed];"
            "[2:a]asplit=2[v_main][v_sc];"
            "[bed][v_sc]sidechaincompress=threshold=0.015:ratio=6:attack=40:release=340:makeup=1[bed_duck];"
            "[1:a]volume=0.78[sfx];"
            "[bed_duck][sfx][v_main]amix=inputs=3:duration=first:normalize=0,"
            "loudnorm=I=-14:TP=-1.0:LRA=9[out]"
        )
        subprocess.run([
            FF, "-y", "-v", "error",
            "-i", str(bed_wav), "-i", str(sfx_wav), "-i", str(voces_wav),
            "-filter_complex", fc_master, "-map", "[out]",
            "-ar", str(SR), "-ac", "2", "-c:a", "aac", "-b:a", "192k", str(master_audio),
        ], check=True)

    # 6) Join OLED screen clips with silky xfade transitions
    xfade_d = 0.30
    screen_mp4 = assets_dir / "_oled_screen_xfaded.mp4"
    cmd_scr = [FF, "-y", "-v", "error"]
    for sc in video_scenes:
        cmd_scr += ["-i", sc["_clip_mp4"]]
    fc_scr = []
    for i, sc in enumerate(video_scenes):
        d = (sc["t_scene_fin"] - sc["t_scene_ini"]) + (xfade_d if i < len(video_scenes) - 1 else 0.25)
        fc_scr.append(
            f"[{i}:v]fps={FPS},scale={OLED_W}:{OLED_H}:flags=lanczos:force_original_aspect_ratio=increase,"
            f"crop={OLED_W}:{OLED_H},setsar=1,trim=0:{d:.3f},setpts=PTS-STARTPTS[c{i}]"
        )
    transitions = ["smoothleft", "smoothright", "fadeblack", "smoothup"]
    prev = "[c0]"
    for i in range(1, len(video_scenes)):
        tr = transitions[(i - 1) % len(transitions)]
        nxt = f"[x{i}]"
        fc_scr.append(f"{prev}[c{i}]xfade=transition={tr}:duration={xfade_d:.3f}:offset={video_scenes[i]['t_scene_ini']:.3f}{nxt}")
        prev = nxt
    subprocess.run(
        cmd_scr + ["-filter_complex", ";".join(fc_scr), "-map", prev,
                   "-c:v", "libx264", "-crf", "15", "-preset", "fast", "-pix_fmt", "yuv420p", str(screen_mp4)],
        check=True,
    )

    # 7) Single-stream concat for subtitles + clean final master composite
    blank_png = assets_dir / "blank.png"
    subprocess.run([
        FF, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black@0.0:s=1080x1920:d=0.1,format=rgba",
        "-frames:v", "1", str(blank_png),
    ], check=True)
    sub_concat = assets_dir / "_subs_concat.txt"
    lines, cursor = [], 0.0
    for si in sub_items:
        t0, t1 = max(cursor, si["t0"]), max(max(cursor, si["t0"]) + 0.04, si["t1"])
        if t0 > cursor + 0.005:
            lines += [f"file '{blank_png}'", f"duration {t0 - cursor:.4f}"]
        lines += [f"file '{si['png']}'", f"duration {t1 - t0:.4f}"]
        cursor = t1
    if total_s > cursor:
        lines += [f"file '{blank_png}'", f"duration {total_s - cursor:.4f}"]
    lines.append(f"file '{blank_png}'")
    sub_concat.write_text("\n".join(lines) + "\n", encoding="utf-8")

    boom_filter = (
        f"[1:v]format=rgba,fade=t=in:st={max(0.0, t_boom - 0.12):.3f}:d=0.14:alpha=1,"
        f"fade=t=out:st={t_boom + 0.18:.3f}:d=0.85:alpha=1[boom];[0:v][boom]overlay=0:0:shortest=1[s0];"
        if t_boom > 0 else "[0:v]copy[s0];"
    )
    fc_final = (
        boom_filter +
        f"[2:v]format=rgba[scr_raw];[3:v]format=gray[scr_mask];"
        f"[scr_raw][scr_mask]alphamerge,fade=t=in:st=0.0:d=0.32:alpha=1,fade=t=out:st={t_cta_start - 0.15:.3f}:d=0.38:alpha=1[scr_round];"
        f"[4:v]format=rgba,fade=t=in:st=0.0:d=0.32:alpha=1,fade=t=out:st={t_cta_start - 0.15:.3f}:d=0.38:alpha=1[bezel];"
        f"[s0][scr_round]overlay={OLED_X}:{OLED_Y}:enable='lt(t,{t_cta_start + 0.28:.3f})'[s1];"
        f"[s1][bezel]overlay=0:0:enable='lt(t,{t_cta_start + 0.28:.3f})'[s2];"
        f"[5:v]format=rgba,fade=t=in:st={t_cta_start + 0.05:.3f}:d=0.38:alpha=1[ec];"
        f"[s2][ec]overlay=0:0:enable='gte(t,{t_cta_start:.3f})'[s3];"
        f"[s3][6:v]overlay=0:0,format=yuv420p[vout]"
    )
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        FF, "-y", "-v", "error",
        "-loop", "1", "-t", f"{total_s:.3f}", "-i", str(assets_dir / "stage_bg.png"),
        "-loop", "1", "-t", f"{total_s:.3f}", "-i", str(assets_dir / "boom_glow.png"),
        "-i", str(screen_mp4),
        "-loop", "1", "-t", f"{t_cta_start + 0.35:.3f}", "-i", str(assets_dir / "oled_mask.png"),
        "-loop", "1", "-t", f"{t_cta_start + 0.35:.3f}", "-i", str(assets_dir / "phone_bezel.png"),
        "-loop", "1", "-t", f"{total_s:.3f}", "-i", str(assets_dir / "endcard.png"),
        "-f", "concat", "-safe", "0", "-i", str(sub_concat),
        "-i", str(master_audio),
        "-filter_complex", fc_final,
        "-map", "[vout]", "-map", "7:a",
        "-r", str(FPS),
        "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-shortest", "-movflags", "+faststart",
        str(out_mp4),
    ], check=True)
    return out_mp4


def main() -> None:
    ap = argparse.ArgumentParser(description="Motor Showcase de Evidencia (iPhone Studio) para El Socio")
    ap.add_argument("--spec", required=True, help="Ruta al archivo JSON con escenas y cierre editorial")
    ap.add_argument("--out", required=True, help="Ruta del MP4 final 1080x1920")
    ap.add_argument("--regen-voice", action="store_true", help="Forzar resíntesis de voz PRO")
    args = ap.parse_args()
    out = produce_showcase(Path(args.spec), Path(args.out), regen_voice=args.regen_voice)
    print(f"OK: {out} ({out.stat().st_size // 1024}KB)")


if __name__ == "__main__":
    main()
