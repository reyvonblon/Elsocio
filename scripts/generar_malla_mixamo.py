#!/usr/bin/env python3
"""Convierte una foto T-pose a malla 3D texturizada a $0 vía Hugging Face Gradio Spaces.

Prueba automáticamente en orden (si uno está en cola o falla por cuota, salta al siguiente):
  1. `tencent/Hunyuan3D-2.1` (`/generation_all`, PBR texturizado de alta fidelidad)
  2. `microsoft/TRELLIS.2` (`/preprocess_image` -> `/generate_glb`, 2K texturizado)
  3. `trellis-community/TRELLIS` (`/preprocess_image` -> `/generate_and_extract_glb`)
  4. `stabilityai/stable-fast-3d` (`/run_button`, rápido con textura)
  5. `tencent/Hunyuan3D-2` (`/shape_generation`, malla limpia sin textura como último respaldo)

Pensado para ejecutarse dentro de `D:\\ElSocioWorker\\tts_env\\Scripts\\python.exe` en la HP GPU
con todas las cachés apuntando a `D:\\ElSocioWorker` (cero archivos en `C:`).
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path
from typing import Any

from PIL import Image


def _extraer_ruta_glb(respuesta: Any) -> Path | None:
    """Extrae la ruta de un archivo `.glb`/`.obj` desde respuestas anidadas de Gradio Client."""
    candidatos: list[Path] = []

    def _walk(x: Any) -> None:
        if isinstance(x, str):
            p = Path(x)
            if p.suffix.lower() in (".glb", ".gltf", ".obj", ".fbx") and p.is_file():
                candidatos.append(p)
        elif isinstance(x, dict):
            for k in ("value", "path", "url", "name"):
                if k in x:
                    _walk(x[k])
            for v in x.values():
                _walk(v)
        elif isinstance(x, (list, tuple)):
            for item in x:
                _walk(item)

    _walk(respuesta)
    if not candidatos:
        return None
    glbs = [c for c in candidatos if c.suffix.lower() == ".glb"]
    if glbs:
        return glbs[-1]
    return candidatos[-1]


def _extraer_ruta_img(respuesta: Any) -> Path | None:
    if isinstance(respuesta, str) and Path(respuesta).is_file():
        return Path(respuesta)
    if isinstance(respuesta, dict):
        for k in ("path", "value", "name"):
            v = respuesta.get(k)
            if isinstance(v, str) and Path(v).is_file():
                return Path(v)
    return None


def _preparar_imagen_limpia(img_path: Path, out_png: Path) -> Path:
    """Asegura imagen PNG RGB cuadrada con margen limpio para que rembg no corte manos ni zapatos."""
    im = Image.open(img_path).convert("RGB")
    w, h = im.size
    lado = int(max(w, h) * 1.14)
    px = im.load()
    corners = [px[2, 2], px[w - 3, 2], px[2, h - 3], px[w - 3, h - 3]]
    bg = tuple(sum(c[i] for c in corners) // 4 for i in range(3))
    canvas = Image.new("RGB", (lado, lado), bg)
    canvas.paste(im, ((lado - w) // 2, (lado - h) // 2))
    if lado > 1024:
        canvas = canvas.resize((1024, 1024), Image.LANCZOS)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png, "PNG")
    return out_png


def _probar_hunyuan_21(front_png: Path, out_glb: Path) -> dict[str, Any]:
    from gradio_client import Client, handle_file

    t0 = time.monotonic()
    client = Client("tencent/Hunyuan3D-2.1", verbose=False)
    res = client.predict(
        image=handle_file(str(front_png)),
        mv_image_front=None,
        mv_image_back=None,
        mv_image_left=None,
        mv_image_right=None,
        steps=30,
        guidance_scale=5.0,
        seed=1234,
        octree_resolution=256,
        check_box_rembg=True,
        num_chunks=8000,
        randomize_seed=False,
        api_name="/generation_all",
    )
    glb_src = _extraer_ruta_glb(res)
    if not glb_src:
        raise RuntimeError(f"Hunyuan3D-2.1 sin .glb: {str(res)[:200]}")
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(glb_src, out_glb)
    return {
        "ok": True,
        "space": "tencent/Hunyuan3D-2.1",
        "texturizado": True,
        "glb": str(out_glb),
        "bytes": out_glb.stat().st_size,
        "duracion_s": round(time.monotonic() - t0, 2),
    }


def _probar_trellis_2(front_png: Path, out_glb: Path) -> dict[str, Any]:
    from gradio_client import Client, handle_file

    t0 = time.monotonic()
    client = Client("microsoft/TRELLIS.2", verbose=False)
    try:
        client.predict(api_name="/start_session")
    except Exception:
        pass
    prep = client.predict(input=handle_file(str(front_png)), api_name="/preprocess_image")
    prep_img = _extraer_ruta_img(prep) or front_png
    res = client.predict(
        image=handle_file(str(prep_img)),
        seed=42,
        resolution="1024",
        ss_guidance_strength=7.5,
        ss_guidance_rescale=0.7,
        ss_sampling_steps=12,
        ss_rescale_t=5.0,
        shape_slat_guidance_strength=7.5,
        shape_slat_guidance_rescale=0.5,
        shape_slat_sampling_steps=12,
        shape_slat_rescale_t=3.0,
        tex_slat_guidance_strength=1.0,
        tex_slat_guidance_rescale=0.0,
        tex_slat_sampling_steps=12,
        tex_slat_rescale_t=3.0,
        decimation_target=100000,
        texture_size=2048,
        api_name="/generate_glb",
    )
    glb_src = _extraer_ruta_glb(res)
    if not glb_src:
        raise RuntimeError(f"microsoft/TRELLIS.2 sin .glb: {str(res)[:200]}")
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(glb_src, out_glb)
    return {
        "ok": True,
        "space": "microsoft/TRELLIS.2",
        "texturizado": True,
        "glb": str(out_glb),
        "bytes": out_glb.stat().st_size,
        "duracion_s": round(time.monotonic() - t0, 2),
    }


def _probar_trellis_comm(front_png: Path, out_glb: Path) -> dict[str, Any]:
    from gradio_client import Client, handle_file

    t0 = time.monotonic()
    client = Client("trellis-community/TRELLIS", verbose=False)
    try:
        client.predict(api_name="/start_session")
    except Exception:
        pass
    prep = client.predict(image=handle_file(str(front_png)), api_name="/preprocess_image")
    prep_img = _extraer_ruta_img(prep) or front_png
    res = client.predict(
        image=handle_file(str(prep_img)),
        multiimages=[],
        seed=42,
        ss_guidance_strength=7.5,
        ss_sampling_steps=12,
        slat_guidance_strength=3.0,
        slat_sampling_steps=12,
        multiimage_algo="stochastic",
        mesh_simplify=0.95,
        texture_size=1024,
        api_name="/generate_and_extract_glb",
    )
    glb_src = _extraer_ruta_glb(res)
    if not glb_src:
        raise RuntimeError(f"trellis-community/TRELLIS sin .glb: {str(res)[:200]}")
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(glb_src, out_glb)
    return {
        "ok": True,
        "space": "trellis-community/TRELLIS",
        "texturizado": True,
        "glb": str(out_glb),
        "bytes": out_glb.stat().st_size,
        "duracion_s": round(time.monotonic() - t0, 2),
    }


def _probar_sf3d(front_png: Path, out_glb: Path) -> dict[str, Any]:
    from gradio_client import Client, handle_file

    t0 = time.monotonic()
    client = Client("stabilityai/stable-fast-3d", verbose=False)
    res = client.predict(
        input_image=handle_file(str(front_png)),
        foreground_ratio=0.88,
        remesh_option="None",
        vertex_count=-1,
        texture_size=1024,
        api_name="/run_button",
    )
    glb_src = _extraer_ruta_glb(res)
    if not glb_src:
        raise RuntimeError(f"stable-fast-3d sin .glb: {str(res)[:200]}")
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(glb_src, out_glb)
    return {
        "ok": True,
        "space": "stabilityai/stable-fast-3d",
        "texturizado": True,
        "glb": str(out_glb),
        "bytes": out_glb.stat().st_size,
        "duracion_s": round(time.monotonic() - t0, 2),
    }


def _probar_hunyuan_2_shape(front_png: Path, out_glb: Path) -> dict[str, Any]:
    from gradio_client import Client, handle_file

    t0 = time.monotonic()
    client = Client("tencent/Hunyuan3D-2", verbose=False)
    res = client.predict(
        caption=None,
        image=handle_file(str(front_png)),
        mv_image_front=None,
        mv_image_back=None,
        mv_image_left=None,
        mv_image_right=None,
        steps=30,
        guidance_scale=5.0,
        seed=1234,
        octree_resolution=256,
        check_box_rembg=True,
        num_chunks=8000,
        randomize_seed=False,
        api_name="/shape_generation",
    )
    glb_src = _extraer_ruta_glb(res)
    if not glb_src:
        raise RuntimeError(f"Hunyuan3D-2 shape sin .glb: {str(res)[:200]}")
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(glb_src, out_glb)
    return {
        "ok": True,
        "space": "tencent/Hunyuan3D-2 (/shape_generation)",
        "texturizado": False,
        "glb": str(out_glb),
        "bytes": out_glb.stat().st_size,
        "duracion_s": round(time.monotonic() - t0, 2),
    }


def generar_glb_desde_foto(front_img: Path, out_glb: Path, *, back_img: Path | None = None) -> dict[str, Any]:
    _ = back_img
    tmp_dir = out_glb.parent / "_prep"
    front_clean = _preparar_imagen_limpia(front_img, tmp_dir / "front_clean.png")

    errores: list[dict[str, str]] = []
    proveedores = [
        ("microsoft/TRELLIS.2", lambda: _probar_trellis_2(front_clean, out_glb)),
        ("tencent/Hunyuan3D-2.1", lambda: _probar_hunyuan_21(front_clean, out_glb)),
        ("trellis-community/TRELLIS", lambda: _probar_trellis_comm(front_clean, out_glb)),
        ("stabilityai/stable-fast-3d", lambda: _probar_sf3d(front_clean, out_glb)),
        ("tencent/Hunyuan3D-2", lambda: _probar_hunyuan_2_shape(front_clean, out_glb)),
    ]

    for nombre, fn in proveedores:
        print(f"TRY_SPACE|{nombre}", flush=True)
        try:
            res = fn()
            if res.get("ok") and Path(res["glb"]).is_file() and Path(res["glb"]).stat().st_size > 20_000:
                res["intentos_fallidos"] = errores
                return res
            errores.append({"space": nombre, "error": "Archivo GLB demasiado pequeño o vacío"})
        except Exception as exc:
            err_msg = str(exc).replace("\n", " ")[:260]
            print(f"FAIL_SPACE|{nombre}|{err_msg}", flush=True)
            errores.append({"space": nombre, "error": err_msg})

    return {"ok": False, "motivo": "Todos los Spaces 3D fallaron o están sin cuota", "errores": errores}


def main() -> int:
    ap = argparse.ArgumentParser(description="Genera malla 3D texturizada (.glb) desde foto T-pose a $0.")
    ap.add_argument("--front", required=True, help="Imagen T-pose frontal.")
    ap.add_argument("--back", default="", help="Imagen trasera opcional.")
    ap.add_argument("--out-glb", required=True, help="Ruta de salida para el .glb generado.")
    args = ap.parse_args()

    res = generar_glb_desde_foto(
        Path(args.front).resolve(),
        Path(args.out_glb).resolve(),
        back_img=Path(args.back).resolve() if args.back else None,
    )
    print("GEN_3D_RESULT|" + json.dumps(res, ensure_ascii=False), flush=True)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
