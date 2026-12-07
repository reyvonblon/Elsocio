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
            (0.005, 0.005, 0.007, 1.0),
            (0.018, 0.019, 0.025, 1.0),
            (0.14, 0.15, 0.18, 1.0),
            fuerza_rim=0.65,
            fuerza_rim_vino=0.12,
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
        radius1=0.056, radius2=0.050, depth=0.085, matrix=Matrix.Translation((0.0, 0.008, -0.118)),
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

def aplicar_lipsync_audio(
    piezas_cabeza: dict[str, bpy.types.Object],
    wav_path: str | Path,
    *,
    fps: int = 24,
    frame_inicio: int = 1,
    amplitud_deg: float = 14.0,
) -> int:
    """Lee la envolvente RMS por frame de un `.wav` y anima el bigote plateado 3D + leve cabeceo."""
    p = Path(wav_path)
    if not p.is_file():
        return 0

    with wave.open(str(p), "rb") as wf:
        n_ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate() or 24000
        raw = wf.readframes(wf.getnframes())

    if sw != 2 or not raw:
        return 0

    total_samples = len(raw) // (2 * n_ch)
    samples = struct.unpack(f"<{len(raw) // 2}h", raw)
    step = max(1, int(sr / float(fps)))
    n_frames = max(1, total_samples // step)

    rms_vals: list[float] = []
    for f_idx in range(n_frames):
        s0 = f_idx * step * n_ch
        s1 = min(len(samples), (f_idx + 1) * step * n_ch)
        chunk = samples[s0:s1:n_ch]
        if not chunk:
            rms_vals.append(0.0)
            continue
        acc = sum(x * x for x in chunk) / float(len(chunk))
        rms_vals.append(math.sqrt(acc) / 32768.0)

    pico = max(rms_vals) or 1.0
    big_l = piezas_cabeza["bigote_izq"]
    big_r = piezas_cabeza["bigote_der"]
    hat = piezas_cabeza["sombrero_pivot"]

    suave_prev = 0.0
    for f_idx, v in enumerate(rms_vals):
        norm = min(1.0, (v / pico) * 1.35)
        norm = 0.0 if norm < 0.08 else norm
        suave = suave_prev * 0.35 + norm * 0.65
        suave_prev = suave

        fr = frame_inicio + f_idx
        rot_y = math.radians(suave * amplitud_deg)
        rot_x = math.radians(suave * 7.5)
        big_l.rotation_euler = (rot_x, -rot_y, 0.0)
        big_r.rotation_euler = (rot_x, rot_y, 0.0)
        big_l.keyframe_insert(data_path="rotation_euler", frame=fr)
        big_r.keyframe_insert(data_path="rotation_euler", frame=fr)

        # Micro-rebote elegante del sombrero en énfasis vocales fuertes
        if f_idx % 2 == 0:
            hat.location.z = 0.084 + suave * 0.004
            hat.keyframe_insert(data_path="location", index=2, frame=fr)

    return n_frames


# ============================================================================
# 4. ACOPLADOR AUTOMÁTICO DE MIXAMO (RIG + HEAD SWAP + SHADER + NLA EDITOR)
# ============================================================================

def _buscar_hueso_cabeza(armature: bpy.types.Object) -> str:
    preferidos = ("mixamorig:Head", "mixamorig1:Head", "Head", "head")
    nombres = [b.name for b in armature.data.bones]
    for cand in preferidos:
        if cand in nombres:
            return cand
    for nm in nombres:
        if nm.lower().endswith("head") and "top" not in nm.lower():
            return nm
    raise RuntimeError(f"No se encontró el hueso Head en el rig Mixamo ({nombres[:12]})")


def _ocultar_cabeza_base_mixamo(mallas: list[bpy.types.Object], head_bone: str) -> None:
    """Oculta mallas de cabeza/pelo/ojos y aplica Mask modifier sobre vértices de la cabeza en mallas unificadas."""
    claves_ocultar = ("head", "hair", "eye", "lash", "brow", "teeth", "tongue", "beard", "hat", "cap", "glasses")
    huesos_cabeza = {head_bone, f"{head_bone}Top_End", "mixamorig:HeadTop_End", "HeadTop_End"}

    for obj in mallas:
        low = obj.name.lower()
        if any(k in low for k in claves_ocultar) and "body" not in low and "suit" not in low and "shirt" not in low:
            obj.hide_viewport = True
            obj.hide_render = True
            continue

        # Para personajes Mixamo de una sola malla, enmascarar los vértices controlados por Head
        vgs = [vg for vg in obj.vertex_groups if vg.name in huesos_cabeza]
        if vgs:
            vg_mask = obj.vertex_groups.new(name="ElSocio_MaskHead")
            idxs_cabeza: list[int] = []
            for v in obj.data.vertices:
                w_head = 0.0
                for g in v.groups:
                    vg_name = obj.vertex_groups[g.group].name
                    if vg_name in huesos_cabeza:
                        w_head += g.weight
                if w_head >= 0.45:
                    idxs_cabeza.append(v.index)
            if idxs_cabeza:
                vg_mask.add(idxs_cabeza, 1.0, "REPLACE")
                mod_m = obj.modifiers.new(name="Ocultar_Cabeza_Base", type="MASK")
                mod_m.vertex_group = vg_mask.name
                mod_m.invert_vertex_group = True


def _aplicar_shader_comic_a_mixamo(mallas: list[bpy.types.Object], mats: dict[str, bpy.types.Material]) -> None:
    """Reemplaza los materiales realistas del FBX de Mixamo por nuestro Shader Cómic Noir + contornos de tinta."""
    for obj in mallas:
        if obj.hide_render:
            continue
        if not obj.data.materials:
            obj.data.materials.append(mats["traje"])
        else:
            for idx, m_old in enumerate(obj.data.materials):
                nm = (m_old.name if m_old else "").lower()
                if any(k in nm for k in ("tie", "corbata")):
                    obj.data.materials[idx] = mats["corbata"]
                elif any(k in nm for k in ("shirt", "camisa", "collar", "cuff", "pocket")):
                    obj.data.materials[idx] = mats["camisa"]
                elif any(k in nm for k in ("skin", "body", "hand", "glove", "arm")):
                    obj.data.materials[idx] = mats["guantes"]
                else:
                    obj.data.materials[idx] = mats["traje"]
        agregar_contorno_tinta(obj, mats["tinta"], grosor=0.0032)


def ensamblar_socio_mixamo(
    base_fbx: str | Path,
    animaciones_fbx: list[tuple[str, str | Path]] | None = None,
    *,
    ubicacion: tuple[float, float, float] = (0.38, 1.42, 0.0),
    rotacion_z_deg: float = -12.0,
    blend_frames: int = 10,
    wav_lipsync: str | Path | None = None,
    fps: int = 24,
) -> dict[str, Any]:
    """Importa el rig Mixamo en traje, acopla nuestra cabeza 3D a `mixamorig:Head`, aplica Shader Cómic Noir y encadena NLA."""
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

    armature.name = "ElSocio_Mixamo_Rig"
    armature.location = ubicacion
    armature.rotation_euler = (0.0, 0.0, math.radians(rotacion_z_deg))

    head_bone = _buscar_hueso_cabeza(armature)
    _ocultar_cabeza_base_mixamo(mallas, head_bone)
    _aplicar_shader_comic_a_mixamo(mallas, mats)

    # Construir cabeza 3D icónica y emparentarla al hueso Head del Armature Mixamo
    piezas = construir_cabeza_socio_3d(mats, con_tinta=True)
    head_root = piezas["root"]
    head_root.parent = armature
    head_root.parent_type = "BONE"
    head_root.parent_bone = head_bone
    # Offset calibrado sobre el extremo del hueso mixamorig:Head
    head_root.location = (0.0, 0.08, 0.0)
    head_root.rotation_euler = (math.radians(-90.0), 0.0, 0.0)

    # Encadenar clips .fbx (Without Skin) en el NLA Editor
    strips_info: list[dict[str, Any]] = []
    if animaciones_fbx:
        armature.animation_data_create()
        armature.animation_data.action = None
        track = armature.animation_data.nla_tracks.new()
        track.name = "ElSocio_Actuacion"
        cursor_frame = 1

        for etiqueta, anim_path in animaciones_fbx:
            ap = Path(anim_path)
            if not ap.is_file():
                continue
            objs_pre = set(bpy.data.objects)
            acts_pre = set(bpy.data.actions)
            bpy.ops.import_scene.fbx(filepath=str(ap), automatic_bone_orientation=True)
            objs_tmp = [o for o in bpy.data.objects if o not in objs_pre]
            acts_new = [a for a in bpy.data.actions if a not in acts_pre]

            if acts_new:
                act = acts_new[0]
                act.name = f"Act_{etiqueta}"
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

            # Eliminar armature temporal importado del clip Without Skin
            for tmp_o in objs_tmp:
                bpy.data.objects.remove(tmp_o, do_unlink=True)

    if wav_lipsync and Path(wav_lipsync).is_file():
        aplicar_lipsync_audio(piezas, wav_lipsync, fps=fps)

    return {
        "armature": armature,
        "head_bone": head_bone,
        "piezas_cabeza": piezas,
        "mallas": mallas,
        "strips_nla": strips_info,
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
