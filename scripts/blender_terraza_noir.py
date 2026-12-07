#!/usr/bin/env python3
"""Set 3D #1 Cine Noir 2.5D — Terraza Nocturna de El Socio (Blender 4.5 LTS EEVEE Next, optimizado GTX 1650).

Construye y renderiza en 9:16 (1080×1920, 30 fps, 225 frames = 7.5 s) la terraza nocturna
de lujo con estética dark-luxury (#0B0B0D carbón, #F4F2EC hueso, #C5C9CE plata, #9E1B24 vino):
  - Suelo de basalto oscuro ligeramente húmedo con reflejos sutiles.
  - Baranda de hierro negro mate + columnas de piedra + línea arquitectónica rojo vino.
  - Mesa bistró mate con vaso de whisky cristalino y teléfono rojo retro 3D articulado
    que vibra físicamente y emite pulsos reales de luz roja sobre la mesa al sonar.
  - Ciudad nocturna 3D (mallas combinadas en bmesh: 4 draw calls) con ventanas emisivas
    convirtiéndose en bokeh cálido/plateado/vino real vía Depth of Field físico (`f-stop` 1.6–2.4).
  - Neblina volumétrica nocturna ligera + volutas suaves de humo flotando en contraluz.
  - Plano 2.5D (`Image as Plane`) listo para sprites PNG transparentes de El Socio con
    sombra proyectada real y luz de canto plateada/roja.
  - Cámara 3D cinematográfica (48 mm): dolly-in abierto -> punch-in al teléfono rojo
    vibrando -> paneo suave de vuelta al personaje.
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


def _parse_args() -> dict[str, str]:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    res = {"out": ".", "sprite": "", "frames": "225", "samples": "16", "stills_only": ""}
    i = 0
    while i < len(args):
        k = args[i]
        if k in ("--out", "--sprite", "--frames", "--samples", "--stills-only") and i + 1 < len(args):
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
        noise.inputs["Detail"].default_value = 5.0
        noise.inputs["Roughness"].default_value = 0.6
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
# 1. ARQUITECTURA DE LA TERRAZA NOCTURNA DE LUJO (MALLAS COMBINADAS RÁPIDAS)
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

    mat_piedra = _nuevo_mat_pbr("Mat_Piedra_Oscura", C_PIEDRA, roughness=0.68, noise_scale=7.0, bump_strength=0.18)
    mat_hierro = _nuevo_mat_pbr("Mat_Hierro_Baranda", C_METAL, metallic=0.88, roughness=0.30)
    mat_acento_vino = _mat_emision("Mat_Acento_Baranda", (0.90, 0.06, 0.10, 1.0), 2.2)

    # Piedra combinada (zócalo + pilares + muro lateral)
    bm_p = bmesh.new()
    _add_box_bm(bm_p, (0.0, 2.65, 0.16), (7.6, 0.24, 0.32))
    for px in (-2.4, 2.4):
        _add_box_bm(bm_p, (px, 2.65, 0.62), (0.34, 0.34, 1.24))
    _add_box_bm(bm_p, (2.65, 0.4, 1.8), (0.35, 4.6, 3.6))
    _obj_desde_bmesh("Terraza_Piedra", bm_p, mat_piedra)

    # Línea luminosa vino incrustada bajo la baranda
    _crear_caja("Baranda_LineaVino", (0.0, 2.60, 0.335), (7.4, 0.025, 0.012), mat_acento_vino, bevel=0.0)

    # Baranda metálica combinada en 1 sola malla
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
# 2. MESA MATE + VASO DE WHISKY + TELÉFONO ROJO RETRO 3D ARTICULADO
# ============================================================================

def _construir_mesa_y_whisky() -> tuple[float, float, float]:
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

    _crear_cilindro("Mesa_Base", (tx, ty, 0.025), 0.28, 0.05, mat_hierro, verts=40)
    _crear_cilindro("Mesa_Columna", (tx, ty, th * 0.5), 0.042, th - 0.04, mat_hierro, verts=28)
    _crear_cilindro("Mesa_Tablero", (tx, ty, th - 0.022), 0.44, 0.044, mat_mesa, verts=56)
    _crear_cilindro("Mesa_Arillo", (tx, ty, th - 0.022), 0.444, 0.012, mat_borde_plata, verts=56)

    # Vaso de whisky cristalino optimizado (glossy transparente sin refracción pesada)
    gx, gy = tx + 0.25, ty - 0.14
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
    mat_hielo = _nuevo_mat_pbr("Mat_Hielo", (0.88, 0.92, 0.98, 1.0), roughness=0.12, coat=0.6)

    _crear_cilindro("Vaso_Cristal", (gx, gy, th + 0.052), 0.042, 0.104, mat_vidrio, verts=28)
    _crear_cilindro("Vaso_Whisky", (gx, gy, th + 0.028), 0.036, 0.048, mat_whisky, verts=24)
    _crear_caja("Vaso_Hielo1", (gx - 0.008, gy + 0.004, th + 0.042), (0.024, 0.024, 0.022), mat_hielo, bevel=0.003)
    _crear_caja("Vaso_Hielo2", (gx + 0.012, gy - 0.006, th + 0.046), (0.022, 0.022, 0.020), mat_hielo, bevel=0.003)

    return tx - 0.04, ty + 0.03, th


def _construir_telefono_rojo_3d(px: float, py: float, pz: float):
    phone_root = bpy.data.objects.new("Telefono_Root", None)
    bpy.context.collection.objects.link(phone_root)
    phone_root.location = (px, py, pz)
    phone_root.rotation_euler = (0.0, 0.0, math.radians(-22.0))

    mat_lacado = _nuevo_mat_pbr("Mat_Telefono_Rojo", C_VINO, metallic=0.10, roughness=0.13, coat=0.95)
    mat_dial = _nuevo_mat_pbr("Mat_Dial_Hueso", C_HUESO, roughness=0.22, coat=0.4)
    mat_cromo = _nuevo_mat_pbr("Mat_Cromo_Telefono", C_PLATA, metallic=1.0, roughness=0.12)
    mat_negro = _nuevo_mat_pbr("Mat_Negro_Dial", (0.012, 0.012, 0.015, 1.0), roughness=0.35)
    mat_anillo_luz = _mat_emision("Mat_Anillo_PulsoRojo", (1.0, 0.06, 0.10, 1.0), 2.0)

    # Cuerpo trapezoidal clásico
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
    mod_b.width = 0.014
    mod_b.segments = 3
    cuerpo.parent = phone_root

    # Anillo luminoso rojo bajo la base
    anillo = _crear_cilindro("Telefono_AnilloLuz", (0.0, 0.0, 0.005), 0.118, 0.007, mat_anillo_luz, verts=40)
    anillo.parent = phone_root

    # Disco rotatorio frontal inclinado
    dial_tilt = math.radians(58.0)
    dial_base = _crear_cilindro("Telefono_DialBase", (0.0, -0.095, 0.056), 0.048, 0.014, mat_dial, verts=36, rot=(dial_tilt, 0.0, 0.0))
    dial_base.parent = phone_root
    dial_cap = _crear_cilindro("Telefono_DialCentro", (0.0, -0.102, 0.060), 0.020, 0.008, mat_cromo, verts=24, rot=(dial_tilt, 0.0, 0.0))
    dial_cap.parent = phone_root

    bm_holes = bmesh.new()
    for k in range(10):
        ang = math.radians(-30 + k * 27)
        hx = math.cos(ang) * 0.034
        hy_local = math.sin(ang) * 0.034
        _add_cyl_bm(
            bm_holes,
            (hx, -0.102 - hy_local * math.cos(dial_tilt) * 0.15, 0.060 + hy_local * math.sin(dial_tilt)),
            0.0052, 0.008, segments=12, rot_euler=(dial_tilt, 0.0, 0.0),
        )
    holes_obj = _obj_desde_bmesh("Dial_Holes", bm_holes, mat_negro, smooth=True)
    holes_obj.parent = phone_root

    # Horquillas cromadas
    bm_f = bmesh.new()
    for sx in (-0.052, 0.052):
        _add_box_bm(bm_f, (sx, 0.012, 0.125), (0.014, 0.032, 0.036))
    forks = _obj_desde_bmesh("Telefono_Horquillas", bm_f, mat_cromo, smooth=True)
    forks.parent = phone_root

    # Auricular 3D vibrante separado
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
            0.032, 0.034, mat_lacado, verts=28, rot=(0.0, side * math.radians(16.0), 0.0),
        )
        bell.parent = handset_pivot
        cap = _crear_cilindro(
            f"Telefono_Rejilla_{side}", (side * 0.123, 0.0, -0.035),
            0.025, 0.006, mat_cromo, verts=24, rot=(0.0, side * math.radians(16.0), 0.0),
        )
        cap.parent = handset_pivot

    # Cable espiralado decorativo
    cord_data = bpy.data.curves.new("Telefono_Cable", type="CURVE")
    cord_data.dimensions = "3D"
    cord_data.bevel_depth = 0.0038
    sp_c = cord_data.splines.new("POLY")
    n_pts = 40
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

    # Luz puntual ROJA REAL encima del teléfono (pulsa sobre la mesa al sonar)
    ldata = bpy.data.lights.new(name="Luz_Pulso_Telefono", type="POINT")
    ldata.color = C_VINO_LUZ
    ldata.energy = 4.0
    ldata.shadow_soft_size = 0.14
    luz_tel = bpy.data.objects.new(name="Luz_Pulso_Telefono", object_data=ldata)
    bpy.context.collection.objects.link(luz_tel)
    luz_tel.location = (px, py - 0.02, pz + 0.26)

    return phone_root, handset_pivot, luz_tel, anillo


# ============================================================================
# 3. CIUDAD NOCTURNA 3D COMBINADA (4 DRAW CALLS) + NEBLINA + HUMO SUAVE
# ============================================================================

def _construir_ciudad_y_atmosfera() -> list[bpy.types.Object]:
    rng = random.Random(2026)
    mat_edificio = _nuevo_mat_pbr("Mat_Edificio_Noir", (0.012, 0.013, 0.019, 1.0), roughness=0.82)
    mat_win_hueso = _mat_emision("Mat_Ventana_Hueso", (0.99, 0.89, 0.72, 1.0), 6.5)
    mat_win_plata = _mat_emision("Mat_Ventana_Plata", (0.76, 0.85, 0.99, 1.0), 5.2)
    mat_win_vino = _mat_emision("Mat_Ventana_Vino", (1.0, 0.12, 0.16, 1.0), 7.5)

    bm_torres = bmesh.new()
    bm_wh = bmesh.new()
    bm_wp = bmesh.new()
    bm_wv = bmesh.new()

    for idx in range(36):
        capa = idx % 3
        y = 15.5 + capa * 7.5 + rng.uniform(-1.0, 2.2)
        x = rng.uniform(-14.0 - capa * 4.5, 14.0 + capa * 4.5)
        w = rng.uniform(1.8, 3.8)
        d = rng.uniform(1.8, 3.0)
        h = rng.uniform(7.5, 19.5)
        z_base = -5.5
        _add_box_bm(bm_torres, (x, y, z_base + h * 0.5), (w, d, h))

        n_wins = rng.randint(12, 22)
        for _ in range(n_wins):
            wx = x + rng.uniform(-w * 0.40, w * 0.40)
            wz = z_base + rng.uniform(4.2, h - 0.8)
            wy = y - d * 0.5 - 0.04
            ww = rng.uniform(0.11, 0.21)
            wh = rng.uniform(0.15, 0.28)
            r_sel = rng.random()
            bm_dst = bm_wv if r_sel < 0.14 else (bm_wp if r_sel < 0.48 else bm_wh)
            _add_box_bm(bm_dst, (wx, wy, wz), (ww, 0.02, wh))

    _obj_desde_bmesh("Ciudad_Torres", bm_torres, mat_edificio)
    _obj_desde_bmesh("Ventanas_Hueso", bm_wh, mat_win_hueso)
    _obj_desde_bmesh("Ventanas_Plata", bm_wp, mat_win_plata)
    _obj_desde_bmesh("Ventanas_Vino", bm_wv, mat_win_vino)

    # Neblina nocturna volumétrica ligera (sin sombras volumétricas pesadas)
    bm_fog = bmesh.new()
    _add_box_bm(bm_fog, (0.0, 16.0, 4.0), (34.0, 24.0, 15.0))
    mat_fog = bpy.data.materials.new("Mat_Neblina_Noir")
    mat_fog.use_nodes = True
    nt_f = mat_fog.node_tree
    nt_f.nodes.clear()
    out_f = nt_f.nodes.new("ShaderNodeOutputMaterial")
    vol = nt_f.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.16, 0.18, 0.25, 1.0)
    vol.inputs["Density"].default_value = 0.014
    vol.inputs["Anisotropy"].default_value = 0.52
    nt_f.links.new(vol.outputs["Volume"], out_f.inputs["Volume"])
    _obj_desde_bmesh("Neblina_Volumetrica", bm_fog, mat_fog)

    # Volutas suaves de humo flotando en contraluz
    humos: list[bpy.types.Object] = []
    mat_humo = bpy.data.materials.new("Mat_Humo_Suave")
    mat_humo.use_nodes = True
    if hasattr(mat_humo, "surface_render_method"):
        mat_humo.surface_render_method = "BLENDED"
    nt_h = mat_humo.node_tree
    nt_h.nodes.clear()
    out_h = nt_h.nodes.new("ShaderNodeOutputMaterial")
    bsdf_h = nt_h.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf_h.inputs["Base Color"].default_value = (0.78, 0.81, 0.86, 1.0)
    bsdf_h.inputs["Roughness"].default_value = 0.95
    bsdf_h.inputs["Emission Color"].default_value = (0.68, 0.72, 0.80, 1.0)
    bsdf_h.inputs["Emission Strength"].default_value = 0.24

    tc = nt_h.nodes.new("ShaderNodeTexCoord")
    grad = nt_h.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "QUADRATIC_SPHERE"
    mapping = nt_h.nodes.new("ShaderNodeMapping")
    mapping.inputs["Location"].default_value = (-1.0, -1.0, 0.0)
    mapping.inputs["Scale"].default_value = (2.0, 2.0, 1.0)
    noise_h = nt_h.nodes.new("ShaderNodeTexNoise")
    noise_h.inputs["Scale"].default_value = 3.0
    noise_h.inputs["Detail"].default_value = 4.0
    mult1 = nt_h.nodes.new("ShaderNodeMath")
    mult1.operation = "MULTIPLY"
    mult2 = nt_h.nodes.new("ShaderNodeMath")
    mult2.operation = "MULTIPLY"
    mult2.inputs[1].default_value = 0.14

    nt_h.links.new(tc.outputs["UV"], mapping.inputs["Vector"])
    nt_h.links.new(mapping.outputs["Vector"], grad.inputs["Vector"])
    nt_h.links.new(tc.outputs["Object"], noise_h.inputs["Vector"])
    nt_h.links.new(grad.outputs["Fac"], mult1.inputs[0])
    nt_h.links.new(noise_h.outputs["Fac"], mult1.inputs[1])
    nt_h.links.new(mult1.outputs["Value"], mult2.inputs[0])
    nt_h.links.new(mult2.outputs["Value"], bsdf_h.inputs["Alpha"])
    nt_h.links.new(bsdf_h.outputs["BSDF"], out_h.inputs["Surface"])

    pos_humos = [
        (0.76, 1.32, 1.05, 0.65),
        (0.84, 1.48, 1.42, 0.85),
        (-0.10, 2.10, 1.28, 1.15),
        (0.25, 2.30, 1.65, 1.30),
    ]
    for hi, (hx, hy, hz, hs) in enumerate(pos_humos):
        bpy.ops.mesh.primitive_plane_add(size=hs, location=(hx, hy, hz), rotation=(math.radians(90.0), 0.0, 0.0))
        hp = bpy.context.active_object
        hp.name = f"Humo_Voluta_{hi}"
        hp.data.materials.append(mat_humo)
        humos.append(hp)

    return humos


# ============================================================================
# 4. PLANO 2.5D (`IMAGE AS PLANE`) PARA EL SOCIO CON SOMBRA Y LUZ DE CANTO
# ============================================================================

def _construir_plano_personaje(sprite_path: str) -> bpy.types.Object:
    w, h = 1.16, 1.74
    bpy.ops.mesh.primitive_plane_add(
        size=1.0,
        location=(0.38, 1.42, h * 0.5 - 0.06),
        rotation=(math.radians(90.0), 0.0, math.radians(-12.0)),
    )
    plano = bpy.context.active_object
    plano.name = "ElSocio_Sprite_Plane"
    plano.scale = (w, h, 1.0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

    mat = bpy.data.materials.new("Mat_ElSocio_Sprite25D")
    mat.use_nodes = True
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.55
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.25
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if sprite_path and os.path.isfile(sprite_path):
        img = bpy.data.images.load(sprite_path)
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.extension = "CLIP"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
        if "Emission Color" in bsdf.inputs:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
            bsdf.inputs["Emission Strength"].default_value = 0.20
    else:
        bsdf.inputs["Base Color"].default_value = (0.04, 0.04, 0.05, 1.0)

    plano.data.materials.append(mat)
    return plano


# ============================================================================
# 5. ILUMINACIÓN CINE NOIR + CÁMARA 3D CON DOF + ANIMACIÓN
# ============================================================================

def _configurar_iluminacion() -> None:
    world = bpy.data.worlds.new("Mundo_Noir")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.009, 0.010, 0.018, 1.0)
    bg.inputs["Strength"].default_value = 0.65

    # 1) Contraluz lunar plateado
    l_rim = bpy.data.lights.new("Luz_Luna_Rim", type="SPOT")
    l_rim.color = C_LUNA_LUZ
    l_rim.energy = 850.0
    l_rim.spot_size = math.radians(54.0)
    l_rim.spot_blend = 0.65
    l_rim.shadow_soft_size = 0.35
    o_rim = bpy.data.objects.new("Luz_Luna_Rim", l_rim)
    bpy.context.collection.objects.link(o_rim)
    o_rim.location = (1.85, 3.65, 3.35)
    o_rim.rotation_euler = (Vector((0.05, 1.05, 1.05)) - o_rim.location).to_track_quat("-Z", "Y").to_euler()

    # 2) Key suave cálido-hueso de terraza
    l_key = bpy.data.lights.new("Luz_Terraza_Key", type="AREA")
    l_key.color = C_CALIDA_LUZ
    l_key.energy = 78.0
    l_key.size = 1.65
    o_key = bpy.data.objects.new("Luz_Terraza_Key", l_key)
    bpy.context.collection.objects.link(o_key)
    o_key.location = (-1.15, -0.85, 2.55)
    o_key.rotation_euler = (Vector((0.05, 1.05, 1.05)) - o_key.location).to_track_quat("-Z", "Y").to_euler()

    # 3) Fill frío sutil
    l_fill = bpy.data.lights.new("Luz_Fill_Frio", type="AREA")
    l_fill.color = (0.45, 0.52, 0.66)
    l_fill.energy = 20.0
    l_fill.size = 2.4
    o_fill = bpy.data.objects.new("Luz_Fill_Frio", l_fill)
    bpy.context.collection.objects.link(o_fill)
    o_fill.location = (1.65, -1.4, 1.55)
    o_fill.rotation_euler = (Vector((-0.1, 0.9, 1.0)) - o_fill.location).to_track_quat("-Z", "Y").to_euler()

    # 4) Luz de canto rojo vino sobre el personaje
    l_vino_rim = bpy.data.lights.new("Luz_Canto_Vino", type="SPOT")
    l_vino_rim.color = C_VINO_LUZ
    l_vino_rim.energy = 150.0
    l_vino_rim.spot_size = math.radians(40.0)
    l_vino_rim.spot_blend = 0.75
    o_vr = bpy.data.objects.new("Luz_Canto_Vino", l_vino_rim)
    bpy.context.collection.objects.link(o_vr)
    o_vr.location = (-1.35, 2.15, 2.25)
    o_vr.rotation_euler = (Vector((0.38, 1.42, 1.25)) - o_vr.location).to_track_quat("-Z", "Y").to_euler()


def _configurar_camara_y_animacion(
    n_frames: int,
    phone_root: bpy.types.Object,
    handset: bpy.types.Object,
    luz_tel: bpy.types.Object,
    anillo_luz: bpy.types.Object,
    plano_socio: bpy.types.Object,
    humos: list[bpy.types.Object],
    phone_pos: tuple[float, float, float],
) -> None:
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = n_frames
    scene.render.fps = 30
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
    cam_data.dof.aperture_fstop = 2.2
    cam_data.dof.aperture_blades = 7

    cam = bpy.data.objects.new("Camara_Noir", cam_data)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    tr = cam.constraints.new(type="TRACK_TO")
    tr.target = look_at
    tr.track_axis = "TRACK_NEGATIVE_Z"
    tr.up_axis = "UP_Y"

    def _kf_pos(obj, f: int, loc: tuple[float, float, float]) -> None:
        obj.location = loc
        obj.keyframe_insert(data_path="location", frame=f)

    # 1) Frames 1–46 (0.0–1.53s): Plano abierto elegante (teléfono y cigarrillo 100% dentro de cuadro) + dolly-in
    _kf_pos(cam, 1, (-0.02, -2.68, 1.44))
    _kf_pos(look_at, 1, (-0.02, 1.12, 1.06))
    _kf_pos(focus_t, 1, (0.04, 1.05, 1.06))
    cam_data.dof.aperture_fstop = 2.4
    cam_data.dof.keyframe_insert(data_path="aperture_fstop", frame=1)

    _kf_pos(cam, 46, (-0.02, -2.18, 1.38))
    _kf_pos(look_at, 46, (-0.06, 1.05, 1.04))
    _kf_pos(focus_t, 46, (-0.06, 0.98, 1.04))
    cam_data.dof.aperture_fstop = 2.2
    cam_data.dof.keyframe_insert(data_path="aperture_fstop", frame=46)

    # 2) Frames 64–126 (2.13–4.20s): Punch-in rápido hacia el teléfono rojo sonando
    _kf_pos(cam, 64, (-0.22, -0.22, 1.15))
    _kf_pos(look_at, 64, (px + 0.02, py, pz + 0.08))
    _kf_pos(focus_t, 64, (px, py, pz + 0.08))
    cam_data.dof.aperture_fstop = 1.6
    cam_data.dof.keyframe_insert(data_path="aperture_fstop", frame=64)

    _kf_pos(cam, 126, (-0.27, -0.08, 1.12))
    _kf_pos(look_at, 126, (px + 0.01, py, pz + 0.08))
    _kf_pos(focus_t, 126, (px, py, pz + 0.08))
    cam_data.dof.aperture_fstop = 1.6
    cam_data.dof.keyframe_insert(data_path="aperture_fstop", frame=126)

    # 3) Frames 146–225 (4.87–7.50s): Paneo suave de vuelta a El Socio con rack focus
    _kf_pos(cam, 146, (0.24, -1.04, 1.42))
    _kf_pos(look_at, 146, (0.38, 1.42, 1.18))
    _kf_pos(focus_t, 146, (0.38, 1.42, 1.18))
    cam_data.dof.aperture_fstop = 2.0
    cam_data.dof.keyframe_insert(data_path="aperture_fstop", frame=146)

    _kf_pos(cam, n_frames, (0.30, -0.88, 1.44))
    _kf_pos(look_at, n_frames, (0.38, 1.42, 1.22))
    _kf_pos(focus_t, n_frames, (0.38, 1.42, 1.22))
    cam_data.dof.aperture_fstop = 2.0
    cam_data.dof.keyframe_insert(data_path="aperture_fstop", frame=n_frames)

    # Vibración física del teléfono + pulso rojo aterciopelado sin quemar altas luces
    ring_windows = [(48, 66), (75, 93), (104, 122)]
    em_node = anillo_luz.data.materials[0].node_tree.nodes["Emission"]
    for f in range(1, n_frames + 1):
        en_timbre = any(a <= f <= b for a, b in ring_windows)
        if en_timbre:
            vib = math.sin(f * 2.9)
            hop = abs(math.sin(f * 2.4))
            handset.location = (0.0, 0.012, 0.146 + 0.015 * hop)
            handset.rotation_euler = (math.radians(3.5 * vib), math.radians(5.8 * vib), 0.0)
            phone_root.location = (px + 0.004 * vib, py, pz)
            luz_tel.data.energy = 16.0 + 18.0 * hop
            em_node.inputs["Strength"].default_value = 2.4 + 2.6 * hop
        else:
            handset.location = (0.0, 0.012, 0.146)
            handset.rotation_euler = (0.0, 0.0, 0.0)
            phone_root.location = (px, py, pz)
            luz_tel.data.energy = 3.5
            em_node.inputs["Strength"].default_value = 0.8

        handset.keyframe_insert(data_path="location", frame=f)
        handset.keyframe_insert(data_path="rotation_euler", frame=f)
        phone_root.keyframe_insert(data_path="location", frame=f)
        luz_tel.data.keyframe_insert(data_path="energy", frame=f)
        em_node.inputs["Strength"].keyframe_insert(data_path="default_value", frame=f)

    # Sutil respiración y reacción del sprite 2.5D
    base_z = plano_socio.location.z
    for f in (1, 46, 62, 130, 160, n_frames):
        reaccion = -4.0 if 62 <= f <= 130 else (-12.0 if f < 62 else -6.0)
        plano_socio.location.z = base_z + (0.012 if f % 30 == 0 else 0.0)
        plano_socio.rotation_euler.z = math.radians(reaccion)
        plano_socio.keyframe_insert(data_path="location", index=2, frame=f)
        plano_socio.keyframe_insert(data_path="rotation_euler", index=2, frame=f)

    # Deriva suave del humo
    for hi, hp in enumerate(humos):
        x0, y0, z0 = hp.location.x, hp.location.y, hp.location.z
        hp.keyframe_insert(data_path="location", frame=1)
        hp.location = (x0 + 0.14 * (1 if hi % 2 == 0 else -1), y0, z0 + 0.42)
        hp.keyframe_insert(data_path="location", frame=n_frames)


def _configurar_render_y_compositor(out_dir: Path, samples: int) -> None:
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    scene.eevee.taa_render_samples = samples
    # Desactivar raytracing pesado por muestra y sombras volumétricas (gana ~50x velocidad en GTX 1650)
    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = False
    if hasattr(scene.eevee, "use_volumetric_shadows"):
        scene.eevee.use_volumetric_shadows = False
    if hasattr(scene.eevee, "volumetric_tile_size"):
        scene.eevee.volumetric_tile_size = "8"
    if hasattr(scene.eevee, "volumetric_samples"):
        scene.eevee.volumetric_samples = 16
    if hasattr(scene.eevee, "volumetric_end"):
        scene.eevee.volumetric_end = 36.0

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = 0.35

    # Glare Fog Glow en calidad MEDIUM (rápido y cinematográfico)
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    glare = nt.nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "MEDIUM"
    glare.threshold = 1.1
    glare.size = 7
    if hasattr(glare, "mix"):
        glare.mix = -0.30
    comp = nt.nodes.new("CompositorNodeComposite")
    nt.links.new(rl.outputs["Image"], glare.inputs["Image"])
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

    _limpiar_escena()
    _construir_terraza()
    phone_pos = _construir_mesa_y_whisky()
    phone_root, handset, luz_tel, anillo_luz = _construir_telefono_rojo_3d(*phone_pos)
    humos = _construir_ciudad_y_atmosfera()
    plano_socio = _construir_plano_personaje(args["sprite"])
    _configurar_iluminacion()
    _configurar_camara_y_animacion(
        n_frames, phone_root, handset, luz_tel, anillo_luz, plano_socio, humos, phone_pos,
    )
    _configurar_render_y_compositor(out_dir, samples)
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
    print(f"BLENDER_NOIR_OK|frames={n_frames}|total_s={round(time.monotonic() - t0, 2)}", flush=True)


if __name__ == "__main__":
    main()
