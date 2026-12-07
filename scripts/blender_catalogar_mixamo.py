#!/usr/bin/env python3
"""Recolección, inspección por magic bytes, deduplicación SHA-256 y catalogación Mixamo vía Blender (`bpy`).

Procesa todos los archivos subidos a `D:\\ElSocioWorker\\assets_3d\\mixamo\\_inbox` (más archivos sueltos
previos en `mixamo`), sin depender de la extensión:
  - Detecta archivos vacíos (0 bytes) y los omite con registro.
  - Detecta ZIP (`PK\\x03\\x04`) aunque tenga extensión `.fbx` (ej. `contestar_telefono2.fbx`) y los extrae.
  - Detecta FBX binarios (`Kaydara FBX Binary`) sin extensión (ej. `adile terraza`) y los normaliza a `.fbx`.
  - Deduplica copias exactas por hash SHA-256.
  - Valida con Blender (`bpy`) qué archivo es el rig base `With Skin` (`socio_base.fbx`) y extrae para
    cada animación `Without Skin` (`MotionOnlyScene`): nombre limpio, archivo original, categoría
    (`idle`, `telefono`, `caminar_estilo`, `brindis`, `gesto_lucifer`), duración en frames a 24 fps
    y si es `In Place`.
  - Guarda todo en `D:\\ElSocioWorker\\assets_3d\\mixamo\\animaciones\\` y genera
    `D:\\ElSocioWorker\\assets_3d\\mixamo\\catalogo_animaciones.json`.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

FPS_SERIE = 24
MIXAMO_ROOT = Path(r"D:\ElSocioWorker\assets_3d\mixamo")


def _parse_args() -> dict[str, str]:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    res = {
        "inbox": str(MIXAMO_ROOT / "_inbox"),
        "mixamo_dir": str(MIXAMO_ROOT),
    }
    i = 0
    while i < len(args):
        k = args[i]
        if k.startswith("--") and i + 1 < len(args):
            res[k[2:].replace("-", "_")] = args[i + 1]
            i += 2
        else:
            i += 1
    return res


def _slug_nombre(raw: str) -> str:
    stem = Path(raw).stem if "." in raw else raw
    s = stem.strip().lower()
    s = re.sub(r"\s*\((\d+)\)$", r"_\1", s)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    # Identidad de El Socio: nunca correr -> caminar_estilo
    s = s.replace("correr", "caminar_estilo")
    return s or "animacion"


def _clasificar_categoria(nombre_limpio: str, original: str) -> str:
    inner = Path(original).name
    low = f"{nombre_limpio} {inner}".lower()
    if any(k in low for k in ("phone", "telefon", "llamad", "cell")):
        return "telefono"
    if any(k in low for k in ("drink", "brind", "cheer", "toast", "vaso")):
        return "brindis"
    if any(k in low for k in ("walk", "strut", "camin", "correr", "run")):
        return "caminar_estilo"
    if any(k in low for k in ("idle", "adile", "weight_shift", "weight shift", "stand", "breath")):
        return "idle"
    return "gesto_lucifer"


def _inspeccionar_fbx_blender(fbx_path: Path) -> dict[str, Any]:
    """Abre el FBX en escena vacía de Blender 4.5 para medir malla, armature, acción, duración 24fps e In-Place."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FPS_SERIE
    bpy.ops.import_scene.fbx(filepath=str(fbx_path), automatic_bone_orientation=True)

    mallas = [o for o in bpy.data.objects if o.type == "MESH"]
    armatures = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    acciones = list(bpy.data.actions)

    verts_total = sum(len(m.data.vertices) for m in mallas if m.data)
    mats = sorted({mat.name for m in mallas if m.data for mat in m.data.materials if mat})
    mesh_names = [m.name for m in mallas]

    arm = armatures[0] if armatures else None
    bones = [b.name for b in arm.data.bones] if arm else []
    tiene_hips = any("hips" in b.lower() for b in bones)
    tiene_head = any(b.lower().endswith("head") and "top" not in b.lower() for b in bones)
    hips_bone = next((b for b in bones if "hips" in b.lower()), "")

    dur_frames = 0
    f_start, f_end = 0.0, 0.0
    in_place = True
    desplazamiento_xy_m = 0.0

    if acciones and arm:
        act = max(acciones, key=lambda a: (a.frame_range[1] - a.frame_range[0]))
        f_start, f_end = float(act.frame_range[0]), float(act.frame_range[1])
        dur_frames = max(0, int(round(f_end - f_start)))
        if dur_frames > 2 and hips_bone:
            arm.animation_data_create()
            arm.animation_data.action = act
            scene.frame_set(int(round(f_start)))
            p0 = arm.matrix_world @ arm.pose.bones[hips_bone].head
            scene.frame_set(int(round(f_end)))
            p1 = arm.matrix_world @ arm.pose.bones[hips_bone].head
            desplazamiento_xy_m = round(math.hypot(p1.x - p0.x, p1.y - p0.y), 3)
            in_place = desplazamiento_xy_m < 0.20

    return {
        "mesh_count": len(mallas),
        "mesh_names": mesh_names,
        "verts_total": verts_total,
        "materials": mats,
        "has_armature": arm is not None,
        "bone_count": len(bones),
        "has_hips": tiene_hips,
        "has_head": tiene_head,
        "action_count": len(acciones),
        "frame_start": round(f_start, 2),
        "frame_end": round(f_end, 2),
        "duracion_frames_24fps": dur_frames,
        "duracion_s_24fps": round(dur_frames / float(FPS_SERIE), 2) if dur_frames > 0 else 0.0,
        "in_place": in_place,
        "desplazamiento_xy_m": desplazamiento_xy_m,
    }


def main() -> None:
    args = _parse_args()
    inbox = Path(args["inbox"]).resolve()
    mixamo_dir = Path(args["mixamo_dir"]).resolve()
    anim_dir = mixamo_dir / "animaciones"
    extract_dir = mixamo_dir / "_unpacked_tmp"
    anim_dir.mkdir(parents=True, exist_ok=True)
    if extract_dir.exists():
        shutil.rmtree(extract_dir, ignore_errors=True)
    extract_dir.mkdir(parents=True, exist_ok=True)

    # Recolectar candidatos desde _inbox y archivos previos en mixamo_dir (excepto socio_para_mixamo.* y carpetas internas)
    raw_files: list[Path] = []
    if inbox.is_dir():
        for p in sorted(inbox.rglob("*")):
            if p.is_file() and not p.name.startswith("."):
                raw_files.append(p)
    for p in sorted(mixamo_dir.iterdir()):
        if not p.is_file() or p.name.startswith("."):
            continue
        if p.name.lower() in ("socio_para_mixamo.fbx", "socio_para_mixamo.obj", "catalogo_animaciones.json"):
            continue
        raw_files.append(p)

    vacios: list[str] = []
    zips_descomprimidos: list[dict[str, Any]] = []
    renombrados_sin_ext: list[dict[str, str]] = []
    duplicados_sha: list[dict[str, str]] = []
    no_fbx: list[str] = []

    # Paso 1: Inspección por magic bytes + extracción de ZIPs + normalización de archivos sin extensión
    fbx_candidatos: list[tuple[Path, str]] = []  # (ruta_real_fbx, nombre_origen)

    for idx, src in enumerate(raw_files):
        data = src.read_bytes()
        if len(data) == 0:
            vacios.append(src.name)
            continue

        magic = data[:28]
        if magic.startswith(b"PK\x03\x04"):
            sub_out = extract_dir / f"zip_{idx}_{_slug_nombre(src.name)}"
            sub_out.mkdir(parents=True, exist_ok=True)
            extraidos_n: list[str] = []
            with zipfile.ZipFile(src, "r") as zf:
                for zi in zf.infolist():
                    if zi.is_dir() or "__MACOSX" in zi.filename or Path(zi.filename).name.startswith("."):
                        continue
                    zdata = zf.read(zi)
                    if not zdata:
                        vacios.append(f"{src.name}!{zi.filename}")
                        continue
                    if b"Kaydara FBX Binary" in zdata[:32] or b"FBX" in zdata[:64]:
                        base_n = Path(zi.filename).name
                        if not base_n.lower().endswith(".fbx"):
                            base_n += ".fbx"
                        dst_z = sub_out / base_n
                        dst_z.write_bytes(zdata)
                        extraidos_n.append(base_n)
                        fbx_candidatos.append((dst_z, f"{src.name}/{Path(zi.filename).name}"))
            zips_descomprimidos.append({"archivo": src.name, "extraidos": len(extraidos_n), "nombres": extraidos_n})
            continue

        if b"Kaydara FBX Binary" in magic or b"FBX" in data[:64]:
            if src.suffix.lower() != ".fbx":
                nuevo_n = f"{_slug_nombre(src.name)}.fbx"
                dst_r = extract_dir / nuevo_n
                shutil.copy2(src, dst_r)
                renombrados_sin_ext.append({"original": src.name, "normalizado": nuevo_n})
                fbx_candidatos.append((dst_r, src.name))
            else:
                fbx_candidatos.append((src, src.name))
        else:
            no_fbx.append(src.name)

    # Paso 2: Deduplicación exacta por SHA-256
    vistos_sha: dict[str, str] = {}
    unicos_fbx: list[tuple[Path, str, str, int]] = []  # (path, origen, sha256, bytes)

    for fpath, origen in fbx_candidatos:
        raw = fpath.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        if sha in vistos_sha:
            duplicados_sha.append({"duplicado": origen, "identico_a": vistos_sha[sha], "sha256": sha[:16]})
            continue
        vistos_sha[sha] = origen
        unicos_fbx.append((fpath, origen, sha, len(raw)))

    # Paso 3: Inspección real con Blender (`bpy`) de cada FBX único
    socio_base_info: dict[str, Any] | None = None
    socio_base_src: Path | None = None
    catalogo_anims: list[dict[str, Any]] = []
    usados_dest: set[str] = set()

    for fpath, origen, sha, nbytes in unicos_fbx:
        try:
            meta = _inspeccionar_fbx_blender(fpath)
        except Exception as exc:
            no_fbx.append(f"{origen} (error bpy: {str(exc)[:100]})")
            continue

        es_tpose_base = (
            meta["mesh_count"] > 0
            and meta["has_armature"]
            and meta["has_hips"]
            and meta["duracion_frames_24fps"] <= 2
        )

        if es_tpose_base:
            # Preferir explícitamente el archivo llamado socio_base.fbx con los 4 materiales sastre
            prioridad_actual = 2 if Path(origen).name.lower() == "socio_base.fbx" else 1
            prioridad_prev = (socio_base_info or {}).get("_prioridad", 0)
            if socio_base_info is None or prioridad_actual > prioridad_prev:
                socio_base_src = fpath
                socio_base_info = {
                    "_prioridad": prioridad_actual,
                    "origen": origen,
                    "archivo_final": str(mixamo_dir / "socio_base.fbx"),
                    "sha256": sha[:16],
                    "bytes": nbytes,
                    **meta,
                }
            else:
                duplicados_sha.append({
                    "duplicado": origen,
                    "identico_a": socio_base_info["origen"],
                    "sha256": f"{sha[:16]} (mismo rig T-pose base)",
                })
            continue

        # Es una animación (Without Skin o With Skin animada como `adile terraza`)
        if meta["has_armature"] and meta["duracion_frames_24fps"] > 0:
            slug = _slug_nombre(Path(origen).name)
            # Evitar colisiones de nombre entre archivos distintos (por ej. Walking vs Walking (1))
            dest_name = f"{slug}.fbx"
            k = 2
            while dest_name in usados_dest:
                dest_name = f"{slug}_{k}.fbx"
                k += 1
            usados_dest.add(dest_name)

            dest_path = anim_dir / dest_name
            shutil.copy2(fpath, dest_path)

            cat = _clasificar_categoria(slug, origen)
            catalogo_anims.append({
                "nombre_limpio": Path(dest_name).stem,
                "archivo_final": dest_name,
                "ruta_hp": str(dest_path),
                "archivo_original": origen,
                "categoria": cat,
                "duracion_frames_24fps": meta["duracion_frames_24fps"],
                "duracion_s_24fps": meta["duracion_s_24fps"],
                "in_place": meta["in_place"],
                "desplazamiento_xy_m": meta["desplazamiento_xy_m"],
                "con_skin": meta["mesh_count"] > 0,
                "sha256": sha[:16],
                "bytes": nbytes,
            })

    # Guardar socio_base.fbx validado en la raíz de mixamo_dir
    if socio_base_src is not None:
        base_dest = mixamo_dir / "socio_base.fbx"
        if socio_base_src.resolve() != base_dest.resolve():
            shutil.copy2(socio_base_src, base_dest)
        if socio_base_info:
            socio_base_info.pop("_prioridad", None)

    catalogo_anims.sort(key=lambda a: (a["categoria"], a["nombre_limpio"]))

    por_categoria: dict[str, int] = {}
    for item in catalogo_anims:
        por_categoria[item["categoria"]] = por_categoria.get(item["categoria"], 0) + 1

    catalogo = {
        "fps_referencia": FPS_SERIE,
        "socio_base": socio_base_info,
        "total_animaciones_unicas": len(catalogo_anims),
        "por_categoria": por_categoria,
        "zips_descomprimidos": zips_descomprimidos,
        "renombrados_sin_extension": renombrados_sin_ext,
        "duplicados_eliminados": duplicados_sha,
        "archivos_vacios_omitidos": vacios,
        "archivos_no_fbx_omitidos": no_fbx,
        "animaciones": catalogo_anims,
    }

    out_json = mixamo_dir / "catalogo_animaciones.json"
    out_json.write_text(json.dumps(catalogo, ensure_ascii=False, indent=2), encoding="utf-8")

    # Limpiar carpetas temporales de extracción
    shutil.rmtree(extract_dir, ignore_errors=True)

    print("CATALOGO_MIXAMO_OK|" + json.dumps({
        "socio_base_ok": socio_base_info is not None,
        "socio_base_mats": (socio_base_info or {}).get("materials", []),
        "socio_base_verts": (socio_base_info or {}).get("verts_total", 0),
        "total_animaciones_unicas": len(catalogo_anims),
        "por_categoria": por_categoria,
        "duplicados_eliminados": len(duplicados_sha),
        "vacios_omitidos": vacios,
        "catalogo_json": str(out_json),
    }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
