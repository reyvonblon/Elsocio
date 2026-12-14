#!/usr/bin/env python3
"""Escena Blender 4.5 EEVEE Next para Episodio Piloto #1 — "La llamada del dueño sin sistema".

Reutiliza al 100% el Set 3D #1 aprobado (`blender_terraza_noir.py`) y el Rig 3D pulido
(`blender_socio_rig.py`) y lee un `timeline.json` exacto a 24 fps generado a partir de
las duraciones reales de los 4 WAVs del diálogo:
  - Cortes de cámara limpios (CONSTANT en último frame de cada plano) + dolly-in dinámico.
  - Encadenado NLA fluido (blends 6–7 frames) con clips `In Place` del catálogo Mixamo.
  - Lip-sync RMS (+55% expresivo, suavizado 2f) sincronizado únicamente en los 3 turnos
    de El Socio (reposo exacto en silencios y durante la llamada de la cliente).
  - Pulso rojo del teléfono retro sincronizado tanto al timbre RING-RING! como a la
    envolvente RMS de la voz telefónica de la cliente (`es-CO-SalomeNeural`).
"""

from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Matrix, Vector

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import blender_socio_rig  # noqa: E402
import blender_terraza_noir as set1  # noqa: E402

FPS = 24


def _parse_args() -> dict[str, str]:
    argv = sys.argv
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    out: dict[str, str] = {
        "out": r"D:\ElSocioWorker\blender_jobs\piloto_ep01",
        "timeline": "",
        "mixamo_dir": blender_socio_rig.MIXAMO_DIR_WIN,
        "samples": "6",
        "stills_only": "",
        "frame_range": "",
    }
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--out" and i + 1 < len(args):
            out["out"] = args[i + 1]
            i += 2
        elif a == "--timeline" and i + 1 < len(args):
            out["timeline"] = args[i + 1]
            i += 2
        elif a == "--mixamo-dir" and i + 1 < len(args):
            out["mixamo_dir"] = args[i + 1]
            i += 2
        elif a == "--samples" and i + 1 < len(args):
            out["samples"] = args[i + 1]
            i += 2
        elif a == "--stills-only" and i + 1 < len(args):
            out["stills_only"] = args[i + 1]
            i += 2
        elif a == "--frame-range" and i + 1 < len(args):
            out["frame_range"] = args[i + 1]
            i += 2
        else:
            i += 1
    return out


def _resolver_clip_mixamo(anim_dir: Path, nombre: str) -> Path | None:
    p = anim_dir / f"{nombre}.fbx"
    if p.is_file():
        return p
    for cand in anim_dir.glob("*.fbx"):
        if cand.stem.lower() == nombre.lower():
            return cand
    return None


def _construir_vaso_lowball_en_mano(
    armature: bpy.types.Object,
    timeline: dict[str, Any],
    *,
    world_root: bpy.types.Object | None = None,
) -> dict[str, Any]:
    """Delega en el constructor oficial de `blender_socio_rig.py` (whisky ámbar oscuro translúcido + offset -2.5cm)."""
    return blender_socio_rig.construir_vaso_lowball_en_mano(
        armature, timeline, world_root=world_root,
    )


def _interpolar_recorrido_socio(recorrido: list[dict[str, Any]], frame: int) -> tuple[float, float, float]:
    """Interpola linealmente la posición XYZ de ElSocio_World_Root para un frame dado."""
    if not recorrido:
        return (0.44, 1.48, 0.0)
    pts = sorted(recorrido, key=lambda p: int(p["frame"]))
    if frame <= int(pts[0]["frame"]):
        loc = pts[0]["loc"]
        return (float(loc[0]), float(loc[1]), float(loc[2]))
    if frame >= int(pts[-1]["frame"]):
        loc = pts[-1]["loc"]
        return (float(loc[0]), float(loc[1]), float(loc[2]))
    for a, b in zip(pts, pts[1:]):
        fa, fb = int(a["frame"]), int(b["frame"])
        if fa <= frame <= fb:
            t = (frame - fa) / float(max(1, fb - fa))
            la, lb = a["loc"], b["loc"]
            return (
                float(la[0]) + (float(lb[0]) - float(la[0])) * t,
                float(la[1]) + (float(lb[1]) - float(la[1])) * t,
                float(la[2]) + (float(lb[2]) - float(la[2])) * t,
            )
    loc = pts[-1]["loc"]
    return (float(loc[0]), float(loc[1]), float(loc[2]))


def _montar_socio_piloto(
    mixamo_dir: str,
    timeline: dict[str, Any],
    job_dir: Path,
) -> tuple[dict[str, Any], bpy.types.Object | None]:
    m_dir = Path(mixamo_dir)
    base_fbx = m_dir / "socio_base.fbx"
    anim_dir = m_dir / "animaciones"
    if not base_fbx.is_file():
        raise FileNotFoundError(f"Falta socio_base.fbx en {m_dir}")

    secuencia_nla: list[dict[str, Any]] = []
    for item in timeline.get("nla", []):
        clip_name = str(item["clip"])
        fp = _resolver_clip_mixamo(anim_dir, clip_name)
        if not fp:
            continue
        secuencia_nla.append({
            "clip": clip_name,
            "archivo": str(fp),
            "track": int(item.get("track", 0)),
            "inicio": int(item["inicio"]),
            "fin": int(item["fin"]),
            "blend_in": int(item.get("blend_in", 6)),
            "blend_out": int(item.get("blend_out", 6)),
            "extrapolation": str(item.get("extrapolation", "NOTHING")),
            "in_place": bool(item.get("in_place", False)),
            "scale": float(item.get("scale", 1.0)),
        })

    segmentos_lipsync: list[tuple[Path, int]] = []
    for seg in timeline.get("lipsync_socio", []):
        wav_name = str(seg["wav"])
        wp = job_dir / wav_name
        if wp.is_file():
            segmentos_lipsync.append((wp, int(seg["frame_inicio"])))

    recorrido = list((timeline.get("recorrido_socio") or {}).get("puntos") or [])
    if recorrido:
        p0 = recorrido[0]
        ubic_ini = tuple(float(v) for v in p0["loc"])
        rot_ini = float(p0.get("rot_z_deg", -8.0))
    else:
        u_cfg = timeline.get("ubicacion_socio") or [0.44, 1.48, 0.0]
        ubic_ini = (float(u_cfg[0]), float(u_cfg[1]), float(u_cfg[2]))
        rot_ini = float(timeline.get("rotacion_socio_deg", -15.0))

    info = blender_socio_rig.ensamblar_socio_mixamo(
        base_fbx,
        secuencia_nla=secuencia_nla,
        ubicacion=ubic_ini,
        rotacion_z_deg=rot_ini,
        blend_frames=6,
        segmentos_lipsync=segmentos_lipsync,
        fps=FPS,
    )
    world_root = info.get("world_root")
    if world_root is not None and recorrido:
        z_anclado = float(world_root.location.z)
        for pt in sorted(recorrido, key=lambda p: int(p["frame"])):
            fr = int(pt["frame"])
            loc = pt["loc"]
            interp = str(pt.get("interp", "LINEAR")).upper()
            world_root.location = (float(loc[0]), float(loc[1]), z_anclado + float(loc[2]))
            world_root.rotation_euler = (0.0, 0.0, math.radians(float(pt.get("rot_z_deg", rot_ini))))
            world_root.keyframe_insert(data_path="location", frame=fr)
            world_root.keyframe_insert(data_path="rotation_euler", frame=fr)
            if world_root.animation_data and world_root.animation_data.action:
                for fc in world_root.animation_data.action.fcurves:
                    for kp in fc.keyframe_points:
                        if int(round(kp.co.x)) == fr:
                            kp.interpolation = interp

    vaso_info = _construir_vaso_lowball_en_mano(
        info["armature"], timeline, world_root=world_root,
    )
    resumen = {
        "modo": f"mixamo_3d_{timeline.get('formato', 'piloto_ep01')}",
        "formato": timeline.get("formato", "llamada_altavoz"),
        "mostrar_telefono": bool(timeline.get("mostrar_telefono", timeline.get("tiene_llamada", True))),
        "head_bone": info.get("head_bone"),
        "head_info": info.get("head_info"),
        "sastreria_piezas": info.get("sastreria_piezas"),
        "ajuste_suelo_z_m": info.get("ajuste_suelo_z_m"),
        "strips_nla": info.get("strips_nla"),
        "lipsync_segmentos": len(segmentos_lipsync),
        "vaso_brindis": vaso_info,
        "recorrido_puntos": len(recorrido),
    }
    print("PILOTO_RIG_OK|" + json.dumps(resumen, ensure_ascii=False), flush=True)
    return resumen, world_root


def _animar_piloto_24fps(
    timeline: dict[str, Any],
    job_dir: Path,
    phone_root: bpy.types.Object | None,
    handset: bpy.types.Object | None,
    luz_tel: bpy.types.Object | None,
    anillo_luz: bpy.types.Object | None,
    humos: list[bpy.types.Object],
    phone_pos: tuple[float, float, float],
) -> None:
    scene = bpy.context.scene
    n_frames = int(timeline["total_frames"])
    scene.frame_start = 1
    scene.frame_end = n_frames
    scene.render.fps = FPS
    px, py, pz = phone_pos
    recorrido = list((timeline.get("recorrido_socio") or {}).get("puntos") or [])

    look_at = bpy.data.objects.new("Camera_LookAt", None)
    bpy.context.collection.objects.link(look_at)
    focus_t = bpy.data.objects.new("DOF_FocusTarget", None)
    bpy.context.collection.objects.link(focus_t)

    cam_data = bpy.data.cameras.new("Camara_Piloto")
    cam_data.lens = 46.0
    cam_data.sensor_width = 36.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = focus_t
    cam_data.dof.aperture_fstop = 2.4
    cam_data.dof.aperture_blades = 7

    cam = bpy.data.objects.new("Camara_Piloto", cam_data)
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

    # En caminata_noir, desplazar las luces clave junto con El Socio para conservar el claroscuro Cine Noir
    if recorrido:
        p_ini = recorrido[0]["loc"]
        luces_moviles = [
            bpy.data.objects.get(nm)
            for nm in ("Luz_Luna_Rim", "Luz_Terraza_Key", "Luz_Fill_Frio", "Luz_Canto_Vino")
        ]
        bases_luz = [(ob, tuple(ob.location)) for ob in luces_moviles if ob is not None]
        for pt in sorted(recorrido, key=lambda p: int(p["frame"])):
            fr = int(pt["frame"])
            dx = float(pt["loc"][0]) - float(p_ini[0])
            dy = float(pt["loc"][1]) - float(p_ini[1])
            interp = str(pt.get("interp", "LINEAR")).upper()
            for ob, (bx, by, bz) in bases_luz:
                _kf_pos(ob, fr, (bx + dx, by + dy, bz), interp)

    # Presets de cámara calibrados sobre Set #1 (plano medio abierto +12% para ver puños blancos gesticulando)
    presets: dict[str, dict[str, Any]] = {
        "wide_intro": {
            "c0": (-0.02, -2.56, 1.44), "c1": (-0.02, -2.42, 1.42),
            "l0": (0.04, 1.18, 1.16),   "l1": (0.03, 1.16, 1.15),
            "f0": (0.20, 1.28, 1.26),   "f1": (0.16, 1.22, 1.22),
            "lens0": 44.0, "lens1": 45.0, "fstop0": 2.8, "fstop1": 2.6,
        },
        "phone_ring": {
            "c0": (-0.23, -0.22, 1.15), "c1": (-0.28, -0.10, 1.12),
            "l0": (px + 0.02, py, pz + 0.08), "l1": (px + 0.01, py, pz + 0.08),
            "f0": (px, py, pz + 0.08),        "f1": (px, py, pz + 0.08),
            "lens0": 48.0, "lens1": 50.0, "fstop0": 1.8, "fstop1": 1.8,
        },
        "socio_medium_open": {
            "c0": (0.14, -0.64, 1.45), "c1": (0.20, -0.52, 1.47),
            "l0": (0.44, 1.48, 1.37),  "l1": (0.44, 1.48, 1.39),
            "f0": (0.44, 1.48, 1.48),  "f1": (0.44, 1.48, 1.48),
            "lens0": 46.5, "lens1": 48.0, "fstop0": 2.4, "fstop1": 2.4,
        },
        "phone_client": {
            "c0": (-0.21, -0.24, 1.14), "c1": (-0.29, -0.06, 1.11),
            "l0": (px + 0.02, py, pz + 0.08), "l1": (px, py, pz + 0.08),
            "f0": (px, py, pz + 0.08),        "f1": (px, py, pz + 0.08),
            "lens0": 47.0, "lens1": 51.0, "fstop0": 1.8, "fstop1": 1.7,
        },
        "socio_react": {
            "c0": (0.72, -0.52, 1.46), "c1": (0.62, -0.42, 1.48),
            "l0": (0.44, 1.48, 1.40),  "l1": (0.44, 1.48, 1.42),
            "f0": (0.44, 1.48, 1.50),  "f1": (0.44, 1.48, 1.50),
            "lens0": 48.0, "lens1": 49.5, "fstop0": 2.3, "fstop1": 2.3,
        },
        "socio_dolly_in": {
            "c0": (0.14, -0.66, 1.44), "c1": (0.24, -0.28, 1.50),
            "l0": (0.44, 1.48, 1.37),  "l1": (0.44, 1.48, 1.44),
            "f0": (0.44, 1.48, 1.48),  "f1": (0.44, 1.48, 1.52),
            "lens0": 46.0, "lens1": 50.5, "fstop0": 2.4, "fstop1": 2.2,
        },
        "socio_medio_corto_34": {
            "c0": (-0.30, -0.18, 1.49), "c1": (-0.20, -0.02, 1.51),
            "l0": (0.42, 1.48, 1.43),   "l1": (0.43, 1.48, 1.45),
            "f0": (0.44, 1.48, 1.50),   "f1": (0.44, 1.48, 1.52),
            "lens0": 51.0, "lens1": 53.0, "fstop0": 2.2, "fstop1": 2.1,
        },
        "socio_cta_brindis": {
            # Plano medio-abierto elegante dejando despejado el tercio inferior seguro para placa CTA Art-Deco
            "c0": (0.08, -0.82, 1.42), "c1": (0.14, -0.68, 1.44),
            "l0": (0.44, 1.48, 1.36),  "l1": (0.44, 1.48, 1.38),
            "f0": (0.44, 1.48, 1.46),  "f1": (0.44, 1.48, 1.46),
            "lens0": 45.0, "lens1": 46.5, "fstop0": 2.5, "fstop1": 2.4,
        },
        "socio_cta_limpio": {
            # Plano CTA sin vaso con aire superior limpio sobre el sombrero para Story 02
            "c0": (0.12, -0.78, 1.46), "c1": (0.18, -0.64, 1.47),
            "l0": (0.44, 1.48, 1.42),  "l1": (0.44, 1.48, 1.43),
            "f0": (0.44, 1.48, 1.48),  "f1": (0.44, 1.48, 1.48),
            "lens0": 45.5, "lens1": 47.0, "fstop0": 2.5, "fstop1": 2.4,
        },
    }

    # Offsets dinámicos de tracking para `caminata_noir` relativos a la posición de El Socio
    tracking_offsets: dict[str, dict[str, Any]] = {
        "caminata_tracking_medio": {
            "dc0": (-0.28, -2.18, 1.46), "dc1": (-0.18, -2.08, 1.47),
            "dl0": (0.0, 0.0, 1.41),     "dl1": (0.0, 0.0, 1.42),
            "df0": (0.0, 0.0, 1.48),     "df1": (0.0, 0.0, 1.48),
            "lens0": 47.0, "lens1": 48.5, "fstop0": 2.5, "fstop1": 2.4,
        },
        "caminata_tracking_34": {
            "dc0": (-0.68, -1.78, 1.48), "dc1": (-0.54, -1.66, 1.50),
            "dl0": (0.0, 0.0, 1.43),     "dl1": (0.0, 0.0, 1.44),
            "df0": (0.0, 0.0, 1.50),     "df1": (0.0, 0.0, 1.50),
            "lens0": 49.5, "lens1": 51.5, "fstop0": 2.3, "fstop1": 2.2,
        },
        "caminata_cta_stop": {
            "dc0": (-0.26, -2.26, 1.46), "dc1": (-0.18, -2.12, 1.47),
            "dl0": (0.0, 0.0, 1.43),     "dl1": (0.0, 0.0, 1.44),
            "df0": (0.0, 0.0, 1.48),     "df1": (0.0, 0.0, 1.48),
            "lens0": 45.5, "lens1": 47.0, "fstop0": 2.5, "fstop1": 2.4,
        },
    }

    shots = timeline.get("shots", [])
    for idx_sh, sh in enumerate(shots):
        f_ini = int(sh["inicio"])
        f_fin = int(sh["fin"])
        preset_name = str(sh["preset"])
        es_ultimo = idx_sh == len(shots) - 1
        interp_fin = "BEZIER" if es_ultimo else "CONSTANT"

        if preset_name in tracking_offsets:
            tr_o = tracking_offsets[preset_name]
            interp_ini = "LINEAR"
            p0 = _interpolar_recorrido_socio(recorrido, f_ini)
            p1 = _interpolar_recorrido_socio(recorrido, f_fin)
            c0 = (p0[0] + tr_o["dc0"][0], p0[1] + tr_o["dc0"][1], tr_o["dc0"][2])
            c1 = (p1[0] + tr_o["dc1"][0], p1[1] + tr_o["dc1"][1], tr_o["dc1"][2])
            l0 = (p0[0] + tr_o["dl0"][0], p0[1] + tr_o["dl0"][1], tr_o["dl0"][2])
            l1 = (p1[0] + tr_o["dl1"][0], p1[1] + tr_o["dl1"][1], tr_o["dl1"][2])
            fo0 = (p0[0] + tr_o["df0"][0], p0[1] + tr_o["df0"][1], tr_o["df0"][2])
            fo1 = (p1[0] + tr_o["df1"][0], p1[1] + tr_o["df1"][1], tr_o["df1"][2])
            _kf_pos(cam, f_ini, c0, interp_ini)
            _kf_pos(look_at, f_ini, l0, interp_ini)
            _kf_pos(focus_t, f_ini, fo0, interp_ini)
            _kf_dof(f_ini, tr_o["fstop0"], tr_o["lens0"], interp_ini)
            _kf_pos(cam, f_fin, c1, interp_fin)
            _kf_pos(look_at, f_fin, l1, interp_fin)
            _kf_pos(focus_t, f_fin, fo1, interp_fin)
            _kf_dof(f_fin, tr_o["fstop1"], tr_o["lens1"], interp_fin)
            continue

        pr = presets[preset_name]
        _kf_pos(cam, f_ini, pr["c0"], "BEZIER")
        _kf_pos(look_at, f_ini, pr["l0"], "BEZIER")
        _kf_pos(focus_t, f_ini, pr["f0"], "BEZIER")
        _kf_dof(f_ini, pr["fstop0"], pr["lens0"], "BEZIER")

        _kf_pos(cam, f_fin, pr["c1"], interp_fin)
        _kf_pos(look_at, f_fin, pr["l1"], interp_fin)
        _kf_pos(focus_t, f_fin, pr["f1"], interp_fin)
        _kf_dof(f_fin, pr["fstop1"], pr["lens1"], interp_fin)

    # Pulso rojo del teléfono (solo si el teléfono está activo en la escena)
    if phone_root is not None and handset is not None and luz_tel is not None and anillo_luz is not None:
        ring_windows = [(int(a), int(b)) for a, b in timeline.get("ring_windows", [])]
        f_altavoz = int(timeline.get("frame_altavoz", 30))

        cliente_rms: dict[int, float] = {}
        cli_info = timeline.get("cliente_telefono")
        if cli_info:
            wp_cli = job_dir / str(cli_info["wav"])
            f_cli_ini = int(cli_info["frame_inicio"])
            if wp_cli.is_file():
                env_cli = blender_socio_rig._extraer_envolvente_rms(wp_cli, fps=FPS)
                for idx_e, val in enumerate(env_cli):
                    cliente_rms[f_cli_ini + idx_e] = val

        em_node = anillo_luz.data.materials[0].node_tree.nodes["Emission"]
        for f in range(1, n_frames + 1):
            en_timbre = any(a <= f <= b for a, b in ring_windows)
            rms_cli = cliente_rms.get(f, 0.0)
            if en_timbre:
                vib = math.sin(f * 3.6)
                hop = abs(math.sin(f * 2.9))
                handset.location = (0.0, 0.012, 0.146 + 0.016 * hop)
                handset.rotation_euler = (math.radians(3.6 * vib), math.radians(6.0 * vib), 0.0)
                phone_root.location = (px + 0.004 * vib, py, pz)
                luz_tel.data.energy = 16.0 + 18.0 * hop
                em_node.inputs["Strength"].default_value = 1.4 + 1.6 * hop
            elif rms_cli > 0.01:
                handset.location = (0.0, 0.012, 0.146)
                handset.rotation_euler = (0.0, 0.0, 0.0)
                phone_root.location = (px, py, pz)
                luz_tel.data.energy = 9.0 + 20.0 * rms_cli
                em_node.inputs["Strength"].default_value = 0.85 + 1.85 * rms_cli
            elif f >= f_altavoz:
                pulso = 0.5 + 0.5 * math.sin((f - f_altavoz) * 0.20)
                handset.location = (0.0, 0.012, 0.146)
                handset.rotation_euler = (0.0, 0.0, 0.0)
                phone_root.location = (px, py, pz)
                luz_tel.data.energy = 6.5 + 2.8 * pulso
                em_node.inputs["Strength"].default_value = 0.65 + 0.28 * pulso
            else:
                handset.location = (0.0, 0.012, 0.146)
                handset.rotation_euler = (0.0, 0.0, 0.0)
                phone_root.location = (px, py, pz)
                luz_tel.data.energy = 3.2
                em_node.inputs["Strength"].default_value = 0.35

            handset.keyframe_insert(data_path="location", frame=f)
            handset.keyframe_insert(data_path="rotation_euler", frame=f)
            phone_root.keyframe_insert(data_path="location", frame=f)
            luz_tel.data.keyframe_insert(data_path="energy", frame=f)
            em_node.inputs["Strength"].keyframe_insert(data_path="default_value", frame=f)

    for hi, hp in enumerate(humos):
        x0, y0, z0 = hp.location.x, hp.location.y, hp.location.z
        hp.keyframe_insert(data_path="location", frame=1)
        hp.location = (x0 + 0.24 * (1 if hi % 2 == 0 else -1), y0, z0 + 0.55)
        hp.keyframe_insert(data_path="location", frame=n_frames)


def main() -> None:
    t0 = time.monotonic()
    args = _parse_args()
    out_dir = Path(args["out"]).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    tl_path = Path(args["timeline"]) if args["timeline"] else (out_dir / "timeline.json")
    timeline = json.loads(tl_path.read_text(encoding="utf-8"))
    samples = int(args["samples"])
    mostrar_telefono = bool(timeline.get("mostrar_telefono", timeline.get("tiene_llamada", True)))

    set1._limpiar_escena()
    set1._construir_terraza()
    if timeline.get("recorrido_socio"):
        # Extender el suelo de basalto hacia -Y para dar recorrido holgado en caminata_noir
        suelo = bpy.data.objects.get("Terraza_Suelo")
        if suelo is not None:
            suelo.scale = (1.4, 2.2, 1.0)
            suelo.location.y = -2.2

    if mostrar_telefono:
        phone_pos = set1._construir_mesa(con_vaso_mesa=False)
        phone_root, handset, luz_tel, anillo_luz = set1._construir_telefono_rojo_3d(*phone_pos)
    else:
        phone_pos = (-0.46, 0.69, 0.86)
        phone_root = handset = luz_tel = anillo_luz = None

    humos = set1._construir_ciudad_y_atmosfera()
    _montar_socio_piloto(args["mixamo_dir"], timeline, out_dir)
    set1._configurar_iluminacion()
    _animar_piloto_24fps(
        timeline, out_dir, phone_root, handset, luz_tel, anillo_luz, humos, phone_pos,
    )
    set1._configurar_render_rapido_24fps(out_dir, samples)
    print(f"SCENE_BUILD_S:{round(time.monotonic() - t0, 2)}", flush=True)

    stills_raw = (args.get("stills_only") or "").strip()
    frame_range_raw = (args.get("frame_range") or "").strip()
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
        if frame_range_raw and "," in frame_range_raw:
            f_a, f_b = [int(x.strip()) for x in frame_range_raw.split(",", 1)]
            bpy.context.scene.frame_start = max(1, f_a)
            bpy.context.scene.frame_end = min(int(timeline["total_frames"]), f_b)
        bpy.ops.render.render(animation=True)
    print(
        f"BLENDER_PILOTO_OK|frames={timeline['total_frames']}|fps={FPS}|total_s={round(time.monotonic() - t0, 2)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
