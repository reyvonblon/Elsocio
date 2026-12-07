#!/usr/bin/env python3
"""Control remoto del nodo trabajador Windows HP GPU (`hp-gpu` / 192.168.1.40) desde el Mac.

Solo stdlib de Python (`subprocess`, `urllib`, `json`, `argparse`, `pathlib`, `base64`, `tarfile`).
Todo el trabajo remoto vive aislado en `D:\\ElSocioWorker` sin tocar el disco `C:` ni archivos personales.

Soporta:
  - `--ping`          : chequeo rápido (<=2s timeout TCP) de GPU GTX 1650, Ollama, Blender, Node, FFmpeg NVENC.
  - `--render-3d`     : render headless de Blender 4.5 LTS.
  - `--render-serie`  : render de composición Remotion (`SerieSocio.tsx`) + ensamblaje MP4 con `h264_nvenc`
                        (fallback `libx264`) + exportación de portada `cover` (Frame 0) y `frame_medio.jpg`.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import socket
import subprocess
import sys
import tarfile
import time
import urllib.request
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
HP_HOST = os.environ.get("HP_GPU_SSH_HOST", "hp-gpu")
HP_IP = os.environ.get("HP_GPU_IP", "192.168.1.40")
OLLAMA_PORT = int(os.environ.get("HP_OLLAMA_PORT", "11434"))
WORKER_ROOT_WIN = r"D:\ElSocioWorker"
BLENDER_JOBS_WIN = r"D:\ElSocioWorker\blender_jobs"
REMOTION_DIR_WIN = r"D:\ElSocioWorker\remotion\video-logo"
REMOTION_JOBS_WIN = r"D:\ElSocioWorker\remotion_jobs"
RENDERS_OUT_WIN = r"D:\ElSocioWorker\renders_out"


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
    return {"blender": "", "node": "", "ffmpeg": "", "browser": "", "nvenc": ""}


def _detectar_blender_remoto() -> str:
    return _detectar_herramientas_remotas().get("blender", "")


def ping_hp() -> dict[str, object]:
    """Verifica en <=2s TCP si la HP está prendida, GPU (nvidia-smi), Ollama, Blender, Node y FFmpeg NVENC."""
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
    """Envía script Python de Blender por scp a D:\\ElSocioWorker, renderiza headless y trae resultados."""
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

    job_id = f"job_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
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


def main() -> int:
    ap = argparse.ArgumentParser(description="Control remoto del nodo HP GPU (Ollama + Blender + Remotion NVENC).")
    ap.add_argument("--ping", action="store_true", help="Verifica estado, GPU, Ollama, Blender, Node y FFmpeg NVENC.")
    ap.add_argument("--render-3d", default="", help="Ruta local al script Python de Blender (.py).")
    ap.add_argument("--render-serie", default="", help="Ruta local al JSON de props para SerieSocio.")
    ap.add_argument("--audio", default="", help="Ruta local opcional a la pista de audio (.m4a/.wav) para SerieSocio.")
    ap.add_argument("--out", default="redes/renders_hp", help="Carpeta local destino en el Mac.")
    ap.add_argument("--timeout", type=int, default=480, help="Timeout máximo en segundos para el render.")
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

    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
