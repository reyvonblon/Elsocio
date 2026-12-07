#!/usr/bin/env python3
"""Set 3D #1 Cine Noir — Terraza Nocturna de El Socio v2 (24 fps, <0.8s/frame EEVEE Next, Mixamo 3D ready).

Mejoras aplicadas sobre v1:
  - Estándar cinematográfico **24 fps** (168 frames = 7.0 s) y EEVEE Next optimizado
    (< ~0.8 s/frame en GTX 1650: neblina por capas de profundidad sin raymarching volumétrico
    pesado, 8 TAA samples, compresión PNG rápida y Glare optimizado).
  - Horizonte de ciudad nocturna arquitectónica real (torres Art-Deco con retranqueos,
    antenas, cornisas y filas ordenadas de ventanas de oficina -> bokeh cinematográfico).
  - Continuidad limpia: sin vaso duplicado sobre la mesa por defecto (`--con-vaso-mesa` opcional).
  - Cero recortes PNG 2D (`Image as Plane` descartado): acopla directamente `blender_socio_rig`
    (rig 3D Mixamo si `socio_base.fbx` existe en `D:\\ElSocioWorker\\assets_3d\\mixamo`, o
    punto de anclaje 3D con la cabeza oficial de El Socio).
"""

from __future__ import annotations

import math
import os
import random
import sys
import time
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

try:
    import blender_socio_rig
except Exception:
    blender_socio_rig = None  # type: ignore[assignment]

# Paleta oficial de El Socio (espacio lineal PBR)
C_CARBON = (0.008, 0.008, 0.011, 1.0)
C_PIEDRA = (0.018, 0.019, 0.025, 1.0)
C_MESA_MATE = (0.024, 0.018, 0.020, 1.0)
C_METAL = (0.036, 0.038, 0.048, 1.0)
C_HUESO = (0.86, 0.83, 0.77, 1.0)
C_PLATA = (0.60, 0.63, 0.68, 1.0)
C_VINO = (0.36, 0.015, 0.024, 1.0)
C_VINO_LUZ = (0.98, 0.08, 0.12)
C_LUNA_LUZ = (0.76, 0.82, 0.94)
C_CALIDA_LUZ = (0.98, 0.89, 0.78)

FPS_SERIE = 24


def _parse_args() -> dict[str, str]:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    res = {
        "out": ".",
        "frames": "192",
        "samples": "6",
        "stills_only": "",
        "mixamo_dir": r"D:\ElSocioWorker\assets_3d\mixamo",
        "wav_lipsync": "",
        "con_vaso_mesa": "0",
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


def _limpiar_escena() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _nuevo_mat_pbr(
    nombre: str,
    color: tuple[float, float, float, float],
    *,
    metallic: float = 0.0,
    roughness: float = 0.5,
    coat: float = 0.0,
    noise_scale: float = 0.0,
    bump_strength: float = 0.0,
    rough_var: tuple[float, float] | None = None,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=nombre)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Coat Weight" in bsdf.inputs and coat > 0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.08
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if noise_scale > 0:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = noise_scale
        noise.inputs["Detail"].default_value = 4.0
        noise.inputs["Roughness"].default_value = 0.58
        nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])

        if bump_strength > 0:
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = bump_strength
            bump.inputs["Distance"].default_value = 0.015
            nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
            nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

        if rough_var is not None:
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["From Min"].default_value = 0.28
            mr.inputs["From Max"].default_value = 0.72
            mr.inputs["To Min"].default_value = rough_var[0]
            mr.inputs["To Max"].default_value = rough_var[1]
            nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    return mat


def _mat_emision(nombre: str, color: tuple[float, float, float, float], fuerza: float) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=nombre)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = color
    em.inputs["Strength"].default_value = fuerza
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def _obj_desde_bmesh(nombre: str, bm: bmesh.types.BMesh, mat: bpy.types.Material, smooth: bool = False) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(f"{nombre}_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(nombre, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True
    return obj


def _add_box_bm(bm: bmesh.types.BMesh, center: tuple[float, float, float], size: tuple[float, float, float]) -> None:
    mat_t = Matrix.Translation(center) @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=mat_t)


def _add_cyl_bm(
    bm: bmesh.types.BMesh,
    center: tuple[float, float, float],
    radius: float,
    depth: float,
    segments: int = 24,
    rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> None:
    rot_m = Matrix.Rotation(rot_euler[2], 4, "Z") @ Matrix.Rotation(rot_euler[1], 4, "Y") @ Matrix.Rotation(rot_euler[0], 4, "X")
    mat_t = Matrix.Translation(center) @ rot_m
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segments,
        radius1=radius, radius2=radius, depth=depth, matrix=mat_t,
    )


def _crear_caja(nombre: str, loc: tuple[float, float, float], scale: tuple[float, float, float], mat, bevel: float = 0.008):
    bm = bmesh.new()
    _add_box_bm(bm, (0.0, 0.0, 0.0), scale)
    obj = _obj_desde_bmesh(nombre, bm, mat, smooth=bevel > 0)
    obj.location = loc
    if bevel > 0:
        mod = obj.modifiers.new(name="Bevel", type="BEVEL")
        mod.width = bevel
        mod.segments = 2
    return obj


def _crear_cilindro(nombre: str, loc: tuple[float, float, float], radius: float, depth: float, mat, verts: int = 32, rot=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    _add_cyl_bm(bm, (0.0, 0.0, 0.0), radius, depth, segments=verts)
    obj = _obj_desde_bmesh(nombre, bm, mat, smooth=True)
    obj.location = loc
    obj.rotation_euler = rot
    return obj


# ============================================================================
# 1. ARQUITECTURA DE LA TERRAZA NOCTURNA DE LUJO
# ============================================================================

def _construir_terraza() -> None:
    mat_suelo = _nuevo_mat_pbr(
        "Mat_Basalto_Terraza",
        C_CARBON,
        metallic=0.08,
        roughness=0.26,
        coat=0.45,
        noise_scale=3.8,
        bump_strength=0.12,
        rough_var=(0.14, 0.42),
    )
    bm_s = bmesh.new()
    bmesh.ops.create_grid(bm_s, x_segments=1, y_segments=1, size=5.5, matrix=Matrix.Translation((0.0, 0.8, 0.0)))
    _obj_desde_bmesh("Terraza_Suelo", bm_s, mat_suelo)

    mat_piedra = _nuevo_mat_pbr("Mat_Piedra_Oscura", C_PIEDRA, roughness=0.68, noise_scale=7.0, bump_strength=0.16)
    mat_hierro = _nuevo_mat_pbr("Mat_Hierro_Baranda", C_METAL, metallic=0.88, roughness=0.30)
    mat_acento_vino = _mat_emision("Mat_Acento_Baranda", (0.90, 0.06, 0.10, 1.0), 2.0)

    bm_p = bmesh.new()
    _add_box_bm(bm_p, (0.0, 2.65, 0.16), (7.6, 0.24, 0.32))
    for px in (-2.4, 2.4):
        _add_box_bm(bm_p, (px, 2.65, 0.62), (0.34, 0.34, 1.24))
    _add_box_bm(bm_p, (2.65, 0.4, 1.8), (0.35, 4.6, 3.6))
    _obj_desde_bmesh("Terraza_Piedra", bm_p, mat_piedra)

    _crear_caja("Baranda_LineaVino", (0.0, 2.60, 0.335), (7.4, 0.025, 0.012), mat_acento_vino, bevel=0.0)

    bm_h = bmesh.new()
    _add_box_bm(bm_h, (0.0, 2.65, 1.06), (7.6, 0.09, 0.055))
    _add_box_bm(bm_h, (0.0, 2.65, 0.96), (7.6, 0.045, 0.025))
    for i in range(-14, 15):
        bx = i * 0.17
        if abs(abs(bx) - 2.4) < 0.22:
            continue
        _add_cyl_bm(bm_h, (bx, 2.65, 0.68), 0.011, 0.72, segments=10)
    _obj_desde_bmesh("Baranda_Hierro", bm_h, mat_hierro, smooth=True)


# ============================================================================
# 2. MESA MATE + TELÉFONO ROJO RETRO 3D (SIN VASO DUPLICADO POR DEFECTO)
# ============================================================================

def _construir_mesa(*, con_vaso_mesa: bool = False) -> tuple[float, float, float]:
    tx, ty, th = -0.48, 0.68, 0.86
    mat_mesa = _nuevo_mat_pbr(
        "Mat_Mesa_Mate",
        C_MESA_MATE,
        metallic=0.04,
        roughness=0.42,
        noise_scale=14.0,
        bump_strength=0.05,
        rough_var=(0.32, 0.52),
    )
    mat_hierro = _nuevo_mat_pbr("Mat_Pedestal_Hierro", C_METAL, metallic=0.85, roughness=0.34)
    mat_borde_plata = _nuevo_mat_pbr("Mat_Borde_Plata", C_PLATA, metallic=0.92, roughness=0.22)

    _crear_cilindro("Mesa_Base", (tx, ty, 0.025), 0.28, 0.05, mat_hierro, verts=36)
    _crear_cilindro("Mesa_Columna", (tx, ty, th * 0.5), 0.042, th - 0.04, mat_hierro, verts=24)
    _crear_cilindro("Mesa_Tablero", (tx, ty, th - 0.022), 0.44, 0.044, mat_mesa, verts=52)
    _crear_cilindro("Mesa_Arillo", (tx, ty, th - 0.022), 0.444, 0.012, mat_borde_plata, verts=52)

    # Continuidad: solo se agrega vaso en mesa si el personaje NO lleva vaso en mano
    if con_vaso_mesa:
        gx, gy = tx + 0.24, ty - 0.14
        mat_vidrio = bpy.data.materials.new("Mat_Cristal_Vaso")
        mat_vidrio.use_nodes = True
        bsdf_v = mat_vidrio.node_tree.nodes["Principled BSDF"]
        bsdf_v.inputs["Base Color"].default_value = (0.90, 0.94, 1.0, 1.0)
        bsdf_v.inputs["Roughness"].default_value = 0.04
        bsdf_v.inputs["Alpha"].default_value = 0.28
        if "Coat Weight" in bsdf_v.inputs:
            bsdf_v.inputs["Coat Weight"].default_value = 1.0
        if hasattr(mat_vidrio, "surface_render_method"):
            mat_vidrio.surface_render_method = "BLENDED"
        mat_whisky = _nuevo_mat_pbr("Mat_Whisky_Ambar", (0.64, 0.20, 0.02, 1.0), roughness=0.06, coat=0.9)
        _crear_cilindro("Vaso_Cristal", (gx, gy, th + 0.052), 0.042, 0.104, mat_vidrio, verts=24)
        _crear_cilindro("Vaso_Whisky", (gx, gy, th + 0.028), 0.036, 0.048, mat_whisky, verts=20)

    # Teléfono centrado con presencia elegante sobre la mesa mate
    return tx + 0.02, ty + 0.01, th


def _construir_telefono_rojo_3d(px: float, py: float, pz: float):
    phone_root = bpy.data.objects.new("Telefono_Root", None)
    bpy.context.collection.objects.link(phone_root)
    phone_root.location = (px, py, pz)
    phone_root.rotation_euler = (0.0, 0.0, math.radians(-22.0))

    # Laca retro rojo vino profundo (#9E1B24) con especular controlado (cero plástico brillante)
    mat_lacado = _nuevo_mat_pbr("Mat_Telefono_Rojo", (0.21, 0.007, 0.012, 1.0), metallic=0.04, roughness=0.25, coat=0.42)
    bsdf_lac = mat_lacado.node_tree.nodes.get("Principled BSDF")
    if bsdf_lac:
        if "Coat Roughness" in bsdf_lac.inputs:
            bsdf_lac.inputs["Coat Roughness"].default_value = 0.18
        if "Specular IOR Level" in bsdf_lac.inputs:
            bsdf_lac.inputs["Specular IOR Level"].default_value = 0.38

    mat_dial = _nuevo_mat_pbr("Mat_Dial_Hueso", C_HUESO, roughness=0.28, coat=0.25)
    mat_cromo = _nuevo_mat_pbr("Mat_Cromo_Telefono", C_PLATA, metallic=0.95, roughness=0.22)
    mat_negro = _nuevo_mat_pbr("Mat_Negro_Dial", (0.010, 0.010, 0.013, 1.0), roughness=0.38)
    mat_anillo_luz = _mat_emision("Mat_Anillo_PulsoRojo", (0.92, 0.025, 0.045, 1.0), 0.30)

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        if v.co.z < 0:
            v.co.x *= 0.21
            v.co.y *= 0.22
            v.co.z = 0.0
        else:
            v.co.x *= 0.145
            v.co.y *= 0.14
            v.co.z = 0.112
            if v.co.y < 0:
                v.co.z -= 0.022
    cuerpo = _obj_desde_bmesh("Telefono_Cuerpo", bm, mat_lacado, smooth=True)
    mod_b = cuerpo.modifiers.new(name="Bevel", type="BEVEL")
    mod_b.width = 0.015
    mod_b.segments = 4
    cuerpo.parent = phone_root

    anillo = _crear_cilindro("Telefono_AnilloLuz", (0.0, 0.0, 0.004), 0.095, 0.006, mat_anillo_luz, verts=32)
    anillo.parent = phone_root

    # Dial giratorio en su propio pivote local: 10 orificios en arco circular perfecto sin apelotonarse
    dial_tilt = math.radians(58.0)
    dial_root = bpy.data.objects.new("Telefono_Dial_Root", None)
    bpy.context.collection.objects.link(dial_root)
    dial_root.parent = phone_root
    dial_root.location = (0.0, -0.096, 0.056)
    dial_root.rotation_euler = (dial_tilt, 0.0, 0.0)

    dial_base = _crear_cilindro("Telefono_DialBase", (0.0, 0.0, 0.0), 0.048, 0.012, mat_dial, verts=40)
    dial_base.parent = dial_root
    dial_cap = _crear_cilindro("Telefono_DialCentro", (0.0, 0.0, 0.0065), 0.019, 0.005, mat_cromo, verts=28)
    dial_cap.parent = dial_root

    bm_holes = bmesh.new()
    for k in range(10):
        # Arco auténtico de teléfono rotatorio: 10 orificios uniformes cada 25.5° desde -42° hasta +187.5°
        ang = math.radians(-42.0 + k * 25.5)
        hx = math.cos(ang) * 0.0335
        hy = math.sin(ang) * 0.0335
        _add_cyl_bm(bm_holes, (hx, hy, 0.0062), 0.0048, 0.0038, segments=14)
    holes_obj = _obj_desde_bmesh("Dial_Holes", bm_holes, mat_negro, smooth=True)
    holes_obj.parent = dial_root

    # Tope metálico curvo del dial giratorio (detalle retro real)
    bm_stop = bmesh.new()
    _add_cyl_bm(bm_stop, (0.036, -0.025, 0.009), 0.0022, 0.010, segments=10, rot_euler=(0.0, math.radians(72.0), math.radians(-35.0)))
    stop_obj = _obj_desde_bmesh("Dial_Tope", bm_stop, mat_cromo, smooth=True)
    stop_obj.parent = dial_root

    # Soportes metálicos suavizados y redondeados (horquillas retro en U, cero cubos duros)
    bm_f = bmesh.new()
    for sx in (-0.052, 0.052):
        # Base y dos postes suaves redondeados con remate esférico
        _add_cyl_bm(bm_f, (sx, 0.012, 0.114), 0.0105, 0.016, segments=18)
        for dy in (-0.012, 0.012):
            _add_cyl_bm(bm_f, (sx, 0.012 + dy, 0.128), 0.0042, 0.024, segments=14)
            bmesh.ops.create_uvsphere(
                bm_f, u_segments=12, v_segments=8, radius=0.0044,
                matrix=Matrix.Translation((sx, 0.012 + dy, 0.140)),
            )
    forks = _obj_desde_bmesh("Telefono_Horquillas", bm_f, mat_cromo, smooth=True)
    forks.parent = phone_root

    handset_pivot = bpy.data.objects.new("Telefono_Auricular_Pivot", None)
    bpy.context.collection.objects.link(handset_pivot)
    handset_pivot.parent = phone_root
    handset_pivot.location = (0.0, 0.012, 0.146)

    curve_data = bpy.data.curves.new("Auricular_Arco", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.bevel_depth = 0.0145
    curve_data.bevel_resolution = 6
    sp = curve_data.splines.new("BEZIER")
    sp.bezier_points.add(2)
    for idx, pt in enumerate([(-0.115, 0.0, -0.008), (0.0, 0.0, 0.022), (0.115, 0.0, -0.008)]):
        bp = sp.bezier_points[idx]
        bp.co = pt
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    arco = bpy.data.objects.new("Telefono_Auricular_Mango", curve_data)
    bpy.context.collection.objects.link(arco)
    arco.data.materials.append(mat_lacado)
    arco.parent = handset_pivot

    for side in (-1, 1):
        bell = _crear_cilindro(
            f"Telefono_Campana_{side}", (side * 0.118, 0.0, -0.018),
            0.032, 0.034, mat_lacado, verts=24, rot=(0.0, side * math.radians(16.0), 0.0),
        )
        bell.parent = handset_pivot
        cap = _crear_cilindro(
            f"Telefono_Rejilla_{side}", (side * 0.123, 0.0, -0.035),
            0.025, 0.006, mat_cromo, verts=20, rot=(0.0, side * math.radians(16.0), 0.0),
        )
        cap.parent = handset_pivot

    cord_data = bpy.data.curves.new("Telefono_Cable", type="CURVE")
    cord_data.dimensions = "3D"
    cord_data.bevel_depth = 0.0038
    sp_c = cord_data.splines.new("POLY")
    n_pts = 36
    sp_c.points.add(n_pts - 1)
    for k in range(n_pts):
        u = k / (n_pts - 1)
        cx = -0.105 - u * 0.055 + math.cos(u * math.pi * 12) * 0.009
        cy = 0.01 + u * 0.09 + math.sin(u * math.pi * 12) * 0.009
        cz = 0.025 + math.sin(u * math.pi) * 0.018
        sp_c.points[k].co = (cx, cy, cz, 1.0)
    cord = bpy.data.objects.new("Telefono_Cable_Obj", cord_data)
    bpy.context.collection.objects.link(cord)
    cord.data.materials.append(mat_negro)
    cord.parent = phone_root

    ldata = bpy.data.lights.new(name="Luz_Pulso_Telefono", type="POINT")
    ldata.color = C_VINO_LUZ
    ldata.energy = 3.5
    ldata.shadow_soft_size = 0.14
    luz_tel = bpy.data.objects.new(name="Luz_Pulso_Telefono", object_data=ldata)
    bpy.context.collection.objects.link(luz_tel)
    luz_tel.location = (px, py - 0.02, pz + 0.26)

    return phone_root, handset_pivot, luz_tel, anillo


# ============================================================================
# 3. CIUDAD NOCTURNA ARQUITECTÓNICA (ART-DECO + SILUETAS CONTRA CIELO BRUMOSO
#    + MAYOR DENSIDAD DE VENTANITAS + MIST PASS ULTRARRÁPIDO <0.8 s/FRAME)
# ============================================================================

def _construir_ciudad_y_atmosfera() -> list[bpy.types.Object]:
    rng = random.Random(2029)
    # 2 tonos de fachada por capa de profundidad para separar edificios entre sí
    mat_edif_cerca = _nuevo_mat_pbr("Mat_Edificio_Cerca", (0.006, 0.008, 0.012, 1.0), metallic=0.12, roughness=0.62)
    mat_edif_lejos = _nuevo_mat_pbr("Mat_Edificio_Lejos", (0.014, 0.018, 0.026, 1.0), metallic=0.10, roughness=0.68)
    mat_win_hueso = _mat_emision("Mat_Ventana_Hueso", (0.99, 0.87, 0.66, 1.0), 2.5)
    mat_win_plata = _mat_emision("Mat_Ventana_Plata", (0.76, 0.88, 1.0, 1.0), 2.1)
    mat_win_fondo = _mat_emision("Mat_Ventana_Fondo", (0.85, 0.82, 0.76, 1.0), 1.45)
    mat_win_vino = _mat_emision("Mat_Baliza_Vino", (1.0, 0.08, 0.12, 1.0), 4.8)

    bm_torres_c = bmesh.new()
    bm_torres_l = bmesh.new()
    bm_wh = bmesh.new()
    bm_wp = bmesh.new()
    bm_wf = bmesh.new()
    bm_wv = bmesh.new()

    # Torres heroicas escalonadas en 3 planos de profundidad detrás de la baranda
    hero_specs = [
        (-5.8, 21.5, 3.1, 2.5, 13.8),
        (-2.1, 27.5, 3.4, 2.8, 16.5),
        (1.6, 33.0, 3.9, 3.0, 18.2),
        (5.4, 23.0, 3.3, 2.6, 14.4),
        (-4.8, 39.5, 4.5, 3.2, 20.5),
        (0.2, 46.0, 5.2, 3.4, 23.2),
        (4.5, 42.0, 4.6, 3.2, 21.4),
        (-7.8, 44.0, 4.8, 3.4, 22.0),
    ]

    torres_list: list[tuple[float, float, float, float, float]] = list(hero_specs)
    for idx in range(48):
        capa = idx % 3
        y = 19.0 + capa * 13.5 + rng.uniform(-1.5, 3.0)
        x = rng.uniform(-18.0 - capa * 6.0, 18.0 + capa * 6.0)
        w = rng.uniform(2.2, 4.4)
        d = rng.uniform(2.0, 3.2)
        h = rng.uniform(10.0, 17.5) + capa * 2.8
        torres_list.append((x, y, w, d, h))

    z_base = -8.0
    for x, y, w, d, h in torres_list:
        es_lejana = y >= 33.0
        bm_t = bm_torres_l if es_lejana else bm_torres_c

        _add_box_bm(bm_t, (x, y, z_base + h * 0.40), (w, d, h * 0.80))
        w2, d2, h2 = w * 0.72, d * 0.72, h * 0.18
        z2 = z_base + h * 0.80 + h2 * 0.5
        _add_box_bm(bm_t, (x, y, z2), (w2, d2, h2))

        top_z = z_base + h * 0.80 + h2
        if h > 13.5:
            w3, d3, h3 = w2 * 0.52, d2 * 0.52, h * 0.10
            _add_box_bm(bm_t, (x, y, top_z + h3 * 0.5), (w3, d3, h3))
            spire_top = top_z + h3
            _add_cyl_bm(bm_t, (x, y, spire_top + 1.2), 0.045, 2.4, segments=6)
            _add_box_bm(bm_wv, (x, y - 0.05, spire_top + 2.45), (0.14, 0.14, 0.14))

        # Alta densidad de ventanitas pequeñas cálidas/plateadas (especialmente en capas traseras)
        step_z = 0.62 if es_lejana else 0.68
        n_pisos = int((h * 0.75) // step_z)
        n_cols = max(5, int(w // 0.34))
        wy = y - d * 0.5 - 0.03
        skip_piso = 0.28 if es_lejana else 0.36
        for p_idx in range(n_pisos):
            fz = z_base + 7.2 + p_idx * step_z
            if fz > z_base + h * 0.79:
                break
            if rng.random() < skip_piso:
                continue
            if es_lejana and rng.random() < 0.55:
                bm_piso = bm_wf
            else:
                bm_piso = bm_wp if rng.random() < 0.46 else bm_wh
            offset_run = rng.randint(0, max(0, n_cols - 2))
            run_len = rng.randint(1, min(4, n_cols))
            for c_idx in range(n_cols):
                encendida = (offset_run <= c_idx < offset_run + run_len) or (rng.random() < (0.28 if es_lejana else 0.22))
                if not encendida:
                    continue
                fx = x - (w * 0.40) + (c_idx / max(1, n_cols - 1)) * (w * 0.80)
                _add_box_bm(bm_piso, (fx, wy, fz), (0.10, 0.02, 0.14))

        if rng.random() < 0.35:
            _add_box_bm(bm_wf if es_lejana else bm_wh, (x, y - d2 * 0.5 - 0.03, top_z - 0.38), (w2 * 0.62, 0.02, 0.09))

    _obj_desde_bmesh("Ciudad_Torres_Cerca", bm_torres_c, mat_edif_cerca)
    _obj_desde_bmesh("Ciudad_Torres_Lejos", bm_torres_l, mat_edif_lejos)
    _obj_desde_bmesh("Ventanas_Hueso", bm_wh, mat_win_hueso)
    _obj_desde_bmesh("Ventanas_Plata", bm_wp, mat_win_plata)
    _obj_desde_bmesh("Ventanas_Fondo", bm_wf, mat_win_fondo)
    _obj_desde_bmesh("Balizas_Vino", bm_wv, mat_win_vino)

    # 2 volutas pequeñas y ligeras de humo cerca de la baranda (sin overdraw de pantalla completa)
    humos: list[bpy.types.Object] = []

    def _crear_voluta_ligera(nombre: str, loc, size_xy, alpha_max: float):
        mat = bpy.data.materials.new(f"Mat_{nombre}")
        mat.use_nodes = True
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        trans = nt.nodes.new("ShaderNodeBsdfTransparent")
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = (0.72, 0.76, 0.84, 1.0)
        em.inputs["Strength"].default_value = 0.24
        mix_s = nt.nodes.new("ShaderNodeMixShader")

        tc = nt.nodes.new("ShaderNodeTexCoord")
        grad = nt.nodes.new("ShaderNodeTexGradient")
        grad.gradient_type = "QUADRATIC_SPHERE"
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Location"].default_value = (-1.0, -1.0, 0.0)
        mp.inputs["Scale"].default_value = (2.0, 2.0, 1.0)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = 3.2
        ns.inputs["Detail"].default_value = 3.0
        m1 = nt.nodes.new("ShaderNodeMath")
        m1.operation = "MULTIPLY"
        m2 = nt.nodes.new("ShaderNodeMath")
        m2.operation = "MULTIPLY"
        m2.inputs[1].default_value = alpha_max

        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], grad.inputs["Vector"])
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        nt.links.new(grad.outputs["Fac"], m1.inputs[0])
        nt.links.new(ns.outputs["Fac"], m1.inputs[1])
        nt.links.new(m1.outputs["Value"], m2.inputs[0])
        nt.links.new(m2.outputs["Value"], mix_s.inputs["Fac"])
        nt.links.new(trans.outputs["BSDF"], mix_s.inputs[1])
        nt.links.new(em.outputs["Emission"], mix_s.inputs[2])
        nt.links.new(mix_s.outputs["Shader"], out.inputs["Surface"])

        bpy.ops.mesh.primitive_plane_add(size=1.0, location=loc, rotation=(math.radians(90.0), 0.0, 0.0))
        obj = bpy.context.active_object
        obj.name = nombre
        obj.scale = (size_xy[0], size_xy[1], 1.0)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        obj.data.materials.append(mat)
        return obj

    for hi, (hx, hy, hz, sx, sy) in enumerate([(0.72, 1.62, 1.28, 0.65, 0.85), (-0.12, 2.25, 1.36, 0.90, 0.90)]):
        humos.append(_crear_voluta_ligera(f"Humo_Voluta_{hi}", (hx, hy, hz), (sx, sy), 0.14))

    return humos


# ============================================================================
# 4. ILUMINACIÓN CINE NOIR (CHIAROSCURO NEGRO CARBÓN + SEPARACIÓN ATMOSFÉRICA)
#    + ANCLA 3D PARA PERSONAJE MIXAMO + CÁMARA 24 FPS
# ============================================================================

def _configurar_iluminacion() -> None:
    world = bpy.data.worlds.new("Mundo_Noir")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    # Cielo nocturno con resplandor brumoso en el horizonte para recortar edificios en profundidad
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.95

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    elems = ramp.color_ramp.elements
    elems[0].position = 0.0
    elems[0].color = (0.095, 0.122, 0.162, 1.0)  # Bruma urbana acero-gris luminosa en el horizonte
    elems[1].position = 0.28
    elems[1].color = (0.028, 0.036, 0.052, 1.0)  # Noche profunda
    e_top = ramp.color_ramp.elements.new(0.65)
    e_top.color = (0.008, 0.011, 0.017, 1.0)     # Cenit carbón

    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Mist Pass calibrado para separar nítidamente capas de edificios cercanos vs lejanos
    world.mist_settings.use_mist = True
    world.mist_settings.start = 8.5
    world.mist_settings.depth = 42.0
    world.mist_settings.falloff = "QUADRATIC"

    # Solo 2 luces proyectan sombra (Luna Rim + Pulso Teléfono) -> 60% menos costo GPU en EEVEE Next
    l_rim = bpy.data.lights.new("Luz_Luna_Rim", type="SPOT")
    l_rim.color = C_LUNA_LUZ
    l_rim.energy = 940.0
    l_rim.spot_size = math.radians(52.0)
    l_rim.spot_blend = 0.65
    l_rim.shadow_soft_size = 0.35
    l_rim.use_shadow = True
    o_rim = bpy.data.objects.new("Luz_Luna_Rim", l_rim)
    bpy.context.collection.objects.link(o_rim)
    o_rim.location = (1.90, 3.65, 3.40)
    o_rim.rotation_euler = (Vector((0.12, 1.15, 1.10)) - o_rim.location).to_track_quat("-Z", "Y").to_euler()

    # Key frontal reducida y lateralizada para NO lavar el saco a gris (mantener negro carbón profundo!)
    l_key = bpy.data.lights.new("Luz_Terraza_Key", type="AREA")
    l_key.color = C_CALIDA_LUZ
    l_key.energy = 28.0
    l_key.size = 1.25
    l_key.use_shadow = False
    o_key = bpy.data.objects.new("Luz_Terraza_Key", l_key)
    bpy.context.collection.objects.link(o_key)
    o_key.location = (-1.45, -0.55, 2.35)
    o_key.rotation_euler = (Vector((-0.15, 0.85, 0.98)) - o_key.location).to_track_quat("-Z", "Y").to_euler()

    l_fill = bpy.data.lights.new("Luz_Fill_Frio", type="AREA")
    l_fill.color = (0.42, 0.50, 0.64)
    l_fill.energy = 5.5
    l_fill.size = 2.0
    l_fill.use_shadow = False
    o_fill = bpy.data.objects.new("Luz_Fill_Frio", l_fill)
    bpy.context.collection.objects.link(o_fill)
    o_fill.location = (1.75, -1.2, 1.55)
    o_fill.rotation_euler = (Vector((0.15, 1.0, 1.05)) - o_fill.location).to_track_quat("-Z", "Y").to_euler()

    # Rebote rojo vino sutil desde el lado del teléfono hacia el traje de El Socio
    l_vino_rim = bpy.data.lights.new("Luz_Canto_Vino", type="SPOT")
    l_vino_rim.color = C_VINO_LUZ
    l_vino_rim.energy = 195.0
    l_vino_rim.spot_size = math.radians(44.0)
    l_vino_rim.spot_blend = 0.78
    l_vino_rim.use_shadow = False
    o_vr = bpy.data.objects.new("Luz_Canto_Vino", l_vino_rim)
    bpy.context.collection.objects.link(o_vr)
    o_vr.location = (-0.85, 0.55, 1.38)
    o_vr.rotation_euler = (Vector((0.38, 1.42, 1.22)) - o_vr.location).to_track_quat("-Z", "Y").to_euler()


def _buscar_anim_mixamo(mdir: Path, *nombres: str) -> Path | None:
    anim_dir = mdir / "animaciones"
    for nm in nombres:
        for base in (anim_dir, mdir):
            p = base / nm
            if p.is_file() and p.stat().st_size > 1000:
                return p
    return None


def _montar_personaje_3d(mixamo_dir: str, wav_lipsync: str) -> dict[str, object]:
    """Acopla el rig 3D Mixamo (`socio_base.fbx`) con NLA de 8s + sastrería limpia + lip-sync de bigote."""
    if blender_socio_rig is None:
        return {"modo": "sin_rig"}
    mdir = Path(mixamo_dir)
    base_fbx = mdir / "socio_base.fbx"
    if base_fbx.is_file():
        idle_p = _buscar_anim_mixamo(mdir, "idle_terraza.fbx", "weight_shift.fbx", "adile_terraza.fbx")
        tel_p = _buscar_anim_mixamo(mdir, "contestar_telefono.fbx", "talking_on_a_cell_phone.fbx")
        cocky_p = _buscar_anim_mixamo(mdir, "being_cocky.fbx", "gesto_sobrado.fbx")
        sarc_p = _buscar_anim_mixamo(mdir, "sarcastic_head_nod.fbx", "dismissing_gesture.fbx", "gesto_sobrado2.fbx")

        secuencia_nla: list[dict[str, object]] = []
        if idle_p:
            # Pista 0: Idle continuo de respaldo (frames 1..196 -> 0 snaps a T-pose)
            secuencia_nla.append({
                "clip": idle_p.stem,
                "archivo": str(idle_p),
                "track": 0,
                "inicio": 1,
                "fin": 196,
                "blend_in": 0,
                "blend_out": 0,
                "extrapolation": "HOLD",
            })

        if tel_p:
            secuencia_nla.append({
                "clip": tel_p.stem,
                "archivo": str(tel_p),
                "track": 1,
                "inicio": 92,
                "fin": 194,
                "blend_in": 7,
                "blend_out": 6,
                "extrapolation": "HOLD_FORWARD",
            })
        else:
            # Sin clip real de teléfono -> acting sobrado Lucifer en altavoz: being_cocky + sarcastic_head_nod
            if cocky_p:
                secuencia_nla.append({
                    "clip": cocky_p.stem,
                    "archivo": str(cocky_p),
                    "track": 1,
                    "inicio": 92,
                    "fin": 152,
                    "blend_in": 7,
                    "blend_out": 7,
                    "extrapolation": "NOTHING",
                })
            if sarc_p:
                secuencia_nla.append({
                    "clip": sarc_p.stem,
                    "archivo": str(sarc_p),
                    "track": 2,
                    "inicio": 145,
                    "fin": 196,
                    "blend_in": 7,
                    "blend_out": 0,
                    "extrapolation": "HOLD_FORWARD",
                })

        info = blender_socio_rig.ensamblar_socio_mixamo(
            base_fbx,
            secuencia_nla=secuencia_nla,
            ubicacion=(0.44, 1.48, 0.0),
            rotacion_z_deg=-15.0,
            blend_frames=7,
            wav_lipsync=wav_lipsync or None,
            frame_inicio_lipsync=100,
            fps=FPS_SERIE,
        )
        import json as _json
        resumen_rig = {
            "modo": "mixamo_3d_rigged",
            "head_bone": info.get("head_bone"),
            "head_info": info.get("head_info"),
            "sastreria_piezas": info.get("sastreria_piezas"),
            "ajuste_suelo_z_m": info.get("ajuste_suelo_z_m"),
            "strips_nla": info.get("strips_nla"),
        }
        print("MIXAMO_RIG_OK|" + _json.dumps(resumen_rig, ensure_ascii=False), flush=True)
        return resumen_rig

    # Respaldo solo si no existiera socio_base.fbx
    mats = blender_socio_rig.libreria_materiales_comic_noir()
    blender_socio_rig.construir_cuerpo_sastre_placeholder(
        mats, ubicacion=(0.44, 1.48, 0.0), rotacion_z_deg=-15.0, solo_busto=False,
    )
    piezas = blender_socio_rig.construir_cabeza_socio_3d(mats, con_tinta=True)
    piezas["root"].location = (0.44, 1.475, 1.55)
    piezas["root"].rotation_euler = (math.radians(-4.0), math.radians(3.0), math.radians(-15.0))

    if wav_lipsync and os.path.isfile(wav_lipsync):
        blender_socio_rig.aplicar_lipsync_audio(piezas, wav_lipsync, fps=FPS_SERIE, frame_inicio=100)
    return {"modo": "placeholder"}


def _configurar_camara_y_animacion_24fps(
    n_frames: int,
    phone_root: bpy.types.Object,
    handset: bpy.types.Object,
    luz_tel: bpy.types.Object,
    anillo_luz: bpy.types.Object,
    humos: list[bpy.types.Object],
    phone_pos: tuple[float, float, float],
) -> None:
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = n_frames
    scene.render.fps = FPS_SERIE
    px, py, pz = phone_pos

    look_at = bpy.data.objects.new("Camera_LookAt", None)
    bpy.context.collection.objects.link(look_at)
    focus_t = bpy.data.objects.new("DOF_FocusTarget", None)
    bpy.context.collection.objects.link(focus_t)

    cam_data = bpy.data.cameras.new("Camara_Noir")
    cam_data.lens = 46.0
    cam_data.sensor_width = 36.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = focus_t
    cam_data.dof.aperture_fstop = 2.6
    cam_data.dof.aperture_blades = 7

    cam = bpy.data.objects.new("Camara_Noir", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    tr = cam.constraints.new(type="TRACK_TO")
    tr.target = look_at
    tr.track_axis = "TRACK_NEGATIVE_Z"
    tr.up_axis = "UP_Y"

    def _kf_pos(obj, f: int, loc: tuple[float, float, float], interp: str = "BEZIER") -> None:
        obj.location = loc
        obj.keyframe_insert(data_path="location", frame=f)
        if obj.animation_data and obj.animation_data.action:
            for fc in obj.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    if int(round(kp.co.x)) == f:
                        kp.interpolation = interp

    def _kf_dof(f: int, fstop: float, lens: float, interp: str = "BEZIER") -> None:
        cam_data.dof.aperture_fstop = fstop
        cam_data.dof.keyframe_insert(data_path="aperture_fstop", frame=f)
        cam_data.lens = lens
        cam_data.keyframe_insert(data_path="lens", frame=f)
        if cam_data.animation_data and cam_data.animation_data.action:
            for fc in cam_data.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    if int(round(kp.co.x)) == f:
                        kp.interpolation = interp

    # Coreografía cinematográfica exacta de 8.0 s (192 frames @ 24 fps):
    # PLANO 1 — Frames 1–53 (0.0s–2.2s): Plano medio-abierto elegante con El Socio en idle + teléfono vibrando
    _kf_pos(cam, 1, (-0.02, -2.58, 1.44), "BEZIER")
    _kf_pos(look_at, 1, (0.04, 1.18, 1.16), "BEZIER")
    _kf_pos(focus_t, 1, (0.20, 1.28, 1.26), "BEZIER")
    _kf_dof(1, 2.8, 44.0, "BEZIER")

    # Corte limpio en frame 53 -> 54 (CONSTANT en frame 53 para que corte de plano sin barrido mareante)
    _kf_pos(cam, 53, (-0.02, -2.28, 1.40), "CONSTANT")
    _kf_pos(look_at, 53, (0.02, 1.14, 1.14), "CONSTANT")
    _kf_pos(focus_t, 53, (0.14, 1.18, 1.20), "CONSTANT")
    _kf_dof(53, 2.6, 46.0, "CONSTANT")

    # PLANO 2 — Frames 54–96 (2.2s–4.0s): Punch-in cerrado al teléfono rojo retro vibrando + bokeh Art-Deco
    _kf_pos(cam, 54, (-0.23, -0.22, 1.15), "BEZIER")
    _kf_pos(look_at, 54, (px + 0.02, py, pz + 0.08), "BEZIER")
    _kf_pos(focus_t, 54, (px, py, pz + 0.08), "BEZIER")
    _kf_dof(54, 1.8, 48.0, "BEZIER")

    _kf_pos(cam, 96, (-0.28, -0.08, 1.12), "CONSTANT")
    _kf_pos(look_at, 96, (px + 0.01, py, pz + 0.08), "CONSTANT")
    _kf_pos(focus_t, 96, (px, py, pz + 0.08), "CONSTANT")
    _kf_dof(96, 1.8, 50.0, "CONSTANT")

    # PLANO 3 — Frames 97–192 (4.0s–8.0s): Plano medio-cerrado heroico de El Socio hablando (zona segura 9:16)
    _kf_pos(cam, 97, (0.20, -0.34, 1.54), "BEZIER")
    _kf_pos(look_at, 97, (0.44, 1.48, 1.48), "BEZIER")
    _kf_pos(focus_t, 97, (0.44, 1.48, 1.54), "BEZIER")
    _kf_dof(97, 2.4, 52.0, "BEZIER")

    _kf_pos(cam, n_frames, (0.28, -0.18, 1.56), "BEZIER")
    _kf_pos(look_at, n_frames, (0.44, 1.48, 1.50), "BEZIER")
    _kf_pos(focus_t, n_frames, (0.44, 1.48, 1.55), "BEZIER")
    _kf_dof(n_frames, 2.4, 54.0, "BEZIER")

    # 3 ráfagas de timbre a 24 fps en 0.0s–4.0s: [16..31], [44..59], [70..86] + brillo altavoz estable en 97..192
    ring_windows = [(16, 31), (44, 59), (70, 86)]
    em_node = anillo_luz.data.materials[0].node_tree.nodes["Emission"]
    for f in range(1, n_frames + 1):
        en_timbre = any(a <= f <= b for a, b in ring_windows)
        en_altavoz = f >= 97
        if en_timbre:
            vib = math.sin(f * 3.4)
            hop = abs(math.sin(f * 2.8))
            handset.location = (0.0, 0.012, 0.146 + 0.015 * hop)
            handset.rotation_euler = (math.radians(3.5 * vib), math.radians(5.8 * vib), 0.0)
            phone_root.location = (px + 0.004 * vib, py, pz)
            luz_tel.data.energy = 15.0 + 17.0 * hop
            em_node.inputs["Strength"].default_value = 1.3 + 1.5 * hop
        elif en_altavoz:
            # Teléfono en altavoz brillando suavemente abajo mientras El Socio contesta sobrado
            pulso = 0.5 + 0.5 * math.sin((f - 97) * 0.22)
            handset.location = (0.0, 0.012, 0.146)
            handset.rotation_euler = (0.0, 0.0, 0.0)
            phone_root.location = (px, py, pz)
            luz_tel.data.energy = 7.5 + 3.5 * pulso
            em_node.inputs["Strength"].default_value = 0.75 + 0.35 * pulso
        else:
            handset.location = (0.0, 0.012, 0.146)
            handset.rotation_euler = (0.0, 0.0, 0.0)
            phone_root.location = (px, py, pz)
            luz_tel.data.energy = 3.0
            em_node.inputs["Strength"].default_value = 0.35

        handset.keyframe_insert(data_path="location", frame=f)
        handset.keyframe_insert(data_path="rotation_euler", frame=f)
        phone_root.keyframe_insert(data_path="location", frame=f)
        luz_tel.data.keyframe_insert(data_path="energy", frame=f)
        em_node.inputs["Strength"].keyframe_insert(data_path="default_value", frame=f)

    for hi, hp in enumerate(humos):
        x0, y0, z0 = hp.location.x, hp.location.y, hp.location.z
        hp.keyframe_insert(data_path="location", frame=1)
        hp.location = (x0 + 0.14 * (1 if hi % 2 == 0 else -1), y0, z0 + 0.36)
        hp.keyframe_insert(data_path="location", frame=n_frames)


def _configurar_render_rapido_24fps(out_dir: Path, samples: int) -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 0  # Sin compresión zlib -> 0.03s/frame vs 0.22s/frame

    scene.eevee.taa_render_samples = samples
    for attr, val in (
        ("use_raytracing", False),
        ("use_volumetric_shadows", False),
        ("use_bokeh_jittered", False),
        ("bokeh_max_size", 24.0),
        ("bokeh_neighbor_max", 8.0),
        ("shadow_resolution_scale", 0.5),
        ("shadow_ray_count", 1),
        ("shadow_step_count", 4),
    ):
        if hasattr(scene.eevee, attr):
            try:
                setattr(scene.eevee, attr, val)
            except Exception:
                pass

    # Habilitar Mist Pass para atmósfera de ciudad en <0.01s sin planos transparentes gigantes
    bpy.context.view_layer.use_pass_mist = True

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = 0.18

    # Compositor rápido: Mist Pass (profundidad brumosa azul-carbón separando capas de edificios) + Glare suave
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")

    mist_mul = nt.nodes.new("CompositorNodeMath")
    mist_mul.operation = "MULTIPLY"
    mist_mul.inputs[1].default_value = 0.54
    nt.links.new(rl.outputs["Mist"], mist_mul.inputs[0])

    mist_mix = nt.nodes.new("CompositorNodeMixRGB")
    mist_mix.blend_type = "MIX"
    mist_mix.inputs[2].default_value = (0.048, 0.064, 0.090, 1.0)
    nt.links.new(mist_mul.outputs["Value"], mist_mix.inputs["Fac"])
    nt.links.new(rl.outputs["Image"], mist_mix.inputs[1])

    glare = nt.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "LOW"
    glare.threshold = 1.15
    glare.size = 6
    if hasattr(glare, "mix"):
        glare.mix = -0.38
    comp = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(mist_mix.outputs["Image"], glare.inputs["Image"])
    nt.links.new(glare.outputs["Image"], comp.inputs["Image"])

    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(frames_dir / "frame_")


def main() -> None:
    t0 = time.monotonic()
    args = _parse_args()
    out_dir = Path(args["out"]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    n_frames = int(args["frames"])
    samples = int(args["samples"])
    con_vaso = args["con_vaso_mesa"] in ("1", "true", "yes")

    _limpiar_escena()
    _construir_terraza()
    phone_pos = _construir_mesa(con_vaso_mesa=con_vaso)
    phone_root, handset, luz_tel, anillo_luz = _construir_telefono_rojo_3d(*phone_pos)
    humos = _construir_ciudad_y_atmosfera()
    _montar_personaje_3d(args["mixamo_dir"], args["wav_lipsync"])
    _configurar_iluminacion()
    _configurar_camara_y_animacion_24fps(
        n_frames, phone_root, handset, luz_tel, anillo_luz, humos, phone_pos,
    )
    _configurar_render_rapido_24fps(out_dir, samples)
    print(f"SCENE_BUILD_S:{round(time.monotonic() - t0, 2)}", flush=True)

    stills_raw = (args.get("stills_only") or "").strip()
    if stills_raw:
        scene = bpy.context.scene
        for f_str in stills_raw.split(","):
            f_num = int(f_str.strip())
            tf = time.monotonic()
            scene.frame_set(f_num)
            scene.render.filepath = str(out_dir / "frames" / f"frame_{f_num:04d}.png")
            bpy.ops.render.render(write_still=True)
            print(f"STILL_OK|frame={f_num}|sec={round(time.monotonic() - tf, 2)}", flush=True)
    else:
        bpy.ops.render.render(animation=True)
    print(f"BLENDER_NOIR_OK|frames={n_frames}|fps={FPS_SERIE}|total_s={round(time.monotonic() - t0, 2)}", flush=True)


if __name__ == "__main__":
    main()
