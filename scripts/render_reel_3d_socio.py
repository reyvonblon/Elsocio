#!/usr/bin/env python3
"""Pipeline reusable de Reels 3D + 2 Stories derivadas de El Socio (motor-reels-v2 · 100% a $0).

Conecta cualquier guion estructurado generado por `content_brain.py` con:
  1. Blindaje confidencial y guarda de precios/números (0 tokens).
  2. Síntesis vocal consistente a $0:
     - El Socio (`Enceladus` vía `voz_socio_s5.py`, bloques consecutivos unificados, `atempo` 1.03x–1.10x).
     - Cliente opcional en altavoz (`es-CO-SalomeNeural` + filtro telefónico 300–3400 Hz).
  3. Render 3D en HP GPU (`D:\\ElSocioWorker`, cero escrituras en `C:`, VRAM=0 MiB al salir)
     reutilizando `blender_piloto_ep01.py`, `blender_terraza_noir.py` y `blender_socio_rig.py`.
  4. Postproceso local FFmpeg: subtítulos `.ass` (`SocioNoir`/`SocioNoirAlto`/`ClienteTel`, `MarginR=175`,
     palabras clave en `#9E1B24`/`#D82B36`), placa CTA Art-Deco y mezcla master `-14 LUFS` con ducking.
  5. Generación automática de **2 Stories diarias** (`story_01.jpg` problema/encuesta + `story_02.jpg` CTA al perfil)
     sobre 2 frames LIMPIOS del render 3D (`clean_f_hook.jpg` y `clean_f_cta.jpg`), respetando zonas seguras
     de IG Stories (`~255 px` arriba / `~310 px` abajo), 100% local a $0 con herramientas ya instaladas.
"""

from __future__ import annotations

import array
import html as _html
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import wave
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import filtro_confidencial  # noqa: E402
import hp_worker  # noqa: E402
import render_piloto_ep01  # noqa: E402
import render_serie_socio  # noqa: E402
import sales_agent  # noqa: E402
import voz_socio_s5  # noqa: E402

FPS = 24
BLENDER_PILOTO = PROJECT_ROOT / "scripts" / "blender_piloto_ep01.py"
BLENDER_SET1 = PROJECT_ROOT / "scripts" / "blender_terraza_noir.py"
RIG_SCRIPT = PROJECT_ROOT / "scripts" / "blender_socio_rig.py"

PLAYWRIGHT_PY = render_piloto_ep01.PLAYWRIGHT_PY
RENDER_VISUAL = render_piloto_ep01.RENDER_VISUAL
RENDER_VISUAL_ALT = render_piloto_ep01.RENDER_VISUAL_ALT

SAFE_STORY_TOP_PX = 255
SAFE_STORY_CTA_TOP_PX = 225
STORY_CTA_HEADLINE_PX = 54
SAFE_STORY_BOTTOM_PX = 310
SAFE_STORY_SIDE_PX = 72
STORY_01_PIE_OFICIAL = "Responde A o B en esta historia · Episodio completo en mi perfil"

# 4 formatos rotativos 3D sobre las 28 animaciones Mixamo en D:\ElSocioWorker\assets_3d\mixamo
FORMATOS_REEL_3D: dict[str, dict[str, Any]] = {
    "monologo_directo": {
        "duracion_objetivo_s": (22, 28),
        "palabras_rango": (44, 72),
        "tiene_llamada": False,
        "mostrar_telefono": False,
        "vaso_brindis": False,
        "t_gancho_s": 0.20,
        "descripcion": "Sin teléfono y sin vaso. Gancho hablado desde 0.2s, cortes dinámicos y gestos de gesto_lucifer.",
    },
    "caminata_noir": {
        "duracion_objetivo_s": (20, 26),
        "palabras_rango": (40, 66),
        "tiene_llamada": False,
        "mostrar_telefono": False,
        "vaso_brindis": False,
        "t_gancho_s": 0.35,
        "descripcion": "Sin teléfono y sin vaso. Caminata In-Place en terraza con tracking suave de cámara.",
    },
    "llamada_altavoz": {
        "duracion_objetivo_s": (26, 32),
        "palabras_rango": (52, 82),
        "tiene_llamada": True,
        "mostrar_telefono": True,
        "vaso_brindis": False,
        "t_gancho_s": 1.26,
        "descripcion": "Teléfono rojo + cliente es-CO-SalomeNeural con diálogos variados, sin vaso por defecto.",
    },
    "brindis_ironico": {
        "duracion_objetivo_s": (18, 24),
        "palabras_rango": (36, 60),
        "tiene_llamada": False,
        "mostrar_telefono": False,
        "vaso_brindis": True,
        "t_gancho_s": 0.45,
        "descripcion": "Único formato con vaso_brindis=true (Drinking.fbx), pieza corta y ácida de remate.",
    },
}

FORMATOS_ACTIVOS: list[str] = [
    "monologo_directo",
    "caminata_noir",
    "llamada_altavoz",
    "brindis_ironico",
]

GESTOS_LUCIFER_ROTACION: tuple[str, ...] = (
    "being_cocky",
    "dismissing_gesture",
    "thoughtful_head_shake",
    "look_away_gesture",
    "angry_gesture",
    "happy_hand_gesture",
)

MULETILLAS_LIMITADAS: tuple[str, ...] = (
    "qué ternura",
    "sostén mi vaso",
    "socio, ayúdame",
)
VENTANA_MULETILLAS_EPISODIOS = 4  # máx. 1 aparición cada 5 episodios (nunca en 2 seguidos ni dentro de 4 previos)
DURACION_MAX_REEL_S = 32.0
DURACION_MIN_REEL_S = 18.0


def _duracion_wav(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return round(wf.getnframes() / float(wf.getframerate() or 1), 3)


def _limpiar_espacios(texto: str) -> str:
    return " ".join(str(texto or "").split()).strip()


def _normalizar_para_busqueda(texto: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", str(texto or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(s.split())


def texto_hablado_de_guion(guion: dict[str, Any]) -> str:
    """Extrae todo el texto hablado del guion para chequeo anti-muletillas y conteo de palabras."""
    partes: list[str] = []
    gancho = guion.get("gancho") or {}
    llamada = guion.get("llamada_cliente") or {}
    monologo = guion.get("monologo") or []
    remate = guion.get("remate_cta") or {}
    if gancho.get("texto"):
        partes.append(str(gancho["texto"]))
    if llamada.get("activo") and llamada.get("texto"):
        partes.append(str(llamada["texto"]))
    for m in monologo:
        partes.append(str(m.get("texto") if isinstance(m, dict) else m))
    if remate.get("texto"):
        partes.append(str(remate["texto"]))
    return _limpiar_espacios(" ".join(partes))


def detectar_muletillas(texto: str) -> list[str]:
    norm = _normalizar_para_busqueda(texto)
    halladas: list[str] = []
    for mul in MULETILLAS_LIMITADAS:
        if _normalizar_para_busqueda(mul) in norm:
            halladas.append(mul)
    return halladas


def revisar_muletillas_guion(
    guion: dict[str, Any],
    historial_textos: list[str] | None = None,
    *,
    ventana: int = VENTANA_MULETILLAS_EPISODIOS,
) -> list[str]:
    """Prohíbe repetir muletillas limitadas en episodios seguidos (máx. 1 cada 5 episodios)."""
    if not historial_textos:
        return []
    presentes = detectar_muletillas(texto_hablado_de_guion(guion))
    if not presentes:
        return []
    recientes_norm = [_normalizar_para_busqueda(t) for t in list(historial_textos)[: max(1, int(ventana))]]
    errores: list[str] = []
    for mul in presentes:
        m_norm = _normalizar_para_busqueda(mul)
        if any(m_norm in h for h in recientes_norm):
            errores.append(
                f"anti_muletilla: '{mul}' ya se usó en los últimos {ventana} episodios (máx. 1 cada {ventana + 1})."
            )
    return errores


def estimar_duracion_guion_s(guion: dict[str, Any]) -> tuple[int, float]:
    """Estima palabras habladas y duración real en segundos (2.75 wps Socio, 3.45 wps Cliente)."""
    formato = str(guion.get("formato") or "monologo_directo").strip().lower()
    spec = FORMATOS_REEL_3D.get(formato, FORMATOS_REEL_3D["monologo_directo"])
    gancho = _limpiar_espacios((guion.get("gancho") or {}).get("texto", ""))
    llamada = guion.get("llamada_cliente") or {}
    cli_txt = _limpiar_espacios(llamada.get("texto", "")) if llamada.get("activo") else ""
    mono_txts = [
        _limpiar_espacios(m.get("texto", "") if isinstance(m, dict) else str(m or ""))
        for m in (guion.get("monologo") or [])
    ]
    rem_txt = _limpiar_espacios((guion.get("remate_cta") or {}).get("texto", ""))

    w_socio = len(gancho.split()) + sum(len(t.split()) for t in mono_txts) + len(rem_txt.split())
    w_cli = len(cli_txt.split())
    total_w = w_socio + w_cli
    n_bloques = 2 + (1 if mono_txts else 0) + (1 if w_cli else 0)
    pausas = float(spec["t_gancho_s"]) + 0.16 * max(0, n_bloques - 1) + 0.85
    dur_est = round(w_socio / 2.75 + w_cli / 3.45 + pausas, 2)
    return total_w, dur_est


def _trocear_en_golpes(texto: str, palabra_clave: str = "", *, max_palabras: int = 4) -> list[tuple[str, str]]:
    """Trocea una frase en golpes cortos (2–5 palabras) preservando el resaltado de `palabra_clave`."""
    limpio = _limpiar_espacios(texto)
    if not limpio:
        return []

    kw_limpia = _limpiar_espacios(palabra_clave)
    kw_low = kw_limpia.lower()
    oraciones = [s.strip() for s in re.split(r"(?<=[.?!…])\s+", limpio) if s.strip()]
    golpes: list[tuple[str, str]] = []

    for orac in oraciones:
        palabras = orac.split()
        i = 0
        while i < len(palabras):
            restantes = len(palabras) - i
            if restantes <= max_palabras + 1:
                trozo = " ".join(palabras[i:])
                i = len(palabras)
            else:
                trozo = " ".join(palabras[i : i + max_palabras])
                i += max_palabras
            kw_match = ""
            if kw_low and kw_low in trozo.lower():
                kw_match = kw_limpia
            else:
                # Elegir palabra con contenido (>=5 letras) más expresiva si no está la clave explícita
                cands = [re.sub(r"[^\wÁÉÍÓÚáéíóúÑñ]", "", w) for w in trozo.split()]
                cands = [c for c in cands if len(c) >= 5]
                if cands:
                    kw_match = cands[-1]
            golpes.append((trozo, kw_match))
    return golpes


def validar_guion_estructurado(
    guion: dict[str, Any],
    *,
    historial_formatos: list[str] | None = None,
    historial_textos: list[str] | None = None,
) -> tuple[bool, list[str]]:
    """Aplica validación de formato, anti-muletillas, duración 20–32 s, filtro confidencial y guarda de precios (0 tokens)."""
    errores: list[str] = []
    formato = str(guion.get("formato") or "").strip().lower()
    if formato not in FORMATOS_REEL_3D:
        errores.append(f"Formato 3D inválido o ausente: '{formato}' (válidos: {', '.join(FORMATOS_REEL_3D)}).")
    else:
        spec = FORMATOS_REEL_3D[formato]
        if historial_formatos and str(historial_formatos[0] or "").strip().lower() == formato:
            errores.append(f"formato_repetido: '{formato}' no puede repetirse en 2 episodios seguidos.")
        llamada_act = bool((guion.get("llamada_cliente") or {}).get("activo"))
        if formato == "llamada_altavoz" and not llamada_act:
            errores.append("Formato 'llamada_altavoz' requiere `llamada_cliente.activo=true`.")
        if formato != "llamada_altavoz" and llamada_act:
            errores.append(f"Formato '{formato}' debe ir SIN teléfono/llamada (`llamada_cliente.activo=false`).")
        vaso_req = bool(guion.get("vaso_brindis", spec["vaso_brindis"]))
        if formato != "brindis_ironico" and vaso_req:
            errores.append(f"Solo 'brindis_ironico' usa vaso_brindis=true (recibido en '{formato}').")

        total_w, dur_est = estimar_duracion_guion_s(guion)
        w_min, w_max = spec["palabras_rango"]
        if total_w > w_max or dur_est > DURACION_MAX_REEL_S:
            errores.append(
                f"duracion_excedida: {total_w} palabras (~{dur_est:.1f}s) excede el tope de '{formato}' "
                f"(máx {w_max} palabras / {DURACION_MAX_REEL_S:.0f}s)."
            )
        if total_w < w_min - 8:
            errores.append(f"guion_muy_corto: {total_w} palabras (~{dur_est:.1f}s) por debajo de '{formato}'.")

    errores.extend(revisar_muletillas_guion(guion, historial_textos))

    gancho = guion.get("gancho") or {}
    llamada = guion.get("llamada_cliente") or {}
    monologo = guion.get("monologo") or []
    remate = guion.get("remate_cta") or {}
    stories = guion.get("stories") or {}

    if not _limpiar_espacios(gancho.get("texto", "")):
        errores.append("Falta texto en `gancho`.")
    if not monologo:
        errores.append("Falta al menos un bloque en `monologo`.")
    if not _limpiar_espacios(remate.get("texto", "")):
        errores.append("Falta texto en `remate_cta`.")

    textos: list[str] = [
        str(guion.get("titulo") or ""),
        str(gancho.get("texto") or ""),
        str(gancho.get("palabra_clave") or ""),
        str(llamada.get("texto") or "") if llamada.get("activo") else "",
        str(remate.get("texto") or ""),
        str(remate.get("cta_titular") or ""),
        str(remate.get("cta_titular_acento") or ""),
        str(remate.get("cta_subtitulo") or ""),
    ]
    for m in monologo:
        if isinstance(m, dict):
            textos.append(str(m.get("texto") or ""))
        else:
            textos.append(str(m or ""))
    for st_key in ("story_01", "story_02"):
        st = stories.get(st_key) or {}
        for k in ("kicker", "titular", "cuerpo", "pregunta_encuesta", "cta_principal", "cta_sub"):
            if st.get(k):
                textos.append(str(st[k]))
        for op in (st.get("opciones") or []):
            textos.append(str(op))

    check_conf = filtro_confidencial.escanear_textos(*textos, revisar_nombres_propios=False)
    if not check_conf.get("ok"):
        errores.extend([f"confidencial: {h}" for h in (check_conf.get("hallazgos") or [])[:4]])

    # Guarda de precios/monedas/cifras (reutiliza sales_agent sin modificarlo)
    motivos_precio = sales_agent.revisar_guarda_precios(*[t for t in textos if t.strip()])
    if motivos_precio:
        errores.extend([f"guarda_precios: {m}" for m in motivos_precio[:5]])

    return len(errores) == 0, errores


def _dialogos_desde_guion(guion: dict[str, Any]) -> list[dict[str, Any]]:
    """Convierte el guion estructurado por bloques en la lista de diálogos para TTS, timeline y `.ass`."""
    gancho = guion.get("gancho") or {}
    llamada = guion.get("llamada_cliente") or {}
    monologo_raw = guion.get("monologo") or []
    remate = guion.get("remate_cta") or {}

    dlgs: list[dict[str, Any]] = [
        {
            "id": "01_socio_gancho",
            "rol": "socio",
            "texto_tts": _limpiar_espacios(gancho.get("texto", "")),
            "bloques_sub": _trocear_en_golpes(
                str(gancho.get("texto") or ""),
                str(gancho.get("palabra_clave") or ""),
            ),
        }
    ]

    if llamada.get("activo") and _limpiar_espacios(llamada.get("texto", "")):
        dlgs.append({
            "id": "02_cliente_llamada",
            "rol": "cliente",
            "texto_tts": _limpiar_espacios(llamada.get("texto", "")),
            "bloques_sub": _trocear_en_golpes(
                str(llamada.get("texto") or ""),
                str(llamada.get("palabra_clave") or ""),
            ),
        })

    partes_mono: list[str] = []
    bloques_sub_mono: list[tuple[str, str]] = []
    for m in monologo_raw:
        if isinstance(m, dict):
            t_m = _limpiar_espacios(m.get("texto", ""))
            kw_m = str(m.get("palabra_clave") or "")
        else:
            t_m = _limpiar_espacios(str(m or ""))
            kw_m = ""
        if t_m:
            partes_mono.append(t_m)
            bloques_sub_mono.extend(_trocear_en_golpes(t_m, kw_m))

    dlgs.append({
        "id": "03_socio_monologo",
        "rol": "socio",
        "texto_tts": " ".join(partes_mono),
        "bloques_sub": bloques_sub_mono,
    })

    dlgs.append({
        "id": "04_socio_cta",
        "rol": "socio",
        "texto_tts": _limpiar_espacios(remate.get("texto", "")),
        "bloques_sub": _trocear_en_golpes(
            str(remate.get("texto") or ""),
            str(remate.get("palabra_clave") or ""),
        ),
    })
    return dlgs


def sintetizar_voces_episodio(
    dialogos: list[dict[str, Any]],
    voces_dir: Path,
    *,
    regenerar: bool = False,
) -> dict[str, dict[str, Any]]:
    """Sintetiza diálogos a $0 unificando bloques consecutivos de El Socio en UNA sola llamada TTS."""
    voces_dir.mkdir(parents=True, exist_ok=True)
    res: dict[str, dict[str, Any]] = {}

    i = 0
    while i < len(dialogos):
        item = dialogos[i]
        if item["rol"] == "cliente":
            vid = item["id"]
            dst = voces_dir / f"{vid}.wav"
            if dst.is_file() and dst.stat().st_size > 8000 and not regenerar:
                res[vid] = {"ok": True, "wav": str(dst), "dur_s": _duracion_wav(dst), "origen": "cache"}
            else:
                res[vid] = render_piloto_ep01._sintetizar_cliente_telefono(item["texto_tts"], dst)
            i += 1
            continue

        # Agrupar bloques consecutivos de El Socio sin interrupción de Salomé
        racha: list[dict[str, Any]] = []
        while i < len(dialogos) and dialogos[i]["rol"] == "socio":
            racha.append(dialogos[i])
            i += 1

        todos_cache = all(
            (voces_dir / f"{b['id']}.wav").is_file() and (voces_dir / f"{b['id']}.wav").stat().st_size > 8000
            for b in racha
        )
        if todos_cache and not regenerar:
            for b in racha:
                dst = voces_dir / f"{b['id']}.wav"
                res[b["id"]] = {"ok": True, "wav": str(dst), "dur_s": _duracion_wav(dst), "origen": "cache"}
            continue

        r_unif = voz_socio_s5.sintetizar_bloques_socio_unificados(
            [{"id": b["id"], "texto": b["texto_tts"]} for b in racha],
            voces_dir,
            direccion=voz_socio_s5.DIRECCION_ACTORAL_EL_SOCIO,
            target_wps=voz_socio_s5.TARGET_WPS_SOCIO,
            max_tempo=voz_socio_s5.ATEMPO_MAX_SOCIO,
        )
        if not r_unif.get("ok"):
            raise RuntimeError(f"Error sintetizando racha El Socio ({[b['id'] for b in racha]}): {r_unif}")
        bloques_out = dict(r_unif.get("bloques") or {})
        for b in racha:
            res[b["id"]] = dict(bloques_out[b["id"]])

    return res


def construir_timeline_episodio(
    dialogos: list[dict[str, Any]],
    voces: dict[str, dict[str, Any]],
    *,
    formato: str = "",
    guion: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construye `timeline.json` 24 fps adaptado a los 4 formatos rotativos 3D."""
    tiene_llamada = any(d["rol"] == "cliente" for d in dialogos)
    fmt = str(formato or (guion or {}).get("formato") or ("llamada_altavoz" if tiene_llamada else "monologo_directo")).strip().lower()
    if fmt not in FORMATOS_REEL_3D:
        fmt = "llamada_altavoz" if tiene_llamada else "monologo_directo"
    spec = FORMATOS_REEL_3D[fmt]

    mostrar_telefono = bool(spec["mostrar_telefono"] and tiene_llamada)
    vaso_activo = bool((guion or {}).get("vaso_brindis", spec["vaso_brindis"]))
    if fmt != "brindis_ironico" and (guion or {}).get("vaso_brindis") is None:
        vaso_activo = False

    cursor_t = float(spec["t_gancho_s"]) if (fmt != "llamada_altavoz" or tiene_llamada) else 0.20
    dlg_tl: list[dict[str, Any]] = []
    for idx, d in enumerate(dialogos):
        did = d["id"]
        dur = float(voces[did]["dur_s"])
        t_ini = round(cursor_t, 3)
        t_fin = round(t_ini + dur, 3)
        dlg_tl.append({
            "id": did,
            "rol": d["rol"],
            "wav": f"{did}.wav",
            "t_ini": t_ini,
            "t_fin": t_fin,
            "dur_s": dur,
        })
        cursor_t = t_fin + (0.14 if idx < len(dialogos) - 2 else 0.16)

    t_total = round(dlg_tl[-1]["t_fin"] + 0.85, 3)
    total_frames = int(math.ceil(t_total * FPS))

    def _f(t_s: float) -> int:
        return max(1, min(total_frames, int(round(t_s * FPS)) + 1))

    for d in dlg_tl:
        d["frame_inicio"] = _f(d["t_ini"])

    d_hook = dlg_tl[0]
    d_cli = next((d for d in dlg_tl if d["rol"] == "cliente"), None)
    d_mono = next((d for d in dlg_tl if d["id"] == "03_socio_monologo"), dlg_tl[-2])
    d_cta = dlg_tl[-1]

    f1_ini = int(d_hook["frame_inicio"])
    f3_ini = int(d_mono["frame_inicio"])
    f4_ini = int(d_cta["frame_inicio"])
    f3_end_shot = max(f3_ini + 12, f4_ini - 1)
    f3_cut1 = _f(d_mono["t_ini"] + d_mono["dur_s"] * 0.30)
    f3_cut2 = _f(d_mono["t_ini"] + d_mono["dur_s"] * 0.64)
    t_cta_ini = round(d_cta["t_ini"] + d_cta["dur_s"] * 0.45, 3)

    # Semilla determinista por episodio para rotar gestos de gesto_lucifer sin repetir coreografía
    semilla_txt = str((guion or {}).get("guion_id") or (guion or {}).get("episodio_id") or fmt)
    rot_idx = sum(ord(c) for c in semilla_txt) % len(GESTOS_LUCIFER_ROTACION)
    gestos = [GESTOS_LUCIFER_ROTACION[(rot_idx + k) % len(GESTOS_LUCIFER_ROTACION)] for k in range(len(GESTOS_LUCIFER_ROTACION))]

    shots: list[dict[str, Any]] = []
    nla: list[dict[str, Any]] = [
        {"clip": "idle_terraza", "track": 0, "inicio": 1, "fin": total_frames + 8, "blend_in": 0, "blend_out": 0, "extrapolation": "HOLD"},
    ]
    recorrido_socio: dict[str, Any] | None = None

    if fmt == "caminata_noir":
        # Secuencia Mixamo `caminar_estilo` In-Place: Start Walking -> Brutal To Happy / Walking -> Stop Walking + CTA limpio
        f_start_end = min(max(55, f1_ini + 64), max(60, f3_cut1 - 12))
        f_walk_mid = min(max(f_start_end + 36, f3_cut2), max(f_start_end + 48, f4_ini - 76))
        f_stop_ini = max(f_walk_mid + 24, f4_ini - 64)
        f_stop_end = min(total_frames, f_stop_ini + 68)

        recorrido_socio = {
            "puntos": [
                {"frame": 1,           "loc": [0.12, 2.05, 0.0],  "rot_z_deg": -6.0, "interp": "BEZIER"},
                {"frame": f_start_end, "loc": [0.12, 1.35, 0.0],  "rot_z_deg": -6.0, "interp": "LINEAR"},
                {"frame": f_walk_mid,  "loc": [0.12, -0.35, 0.0], "rot_z_deg": -6.0, "interp": "LINEAR"},
                {"frame": f_stop_ini,  "loc": [0.12, -1.55, 0.0], "rot_z_deg": -6.0, "interp": "BEZIER"},
                {"frame": f_stop_end,  "loc": [0.12, -2.05, 0.0], "rot_z_deg": -10.0, "interp": "BEZIER"},
                {"frame": total_frames, "loc": [0.12, -2.05, 0.0], "rot_z_deg": -10.0, "interp": "BEZIER"},
            ]
        }

        shots.extend([
            {"nombre": "01_caminata_inicio", "preset": "caminata_tracking_medio", "inicio": 1,            "fin": max(24, f3_cut1 - 1)},
            {"nombre": "02_caminata_34",     "preset": "caminata_tracking_34",    "inicio": f3_cut1,      "fin": max(f3_cut1 + 24, f_stop_ini - 1)},
            {"nombre": "03_caminata_stop",   "preset": "caminata_cta_stop",       "inicio": f_stop_ini,   "fin": total_frames},
        ])
        nla.extend([
            {"clip": "start_walking",           "track": 1, "inicio": 1,              "fin": f_start_end + 8,  "blend_in": 4, "blend_out": 8, "extrapolation": "NOTHING", "in_place": True, "scale": 1.15},
            {"clip": "brutal_to_happy_walking", "track": 2, "inicio": f_start_end,    "fin": f_walk_mid + 8,   "blend_in": 8, "blend_out": 8, "extrapolation": "NOTHING", "in_place": True, "scale": 1.25},
            {"clip": "walking",                 "track": 1, "inicio": f_walk_mid,     "fin": f_stop_ini + 8,   "blend_in": 8, "blend_out": 8, "extrapolation": "NOTHING", "in_place": True, "scale": 1.28},
            {"clip": "stop_walking",            "track": 2, "inicio": f_stop_ini,     "fin": f_stop_end + 4,   "blend_in": 8, "blend_out": 8, "extrapolation": "NOTHING", "in_place": True, "scale": 1.05},
            {"clip": gestos[0],                 "track": 1, "inicio": max(f_stop_end - 6, f4_ini), "fin": total_frames + 4, "blend_in": 8, "blend_out": 0, "extrapolation": "HOLD_FORWARD"},
        ])

    elif fmt == "llamada_altavoz" and d_cli is not None:
        f_phone_cut = _f(0.62)
        f2_ini = int(d_cli["frame_inicio"])
        f1_end_shot = max(f1_ini + 12, f2_ini - 1)
        f2_react = _f(d_cli["t_ini"] + d_cli["dur_s"] * 0.56)
        f2_end_shot = max(f2_react + 12, f3_ini - 1)
        f1_mid = f1_ini + max(18, int((f1_end_shot - f1_ini) * 0.52))
        f2_react_mid = f2_react + max(16, int((f2_end_shot - f2_react) * 0.48))
        f3_s4 = f3_cut2 + max(28, int((f3_end_shot - f3_cut2) * 0.54))

        shots.extend([
            {"nombre": "01_wide_intro",          "preset": "wide_intro",           "inicio": 1,           "fin": f_phone_cut - 1},
            {"nombre": "02_phone_ring",          "preset": "phone_ring",           "inicio": f_phone_cut, "fin": f1_ini - 1},
            {"nombre": "03_socio_hook",          "preset": "socio_medium_open",    "inicio": f1_ini,      "fin": f1_end_shot},
            {"nombre": "04_phone_client",        "preset": "phone_client",         "inicio": f2_ini,      "fin": f2_react - 1},
            {"nombre": "05_socio_react",         "preset": "socio_react",          "inicio": f2_react,    "fin": f2_end_shot},
            {"nombre": "06a_socio_monologo_ini", "preset": "socio_medium_open",    "inicio": f3_ini,      "fin": max(f3_ini + 8, f3_cut1 - 1)},
            {"nombre": "06b_socio_monologo_34",  "preset": "socio_medio_corto_34", "inicio": f3_cut1,     "fin": max(f3_cut1 + 8, f3_cut2 - 1)},
            {"nombre": "06c_socio_monologo_fin", "preset": "socio_dolly_in",       "inicio": f3_cut2,     "fin": f3_end_shot},
            {"nombre": "07_socio_cta_limpio",    "preset": "socio_cta_limpio",     "inicio": f4_ini,      "fin": total_frames},
        ])
        nla.extend([
            {"clip": gestos[0],            "track": 1, "inicio": max(1, f1_ini - 4),   "fin": f1_mid + 6,       "blend_in": 6, "blend_out": 6,  "extrapolation": "NOTHING"},
            {"clip": "sarcastic_head_nod", "track": 2, "inicio": f1_mid,               "fin": f1_end_shot + 4,  "blend_in": 6, "blend_out": 6,  "extrapolation": "NOTHING"},
            {"clip": "annoyed_head_shake", "track": 1, "inicio": max(1, f2_react - 4), "fin": f2_react_mid + 8, "blend_in": 6, "blend_out": 0,  "extrapolation": "NOTHING"},
            {"clip": gestos[1],            "track": 2, "inicio": f2_react_mid,         "fin": f3_ini + 10,      "blend_in": 8, "blend_out": 10, "extrapolation": "NOTHING"},
            {"clip": gestos[2],            "track": 1, "inicio": f3_ini,               "fin": f3_cut1 + 10,     "blend_in": 6, "blend_out": 6,  "extrapolation": "NOTHING"},
            {"clip": gestos[3],            "track": 2, "inicio": f3_cut1,              "fin": f3_cut2 + 10,     "blend_in": 8, "blend_out": 8,  "extrapolation": "NOTHING"},
            {"clip": gestos[4],            "track": 1, "inicio": f3_cut2,              "fin": f3_s4 + 10,       "blend_in": 6, "blend_out": 6,  "extrapolation": "NOTHING"},
            {"clip": gestos[5],            "track": 2, "inicio": f3_s4,                "fin": f3_end_shot + 6,  "blend_in": 8, "blend_out": 8,  "extrapolation": "NOTHING"},
            {"clip": "gesto_sobrado",      "track": 1, "inicio": max(1, f4_ini - 4),   "fin": total_frames + 4, "blend_in": 8, "blend_out": 0,  "extrapolation": "HOLD_FORWARD"},
        ])

    elif fmt == "brindis_ironico":
        # Pieza corta y ácida sin teléfono, único formato con vaso_brindis=true (Drinking.fbx)
        f1_end_shot = max(f1_ini + 12, f3_ini - 1)
        shots.extend([
            {"nombre": "01_socio_hook",         "preset": "socio_medium_open",    "inicio": 1,       "fin": f1_end_shot},
            {"nombre": "02_socio_monologo_34",  "preset": "socio_medio_corto_34", "inicio": f3_ini,  "fin": max(f3_ini + 10, f3_cut2 - 1)},
            {"nombre": "03_socio_monologo_fin", "preset": "socio_dolly_in",       "inicio": f3_cut2, "fin": f3_end_shot},
            {"nombre": "04_socio_cta_brindis",  "preset": "socio_cta_brindis",    "inicio": f4_ini,  "fin": total_frames},
        ])
        nla.extend([
            {"clip": gestos[0], "track": 1, "inicio": 1,               "fin": f1_end_shot + 8,         "blend_in": 4, "blend_out": 8, "extrapolation": "NOTHING"},
            {"clip": gestos[1], "track": 2, "inicio": f3_ini,          "fin": f3_cut2 + 8,             "blend_in": 8, "blend_out": 8, "extrapolation": "NOTHING"},
            {"clip": gestos[2], "track": 1, "inicio": f3_cut2,         "fin": f3_end_shot + 6,         "blend_in": 8, "blend_out": 8, "extrapolation": "NOTHING"},
            {"clip": "drinking", "track": 3, "inicio": max(1, f4_ini - 4), "fin": max(1, f4_ini - 4) + 212, "blend_in": 8, "blend_out": 0, "extrapolation": "HOLD_FORWARD"},
        ])

    else:
        # `monologo_directo`: SIN teléfono y SIN vaso. Gancho desde 0.2s, cortes dinámicos y gestos de gesto_lucifer
        f1_end_shot = max(f1_ini + 12, f3_ini - 1)
        f3_s4 = f3_cut2 + max(24, int((f3_end_shot - f3_cut2) * 0.54))
        shots.extend([
            {"nombre": "01_socio_hook_open",     "preset": "socio_medium_open",    "inicio": 1,       "fin": f1_end_shot},
            {"nombre": "02a_socio_monologo_34",  "preset": "socio_medio_corto_34", "inicio": f3_ini,  "fin": max(f3_ini + 10, f3_cut1 - 1)},
            {"nombre": "02b_socio_monologo_open", "preset": "socio_medium_open",   "inicio": f3_cut1, "fin": max(f3_cut1 + 10, f3_cut2 - 1)},
            {"nombre": "02c_socio_monologo_din", "preset": "socio_dolly_in",       "inicio": f3_cut2, "fin": f3_end_shot},
            {"nombre": "03_socio_cta_limpio",    "preset": "socio_cta_limpio",     "inicio": f4_ini,  "fin": total_frames},
        ])
        nla.extend([
            {"clip": gestos[0], "track": 1, "inicio": 1,               "fin": f1_end_shot + 8,  "blend_in": 4, "blend_out": 8, "extrapolation": "NOTHING"},
            {"clip": gestos[1], "track": 2, "inicio": f3_ini,          "fin": f3_cut1 + 8,      "blend_in": 8, "blend_out": 8, "extrapolation": "NOTHING"},
            {"clip": gestos[2], "track": 1, "inicio": f3_cut1,         "fin": f3_cut2 + 8,      "blend_in": 8, "blend_out": 8, "extrapolation": "NOTHING"},
            {"clip": gestos[3], "track": 2, "inicio": f3_cut2,         "fin": f3_s4 + 8,        "blend_in": 8, "blend_out": 8, "extrapolation": "NOTHING"},
            {"clip": gestos[4], "track": 1, "inicio": f3_s4,           "fin": f3_end_shot + 6,  "blend_in": 8, "blend_out": 8, "extrapolation": "NOTHING"},
            {"clip": gestos[5], "track": 2, "inicio": max(1, f4_ini - 4), "fin": total_frames + 4, "blend_in": 8, "blend_out": 0, "extrapolation": "HOLD_FORWARD"},
        ])

    lipsync_socio = [{"wav": d["wav"], "frame_inicio": d["frame_inicio"]} for d in dlg_tl if d["rol"] == "socio"]
    stills_export = {
        "f01_hook.jpg": min(total_frames, f1_ini + 22),
        "f03_monologo.jpg": min(total_frames, f3_cut1 + 26),
        "f04_cta.jpg": min(total_frames, total_frames - 24),
    }
    if d_cli is not None:
        stills_export["f02_cliente.jpg"] = min(total_frames, int(d_cli["frame_inicio"]) + 24)

    return {
        "fps": FPS,
        "formato": fmt,
        "total_s": t_total,
        "total_frames": total_frames,
        "tiene_llamada": tiene_llamada,
        "mostrar_telefono": mostrar_telefono,
        "frame_altavoz": _f(1.22) if mostrar_telefono else 999999,
        "ring_windows": [[2, 15], [17, 28]] if mostrar_telefono else [],
        "t_cta_ini": t_cta_ini,
        "vaso_brindis": {
            "activo": vaso_activo,
            "frame_inicio": f4_ini,
            "frame_ref": min(total_frames, f4_ini + 24),
        },
        "recorrido_socio": recorrido_socio,
        "dialogos": dlg_tl,
        "lipsync_socio": lipsync_socio,
        "cliente_telefono": {"wav": d_cli["wav"], "frame_inicio": d_cli["frame_inicio"]} if d_cli else None,
        "shots": shots,
        "nla": nla,
        "stills_export": stills_export,
    }


def generar_subtitulos_ass_episodio(
    timeline: dict[str, Any],
    dialogos: list[dict[str, Any]],
    out_ass: Path,
    *,
    titulo: str = "El Socio — Episodio 3D",
) -> Path:
    """Genera subtítulos ASS aprobados (`SocioNoir`/`SocioNoirAlto`/`ClienteTel`, `MarginR=175`, acento `#9E1B24`)."""
    t_cta_ini = float(timeline["t_cta_ini"])
    mapa_bloques = {d["id"]: d.get("bloques_sub") or [] for d in dialogos}

    header = f"""[Script Info]
Title: {titulo}
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: SocioNoir,Helvetica Neue,66,&H00ECF2F4,&H00241B9E,&H000D0B0B,&HA80B0B0D,-1,0,0,0,100,100,0.5,0,1,5.0,2.5,2,72,175,435,1
Style: SocioNoirAlto,Helvetica Neue,62,&H00ECF2F4,&H00241B9E,&H000D0B0B,&HA80B0B0D,-1,0,0,0,100,100,0.5,0,1,5.0,2.5,2,72,175,685,1
Style: ClienteTel,Helvetica Neue,56,&H00E3DBD5,&H00241B9E,&H000D0B0B,&HA80B0B0D,-1,-1,0,0,100,100,0.4,0,1,4.5,2.2,2,72,175,435,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lineas: list[str] = [header]

    for dlg in timeline["dialogos"]:
        did = dlg["id"]
        rol = dlg["rol"]
        t0 = float(dlg["t_ini"])
        dur = float(dlg["dur_s"])
        bloques = mapa_bloques.get(did, [])
        if not bloques:
            continue

        pesos = [max(3, len(re.sub(r"\s+", "", b[0]))) + (4 if ("..." in b[0] or "." in b[0]) else 0) for b in bloques]
        suma = float(sum(pesos)) or 1.0
        cursor = t0

        for idx_b, (bloque, peso) in enumerate(zip(bloques, pesos)):
            txt, kw = bloque[0], bloque[1]
            seg_d = dur * (peso / suma)
            s_ini = cursor
            s_fin = cursor + seg_d
            cursor = s_fin
            s_fin_vis = max(s_ini + 0.18, s_fin - (0.02 if idx_b < len(bloques) - 1 else 0.0))

            txt_fmt = txt
            if kw:
                pat = re.compile(rf"({re.escape(kw)})", re.IGNORECASE)
                # Rojo vino luminoso (#D82B36 sobre base #9E1B24) legible en oscuro
                if rol == "socio":
                    txt_fmt = pat.sub(r"{\\c&H362BD8&\\fscx108\\fscy108}\1{\\r}", txt_fmt, count=1)
                else:
                    txt_fmt = pat.sub(r"{\\c&H4235E2&\\b1}\1{\\r}", txt_fmt, count=1)

            if rol == "cliente":
                estilo = "ClienteTel"
                if idx_b == 0:
                    txt_fmt = r"{\fs36\c&H362BD8&\i0\b1}● ALTAVOZ{\r}\N" + txt_fmt
            else:
                estilo = "SocioNoirAlto" if s_fin_vis > t_cta_ini - 0.05 else "SocioNoir"

            lineas.append(
                f"Dialogue: 0,{render_piloto_ep01._fmt_ass_time(s_ini)},"
                f"{render_piloto_ep01._fmt_ass_time(s_fin_vis)},{estilo},,0,0,0,,{txt_fmt}\n"
            )

    out_ass.parent.mkdir(parents=True, exist_ok=True)
    out_ass.write_text("".join(lineas), encoding="utf-8")
    return out_ass


def _render_html_overlay_playwright(html_doc: str, out_png: Path) -> bool:
    """Usa Playwright ya instalado en VideoStudio/.venv (cero descargas nuevas)."""
    render_script = RENDER_VISUAL if RENDER_VISUAL.is_file() else RENDER_VISUAL_ALT
    if not (PLAYWRIGHT_PY.is_file() and render_script.is_file()):
        return False
    out_png.parent.mkdir(parents=True, exist_ok=True)
    html_path = out_png.with_suffix(".html")
    html_path.write_text(html_doc, encoding="utf-8")
    try:
        proc = subprocess.run(
            [str(PLAYWRIGHT_PY), str(render_script), str(html_path), str(out_png), "--preset", "reel-overlay"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=45, check=False,
        )
        return proc.returncode == 0 and out_png.is_file() and out_png.stat().st_size > 2000
    finally:
        html_path.unlink(missing_ok=True)


def generar_placa_cta_episodio(out_png: Path, remate_cta: dict[str, Any] | None = None) -> Path:
    """Genera la placa Art-Deco transparente 1080×1920 personalizada para el episodio."""
    rem = remate_cta or {}
    kicker = _html.escape(str(rem.get("cta_kicker") or "EL SOCIO · SISTEMA 24/7"))
    tit_base = _html.escape(str(rem.get("cta_titular") or "EL ENLACE ESTÁ"))
    tit_acento = _html.escape(str(rem.get("cta_titular_acento") or "EN MI PERFIL"))
    sub = _html.escape(str(rem.get("cta_subtitulo") or "Responde · Filtra · Agenda citas sin rogarte atención"))

    html_doc = f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1080px; height: 1920px; background: transparent; overflow: hidden;
    font-family: "Helvetica Neue", "Avenir Next", -apple-system, BlinkMacSystemFont, sans-serif;
  }}
  .cta-wrap {{
    position: absolute; left: 72px; right: 175px; bottom: 405px;
    padding: 28px 34px 26px 34px;
    background: linear-gradient(155deg, rgba(11, 11, 13, 0.92) 0%, rgba(18, 15, 19, 0.88) 100%);
    border: 2px solid rgba(244, 242, 236, 0.82);
    box-shadow: 0 22px 48px rgba(0, 0, 0, 0.72), inset 0 0 0 6px rgba(11, 11, 13, 0.92), inset 0 0 0 7.5px rgba(158, 27, 36, 0.85);
  }}
  .corner {{ position: absolute; width: 18px; height: 18px; border-color: #9E1B24; border-style: solid; }}
  .tl {{ top: -2px; left: -2px; border-width: 4px 0 0 4px; }}
  .tr {{ top: -2px; right: -2px; border-width: 4px 4px 0 0; }}
  .bl {{ bottom: -2px; left: -2px; border-width: 0 0 4px 4px; }}
  .br {{ bottom: -2px; right: -2px; border-width: 0 4px 4px 0; }}
  .kicker-row {{ display: flex; align-items: center; gap: 12px; margin-bottom: 10px; }}
  .dot {{ width: 10px; height: 10px; background: #C8242D; transform: rotate(45deg); flex-shrink: 0; }}
  .kicker {{ font-size: 21px; font-weight: 700; letter-spacing: 0.24em; color: #C5C9CE; text-transform: uppercase; }}
  .headline {{ font-size: 40px; font-weight: 800; letter-spacing: -0.02em; line-height: 1.08; color: #F4F2EC; margin-bottom: 12px; }}
  .headline span {{ color: #D82B36; }}
  .divider {{ height: 2px; width: 100%; background: linear-gradient(90deg, #9E1B24 0%, rgba(244, 242, 236, 0.35) 65%, transparent 100%); margin-bottom: 12px; }}
  .sub {{ font-size: 24px; font-weight: 500; letter-spacing: 0.03em; color: #C5C9CE; }}
</style>
</head>
<body>
  <div class="cta-wrap">
    <div class="corner tl"></div><div class="corner tr"></div>
    <div class="corner bl"></div><div class="corner br"></div>
    <div class="kicker-row"><div class="dot"></div><div class="kicker">{kicker}</div></div>
    <div class="headline">{tit_base} <span>{tit_acento}</span></div>
    <div class="divider"></div>
    <div class="sub">{sub}</div>
  </div>
</body>
</html>
"""
    if _render_html_overlay_playwright(html_doc, out_png):
        return out_png
    return render_piloto_ep01.generar_placa_cta_png(out_png)


def _resaltar_html(texto: str, palabra_clave: str) -> str:
    esc = _html.escape(texto)
    kw = _limpiar_espacios(palabra_clave)
    if not kw:
        return esc
    pat = re.compile(rf"({re.escape(_html.escape(kw))})", re.IGNORECASE)
    return pat.sub(r"<span>\1</span>", esc, count=1)


def _story_html_overlay(
    *,
    modo: str,
    kicker: str,
    titular: str,
    palabra_clave: str,
    cuerpo: str,
    pregunta_encuesta: str = "",
    opciones: list[str] | None = None,
    cta_principal: str = "",
    cta_sub: str = "",
) -> str:
    """Construye overlay Noir/Art-Deco transparente 1080×1920 con zonas seguras IG Stories (~255px arriba / ~310px abajo)."""
    tit_html = _resaltar_html(titular, palabra_clave)
    kicker_e = _html.escape(kicker)
    cuerpo_e = _html.escape(cuerpo)

    if modo == "encuesta":
        ops = [str(o) for o in (opciones or ["Sí, todos los días", "Ya lo tengo ordenado"])][:2]
        preg_e = _html.escape(pregunta_encuesta or "¿Te pasa en tu negocio?")
        op_a = _html.escape(ops[0])
        op_b = _html.escape(ops[1] if len(ops) > 1 else "Ya lo tengo ordenado")
        bloque_inferior = f"""
        <div class="card">
          <div class="corner tl"></div><div class="corner tr"></div>
          <div class="corner bl"></div><div class="corner br"></div>
          <div class="card-kicker">ENCUESTA RÁPIDA &middot; @ELSOCIOTUIA</div>
          <div class="poll-q">{preg_e}</div>
          <div class="poll-grid">
            <div class="poll-opt poll-a"><span class="opt-tag">A</span>{op_a}</div>
            <div class="poll-opt poll-b"><span class="opt-tag">B</span>{op_b}</div>
          </div>
          <div class="card-foot">{cuerpo_e}</div>
        </div>"""
    else:
        cta_p_e = _html.escape(cta_principal or "EL ENLACE ESTÁ EN MI PERFIL")
        cta_s_e = _html.escape(cta_sub or "O responde esta historia con tu caso")
        bloque_inferior = f"""
        <div class="card card-cta">
          <div class="corner tl"></div><div class="corner tr"></div>
          <div class="corner bl"></div><div class="corner br"></div>
          <div class="card-kicker">EL SOCIO &middot; @ELSOCIOTUIA</div>
          <div class="cta-main">{cta_p_e}</div>
          <div class="divider"></div>
          <div class="cta-sub">{cta_s_e}</div>
          <div class="cta-pill">TOCA EL PERFIL &middot; SIN ROGAR ATENCIÓN</div>
        </div>"""

    top_px = SAFE_STORY_CTA_TOP_PX if modo == "cta" else SAFE_STORY_TOP_PX
    headline_px = STORY_CTA_HEADLINE_PX if modo == "cta" else 62
    eyebrow_mb_px = 12 if modo == "cta" else 18
    rule_mt_px = 14 if modo == "cta" else 22

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1080px; height: 1920px; background: transparent; overflow: hidden;
    font-family: "Helvetica Neue", "Avenir Next", -apple-system, BlinkMacSystemFont, sans-serif;
  }}
  .scrim-top {{
    position: absolute; top: 0; left: 0; right: 0; height: 640px;
    background: linear-gradient(180deg, rgba(11, 11, 13, 0.90) 0%, rgba(11, 11, 13, 0.62) 64%, rgba(11, 11, 13, 0.0) 100%);
  }}
  .scrim-bot {{
    position: absolute; bottom: 0; left: 0; right: 0; height: 840px;
    background: linear-gradient(0deg, rgba(11, 11, 13, 0.94) 0%, rgba(11, 11, 13, 0.72) 56%, rgba(11, 11, 13, 0.0) 100%);
  }}
  .safe-top {{
    position: absolute; top: {top_px}px; left: {SAFE_STORY_SIDE_PX}px; right: {SAFE_STORY_SIDE_PX}px;
  }}
  .eyebrow-row {{ display: flex; align-items: center; gap: 14px; margin-bottom: {eyebrow_mb_px}px; }}
  .diamond {{ width: 12px; height: 12px; background: #9E1B24; transform: rotate(45deg); flex-shrink: 0; }}
  .eyebrow {{
    font-size: 22px; font-weight: 800; letter-spacing: 0.24em; color: #C5C9CE; text-transform: uppercase;
  }}
  .headline {{
    font-size: {headline_px}px; font-weight: 900; line-height: 1.07; letter-spacing: -0.025em;
    color: #F4F2EC; text-shadow: 0 8px 26px rgba(0, 0, 0, 0.85);
  }}
  .headline span {{ color: #D82B36; }}
  .rule-top {{
    margin-top: {rule_mt_px}px; height: 3px; width: 180px;
    background: linear-gradient(90deg, #9E1B24 0%, rgba(244, 242, 236, 0.45) 100%);
  }}
  .safe-bottom {{
    position: absolute; bottom: {SAFE_STORY_BOTTOM_PX}px; left: {SAFE_STORY_SIDE_PX}px; right: {SAFE_STORY_SIDE_PX}px;
  }}
  .card {{
    position: relative; padding: 34px 38px 32px 38px;
    background: linear-gradient(155deg, rgba(11, 11, 13, 0.93) 0%, rgba(20, 16, 21, 0.90) 100%);
    border: 2px solid rgba(244, 242, 236, 0.80);
    box-shadow: 0 26px 56px rgba(0, 0, 0, 0.78), inset 0 0 0 7px rgba(11, 11, 13, 0.92), inset 0 0 0 8.5px rgba(158, 27, 36, 0.88);
  }}
  .corner {{ position: absolute; width: 20px; height: 20px; border-color: #9E1B24; border-style: solid; }}
  .tl {{ top: -2px; left: -2px; border-width: 4px 0 0 4px; }}
  .tr {{ top: -2px; right: -2px; border-width: 4px 4px 0 0; }}
  .bl {{ bottom: -2px; left: -2px; border-width: 0 0 4px 4px; }}
  .br {{ bottom: -2px; right: -2px; border-width: 0 4px 4px 0; }}
  .card-kicker {{
    font-size: 20px; font-weight: 800; letter-spacing: 0.22em; color: #C5C9CE;
    text-transform: uppercase; margin-bottom: 14px;
  }}
  .poll-q {{ font-size: 36px; font-weight: 800; color: #F4F2EC; line-height: 1.15; margin-bottom: 22px; }}
  .poll-grid {{ display: flex; flex-direction: column; gap: 14px; margin-bottom: 18px; }}
  .poll-opt {{
    display: flex; align-items: center; gap: 16px; padding: 18px 22px;
    font-size: 28px; font-weight: 700; color: #F4F2EC;
    border: 1.5px solid rgba(244, 242, 236, 0.35); background: rgba(255, 255, 255, 0.04);
  }}
  .poll-a {{ border-color: rgba(216, 43, 54, 0.85); background: rgba(158, 27, 36, 0.22); }}
  .opt-tag {{
    display: inline-flex; align-items: center; justify-content: center;
    width: 38px; height: 38px; font-size: 22px; font-weight: 900;
    background: #9E1B24; color: #F4F2EC; flex-shrink: 0;
  }}
  .card-foot {{ font-size: 23px; font-weight: 500; color: #C5C9CE; line-height: 1.3; }}
  .cta-main {{ font-size: 42px; font-weight: 900; color: #F4F2EC; letter-spacing: -0.02em; line-height: 1.1; margin-bottom: 14px; }}
  .divider {{
    height: 2px; width: 100%; margin-bottom: 16px;
    background: linear-gradient(90deg, #9E1B24 0%, rgba(244, 242, 236, 0.35) 70%, transparent 100%);
  }}
  .cta-sub {{ font-size: 27px; font-weight: 500; color: #C5C9CE; line-height: 1.3; margin-bottom: 22px; }}
  .cta-pill {{
    display: inline-block; padding: 14px 26px; background: #9E1B24; color: #F4F2EC;
    font-size: 22px; font-weight: 800; letter-spacing: 0.14em; text-transform: uppercase;
  }}
</style>
</head>
<body>
  <div class="scrim-top"></div>
  <div class="scrim-bot"></div>
  <div class="safe-top">
    <div class="eyebrow-row"><div class="diamond"></div><div class="eyebrow">{kicker_e}</div></div>
    <div class="headline">{tit_html}</div>
    <div class="rule-top"></div>
  </div>
  <div class="safe-bottom">{bloque_inferior}</div>
</body>
</html>
"""


def _render_story_ffmpeg_fallback(
    frame_bg: Path,
    out_jpg: Path,
    *,
    kicker: str,
    titular: str,
    subtitulo: str,
    safe_top_px: int = SAFE_STORY_TOP_PX,
    headline_px: int = 62,
) -> bool:
    """Fallback 100% FFmpeg (0 dependencias externas) si Playwright/Pillow no están disponibles."""
    ff = hp_worker._ffmpeg_local()
    with tempfile.TemporaryDirectory(prefix="story_ff_") as tmp_s:
        ass_p = Path(tmp_s) / "story.ass"
        ass_txt = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Kicker,Helvetica Neue,28,&H00CEC9C5,&H00241B9E,&H000D0B0B,&HA00B0B0D,-1,0,0,0,100,100,3.0,0,1,3,1,8,72,72,{safe_top_px},1
Style: Titular,Helvetica Neue,{headline_px},&H00ECF2F4,&H00241B9E,&H000D0B0B,&HA00B0B0D,-1,0,0,0,100,100,0,0,1,5,2,8,72,72,{safe_top_px + 44},1
Style: Pie,Helvetica Neue,38,&H00ECF2F4,&H00241B9E,&H000D0B0B,&HC00B0B0D,-1,0,0,0,100,100,0.5,0,3,18,0,2,72,72,{SAFE_STORY_BOTTOM_PX + 20},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:05.00,Kicker,,0,0,0,,{kicker.upper()}
Dialogue: 0,0:00:00.00,0:00:05.00,Titular,,0,0,0,,{titular}
Dialogue: 0,0:00:00.00,0:00:05.00,Pie,,0,0,0,,{subtitulo}
"""
        ass_p.write_text(ass_txt, encoding="utf-8")
        ass_esc = str(ass_p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
        vf = (
            "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
            "drawbox=x=0:y=0:w=1080:h=540:color=#0B0B0D@0.58:t=fill,"
            "drawbox=x=0:y=1240:w=1080:h=680:color=#0B0B0D@0.68:t=fill,"
            f"ass='{ass_esc}'"
        )
        proc = subprocess.run(
            [ff, "-y", "-v", "error", "-i", str(frame_bg), "-vf", vf, "-frames:v", "1", "-q:v", "2", str(out_jpg)],
            capture_output=True, encoding="utf-8", errors="replace", timeout=30, check=False,
        )
        return proc.returncode == 0 and out_jpg.is_file()


def generar_stories_derivadas_3d(
    frame_hook_limpio: Path,
    frame_cta_limpio: Path,
    guion: dict[str, Any],
    out_dir: Path,
) -> dict[str, Any]:
    """Genera `story_01.jpg` (problema/encuesta) y `story_02.jpg` (CTA al perfil) sobre 2 frames limpios 3D ($0)."""
    out_local = Path(out_dir).expanduser().resolve()
    out_local.mkdir(parents=True, exist_ok=True)
    stories_cfg = guion.get("stories") or {}
    st1 = stories_cfg.get("story_01") or {}
    st2 = stories_cfg.get("story_02") or {}
    gancho_txt = _limpiar_espacios((guion.get("gancho") or {}).get("texto", ""))
    rem_cta = guion.get("remate_cta") or {}

    pie_st1_raw = _limpiar_espacios(str(st1.get("cuerpo") or ""))
    if not pie_st1_raw or "vota arriba" in pie_st1_raw.lower():
        pie_st1 = STORY_01_PIE_OFICIAL
    else:
        pie_st1 = pie_st1_raw

    specs = [
        (
            "story_01",
            frame_hook_limpio,
            out_local / "story_01.jpg",
            {
                "modo": "encuesta",
                "kicker": str(st1.get("kicker") or "EL SOCIO · DIAGNÓSTICO NOCTURNO"),
                "titular": str(st1.get("titular") or gancho_txt or "¿Tus clientes se enfrían esperando respuesta?"),
                "palabra_clave": str(st1.get("palabra_clave") or (guion.get("gancho") or {}).get("palabra_clave") or ""),
                "cuerpo": pie_st1,
                "pregunta_encuesta": str(st1.get("pregunta_encuesta") or "¿Cuántos leads se te pierden fuera de horario?"),
                "opciones": list(st1.get("opciones") or ["Demasiados cada semana", "Ya tengo sistema activo"]),
            },
        ),
        (
            "story_02",
            frame_cta_limpio,
            out_local / "story_02.jpg",
            {
                "modo": "cta",
                "kicker": str(st2.get("kicker") or "EL SOCIO · SISTEMA 24/7"),
                "titular": str(st2.get("titular") or "Deja de operar con libreta del pasado."),
                "palabra_clave": str(st2.get("palabra_clave") or rem_cta.get("palabra_clave") or "pasado"),
                "cuerpo": str(st2.get("cuerpo") or ""),
                "cta_principal": str(st2.get("cta_principal") or "EL ENLACE ESTÁ EN MI PERFIL"),
                "cta_sub": str(st2.get("cta_sub") or rem_cta.get("cta_subtitulo") or "Responde esta historia con tu caso y lo ordenamos."),
            },
        ),
    ]

    ff = hp_worker._ffmpeg_local()
    salida: dict[str, Any] = {"ok": True, "stories": {}, "motor": ""}

    for key, bg_frame, dst_jpg, cfg in specs:
        motor_usado = ""
        with tempfile.TemporaryDirectory(prefix=f"{key}_") as tmp_s:
            overlay_png = Path(tmp_s) / f"{key}_overlay.png"
            html_doc = _story_html_overlay(**cfg)
            if _render_html_overlay_playwright(html_doc, overlay_png):
                fc = (
                    "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920[bg];"
                    "[bg][1:v]overlay=0:0[out]"
                )
                proc = subprocess.run(
                    [
                        ff, "-y", "-v", "error",
                        "-i", str(bg_frame), "-i", str(overlay_png),
                        "-filter_complex", fc, "-map", "[out]",
                        "-frames:v", "1", "-q:v", "2", str(dst_jpg),
                    ],
                    capture_output=True, encoding="utf-8", errors="replace", timeout=30, check=False,
                )
                if proc.returncode == 0 and dst_jpg.is_file():
                    motor_usado = "playwright_noir_artdeco+ffmpeg"

        if not motor_usado:
            sub_fb = cfg.get("pregunta_encuesta") or cfg.get("cta_principal") or ""
            top_fb = SAFE_STORY_CTA_TOP_PX if cfg["modo"] == "cta" else SAFE_STORY_TOP_PX
            hl_fb = STORY_CTA_HEADLINE_PX if cfg["modo"] == "cta" else 62
            ok_fb = _render_story_ffmpeg_fallback(
                bg_frame, dst_jpg,
                kicker=cfg["kicker"], titular=cfg["titular"], subtitulo=sub_fb,
                safe_top_px=top_fb, headline_px=hl_fb,
            )
            if not ok_fb:
                salida["ok"] = False
                salida["error"] = f"No se pudo renderizar {key}"
                return salida
            motor_usado = "ffmpeg_ass_fallback"

        salida["motor"] = motor_usado
        salida["stories"][key] = {
            "archivo": str(dst_jpg),
            "frame_base": str(bg_frame),
            "modo": cfg["modo"],
            "titular": cfg["titular"],
            "pie": cfg.get("cuerpo") or "",
            "safe_top_px": SAFE_STORY_CTA_TOP_PX if cfg["modo"] == "cta" else SAFE_STORY_TOP_PX,
            "headline_px": STORY_CTA_HEADLINE_PX if cfg["modo"] == "cta" else 62,
            "safe_bottom_px": SAFE_STORY_BOTTOM_PX,
            "bytes": dst_jpg.stat().st_size,
        }

    return salida


def _mezclar_audio_episodio(timeline: dict[str, Any], voces_dir: Path, out_m4a: Path) -> dict[str, Any]:
    """Mezcla todas las voces del episodio + SFX + cama jazz-noir con sidechain ducking y master -14 LUFS."""
    ff = hp_worker._ffmpeg_local()
    dur_s = float(timeline["total_s"])
    t_cta = float(timeline["t_cta_ini"])
    tiene_llamada = bool(timeline.get("tiene_llamada"))
    d_mono = next((d for d in timeline["dialogos"] if d["id"] == "03_socio_monologo"), timeline["dialogos"][-2])
    t3_ini = float(d_mono["t_ini"])

    with tempfile.TemporaryDirectory(prefix="ep3d_audio_") as tmp_s:
        tmp = Path(tmp_s)
        sfx_wav = tmp / "sfx.wav"
        bed_wav = tmp / "bed.wav"
        voces_wav = tmp / "voces_mix.wav"

        n_total = int(round(dur_s * render_serie_socio.SR_MIX))
        sfx_buf = [0.0] * n_total
        if tiene_llamada:
            render_serie_socio._add_buf(sfx_buf, 0.06, render_serie_socio._sfx_ring(0.55), gain=0.52)
            render_serie_socio._add_buf(sfx_buf, 0.68, render_serie_socio._sfx_ring(0.46), gain=0.58)
            render_serie_socio._add_buf(sfx_buf, 1.22, render_serie_socio._sfx_click(0.10, 1080.0), gain=0.60)
        render_serie_socio._add_buf(sfx_buf, max(0.2, t3_ini - 0.14), render_serie_socio._sfx_click(0.08, 320.0), gain=0.26)
        render_serie_socio._add_buf(sfx_buf, t_cta, render_serie_socio._sfx_click(0.07, 740.0), gain=0.22)

        dummy_sfx = tmp / "dummy_sfx.wav"
        render_serie_socio._generar_cama_jazz_noir_y_sfx(
            dummy_sfx, bed_wav, dur_s,
            {"descolgar": 1.22 if tiene_llamada else 99.0, "whip_e2": 99.0, "sello_94": 99.0,
             "vaso_thud": 99.0, "sprint": 99.0, "palanca": 99.0, "campana_3": 99.0, "hielos": 99.0},
        )
        pcm = array.array("h", (max(-32767, min(32767, int(v * 32000.0))) for v in sfx_buf))
        with wave.open(str(sfx_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(render_serie_socio.SR_MIX)
            wf.writeframes(pcm.tobytes())

        cmd_v = [ff, "-y", "-v", "error"]
        f_parts: list[str] = []
        v_labels: list[str] = []
        for idx, dlg in enumerate(timeline["dialogos"]):
            wp = voces_dir / dlg["wav"]
            cmd_v += ["-i", str(wp)]
            ms = int(round(float(dlg["t_ini"]) * 1000.0))
            gain = 1.05 if dlg["rol"] == "socio" else 0.94
            f_parts.append(f"[{idx}:a]adelay={ms}|{ms},volume={gain:.2f}[v{idx}]")
            v_labels.append(f"[v{idx}]")
        f_parts.append(
            f"{''.join(v_labels)}amix=inputs={len(v_labels)}:duration=longest:normalize=0,"
            f"apad=whole_dur={dur_s:.3f},atrim=0:{dur_s:.3f}[vmix]"
        )
        subprocess.run(
            cmd_v + ["-filter_complex", ";".join(f_parts), "-map", "[vmix]",
                     "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(voces_wav)],
            check=True, capture_output=True, timeout=45,
        )

        fc_master = (
            f"[0:a]volume=0.19,volume=+3.5dB,afade=t=in:st=0:d=0.35,afade=t=out:st={max(0.5, dur_s - 1.2):.3f}:d=1.2[bed];"
            "[2:a]asplit=2[v_main][v_sc];"
            "[bed][v_sc]sidechaincompress=threshold=0.015:ratio=6:attack=45:release=360:makeup=1[bed_duck];"
            "[1:a]volume=0.82[sfx];"
            "[bed_duck][sfx][v_main]amix=inputs=3:duration=first:normalize=0,"
            "loudnorm=I=-14:TP=-1.0:LRA=9[out]"
        )
        subprocess.run(
            [
                ff, "-y", "-v", "error",
                "-i", str(bed_wav), "-i", str(sfx_wav), "-i", str(voces_wav),
                "-filter_complex", fc_master, "-map", "[out]",
                "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k", str(out_m4a),
            ],
            check=True, capture_output=True, timeout=60,
        )
    return {"ok": True, "audio_m4a": str(out_m4a), "dur_s": dur_s}


def producir_episodio_3d(
    guion: dict[str, Any],
    out_dir: Path,
    *,
    samples: int = 6,
    regenerar_voces: bool = False,
    historial_formatos: list[str] | None = None,
    historial_textos: list[str] | None = None,
) -> dict[str, Any]:
    """Ejecuta el pipeline 3D completo en HP GPU (`D:\\ElSocioWorker`) + mezcla -14 LUFS + ASS + 2 Stories derivadas."""
    t0 = time.monotonic()
    ok_g, errs_g = validar_guion_estructurado(
        guion, historial_formatos=historial_formatos, historial_textos=historial_textos,
    )
    if not ok_g:
        return {"ok": False, "motivo": "Guion rechazado por guardas: " + "; ".join(errs_g)}

    out_local = Path(out_dir).expanduser().resolve()
    out_local.mkdir(parents=True, exist_ok=True)
    ep_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(guion.get("episodio_id") or "episodio_socio")).strip("_") or "episodio_socio"
    formato = str(guion.get("formato") or "monologo_directo").strip().lower()
    voces_dir = out_local / "voces"

    if not hp_worker.hp_disponible(timeout=2.0):
        return {"ok": False, "motivo": "HP GPU apagada o inaccesible por SSH."}

    bins = hp_worker._detectar_herramientas_remotas()
    blender_exe = bins.get("blender", "")
    ffmpeg_exe = bins.get("ffmpeg", "")
    if not blender_exe or not ffmpeg_exe:
        return {"ok": False, "motivo": f"Faltan binarios en D:\\ElSocioWorker ({bins})"}

    # 1) Diálogos, voces ($0) y timeline 24 fps adaptado al formato
    dialogos = _dialogos_desde_guion(guion)
    voces = sintetizar_voces_episodio(dialogos, voces_dir, regenerar=regenerar_voces)
    timeline = construir_timeline_episodio(dialogos, voces, formato=formato, guion=guion)
    tl_local = out_local / "timeline.json"
    tl_local.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2) Subtítulos `.ass` + Placa CTA Art-Deco + Mezcla -14 LUFS
    ass_local = generar_subtitulos_ass_episodio(
        timeline, dialogos, out_local / f"{ep_id}.ass", titulo=str(guion.get("titulo") or ep_id),
    )
    cta_png = generar_placa_cta_episodio(out_local / "placa_cta_artdeco.png", guion.get("remate_cta"))
    audio_m4a = out_local / f".{ep_id}_audio.m4a"
    _mezclar_audio_episodio(timeline, voces_dir, audio_m4a)

    # 3) Subir escena + rig + timeline + WAVs a D:\ElSocioWorker (0 escrituras en C:)
    job_id = f"{ep_id}_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    job_win = f"{hp_worker.BLENDER_JOBS_WIN}\\{job_id}"
    job_scp = f"D:/ElSocioWorker/blender_jobs/{job_id}"

    ok_mk, c_pre_out, err_mk = hp_worker._ssh_ps(
        f"New-Item -ItemType Directory -Force -Path '{job_win}','{job_win}\\frames' | Out-Null; "
        f"$cFree = (Get-PSDrive C).Free; Write-Output \"C_FREE_PRE=$cFree\"",
        timeout=15,
    )
    if not ok_mk:
        return {"ok": False, "motivo": f"No se pudo crear carpeta remota en D:\\ElSocioWorker: {err_mk}"}

    archivos_subir = [
        (BLENDER_PILOTO, "blender_piloto_ep01.py"),
        (BLENDER_SET1, "blender_terraza_noir.py"),
        (RIG_SCRIPT, "blender_socio_rig.py"),
        (tl_local, "timeline.json"),
    ]
    for dlg in timeline["dialogos"]:
        archivos_subir.append((voces_dir / dlg["wav"], dlg["wav"]))

    for src_f, dst_name in archivos_subir:
        up = subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", str(src_f), f"{hp_worker.HP_HOST}:{job_scp}/{dst_name}"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=45, check=False,
        )
        if up.returncode != 0:
            return {"ok": False, "motivo": f"Error scp subiendo {dst_name}: {(up.stderr or up.stdout)[:200]}"}

    ps_run = rf"""
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
$root = "D:\ElSocioWorker"
$env:TEMP = "$root\tmp"
$env:TMP = "$root\tmp"
$env:LOCALAPPDATA = "$root\cache"
$env:APPDATA = "$root\cache"

$job = "{job_win}"
$sw = [System.Diagnostics.Stopwatch]::StartNew()
& "{blender_exe}" -b -P "$job\blender_piloto_ep01.py" -- --out "$job" --timeline "$job\timeline.json" --samples {int(samples)}
$rcB = $LASTEXITCODE
$sw.Stop()
$renderSec = [math]::Round($sw.Elapsed.TotalSeconds, 2)
if ($rcB -ne 0) {{ Write-Error "Blender fallo con codigo $rcB"; exit $rcB }}

$vramPost = (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1).Trim()
$cFreePost = (Get-PSDrive C).Free

$vf = "{render_piloto_ep01.FILTRO_CINE_NOIR}"
& "{ffmpeg_exe}" -y -v error -framerate {FPS} -i "$job\frames\frame_%04d.png" -vf $vf -c:v libx264 -crf 17 -pix_fmt yuv420p -movflags +faststart "$job\episodio_raw.mp4"
if ($LASTEXITCODE -ne 0) {{ Write-Error "FFmpeg fallo codificando raw"; exit $LASTEXITCODE }}

Write-Output "HP_EP3D_OK|render_s=$renderSec|vram_post_mb=$vramPost|c_free_post=$cFreePost"
"""
    ps_local = out_local / f".{job_id}.ps1"
    ps_local.write_text(ps_run, encoding="utf-8")
    try:
        subprocess.run(
            ["scp", "-q", "-o", "BatchMode=yes", str(ps_local), f"{hp_worker.HP_HOST}:{job_scp}/run_ep3d.ps1"],
            capture_output=True, encoding="utf-8", errors="replace", timeout=30, check=True,
        )
    finally:
        ps_local.unlink(missing_ok=True)

    ok_r, out_r, err_r = hp_worker._ssh(
        f'powershell -NoProfile -ExecutionPolicy Bypass -File "{job_win}\\run_ep3d.ps1"',
        timeout=1500,
    )
    if not ok_r or "HP_EP3D_OK" not in out_r:
        hp_worker._ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)
        return {
            "ok": False,
            "motivo": "Falló render Blender 3D en HP GPU",
            "stderr": (err_r or out_r)[-1000:],
        }

    render_s = 0.0
    vram_post_mb = ""
    c_free_post = ""
    rig_info: dict[str, Any] = {}
    for ln in out_r.splitlines():
        if ln.startswith("HP_EP3D_OK|"):
            for p in ln.split("|")[1:]:
                if p.startswith("render_s="):
                    try:
                        render_s = float(p.split("=", 1)[1].strip())
                    except ValueError:
                        pass
                elif p.startswith("vram_post_mb="):
                    vram_post_mb = p.split("=", 1)[1].strip()
                elif p.startswith("c_free_post="):
                    c_free_post = p.split("=", 1)[1].strip()
        elif ln.startswith("PILOTO_RIG_OK|"):
            try:
                rig_info = json.loads(ln.split("|", 1)[1])
            except Exception:
                pass

    raw_mp4 = out_local / f".{ep_id}_raw.mp4"
    subprocess.run(
        ["scp", "-q", "-o", "BatchMode=yes", f"{hp_worker.HP_HOST}:{job_scp}/episodio_raw.mp4", str(raw_mp4)],
        capture_output=True, encoding="utf-8", errors="replace", timeout=180, check=True,
    )
    hp_worker._ssh_ps(f"Remove-Item -Force -Recurse -ErrorAction SilentlyContinue '{job_win}'", timeout=15)

    # 4) Extraer frames LIMPIOS (sin subs/CTA) y componer MP4 final
    ff = hp_worker._ffmpeg_local()
    clean_hook = out_local / "clean_f_hook.jpg"
    clean_mid = out_local / "clean_f_mid.jpg"
    clean_cta = out_local / "clean_f_cta.jpg"
    sorbo_jpg = out_local / "f_sorbo_pico.jpg"

    stills_map = dict(timeline.get("stills_export") or {})
    f_hook = int(stills_map.get("f01_hook.jpg", 32))
    f_mid = int(stills_map.get("f03_monologo.jpg", max(1, int(timeline["total_frames"]) // 2)))
    f_cta = int(stills_map.get("f04_cta.jpg", max(1, int(timeline["total_frames"]) - 24)))
    vaso_activo = bool((timeline.get("vaso_brindis") or {}).get("activo", False))
    extracciones: list[tuple[Path, int]] = [(clean_hook, f_hook), (clean_mid, f_mid), (clean_cta, f_cta)]
    f_pico: int | None = None
    if vaso_activo:
        vaso_rig = rig_info.get("vaso_brindis") or {}
        f_pico = int(vaso_rig.get("frame_pico_sorbo") or ((timeline.get("vaso_brindis") or {}).get("frame_inicio", 1) + 92))
        f_pico = max(1, min(int(timeline["total_frames"]), f_pico))
        extracciones.append((sorbo_jpg, f_pico))

    for dst_f, f_num in extracciones:
        t_st = max(0.0, (int(f_num) - 1) / float(FPS))
        subprocess.run(
            [ff, "-y", "-v", "error", "-ss", f"{t_st:.3f}", "-i", str(raw_mp4), "-frames:v", "1", "-q:v", "2", str(dst_f)],
            check=True, capture_output=True, timeout=30,
        )

    final_mp4 = out_local / f"{ep_id}.mp4"
    t_cta = float(timeline["t_cta_ini"])
    dur_s = float(timeline["total_s"])
    ass_esc = str(ass_local).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
    fc_video = (
        f"[0:v]ass='{ass_esc}'[vsub];"
        f"[1:v]format=rgba,fade=t=in:st={t_cta:.3f}:d=0.35:alpha=1[cta];"
        f"[vsub][cta]overlay=0:0:enable='gte(t,{t_cta:.3f})'[vout]"
    )
    subprocess.run(
        [
            ff, "-y", "-v", "error",
            "-i", str(raw_mp4),
            "-framerate", str(FPS), "-loop", "1", "-t", f"{dur_s:.3f}", "-i", str(cta_png),
            "-i", str(audio_m4a),
            "-filter_complex", fc_video,
            "-map", "[vout]", "-map", "2:a",
            "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(final_mp4),
        ],
        check=True, capture_output=True, timeout=420,
    )
    raw_mp4.unlink(missing_ok=True)
    audio_m4a.unlink(missing_ok=True)

    # 5) Generar las 2 Stories diarias derivadas desde los 2 frames limpios ($0)
    res_stories = generar_stories_derivadas_3d(clean_hook, clean_cta, guion, out_local)
    c_free_pre = ""
    for ln in (c_pre_out or "").splitlines():
        if ln.startswith("C_FREE_PRE="):
            c_free_pre = ln.split("=", 1)[1].strip()

    clean_frames_out: dict[str, str] = {"hook": str(clean_hook), "mid": str(clean_mid), "cta": str(clean_cta)}
    if vaso_activo and sorbo_jpg.is_file():
        clean_frames_out["sorbo_pico"] = str(sorbo_jpg)

    return {
        "ok": final_mp4.is_file() and bool(res_stories.get("ok")),
        "motor": "hp_gpu_blender_eevee_next_v2",
        "episodio_id": ep_id,
        "guion_id": str(guion.get("guion_id") or ep_id),
        "formato": formato,
        "mostrar_telefono": bool(timeline.get("mostrar_telefono", False)),
        "vaso_brindis_activo": vaso_activo,
        "mp4": str(final_mp4),
        "frames": int(timeline["total_frames"]),
        "fps": FPS,
        "duracion_video_s": dur_s,
        "render_blender_s": render_s,
        "duracion_total_s": round(time.monotonic() - t0, 2),
        "vram_post_proceso_mb": vram_post_mb,
        "c_drive_pre_bytes": c_free_pre,
        "c_drive_post_bytes": c_free_post,
        "subtitulos_ass": str(ass_local),
        "placa_cta_png": str(cta_png),
        "clean_frames": clean_frames_out,
        "frame_pico_sorbo": f_pico,
        "stories": res_stories.get("stories") or {},
        "stories_motor": res_stories.get("motor", ""),
        "voces": {k: {"dur_s": v["dur_s"], "origen": v.get("origen", v.get("voz", ""))} for k, v in voces.items()},
        "rig_info": rig_info,
        "publicado": False,
    }
