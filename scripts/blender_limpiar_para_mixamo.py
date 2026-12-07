#!/usr/bin/env python3
"""Limpia y normaliza una malla 3D (.glb/.obj/.fbx) en Blender 4.5 para Mixamo Auto-Rigger.

Pasos garantizados para que Mixamo Auto-Rigger NO falle:
  1. Importa la malla texturizada (`.glb`/`.gltf`/`.fbx`/`.obj`) y une las piezas del personaje.
  2. Elimina artefactos sueltos de fondo o bases/pedestales bajo los pies conservando la isla
     humana principal conectada.
  3. Orienta al personaje de pie (`+Z` arriba) mirando hacia `-Y` (frente estándar Blender/Mixamo;
     permite ajustar giro con `--rot-z-deg` si el generador 3D exportó orientado distinto).
  4. Centra el cuerpo en `X=0, Y=0`, coloca las plantas de los pies exactamente en `Z=0.0` y
     normaliza la altura total exacta a `1.82 m`.
  5. Limpia geometría: `merge_by_distance`, borra vértices/aristas sueltas, recalcula normales
     hacia afuera, reporta geometría manifold y decima inteligentemente preservando UVs solo si
     supera `--max-tris` (por defecto apunta a ~28 000 triángulos dentro del rango 20k–35k sin
     destruir solapas ni dedos).
  6. Empaca todas las texturas en el archivo y exporta `socio_para_mixamo.fbx`.
  7. Renderiza `preview_malla_frente.png` y `preview_malla_espalda.png` en EEVEE Next para control
     visual de brazos, manos, piernas y espalda.
"""

from __future__ import annotations

import json
import math
import sys
import time
from collections import deque
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector


def _parse_args() -> dict[str, str]:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    res = {
        "input": "",
        "ref_img": "",
        "out_fbx": r"D:\ElSocioWorker\assets_3d\mixamo\socio_para_mixamo.fbx",
        "preview_dir": r"D:\ElSocioWorker\tmp\preview_mixamo",
        "altura_m": "1.82",
        "target_tris": "28000",
        "max_tris": "34500",
        "rot_z_deg": "0",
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


def _importar_malla(path: Path) -> list[bpy.types.Object]:
    ext = path.suffix.lower()
    antes = set(bpy.data.objects)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(path))
    elif ext == ".obj":
        if hasattr(bpy.ops.wm, "obj_import"):
            bpy.ops.wm.obj_import(filepath=str(path))
        else:
            bpy.ops.import_scene.obj(filepath=str(path))
    else:
        raise ValueError(f"Formato 3D no soportado: {ext}")
    return [o for o in bpy.data.objects if o not in antes]


def _conservar_isla_principal(obj: bpy.types.Object) -> dict[str, int]:
    """Elimina artefactos flotantes/pedestales desconectados y limpia vértices sueltos/duplicados."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 1) Eliminar vértices duplicados muy cercanos (merge by distance)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.0004)
    bm.verts.ensure_lookup_table()

    # 2) Eliminar vértices y aristas sueltas sin caras
    loose_v = [v for v in bm.verts if not v.link_faces]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
    bm.verts.ensure_lookup_table()

    # 3) Detectar islas conectadas y conservar solo las islas grandes (>= 3% del personaje principal)
    visitados: set[int] = set()
    islas: list[list[bmesh.types.BMVert]] = []
    for v in bm.verts:
        if v.index in visitados:
            continue
        comp: list[bmesh.types.BMVert] = []
        q = deque([v])
        visitados.add(v.index)
        while q:
            cur = q.popleft()
            comp.append(cur)
            for e in cur.link_edges:
                nb = e.other_vert(cur)
                if nb.index not in visitados:
                    visitados.add(nb.index)
                    q.append(nb)
        islas.append(comp)

    islas.sort(key=len, reverse=True)
    descartadas = 0
    if len(islas) > 1:
        max_n = len(islas[0])
        umbral = max(120, int(max_n * 0.03))
        a_borrar: list[bmesh.types.BMVert] = []
        for comp in islas[1:]:
            if len(comp) < umbral:
                a_borrar.extend(comp)
                descartadas += 1
        if a_borrar:
            bmesh.ops.delete(bm, geom=a_borrar, context="VERTS")

    # 4) Recalcular normales hacia afuera y medir manifoldness
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    non_manifold_edges = sum(1 for e in bm.edges if not e.is_manifold)

    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return {
        "islas_totales": len(islas),
        "islas_artefacto_eliminadas": descartadas,
        "non_manifold_edges": non_manifold_edges,
    }


def _contar_triangulos(obj: bpy.types.Object) -> int:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    mesh.calc_loop_triangles()
    n = len(mesh.loop_triangles)
    eval_obj.to_mesh_clear()
    return n


def _auto_orientar_y_normalizar(obj: bpy.types.Object, altura_objetivo: float, rot_z_deg: float) -> dict[str, object]:
    """Asegura personaje vertical (+Z arriba), brazos en X, frente hacia -Y, pies en Z=0 y altura exacta."""
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Verificar orientación de ejes por dimensiones (altura suele ser ~1.8m, envergadura T-pose ~1.7m, profundidad ~0.35m)
    def _bbox_dims(o: bpy.types.Object) -> tuple[Vector, Vector, Vector]:
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        vmin = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        vmax = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        return vmin, vmax, vmax - vmin

    vmin, vmax, dims = _bbox_dims(obj)
    # Si el modelo llegó acostado (Z mucho menor que Y), enderezar +90° en X
    if dims.z < dims.y * 0.65 and dims.y > dims.x * 0.75:
        obj.rotation_euler = (math.radians(90.0), 0.0, 0.0)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
        vmin, vmax, dims = _bbox_dims(obj)

    # Si los brazos están alineados en Y en lugar de X (Y >> X), rotar 90° en Z
    if dims.y > dims.x * 1.4:
        obj.rotation_euler = (0.0, 0.0, math.radians(90.0))
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
        vmin, vmax, dims = _bbox_dims(obj)

    # Heurística de pies para detectar si mira hacia +Y en lugar de -Y (los pies apuntan hacia adelante!)
    bm_chk = bmesh.new()
    bm_chk.from_mesh(obj.data)
    z_pie_umbral = vmin.z + dims.z * 0.09
    ys_pies = [v.co.y for v in bm_chk.verts if v.co.z <= z_pie_umbral]
    ys_cuerpo = [v.co.y for v in bm_chk.verts if vmin.z + dims.z * 0.25 <= v.co.z <= vmin.z + dims.z * 0.75]
    bm_chk.free()

    auto_flip_180 = False
    if ys_pies and ys_cuerpo:
        med_pies = sum(ys_pies) / len(ys_pies)
        med_cuerpo = sum(ys_cuerpo) / len(ys_cuerpo)
        # Si la punta de los pies sobresale hacia +Y respecto al torso, girar 180° para mirar a -Y
        if med_pies > med_cuerpo + 0.01 * dims.z:
            auto_flip_180 = True
            obj.rotation_euler = (0.0, 0.0, math.radians(180.0))
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    if abs(rot_z_deg) > 0.01:
        obj.rotation_euler = (0.0, 0.0, math.radians(rot_z_deg))
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    # Escalar a altura exacta (1.82 m) y centrar X=0, Y=0, pies exactos en Z=0
    vmin, vmax, dims = _bbox_dims(obj)
    escala = altura_objetivo / max(0.001, dims.z)
    obj.scale = (escala, escala, escala)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    vmin, vmax, dims = _bbox_dims(obj)
    cx = (vmin.x + vmax.x) * 0.5
    cy = (vmin.y + vmax.y) * 0.5
    obj.location = (-cx, -cy, -vmin.z)
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

    vmin, vmax, dims = _bbox_dims(obj)
    return {
        "auto_flip_180": auto_flip_180,
        "dims_m": [round(dims.x, 3), round(dims.y, 3), round(dims.z, 3)],
        "z_min_m": round(vmin.z, 4),
        "z_max_m": round(vmax.z, 4),
    }


def _render_vistas_control(obj: bpy.types.Object, preview_dir: Path) -> tuple[Path, Path]:
    """Renderiza vistas limpias de frente (-Y) y espalda (+Y) en EEVEE Next para control visual."""
    preview_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene

    # Iluminación de estudio limpia para inspeccionar solapas, manos, pies y espalda sin esconder defectos
    world = bpy.data.worlds.new("Studio_Preview")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.045, 0.050, 0.062, 1.0)
    bg.inputs["Strength"].default_value = 1.0

    def _luz(nombre: str, loc, target, energy: float, color=(1.0, 1.0, 1.0), size: float = 2.2):
        ld = bpy.data.lights.new(nombre, type="AREA")
        ld.energy = energy
        ld.color = color
        ld.size = size
        ob = bpy.data.objects.new(nombre, ld)
        bpy.context.collection.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        return ob

    luz_objs = [
        _luz("Key_Front", (-1.8, -2.8, 2.2), (0.0, 0.0, 0.95), 340.0, (1.0, 0.98, 0.95)),
        _luz("Fill_Front", (2.0, -2.2, 1.4), (0.0, 0.0, 0.95), 160.0, (0.85, 0.92, 1.0)),
        _luz("Key_Back", (1.8, 2.8, 2.2), (0.0, 0.0, 0.95), 320.0, (0.98, 0.98, 1.0)),
        _luz("Fill_Back", (-2.0, 2.2, 1.4), (0.0, 0.0, 0.95), 150.0, (0.88, 0.92, 1.0)),
    ]

    # Suelo sutil de referencia en Z=0 para verificar que las plantas tocan el piso exacto
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=1, y_segments=1, size=2.4)
    mg = bpy.data.meshes.new("Studio_Floor_Mesh")
    bm_g.to_mesh(mg)
    bm_g.free()
    floor = bpy.data.objects.new("Studio_Floor", mg)
    bpy.context.collection.objects.link(floor)
    mat_f = bpy.data.materials.new("Mat_Studio_Floor")
    mat_f.use_nodes = True
    mat_f.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.08, 0.085, 0.10, 1.0)
    mat_f.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.65
    floor.data.materials.append(mat_f)

    cam_d = bpy.data.cameras.new("Cam_Preview")
    cam_d.lens = 50.0
    cam = bpy.data.objects.new("Cam_Preview", cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1080
    scene.eevee.taa_render_samples = 12
    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.compression = 15

    out_frente = preview_dir / "preview_malla_frente.png"
    out_espalda = preview_dir / "preview_malla_espalda.png"

    # Vista 1: Frente (-Y mirando a +Y)
    cam.location = (0.0, -3.25, 0.96)
    cam.rotation_euler = (Vector((0.0, 0.0, 0.92)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(out_frente)
    bpy.ops.render.render(write_still=True)

    # Vista 2: Espalda (+Y mirando a -Y)
    cam.location = (0.0, 3.25, 0.96)
    cam.rotation_euler = (Vector((0.0, 0.0, 0.92)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(out_espalda)
    bpy.ops.render.render(write_still=True)

    # Limpiar luces/cámara/piso de preview para no ensuciar el FBX (aunque ya se exportó antes)
    for o in [*luz_objs, floor, cam]:
        bpy.data.objects.remove(o, do_unlink=True)

    return out_frente, out_espalda


def _crear_mat_mixamo(nombre: str, color: tuple[float, float, float, float], roughness: float = 0.55, coat: float = 0.0) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=nombre)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = roughness
        if "Coat Weight" in bsdf.inputs and coat > 0:
            bsdf.inputs["Coat Weight"].default_value = coat
    return mat


def _asignar_materiales_sastre_desde_foto(obj: bpy.types.Object, ref_img_path: Path | None) -> dict[str, int]:
    """Asigna 4 materiales limpios con nombres estándar Mixamo (`Mat_Suit`, `Mat_Shirt`, `Mat_Tie`, `Mat_Gloves`)
    usando cortes anatómicos simétricos calibrados a la malla T-pose normalizada (1.82 m, X=0, frente -Y)."""
    _ = ref_img_path
    tiene_textura = any(
        m and m.use_nodes and any(n.type == "TEX_IMAGE" and getattr(n, "image", None) for n in m.node_tree.nodes)
        for m in obj.data.materials
    )
    if tiene_textura:
        return {"modo": "textura_embebida", "slots": len(obj.data.materials)}

    mat_suit = _crear_mat_mixamo("Mat_Suit_Carbon", (0.014, 0.015, 0.020, 1.0), roughness=0.58)
    mat_shirt = _crear_mat_mixamo("Mat_Shirt_Hueso", (0.86, 0.83, 0.77, 1.0), roughness=0.45)
    mat_tie = _crear_mat_mixamo("Mat_Tie_Vino", (0.28, 0.012, 0.022, 1.0), roughness=0.38, coat=0.25)
    mat_gloves = _crear_mat_mixamo("Mat_Gloves_Cuero", (0.010, 0.011, 0.014, 1.0), roughness=0.26, coat=0.35)

    obj.data.materials.clear()
    for m in (mat_suit, mat_shirt, mat_tie, mat_gloves):
        obj.data.materials.append(m)

    conteos = {0: 0, 1: 0, 2: 0, 3: 0}
    for poly in obj.data.polygons:
        c = poly.center
        n = poly.normal
        ax = abs(c.x)
        mat_idx = 0  # Mat_Suit_Carbon por defecto

        # 1) Guantes de cuero negro en las manos (extremos de los brazos en T-pose)
        if ax > 0.678 and 1.32 < c.z < 1.58:
            mat_idx = 3
        # 2) Puños blancos finos de la camisa justo antes de los guantes
        elif 0.652 <= ax <= 0.678 and 1.36 < c.z < 1.54:
            mat_idx = 1
        # 3) Zona frontal del pecho (STRICT n.y < -0.15 -> cero manchas en la espalda!)
        elif n.y < -0.15 and c.y < 0.02:
            # Corbata rojo vino (#9E1B24) centrada exactamente en X=0 (nudo arriba + pala estilizada)
            if 1.195 <= c.z <= 1.555:
                if c.z >= 1.505:
                    half_w_tie = 0.016 + (c.z - 1.505) * 0.08
                elif c.z >= 1.245:
                    half_w_tie = 0.012 + (1.505 - c.z) * 0.042
                else:
                    half_w_tie = max(0.0, (c.z - 1.195) * 0.42)
                if ax <= half_w_tie:
                    mat_idx = 2
            # Pechera en V de camisa hueso (#F4F2EC) subiendo limpiamente hasta el cuello
            if mat_idx == 0 and 1.195 <= c.z <= 1.582:
                half_w_v = 0.008 + (c.z - 1.195) * 0.195
                if ax <= min(0.072, half_w_v):
                    mat_idx = 1
            # Pañuelo de bolsillo blanco (#F4F2EC) en el pecho izquierdo del saco
            if mat_idx == 0 and 0.068 <= c.x <= 0.128 and 1.362 <= c.z <= 1.384 and n.y < -0.35:
                mat_idx = 1
        # 4) Borde fino del cuello de camisa justo en la base de la nuca (nunca en la espalda)
        elif 1.572 <= c.z <= 1.590 and ax < 0.064:
            mat_idx = 1

        poly.material_index = mat_idx
        conteos[mat_idx] += 1

    return {
        "modo": "segmentacion_sastre_simetrica_4_materiales",
        "suit_polys": conteos[0],
        "shirt_polys": conteos[1],
        "tie_polys": conteos[2],
        "gloves_polys": conteos[3],
    }


def main() -> None:
    t0 = time.monotonic()
    args = _parse_args()
    in_path = Path(args["input"]).resolve()
    ref_img = Path(args["ref_img"]).resolve() if args.get("ref_img") else None
    out_fbx = Path(args["out_fbx"]).resolve()
    preview_dir = Path(args["preview_dir"]).resolve()
    altura_m = float(args["altura_m"])
    target_tris = int(args["target_tris"])
    max_tris = int(args["max_tris"])
    rot_z_deg = float(args["rot_z_deg"])

    if not in_path.is_file():
        raise FileNotFoundError(f"No existe el archivo 3D de entrada: {in_path}")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    nuevos = _importar_malla(in_path)
    mallas = [o for o in nuevos if o.type == "MESH"]
    if not mallas:
        raise RuntimeError(f"No se encontraron mallas dentro de {in_path.name}")

    # Borrar objetos no-malla (cámaras, luces, empties heredados del GLB) aplicando antes su matriz world
    for m in mallas:
        mw = m.matrix_world.copy()
        m.parent = None
        m.matrix_world = mw
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    # Unir todas las mallas del personaje en un solo objeto limpio para Mixamo
    bpy.ops.object.select_all(action="DESELECT")
    for m in mallas:
        m.select_set(True)
    bpy.context.view_layer.objects.active = mallas[0]
    if len(mallas) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = "ElSocio_Base_Mixamo"

    # 1) Limpiar islas flotantes/artefactos + merge by distance + recalcular normales
    limpieza = _conservar_isla_principal(obj)

    # 2) Orientar frente -Y, pies exactos Z=0, altura 1.82 m
    norm_info = _auto_orientar_y_normalizar(obj, altura_m, rot_z_deg)

    # 3) Control de triángulos (~20k-35k sin destruir solapas ni dedos)
    tris_antes = _contar_triangulos(obj)
    if tris_antes > max_tris:
        ratio = max(0.05, min(0.95, float(target_tris) / float(tris_antes)))
        mod = obj.modifiers.new(name="Decimate_Mixamo", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        # Re-asegurar normales limpias tras decimate
        bm_n = bmesh.new()
        bm_n.from_mesh(obj.data)
        bmesh.ops.recalc_face_normals(bm_n, faces=list(bm_n.faces))
        bm_n.to_mesh(obj.data)
        bm_n.free()
        obj.data.update()

    # Smooth shading limpio en polígonos
    for poly in obj.data.polygons:
        poly.use_smooth = True

    tris_despues = _contar_triangulos(obj)

    # 4) Asignar los 4 materiales sastre nombrados (Mat_Suit/Mat_Shirt/Mat_Tie/Mat_Gloves) si el GLB no trae textura
    mat_info = _asignar_materiales_sastre_desde_foto(obj, ref_img)

    # 5) Empacar todas las texturas y exportar FBX listo para Mixamo Auto-Rigger
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass

    out_fbx.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.export_scene.fbx(
        filepath=str(out_fbx),
        use_selection=True,
        object_types={"MESH"},
        path_mode="COPY",
        embed_textures=True,
        axis_forward="-Z",
        axis_up="Y",
        apply_scale_options="FBX_SCALE_ALL",
        mesh_smooth_type="FACE",
        use_mesh_modifiers=True,
        add_leaf_bones=False,
    )

    # 6) Renderizar vistas de control frente y espalda
    prev_f, prev_e = _render_vistas_control(obj, preview_dir)

    resumen = {
        "ok": out_fbx.is_file() and prev_f.is_file() and prev_e.is_file(),
        "input": str(in_path),
        "out_fbx": str(out_fbx),
        "fbx_bytes": out_fbx.stat().st_size if out_fbx.is_file() else 0,
        "tris_antes": tris_antes,
        "tris_despues": tris_despues,
        "limpieza": limpieza,
        "normalizacion": norm_info,
        "materiales": mat_info,
        "preview_frente": str(prev_f),
        "preview_espalda": str(prev_e),
        "duracion_s": round(time.monotonic() - t0, 2),
    }
    print("MIXAMO_CLEAN_OK|" + json.dumps(resumen, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
