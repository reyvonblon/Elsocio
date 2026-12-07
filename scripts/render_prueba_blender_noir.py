#!/usr/bin/env python3
"""Orquestador del Prototipo Set 3D #1 Cine Noir 2.5D en Blender 4.5 EEVEE Next (HP GPU).

Flujo 100% aislado en `D:\\ElSocioWorker` (cero archivos en `C:`):
  1. Sube `blender_terraza_noir.py` + sprite PNG transparente a `D:\\ElSocioWorker\\blender_jobs\\<job>`.
  2. Renderiza 225 frames (7.5 s @ 30 fps, 1080×1920) en Blender 4.5.10 LTS EEVEE Next sobre la GTX 1650,
     mide tiempo exacto y confirma VRAM liberada al salir (`nvidia-smi`).
  3. Aplica postproceso cinematográfico en FFmpeg (grano fino de cine, viñeta editorial y contraste dark-luxury)
     y exporta `frame_0.jpg`, `frame_telefono.jpg` y el video base.
  4. Mezcla el diseño sonoro completo a -14 LUFS: timbre `RING-RING!` sincronizado a los pulsos rojos
     (1.60 s, 2.50 s, 3.47 s), clic al descolgar (4.30 s), voz real del Galaxy S5 (`Enceladus`) entrando en
     4.42 s + loop nocturno de bajo jazz-noir (-20 dB).
  5. Entrega `terraza_test.mp4`, `frame_0.jpg` y `frame_telefono.jpg` en `redes/previews/prueba_blender_noir/`.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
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
import render_serie_socio  # noqa: E402
import voz_socio_s5  # noqa: E402

OUT_DEFECTO = PROJECT_ROOT / "redes" / "previews" / "prueba_mixamo_8s"
BLENDER_SCRIPT = PROJECT_ROOT / "scripts" / "blender_terraza_noir.py"
RIG_SCRIPT = PROJECT_ROOT / "scripts" / "blender_socio_rig.py"
FPS = 24
FRAMES_TEST = 192  # 8.0 s @ 24 fps (estándar cine/animación)

# Postproceso cinematográfico `colorimetria-pro` (dark-luxury noir: grano sutil + viñeta editorial + contraste limpio)
FILTRO_CINE_NOIR = (
    "eq=contrast=1.06:brightness=-0.01:saturation=0.96,"
    "vignette=PI/4.6,"
    "noise=alls=5:allf=t+u"
)


def _generar_audio_prueba_noir(out_m4a: Path, dur_s: float, voz_s5_wav: Path) -> dict[str, object]:
    """Mezcla timbre RING-RING! + clic altavoz + bajo jazz-noir (-19 dB) + voz Enceladus v3 a -14 LUFS."""
    ff = hp_worker._ffmpeg_local()
    with tempfile.TemporaryDirectory(prefix="noir_audio_") as tmp_s:
        tmp = Path(tmp_s)
        sfx_wav = tmp / "sfx.wav"
        bed_wav = tmp / "bed.wav"
        voz_trim = tmp / "voz_trim.wav"

        tiene_voz = False
        if voz_s5_wav.is_file():
            subprocess.run(
                [ff, "-y", "-v", "error", "-i", str(voz_s5_wav),
                 "-af", "silenceremove=start_periods=1:start_silence=0.05:start_threshold=-45dB,"
                        "areverse,silenceremove=start_periods=1:start_silence=0.08:start_threshold=-45dB,areverse",
                 "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(voz_trim)],
                check=True, capture_output=True, timeout=30,
            )
            tiene_voz = voz_trim.is_file() and voz_trim.stat().st_size > 4000

        # 3 ráfagas sincronizadas a frames [16..31], [44..59], [70..86] @ 24fps + clic altavoz en 4.02s
        n_total = int(round(dur_s * render_serie_socio.SR_MIX))
        sfx_buf = [0.0] * n_total
        render_serie_socio._add_buf(sfx_buf, 16 / FPS, render_serie_socio._sfx_ring(0.60), gain=0.50)
        render_serie_socio._add_buf(sfx_buf, 44 / FPS, render_serie_socio._sfx_ring(0.60), gain=0.58)
        render_serie_socio._add_buf(sfx_buf, 70 / FPS, render_serie_socio._sfx_ring(0.62), gain=0.60)
        render_serie_socio._add_buf(sfx_buf, 4.02, render_serie_socio._sfx_click(0.10, 1050.0), gain=0.58)

        dummy_sfx = tmp / "dummy_sfx.wav"
        render_serie_socio._generar_cama_jazz_noir_y_sfx(
            dummy_sfx,
            bed_wav,
            dur_s,
            {
                "descolgar": 4.02, "whip_e2": 99.0, "sello_94": 99.0,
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

        out_m4a.parent.mkdir(parents=True, exist_ok=True)
        if tiene_voz:
            fc = (
                "[0:a]volume=0.72[sfx];"
                "[1:a]volume=-19dB[bed];"
                "[2:a]adelay=4160|4160,volume=1.08[voz];"
                "[sfx][bed][voz]amix=inputs=3:duration=longest:normalize=0,"
                "loudnorm=I=-14:TP=-1.0:LRA=9[mix]"
            )
            subprocess.run(
                [ff, "-y", "-v", "error", "-i", str(sfx_wav), "-i", str(bed_wav), "-i", str(voz_trim),
                 "-filter_complex", fc, "-map", "[mix]", "-t", f"{dur_s:.3f}",
                 "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k", str(out_m4a)],
                check=True, capture_output=True, timeout=45,
            )
        else:
            fc = (
                "[0:a]volume=0.78[sfx];"
                "[1:a]volume=-17dB[bed];"
                "[sfx][bed]amix=inputs=2:duration=first:normalize=0,"
                "loudnorm=I=-14:TP=-1.0:LRA=9[mix]"
            )
            subprocess.run(
                [ff, "-y", "-v", "error", "-i", str(sfx_wav), "-i", str(bed_wav),
                 "-filter_complex", fc, "-map", "[mix]", "-t", f"{dur_s:.3f}",
                 "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k", str(out_m4a)],
                check=True, capture_output=True, timeout=45,
            )
    return {"ok": True, "audio": str(out_m4a), "con_voz_enceladus": tiene_voz}


def ejecutar_prueba_blender(
    out_dir: Path,
    *,
    frames: int = FRAMES_TEST,
    samples: int = 6,
    mp4_name: str = "prueba_socio_mixamo_8s.mp4",
) -> dict[str, object]:
    t_total0 = time.monotonic()
    out_local = Path(out_dir).expanduser().resolve()
    out_local.mkdir(parents=True, exist_ok=True)

    if not hp_worker.hp_disponible(timeout=2.0):
        return {"ok": False, "motivo": "HP GPU apagada o inaccesible por SSH (timeout 2s)."}

    bins = hp_worker._detectar_herramientas_remotas()
    blender_exe = bins.get("blender", "")
    ffmpeg_exe = bins.get("ffmpeg", "")
    if not blender_exe or not ffmpeg_exe:
        return {"ok": False, "motivo": f"Faltan binarios en D:\\ElSocioWorker (blender={bool(blender_exe)}, ffmpeg={bool(ffmpeg_exe)})"}

    voz_s5_wav = PROJECT_ROOT / "redes" / "previews" / "prueba_enceladus_v3" / "01_alo_trago.wav"
    if not voz_s5_wav.is_file():
        voz_s5_wav = PROJECT_ROOT / "redes" / "previews" / "prueba_enceladus_v2" / "01_alo_trago.wav"
    if not voz_s5_wav.is_file():
        voz_s5_wav = out_local / "voz_s5_enceladus_prueba.wav"
        if not voz_s5_wav.is_file():
            voz_socio_s5.sintetizar_voz_enceladus("¿Aló? Espero que esto valga interrumpirme el trago.", voz_s5_wav)

    job_id = f"noir_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    job_win = f"{hp_worker.BLENDER_JOBS_WIN}\\{job_id}"
    job_scp = f"D:/ElSocioWorker/blender_jobs/{job_id}"

    ok_mk, _, err_mk = hp_worker._ssh_ps(
        f"New-Item -ItemType Directory -Force -Path '{job_win}','{job_win}\\frames' | Out-Null",
        timeout=15,
    )
    if not ok_mk:
        return {"ok": False, "motivo": f"No se pudo crear carpeta remota: {err_mk}"}

    # Subir scripts bpy (escena + rig 3D Mixamo) y WAV para lip-sync automático del bigote
    for src_f, dst_name in (
        (BLENDER_SCRIPT, "blender_terraza_noir.py"),
        (RIG_SCRIPT, "blender_socio_rig.py"),
        (voz_s5_wav, "voz_lipsync.wav"),
    ):
        if not src_f.is_file():
            continue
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
& "{blender_exe}" -b -P "$job\blender_terraza_noir.py" -- --out "$job" --frames {int(frames)} --samples {int(samples)} --wav-lipsync "$job\voz_lipsync.wav"
$rcB = $LASTEXITCODE
$sw.Stop()
$renderSec = [math]::Round($sw.Elapsed.TotalSeconds, 2)
if ($rcB -ne 0) {{ Write-Error "Blender fallo con codigo $rcB"; exit $rcB }}

$vramPost = (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1).Trim()

# Postproceso cinematografico en FFmpeg (grano sutil, vineta editorial, contraste dark-luxury)
$vf = "{FILTRO_CINE_NOIR}"
& "{ffmpeg_exe}" -y -v error -i "$job\frames\frame_0020.png" -vf $vf -q:v 2 "$job\f_idle.jpg"
& "{ffmpeg_exe}" -y -v error -i "$job\frames\frame_0072.png" -vf $vf -q:v 2 "$job\f_telefono.jpg"
& "{ffmpeg_exe}" -y -v error -i "$job\frames\frame_0130.png" -vf $vf -q:v 2 "$job\f_hablando.jpg"
& "{ffmpeg_exe}" -y -v error -framerate {FPS} -i "$job\frames\frame_%04d.png" -vf $vf -c:v libx264 -crf 17 -pix_fmt yuv420p -movflags +faststart "$job\terraza_raw.mp4"
if ($LASTEXITCODE -ne 0) {{ Write-Error "FFmpeg fallo en postproceso"; exit $LASTEXITCODE }}

Write-Output "HP_NOIR_OK|render_s=$renderSec|vram_post_mb=$vramPost"
"""
    ps_local = out_local / f".{job_id}.ps1"
    ps_local.write_text(ps_run, encoding="utf-8")
    try:
        up_ps = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", str(ps_local), f"{hp_worker.HP_HOST}:{job_scp}/run_noir.ps1"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=30, check=False,
        )
        if up_ps.returncode != 0:
            return {"ok": False, "motivo": f"Error scp run_noir.ps1: {(up_ps.stderr or up_ps.stdout)[:200]}"}
    finally:
        ps_local.unlink(missing_ok=True)

    ok_r, out_r, err_r = hp_worker._ssh(
        f'powershell -NoProfile -ExecutionPolicy Bypass -File "{job_win}\\run_noir.ps1"',
        timeout=900,
    )
    if not ok_r or "HP_NOIR_OK" not in out_r:
        hp_worker._ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)
        return {
            "ok": False,
            "motivo": "Falló render Blender EEVEE Next en HP GPU",
            "stderr": (err_r or out_r)[-800:],
        }

    render_s = 0.0
    vram_post_mb = ""
    rig_info: dict[str, object] = {}
    for ln in out_r.splitlines():
        if ln.startswith("HP_NOIR_OK|"):
            for p in ln.split("|")[1:]:
                if p.startswith("render_s="):
                    try:
                        render_s = float(p.split("=", 1)[1].strip())
                    except ValueError:
                        pass
                elif p.startswith("vram_post_mb="):
                    vram_post_mb = p.split("=", 1)[1].strip()
        elif ln.startswith("MIXAMO_RIG_OK|"):
            try:
                rig_info = json.loads(ln.split("|", 1)[1])
            except Exception:
                pass

    # Traer video base y 3 frames clave al Mac
    raw_mp4 = out_local / ".terraza_raw.mp4"
    f_idle = out_local / "f_idle.jpg"
    f_tel = out_local / "f_telefono.jpg"
    f_hab = out_local / "f_hablando.jpg"
    for remote_n, local_p in (
        ("terraza_raw.mp4", raw_mp4),
        ("f_idle.jpg", f_idle),
        ("f_telefono.jpg", f_tel),
        ("f_hablando.jpg", f_hab),
    ):
        subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", f"{hp_worker.HP_HOST}:{job_scp}/{remote_n}", str(local_p)],
            capture_output=True, encoding="utf-8", errors="replace", timeout=120, check=True,
        )

    hp_worker._ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)

    # Mezclar audio (timbre + bajo jazz-noir + voz Enceladus v3) y ensamblar MP4 final
    dur_s = round(frames / float(FPS), 2)
    mix_m4a = out_local / ".noir_audio.m4a"
    audio_info = _generar_audio_prueba_noir(mix_m4a, dur_s, voz_s5_wav)

    final_mp4 = out_local / mp4_name
    ff = hp_worker._ffmpeg_local()
    subprocess.run(
        [ff, "-y", "-v", "error", "-i", str(raw_mp4), "-i", str(mix_m4a),
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(final_mp4)],
        check=True, capture_output=True, timeout=60,
    )
    raw_mp4.unlink(missing_ok=True)
    mix_m4a.unlink(missing_ok=True)

    return {
        "ok": final_mp4.is_file() and f_idle.is_file() and f_tel.is_file() and f_hab.is_file(),
        "motor": "hp_gpu_blender_eevee_next",
        "frames": frames,
        "fps": FPS,
        "duracion_video_s": dur_s,
        "render_blender_s": render_s,
        "sec_por_frame": round(render_s / max(1, frames), 3),
        "duracion_total_s": round(time.monotonic() - t_total0, 2),
        "vram_post_proceso_mb": vram_post_mb,
        "rig_info": rig_info,
        "mp4": str(final_mp4),
        "f_idle": str(f_idle),
        "f_telefono": str(f_tel),
        "f_hablando": str(f_hab),
        "voz_s5_prueba": str(voz_s5_wav),
        "con_voz_enceladus": audio_info.get("con_voz_enceladus", False),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Renderiza el Set 3D #1 Terraza Noir en Blender EEVEE (HP GPU).")
    ap.add_argument("--out", default=str(OUT_DEFECTO), help="Carpeta destino en el Mac.")
    ap.add_argument("--frames", type=int, default=FRAMES_TEST, help="Número de frames (default 168 = 7.0s @ 24fps).")
    ap.add_argument("--samples", type=int, default=6, help="Samples TAA de EEVEE Next (default 6 para <0.8s/frame).")
    args = ap.parse_args()
    res = ejecutar_prueba_blender(Path(args.out), frames=args.frames, samples=args.samples)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
