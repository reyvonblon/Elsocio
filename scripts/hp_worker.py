#!/usr/bin/env python3
"""Control remoto del nodo trabajador Windows HP GPU (`hp-gpu` / 192.168.1.40) desde el Mac.

Solo stdlib de Python (`subprocess`, `urllib`, `json`, `argparse`, `pathlib`, `base64`, `tarfile`).
Todo el trabajo remoto vive aislado en `D:\\ElSocioWorker` sin tocar el disco `C:` ni archivos personales.

Soporta:
  - `--ping`          : chequeo rápido (<=2s timeout TCP) de GPU GTX 1650, Ollama, Blender, Node, FFmpeg NVENC y XTTS-v2.
  - `--render-3d`     : render headless de Blender 4.5 LTS.
  - `--render-serie`  : render de composición Remotion (`SerieSocio.tsx`) + ensamblaje MP4 con `h264_nvenc`
                        (fallback `libx264`) + exportación de portada `cover` (Frame 0) y `frame_medio.jpg`.
  - `--tts-xtts`      : síntesis local de voz barítono XTTS-v2 en CUDA (GTX 1650) + cadena FFmpeg `-14 LUFS`,
                        con soporte de clonación vía `EL_SOCIO_VOICE_WAV` y fallback automático a Edge-TTS grave.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.request
import uuid
import wave
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import vram_lock  # noqa: E402

HP_HOST = os.environ.get("HP_GPU_SSH_HOST", "hp-gpu")
HP_IP = os.environ.get("HP_GPU_IP", "192.168.1.40")
OLLAMA_PORT = int(os.environ.get("HP_OLLAMA_PORT", "11434"))
WORKER_ROOT_WIN = r"D:\ElSocioWorker"
BLENDER_JOBS_WIN = r"D:\ElSocioWorker\blender_jobs"
REMOTION_DIR_WIN = r"D:\ElSocioWorker\remotion\video-logo"
REMOTION_JOBS_WIN = r"D:\ElSocioWorker\remotion_jobs"
RENDERS_OUT_WIN = r"D:\ElSocioWorker\renders_out"
TTS_ENV_WIN = r"D:\ElSocioWorker\tts_env"
TTS_MODELS_WIN = r"D:\ElSocioWorker\tts_models"
TTS_JOBS_WIN = r"D:\ElSocioWorker\tts_jobs"

XTTS_MODEL_ID = "tts_models/multilingual/multi-dataset/xtts_v2"
XTTS_SPEAKER_DEFECTO = "Damien Black"
XTTS_SPEED_DEFECTO = 0.93
EDGE_FALLBACK_VOZ = "es-ES-AlvaroNeural"
EDGE_FALLBACK_RATE = "-5%"
EDGE_FALLBACK_PITCH = "-5Hz"

# Cadena de masterización "barítono nocturno" compartida entre HP (XTTS-v2) y Mac (Edge-TTS):
# - Corte de barro <60Hz (highpass)
# - Calidez nocturna en graves 120Hz (+2.5 dB)
# - Limpieza suave de caja 280Hz (-1.6 dB) + presencia clara 3.2kHz (+1.0 dB) + control sibilancia 6.8kHz (-1.2 dB)
# - Compresor suave de estudio (2.6:1)
# - Normalización EBU R128 a -14 LUFS (True Peak <= -1.0 dBTP), SIN ralentizar ni acelerar la voz.
FILTRO_BARITONO_NOCTURNO = (
    "highpass=f=60:poles=2,"
    "equalizer=f=120:t=q:w=1.1:g=2.5,"
    "equalizer=f=280:t=q:w=1.3:g=-1.6,"
    "equalizer=f=3200:t=q:w=1.4:g=1.0,"
    "equalizer=f=6800:t=q:w=1.6:g=-1.2,"
    "acompressor=threshold=-18dB:ratio=2.6:attack=12:release=140,"
    "loudnorm=I=-14:TP=-1.0:LRA=9"
)

# Filtro realista de llamada telefónica (300–3200 Hz) para la voz de la cliente en pánico.
FILTRO_TELEFONO_CLIENTE = (
    "highpass=f=300:poles=2,"
    "lowpass=f=3200:poles=2,"
    "acompressor=threshold=-20dB:ratio=3.5:attack=8:release=100,"
    "loudnorm=I=-14:TP=-1.0:LRA=8"
)


def _puerto_abierto(ip: str, puerto: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((ip, puerto), timeout=timeout):
            return True
    except OSError:
        return False


def hp_disponible(timeout: float = 2.0) -> bool:
    """Comprobación ultrarrápida (<=2s) de si la HP GPU está encendida y accesible por SSH."""
    return _puerto_abierto(HP_IP, 22, timeout=timeout)


def _ssh(cmd: str, *, timeout: int = 15) -> tuple[bool, str, str]:
    try:
        proc = subprocess.run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=2", HP_HOST, cmd],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return proc.returncode == 0, (proc.stdout or "").strip(), (proc.stderr or "").strip()
    except Exception as exc:
        return False, "", str(exc)


def _ssh_ps(script_ps: str, *, timeout: int = 30) -> tuple[bool, str, str]:
    """Ejecuta un script PowerShell en la HP usando -EncodedCommand (inmune a comillas y CP850)."""
    enc = base64.b64encode(script_ps.encode("utf-16le")).decode("ascii")
    try:
        proc = subprocess.run(
            ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=2", HP_HOST,
             "powershell", "-NoProfile", "-EncodedCommand", enc],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return proc.returncode == 0, (proc.stdout or "").strip(), (proc.stderr or "").strip()
    except Exception as exc:
        return False, "", str(exc)


def _detectar_herramientas_remotas() -> dict[str, str]:
    ps = r"""
$ProgressPreference = 'SilentlyContinue'
$blender = Get-ChildItem 'D:\ElSocioWorker\blender' -Filter blender.exe -Recurse -ErrorAction SilentlyContinue |
  Select-Object -First 1 -ExpandProperty FullName
$node = Get-ChildItem 'D:\ElSocioWorker\node' -Filter node.exe -Recurse -ErrorAction SilentlyContinue |
  Select-Object -First 1 -ExpandProperty FullName
$ffmpeg = Get-ChildItem 'D:\ElSocioWorker\ffmpeg' -Filter ffmpeg.exe -Recurse -ErrorAction SilentlyContinue |
  Select-Object -First 1 -ExpandProperty FullName
$browser = @('C:\Program Files\Google\Chrome\Application\chrome.exe','C:\Program Files (x86)\Google\Chrome\Application\chrome.exe','C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe') |
  Where-Object { Test-Path $_ } | Select-Object -First 1
$xttsPy = ''
if (Test-Path 'D:\ElSocioWorker\tts_env\Scripts\python.exe') {
  $xttsPy = 'D:\ElSocioWorker\tts_env\Scripts\python.exe'
}
$nvenc = ""
if ($ffmpeg) {
  $encOut = & $ffmpeg -hide_banner -encoders 2>$null | Select-String 'h264_nvenc'
  if ($encOut) { $nvenc = "h264_nvenc" }
}
@{
  blender = [string]$blender
  node = [string]$node
  ffmpeg = [string]$ffmpeg
  browser = [string]$browser
  nvenc = [string]$nvenc
  xtts_python = [string]$xttsPy
} | ConvertTo-Json -Compress
"""
    ok, out, _ = _ssh_ps(ps, timeout=20)
    if ok and out:
        for linea in reversed(out.splitlines()):
            s = linea.strip()
            if s.startswith("{") and s.endswith("}"):
                try:
                    return json.loads(s)
                except json.JSONDecodeError:
                    pass
    return {"blender": "", "node": "", "ffmpeg": "", "browser": "", "nvenc": "", "xtts_python": ""}


def _detectar_blender_remoto() -> str:
    return _detectar_herramientas_remotas().get("blender", "")


def ping_hp() -> dict[str, object]:
    """Verifica en <=2s TCP si la HP está prendida, GPU (nvidia-smi), Ollama, Blender, Node, FFmpeg y XTTS-v2."""
    t0 = time.monotonic()
    if not hp_disponible(timeout=2.0):
        return {
            "ok": False,
            "online": False,
            "ip": HP_IP,
            "latencia_s": round(time.monotonic() - t0, 3),
            "motivo": "hp_apagada_o_sin_red",
        }

    # 1) Ollama HTTP check (<= 1.5s)
    ollama_ok = False
    modelos_ollama: list[str] = []
    try:
        with urllib.request.urlopen(f"http://{HP_IP}:{OLLAMA_PORT}/api/tags", timeout=1.5) as resp:
            if resp.status == 200:
                datos = json.loads(resp.read().decode("utf-8"))
                ollama_ok = True
                modelos_ollama = [str(m.get("name") or "") for m in (datos.get("models") or [])]
    except Exception:
        ollama_ok = False

    # 2) nvidia-smi + herramientas portables en D:\ElSocioWorker
    ok_gpu, out_gpu, _ = _ssh(
        "nvidia-smi --query-gpu=name,memory.total,memory.free,temperature.gpu --format=csv,noheader",
        timeout=6,
    )
    gpu_info: dict[str, str] = {}
    if ok_gpu and out_gpu:
        partes = [p.strip() for p in out_gpu.splitlines()[0].split(",")]
        if len(partes) >= 4:
            gpu_info = {
                "nombre": partes[0],
                "vram_total": partes[1],
                "vram_libre": partes[2],
                "temperatura_c": partes[3],
            }

    bins = _detectar_herramientas_remotas()

    return {
        "ok": True,
        "online": True,
        "ip": HP_IP,
        "latencia_s": round(time.monotonic() - t0, 3),
        "gpu": gpu_info,
        "ollama_ok": ollama_ok,
        "ollama_modelos": modelos_ollama,
        "blender_ok": bool(bins.get("blender")),
        "blender_bin": bins.get("blender", ""),
        "node_ok": bool(bins.get("node")),
        "node_bin": bins.get("node", ""),
        "ffmpeg_ok": bool(bins.get("ffmpeg")),
        "ffmpeg_bin": bins.get("ffmpeg", ""),
        "nvenc_ok": bool(bins.get("nvenc")),
        "browser_bin": bins.get("browser", ""),
        "xtts_ok": bool(bins.get("xtts_python")),
        "xtts_python_bin": bins.get("xtts_python", ""),
    }


def _empaquetar_proyecto_remotion(video_logo_dir: Path) -> bytes:
    """Crea un tar.gz en memoria del código fuente y public/ de Remotion (sin node_modules ni out/)."""
    buf = io.BytesIO()
    incluir = ("src", "public", "package.json", "package-lock.json", "remotion.config.ts", "tsconfig.json")
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for rel in incluir:
            ruta = video_logo_dir / rel
            if ruta.exists():
                tf.add(ruta, arcname=rel)
    return buf.getvalue()


def sincronizar_remotion_hp(video_logo_dir: Path | None = None, *, timeout_s: int = 360) -> dict[str, object]:
    """Sincroniza `redes/video-logo` a `D:\\ElSocioWorker\\remotion\\video-logo` e instala deps SOLO en D:."""
    src_dir = (PROJECT_ROOT / "redes" / "video-logo") if video_logo_dir is None else Path(video_logo_dir)
    if not (src_dir / "package.json").is_file():
        return {"ok": False, "motivo": f"No existe package.json en {src_dir}"}

    bins = _detectar_herramientas_remotas()
    node_exe = bins.get("node", "")
    if not node_exe:
        return {"ok": False, "motivo": "No hay node.exe portable en D:\\ElSocioWorker\\node"}

    tar_bytes = _empaquetar_proyecto_remotion(src_dir)
    tmp_local = PROJECT_ROOT / "redes" / "renders_hp" / "_sync_video_logo.tar.gz"
    tmp_local.parent.mkdir(parents=True, exist_ok=True)
    tmp_local.write_bytes(tar_bytes)

    try:
        ok_mk, _, err_mk = _ssh_ps(
            r"New-Item -ItemType Directory -Force -Path 'D:\ElSocioWorker\tmp','D:\ElSocioWorker\npm_cache','D:\ElSocioWorker\remotion\video-logo','D:\ElSocioWorker\remotion_jobs' | Out-Null",
            timeout=15,
        )
        if not ok_mk:
            return {"ok": False, "motivo": f"No se pudo preparar D:\\ElSocioWorker\\remotion: {err_mk}"}

        up = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", str(tmp_local), f"{HP_HOST}:D:/ElSocioWorker/tmp/video_logo.tar.gz"],
            capture_output=True, text=True, timeout=60, check=False,
        )
        if up.returncode != 0:
            return {"ok": False, "motivo": f"Error scp subiendo proyecto Remotion: {(up.stderr or up.stdout).strip()[:240]}"}

        ps_install = rf"""
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
$env:TEMP = "D:\ElSocioWorker\tmp"
$env:TMP = "D:\ElSocioWorker\tmp"
$env:npm_config_cache = "D:\ElSocioWorker\npm_cache"
$nodeDir = Split-Path -Parent "{node_exe}"
$env:PATH = "$nodeDir;$env:PATH"
$dest = "D:\ElSocioWorker\remotion\video-logo"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
tar -xzf "D:\ElSocioWorker\tmp\video_logo.tar.gz" -C $dest
if ($LASTEXITCODE -ne 0) {{ exit $LASTEXITCODE }}
Remove-Item -Force "D:\ElSocioWorker\tmp\video_logo.tar.gz" -ErrorAction SilentlyContinue
Set-Location $dest
if (-not (Test-Path "$dest\node_modules\.bin\remotion.cmd")) {{
  & "$nodeDir\npm.cmd" ci --no-audit --no-fund --cache "D:\ElSocioWorker\npm_cache"
  if ($LASTEXITCODE -ne 0) {{
    & "$nodeDir\npm.cmd" install --no-audit --no-fund --cache "D:\ElSocioWorker\npm_cache"
    if ($LASTEXITCODE -ne 0) {{ exit $LASTEXITCODE }}
  }}
}}
Write-Output "SYNC_OK"
"""
        ok_in, out_in, err_in = _ssh_ps(ps_install, timeout=timeout_s)
        if not ok_in or "SYNC_OK" not in out_in:
            return {
                "ok": False,
                "motivo": "Falló sincronización/instalación de Remotion en D:\\ElSocioWorker",
                "detalle": (err_in or out_in)[-600:],
            }
        return {"ok": True, "node_bin": node_exe, "ffmpeg_bin": bins.get("ffmpeg", ""), "nvenc": bool(bins.get("nvenc"))}
    finally:
        tmp_local.unlink(missing_ok=True)


def render_serie_remoto(
    props: dict,
    out_dir: Path,
    *,
    audio_path: Path | None = None,
    composicion: str = "SerieSocio",
    nombre_mp4: str = "episodio_01_piloto.mp4",
    nombre_cover: str = "cover_piloto_01.jpg",
    nombre_medio: str = "frame_medio.jpg",
    frame_medio_idx: int = 450,
    timeout_s: int = 480,
) -> dict[str, object]:
    """Delega render completo de `SerieSocio.tsx` + ensamblaje MP4 (NVENC) a `D:\\ElSocioWorker` en la HP."""
    t0 = time.monotonic()
    if not hp_disponible(timeout=2.0):
        return {"ok": False, "motivo": "HP GPU apagada o inaccesible por SSH (timeout 2s).", "fallback_mac": True}

    bins = _detectar_herramientas_remotas()
    node_exe = bins.get("node", "")
    ffmpeg_exe = bins.get("ffmpeg", "")
    browser_exe = bins.get("browser", "")
    if not node_exe or not ffmpeg_exe:
        return {
            "ok": False,
            "motivo": f"Faltan binarios portables en D:\\ElSocioWorker (node={bool(node_exe)}, ffmpeg={bool(ffmpeg_exe)})",
            "fallback_mac": True,
        }

    sync = sincronizar_remotion_hp()
    if not sync.get("ok"):
        return {"ok": False, "motivo": str(sync.get("motivo") or "sync_error"), "detalle": sync.get("detalle", ""), "fallback_mac": True}

    out_local = Path(out_dir).expanduser().resolve()
    out_local.mkdir(parents=True, exist_ok=True)

    job_id = f"serie_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    job_win = f"{REMOTION_JOBS_WIN}\\{job_id}"
    job_scp = f"D:/ElSocioWorker/remotion_jobs/{job_id}"

    props_tmp = out_local / f".{job_id}_props.json"
    props_tmp.write_text(json.dumps(props, ensure_ascii=False, indent=2), encoding="utf-8")

    try:
        ok_mk, _, err_mk = _ssh_ps(
            f"New-Item -ItemType Directory -Force -Path '{job_win}','{job_win}\\frames' | Out-Null",
            timeout=15,
        )
        if not ok_mk:
            return {"ok": False, "motivo": f"No se pudo crear job en D: {err_mk}", "fallback_mac": True}

        # Subir props.json y audio.m4a (si existe)
        up_p = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", str(props_tmp), f"{HP_HOST}:{job_scp}/props.json"],
            capture_output=True, text=True, timeout=30, check=False,
        )
        if up_p.returncode != 0:
            return {"ok": False, "motivo": f"Error scp props.json: {(up_p.stderr or up_p.stdout)[:200]}", "fallback_mac": True}

        tiene_audio = False
        audio_ext = ".m4a"
        if audio_path and Path(audio_path).is_file():
            audio_ext = Path(audio_path).suffix.lower() or ".m4a"
            up_a = subprocess.run(
                ["scp", "-q", "-o", "BatchMode=yes", str(audio_path), f"{HP_HOST}:{job_scp}/audio{audio_ext}"],
                capture_output=True, text=True, timeout=60, check=False,
            )
            tiene_audio = up_a.returncode == 0

        audio_arg_win = f"{job_win}\\audio{audio_ext}" if tiene_audio else ""

        ps_render = rf"""
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
$env:TEMP = "D:\ElSocioWorker\tmp"
$env:TMP = "D:\ElSocioWorker\tmp"
$env:npm_config_cache = "D:\ElSocioWorker\npm_cache"
$nodeDir = Split-Path -Parent "{node_exe}"
$ffDir = Split-Path -Parent "{ffmpeg_exe}"
$env:PATH = "$nodeDir;$ffDir;$env:PATH"

$proj = "D:\ElSocioWorker\remotion\video-logo"
$job = "{job_win}"
$framesDir = "$job\frames"
Set-Location $proj

# 1) Render de frames PNG con Remotion en la HP (concurrencia 4, sin tocar C:)
$remCli = "$proj\node_modules\@remotion\cli\remotion-cli.js"
$remArgs = @($remCli, "render", "{composicion}", $framesDir, "--sequence", "--image-format=png", "--props", "$job\props.json", "--is-production=false", "--concurrency=4")
if ("{browser_exe}" -ne "") {{
  $remArgs += @("--browser-executable", "{browser_exe}")
}}
& "{node_exe}" @remArgs
if ($LASTEXITCODE -ne 0) {{ Write-Error "Remotion render falló con código $LASTEXITCODE"; exit $LASTEXITCODE }}

# 2) Detectar patrón exacto de frames (element-000.png / element-0000.png)
$pngs = Get-ChildItem $framesDir -Filter "*.png" | Sort-Object Name
if ($pngs.Count -eq 0) {{ Write-Error "Remotion no produjo frames PNG"; exit 1 }}
$first = $pngs[0]
$base = [System.IO.Path]::GetFileNameWithoutExtension($first.Name)
$idxDash = $base.LastIndexOf("-")
$prefix = $base.Substring(0, $idxDash)
$digits = $base.Length - $idxDash - 1
$startNum = [int]$base.Substring($idxDash + 1)
$pattern = "$framesDir\$prefix-%0$($digits)d.png"

# 3) Exportar portada dedicada JPG 9:16 (Frame 0) y frame medio
$coverOut = "$job\{nombre_cover}"
$medioIdx = [Math]::Min($pngs.Count - 1, [Math]::Max(0, {int(frame_medio_idx)}))
$medioSrc = $pngs[$medioIdx].FullName
$medioOut = "$job\{nombre_medio}"

& "{ffmpeg_exe}" -y -v error -i $first.FullName -q:v 2 $coverOut
& "{ffmpeg_exe}" -y -v error -i $medioSrc -q:v 2 $medioOut

# 4) Ensamblar MP4 con h264_nvenc (GTX 1650) y fallback automático a libx264
$mp4Out = "$job\{nombre_mp4}"
$audioIn = "{audio_arg_win}"
$codecUsado = "h264_nvenc"

function Ensamblar([string]$codec) {{
  $ffArgs = @("-y", "-v", "error", "-framerate", "30", "-start_number", "$startNum", "-i", $pattern)
  if ($audioIn -ne "" -and (Test-Path $audioIn)) {{
    $ffArgs += @("-i", $audioIn)
  }}
  if ($codec -eq "h264_nvenc") {{
    $ffArgs += @("-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20", "-pix_fmt", "yuv420p")
  }} else {{
    $ffArgs += @("-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p")
  }}
  if ($audioIn -ne "" -and (Test-Path $audioIn)) {{
    $ffArgs += @("-c:a", "aac", "-b:a", "192k", "-shortest")
  }}
  $ffArgs += @("-movflags", "+faststart", $mp4Out)
  & "{ffmpeg_exe}" @ffArgs
  return $LASTEXITCODE
}}

$rc = Ensamblar "h264_nvenc"
if ($rc -ne 0 -or -not (Test-Path $mp4Out)) {{
  $codecUsado = "libx264"
  $rc = Ensamblar "libx264"
  if ($rc -ne 0) {{ Write-Error "FFmpeg falló ensamblando MP4 (rc=$rc)"; exit $rc }}
}}

Write-Output "HP_RENDER_OK|frames=$($pngs.Count)|codec=$codecUsado"
"""
        ps_local = out_local / f".{job_id}_run.ps1"
        ps_local.write_text(ps_render, encoding="utf-8")
        try:
            up_ps = subprocess.run(
                ["scp", "-q", "-o", "BatchMode=yes", str(ps_local), f"{HP_HOST}:{job_scp}/run_render.ps1"],
                capture_output=True, encoding="utf-8", errors="replace", timeout=30, check=False,
            )
            if up_ps.returncode != 0:
                return {"ok": False, "motivo": f"Error scp run_render.ps1: {(up_ps.stderr or up_ps.stdout)[:200]}", "fallback_mac": True}
        finally:
            ps_local.unlink(missing_ok=True)

        ok_r, out_r, err_r = _ssh(
            f'powershell -NoProfile -ExecutionPolicy Bypass -File "{job_win}\\run_render.ps1"',
            timeout=timeout_s,
        )
        if not ok_r or "HP_RENDER_OK" not in out_r:
            _ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)
            return {
                "ok": False,
                "motivo": "Falló render Remotion/FFmpeg en HP GPU",
                "stderr": (err_r or out_r)[-700:],
                "fallback_mac": True,
            }

        codec_usado = "h264_nvenc"
        frames_count = 0
        for ln in out_r.splitlines():
            if ln.startswith("HP_RENDER_OK|"):
                for parte in ln.split("|")[1:]:
                    if parte.startswith("codec="):
                        codec_usado = parte.split("=", 1)[1].strip()
                    elif parte.startswith("frames="):
                        try:
                            frames_count = int(parte.split("=", 1)[1].strip())
                        except ValueError:
                            pass

        # Traer MP4, cover JPG y frame medio al Mac
        entregables = (nombre_mp4, nombre_cover, nombre_medio)
        traidos: dict[str, str] = {}
        for nombre in entregables:
            dest_local = out_local / nombre
            dl = subprocess.run(
                ["scp", "-q", "-o", "BatchMode=yes", f"{HP_HOST}:{job_scp}/{nombre}", str(dest_local)],
                capture_output=True, text=True, timeout=120, check=False,
            )
            if dl.returncode == 0 and dest_local.is_file():
                traidos[nombre] = str(dest_local)

        # Limpiar job temporal en D:\ElSocioWorker\remotion_jobs
        _ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)

        ok_final = (nombre_mp4 in traidos) and (nombre_cover in traidos) and (nombre_medio in traidos)
        return {
            "ok": ok_final,
            "motor": "hp_gpu",
            "codec": codec_usado,
            "frames": frames_count,
            "duracion_s": round(time.monotonic() - t0, 2),
            "mp4": traidos.get(nombre_mp4, ""),
            "cover": traidos.get(nombre_cover, ""),
            "frame_medio": traidos.get(nombre_medio, ""),
            "motivo": "" if ok_final else "No se pudieron descargar todos los entregables desde la HP",
            "fallback_mac": not ok_final,
        }
    finally:
        props_tmp.unlink(missing_ok=True)


def render_3d_remoto(script_bpy: Path, out_dir: Path, *, timeout_s: int = 300) -> dict[str, object]:
    """Envía script Python de Blender por scp a D:\\ElSocioWorker, renderiza headless y trae resultados.

    Mantiene el semáforo de VRAM (`vram_lock`) activo durante TODO el render, así
    `llm_router` sabe que no debe llamar a Ollama en la HP mientras dura.
    """
    job_id = f"job_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    with vram_lock.adquirir(job_id):
        return _render_3d_remoto_interno(script_bpy, out_dir, job_id, timeout_s=timeout_s)


def _render_3d_remoto_interno(
    script_bpy: Path, out_dir: Path, job_id: str, *, timeout_s: int = 300
) -> dict[str, object]:
    script_path = Path(script_bpy).expanduser().resolve()
    if not script_path.is_file():
        return {"ok": False, "motivo": f"No existe el script: {script_path}"}

    if not hp_disponible(timeout=2.0):
        return {"ok": False, "motivo": "HP GPU apagada o inaccesible por SSH."}

    blender_bin = _detectar_blender_remoto()
    if not blender_bin:
        return {"ok": False, "motivo": "No se encontró blender.exe en la HP."}

    out_local = Path(out_dir).expanduser().resolve()
    out_local.mkdir(parents=True, exist_ok=True)

    remote_script_win = f"{BLENDER_JOBS_WIN}\\{job_id}.py"
    remote_script_scp = f"D:/ElSocioWorker/blender_jobs/{job_id}.py"
    remote_out_win = f"{RENDERS_OUT_WIN}\\{job_id}"
    remote_out_scp = f"D:/ElSocioWorker/renders_out/{job_id}"

    t0 = time.monotonic()
    ok_mk, _, err_mk = _ssh(
        f'powershell -NoProfile -Command "New-Item -ItemType Directory -Force -Path \'{remote_out_win}\' | Out-Null"',
        timeout=10,
    )
    if not ok_mk:
        return {"ok": False, "motivo": f"No se pudo crear carpeta remota: {err_mk}"}

    up = subprocess.run(
        ["scp", "-q", "-o", "BatchMode=yes", str(script_path), f"{HP_HOST}:{remote_script_scp}"],
        capture_output=True, text=True, timeout=30, check=False,
    )
    if up.returncode != 0:
        return {"ok": False, "motivo": f"Error scp subiendo script: {(up.stderr or up.stdout).strip()[:240]}"}

    render_cmd = (
        f'powershell -NoProfile -Command "& \'{blender_bin}\' -b -P \'{remote_script_win}\' -- --out \'{remote_out_win}\'"'
    )
    ok_r, out_r, err_r = _ssh(render_cmd, timeout=timeout_s)
    duracion_render = round(time.monotonic() - t0, 2)

    if not ok_r:
        _ssh(
            f'powershell -NoProfile -Command "Remove-Item -Force -Recurse -ErrorAction SilentlyContinue \'{remote_script_win}\',\'{remote_out_win}\'"',
            timeout=10,
        )
        return {
            "ok": False,
            "motivo": "Fallo en render Blender headless",
            "duracion_s": duracion_render,
            "stderr": (err_r or out_r)[-500:],
        }

    ok_ls, out_ls, _ = _ssh(
        f'powershell -NoProfile -Command "Get-ChildItem -File \'{remote_out_win}\' | Select-Object -ExpandProperty Name"',
        timeout=10,
    )
    archivos_remotos = [ln.strip() for ln in (out_ls or "").splitlines() if ln.strip()] if ok_ls else []
    descargados: list[str] = []
    for nombre in archivos_remotos:
        destino_local = out_local / nombre
        dl = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", f"{HP_HOST}:{remote_out_scp}/{nombre}", str(destino_local)],
            capture_output=True, text=True, timeout=60, check=False,
        )
        if dl.returncode == 0 and destino_local.is_file():
            descargados.append(str(destino_local))

    _ssh(
        f'powershell -NoProfile -Command "Remove-Item -Force -Recurse -ErrorAction SilentlyContinue \'{remote_script_win}\',\'{remote_out_win}\'"',
        timeout=10,
    )

    return {
        "ok": bool(descargados),
        "job_id": job_id,
        "blender_bin": blender_bin,
        "duracion_s": round(time.monotonic() - t0, 2),
        "archivos_descargados": descargados,
        "motivo": "" if descargados else "Blender terminó pero no produjo archivos en --out",
    }


def _ffmpeg_local() -> str:
    """Encuentra el binario ffmpeg en el Mac (PATH, ~/.local/bin o Homebrew/usr/local)."""
    for cand in (
        shutil.which("ffmpeg"),
        str(Path.home() / ".local" / "bin" / "ffmpeg"),
        "/opt/homebrew/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
    ):
        if cand and Path(cand).is_file():
            return str(cand)
    return "ffmpeg"


def _duracion_audio_local(ruta: Path) -> float:
    """Mide duración en segundos de un WAV (stdlib) o de cualquier audio (ffprobe)."""
    if ruta.suffix.lower() == ".wav":
        try:
            with wave.open(str(ruta), "rb") as wf:
                rate = wf.getframerate() or 1
                return round(wf.getnframes() / float(rate), 2)
        except Exception:
            pass
    ffprobe = shutil.which("ffprobe") or "/usr/local/bin/ffprobe"
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nk=1:nw=1", str(ruta)],
            capture_output=True, encoding="utf-8", errors="replace", timeout=10, check=False,
        )
        if proc.returncode == 0 and (proc.stdout or "").strip():
            return round(float(proc.stdout.strip()), 2)
    except Exception:
        pass
    return 0.0


def masterizar_baritono_local(entrada: Path, salida: Path, *, filtro: str = FILTRO_BARITONO_NOCTURNO) -> tuple[bool, str]:
    """Aplica la cadena de masterización FFmpeg local (por defecto `FILTRO_BARITONO_NOCTURNO`, sin acelerar la voz)."""
    salida.parent.mkdir(parents=True, exist_ok=True)
    ext = salida.suffix.lower() or ".wav"
    cmd = [_ffmpeg_local(), "-y", "-v", "error", "-i", str(entrada), "-af", filtro, "-ar", "48000", "-ac", "1"]
    if ext == ".wav":
        cmd += ["-c:a", "pcm_s16le"]
    elif ext == ".m4a":
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    elif ext == ".mp3":
        cmd += ["-c:a", "libmp3lame", "-b:a", "192k"]
    cmd.append(str(salida))
    proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=90, check=False)
    if proc.returncode != 0 or not salida.is_file():
        return False, (proc.stderr or proc.stdout or f"ffmpeg rc={proc.returncode}").strip()[:300]
    return True, ""


def sintetizar_edge_fallback(
    texto: str,
    out_path: Path,
    *,
    voz: str = EDGE_FALLBACK_VOZ,
    rate: str = EDGE_FALLBACK_RATE,
    pitch: str = EDGE_FALLBACK_PITCH,
    filtro: str = FILTRO_BARITONO_NOCTURNO,
) -> dict[str, object]:
    """Síntesis Edge-TTS nativa en el Mac + masterización FFmpeg (`FILTRO_BARITONO_NOCTURNO` o `FILTRO_TELEFONO_CLIENTE`)."""
    t0 = time.monotonic()
    out_file = Path(out_path).expanduser().resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)

    scripts_dir = str(PROJECT_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import voice_engine  # noqa: E402

    voice_engine.validar_voz_permitida(voz)
    cfg = {
        "VOICE_NAME": voz,
        "VOICE_RATE": rate,
        "VOICE_PITCH": pitch,
    }
    raw_mp3 = out_file.parent / f".edge_raw_{uuid.uuid4().hex[:8]}.mp3"
    try:
        audio_bytes, _marcas = voice_engine.sintetizar_edge_con_marcas(
            texto, cfg, rate_override=rate, pitch_override=pitch,
        )
        raw_mp3.write_bytes(audio_bytes)
        ok_m, err_m = masterizar_baritono_local(raw_mp3, out_file, filtro=filtro)
        if not ok_m:
            return {"ok": False, "motor": "edge_fallback", "motivo": f"Falló masterización FFmpeg local: {err_m}"}
        return {
            "ok": True,
            "motor": "edge_fallback",
            "voz": voz,
            "rate": rate,
            "pitch": pitch,
            "archivo": str(out_file),
            "duracion_audio_s": _duracion_audio_local(out_file),
            "duracion_gen_s": round(time.monotonic() - t0, 2),
            "fallback_mac": True,
        }
    except Exception as exc:
        return {"ok": False, "motor": "edge_fallback", "motivo": str(exc), "fallback_mac": True}
    finally:
        raw_mp3.unlink(missing_ok=True)


def _codigo_runner_xtts() -> str:
    """Script Python ejecutado dentro de `D:\\ElSocioWorker\\tts_env` en la HP GPU (libera VRAM al salir)."""
    return r'''import gc
import json
import os
import sys
import time
import torch
from TTS.api import TTS

payload_path = sys.argv[1]
with open(payload_path, "r", encoding="utf-8") as fh:
    payload = json.load(fh)

assert torch.cuda.is_available(), "CUDA no disponible en la HP GPU"
torch.cuda.reset_peak_memory_stats()

t_load0 = time.monotonic()
model_id = payload.get("model_id", "tts_models/multilingual/multi-dataset/xtts_v2")
tts = TTS(model_id).to("cuda")
t_load_s = round(time.monotonic() - t_load0, 2)

speakers_disponibles = list(getattr(tts, "speakers", None) or [])
resultados = []

for task in payload.get("tasks", []):
    t0 = time.monotonic()
    kwargs = {
        "text": task["text"],
        "file_path": task["out_raw"],
        "language": task.get("language", "es"),
        "split_sentences": True,
    }
    speaker_wav = task.get("speaker_wav") or ""
    speaker_elegido = task.get("speaker") or ""
    if speaker_wav and os.path.isfile(speaker_wav):
        kwargs["speaker_wav"] = speaker_wav
        modo_voz = "clone_wav"
    else:
        if speakers_disponibles and speaker_elegido not in speakers_disponibles:
            speaker_elegido = speakers_disponibles[0]
        kwargs["speaker"] = speaker_elegido
        modo_voz = "builtin_speaker"

    speed = float(task.get("speed", 0.93))
    try:
        tts.tts_to_file(**kwargs, speed=speed)
    except TypeError:
        tts.tts_to_file(**kwargs)

    t_synth_s = round(time.monotonic() - t0, 2)
    resultados.append({
        "id": task["id"],
        "speaker": speaker_elegido if modo_voz == "builtin_speaker" else os.path.basename(speaker_wav),
        "modo_voz": modo_voz,
        "speed": speed,
        "duracion_gen_s": t_synth_s,
        "out_raw": task["out_raw"],
    })

vram_peak_mb = round(torch.cuda.max_memory_allocated() / (1024 * 1024), 1)
vram_reserved_peak_mb = round(torch.cuda.max_memory_reserved() / (1024 * 1024), 1)

# Liberación explícita de VRAM para no chocar con Ollama ni Blender
del tts
gc.collect()
torch.cuda.empty_cache()
torch.cuda.ipc_collect()
vram_after_free_mb = round(torch.cuda.memory_allocated() / (1024 * 1024), 1)

meta = {
    "ok": True,
    "gpu": torch.cuda.get_device_name(0),
    "t_load_s": t_load_s,
    "vram_peak_mb": vram_peak_mb,
    "vram_reserved_peak_mb": vram_reserved_peak_mb,
    "vram_after_free_mb": vram_after_free_mb,
    "speakers_disponibles_count": len(speakers_disponibles),
    "resultados": resultados,
}
print("XTTS_META_JSON:" + json.dumps(meta, ensure_ascii=True))
'''


def _ejecutar_lote_xtts_en_hp(
    tareas: list[dict[str, object]],
    out_dir: Path,
    *,
    voice_wav_local: Path | None = None,
    timeout_s: int = 360,
) -> dict[str, object]:
    """Ejecuta una o varias síntesis XTTS-v2 en una sola carga del modelo en `D:\\ElSocioWorker`, masteriza y limpia."""
    t_total0 = time.monotonic()
    bins = _detectar_herramientas_remotas()
    xtts_py = bins.get("xtts_python", "")
    ffmpeg_exe = bins.get("ffmpeg", "")
    if not xtts_py or not ffmpeg_exe:
        return {
            "ok": False,
            "motivo": f"Faltan binarios XTTS/FFmpeg en D:\\ElSocioWorker (xtts={bool(xtts_py)}, ffmpeg={bool(ffmpeg_exe)})",
            "fallback_mac": True,
        }

    out_local = Path(out_dir).expanduser().resolve()
    out_local.mkdir(parents=True, exist_ok=True)

    job_id = f"xtts_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    job_win = f"{TTS_JOBS_WIN}\\{job_id}"
    job_scp = f"D:/ElSocioWorker/tts_jobs/{job_id}"

    ok_mk, _, err_mk = _ssh_ps(
        f"New-Item -ItemType Directory -Force -Path '{job_win}' | Out-Null",
        timeout=15,
    )
    if not ok_mk:
        return {"ok": False, "motivo": f"No se pudo crear job XTTS en D: {err_mk}", "fallback_mac": True}

    ref_wav_win = ""
    if voice_wav_local and Path(voice_wav_local).is_file():
        up_ref = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", str(voice_wav_local), f"{HP_HOST}:{job_scp}/ref.wav"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=60, check=False,
        )
        if up_ref.returncode != 0:
            _ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)
            return {"ok": False, "motivo": f"Error scp subiendo EL_SOCIO_VOICE_WAV: {(up_ref.stderr or up_ref.stdout)[:200]}", "fallback_mac": True}
        ref_wav_win = f"{job_win}\\ref.wav"

    tasks_payload = []
    master_pairs = []
    for idx, t in enumerate(tareas):
        tid = str(t.get("id") or f"sample_{idx + 1}")
        out_name = str(t.get("out_name") or f"{tid}.wav")
        raw_win = f"{job_win}\\raw_{idx:02d}.wav"
        master_win = f"{job_win}\\{out_name}"
        tasks_payload.append({
            "id": tid,
            "text": str(t["text"]),
            "language": str(t.get("language") or "es"),
            "speed": float(t.get("speed") or XTTS_SPEED_DEFECTO),
            "speaker": str(t.get("speaker") or XTTS_SPEAKER_DEFECTO),
            "speaker_wav": ref_wav_win,
            "out_raw": raw_win,
        })
        master_pairs.append((raw_win, master_win, out_name))

    payload_obj = {"model_id": XTTS_MODEL_ID, "tasks": tasks_payload}

    # Construir comandos FFmpeg remotos con la cadena exacta FILTRO_BARITONO_NOCTURNO
    ff_lines = []
    for raw_win, master_win, out_name in master_pairs:
        ext = Path(out_name).suffix.lower() or ".wav"
        if ext == ".m4a":
            codec_args = '"-c:a", "aac", "-b:a", "192k"'
        elif ext == ".mp3":
            codec_args = '"-c:a", "libmp3lame", "-b:a", "192k"'
        else:
            codec_args = '"-c:a", "pcm_s16le"'
        ff_lines.append(
            f'& "{ffmpeg_exe}" -y -v error -i "{raw_win}" -af "{FILTRO_BARITONO_NOCTURNO}" '
            f'-ar 48000 -ac 1 {codec_args} "{master_win}"\n'
            f'if ($LASTEXITCODE -ne 0) {{ Write-Error "FFmpeg master fallo para {out_name}"; exit $LASTEXITCODE }}'
        )
    ff_block = "\n".join(ff_lines)

    ps_run = rf"""
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
$root = "D:\ElSocioWorker"
$models = "D:\ElSocioWorker\tts_models"
$env:TEMP = "$root\tmp"
$env:TMP = "$root\tmp"
$env:COQUI_TOS_AGREED = "1"
$env:TTS_HOME = $models
$env:HF_HOME = "$models\hf"
$env:HUGGINGFACE_HUB_CACHE = "$models\hf\hub"
$env:TORCH_HOME = "$models\torch"
$env:XDG_CACHE_HOME = "$models\xdg"
$env:XDG_DATA_HOME = "$models\xdg_data"
$env:LOCALAPPDATA = "$models\localappdata"
$env:APPDATA = "$models\appdata"
$env:PYTHONIOENCODING = "utf-8"

& "{xtts_py}" "{job_win}\run_xtts.py" "{job_win}\payload.json"
if ($LASTEXITCODE -ne 0) {{ Write-Error "XTTS fallo con codigo $LASTEXITCODE"; exit $LASTEXITCODE }}

# Proceso Python ya termino -> Driver NVIDIA libero 100% de la VRAM
$vramPost = (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1).Trim()

{ff_block}

Write-Output "HP_XTTS_OK|vram_post_mb=$vramPost"
"""

    tmp_payload = out_local / f".{job_id}_payload.json"
    tmp_py = out_local / f".{job_id}_run.py"
    tmp_ps = out_local / f".{job_id}_run.ps1"
    tmp_payload.write_text(json.dumps(payload_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_py.write_text(_codigo_runner_xtts(), encoding="utf-8")
    tmp_ps.write_text(ps_run, encoding="utf-8")

    try:
        for src_f, dst_name in ((tmp_payload, "payload.json"), (tmp_py, "run_xtts.py"), (tmp_ps, "run_xtts.ps1")):
            up = subprocess.run(
                ["scp", "-q", "-o", "BatchMode=yes", str(src_f), f"{HP_HOST}:{job_scp}/{dst_name}"],
                capture_output=True, encoding="utf-8", errors="replace", timeout=30, check=False,
            )
            if up.returncode != 0:
                _ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)
                return {"ok": False, "motivo": f"Error scp subiendo {dst_name}: {(up.stderr or up.stdout)[:200]}", "fallback_mac": True}
    finally:
        tmp_payload.unlink(missing_ok=True)
        tmp_py.unlink(missing_ok=True)
        tmp_ps.unlink(missing_ok=True)

    ok_r, out_r, err_r = _ssh(
        f'powershell -NoProfile -ExecutionPolicy Bypass -File "{job_win}\\run_xtts.ps1"',
        timeout=timeout_s,
    )
    if not ok_r or "HP_XTTS_OK" not in out_r:
        _ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)
        return {
            "ok": False,
            "motivo": "Falló síntesis XTTS-v2 o masterización FFmpeg en la HP GPU",
            "stderr": (err_r or out_r)[-800:],
            "fallback_mac": True,
        }

    meta: dict[str, object] = {}
    vram_post_mb = ""
    for ln in out_r.splitlines():
        if ln.startswith("XTTS_META_JSON:"):
            try:
                meta = json.loads(ln.split("XTTS_META_JSON:", 1)[1].strip())
            except json.JSONDecodeError:
                pass
        elif ln.startswith("HP_XTTS_OK|"):
            for p in ln.split("|")[1:]:
                if p.startswith("vram_post_mb="):
                    vram_post_mb = p.split("=", 1)[1].strip()

    descargados: dict[str, str] = {}
    for _, _, out_name in master_pairs:
        dest_local = out_local / out_name
        dl = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", f"{HP_HOST}:{job_scp}/{out_name}", str(dest_local)],
            capture_output=True, encoding="utf-8", errors="replace", timeout=120, check=False,
        )
        if dl.returncode == 0 and dest_local.is_file():
            descargados[out_name] = str(dest_local)

    _ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)

    resultados = meta.get("resultados") if isinstance(meta.get("resultados"), list) else []
    for idx, item in enumerate(resultados):
        out_name = master_pairs[idx][2]
        local_p = descargados.get(out_name, "")
        item["archivo"] = local_p
        if local_p:
            item["duracion_audio_s"] = _duracion_audio_local(Path(local_p))

    ok_final = len(descargados) == len(master_pairs)
    return {
        "ok": ok_final,
        "motor": "hp_xtts_v2",
        "gpu": meta.get("gpu", "NVIDIA GeForce GTX 1650"),
        "t_load_s": meta.get("t_load_s", 0.0),
        "duracion_total_s": round(time.monotonic() - t_total0, 2),
        "vram_peak_mb": meta.get("vram_peak_mb", 0.0),
        "vram_reserved_peak_mb": meta.get("vram_reserved_peak_mb", 0.0),
        "vram_after_free_mb": meta.get("vram_after_free_mb", 0.0),
        "vram_post_proceso_mb": vram_post_mb,
        "resultados": resultados,
        "archivos": descargados,
        "fallback_mac": not ok_final,
        "motivo": "" if ok_final else "No se descargaron todos los audios desde la HP",
    }


def sintetizar_xtts_hp_first(
    texto: str,
    out_path: Path,
    *,
    speaker: str = "",
    speaker_wav: str | Path | None = None,
    language: str = "es",
    speed: float | None = None,
    permitir_fallback_edge: bool = True,
    timeout_s: int = 240,
) -> dict[str, object]:
    """Síntesis HP-first (timeout 2s): XTTS-v2 en CUDA (GTX 1650) + FFmpeg barítono, o fallback automático a Edge-TTS grave."""
    texto_limpio = (texto or "").strip()
    if not texto_limpio:
        return {"ok": False, "motivo": "El texto para locución está vacío."}

    out_file = Path(out_path).expanduser().resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)

    wav_env = str(speaker_wav or os.environ.get("EL_SOCIO_VOICE_WAV", "")).strip()
    voice_wav_path = Path(wav_env).expanduser().resolve() if wav_env else None
    if voice_wav_path and not voice_wav_path.is_file():
        return {"ok": False, "motivo": f"EL_SOCIO_VOICE_WAV no existe: {voice_wav_path}"}

    speaker_final = (speaker or os.environ.get("EL_SOCIO_XTTS_SPEAKER", "") or XTTS_SPEAKER_DEFECTO).strip()
    speed_final = float(speed if speed is not None else (os.environ.get("EL_SOCIO_XTTS_SPEED") or XTTS_SPEED_DEFECTO))

    if not hp_disponible(timeout=2.0):
        if permitir_fallback_edge:
            fb = sintetizar_edge_fallback(texto_limpio, out_file)
            fb["motivo_fallback"] = "hp_apagada_o_timeout_2s"
            return fb
        return {"ok": False, "motivo": "HP GPU apagada o inaccesible por SSH (timeout 2s).", "fallback_mac": True}

    res = _ejecutar_lote_xtts_en_hp(
        [{
            "id": "voz",
            "text": texto_limpio,
            "language": language,
            "speed": speed_final,
            "speaker": speaker_final,
            "out_name": out_file.name,
        }],
        out_file.parent,
        voice_wav_local=voice_wav_path,
        timeout_s=timeout_s,
    )
    if res.get("ok"):
        item = (res.get("resultados") or [{}])[0]
        return {
            "ok": True,
            "motor": "hp_xtts_v2",
            "gpu": res.get("gpu", ""),
            "speaker": item.get("speaker", speaker_final),
            "modo_voz": item.get("modo_voz", "clone_wav" if voice_wav_path else "builtin_speaker"),
            "speed": speed_final,
            "t_load_s": res.get("t_load_s", 0.0),
            "duracion_gen_s": item.get("duracion_gen_s", 0.0),
            "duracion_total_s": res.get("duracion_total_s", 0.0),
            "duracion_audio_s": item.get("duracion_audio_s", 0.0),
            "vram_peak_mb": res.get("vram_peak_mb", 0.0),
            "vram_after_free_mb": res.get("vram_after_free_mb", 0.0),
            "vram_post_proceso_mb": res.get("vram_post_proceso_mb", ""),
            "archivo": str(out_file),
            "fallback_mac": False,
        }

    if permitir_fallback_edge:
        fb = sintetizar_edge_fallback(texto_limpio, out_file)
        fb["motivo_fallback"] = str(res.get("motivo") or "error_xtts_hp")
        return fb
    return res


def casting_xtts_remoto(
    texto: str,
    speakers: list[tuple[str, str]],
    out_dir: Path,
    *,
    language: str = "es",
    speed: float = XTTS_SPEED_DEFECTO,
    timeout_s: int = 360,
) -> dict[str, object]:
    """Genera múltiples voces XTTS-v2 en una sola carga en la HP GPU (ideal para casting)."""
    if not hp_disponible(timeout=2.0):
        return {"ok": False, "motivo": "HP GPU apagada o inaccesible por SSH (timeout 2s)."}
    tareas = [
        {
            "id": out_name,
            "text": texto,
            "language": language,
            "speed": speed,
            "speaker": spk,
            "out_name": out_name,
        }
        for spk, out_name in speakers
    ]
    return _ejecutar_lote_xtts_en_hp(tareas, out_dir, timeout_s=timeout_s)


def main() -> int:
    ap = argparse.ArgumentParser(description="Control remoto del nodo HP GPU (Ollama + Blender + Remotion + XTTS-v2).")
    ap.add_argument("--ping", action="store_true", help="Verifica estado, GPU, Ollama, Blender, Node, FFmpeg y XTTS-v2.")
    ap.add_argument("--render-3d", default="", help="Ruta local al script Python de Blender (.py).")
    ap.add_argument("--render-serie", default="", help="Ruta local al JSON de props para SerieSocio.")
    ap.add_argument("--audio", default="", help="Ruta local opcional a la pista de audio (.m4a/.wav) para SerieSocio.")
    ap.add_argument("--tts-xtts", default="", help="Texto (o ruta a .txt) para sintetizar voz barítono HP-first (XTTS-v2 -> Edge fallback).")
    ap.add_argument("--speaker", default="", help="Speaker integrado de XTTS-v2 (por defecto EL_SOCIO_XTTS_SPEAKER o 'Damien Black').")
    ap.add_argument("--voice-wav", default="", help="Ruta a WAV de referencia para clonación (sobrescribe EL_SOCIO_VOICE_WAV).")
    ap.add_argument("--speed", type=float, default=None, help="Velocidad XTTS-v2 (por defecto 0.93).")
    ap.add_argument("--language", default="es", help="Idioma XTTS-v2 (por defecto 'es').")
    ap.add_argument("--no-fallback", action="store_true", help="Desactiva el fallback automático a Edge-TTS grave si la HP no responde.")
    ap.add_argument("--out", default="redes/renders_hp", help="Carpeta o archivo destino local en el Mac.")
    ap.add_argument("--timeout", type=int, default=480, help="Timeout máximo en segundos.")
    args = ap.parse_args()

    if args.ping:
        res = ping_hp()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.render_3d:
        res = render_3d_remoto(Path(args.render_3d), Path(args.out), timeout_s=args.timeout)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.render_serie:
        props = json.loads(Path(args.render_serie).read_text(encoding="utf-8"))
        audio_p = Path(args.audio) if args.audio else None
        res = render_serie_remoto(props, Path(args.out), audio_path=audio_p, timeout_s=args.timeout)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.tts_xtts:
        cand = Path(args.tts_xtts)
        texto = cand.read_text(encoding="utf-8").strip() if (cand.is_file() and cand.suffix.lower() in {".txt", ".md"}) else args.tts_xtts
        out_p = Path(args.out)
        if out_p.suffix.lower() not in {".wav", ".m4a", ".mp3"}:
            out_p = out_p / "voz_xtts.wav"
        res = sintetizar_xtts_hp_first(
            texto,
            out_p,
            speaker=args.speaker,
            speaker_wav=args.voice_wav or None,
            language=args.language,
            speed=args.speed,
            permitir_fallback_edge=not args.no_fallback,
            timeout_s=args.timeout,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
