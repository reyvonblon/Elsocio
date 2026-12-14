#!/usr/bin/env python3
"""Rig 3D Articulado de El Socio (Cabeza 3D Icónica + Shader Cómic Noir + Acoplador Mixamo NLA).

Estética calibrada a novela gráfica noir (Spider-Verse / The Wolf Among Us):
  - Paleta oficial: #0B0B0D carbón · #F4F2EC hueso · #C5C9CE plata · #9E1B24 rojo vino.
  - Cabeza 3D esculpida: esfera/óvalo negro mate con textura sutil, sombrero de copa negro
    satinado con cinta hueso `#F4F2EC` y ala curva, gafas redondas blancas con cristal oscuro
    y reflejo diagonal cel-shaded, y bigote plateado 3D articulado (pivotes izq/der) que
    reacciona automáticamente al volumen RMS de cualquier archivo `.wav`.
  - Shader Cómic Noir reusable (`crear_shader_comic_noir`): cel-shading en escalones
    (`Diffuse BSDF -> ShaderToRGB -> ColorRamp`), luz de canto plateada/roja vía LayerWeight
    y contorno de tinta negra (`Solidify` con normales invertidas + backface culling).
  - Acoplador automático de Mixamo (`ensamblar_socio_mixamo`): carga `socio_base.fbx`
    (`With Skin`), oculta la cabeza base, emparenta la cabeza 3D al hueso `mixamorig:Head`,
    aplica el Shader Cómic Noir a traje/camisa/corbata/guantes y encadena clips `.fbx`
    (`Without Skin`) en el NLA Editor con fundidos suaves.

Uso standalone (Look-Dev de la cabeza 3D + Shader Cómic Noir en la HP GPU):
    blender.exe -b -P blender_socio_rig.py -- --lookdev-out D:\\ElSocioWorker\\tmp\\lookdev
"""

from __future__ import annotations

import math
import os
import struct
import sys
import time
import wave
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Matrix, Vector

MIXAMO_DIR_WIN = r"D:\ElSocioWorker\assets_3d\mixamo"

# Colores lineales calibrados a la paleta oficial de El Socio
C_TINTA = (0.004, 0.004, 0.006, 1.0)
C_CABEZA_MATE = (0.011, 0.011, 0.014, 1.0)
C_TRAJE = (0.018, 0.019, 0.024, 1.0)
C_GUANTES = (0.014, 0.015, 0.019, 1.0)
C_SOMBRERO = (0.015, 0.016, 0.020, 1.0)
C_HUESO = (0.86, 0.83, 0.76, 1.0)
C_PLATA = (0.72, 0.75, 0.80, 1.0)
C_VINO = (0.32, 0.014, 0.024, 1.0)
C_CRISTAL = (0.018, 0.020, 0.026, 1.0)


# ============================================================================
# 1. SHADER CÓMIC NOIR (CEL-SHADED + LUZ DE CANTO + CONTORNO DE TINTA)
# ============================================================================

def crear_material_tinta(nombre: str = "Mat_Tinta_Contorno") -> bpy.types.Material:
    """Material negro puro con backface culling para el contorno tipo tinta (inverted hull)."""
    existente = bpy.data.materials.get(nombre)
    if existente:
        return existente
    mat = bpy.data.materials.new(name=nombre)
    mat.use_nodes = True
    mat.use_backface_culling = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = C_TINTA
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def crear_shader_comic_noir(
    nombre: str,
    color_sombra: tuple[float, float, float, float],
    color_medio: tuple[float, float, float, float],
    color_luz: tuple[float, float, float, float],
    *,
    color_rim: tuple[float, float, float, float] = (0.76, 0.82, 0.92, 1.0),
    fuerza_rim: float = 0.55,
    color_rim_vino: tuple[float, float, float, float] = (0.75, 0.07, 0.11, 1.0),
    fuerza_rim_vino: float = 0.16,
    ruido_escala: float = 0.0,
    ruido_bump: float = 0.0,
    suave: bool = False,
) -> bpy.types.Material:
    """Crea un Shader Cómic Noir estilo novela gráfica (cel-shaded + luz de canto plateada/vino)."""
    mat = bpy.data.materials.new(name=nombre)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    diff.inputs["Roughness"].default_value = 0.85

    if ruido_escala > 0 and ruido_bump > 0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = ruido_escala
        noise.inputs["Detail"].default_value = 6.0
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = ruido_bump
        bump.inputs["Distance"].default_value = 0.006
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], diff.inputs["Normal"])

    s2rgb = nt.nodes.new("ShaderNodeShaderToRGB")
    nt.links.new(diff.outputs["BSDF"], s2rgb.inputs["Shader"])

    # Rampa de cel-shading en 3 bandas editoriales (sombra profunda -> tono base -> luz nítida)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "LINEAR" if suave else "CONSTANT"
    elems = ramp.color_ramp.elements
    elems[0].position = 0.0
    elems[0].color = color_sombra
    elems[1].position = 0.30
    elems[1].color = color_medio
    e2 = ramp.color_ramp.elements.new(0.68)
    e2.color = color_luz
    nt.links.new(s2rgb.outputs["Color"], ramp.inputs["Fac"])

    # Luz de canto Fresnel estilo cómic (plateada principal + sutil rebote rojo vino)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.34
    rim_ramp = nt.nodes.new("ShaderNodeValToRGB")
    rim_ramp.color_ramp.interpolation = "LINEAR"
    rim_ramp.color_ramp.elements[0].position = 0.60
    rim_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    rim_ramp.color_ramp.elements[1].position = 0.78
    rim_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(lw.outputs["Facing"], rim_ramp.inputs["Fac"])

    # Mezcla de rim plateado + toque vino sutil (ShaderNodeMix RGBA: inputs[0]=Factor, [6]=A, [7]=B, outputs[2]=Result)
    mix_rim_col = nt.nodes.new("ShaderNodeMix")
    mix_rim_col.data_type = "RGBA"
    mix_rim_col.inputs[0].default_value = min(0.55, fuerza_rim_vino / max(0.01, fuerza_rim + fuerza_rim_vino))
    mix_rim_col.inputs[6].default_value = color_rim
    mix_rim_col.inputs[7].default_value = color_rim_vino

    mult_rim = nt.nodes.new("ShaderNodeMath")
    mult_rim.operation = "MULTIPLY"
    mult_rim.inputs[1].default_value = fuerza_rim
    nt.links.new(rim_ramp.outputs["Color"], mult_rim.inputs[0])

    mix_final = nt.nodes.new("ShaderNodeMix")
    mix_final.data_type = "RGBA"
    mix_final.blend_type = "SCREEN"
    nt.links.new(mult_rim.outputs["Value"], mix_final.inputs[0])
    nt.links.new(ramp.outputs["Color"], mix_final.inputs[6])
    nt.links.new(mix_rim_col.outputs[2], mix_final.inputs[7])

    # Emisión controlada (shader toon puro que respeta sombras de EEVEE Next vía ShaderToRGB)
    em_out = nt.nodes.new("ShaderNodeEmission")
    em_out.inputs["Strength"].default_value = 1.0
    nt.links.new(mix_final.outputs[2], em_out.inputs["Color"])
    nt.links.new(em_out.outputs["Emission"], out.inputs["Surface"])
    return mat


def libreria_materiales_comic_noir() -> dict[str, bpy.types.Material]:
    """Crea la librería completa de shaders Cómic Noir calibrados al look-dev de El Socio."""
    return {
        "tinta": crear_material_tinta(),
        "cabeza": crear_shader_comic_noir(
            "Comic_Cabeza_Obsidiana",
            (0.005, 0.005, 0.007, 1.0),
            (0.014, 0.015, 0.020, 1.0),
            (0.048, 0.052, 0.064, 1.0),
            fuerza_rim=0.48,
            fuerza_rim_vino=0.14,
            ruido_escala=48.0,
            ruido_bump=0.06,
            suave=True,
        ),
        "sombrero": crear_shader_comic_noir(
            "Comic_Sombrero_Seda",
            (0.006, 0.006, 0.009, 1.0),
            (0.020, 0.022, 0.028, 1.0),
            (0.11, 0.12, 0.14, 1.0),
            fuerza_rim=0.62,
            fuerza_rim_vino=0.08,
            suave=True,
        ),
        "cinta_hueso": crear_shader_comic_noir(
            "Comic_Cinta_Hueso",
            (0.32, 0.30, 0.27, 1.0),
            (0.74, 0.71, 0.65, 1.0),
            (0.95, 0.93, 0.88, 1.0),
            fuerza_rim=0.25,
            fuerza_rim_vino=0.04,
            suave=False,
        ),
        "gafas_marco": crear_shader_comic_noir(
            "Comic_Gafas_Blanco",
            (0.38, 0.39, 0.42, 1.0),
            (0.84, 0.84, 0.86, 1.0),
            (0.99, 0.99, 1.0, 1.0),
            fuerza_rim=0.35,
            fuerza_rim_vino=0.02,
            suave=False,
        ),
        "gafas_cristal": crear_shader_comic_noir(
            "Comic_Gafas_Cristal",
            (0.004, 0.005, 0.007, 1.0),
            (0.013, 0.015, 0.021, 1.0),
            (0.052, 0.062, 0.078, 1.0),
            fuerza_rim=0.18,
            fuerza_rim_vino=0.02,
            suave=True,
        ),
        "gafas_reflejo": crear_shader_comic_noir(
            "Comic_Gafas_Reflejo_Sutil",
            (0.32, 0.36, 0.42, 1.0),
            (0.56, 0.61, 0.68, 1.0),
            (0.76, 0.80, 0.86, 1.0),
            fuerza_rim=0.08,
            fuerza_rim_vino=0.0,
            suave=False,
        ),
        "bigote": crear_shader_comic_noir(
            "Comic_Bigote_Plata",
            (0.22, 0.25, 0.31, 1.0),
            (0.56, 0.60, 0.66, 1.0),
            (0.93, 0.95, 0.98, 1.0),
            fuerza_rim=0.38,
            fuerza_rim_vino=0.03,
            ruido_escala=115.0,
            ruido_bump=0.14,
            suave=False,
        ),
        "traje": crear_shader_comic_noir(
            "Comic_Traje_Sastre",
            (0.0025, 0.0028, 0.004, 1.0),
            (0.0085, 0.0095, 0.013, 1.0),
            (0.028, 0.031, 0.040, 1.0),
            fuerza_rim=0.46,
            fuerza_rim_vino=0.18,
            ruido_escala=65.0,
            ruido_bump=0.05,
            suave=True,
        ),
        "camisa": crear_shader_comic_noir(
            "Comic_Camisa_Hueso",
            (0.34, 0.32, 0.29, 1.0),
            (0.76, 0.73, 0.67, 1.0),
            (0.96, 0.94, 0.89, 1.0),
            fuerza_rim=0.20,
            fuerza_rim_vino=0.05,
            suave=False,
        ),
        "corbata": crear_shader_comic_noir(
            "Comic_Corbata_Vino",
            (0.06, 0.003, 0.006, 1.0),
            (0.26, 0.012, 0.022, 1.0),
            (0.55, 0.032, 0.052, 1.0),
            fuerza_rim=0.28,
            fuerza_rim_vino=0.35,
            suave=False,
        ),
        "guantes": crear_shader_comic_noir(
            "Comic_Guantes_Cuero",
            (0.003, 0.003, 0.004, 1.0),
            (0.0095, 0.0105, 0.014, 1.0),
            (0.038, 0.042, 0.052, 1.0),
            fuerza_rim=0.52,
            fuerza_rim_vino=0.14,
            suave=True,
        ),
    }


def agregar_contorno_tinta(obj: bpy.types.Object, mat_tinta: bpy.types.Material, grosor: float = 0.0032) -> None:
    """Agrega delineado tipo novela gráfica (inverted-hull Solidify) a cualquier malla."""
    if obj.type != "MESH" or not obj.data:
        return
    if mat_tinta.name not in [m.name for m in obj.data.materials if m]:
        obj.data.materials.append(mat_tinta)
    mat_idx = [m.name if m else "" for m in obj.data.materials].index(mat_tinta.name)
    mod = obj.modifiers.new(name="Tinta_Contorno", type="SOLIDIFY")
    mod.thickness = grosor
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.material_offset = mat_idx
    mod.use_rim = False


def _mesh_desde_bm(nombre: str, bm: bmesh.types.BMesh, mat: bpy.types.Material, *, smooth: bool = True) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(f"{nombre}_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(nombre, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


# ============================================================================
# 2. MODELADO 3D DE LA CABEZA ICÓNICA DE EL SOCIO (CALIBRADA AL LOOK-DEV)
# ============================================================================

def construir_cabeza_socio_3d(
    mats: dict[str, bpy.types.Material] | None = None,
    *,
    con_tinta: bool = True,
) -> dict[str, bpy.types.Object]:
    """Construye la cabeza 3D completa de El Socio lista para emparentar a `mixamorig:Head`.

    Convención de ejes (estándar Blender frontal mirando hacia `-Y`, arriba `+Z`, derecha `+X`):
      - Origen `(0, 0, 0)` = centro del cráneo (listo para posicionar en el hueso Head).
      - Radio cabeza ≈ `0.115 m` (proporción natural sobre cuerpo humanoide 1.78 m).
    """
    mats = mats or libreria_materiales_comic_noir()
    mat_tinta = mats["tinta"]

    root = bpy.data.objects.new("ElSocio_Cabeza_Root", None)
    bpy.context.collection.objects.link(root)

    # 1) Cráneo / Esfera negro mate escultórica (ligeramente ovalada como en la referencia)
    bm_h = bmesh.new()
    bmesh.ops.create_uvsphere(bm_h, u_segments=48, v_segments=32, radius=0.116)
    for v in bm_h.verts:
        v.co.x *= 0.96
        v.co.y *= 0.98
        v.co.z *= 1.04
        if v.co.z < -0.04:
            # Sutil afinamiento hacia mentón/cuello como en la referencia
            f = min(1.0, abs(v.co.z + 0.04) / 0.08)
            v.co.x *= 1.0 - 0.12 * f
            v.co.y *= 1.0 - 0.08 * f
    cabeza = _mesh_desde_bm("Socio_Cabeza_Esfera", bm_h, mats["cabeza"])
    cabeza.parent = root
    if con_tinta:
        agregar_contorno_tinta(cabeza, mat_tinta, grosor=0.0028)

    # Cuello negro mate limpio para transición al cuello de la camisa
    bm_n = bmesh.new()
    bmesh.ops.create_cone(
        bm_n, cap_ends=True, cap_tris=False, segments=28,
        radius1=0.058, radius2=0.050, depth=0.108, matrix=Matrix.Translation((0.0, 0.008, -0.128)),
    )
    cuello = _mesh_desde_bm("Socio_Cuello", bm_n, mats["cabeza"])
    cuello.parent = root

    # 2) Sombrero de copa negro satinado con ala curva y cinta hueso `#F4F2EC`
    hat_pivot = bpy.data.objects.new("Socio_Sombrero_Pivot", None)
    bpy.context.collection.objects.link(hat_pivot)
    hat_pivot.parent = root
    hat_pivot.location = (0.0, 0.005, 0.088)
    # Inclinación elegante estilo Lucifer (calibrada a la referencia)
    hat_pivot.rotation_euler = (math.radians(-6.5), math.radians(-11.0), math.radians(3.5))

    # Copa ligeramente acampanada arriba (estética clásica de gala)
    bm_c = bmesh.new()
    bmesh.ops.create_cone(
        bm_c, cap_ends=True, cap_tris=False, segments=48,
        radius1=0.104, radius2=0.118, depth=0.178, matrix=Matrix.Translation((0.0, 0.0, 0.094)),
    )
    copa = _mesh_desde_bm("Socio_Sombrero_Copa", bm_c, mats["sombrero"])
    mod_bc = copa.modifiers.new("Bevel", "BEVEL")
    mod_bc.width = 0.006
    mod_bc.segments = 3
    copa.parent = hat_pivot
    if con_tinta:
        agregar_contorno_tinta(copa, mat_tinta, grosor=0.0030)

    # Cinta satinada hueso `#F4F2EC` rodeando la base de la copa
    bm_band = bmesh.new()
    bmesh.ops.create_cone(
        bm_band, cap_ends=True, cap_tris=False, segments=48,
        radius1=0.1078, radius2=0.1112, depth=0.036, matrix=Matrix.Translation((0.0, 0.0, 0.024)),
    )
    cinta = _mesh_desde_bm("Socio_Sombrero_Cinta", bm_band, mats["cinta_hueso"])
    cinta.parent = hat_pivot
    if con_tinta:
        agregar_contorno_tinta(cinta, mat_tinta, grosor=0.0018)

    # Ala ovalada suavemente curvada (bordes laterales levemente levantados como en la referencia)
    bm_brim = bmesh.new()
    bmesh.ops.create_cone(
        bm_brim, cap_ends=True, cap_tris=False, segments=56,
        radius1=0.164, radius2=0.164, depth=0.011, matrix=Matrix.Translation((0.0, 0.0, 0.005)),
    )
    for v in bm_brim.verts:
        v.co.y *= 1.07
        r_lat = abs(v.co.x) / 0.164
        v.co.z += (r_lat ** 2.2) * 0.022 - (abs(v.co.y) / 0.178) ** 2 * 0.008
    ala = _mesh_desde_bm("Socio_Sombrero_Ala", bm_brim, mats["sombrero"])
    mod_ba = ala.modifiers.new("Bevel", "BEVEL")
    mod_ba.width = 0.003
    mod_ba.segments = 2
    ala.parent = hat_pivot
    if con_tinta:
        agregar_contorno_tinta(ala, mat_tinta, grosor=0.0025)

    # 3) Gafas redondas blancas (`#F4F2EC`) con cristales ahumados y reflejo diagonal
    # Ubicadas claramente por delante de la superficie de la esfera (-0.114 m) para 0% clipping
    gafas_pivot = bpy.data.objects.new("Socio_Gafas_Pivot", None)
    bpy.context.collection.objects.link(gafas_pivot)
    gafas_pivot.parent = root
    gafas_pivot.location = (0.0, -0.128, 0.012)

    for side, tag in ((-1, "Izq"), (1, "Der")):
        cx = side * 0.044
        # Aro blanco toroidal grueso (curva cerrada con bevel limpio completamente libre del cráneo)
        c_aro = bpy.data.curves.new(f"Gafa_Aro_{tag}", type="CURVE")
        c_aro.dimensions = "3D"
        c_aro.bevel_depth = 0.0052
        c_aro.bevel_resolution = 6
        sp = c_aro.splines.new("POLY")
        n_ring = 40
        sp.points.add(n_ring - 1)
        for k in range(n_ring):
            ang = 2.0 * math.pi * k / n_ring
            px = cx + math.cos(ang) * 0.0345
            pz = math.sin(ang) * 0.0345
            # Ligera curvatura envolvente sin tocar la esfera facial
            py = (abs(px) ** 1.35) * 0.24
            sp.points[k].co = (px, py, pz, 1.0)
        sp.use_cyclic_u = True
        aro = bpy.data.objects.new(f"Socio_Gafa_Aro_{tag}", c_aro)
        bpy.context.collection.objects.link(aro)
        aro.data.materials.append(mats["gafas_marco"])
        aro.parent = gafas_pivot

        # Cristal oscuro ahumado (totalmente por delante del cráneo, asentado dentro del aro)
        cy_lens = (abs(cx) ** 1.35) * 0.24 + 0.002
        bm_l = bmesh.new()
        bmesh.ops.create_cone(
            bm_l, cap_ends=True, cap_tris=False, segments=32,
            radius1=0.0315, radius2=0.0315, depth=0.0035,
            matrix=Matrix.Translation((cx, cy_lens, 0.0))
            @ Matrix.Rotation(side * math.radians(-10.0), 4, "Z")
            @ Matrix.Rotation(math.radians(90.0), 4, "X"),
        )
        lente = _mesh_desde_bm(f"Socio_Gafa_Cristal_{tag}", bm_l, mats["gafas_cristal"])
        lente.parent = gafas_pivot

        # 2 franjas diagonales rectas y limpias (paralelas, asimétricas y sutiles; cero zigzag)
        bm_rf = bmesh.new()
        rot_lens = Matrix.Rotation(side * math.radians(-10.0), 4, "Z")
        rot_diag = Matrix.Rotation(math.radians(34.0), 4, "Y")
        # Franja principal limpia + franja secundaria fina paralela desplazada en perpendicular
        bmesh.ops.create_cube(
            bm_rf, size=1.0,
            matrix=Matrix.Translation((cx - 0.0065, cy_lens - 0.0026, 0.0035))
            @ rot_lens @ rot_diag @ Matrix.Diagonal((0.0052, 0.0006, 0.036, 1.0)),
        )
        bmesh.ops.create_cube(
            bm_rf, size=1.0,
            matrix=Matrix.Translation((cx + 0.0045, cy_lens - 0.0026, -0.0035))
            @ rot_lens @ rot_diag @ Matrix.Diagonal((0.0022, 0.0006, 0.024, 1.0)),
        )
        mat_rf = mats.get("gafas_reflejo", mats["gafas_marco"])
        reflejo = _mesh_desde_bm(f"Socio_Gafa_Reflejo_{tag}", bm_rf, mat_rf, smooth=False)
        reflejo.parent = gafas_pivot

        # Patilla lateral abrazando suavemente el cráneo sin sobresalir en pico
        c_pat = bpy.data.curves.new(f"Gafa_Patilla_{tag}", type="CURVE")
        c_pat.dimensions = "3D"
        c_pat.bevel_depth = 0.0025
        c_pat.bevel_resolution = 4
        sp_p = c_pat.splines.new("BEZIER")
        pts_p = [
            (side * 0.075, 0.009, 0.003),
            (side * 0.097, 0.052, 0.006),
            (side * 0.109, 0.112, 0.004),
            (side * 0.103, 0.152, -0.003),
        ]
        sp_p.bezier_points.add(len(pts_p) - 1)
        for idx, pco in enumerate(pts_p):
            bp = sp_p.bezier_points[idx]
            bp.co = pco
            bp.handle_left_type = "AUTO"
            bp.handle_right_type = "AUTO"
        pat = bpy.data.objects.new(f"Socio_Gafa_Patilla_{tag}", c_pat)
        bpy.context.collection.objects.link(pat)
        pat.data.materials.append(mats["gafas_marco"])
        pat.parent = gafas_pivot

    # Puente nasal arqueado de las gafas (unión nítida entre ambos aros)
    c_br = bpy.data.curves.new("Gafa_Puente", type="CURVE")
    c_br.dimensions = "3D"
    c_br.bevel_depth = 0.0044
    c_br.bevel_resolution = 5
    sp_br = c_br.splines.new("BEZIER")
    sp_br.bezier_points.add(2)
    for idx, pt in enumerate([(-0.011, 0.002, 0.004), (0.0, -0.004, 0.013), (0.011, 0.002, 0.004)]):
        bp = sp_br.bezier_points[idx]
        bp.co = pt
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    puente = bpy.data.objects.new("Socio_Gafa_Puente", c_br)
    bpy.context.collection.objects.link(puente)
    puente.data.materials.append(mats["gafas_marco"])
    puente.parent = gafas_pivot

    # 4) Bigote plateado 3D articulado (2 pivotes independientes unidos limpiamente al centro)
    bigote_pivots: dict[str, bpy.types.Object] = {}
    for side, tag in ((-1, "Izq"), (1, "Der")):
        piv = bpy.data.objects.new(f"Bigote_{tag}_Pivot", None)
        bpy.context.collection.objects.link(piv)
        piv.parent = root
        piv.location = (0.0, -0.123, -0.045)

        c_m = bpy.data.curves.new(f"Bigote_{tag}_Curve", type="CURVE")
        c_m.dimensions = "3D"
        c_m.bevel_depth = 0.0132
        c_m.bevel_resolution = 8
        c_m.use_fill_caps = True
        sp_m = c_m.splines.new("BEZIER")
        # 5 puntos escultóricos con centro continuo y puntas estilizadas hacia arriba (como la referencia)
        pts_m = [
            ((side * 0.001, 0.000, 0.005), 0.72),
            ((side * 0.024, 0.004, 0.009), 1.12),
            ((side * 0.056, 0.018, -0.005), 0.84),
            ((side * 0.082, 0.036, -0.003), 0.44),
            ((side * 0.090, 0.044, 0.014), 0.14),
        ]
        sp_m.bezier_points.add(len(pts_m) - 1)
        for idx, (pt, rad) in enumerate(pts_m):
            bp = sp_m.bezier_points[idx]
            bp.co = pt
            bp.radius = rad
            bp.handle_left_type = "AUTO"
            bp.handle_right_type = "AUTO"

        obj_m = bpy.data.objects.new(f"Socio_Bigote_{tag}", c_m)
        bpy.context.collection.objects.link(obj_m)
        obj_m.data.materials.append(mats["bigote"])
        obj_m.parent = piv
        bigote_pivots[tag] = piv

    return {
        "root": root,
        "cabeza": cabeza,
        "sombrero_pivot": hat_pivot,
        "gafas_pivot": gafas_pivot,
        "bigote_izq": bigote_pivots["Izq"],
        "bigote_der": bigote_pivots["Der"],
    }


def construir_cuerpo_sastre_placeholder(
    mats: dict[str, bpy.types.Material],
    *,
    ubicacion: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rotacion_z_deg: float = 0.0,
    solo_busto: bool = False,
) -> bpy.types.Object:
    """Construye un maniquí sastre 3D Cómic Noir (hombros, solapas, camisa hueso, corbata vino) mientras llega socio_base.fbx."""
    body_root = bpy.data.objects.new("ElSocio_Cuerpo_Sastre", None)
    bpy.context.collection.objects.link(body_root)
    body_root.location = ubicacion
    body_root.rotation_euler = (0.0, 0.0, math.radians(rotacion_z_deg))

    # Torso entallado en V (hombros anchos, cintura sastre)
    bm_t = bmesh.new()
    bmesh.ops.create_cone(
        bm_t, cap_ends=True, cap_tris=False, segments=32,
        radius1=0.165, radius2=0.228, depth=0.52,
        matrix=Matrix.Translation((0.0, 0.01, 1.13)) @ Matrix.Diagonal((1.06, 0.54, 1.0, 1.0)),
    )
    # Cadera / falda del saco
    bmesh.ops.create_cone(
        bm_t, cap_ends=True, cap_tris=False, segments=32,
        radius1=0.195, radius2=0.165, depth=0.22,
        matrix=Matrix.Translation((0.0, 0.01, 0.77)) @ Matrix.Diagonal((1.04, 0.56, 1.0, 1.0)),
    )
    # Hombros redondeados
    for sx in (-0.215, 0.215):
        bmesh.ops.create_uvsphere(
            bm_t, u_segments=20, v_segments=14, radius=0.074,
            matrix=Matrix.Translation((sx, 0.01, 1.33)) @ Matrix.Diagonal((1.05, 0.92, 0.90, 1.0)),
        )
    saco = _mesh_desde_bm("Socio_Saco_Sastre", bm_t, mats["traje"])
    saco.parent = body_root
    agregar_contorno_tinta(saco, mats["tinta"], grosor=0.0034)

    # Pechera camisa hueso `#F4F2EC` + cuello inglés abierto en V
    bm_sh = bmesh.new()
    bmesh.ops.create_cone(
        bm_sh, cap_ends=True, cap_tris=False, segments=28,
        radius1=0.078, radius2=0.068, depth=0.085,
        matrix=Matrix.Translation((0.0, 0.002, 1.405)),
    )
    bmesh.ops.create_cube(
        bm_sh, size=1.0,
        matrix=Matrix.Translation((0.0, -0.095, 1.24))
        @ Matrix.Rotation(math.radians(-8.0), 4, "X")
        @ Matrix.Diagonal((0.12, 0.032, 0.28, 1.0)),
    )
    camisa = _mesh_desde_bm("Socio_Camisa_Hueso", bm_sh, mats["camisa"])
    camisa.parent = body_root
    agregar_contorno_tinta(camisa, mats["tinta"], grosor=0.0018)

    # Solapas del traje enmarcando la camisa en V
    bm_lap = bmesh.new()
    for side in (-1, 1):
        bmesh.ops.create_cube(
            bm_lap, size=1.0,
            matrix=Matrix.Translation((side * 0.064, -0.114, 1.245))
            @ Matrix.Rotation(side * math.radians(17.0), 4, "Y")
            @ Matrix.Rotation(math.radians(-9.0), 4, "X")
            @ Matrix.Diagonal((0.056, 0.018, 0.29, 1.0)),
        )
    solapas = _mesh_desde_bm("Socio_Solapas", bm_lap, mats["traje"])
    solapas.parent = body_root
    agregar_contorno_tinta(solapas, mats["tinta"], grosor=0.0020)

    # Corbata rojo vino `#9E1B24` (nudo + pala estilizada)
    bm_tie = bmesh.new()
    bmesh.ops.create_cone(
        bm_tie, cap_ends=True, cap_tris=False, segments=12,
        radius1=0.016, radius2=0.025, depth=0.038,
        matrix=Matrix.Translation((0.0, -0.106, 1.362)) @ Matrix.Diagonal((1.0, 0.72, 1.0, 1.0)),
    )
    bmesh.ops.create_cone(
        bm_tie, cap_ends=True, cap_tris=False, segments=4,
        radius1=0.030, radius2=0.015, depth=0.25,
        matrix=Matrix.Translation((0.0, -0.115, 1.225))
        @ Matrix.Rotation(math.radians(-7.0), 4, "X")
        @ Matrix.Rotation(math.radians(45.0), 4, "Z")
        @ Matrix.Diagonal((1.0, 0.38, 1.0, 1.0)),
    )
    corbata = _mesh_desde_bm("Socio_Corbata_Vino", bm_tie, mats["corbata"])
    corbata.parent = body_root
    agregar_contorno_tinta(corbata, mats["tinta"], grosor=0.0018)

    # Pañuelo de bolsillo blanco `#F4F2EC` en el pecho izquierdo
    bm_pk = bmesh.new()
    bmesh.ops.create_cube(
        bm_pk, size=1.0,
        matrix=Matrix.Translation((0.115, -0.118, 1.245))
        @ Matrix.Rotation(math.radians(-10.0), 4, "Z")
        @ Matrix.Diagonal((0.044, 0.010, 0.022, 1.0)),
    )
    panuelo = _mesh_desde_bm("Socio_Panuelo_Hueso", bm_pk, mats["camisa"], smooth=False)
    panuelo.parent = body_root

    # Brazos sastre con puños blancos + guantes de cuero negro
    bm_arms = bmesh.new()
    bm_gloves = bmesh.new()
    for side in (-1, 1):
        bmesh.ops.create_cone(
            bm_arms, cap_ends=True, cap_tris=False, segments=20,
            radius1=0.048, radius2=0.060, depth=0.54,
            matrix=Matrix.Translation((side * 0.236, 0.008, 1.02))
            @ Matrix.Rotation(side * math.radians(4.5), 4, "Y"),
        )
        if not solo_busto:
            bmesh.ops.create_uvsphere(
                bm_gloves, u_segments=16, v_segments=12, radius=0.040,
                matrix=Matrix.Translation((side * 0.258, -0.01, 0.72)) @ Matrix.Diagonal((0.85, 0.75, 1.35, 1.0)),
            )
    brazos = _mesh_desde_bm("Socio_Brazos_Sastre", bm_arms, mats["traje"])
    brazos.parent = body_root
    agregar_contorno_tinta(brazos, mats["tinta"], grosor=0.0030)

    if not solo_busto:
        guantes = _mesh_desde_bm("Socio_Guantes_Placeholder", bm_gloves, mats["guantes"])
        guantes.parent = body_root
        agregar_contorno_tinta(guantes, mats["tinta"], grosor=0.0022)

        # Pantalón sastre entallado
        bm_legs = bmesh.new()
        for side in (-1, 1):
            bmesh.ops.create_cone(
                bm_legs, cap_ends=True, cap_tris=False, segments=20,
                radius1=0.056, radius2=0.078, depth=0.72,
                matrix=Matrix.Translation((side * 0.095, 0.01, 0.36)),
            )
        piernas = _mesh_desde_bm("Socio_Piernas_Sastre", bm_legs, mats["traje"])
        piernas.parent = body_root
        agregar_contorno_tinta(piernas, mats["tinta"], grosor=0.0030)

    return body_root


# ============================================================================
# 3. LIP-SYNC AUTOMÁTICO DEL BIGOTE 3D AL VOLUMEN DEL AUDIO `.WAV`
# ============================================================================

def _extraer_envolvente_rms(wav_path: Path, fps: int = 24) -> list[float]:
    """Calcula envolvente RMS normalizada (0..1) con suavizado exacto de 2 frames y compuerta limpia en silencios."""
    with wave.open(str(wav_path), "rb") as wf:
        n_ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate() or 24000
        raw = wf.readframes(wf.getnframes())

    if sw != 2 or not raw:
        return []

    total_samples = len(raw) // (2 * n_ch)
    samples = struct.unpack(f"<{len(raw) // 2}h", raw)
    step = max(1, int(sr / float(fps)))
    n_frames = max(1, total_samples // step)

    rms_raw: list[float] = []
    for f_idx in range(n_frames):
        s0 = f_idx * step * n_ch
        s1 = min(len(samples), (f_idx + 1) * step * n_ch)
        chunk = samples[s0:s1:n_ch]
        if not chunk:
            rms_raw.append(0.0)
            continue
        acc = sum(x * x for x in chunk) / float(len(chunk))
        rms_raw.append(math.sqrt(acc) / 32768.0)

    pico = max(rms_raw) or 1.0
    norm_vals = [0.0 if (v / pico) * 1.42 < 0.075 else min(1.0, (v / pico) * 1.42) for v in rms_raw]

    # Suavizado exacto de 2 frames (media móvil) con retorno exacto a 0.0 en silencios
    suavizados: list[float] = []
    for i, cur in enumerate(norm_vals):
        prev = norm_vals[i - 1] if i > 0 else 0.0
        val = (cur + prev) * 0.5
        if cur == 0.0 and prev == 0.0:
            val = 0.0
        suavizados.append(val)
    return suavizados


def _insertar_keyframe_bigote(
    big_l: bpy.types.Object,
    big_r: bpy.types.Object,
    hat: bpy.types.Object,
    frame: int,
    suave: float,
    *,
    amplitud_deg: float = 22.0,
    fase_idx: int = 0,
) -> None:
    """Aplica pose expresiva (+55% amplitud: tilt en X, aleteo de puntas en Y/Z y escala vertical) o reposo exacto."""
    if suave <= 0.001:
        big_l.rotation_euler = (0.0, 0.0, 0.0)
        big_r.rotation_euler = (0.0, 0.0, 0.0)
        big_l.scale = (1.0, 1.0, 1.0)
        big_r.scale = (1.0, 1.0, 1.0)
        hat.location.z = 0.088
    else:
        rot_y = math.radians(suave * amplitud_deg)
        rot_x = math.radians(suave * 12.5)
        aleteo = math.radians(suave * 4.2 * math.sin(fase_idx * 1.85))
        sz = 1.0 + suave * 0.24
        sx = 1.0 + suave * 0.08
        big_l.rotation_euler = (rot_x, -rot_y, -aleteo)
        big_r.rotation_euler = (rot_x, rot_y, aleteo)
        big_l.scale = (sx, 1.0, sz)
        big_r.scale = (sx, 1.0, sz)
        hat.location.z = 0.088 + suave * 0.0055

    for ob in (big_l, big_r):
        ob.keyframe_insert(data_path="rotation_euler", frame=frame)
        ob.keyframe_insert(data_path="scale", frame=frame)
    hat.keyframe_insert(data_path="location", index=2, frame=frame)


def aplicar_lipsync_segmentos(
    piezas_cabeza: dict[str, bpy.types.Object],
    segmentos: list[tuple[str | Path, int]],
    *,
    fps: int = 24,
    amplitud_deg: float = 22.0,
) -> int:
    """Anima el bigote plateado 3D en múltiples intervenciones habladas con reposo exacto en silencios y turnos ajenos."""
    big_l = piezas_cabeza["bigote_izq"]
    big_r = piezas_cabeza["bigote_der"]
    hat = piezas_cabeza["sombrero_pivot"]

    # Anclar reposo exacto en el frame 1
    _insertar_keyframe_bigote(big_l, big_r, hat, 1, 0.0, amplitud_deg=amplitud_deg)

    total_frames = 0
    for wav_path, frame_inicio in segmentos:
        p = Path(wav_path)
        if not p.is_file():
            continue
        env = _extraer_envolvente_rms(p, fps=fps)
        if not env:
            continue
        # Reposo exacto 2 frames antes de empezar a hablar
        if frame_inicio > 2:
            _insertar_keyframe_bigote(big_l, big_r, hat, frame_inicio - 2, 0.0, amplitud_deg=amplitud_deg)
        for idx, suave in enumerate(env):
            fr = frame_inicio + idx
            _insertar_keyframe_bigote(big_l, big_r, hat, fr, suave, amplitud_deg=amplitud_deg, fase_idx=idx)
        # Retorno suave y exacto a reposo al terminar el segmento
        fr_fin = frame_inicio + len(env)
        _insertar_keyframe_bigote(big_l, big_r, hat, fr_fin + 1, 0.0, amplitud_deg=amplitud_deg)
        total_frames += len(env)

    return total_frames


def aplicar_lipsync_audio(
    piezas_cabeza: dict[str, bpy.types.Object],
    wav_path: str | Path,
    *,
    fps: int = 24,
    frame_inicio: int = 1,
    amplitud_deg: float = 22.0,
) -> int:
    """Lee la envolvente RMS por frame de un `.wav` y anima el bigote plateado 3D (+55% expresivo, suavizado 2f)."""
    return aplicar_lipsync_segmentos(
        piezas_cabeza,
        [(wav_path, frame_inicio)],
        fps=fps,
        amplitud_deg=amplitud_deg,
    )


# ============================================================================
# 4. ACOPLADOR AUTOMÁTICO DE MIXAMO (RIG + HEAD SWAP + SASTRERÍA NÍTIDA + NLA)
# ============================================================================

def _buscar_hueso(armature: bpy.types.Object, *candidatos: str) -> str | None:
    nombres = [b.name for b in armature.data.bones]
    for cand in candidatos:
        if cand in nombres:
            return cand
    for cand in candidatos:
        suf = cand.split(":")[-1].lower()
        for nm in nombres:
            if nm.lower().endswith(suf) and "top" not in nm.lower() and "end" not in nm.lower():
                return nm
    return None


def _buscar_hueso_cabeza(armature: bpy.types.Object) -> str:
    hb = _buscar_hueso(armature, "mixamorig:Head", "mixamorig1:Head", "Head", "head")
    if not hb:
        nombres = [b.name for b in armature.data.bones]
        raise RuntimeError(f"No se encontró el hueso Head en el rig Mixamo ({nombres[:12]})")
    return hb


def _vincular_a_hueso(obj: bpy.types.Object, armature: bpy.types.Object, bone_name: str) -> None:
    """Vincula un objeto en espacio mundo (escala 1:1 en metros) al hueso Mixamo en Rest Pose mediante CHILD_OF exacto."""
    bpy.context.view_layer.update()
    pb = armature.pose.bones[bone_name]
    bone_world = armature.matrix_world @ pb.matrix
    loc_b, rot_b, _ = bone_world.decompose()
    bone_noscale = Matrix.Translation(loc_b) @ rot_b.to_matrix().to_4x4()
    con = obj.constraints.new(type="CHILD_OF")
    con.target = armature
    con.subtarget = bone_name
    con.use_scale_x = False
    con.use_scale_y = False
    con.use_scale_z = False
    con.inverse_matrix = bone_noscale.inverted()


def _ocultar_cabeza_base_mixamo(
    mallas: list[bpy.types.Object],
    armature: bpy.types.Object,
    head_bone: str,
) -> dict[str, Any]:
    """Oculta únicamente los vértices de la cabeza negra base sin tocar cuello/hombros y devuelve su centro 3D."""
    claves_ocultar = ("head", "hair", "eye", "lash", "brow", "teeth", "tongue", "beard", "hat", "cap", "glasses")
    huesos_cabeza = {head_bone, f"{head_bone}Top_End", "mixamorig:HeadTop_End", "HeadTop_End"}

    bpy.context.view_layer.update()
    pb_head = armature.pose.bones[head_bone]
    head_base_w = armature.matrix_world @ pb_head.head
    head_top_w = armature.matrix_world @ pb_head.tail
    z_corte_min = head_base_w.z - 0.026
    z_centro_min = head_base_w.z - 0.010

    pts_centro: list[Vector] = []
    verts_enmascarados = 0

    for obj in mallas:
        low = obj.name.lower()
        if any(k in low for k in claves_ocultar) and "body" not in low and "suit" not in low and "shirt" not in low and "base" not in low:
            obj.hide_viewport = True
            obj.hide_render = True
            continue

        vgs = [vg for vg in obj.vertex_groups if vg.name in huesos_cabeza]
        if vgs:
            vg_mask = obj.vertex_groups.new(name="ElSocio_MaskHead")
            idxs_cabeza: list[int] = []
            mw = obj.matrix_world
            for v in obj.data.vertices:
                w_head = 0.0
                for g in v.groups:
                    vg_name = obj.vertex_groups[g.group].name
                    if vg_name in huesos_cabeza:
                        w_head += g.weight
                vw = mw @ v.co
                if w_head >= 0.25 and vw.z >= z_corte_min:
                    idxs_cabeza.append(v.index)
                if w_head >= 0.40 and vw.z >= z_centro_min:
                    pts_centro.append(vw)
            if idxs_cabeza:
                verts_enmascarados += len(idxs_cabeza)
                vg_mask.add(idxs_cabeza, 1.0, "REPLACE")
                mod_m = obj.modifiers.new(name="Ocultar_Cabeza_Base", type="MASK")
                mod_m.vertex_group = vg_mask.name
                mod_m.invert_vertex_group = True

    if pts_centro:
        cx = sum(p.x for p in pts_centro) / len(pts_centro)
        cy = sum(p.y for p in pts_centro) / len(pts_centro)
        z_min = min(p.z for p in pts_centro)
        z_max = max(p.z for p in pts_centro)
        centro = Vector((cx, cy, (z_min + z_max) * 0.5))
        altura_cab = max(0.16, z_max - z_min)
    else:
        centro = (head_base_w + head_top_w) * 0.5
        altura_cab = 0.23

    return {
        "centro_world": centro,
        "altura_m": altura_cab,
        "verts_enmascarados": verts_enmascarados,
    }


def _aplicar_shader_comic_a_mixamo(
    mallas: list[bpy.types.Object],
    mats: dict[str, bpy.types.Material],
    *,
    usar_sastreria_limpia: bool = True,
) -> None:
    """Aplica el Shader Cómic Noir al cuerpo Mixamo eliminando bordes dentados de camisa/corbata en la malla triangular."""
    for obj in mallas:
        if obj.hide_render:
            continue
        if not obj.data.materials:
            obj.data.materials.append(mats["traje"])
        else:
            for idx, m_old in enumerate(obj.data.materials):
                nm = (m_old.name if m_old else "").lower()
                if any(k in nm for k in ("glove", "guante", "hand")):
                    obj.data.materials[idx] = mats["guantes"]
                elif not usar_sastreria_limpia and any(k in nm for k in ("tie", "corbata")):
                    obj.data.materials[idx] = mats["corbata"]
                elif not usar_sastreria_limpia and any(k in nm for k in ("shirt", "camisa", "collar", "cuff", "pocket")):
                    obj.data.materials[idx] = mats["camisa"]
                else:
                    # Todo el torso/saco/pantalón en negro carbón uniforme: 0 bordes de sierra triangulares
                    obj.data.materials[idx] = mats["traje"]
        agregar_contorno_tinta(obj, mats["tinta"], grosor=0.0028)


def _acoplar_sastreria_limpia_mixamo(
    world_root: bpy.types.Object,
    armature: bpy.types.Object,
    mallas: list[bpy.types.Object],
    mats: dict[str, bpy.types.Material],
) -> dict[str, bpy.types.Object]:
    """Acopla geometría limpia y nítida (camisa en V, solapas, corbata vino #9E1B24, pañuelo, cuello y puños)
    vinculada por huesos al rig Mixamo en escala real 1:1 para erradicar 100% los dientes de sierra."""
    bpy.context.view_layer.update()
    inv_root = world_root.matrix_world.inverted()

    # Muestrear superficie frontal real del pecho en espacio local 1:1 (metros, +Z arriba, -Y frente) de world_root
    body = mallas[0]
    mw_body = body.matrix_world
    pts_local = [inv_root @ (mw_body @ v.co) for v in body.data.vertices]

    def _front_y(x_min: float, x_max: float, z_min: float, z_max: float, default_y: float = -0.118) -> float:
        cand = [p.y for p in pts_local if x_min <= p.x <= x_max and z_min <= p.z <= z_max and p.y < 0.0]
        if not cand:
            return default_y
        cand.sort()
        return cand[max(0, int(len(cand) * 0.01))]

    def _neck_radius(z_neck: float) -> tuple[float, float, float]:
        cand = [p for p in pts_local if abs(p.z - z_neck) < 0.025 and abs(p.x) < 0.10]
        if not cand:
            return 0.062, 0.064, 0.0
        rx = (max(p.x for p in cand) - min(p.x for p in cand)) * 0.5
        ry = (max(p.y for p in cand) - min(p.y for p in cand)) * 0.5
        cy = (max(p.y for p in cand) + min(p.y for p in cand)) * 0.5
        return max(0.052, rx), max(0.052, ry), cy

    y_neck_front = _front_y(-0.055, 0.055, 1.52, 1.60, -0.095)
    y_top = _front_y(-0.045, 0.045, 1.47, 1.54, -0.105)
    y_top_col = min(y_top, y_neck_front)
    y_upper = _front_y(-0.045, 0.045, 1.41, 1.47, -0.132)
    y_mid = _front_y(-0.045, 0.045, 1.32, 1.41, -0.142)
    y_low = _front_y(-0.040, 0.040, 1.25, 1.32, -0.138)
    y_bot = _front_y(-0.035, 0.035, 1.18, 1.25, -0.132)
    y_pock = _front_y(0.075, 0.135, 1.34, 1.40, y_mid + 0.010)

    creados: dict[str, bpy.types.Object] = {}
    spine2_bone = _buscar_hueso(armature, "mixamorig:Spine2", "Spine2", "mixamorig:Spine1", "Spine1")
    neck_bone = _buscar_hueso(armature, "mixamorig:Neck", "Neck")
    l_fore = _buscar_hueso(armature, "mixamorig:LeftForeArm", "LeftForeArm")
    r_fore = _buscar_hueso(armature, "mixamorig:RightForeArm", "RightForeArm")

    # 1) Pechera de camisa hueso en V + solapas nítidas + corbata vino + pañuelo -> vinculados a Spine2
    pecho_root = bpy.data.objects.new("Socio_Pecho_Sastre_Root", None)
    bpy.context.collection.objects.link(pecho_root)
    pecho_root.matrix_world = world_root.matrix_world.copy()

    bm_sh = bmesh.new()
    z_rows = [1.205, 1.285, 1.370, 1.455, 1.540]
    w_rows = [0.008, 0.028, 0.048, 0.065, 0.072]
    y_rows = [
        y_bot - 0.010,
        y_low - 0.011,
        y_mid - 0.012,
        y_upper - 0.012,
        y_top_col - 0.012,
    ]
    # Fila superior extra (+28mm hasta z=1.568) para solapar 12mm dentro del cuello Neck -> CERO franja negra
    z_rows_sh = z_rows + [1.568]
    w_rows_sh = w_rows + [0.068]
    y_rows_sh = y_rows + [y_top_col - 0.013]

    rings_front = []
    rings_back = []
    for zr, wr, yr in zip(z_rows_sh, w_rows_sh, y_rows_sh):
        rf = [bm_sh.verts.new((-wr, yr + 0.008 * (wr / 0.072), zr)),
              bm_sh.verts.new((0.0, yr - 0.002, zr)),
              bm_sh.verts.new((wr, yr + 0.008 * (wr / 0.072), zr))]
        rb = [bm_sh.verts.new((-wr, yr + 0.032, zr)),
              bm_sh.verts.new((0.0, yr + 0.026, zr)),
              bm_sh.verts.new((wr, yr + 0.032, zr))]
        rings_front.append(rf)
        rings_back.append(rb)
    for i in range(len(z_rows_sh) - 1):
        for j in range(2):
            bm_sh.faces.new((rings_front[i][j], rings_front[i][j + 1], rings_front[i + 1][j + 1], rings_front[i + 1][j]))
            bm_sh.faces.new((rings_back[i][j + 1], rings_back[i][j], rings_back[i + 1][j], rings_back[i + 1][j + 1]))
        bm_sh.faces.new((rings_back[i][0], rings_front[i][0], rings_front[i + 1][0], rings_back[i + 1][0]))
        bm_sh.faces.new((rings_front[i][2], rings_back[i][2], rings_back[i + 1][2], rings_front[i + 1][2]))
    bmesh.ops.recalc_face_normals(bm_sh, faces=list(bm_sh.faces))
    camisa_v = _mesh_desde_bm("Socio_Camisa_V_Limpia", bm_sh, mats["camisa"])
    camisa_v.parent = pecho_root

    # Solapas sastre limpias enmarcando la V blanca (punta afilada abajo, cortes rectos de novela gráfica, cero sierra!)
    bm_lap = bmesh.new()
    lap_w_extra = [0.010, 0.026, 0.036, 0.042, 0.044]
    for side in (-1, 1):
        lap_rings = []
        for zr, wr, yr, lw in zip(z_rows, w_rows, y_rows, lap_w_extra):
            inner_x = side * (wr - 0.003)
            outer_x = side * (wr + lw)
            yf = yr - 0.003 + 0.008 * (wr / 0.072)
            yb = yf + 0.022
            v0 = bm_lap.verts.new((inner_x, yf, zr))
            v1 = bm_lap.verts.new((outer_x, yf + 0.012, zr))
            v2 = bm_lap.verts.new((outer_x, yb + 0.014, zr))
            v3 = bm_lap.verts.new((inner_x, yb, zr))
            lap_rings.append((v0, v1, v2, v3))
        for i in range(len(lap_rings) - 1):
            a, b = lap_rings[i], lap_rings[i + 1]
            for k in range(4):
                kn = (k + 1) % 4
                bm_lap.faces.new((a[k], a[kn], b[kn], b[k]))
        bm_lap.faces.new((lap_rings[0][3], lap_rings[0][2], lap_rings[0][1], lap_rings[0][0]))
        bm_lap.faces.new((lap_rings[-1][0], lap_rings[-1][1], lap_rings[-1][2], lap_rings[-1][3]))
    bmesh.ops.recalc_face_normals(bm_lap, faces=list(bm_lap.faces))
    solapas = _mesh_desde_bm("Socio_Solapas_Limpias", bm_lap, mats["traje"])
    solapas.parent = pecho_root
    agregar_contorno_tinta(solapas, mats["tinta"], grosor=0.0018)

    # Corbata rojo vino (#9E1B24) nacida pegada al cuello blanco sin hueco superior
    bm_tie = bmesh.new()
    bmesh.ops.create_cone(
        bm_tie, cap_ends=True, cap_tris=False, segments=16,
        radius1=0.015, radius2=0.024, depth=0.042,
        matrix=Matrix.Translation((0.0, y_top_col - 0.020, 1.532)) @ Matrix.Diagonal((1.0, 0.58, 1.0, 1.0)),
    )
    t_z = [1.215, 1.258, 1.360, 1.448, 1.522]
    t_w = [0.002, 0.024, 0.020, 0.015, 0.013]
    t_y = [
        y_bot - 0.018,
        y_low - 0.019,
        y_mid - 0.020,
        y_upper - 0.020,
        y_top_col - 0.020,
    ]
    t_rings = []
    for zt, wt, yt in zip(t_z, t_w, t_y):
        t_rings.append((
            bm_tie.verts.new((-wt, yt, zt)),
            bm_tie.verts.new((wt, yt, zt)),
            bm_tie.verts.new((wt * 0.85, yt + 0.009, zt)),
            bm_tie.verts.new((-wt * 0.85, yt + 0.009, zt)),
        ))
    for i in range(len(t_rings) - 1):
        a, b = t_rings[i], t_rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm_tie.faces.new((a[k], a[kn], b[kn], b[k]))
    bm_tie.faces.new((t_rings[0][3], t_rings[0][2], t_rings[0][1], t_rings[0][0]))
    bm_tie.faces.new((t_rings[-1][0], t_rings[-1][1], t_rings[-1][2], t_rings[-1][3]))
    bmesh.ops.recalc_face_normals(bm_tie, faces=list(bm_tie.faces))
    corbata = _mesh_desde_bm("Socio_Corbata_Limpia", bm_tie, mats["corbata"])
    corbata.parent = pecho_root
    agregar_contorno_tinta(corbata, mats["tinta"], grosor=0.0014)

    # Pañuelo de bolsillo blanco doblado nítido sobre el pecho izquierdo (+X)
    bm_pk = bmesh.new()
    bmesh.ops.create_cube(
        bm_pk, size=1.0,
        matrix=Matrix.Translation((0.102, y_pock - 0.010, 1.372))
        @ Matrix.Rotation(math.radians(-14.0), 4, "Z")
        @ Matrix.Rotation(math.radians(-8.0), 4, "Y")
        @ Matrix.Diagonal((0.052, 0.008, 0.016, 1.0)),
    )
    panuelo = _mesh_desde_bm("Socio_Panuelo_Limpio", bm_pk, mats["camisa"], smooth=False)
    panuelo.parent = pecho_root
    agregar_contorno_tinta(panuelo, mats["tinta"], grosor=0.0012)

    if spine2_bone:
        _vincular_a_hueso(pecho_root, armature, spine2_bone)
    creados["pecho_root"] = pecho_root

    # 2) Collarín blanco de camisa sellado 360° con solapamiento 12mm sobre Spine2 (0 huecos negros al girar ±20°)
    if neck_bone:
        pb_neck = armature.pose.bones[neck_bone]
        neck_loc_local = (inv_root @ (armature.matrix_world @ ((pb_neck.head + pb_neck.tail) * 0.5)))
        rx_n, ry_n, cy_n = _neck_radius(neck_loc_local.z)
        r_bot = max(0.074, min(0.086, rx_n + 0.008))
        r_top = max(0.066, min(0.078, rx_n + 0.002))
        # Asegurar que la cara frontal del collarín quede 10 mm por delante del cuello base para 0 poke-through
        y_col_front_req = min(y_neck_front, y_top) - 0.011
        y_col_center = min(cy_n - 0.008, y_col_front_req + max(r_bot, ry_n + 0.010))
        scale_y_col = max(0.96, (y_col_center - y_col_front_req) / max(0.01, r_bot))
        z_col_center = min(1.556, neck_loc_local.z - 0.018)

        cuello_root = bpy.data.objects.new("Socio_Cuello_Camisa_Root", None)
        bpy.context.collection.objects.link(cuello_root)
        cuello_root.matrix_world = world_root.matrix_world.copy()

        bm_col = bmesh.new()
        bmesh.ops.create_cone(
            bm_col, cap_ends=True, cap_tris=False, segments=36,
            radius1=r_bot, radius2=r_top, depth=0.046,
            matrix=Matrix.Translation((0.0, y_col_center, z_col_center))
            @ Matrix.Diagonal((1.0, scale_y_col, 1.0, 1.0)),
        )
        cuello_cam = _mesh_desde_bm("Socio_Cuello_Camisa_Limpio", bm_col, mats["camisa"])
        mod_bc = cuello_cam.modifiers.new("Bevel", "BEVEL")
        mod_bc.width = 0.0035
        mod_bc.segments = 2
        cuello_cam.parent = cuello_root
        agregar_contorno_tinta(cuello_cam, mats["tinta"], grosor=0.0014)

        _vincular_a_hueso(cuello_root, armature, neck_bone)
        creados["cuello_root"] = cuello_root

    # 3) Puños blancos sastre estilizados asomando 2 cm entre manga y guante -> vinculados a ForeArm
    pts_world = [mw_body @ v.co for v in body.data.vertices]
    for tag, fb_name in (("Izq", l_fore), ("Der", r_fore)):
        if not fb_name:
            continue
        pb_f = armature.pose.bones[fb_name]
        w_head = armature.matrix_world @ pb_f.head
        w_tail = armature.matrix_world @ pb_f.tail
        eje = (w_tail - w_head).normalized()
        cuff_pos = w_tail - eje * 0.012
        rot_q = Vector((0.0, 0.0, 1.0)).rotation_difference(eje)

        # Medir el radio radial real en la muñeca para un puño entallado (no abultado)
        radios_w: list[float] = []
        for pw in pts_world:
            dv = pw - cuff_pos
            proj = dv.dot(eje)
            if abs(proj) <= 0.016:
                rad = (dv - eje * proj).length
                if rad <= 0.085:
                    radios_w.append(rad)
        radios_w.sort()
        r_med = radios_w[int(len(radios_w) * 0.78)] if radios_w else 0.040
        r_cuff = max(0.039, min(0.047, r_med + 0.002))

        bm_cf = bmesh.new()
        bmesh.ops.create_cone(
            bm_cf, cap_ends=True, cap_tris=False, segments=28,
            radius1=r_cuff, radius2=r_cuff * 0.90, depth=0.022,
        )
        cuff = _mesh_desde_bm(f"Socio_Puno_{tag}_Limpio", bm_cf, mats["camisa"])
        cuff.location = cuff_pos
        cuff.rotation_euler = rot_q.to_euler()
        agregar_contorno_tinta(cuff, mats["tinta"], grosor=0.0012)
        _vincular_a_hueso(cuff, armature, fb_name)
        creados[f"puno_{tag.lower()}"] = cuff

    return creados


def _cargar_accion_fbx(anim_path: Path, nombre_accion: str) -> bpy.types.Action | None:
    """Importa un clip FBX Mixamo (Without Skin o With Skin), extrae su Action limpia y elimina objetos temporales."""
    objs_pre = set(bpy.data.objects)
    acts_pre = set(bpy.data.actions)
    bpy.ops.import_scene.fbx(filepath=str(anim_path), automatic_bone_orientation=True)
    objs_tmp = [o for o in bpy.data.objects if o not in objs_pre]
    acts_new = [a for a in bpy.data.actions if a not in acts_pre]

    act_sel = None
    if acts_new:
        act_sel = max(acts_new, key=lambda a: (a.frame_range[1] - a.frame_range[0]))
        act_sel.name = nombre_accion
        act_sel.use_fake_user = True

    for tmp_o in objs_tmp:
        bpy.data.objects.remove(tmp_o, do_unlink=True)
    return act_sel


def _normalizar_accion_in_place(act: bpy.types.Action) -> None:
    """Neutraliza la deriva lineal horizontal en `mixamorig:Hips` para convertir clips Mixamo de caminata a In-Place
    sin perder el rebote vertical natural ni el vaivén lateral de la cadera."""
    f_start, f_end = float(act.frame_range[0]), float(act.frame_range[1])
    span = max(1.0, f_end - f_start)
    hips_loc_fcs = [
        fc for fc in act.fcurves
        if fc.data_path.endswith(".location") and "hips" in fc.data_path.lower()
    ]
    if not hips_loc_fcs:
        return
    # En FBX Mixamo, `mixamorig:Hips` suele desplazar adelante en Z (index=2) y lateral en X (index=0),
    # mientras Y (index=1) es la altura vertical. Eliminamos deriva lineal en cualquier eje con avance neto > 0.12.
    for fc in hips_loc_fcs:
        if len(fc.keyframe_points) < 2:
            continue
        v0 = float(fc.evaluate(f_start))
        v1 = float(fc.evaluate(f_end))
        drift = v1 - v0
        if abs(drift) < 0.12 and fc.array_index == 1:
            continue
        if abs(drift) < 0.08:
            continue
        for kp in fc.keyframe_points:
            t = max(0.0, min(1.0, (float(kp.co.x) - f_start) / span))
            delta = drift * t
            kp.co.y -= delta
            kp.handle_left.y -= delta
            kp.handle_right.y -= delta
        fc.update()


def _anclar_pies_al_suelo(world_root: bpy.types.Object, mallas: list[bpy.types.Object], frames_muestra: list[int]) -> float:
    """Mide el vértice más bajo de los zapatos en frames animados y ajusta world_root.location.z para pies exactos en Z=0."""
    scene = bpy.context.scene
    depsgraph = bpy.context.evaluated_depsgraph_get()
    min_z_global = 999.0
    for fr in frames_muestra:
        scene.frame_set(fr)
        depsgraph.update()
        for m in mallas:
            if m.hide_render:
                continue
            eval_obj = m.evaluated_get(depsgraph)
            mesh = eval_obj.to_mesh()
            mw = eval_obj.matrix_world
            if mesh.vertices:
                z_min_f = min((mw @ v.co).z for v in mesh.vertices)
                if z_min_f < min_z_global:
                    min_z_global = z_min_f
            eval_obj.to_mesh_clear()
    if min_z_global < 900.0 and abs(min_z_global) > 0.002:
        world_root.location.z -= min_z_global
        bpy.context.view_layer.update()
        return round(-min_z_global, 4)
    return 0.0


def ensamblar_socio_mixamo(
    base_fbx: str | Path,
    animaciones_fbx: list[tuple[str, str | Path]] | None = None,
    *,
    secuencia_nla: list[dict[str, Any]] | None = None,
    ubicacion: tuple[float, float, float] = (0.44, 1.48, 0.0),
    rotacion_z_deg: float = -15.0,
    blend_frames: int = 7,
    wav_lipsync: str | Path | None = None,
    frame_inicio_lipsync: int = 100,
    segmentos_lipsync: list[tuple[str | Path, int]] | None = None,
    fps: int = 24,
) -> dict[str, Any]:
    """Importa `socio_base.fbx` preservando su eje nativo FBX (+90° X, escala 0.01) bajo `ElSocio_World_Root`,
    oculta solo la cabeza base, acopla cabeza 3D y sastrería nítida a huesos y encadena clips en el NLA Editor."""
    base_p = Path(base_fbx)
    if not base_p.is_file():
        raise FileNotFoundError(f"No existe el modelo base Mixamo: {base_p}")

    mats = libreria_materiales_comic_noir()
    antes = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(base_p), automatic_bone_orientation=True)
    nuevos = [o for o in bpy.data.objects if o not in antes]

    armature = next((o for o in nuevos if o.type == "ARMATURE"), None)
    if armature is None:
        raise RuntimeError(f"El archivo {base_p.name} no contiene ningún Armature Mixamo.")
    mallas = [o for o in nuevos if o.type == "MESH"]

    # Dejar en Rest Pose T-pose limpio ANTES de medir y acoplar cabeza/sastrería
    if armature.animation_data:
        armature.animation_data.action = None
    armature.name = "ElSocio_Mixamo_Rig"

    # Envolver el Armature en un Empty mundo (1:1 en metros) para NO alterar su rotación nativa +90° X ni su escala 0.01
    world_root = bpy.data.objects.new("ElSocio_World_Root", None)
    bpy.context.collection.objects.link(world_root)
    world_root.location = ubicacion
    world_root.rotation_euler = (0.0, 0.0, math.radians(rotacion_z_deg))
    armature.parent = world_root
    bpy.context.view_layer.update()

    head_bone = _buscar_hueso_cabeza(armature)
    head_info = _ocultar_cabeza_base_mixamo(mallas, armature, head_bone)
    _aplicar_shader_comic_a_mixamo(mallas, mats, usar_sastreria_limpia=True)
    sastreria = _acoplar_sastreria_limpia_mixamo(world_root, armature, mallas, mats)

    # Construir cabeza 3D oficial y posicionarla en el centro exacto del cráneo base -> CHILD_OF a mixamorig:Head
    piezas = construir_cabeza_socio_3d(mats, con_tinta=True)
    head_root = piezas["root"]
    centro_cab: Vector = head_info["centro_world"]
    head_root.location = (centro_cab.x, centro_cab.y, centro_cab.z - 0.010)
    head_root.rotation_euler = (0.0, 0.0, math.radians(rotacion_z_deg))
    escala_cab = max(0.92, min(1.06, head_info["altura_m"] / 0.232))
    head_root.scale = (escala_cab, escala_cab, escala_cab)
    _vincular_a_hueso(head_root, armature, head_bone)

    # Encadenar clips en el NLA Editor
    strips_info: list[dict[str, Any]] = []
    armature.animation_data_create()
    armature.animation_data.action = None

    if secuencia_nla:
        tracks: dict[int, Any] = {}
        for idx_s, item in enumerate(secuencia_nla):
            ap = Path(item["archivo"])
            if not ap.is_file():
                continue
            etiqueta = str(item.get("clip") or ap.stem)
            act = _cargar_accion_fbx(ap, f"Act_{idx_s}_{etiqueta}")
            if not act:
                continue
            if item.get("in_place"):
                _normalizar_accion_in_place(act)
            tr_idx = int(item.get("track", 0))
            if tr_idx not in tracks:
                tr = armature.animation_data.nla_tracks.new()
                tr.name = f"ElSocio_NLA_{tr_idx}"
                tracks[tr_idx] = tr
            f_start, f_end = act.frame_range
            dur_act = max(1, int(round(f_end - f_start)))
            inicio = int(item.get("inicio", 1))
            fin_req = int(item.get("fin", inicio + dur_act))
            strip_scale = max(0.5, float(item.get("scale", 1.0)))
            dur_efectiva = max(1.0, dur_act * strip_scale)
            strip = tracks[tr_idx].strips.new(name=etiqueta, start=inicio, action=act)
            strip.action_frame_start = f_start
            strip.scale = strip_scale
            if (fin_req - inicio) > dur_efectiva:
                strip.action_frame_end = f_end
                strip.repeat = max(1.0, (fin_req - inicio) / dur_efectiva)
            else:
                strip.action_frame_end = min(f_end, f_start + max(1.0, (fin_req - inicio) / strip_scale))
            strip.blend_type = "REPLACE"
            strip.blend_in = float(item.get("blend_in", blend_frames))
            strip.blend_out = float(item.get("blend_out", blend_frames))
            strip.extrapolation = str(item.get("extrapolation", "HOLD" if tr_idx == 0 else "NOTHING"))
            strips_info.append({
                "clip": etiqueta,
                "archivo": ap.name,
                "track": tr_idx,
                "inicio_f": inicio,
                "fin_f": int(round(strip.frame_end)),
                "blend_in": strip.blend_in,
                "blend_out": strip.blend_out,
                "in_place": bool(item.get("in_place", False)),
            })
    elif animaciones_fbx:
        track = armature.animation_data.nla_tracks.new()
        track.name = "ElSocio_Actuacion"
        cursor_frame = 1
        for idx_s, (etiqueta, anim_path) in enumerate(animaciones_fbx):
            ap = Path(anim_path)
            if not ap.is_file():
                continue
            act = _cargar_accion_fbx(ap, f"Act_{idx_s}_{etiqueta}")
            if not act:
                continue
            f_start, f_end = act.frame_range
            dur_f = max(1, int(round(f_end - f_start)))
            strip = track.strips.new(name=etiqueta, start=cursor_frame, action=act)
            strip.blend_in = min(blend_frames, dur_f // 3)
            strip.blend_out = min(blend_frames, dur_f // 3)
            strip.extrapolation = "HOLD_FORWARD"
            strips_info.append({
                "clip": etiqueta,
                "archivo": ap.name,
                "inicio_f": cursor_frame,
                "fin_f": cursor_frame + dur_f,
            })
            cursor_frame += max(1, dur_f - blend_frames)

    # Verificar y anclar plantas de los zapatos exactamente en Z=0 durante la animación
    ajuste_z = _anclar_pies_al_suelo(world_root, mallas, [1, 30, 115, 160])

    if segmentos_lipsync:
        aplicar_lipsync_segmentos(piezas, segmentos_lipsync, fps=fps)
    elif wav_lipsync and Path(wav_lipsync).is_file():
        aplicar_lipsync_audio(piezas, wav_lipsync, fps=fps, frame_inicio=frame_inicio_lipsync)

    return {
        "world_root": world_root,
        "armature": armature,
        "head_bone": head_bone,
        "head_info": {
            "verts_enmascarados": head_info["verts_enmascarados"],
            "escala_cabeza": round(escala_cab, 3),
        },
        "sastreria_piezas": list(sastreria.keys()),
        "ajuste_suelo_z_m": ajuste_z,
        "piezas_cabeza": piezas,
        "mallas": mallas,
        "strips_nla": strips_info,
    }


# ============================================================================
# 4.5 VASO LOWBALL DE WHISKY ÁMBAR TRANSLÚCIDO (VIDRIO ESPECULAR + OFFSET ANTI-CLIPPING)
# ============================================================================

VASO_OFFSET_ADELANTE_M = 0.025  # 2.5 cm hacia adelante (-Y frente del personaje)
VASO_OFFSET_ABAJO_M = 0.025     # 2.5 cm hacia abajo (-Z respecto al hueso de la mano)


def crear_material_cristal_lowball(nombre: str = "Mat_Vaso_Lowball_Cristal") -> bpy.types.Material:
    """Vidrio especular limpio (BLENDED EEVEE Next) con borde Fresnel nítido contra el saco negro."""
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.96, 0.98, 1.0, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.015
    bsdf.inputs["Alpha"].default_value = 0.10
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = 1.52
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.95
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.01

    # Perfil Fresnel limpio: centro transparente para lucir el whisky ámbar, filo brillante legible sobre #0B0B0D
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.24
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    ramp.color_ramp.elements[0].position = 0.42
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = 0.86
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(lw.outputs["Fresnel"], ramp.inputs["Fac"])

    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.90, 0.94, 1.0, 1.0)
    em.inputs["Strength"].default_value = 1.15

    add_sh = nt.nodes.new("ShaderNodeAddShader")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(ramp.outputs["Color"], mix_sh.inputs["Fac"])
    nt.links.new(bsdf.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], add_sh.inputs[0])
    nt.links.new(em.outputs["Emission"], add_sh.inputs[1])
    nt.links.new(add_sh.outputs["Shader"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    return mat


def crear_material_whisky_ambar(nombre: str = "Mat_Vaso_Lowball_Whisky") -> bpy.types.Material:
    """Whisky ámbar oscuro translúcido (BLENDED, caoba en los bordes y corazón ámbar cálido; cero naranja salmón opaco)."""
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")

    # Gradiente Fresnel: núcleo ámbar bourbon profundo -> borde caoba oscuro (profundidad líquida real bajo AgX)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.42
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs[6].default_value = (0.20, 0.036, 0.0015, 1.0)   # centro ámbar oscuro
    mix_col.inputs[7].default_value = (0.045, 0.007, 0.0004, 1.0)  # borde caoba profundo
    nt.links.new(lw.outputs["Facing"], mix_col.inputs[0])

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(mix_col.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.025
    bsdf.inputs["Alpha"].default_value = 0.66
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = 1.36
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.78
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.015
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (0.26, 0.048, 0.0018, 1.0)
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = 0.065

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    return mat


def crear_material_hielo(nombre: str = "Mat_Vaso_Lowball_Hielo") -> bpy.types.Material:
    """Cubo de hielo translúcido especular con destello frío sutil."""
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.90, 0.96, 1.0, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.045
    bsdf.inputs["Alpha"].default_value = 0.72
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = 1.31
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (0.82, 0.92, 1.0, 1.0)
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = 0.16
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    return mat


def crear_material_cristal_borde(nombre: str = "Mat_Vaso_Lowball_Borde") -> bpy.types.Material:
    """Cristal tallado especular para el labio superior y base pesada del vaso lowball (legible contra saco negro)."""
    mat = bpy.data.materials.new(nombre)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.92, 0.96, 1.0, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.025
    bsdf.inputs["Alpha"].default_value = 0.44
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = 1.52
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (0.88, 0.93, 1.0, 1.0)
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = 0.34
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    return mat


def construir_vaso_lowball_en_mano(
    armature: bpy.types.Object,
    timeline: dict[str, Any],
    *,
    world_root: bpy.types.Object | None = None,
    offset_adelante_m: float = VASO_OFFSET_ADELANTE_M,
    offset_abajo_m: float = VASO_OFFSET_ABAJO_M,
) -> dict[str, Any]:
    """Construye vaso lowball (vidrio especular limpio + whisky ámbar oscuro translúcido + hielo)
    emparentado al hueso de la mano de `Drinking.fbx` con offset `-2.5 cm` adelante (`-Y`) y abajo (`-Z`)
    para evitar cualquier roce o clipping contra el bigote en el pico del sorbo."""
    vaso_cfg = timeline.get("vaso_brindis") or {}
    if not vaso_cfg.get("activo", True):
        return {"activo": False}

    scene = bpy.context.scene
    total_frames = int(timeline.get("total_frames", 800))
    f_ini = int(vaso_cfg.get("frame_inicio", 1))
    f_ref = min(total_frames, int(vaso_cfg.get("frame_ref", f_ini + 24)))

    lh_bone = _buscar_hueso(armature, "mixamorig:LeftHand", "LeftHand")
    rh_bone = _buscar_hueso(armature, "mixamorig:RightHand", "RightHand")
    scene.frame_set(f_ref)
    bpy.context.view_layer.update()
    bone_mano = lh_bone
    if lh_bone and rh_bone:
        z_l = (armature.matrix_world @ armature.pose.bones[lh_bone].head).z
        z_r = (armature.matrix_world @ armature.pose.bones[rh_bone].head).z
        bone_mano = lh_bone if z_l >= z_r else rh_bone
    if not bone_mano:
        return {"activo": False, "motivo": "sin_hueso_mano"}

    pb = armature.pose.bones[bone_mano]
    ml = armature.matrix_world @ pb.matrix
    e_x = (ml.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
    e_y = (ml.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
    e_z = (ml.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()

    g_up = (-e_x) if (-e_x).z >= e_x.z else e_x
    g_fwd = e_z
    g_right = g_fwd.cross(g_up).normalized()
    g_fwd = g_up.cross(g_right).normalized()
    rot_world = Matrix((g_right, g_fwd, g_up)).transposed().to_4x4()

    # Dirección frontal del personaje (-Y local de world_root -> hacia cámara, alejándose del bigote)
    root_ref = world_root or armature.parent
    if root_ref is not None:
        char_fwd = (root_ref.matrix_world.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
    else:
        char_fwd = Vector((0.0, -1.0, 0.0))

    p_wrist = armature.matrix_world @ pb.head
    # Desplazado ~2.5 cm hacia adelante (-Y personaje) y ~2.5 cm hacia abajo (-Z) para 0% clipping en el sorbo
    p_centro = (
        p_wrist
        + e_y * 0.052
        + e_z * 0.022
        + g_up * (0.040 - float(offset_abajo_m))
        + char_fwd * float(offset_adelante_m)
    )

    vaso_root = bpy.data.objects.new("ElSocio_Vaso_Lowball_Root", None)
    bpy.context.collection.objects.link(vaso_root)
    vaso_root.matrix_world = Matrix.Translation(p_centro) @ rot_world

    mat_vidrio = crear_material_cristal_lowball()
    mat_whisky = crear_material_whisky_ambar()
    mat_hielo = crear_material_hielo()
    mat_borde = crear_material_cristal_borde()

    piezas_vaso: list[bpy.types.Object] = []

    # 1) Cuerpo del vaso lowball (paredes cónicas de cristal especular, h=11.4cm)
    bm_g = bmesh.new()
    bmesh.ops.create_cone(
        bm_g, cap_ends=True, cap_tris=False, segments=36,
        radius1=0.037, radius2=0.043, depth=0.114,
    )
    vaso_cristal = _mesh_desde_bm("Vaso_Lowball_Cristal", bm_g, mat_vidrio)
    mod_bv = vaso_cristal.modifiers.new("Bevel", "BEVEL")
    mod_bv.width = 0.0020
    mod_bv.segments = 2
    vaso_cristal.parent = vaso_root
    piezas_vaso.append(vaso_cristal)

    # 2) Base gruesa de cristal tallado (brillo inferior limpio)
    bm_base = bmesh.new()
    bmesh.ops.create_cone(
        bm_base, cap_ends=True, cap_tris=False, segments=36,
        radius1=0.0365, radius2=0.0375, depth=0.017,
        matrix=Matrix.Translation((0.0, 0.0, -0.048)),
    )
    vaso_base = _mesh_desde_bm("Vaso_Lowball_Base", bm_base, mat_borde)
    vaso_base.parent = vaso_root
    piezas_vaso.append(vaso_base)

    # 3) Labio superior de cristal fino (lectura nítida contra el saco negro)
    c_rim = bpy.data.curves.new("Vaso_Lowball_Borde_Curve", type="CURVE")
    c_rim.dimensions = "3D"
    c_rim.bevel_depth = 0.0016
    c_rim.bevel_resolution = 4
    sp = c_rim.splines.new("POLY")
    n_rim = 36
    sp.points.add(n_rim - 1)
    for k in range(n_rim):
        ang = 2.0 * math.pi * k / n_rim
        sp.points[k].co = (math.cos(ang) * 0.0428, math.sin(ang) * 0.0428, 0.056, 1.0)
    sp.use_cyclic_u = True
    vaso_rim = bpy.data.objects.new("Vaso_Lowball_Borde", c_rim)
    bpy.context.collection.objects.link(vaso_rim)
    vaso_rim.data.materials.append(mat_borde)
    vaso_rim.parent = vaso_root
    piezas_vaso.append(vaso_rim)

    # 4) Líquido whisky ámbar oscuro translúcido (sin clipping contra pared interior)
    bm_w = bmesh.new()
    bmesh.ops.create_cone(
        bm_w, cap_ends=True, cap_tris=False, segments=32,
        radius1=0.0345, radius2=0.0392, depth=0.064,
        matrix=Matrix.Translation((0.0, 0.0, 0.002)),
    )
    whisky = _mesh_desde_bm("Vaso_Lowball_Whisky", bm_w, mat_whisky)
    whisky.parent = vaso_root
    piezas_vaso.append(whisky)

    # 5) 2 cubos de hielo translúcidos flotando en la superficie del whisky
    ice_specs = [
        ("Vaso_Lowball_Hielo_1", (-0.010, 0.006, 0.039), (0.30, -0.24, 0.45), 0.022),
        ("Vaso_Lowball_Hielo_2", (0.011, -0.006, 0.042), (-0.24, 0.36, -0.35), 0.019),
    ]
    for nm_ice, loc_i, rot_i, sz_i in ice_specs:
        bm_i = bmesh.new()
        bmesh.ops.create_cube(bm_i, size=sz_i)
        ob_i = _mesh_desde_bm(nm_ice, bm_i, mat_hielo, smooth=False)
        mod_bi = ob_i.modifiers.new("Bevel", "BEVEL")
        mod_bi.width = 0.0026
        mod_bi.segments = 2
        ob_i.location = loc_i
        ob_i.rotation_euler = rot_i
        ob_i.parent = vaso_root
        piezas_vaso.append(ob_i)

    _vincular_a_hueso(vaso_root, armature, bone_mano)

    # Visibilidad limpia: oculto antes del plano final de brindis, visible exacto en f_ini
    for ob in piezas_vaso:
        if f_ini > 1:
            ob.hide_render = True
            ob.hide_viewport = True
            ob.keyframe_insert(data_path="hide_render", frame=1)
            ob.keyframe_insert(data_path="hide_viewport", frame=1)
            ob.keyframe_insert(data_path="hide_render", frame=f_ini - 1)
            ob.keyframe_insert(data_path="hide_viewport", frame=f_ini - 1)
        ob.hide_render = False
        ob.hide_viewport = False
        ob.keyframe_insert(data_path="hide_render", frame=f_ini)
        ob.keyframe_insert(data_path="hide_viewport", frame=f_ini)

    # Detectar frame exacto del pico del sorbo (mano más alta en Drinking.fbx) para control visual anti-clipping
    f_pico = f_ref
    z_max_mano = -999.0
    f_scan_end = min(total_frames, f_ini + 210)
    for fr in range(f_ini, f_scan_end + 1, 2):
        scene.frame_set(fr)
        bpy.context.view_layer.update()
        z_cur = (armature.matrix_world @ armature.pose.bones[bone_mano].head).z
        if z_cur > z_max_mano:
            z_max_mano = z_cur
            f_pico = fr
    scene.frame_set(1)
    bpy.context.view_layer.update()

    return {
        "activo": True,
        "hueso": bone_mano,
        "frame_inicio": f_ini,
        "frame_ref": f_ref,
        "frame_pico_sorbo": f_pico,
        "offset_adelante_m": float(offset_adelante_m),
        "offset_abajo_m": float(offset_abajo_m),
        "piezas": [o.name for o in piezas_vaso],
    }


# ============================================================================
# 5. MODO LOOK-DEV STANDALONE (VERIFICACIÓN VISUAL DE LA CABEZA 3D + SHADER)
# ============================================================================

def _render_lookdev_cabeza(out_dir: Path) -> None:
    """Renderiza un retrato Look-Dev 1080×1350 de la cabeza 3D + busto noir con el Shader Cómic Noir."""
    t0 = time.monotonic()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    mats = libreria_materiales_comic_noir()

    # Cabeza 3D oficial + busto sastre Cómic Noir para validar el look completo
    construir_cuerpo_sastre_placeholder(mats, ubicacion=(0.0, 0.0, 0.0), rotacion_z_deg=10.0, solo_busto=True)
    piezas = construir_cabeza_socio_3d(mats, con_tinta=True)
    piezas["root"].location = (0.0, -0.005, 1.55)
    piezas["root"].rotation_euler = (math.radians(-4.0), math.radians(4.0), math.radians(14.0))

    # Mundo nocturno + 3 luces de novela gráfica (rim plateado izq, rim rojo vino der, key suave)
    world = bpy.data.worlds.new("Mundo_LookDev")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.016, 0.020, 0.028, 1.0)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.85

    def _luz(nombre: str, tipo: str, loc, target, color, energy: float, size: float = 0.8):
        ld = bpy.data.lights.new(nombre, type=tipo)
        ld.color = color
        ld.energy = energy
        if tipo == "AREA":
            ld.size = size
        elif tipo == "SPOT":
            ld.spot_size = math.radians(48.0)
            ld.spot_blend = 0.6
        ob = bpy.data.objects.new(nombre, ld)
        bpy.context.collection.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

    _luz("Key_Hueso", "AREA", (-1.18, -1.10, 2.15), (0.0, 0.0, 1.46), (0.98, 0.94, 0.88), 64.0, 0.75)
    _luz("Rim_Plata", "SPOT", (-1.15, 0.95, 2.10), (0.0, 0.0, 1.54), (0.76, 0.84, 0.98), 460.0)
    _luz("Rim_Vino", "SPOT", (1.25, 0.50, 1.65), (0.0, 0.0, 1.44), (0.98, 0.10, 0.15), 320.0)

    # Cámara retrato 75 mm cinematográfica (muestra copa entera + gafas + bigote + solapas y corbata vino)
    cam_d = bpy.data.cameras.new("Cam_LookDev")
    cam_d.lens = 75.0
    cam = bpy.data.objects.new("Cam_LookDev", cam_d)
    bpy.context.collection.objects.link(cam)
    cam.location = (0.06, -1.72, 1.50)
    cam.rotation_euler = (Vector((0.0, 0.0, 1.48)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam

    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1350
    scene.eevee.taa_render_samples = 16
    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = False
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"

    out_dir.mkdir(parents=True, exist_ok=True)
    out_img = out_dir / "lookdev_cabeza_3d.png"
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(out_img)
    bpy.ops.render.render(write_still=True)
    print(f"LOOKDEV_OK|img={out_img}|sec={round(time.monotonic() - t0, 2)}", flush=True)


def main() -> None:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    if "--lookdev-out" in args:
        idx = args.index("--lookdev-out")
        _render_lookdev_cabeza(Path(args[idx + 1]))


if __name__ == "__main__":
    main()
