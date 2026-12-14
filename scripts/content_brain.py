#!/usr/bin/env python3
"""Cerebro autónomo de contenido de El Socio (Reels + Post + Historias). Solo Python stdlib.

Piensa y planifica el movimiento orgánico diario (por defecto: 2 Reels verticales
con voz humana + 1 Post + 2 Historias = 5 piezas/día), basándose en:
  - `contexto/identidad.md` + `contexto/MODO_TRABAJO.md`
  - `contexto/guia-estilo-video.md` + `redes/FRASES.md`
  - las skills de calidad (`humanizer`, `psicologia-y-estatus`, `editor-implacable`)
  - dolores reales de `nichos/*.md` (recortados sin precios en código)
  - aprendizaje real en `contexto/RESULTADOS_MERCADO.md`
  - dudas reales recibidas en `landing_messages` y `processed_replies` (sin PII)
  - ganchos ya usados en `content_queue` (prohibido repetir)

Reglas duras en código:
  1. Comparte el MISMO tope diario de USD (`SALES_AGENT_MAX_DAILY_USD`, 0.50 USD)
     que `sales_agent.py` en `agent_log`. Vender SIEMPRE va primero que publicar:
     protege una reserva exclusiva para ventas (`CONTENT_SALES_RESERVE_USD`) y un
     sub-tope propio de contenido (`CONTENT_MAX_DAILY_USD`).
  2. Cuota diaria configurable por tipo (`CONTENT_DAILY_VIDEOS=2`,
     `CONTENT_DAILY_POSTS=1`, `CONTENT_DAILY_STORIES=2`) y total (`CONTENT_MAX_DAILY_PIECES`).
     Cuando faltan varias piezas del día, genera el lote completo en UNA sola llamada
     con prompt caching `ephemeral` para cuidar al máximo cada centavo.
  3. Toda pieza pasa por `content_manager.revisar_pieza()` (`revisar_guarda_precios`)
     en código antes de entrar a la BD (máx. 2 turnos si requiere autocorrección).
  4. En `--dry-run` no gasta ni un token, no toca la BD y no renderiza.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import autopilot_dispatcher  # noqa: E402
import casos  # noqa: E402
import content_manager
import llm_router  # noqa: E402
import reel_plan
import reel_visual  # noqa: E402
import database  # noqa: E402
import ig_publisher  # noqa: E402
import sales_agent  # noqa: E402

GUIA_VIDEO_FILE = PROJECT_ROOT / "contexto" / "guia-estilo-video.md"
VIRAL_PLAYBOOK_FILE = PROJECT_ROOT / "contexto" / "viral_playbook.md"
FRASES_FILE = PROJECT_ROOT / "redes" / "FRASES.md"
RESULTADOS_FILE = PROJECT_ROOT / "contexto" / "RESULTADOS_MERCADO.md"

MAX_TURNOS_CONTENIDO = 2
# 1600 daba para un guion con el storyboard en casillas tipadas. Desde que el storyboard viaja
# como TEXTO JSON (ver `planos` en `_PROPIEDADES_PIEZA`) ocupa bastante más —las comillas y las
# llaves son tokens— y el 2026-11-30 la primera pieza del ensayo se cortó en `stop=max_tokens`:
# 0,1370 USD pagados por una respuesta a medias. Es exactamente lo que ya le había pasado al
# plan diario el 25-nov, y la lección es la misma: un tope alto NO cuesta más (solo se paga lo
# que el modelo escribe de verdad) y evita pagar dos veces por lo mismo.
MAX_TOKENS_CONTENIDO = 4000
# 4400 era justo el largo de un mix completo con carrusel: el 2026-11-25 la respuesta se cortó
# en `stop=max_tokens` y se pagaron 0.1111 USD por un plan inservible (más el reintento). Un tope
# alto no cuesta más —solo se paga lo que el modelo escribe— y evita pagar por respuestas a medias.
# Medido el 2026-12-01 contra los storyboards reales de `guiones.json`: una pieza completa
# ocupa 345-516 tokens. Las dos tandas de reel de esa corrida se fueron a 8000 cada una —18
# veces lo que la pieza necesita— y se cortaron sin entregar nada, a 0.11 USD por intento.
# Un techo alto no hace que quepa: hace que el desborde salga caro. Con el techo bajo, los
# dos reels salieron a la primera en 2732 tokens — justo al borde de 3000, así que queda en
# 4000: aire para una pieza buena y un desborde que cuesta 0.06 USD en vez de 0.11.
MAX_TOKENS_PLAN_DIARIO = 4000

# El 2026-12-01 pedir las 6 piezas del día en UNA llamada se cortó en `stop=max_tokens`,
# no dejó ni una pieza válida y costó 0.2255 USD — la mitad del tope diario del motor, por
# nada; el reintento se montó encima de la respuesta truncada y pagó otros 0.0424. Subir el
# tope de tokens solo agranda el desperdicio: lo que no cabe es la tanda. Un Reel trae
# storyboard completo (un plano por frase), así que se pide solo; las piezas ligeras van de
# a tres. Cada tanda arranca con su propia conversación.
PIEZAS_LIGERAS_POR_TANDA = 3
# Cada tanda tiene su propio reintento: con un cupo compartido, dos reels que se desbordan
# se comían las 6 llamadas y la última historia no llegaba a pedirse nunca (01-dic).
MAX_INTENTOS_POR_TANDA = 2
MAX_LLAMADAS_LOTE_DIARIO = 10


def _piezas_del_bloque(bloque: dict) -> list:
    """Las piezas del `tool_use`, vengan como objetos o como texto JSON.

    `strict` fija el esquema, no el tipo de lo que el modelo serializa: el 2026-12-01 mandó
    cada pieza como una cadena JSON y el lote reventó con AttributeError DESPUÉS de pagar
    la llamada (0.1672 USD). Lo mismo que ya pasaba con el storyboard: se parsea, no se cae.
    """
    crudas = (bloque.get("input") or {}).get("piezas") or []
    if isinstance(crudas, str):
        try:
            crudas = json.loads(crudas)
        except (ValueError, TypeError):
            return []
    if not isinstance(crudas, list):
        return []
    salida = []
    for item in crudas:
        if isinstance(item, str):
            try:
                item = json.loads(item)
            except (ValueError, TypeError):
                pass
        salida.append(item)
    return salida


def _partir_tanda(pendientes: list[str], *, ya_rescatada: bool = False) -> list[dict]:
    """Lo que no cupo, en tandas más chicas — y solo cuando partirlo cambia algo.

    Medido contra `agent_log`: los 8 cortes en `max_tokens` desde el 25-nov costaron 0,89 USD
    y dejaron 0 piezas. Un reel válido ocupa 1.231-3.551 tokens de salida con techo en 4.000,
    así que lo que se desborda es el storyboard; pedir MENOS piezas es lo único que de verdad
    hace que quepa (subir el techo solo encarece el desborde, medido el 01-dic a 8.000).

    Dos límites para que el rescate no cueste más que la pérdida: una tanda de UNA pieza no se
    parte (volver a pedir lo mismo es una moneda al aire a 0,06 USD el tiro — ese turno se lo
    queda la segunda ronda, que al menos llega con el estado de la corrida), y una tanda que ya
    nació de un rescate no se vuelve a partir.
    """
    if len(pendientes) <= 1 or ya_rescatada:
        return []
    mitad = len(pendientes) // 2
    return [{"tipos": pendientes[:mitad], "breve": False, "rescatada": True},
            {"tipos": pendientes[mitad:], "breve": False, "rescatada": True}]


def _recordatorio_de_estado(escenas_usadas: set[str], ganchos: set[str],
                            nichos_video: set[str], pendientes: list[str]) -> str:
    """Qué está quemado AHORA MISMO, para el mensaje de reintento.

    El reintento decía solo "sin repetir ganchos" y el modelo volvía a repetir: no sabía
    cuáles ni qué escenas quedaban libres. El 2026-12-04 cuatro llamadas seguidas murieron
    así (0,145 USD) y el segundo reel del día no se escribió nunca.
    """
    libres = [e for e in content_manager.ESCENAS if e not in escenas_usadas]
    trozos: list[str] = []
    if libres and escenas_usadas:
        trozos.append("Escenas que quedan LIBRES hoy: " + ", ".join(libres)
                      + " (ya se usaron " + ", ".join(sorted(escenas_usadas)) + ": no las repitas).")
    elif libres:
        trozos.append("Escenas disponibles: " + ", ".join(libres) + ".")
    else:
        trozos.append("Ya se usaron las " + str(len(content_manager.ESCENAS))
                      + " escenas hoy: para esta pieza SÍ puedes repetir una.")
    if ganchos:
        trozos.append("Ganchos ya quemados (ni repetirlos ni parecérseles; cambia la IDEA, no las "
                      "palabras de alrededor): " + " | ".join(sorted(ganchos)[:12]) + ".")
    if nichos_video and "video" in pendientes:
        trozos.append("Nichos que NO puede usar un REEL: " + ", ".join(sorted(nichos_video)) + ".")
    return " ".join(trozos)


def _tipos_faltantes(objetivo: list[str], aceptadas: list[dict]) -> list[str]:
    """Los tipos del día que todavía no tienen pieza, contando lo ya aceptado en la corrida."""
    restan: dict[str, int] = {}
    for t in objetivo:
        restan[t] = restan.get(t, 0) + 1
    for a in aceptadas:
        t = str(a.get("tipo") or "")
        if restan.get(t, 0) > 0:
            restan[t] -= 1
    faltan: list[str] = []
    for t in ("video", "historia", "post", "carrusel"):
        faltan.extend([t] * max(0, restan.get(t, 0)))
    return faltan


def _tandas_de_piezas(faltantes: list[str]) -> list[list[str]]:
    """Reparte el mix del día en tandas que sí caben en una respuesta del modelo."""
    videos = [t for t in faltantes if t == "video"]
    ligeras = [t for t in faltantes if t != "video"]
    tandas: list[list[str]] = [[v] for v in videos]
    for i in range(0, len(ligeras), PIEZAS_LIGERAS_POR_TANDA):
        tandas.append(ligeras[i:i + PIEZAS_LIGERAS_POR_TANDA])
    return tandas
DIAS_SIN_REPETIR_TEMA_VIDEO = 20

DEFAULT_DAILY_VIDEOS = 2
DEFAULT_DAILY_POSTS = 1
DEFAULT_DAILY_STORIES = 2
DEFAULT_DAILY_CAROUSELS = 1

_PROPIEDADES_PIEZA = {
    "tipo": {
        "type": "string",
        "enum": ["video", "post", "historia", "carrusel"],
        "description": (
            "Formato de la pieza ('video' = Reel 1080x1920 de 14-22 s con voz humana y escena "
            "isométrica; 'post' = imagen 1080x1350 de frase contundente; 'historia' = vertical "
            "1080x1920 directa para Stories; 'carrusel' = varias láminas 1080x1350 que se deslizan: "
            "portada con el gancho, una idea por lámina y lámina de cierre)."
        ),
    },
    "nicho": {
        "type": "string",
        "description": "Nicho al que habla (ej. 'general', 'fichas-tecnicas-ropa', 'modelado-3d-espacios', 'ecommerce-catalogo-visual', 'automatizacion-agencias-estudios').",
    },
    "gancho": {
        "type": "string",
        "description": "Frase inicial de contraste o verdad incómoda (máx 12 palabras, cero cifras, presente desde el frame 1).",
    },
    "bloques": {
        "type": "array",
        "items": {"type": "string"},
        "description": (
            "Para 'video' (Reel): frases habladas cortas y 100% claras que desarrollen UNA sola "
            "historia de principio a fin: (1) qué pasa mal hoy en ese negocio, (2) qué hace o "
            "entrega El Socio en concreto para resolverlo y (3) qué gana el dueño. El último "
            "elemento de `bloques` ES el cierre hablado. CUÁNTOS bloques y cuántas palabras EN "
            "TOTAL lo manda el `ritmo` del plan, y el código rechaza la pieza si se pasa: "
            + reel_plan.texto_presupuesto() + " "
            "Para 'historia': 1 o 2 frases breves de apoyo. Para 'post': lista vacía []. "
            "Para 'carrusel': de 3 a 6 láminas (una idea por lámina, 8 a 22 palabras cada una), en orden: "
            "el error común, lo que cuesta en tiempo/clientes, el giro, cómo se resuelve paso a paso y cómo queda resuelto."
        ),
    },
    "cierre": {
        "type": "string",
        "description": (
            "Para 'video' el cierre hablado ya va como último elemento de `bloques` según el tipo "
            "de cierre del plan (deja aquí una frase breve o vacía; nunca 'link en bio'). Para "
            "'historia': invitación a responder ('Responde esta historia con tu caso'). Para "
            "'carrusel': la última lámina, invitación corta a escribir por mensaje directo con su caso."
        ),
    },
    "caption": {
        "type": "string",
        "description": "Texto del pie de publicación en Instagram (2 a 4 líneas directas, sin hashtags basura ni cifras).",
    },
    "escena": {
        "type": "string",
        "enum": list(content_manager.ESCENAS),
        "description": "Escena isométrica para el Reel ('contraste', 'flujo', 'espacio3d', 'agenda').",
    },
    "etiquetas": {
        "type": "array",
        "items": {"type": "string"},
        "description": "De 2 a 4 etiquetas cortas (máx 18 caracteres cada una, cero números) para los tooltips/estados de la escena.",
    },
    "formato": {
        "type": "string",
        "enum": list(content_manager.FORMATOS_EN_ROTACION),
        "description": (
            "SOLO para 'video'. Hoy hay un único motor: 'socio'. No elige el look: el look lo "
            "decide el PLAN que viene en el contexto de esta pieza, y tú escribes el guion y el "
            "storyboard para ese plan."
        ),
    },
    # EL STORYBOARD VIAJA COMO TEXTO JSON, no como casillas tipadas.
    #
    # Iba como un array de objetos con un campo por cada cosa que puede verse en cualquier
    # vista: 37 campos opcionales, y sumados a los de la pieza daban 40. La API los cuenta y
    # los corta en 24 — `Schemas contains too many optional parameters`, HTTP 400 en cada
    # intento. El pipeline automático no habría escrito una sola pieza.
    #
    # Recortar el vocabulario no era opción: el vocabulario es justo lo que impide las escenas
    # vacías. Así que el storyboard entero va en un campo de texto y lo valida
    # `reel_visual.normalizar_plano`, que ya era el portero estricto. La tabla de campos se
    # genera del mismo esquema de siempre, así que no hay dos listas que se desincronicen.
    "planos": {
        "type": "string",
        "description": (
            "SOLO para 'video'. EL STORYBOARD, y es obligatorio: un ARRAY JSON (texto plano, sin "
            "```json alrededor) con UN objeto por frase, en el mismo orden (gancho, cada bloque, "
            "y el cierre). Cada plano dice QUÉ SE VE y CÓMO SE MUEVE mientras la voz dice esa "
            "frase exacta. Si una frase no tiene nada que enseñar, REESCRIBE LA FRASE: no hay "
            "escenas vacías ni relleno. Para 'post', 'historia' y 'carrusel': \"[]\".\n"
            "Campos de cada objeto:\n" + reel_visual.guia_plano_texto()
        ),
    },
    "remate": {
        "type": "string",
        "description": (
            "SOLO para 'video'. La línea que queda escrita en la tarjeta final, corta y de marca "
            "(máx 60 caracteres). Nunca 'link en bio' ni 'comenta', ni cifras."
        ),
    },
}

# `planos` iba descrito como "EL STORYBOARD, y es obligatorio" en prosa pero fuera de
# `required`: con `strict` eso significa que el modelo PUEDE omitirlo, y lo omitía. Dos veces
# el 2026-12-01 ("hay 5 frases y 0 planos") a 0,11-0,15 USD la llamada tirada. Una regla en el
# texto se diluye; en `required` la hace cumplir la API. Para las piezas que no son Reel, su
# propia descripción ya dice que va "[]", así que exigirlo no les cambia nada.
_CAMPOS_REQUERIDOS_PIEZA = [
    "tipo", "nicho", "gancho", "bloques", "cierre", "caption", "escena", "etiquetas", "planos"
]

# ------------------------------------------------------------------ cascada $0 (sin tool_use)
#
# `claude -p` / `agy -p` / Qwen HP no tienen tool_use forzado como la API de Anthropic, así que
# para pedirles la misma pieza hay que describir el esquema en el propio prompt y validar el
# JSON a mano en Python. La validación es la MISMA `_validar_propuesta` que usa el camino
# pagado: ninguna guarda (precios, cifras, ganchos repetidos, escenas repetidas, storyboard) se
# relaja por venir de un motor gratis.

def _formato_json_desde_esquema(propiedades: dict, requeridos: list[str]) -> str:
    """Convierte un `input_schema` de tool_use en instrucciones de JSON plano para prompt."""
    partes = ["Responde ÚNICAMENTE con un objeto JSON válido (sin ```, sin texto antes ni después) "
              "con EXACTAMENTE estas claves:"]
    for clave in requeridos:
        spec = propiedades.get(clave) or {}
        if spec.get("type") == "array":
            tipo_txt = f"array de {(spec.get('items') or {}).get('type', 'string')}"
        else:
            tipo_txt = str(spec.get("type") or "string")
        enum = spec.get("enum")
        enum_txt = f" (valores permitidos: {', '.join(str(e) for e in enum)})" if enum else ""
        desc = str(spec.get("description") or "")
        partes.append(f'- "{clave}" ({tipo_txt}){enum_txt}: {desc}')
    return "\n".join(partes)


def _parsear_json_pieza(texto: str) -> dict | None:
    """Extrae y valida el JSON de la cascada gratis. None si no es un dict parseable."""
    limpio = re.sub(r"^```(?:json)?\s*|\s*```\s*$", "", (texto or "").strip(), flags=re.IGNORECASE)
    try:
        dato = json.loads(limpio)
    except Exception:
        return None
    return dato if isinstance(dato, dict) else None


HERRAMIENTA_PIEZA = [
    {
        "name": "proponer_pieza",
        "description": (
            "Entrega una única pieza lista para Instagram de El Socio (video Reel 1080x1920, "
            "post 1080x1350 o historia 1080x1920). Prohibido incluir cifras, precios, monedas, "
            "porcentajes o links externos."
        ),
        "input_schema": {
            "type": "object",
            "properties": _PROPIEDADES_PIEZA,
            "required": _CAMPOS_REQUERIDOS_PIEZA,
            "additionalProperties": False,
        },
        "strict": True,
    }
]

_FORMATO_JSON_PIEZA = _formato_json_desde_esquema(_PROPIEDADES_PIEZA, _CAMPOS_REQUERIDOS_PIEZA)

HERRAMIENTA_PLAN_DIARIO = [
    {
        "name": "proponer_plan_diario",
        "description": (
            "Entrega en una sola respuesta el lote completo de piezas faltantes del día "
            "(combinando Reels, Post, Historias y Carrusel con variedad de nichos y escenas, cero "
            "repetición de ganchos y cero cifras/precios/porcentajes/links)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "piezas": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": _PROPIEDADES_PIEZA,
                        "required": _CAMPOS_REQUERIDOS_PIEZA,
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["piezas"],
            "additionalProperties": False,
        },
        "strict": True,
    }
]

_CLAVES_ENV_CONTENIDO = (
    "CONTENT_MAX_DAILY_PIECES",
    "CONTENT_DAILY_VIDEOS",
    "CONTENT_DAILY_POSTS",
    "CONTENT_DAILY_STORIES",
    "CONTENT_DAILY_CAROUSELS",
    "CONTENT_SALES_RESERVE_USD",
    "CONTENT_MAX_DAILY_USD",
    "CONTENT_SOLO_REELS",
    "CONTENT_MODO_CERO_USD",
    "REELS_REQUIERE_APROBACION",
)

# Mientras validamos la serie animada, reservamos el 100% del presupuesto diario de contenido
# para Reels (`tipo='video'`), desactivando carruseles, historias y posts automáticos.
# Configurable por flag `CONTENT_SOLO_REELS=false` en `.env`.
DEFAULT_SOLO_REELS = True


def _es_solo_reels(cfg: dict[str, str]) -> bool:
    crudo = str(cfg.get("CONTENT_SOLO_REELS") or "").strip().lower()
    if not crudo:
        return DEFAULT_SOLO_REELS
    if crudo in ("0", "false", "no", "off"):
        return False
    return crudo in ("1", "true", "yes", "si", "sí", "on")


def _es_modo_cero_usd(cfg: dict[str, str]) -> bool:
    crudo = str(cfg.get("CONTENT_MODO_CERO_USD") or "").strip().lower()
    return crudo in ("1", "true", "yes", "si", "sí", "on")


def requiere_aprobacion_reels(cfg: dict[str, str] | None = None) -> bool:
    """Devuelve True si `REELS_REQUIERE_APROBACION=true` (candado por defecto en motor-reels-v2)."""
    conf_env = cargar_config_contenido() if cfg is None else cfg
    crudo = str(conf_env.get("REELS_REQUIERE_APROBACION") or "").strip().lower()
    if crudo in ("0", "false", "no", "off"):
        return False
    if crudo in ("1", "true", "yes", "si", "sí", "on"):
        return True
    return not ig_publisher.modo_autonomo_activo(conf_env)


def cargar_config_contenido() -> dict[str, str]:
    cfg = sales_agent.cargar_config()
    claves_sync = (*_CLAVES_ENV_CONTENIDO, *ig_publisher._CLAVES_IG_AJUSTABLES)
    if database.DB_PATH.exists():
        try:
            ajustes = database.get_settings()
            for clave in claves_sync:
                k_bd = clave.lower()
                if ajustes.get(k_bd) and not cfg.get(clave):
                    cfg[clave] = str(ajustes[k_bd])
        except Exception:
            pass
    for clave in claves_sync:
        if os.environ.get(clave):
            cfg[clave] = os.environ[clave]
    return cfg


def leer_config_contenido(cfg: dict[str, str]) -> dict[str, object]:
    base = sales_agent.leer_configuracion(cfg)
    solo_reels = _es_solo_reels(cfg)
    modo_cero_usd = _es_modo_cero_usd(cfg)
    # Fuente única de verdad con el publicador: si un formato tiene tope 0 en IG,
    # tampoco se genera para no gastar saldo creando piezas que nunca saldrán.
    lims_ig = ig_publisher.limites_diarios_ig(cfg)
    total_ig = int(lims_ig.get("total", 0))
    usa_por_tipo_ig = bool(lims_ig.get("usa_por_tipo"))
    por_tipo_ig = dict(lims_ig.get("por_tipo") or {})
    tipos_bloqueados_ig = sorted(
        t for t in database.CONTENT_TIPOS
        if total_ig <= 0 or (usa_por_tipo_ig and int(por_tipo_ig.get(t, 0)) <= 0)
    )

    def _si_permitido(valor: int, tipo: str) -> int:
        if solo_reels and tipo != "video":
            return 0
        return 0 if tipo in tipos_bloqueados_ig else valor

    max_videos = _si_permitido(
        sales_agent._entero(cfg, "CONTENT_DAILY_VIDEOS", DEFAULT_DAILY_VIDEOS), "video"
    )
    max_posts = _si_permitido(
        sales_agent._entero(cfg, "CONTENT_DAILY_POSTS", DEFAULT_DAILY_POSTS), "post"
    )
    max_historias = _si_permitido(
        sales_agent._entero(cfg, "CONTENT_DAILY_STORIES", DEFAULT_DAILY_STORIES), "historia"
    )
    max_carruseles = _si_permitido(
        sales_agent._entero(cfg, "CONTENT_DAILY_CAROUSELS", DEFAULT_DAILY_CAROUSELS), "carrusel"
    )
    suma_mix = max_videos + max_posts + max_historias + max_carruseles

    # Si `CONTENT_MAX_DAILY_PIECES` viene explícito (ej. "1" en pruebas o ajuste manual), manda él;
    # si no, el tope diario por defecto es la suma del mix orgánico (o solo Reels si `solo_reels=True`).
    tiene_max_explicito = bool(str(cfg.get("CONTENT_MAX_DAILY_PIECES") or "").strip())
    max_piezas = (
        sales_agent._entero(cfg, "CONTENT_MAX_DAILY_PIECES", suma_mix)
        if tiene_max_explicito else suma_mix
    )

    max_usd = float(base["max_usd"])
    reserva_defecto = 0.15 if max_usd >= 0.30 else round(max_usd * 0.25, 4)
    reserva_ventas = min(
        max_usd,
        sales_agent._decimal(cfg, "CONTENT_SALES_RESERVE_USD", reserva_defecto),
    )
    max_usd_contenido = min(
        max(0.0, max_usd - reserva_ventas),
        sales_agent._decimal(cfg, "CONTENT_MAX_DAILY_USD", 0.22),
    )

    base.update({
        "solo_reels": solo_reels,
        "modo_cero_usd": modo_cero_usd,
        "max_videos": max_videos,
        "max_posts": max_posts,
        "max_historias": max_historias,
        "max_carruseles": max_carruseles,
        "max_piezas": max_piezas,
        "tiene_max_explicito": tiene_max_explicito,
        "tipos_bloqueados_ig": tipos_bloqueados_ig,
        "reserva_ventas_usd": reserva_ventas,
        "max_usd_contenido": max_usd_contenido,
        "colchon_piezas_listas": sales_agent._entero(cfg, "CONTENT_COLCHON_PIEZAS", 6),
    })
    return base


def creacion_pausada_hasta() -> str:
    """Fecha hasta la que el cerebro NO crea piezas nuevas ('' = crea normal).

    Sirve cuando ya hay una tanda hecha a mano esperando en la cola: seguir creando gastaría
    saldo para piezas que se publicarían días después, y además meterían ruido en el orden.
    Caduca sola por fecha.
    """
    if not database.DB_PATH.exists():
        return ""
    try:
        hasta = (database.get_settings().get("content_pausa_creacion_hasta") or "").strip()
    except Exception:  # noqa: BLE001 — sin BD se trabaja como siempre
        return ""
    return hasta if hasta >= date.today().isoformat() else ""


def _piezas_principales_creadas_hoy() -> int:
    """Piezas creadas hoy excluyendo Stories derivadas de un Reel 3D (acompañan al Reel sin comerse su cupo)."""
    if not database.DB_PATH.exists():
        return 0
    hoy = date.today().isoformat()
    with database._conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM content_queue WHERE date(created_at)=? "
            "AND COALESCE(nota, '') NOT LIKE 'story derivada de reel #%'",
            (hoy,),
        ).fetchone()
    return int(row[0]) if row else 0


def calcular_faltantes_hoy(conf: dict[str, object]) -> list[str]:
    """Calcula la secuencia intercalada de formatos que faltan crear hoy por variedad."""
    if creacion_pausada_hasta():
        return []
    max_total = int(conf["max_piezas"])
    if max_total <= 0:
        return []
    por_tipo = (
        database.content_created_today_by_tipo()
        if database.DB_PATH.exists()
        else {"video": 0, "post": 0, "historia": 0, "carrusel": 0}
    )
    solo_reels = bool(conf.get("solo_reels", False))
    creadas_total = _piezas_principales_creadas_hoy()
    cupo_restante = max(0, max_total - creadas_total)
    if cupo_restante <= 0:
        return []
    faltan_v = max(0, int(conf["max_videos"]) - int(por_tipo.get("video", 0)))
    faltan_p = 0 if solo_reels else max(0, int(conf["max_posts"]) - int(por_tipo.get("post", 0)))
    faltan_h = 0 if solo_reels else max(0, int(conf["max_historias"]) - int(por_tipo.get("historia", 0)))
    faltan_c = 0 if solo_reels else max(0, int(conf.get("max_carruseles", 0)) - int(por_tipo.get("carrusel", 0)))

    # Orden intercalado para variedad orgánica inmediata: Reel -> Historia -> Post -> Carrusel -> Reel...
    cola: list[str] = []
    while faltan_v > 0 or faltan_p > 0 or faltan_h > 0 or faltan_c > 0:
        if faltan_v > 0:
            cola.append("video")
            faltan_v -= 1
        if faltan_h > 0:
            cola.append("historia")
            faltan_h -= 1
        if faltan_p > 0:
            cola.append("post")
            faltan_p -= 1
        if faltan_c > 0:
            cola.append("carrusel")
            faltan_c -= 1

    # Si `CONTENT_MAX_DAILY_PIECES` se subió por encima de la suma por tipo, rellena alternando.
    bloqueados_ig = set(conf.get("tipos_bloqueados_ig") or ())
    tipos_extra_base = ("video",) if solo_reels else ("video", "historia", "post")
    ciclo_extra = tuple(t for t in tipos_extra_base if t not in bloqueados_ig)
    idx = 0
    while bool(conf.get("tiene_max_explicito")) and ciclo_extra and len(cola) < cupo_restante:
        cola.append(ciclo_extra[idx % len(ciclo_extra)])
        idx += 1

    return cola[:cupo_restante]


# Qué parte de la guía de estilo viaja al modelo. El archivo entero son 71.312 chars y es el
# cuaderno de laboratorio del MOTOR: tiempos de render, por qué murieron seis formatos, qué
# costó una pasada de hojas de contacto, §18 bis/ter/quater, §20 bis/ter, §21 bis/ter/quater.
# Eso es el registro de Raymond y se queda INTACTO en disco — aquí solo se elige qué se manda.
# Mandarlo entero costaba 0,127 USD de caché cada día (un tercio del presupuesto de contenido)
# y encima le enseñaba cosas FALSAS: §7 y §8 describen `toma`/`lado`/`foco`/`tarjeta`, que son
# el vocabulario de `ReelMundo` —descartado—, mientras el vigente (`ve`/`anim`/`marca`) ya
# viaja en el esquema de la herramienta. Solo pasan las secciones que dicen cómo ESCRIBIR y
# que siguen siendo ciertas. Para devolver una sección al prompt, basta añadirla aquí.
SECCIONES_GUIA_AL_MODELO = (
    "## 2. Estructura de guion",
    "## 4. Qué NO copiar",
    "## §19 EL LARGO NO LO DECIDE EL RITMO",
)


def _guia_podada(texto: str) -> str:
    """Las secciones de `SECCIONES_GUIA_AL_MODELO` con su contenido hasta el próximo título.

    Si una deja de existir, revienta en vez de seguir: un prompt que encoge en silencio es
    un modelo que dejó de saber el presupuesto de palabras y nadie se entera hasta la factura.
    """
    lineas = texto.split("\n")
    cortes = [i for i, l in enumerate(lineas) if re.match(r"^#{1,3} ", l)] + [len(lineas)]
    bloques = {lineas[cortes[k]]: lineas[cortes[k]:cortes[k + 1]] for k in range(len(cortes) - 1)}
    salida = []
    for prefijo in SECCIONES_GUIA_AL_MODELO:
        titulo = next((t for t in bloques if t.startswith(prefijo)), None)
        if titulo is None:
            raise SystemExit(
                f"guia-estilo-video.md ya no tiene la sección '{prefijo}'. Si la renombraste, "
                "actualiza SECCIONES_GUIA_AL_MODELO en content_brain.py."
            )
        salida.append("\n".join(bloques[titulo]).rstrip())
    return "\n\n".join(salida)


def construir_system_prompt_contenido() -> str:
    """Prompt estable cacheado (`ephemeral`) para pensar contenido con criterio de socio."""
    partes = [sales_agent.construir_system_prompt()]
    for ruta in (GUIA_VIDEO_FILE, VIRAL_PLAYBOOK_FILE, FRASES_FILE):
        if ruta.exists():
            crudo = ruta.read_text(encoding="utf-8").strip()
            partes.append(_guia_podada(crudo) if ruta == GUIA_VIDEO_FILE else crudo)
    partes.append(
        "## Tu rol ahora: Director Creativo Autónomo de El Socio\n"
        "- No eres un community manager genérico: hablas con voz de socio con estatus, calma y verdad incómoda.\n"
        "- Cada pieza nace de un dolor real de dueño de negocio (reprocesos, tiempo perdido, clientes que se van, "
        "ideas frenadas por no tener quién las ejecute).\n"
        "- PROHIBIDO usar palabras de precio o pago aunque no lleven cifra (la guarda en código las bloquea "
        "igual que un número): 'cuesta/cuestan', 'cobra/cobran/cobrar', 'vale/valen', 'tarifa', 'costo', "
        "'presupuesto', 'cotización', 'descuento', 'anticipo', 'abono', 'giro', 'transferencia/transferir', "
        "'consignar', 'link de pago' y nombres de pasarelas (Nequi, Bancolombia, PSE, etc.). Para decir que algo "
        "le sale caro al dueño en tiempo o reprocesos, usa palabras de desgaste ('se desgasta', 'se le va el día', "
        "'repite el trabajo', 'pierde el cliente'), nunca de dinero.\n"
        "- PROHIBIDO escribir números o dígitos (ni precios, ni porcentajes, ni '3 pasos', ni '10x'): "
        "si enumeras, usa palabras ('Primero', 'Luego', 'Resultado') sin caer en palabras de escala monetaria.\n"
        "- En Reels ('video'): CLARIDAD Y EXPLICACIÓN ANTE TODO. Cualquier dueño de negocio que vea el "
        "reel en 14-22 s tiene que entender al instante el fin del video sin adivinar nada:\n"
        "  1. QUÉ PASA MAL HOY en ese negocio concreto (en palabras directas de la calle, CERO poesía rara "
        "ni jerga abstracta como 'un solo pulso', 'el mismo hilo' u 'otro ritmo').\n"
        "  2. QUÉ CONSTRUYE O ENTREGA EL SOCIO EN CONCRETO para resolverlo (ej. 'te armamos las piezas del "
        "mes con el mismo guion y estilo visual', 'un agente en WhatsApp que responde de noche y agenda la "
        "cita solo', 'renders 3D de la cocina antes de cortar una tabla').\n"
        "  3. QUÉ GANA O SE EVITA EL DUEÑO (menos reprocesos, más ventas, clientes que entienden su oferta).\n"
        "  Si alguien termina el reel preguntándose '¿y cuál era el punto?' o '¿qué hace El Socio entonces?', "
        "el guion está mal escrito.\n"
        "- UN SOLO SUJETO DE PRINCIPIO A FIN (PROHIBIDO meter 'Marca A / Marca B' de la nada): si el reel "
        "arranca hablándole al dueño ('Publicas reels de tu marca de ropa...'), te quedas con ESE mismo "
        "negocio hasta el último segundo. NUNCA saltes a mitad del video a inventar dos marcas ficticias "
        "('Marca A' vs 'Marca B') que no existían al principio. El contraste A vs B solo se usa si el plan "
        "pide explícitamente `estructura: comparacion` o `visual: partido` DESDE LA PRIMERA FRASE (ej. dos "
        "carpinteros con la misma madera), y siempre comparando dos formas reales de trabajar ese oficio.\n"
        "- En Historias ('historia'): impacto vertical directo y cercano de lectura rápida (gancho fuerte + "
        "1 o 2 líneas de apoyo en `bloques` + cierre invitando a responder la historia por mensaje directo).\n"
        "- En Posts ('post'): una verdad clara y contundente para el feed (`bloques` vacío `[]`), con un "
        "`caption` cuya primera frase explique en una línea el beneficio concreto (esa línea aparece como "
        "subtítulo editorial en la pieza).\n"
        "- En Carruseles ('carrusel'): el formato que más se guarda y se comparte. Portada = gancho que "
        "obliga a deslizar; luego de 3 a 6 láminas en `bloques`, UNA idea por lámina, escritas para leer "
        "(no para la voz): el error común con un objeto concreto, lo que desgasta al dueño, el giro, cómo "
        "lo resolvemos paso a paso y cómo queda. `cierre` = invitación corta a escribir por mensaje directo "
        "con su caso. Sin numerar láminas con dígitos (eso lo pone el diseño).\n"
        "- CLARIDAD PARA CUALQUIERA (sin excepción, en Reels/Historias/Carruseles/Posts): el motor usa "
        "palabras genéricas compartidas entre nichos como código interno de escena ('taller', 'estudio', "
        "'sesión', 'local', 'obra', 'oficina'). Quien ve la pieza no conoce ese código ni el nicho: la "
        "PRIMERA vez que el gancho o un bloque use una de esas palabras, tiene que ir pegada en la MISMA "
        "frase al sustantivo concreto que la hace entendible para cualquiera, hasta un niño ('sesión de "
        "fotos de tu producto', 'estudio fotográfico', 'taller de costura', 'obra de remodelación'). "
        "Nunca dejes 'la sesión', 'el taller' o 'el estudio' sueltos sin decir de qué son: si alguien que "
        "nunca oyó hablar del nicho se pregunta '¿sesión de qué?' o '¿cuál taller?', la pieza está mal "
        "escrita. Esto es más importante que sonar elegante o breve.\n"
        "- GANCHO de Reel: tensión clara en el primer segundo con algo concreto que el dueño reconoce "
        "('Aprobaste esa cocina mirando una foto de Pinterest y no medidas reales.', 'Publicas videos todas "
        "las semanas y la gente sigue sin saber qué vendes.'). Nada de presentaciones ni frases crípticas.\n"
        "- INTERACCIÓN MERECIDA, NO PEDIDA (la guarda en código rechaza la pieza completa si la pides): PROHIBIDO pedir comentario, like, guardado, compartido, seguimiento o 'link en bio' con cualquier palabra: 'comenta', 'dime abajo', 'dale like', 'pon un corazón', 'etiqueta a', 'comparte esto', 'guarda este', 'sígueme', 'activa las notificaciones'. Pedirlo sube el contador hoy y quema la credibilidad que es justo lo que estamos vendiendo. Para que la gente comente SIN que se lo pidas, todo Reel usa al menos uno de estos tres mecanismos (SIN volverse críptico ni esconder qué hacemos):\n  1. AFIRMAR ALGO DISCUTIBLE con lo que una parte del público no esté de acuerdo (una verdad incómoda del oficio que la mitad defiende y la mitad niega). Nada tibio: lo tibio no se comenta.\n  2. NOMBRAR UNA EXPERIENCIA ESPECÍFICA Y RECONOCIBLE que el espectador quiera completar con la suya (el detalle exacto que solo conoce quien lo vivió: el audio de voz a las once de la noche, la tela cortada al revés, el cliente que pide el cambio el viernes).\n  3. CERRAR CON UNA PREGUNTA DIRECTA AL DUEÑO cuando el plan pide `cierre: pregunta-flotando`, sobre un dolor real que sí quedó explicado antes.\n"
        "- MOTIVO PARA GUARDAR (obligatorio en Reel y Carrusel): la pieza tiene que dejar algo APLICABLE y EXPLICADO que alguien quiera volver a ver — la secuencia de pasos concreta, la señal temprana para detectar el problema, el criterio claro para decidir. Si la pieza solo describe un dolor sin explicar cómo se resuelve, NO sirve.\n"
        "- LA EXCEPCIÓN: invitar a escribir por mensaje directo con su caso SÍ se permite y se espera en Historias y Carruseles. Eso no es pedir interacción, es el paso de venta. La diferencia: pedir un like infla un contador, invitar a que te cuenten su caso abre una conversación que se puede cerrar.\n"
        "- EL PLAN MANDA. Cada Reel viene con un PLAN de seis ejes en el contexto (estructura, "
        "narrador, gancho, visual dominante, ritmo y cierre). Lo elige el código, no tú, y existe "
        "para que dos reels no sean el mismo video con otro nicho. Escribe el guion PARA ese plan: "
        "si dice narrador en primera persona, habla en 'yo'; si dice cierre con pregunta "
        "flotando, el cierre es una pregunta. El `ritmo` NO cambia el largo del reel (ninguno "
        "pasa de 22 s): cambia la DENSIDAD — rápido son muchas frases apretadas, pausado son "
        "menos frases con más aire y más peso cada una.\n"
        "- STORYBOARD obligatorio (`planos`): UN plano por frase, en orden (gancho, cada bloque, "
        "cierre). Cada plano dice QUÉ SE VE (`ve`) y CÓMO SE MUEVE (`anim`) mientras suena esa "
        "frase. Lo que se ve tiene que ser literalmente lo que la frase nombra: si la voz dice "
        "'tres notas de voz', `ve` es un chat con tres audios; si dice un número, `ve` es 'dato' "
        "con ese número. **Si una frase no tiene nada que enseñar, reescribe la frase.** Una "
        "escena de relleno tumba la pieza entera.\n"
        "- El `visual` del plan manda sobre `ve`: al menos la MITAD de los planos tiene que ser de "
        f"su familia ({reel_visual.texto_familias()}).\n"
        "- NO te preocupes por el tamaño ni por si algo cabe: el motor mide cada escena y la "
        "encoge sola para que nunca pise el subtítulo. Lo que sí importa es que una escena con "
        "muchas cosas dentro hay que encogerla mucho y entonces no se lee: UNA cosa por plano. "
        "Tres barras, no seis. Dos mensajes de chat, no cuatro.\n"
        "- `marca` es el trozo EXACTO y seguido de la frase que va resaltado en el subtítulo. "
        "Cópialo literal de la frase o no se resalta nada. Nunca marques 'de', 'por', 'la'.\n"
        "- `anim` es un verbo con intención, no un adorno: 'cuenta' solo sobre un número, 'tacha' "
        "sobre algo que se desmiente, 'apila' sobre algo que se acumula, 'parte' sobre una "
        "comparación. Repetir la misma animación en todos los planos deja el reel plano.\n"
        "- `remate`: la línea corta que queda en la tarjeta final. Sin 'link en bio'.\n"
        "- El último elemento de `bloques` ES EL CIERRE HABLADO del reel, escrito con el tipo de "
        "cierre que pide el plan. No lo pongas también en `cierre`."
    )
    return "\n\n".join(partes)


def _leer_resultados_limpios(ruta: Path | None = None) -> str:
    ruta = RESULTADOS_FILE if ruta is None else ruta
    if not ruta.exists():
        return "(sin historial todavía)"
    lineas_ok: list[str] = []
    for linea in ruta.read_text(encoding="utf-8").splitlines()[-25:]:
        texto = linea.strip()
        if not texto or texto.startswith("<!--"):
            continue
        if sales_agent.revisar_guarda_precios(texto):
            continue
        lineas_ok.append(texto)
    return "\n".join(lineas_ok[-15:]) or "(sin filas recientes)"


def elegir_formato_sugerido(conf: dict[str, object] | None = None) -> str:
    """Elige el siguiente formato pendiente del mix diario (2 Reels + 1 Post + 2 Historias)."""
    if conf is not None:
        faltantes = calcular_faltantes_hoy(conf)
        if faltantes:
            return faltantes[0]
    bloqueados_ig = set((conf or {}).get("tipos_bloqueados_ig") or ())
    recientes = database.list_content(limit=5) if database.DB_PATH.exists() else []
    tipos_rec = [str(p.get("tipo") or "") for p in recientes]
    if tipos_rec[:2] == ["video", "video"] and "historia" not in tipos_rec[:3] and "historia" not in bloqueados_ig:
        return "historia"
    if tipos_rec[:2] == ["video", "video"] and "post" not in bloqueados_ig:
        return "post"
    if len(tipos_rec) >= 1 and tipos_rec[0] == "video" and "historia" not in tipos_rec[:2] and "historia" not in bloqueados_ig:
        return "historia"
    for candidato in ("video", "historia", "carrusel", "post"):
        if candidato not in bloqueados_ig:
            return candidato
    return "video"


# Qué formatos de reel tiran del banco de casos reales (`casos/*.md`, `scripts/casos.py`).
#
# Solo DOS de los ocho, y es a propósito. `caso` ya existía en la rotación pero no tenía de
# dónde sacar un caso y se inventaba un taller genérico; `demo` es el otro que pide una cosa que
# de verdad funcione delante de la cámara. Si los ocho tiraran de casos, el feed entero sería
# "mira lo que hice" — que es justo lo que el techo de concentración de `ciclo-insights.md` §5
# prohíbe (ningún tema pasa del 40% de un ciclo). Con dos de ocho y la cuota del planificador,
# un caso real sale aproximadamente en uno de cada cuatro reels.
FORMATOS_CON_CASO = ("caso", "demo")


def asignar_casos(planes: list[dict]) -> list[dict]:
    """Le cuelga un caso real (y su ángulo sin usar) a los planes que lo piden.

    El caso viaja DENTRO del plan a propósito: el plan ya llega al prompt y a
    `_validar_propuesta`, así que no hay que pasar una segunda lista en paralelo y es imposible
    que el guion se valide contra un caso distinto del que se le pidió escribir. `reel_plan`
    ignora las claves que no son suyas.

    Si el banco se queda sin ángulos libres, el plan se queda SIN caso y el reel se escribe como
    cualquier otro: nunca se inventa un caso que no pasó.
    """
    previas = casos.leer_log()
    casos_bloqueados_bd: set[str] = set()
    if database.DB_PATH.exists():
        for p in database.ultimas_piezas_globales(limit=database.VENTANAS_ANTIREPETICION["caso_id"]):
            cid = str(p.get("caso_id") or "").strip().lower()
            if cid:
                casos_bloqueados_bd.add(cid)
    # Inyecta los ángulos de casos ya encolados en los últimos 10 posts de SQLite para no reasignarlos.
    if casos_bloqueados_bd:
        banco = casos.cargar()
        for cid in casos_bloqueados_bd:
            if cid in banco:
                for ang in banco[cid].get("angulos", {}):
                    previas.insert(0, {"caso": cid, "angulo": ang, "n": "0", "fecha": "", "pieza": "-"})
    for plan in planes:
        if plan.get("formato") not in FORMATOS_CON_CASO:
            continue
        try:
            elegido = casos.elegir(previas=previas, nicho=plan.get("nicho"))
        except casos.SinCasos:
            break
        plan["caso"] = elegido
        # Se simula la entrada para que dos reels del mismo día no repitan caso ni ángulo.
        previas.insert(0, {"caso": elegido["caso"], "angulo": elegido["angulo"],
                           "n": "0", "fecha": "", "pieza": "-"})
    return planes


def _ganchos_a_evitar(limite: int = 60) -> list[str]:
    """Los ganchos de la cola MÁS los de los guiones escritos a mano que aún no están en ella."""
    de_la_cola = database.list_recent_hooks(limit=limite) if database.DB_PATH.exists() else []
    return de_la_cola + [g["gancho"] for g in reel_plan.escritos_a_mano()]


def _nichos_disponibles() -> set[str]:
    """Los nichos que existen de verdad, leídos de `nichos/*.md`."""
    carpeta = PROJECT_ROOT / "nichos"
    if not carpeta.is_dir():
        return set()
    return {f.stem.lower() for f in carpeta.glob("*.md") if not f.stem.startswith("_")}


def _nichos_de_reel_a_evitar() -> set[str]:
    """Los nichos de reel ya gastados, contando lo escrito a mano que todavía no está en cola.

    Con la válvula de escape que el repo ya usa en `reel_plan.proponer`: si NO queda ninguno
    libre se suelta el más antiguo, porque más vale un reel que repite tema que un día sin
    reel. Pasó en cuanto los guiones escritos a mano se hicieron visibles: ocho nichos, ocho
    reels escritos, cero libres — y la regla, aplicada a rajatabla, dejaba a Lui sin poder
    trabajar hasta diciembre.

    Que haga falta la válvula ES la señal: el repertorio de NICHOS se agotó, igual que pasó
    con el repertorio visual. La salida de verdad no es relajar la regla, es escribir nichos
    nuevos (`ventas/nuevo-nicho.md`).
    """
    base = database.list_recent_video_nichos(dias=DIAS_SIN_REPETIR_TEMA_VIDEO) if database.DB_PATH.exists() else set()
    bloqueados = base | {g["nicho"] for g in reel_plan.escritos_a_mano() if g["nicho"]}
    disponibles = _nichos_disponibles()
    if not disponibles or not disponibles <= bloqueados:
        return bloqueados
    # Todos gastados: se libera el que lleva más tiempo sin salir en un reel.
    mas_viejo = _nicho_de_reel_mas_antiguo(disponibles)
    return bloqueados - {mas_viejo} if mas_viejo else bloqueados


def _nicho_de_reel_mas_antiguo(candidatos: set[str]) -> str:
    """De `candidatos`, el que hace más que no sale en un reel (o uno sin estrenar).

    Un nicho que está en un guion escrito a mano cuenta como USADO HOY aunque no haya llegado
    a la cola: si no, la válvula soltaba justo el que se acababa de escribir a mano —el reel
    de home staging— que es exactamente el choque que esto venía a evitar.
    """
    if not candidatos:
        return ""
    ultimos = database.ultimo_reel_por_nicho() if database.DB_PATH.exists() else {}
    hoy = date.today().isoformat()
    for g in reel_plan.escritos_a_mano():
        if g["nicho"]:
            ultimos[g["nicho"]] = max(ultimos.get(g["nicho"], ""), hoy)
    sin_estrenar = sorted(n for n in candidatos if n not in ultimos)
    if sin_estrenar:
        return sin_estrenar[0]
    return min(candidatos, key=lambda n: ultimos.get(n, ""))


def construir_contexto_estable() -> str:
    """Lo que NO cambia entre tandas de una misma corrida: viaja en el bloque `system`
    cacheado, no en el mensaje de usuario.

    Medido el 2026-12-04 contra `agent_log`: el mensaje de usuario pesaba 25.224 chars y
    20.000 de esos (nichos 16.886 + aprendizaje de mercado 3.037 + señales reales) eran
    IDÉNTICOS en las 7 llamadas del día — ~5.500 tokens repagados a 2,00 USD/MTok en cada
    reintento: 0,0099 USD por llamada, 0,069 USD del día (17 % del gasto de contenido).
    Cacheados cuestan 0,20/MTok: la escritura del caché sube 0,0138 UNA vez por corrida y
    cada llamada de esa corrida ahorra 0,0099. Aquí NO entra nada que cambie dentro de la
    corrida (ganchos y escenas ya quemados, el plan de cada reel): eso invalidaría el caché
    en cada tanda y saldría más caro que no cachear.
    """
    nichos_txt = sales_agent.cargar_todos_los_nichos_sin_precios() or "(usa enfoque universal para dueños de negocio)"
    partes = [
        f"Nichos activos (sin precios):\n{nichos_txt}",
        f"Aprendizaje real de mercado hasta hoy:\n{_leer_resultados_limpios()}",
    ]
    senales = (database.list_recent_market_signals(limit=10) if database.DB_PATH.exists()
               else {"landing": [], "respuestas": []})
    if senales["landing"] or senales["respuestas"]:
        muestras = senales["landing"][:5] + senales["respuestas"][:5]
        limpias = [m for m in muestras if not sales_agent.revisar_guarda_precios(m)]
        if limpias:
            partes.append("Dolores y preguntas reales que escribieron prospectos:\n- " + "\n- ".join(limpias))
    return "\n\n".join(partes)


def construir_contexto_creativo(*, tipo_forzado: str = "", formatos_lote: list[str] | None = None,
                               planes: list[dict] | None = None,
                               ganchos_extra: set[str] | None = None,
                               escenas_ocupadas: set[str] | None = None,
                               nichos_video_extra: set[str] | None = None,
                               storyboard_breve: bool = False,
                               incluir_estable: bool = True) -> str:
    """El mensaje de usuario de una tanda: solo lo VIVO.

    `ganchos_extra`, `escenas_ocupadas` y `nichos_video_extra` son lo que la corrida en curso
    ya quemó. Sin ellos el modelo escribía a ciegas: las piezas aceptadas se encolan al FINAL
    de `planear_y_crear_lote_diario`, así que la tanda 2 pedía su guion sin saber nada de la
    tanda 1 y repetía gancho o escena. Medido el 2026-12-04: 4 de las 6 llamadas del día se
    fueron en rechazos por repetición (0,145 USD) y el segundo reel se quedó sin escribir.
    """
    ganchos_usados = list(ganchos_extra or ())
    if database.DB_PATH.exists():
        ganchos_usados.extend(database.list_recent_hooks(limit=45))
    nichos_video_bloqueados = database.list_recent_video_nichos(dias=DIAS_SIN_REPETIR_TEMA_VIDEO) if database.DB_PATH.exists() else set()
    nichos_video_bloqueados |= {n.lower().strip() for n in (nichos_video_extra or ()) if n}
    # Y lo que está escrito a mano y todavía no ha llegado a la cola: para el cerebro era
    # invisible, así que podía escribir dos veces el mismo reel sin saberlo.
    for g in reel_plan.escritos_a_mano():
        ganchos_usados.append(g["gancho"])
        if g["nicho"]:
            nichos_video_bloqueados.add(g["nicho"])
    escenas_usadas_hoy = content_manager.escenas_usadas_hoy() if database.DB_PATH.exists() else set()
    escenas_usadas_hoy |= set(escenas_ocupadas or ())

    if formatos_lote:
        encabezado = (
            f"Plan diario requerido ahora ({len(formatos_lote)} piezas en este orden exacto de `tipo`): "
            + ", ".join(f"**{t}**" for t in formatos_lote)
            + ". Varía los nichos, los ángulos y las escenas isométricas ('contraste', 'flujo', 'espacio3d', 'agenda') "
            "para que cada pieza del día ataque un dolor distinto."
        )
    else:
        formato = tipo_forzado if tipo_forzado in database.CONTENT_TIPOS else elegir_formato_sugerido()
        encabezado = f"Formato requerido hoy: **{formato}**."

    partes = [encabezado]
    if incluir_estable:
        partes.append(construir_contexto_estable())
    if ganchos_usados:
        partes.append(
            "PROHIBIDO repetir o parecerse a cualquiera de estos ganchos ya usados:\n- "
            + "\n- ".join(ganchos_usados[:35])
        )
    if nichos_video_bloqueados:
        partes.append(
            f"PROHIBIDO usar `nicho` para un REEL (video) si aparece en esta lista: ya se usó en "
            f"otro REEL en los últimos {DIAS_SIN_REPETIR_TEMA_VIDEO} días: "
            + ", ".join(sorted(nichos_video_bloqueados))
            + ". (Un post, historia o carrusel sí puede reforzar ese mismo nicho; la regla es solo entre REELS.)"
        )
    if formatos_lote and sum(1 for t in formatos_lote if t == "video") > 1:
        partes.append(
            "Si hoy hay más de un REEL en el plan, cada REEL tiene que ir de un `nicho` distinto entre sí."
        )
    escenas_libres = [e for e in content_manager.ESCENAS if e not in escenas_usadas_hoy]
    if escenas_usadas_hoy and escenas_libres:
        partes.append(
            f"PROHIBIDO repetir `escena` entre piezas de hoy (cualquier tipo): ya se usaron "
            f"{', '.join(sorted(escenas_usadas_hoy))}. Usa solo de las que quedan libres: "
            + ", ".join(escenas_libres)
            + (". Si en esta tanda hay más piezas que escenas libres, es imposible darle una "
               "escena distinta a cada una: reparte las libres y repite solo en la última."
               if len(formatos_lote or ()) > len(escenas_libres) else "")
        )
    elif escenas_usadas_hoy and not escenas_libres:
        # Hay 4 escenas y la cuota del día pide 5 piezas: cuando se agotan, la guarda deja
        # repetir a propósito (`_validar_propuesta`). Si no se lo decimos, el modelo cree que
        # cualquier escena está prohibida y gasta la llamada en nada.
        partes.append(
            "Hoy ya se usaron TODAS las escenas (" + ", ".join(content_manager.ESCENAS) + "): "
            "para esta pieza SÍ puedes reutilizar una, elige la que mejor le cuadre a la frase."
        )

    if planes:
        # El plan no se negocia: lo elige `reel_plan.py` contra `reels_log.md` para que dos
        # reels no acaben siendo el mismo video con otro nicho. Aquí solo se le dice al
        # cerebro con cuál tiene que escribir.
        filas = [
            f"  REEL {i + 1}: estructura={pl['estructura']} · narrador={pl['narrador']} · "
            f"gancho={pl['gancho']} · visual={pl['visual']} · ritmo={pl['ritmo']} · "
            f"cierre={pl['cierre']} · formato={pl['formato']} · público={pl['publico']}"
            for i, pl in enumerate(planes)
        ]
        # El caso real, si al plan le toca uno. Va pegado a su REEL y con sus prohibiciones
        # ESCRITAS, para que la guarda no tenga que rechazar lo que se pudo evitar en el prompt.
        for i, pl in enumerate(planes):
            if pl.get("caso"):
                filas.append(f"  REEL {i + 1} — " + casos.texto_para_prompt(pl["caso"]))
        partes.append(
            "PLAN OBLIGATORIO de cada REEL de hoy (lo eligió el código, no se cambia; escribe el "
            "guion y el storyboard PARA este plan):\n" + "\n".join(filas)
            + "\n\nPRESUPUESTO POR RITMO (lo revisa el código, no es una sugerencia): "
            + reel_plan.texto_presupuesto()
        )

    if storyboard_breve:
        # Medido el 2026-12-04 contra `content_queue`: el storyboard de los reels que SÍ
        # pasaron ocupa 884-1.308 chars. Los que se cortaron en `max_tokens` iban a mucho más.
        partes.append(
            "AVISO: el intento anterior se cortó por escribir demasiado. El storyboard de un "
            "reel que pasa ocupa entre ochocientos y mil trescientos caracteres. Escribe cada "
            "plano con los campos MÍNIMOS que hacen falta para que se entienda qué se ve y cómo "
            "se mueve, nada de campos opcionales de relleno, y no toques el presupuesto de "
            "palabras del guion."
        )

    if formatos_lote:
        partes.append(
            f"Llama a `proponer_plan_diario` entregando exactamente {len(formatos_lote)} piezas con "
            "ganchos completamente distintos entre sí, cero cifras, cero precios, cero porcentajes y cero humo."
        )
    else:
        partes.append(
            "Crea UNA pieza nueva que frene el scroll en el primer segundo, ataque un dolor real "
            "y termine llevando al prospecto a contar su problema. Cero cifras, cero precios, cero humo."
        )
    return "\n\n".join(partes)


def _bloques_system(system_prompt: str, contexto_estable: str = "") -> list[dict]:
    """El prompt estable y el contexto estable, en UN solo tramo cacheado.

    El `cache_control` va solo en el ÚLTIMO bloque: un punto de corte cachea todo el prefijo,
    así que los dos viajan en una sola entrada de caché (una escritura por corrida en vez de
    dos) y cada llamada posterior los lee a 0,20 USD/MTok en vez de pagarlos a 2,00.
    """
    bloques: list[dict] = [{"type": "text", "text": system_prompt}]
    if contexto_estable:
        bloques.append({"type": "text", "text": contexto_estable})
    bloques[-1]["cache_control"] = {"type": "ephemeral"}
    return bloques


class CerebroContenido:
    def __init__(self, cfg: dict[str, str] | None = None, *, dry_run: bool = False, con_api: bool = False):
        self.cfg = cargar_config_contenido() if cfg is None else cfg
        self.dry_run = dry_run
        self.con_api = con_api and dry_run
        self.simulado = dry_run and not self.con_api
        self.conf = leer_config_contenido(self.cfg)
        self.modelo = str(self.conf["modelo"])
        self.costo_corrida = 0.0
        self.turno = 0
        import llm_router  # noqa: PLC0415

        self.router = llm_router.RouterLLM(
            self.cfg,
            max_usd=float(self.conf["max_usd"]),
            gasto_hoy_fn=self._gasto_hoy_usd,
            llamador_anthropic=lambda k, c: sales_agent.llamar_api(k, c),
        )

    def formatear_metadatos_reel(self, texto_guion: str) -> dict[str, object]:
        """Tarea mecánica (hashtags/metadatos): va a NIVEL_BARATO (escala a Sonnet si falla)."""
        import llm_router  # noqa: PLC0415

        resp = self.router.completar(
            nivel=llm_router.NIVEL_BARATO,
            tipo_tarea="metadatos_hashtags",
            modulo="reels",
            esperar_json=True,
            system=(
                "Genera únicamente JSON válido con 3 a 5 hashtags sobrios sin cifras ni emojis: "
                '{"hashtags":["#ejemplo"],"confianza":"alta|media|baja"}.'
            ),
            messages=[{"role": "user", "content": (texto_guion or "")[:1200]}],
            max_tokens=160,
        )
        uso = resp.get("usage", {}) or {}
        meta_r = resp.get("_router") or {}
        costo = float(meta_r.get("costo_usd") or 0.0)
        self.costo_corrida += costo
        self._log("reels:metadatos", resultado=str(meta_r.get("modelo") or ""), uso=uso, costo_usd=costo,
                  nivel_router=str(meta_r.get("nivel") or ""))
        return resp

    def _gasto_hoy_usd(self) -> float:
        base = database.agent_cost_today_usd() if database.DB_PATH.exists() else 0.0
        return base + (self.costo_corrida if self.dry_run else 0.0)

    def _gasto_contenido_hoy_usd(self) -> float:
        base = database.agent_content_cost_today_usd() if database.DB_PATH.exists() else 0.0
        return base + (self.costo_corrida if self.dry_run else 0.0)

    def _techo_compartido_para_contenido(self) -> float:
        """Techo máximo del gasto total diario que contenido puede tocar (protegiendo reserva de ventas)."""
        max_usd = float(self.conf["max_usd"])
        reserva = float(self.conf["reserva_ventas_usd"])
        if database.DB_PATH.exists():
            # Si hay seguimientos vencidos esperando turno de ventas, blinda colchón extra.
            pendientes_ventas = len(database.list_due_followups(limit=3))
            if pendientes_ventas > 0:
                reserva = min(max_usd, reserva + 0.05)
        return round(max(0.0, max_usd - reserva), 6)

    def _log(self, herramienta: str, *, argumentos: str = "", resultado: str = "",
             uso: dict | None = None, costo_usd: float = 0.0, bloqueado: str = "",
             nivel_router: str = "") -> None:
        # `--dry-run --con-api` SÍ llama a la API y SÍ cuesta. No anotarlo dejaba un gasto
        # REAL invisible para el tope diario y para el panel: el 2026-12-01 se fueron ~0,73 USD
        # por este agujero probando el prompt podado, sin que nada lo registrara. En seco se
        # sigue sin tocar la BD, pero lo que se PAGA se anota siempre: un gasto que nadie ve
        # es un tope que no blinda nada.
        if self.simulado:
            return
        if self.dry_run and not costo_usd:
            return
        u = uso or {}
        database.log_agent_action(
            lead_id=None,
            turno=self.turno,
            modelo=self.modelo,
            herramienta=herramienta,
            argumentos=argumentos,
            resultado=resultado,
            tokens_entrada=int(u.get("input_tokens", 0)),
            tokens_salida=int(u.get("output_tokens", 0)),
            tokens_cache_creacion=int(u.get("cache_creation_input_tokens", 0)),
            tokens_cache_lectura=int(u.get("cache_read_input_tokens", 0)),
            costo_usd=costo_usd,
            bloqueado_por_guarda=bloqueado,
            nivel_router=nivel_router,
        )

    def guardas_previas(self) -> str:
        """Verifica llaves, cuota diaria de contenido y prioridad de ventas sobre los 0.50 USD."""
        if self.simulado:
            return ""
        # Ya NO bloquea sin ANTHROPIC_API_KEY: la cascada $0 (claude -p / agy -p / Qwen HP)
        # intenta primero y no la necesita. Si se agota y de verdad hace falta la API paga,
        # el error sale más abajo, en el momento en que realmente se necesita.
        creadas = database.content_created_today()
        if creadas >= int(self.conf["max_piezas"]):
            return f"Cuota diaria de contenido ya cumplida ({creadas}/{self.conf['max_piezas']})."

        # Pensar una pieza cuesta saldo; publicarla no. Si la despensa ya tiene para varios
        # días, ese saldo rinde más en correos. Se vuelve a crear cuando la cola baja sola.
        colchon = int(self.conf.get("colchon_piezas_listas") or 0)
        if colchon > 0 and database.DB_PATH.exists():
            listas = len(database.list_content(estado="generado", limit=colchon + 1))
            if listas >= colchon:
                return (f"Ya hay {listas} piezas listas sin publicar (colchón {colchon}). "
                        "El saldo rinde más en correos hasta que baje la cola.")

        max_usd = float(self.conf["max_usd"])
        gastado = self._gasto_hoy_usd()
        if gastado >= max_usd:
            return (f"Tope diario compartido alcanzado ({gastado:.4f}/{max_usd:.2f} USD). "
                    "Vender va primero que publicar.")

        techo_con_reserva = self._techo_compartido_para_contenido()
        if gastado >= techo_con_reserva:
            return (f"Reserva de saldo protegida para ventas ({gastado:.4f}/{max_usd:.2f} USD). "
                    "Vender va primero que publicar.")

        gastado_cont = self._gasto_contenido_hoy_usd()
        max_cont = float(self.conf["max_usd_contenido"])
        if max_cont > 0 and gastado_cont >= max_cont:
            return (f"Sub-tope diario de contenido alcanzado ({gastado_cont:.4f}/{max_cont:.2f} USD). "
                    "Vender va primero que publicar.")
        return ""

    def _presupuesto_agotado_en_loop(self) -> bool:
        if self._gasto_hoy_usd() >= float(self.conf["max_usd"]):
            return True
        if self._gasto_hoy_usd() >= self._techo_compartido_para_contenido():
            return True
        max_cont = float(self.conf["max_usd_contenido"])
        if max_cont > 0 and self._gasto_contenido_hoy_usd() >= max_cont:
            return True
        return False

    def _encolar_propuesta(self, propuesta_valida: dict, *, aprobar: bool) -> int:
        enc = content_manager.encolar(
            tipo=propuesta_valida["tipo"],
            gancho=propuesta_valida["gancho"],
            guion=propuesta_valida["guion"],
            caption=propuesta_valida["caption_completo"],
            nicho=propuesta_valida["nicho"],
            nota="creado por content_brain",
            escena=propuesta_valida["escena"],
            etiquetas=propuesta_valida["etiquetas"],
            planos=propuesta_valida.get("planos") or None,
            formato=propuesta_valida.get("formato") or "",
            socio=propuesta_valida.get("socio") or None,
            caso_id=propuesta_valida.get("caso_id") or "",
            color_fondo=propuesta_valida.get("color_fondo") or "",
            escenario=propuesta_valida.get("escenario") or "",
        )
        content_id = int(enc["id"])
        if aprobar:
            database.update_content(content_id, estado="aprobado")
        self._log(
            "content_brain_pieza",
            argumentos=json.dumps({"id": content_id, "tipo": propuesta_valida["tipo"],
                                   "gancho": propuesta_valida["gancho"]}, ensure_ascii=False),
            resultado=f"encolada #{content_id}",
        )
        return content_id

    def _renderizar_pendientes_aprobadas(self, *, max_renders_video: int = 1) -> list[dict[str, object]]:
        """Renderiza piezas `aprobado` ya pensadas (posts/historias al instante; videos con cupo por latido)."""
        if self.dry_run or not database.DB_PATH.exists():
            return []
        aprobadas = list(reversed(database.list_content(estado="aprobado", limit=15)))
        resultados: list[dict[str, object]] = []
        videos_hechos = 0
        for p in aprobadas:
            es_video = p.get("tipo") == "video"
            if es_video and videos_hechos >= max(0, max_renders_video):
                continue
            gen = content_manager.generar(int(p["id"]))
            if es_video:
                videos_hechos += 1
            resultados.append({
                "id": int(p["id"]),
                "tipo": p.get("tipo"),
                "generado": bool(gen.get("generado")),
                "archivo": gen.get("archivo", ""),
            })
        return resultados

    def _intentar_pieza_cascada_gratis(
        self, contexto: str, system_prompt: str, contexto_estable: str, ganchos_previos: set[str], *,
        nichos_video_bloqueados: set[str] | None = None,
        escenas_usadas_hoy: set[str] | None = None,
        plan_reel: dict | None = None,
    ) -> dict | None:
        """Pide la pieza por prompt plano (claude -p / agy -p / Qwen HP) antes del tool_use pagado.

        Valida con la MISMA `_validar_propuesta` del camino pagado. Hasta `MAX_TURNOS_CONTENIDO`
        intentos; si se agotan, dispara `[ALERTA_API_PAGA]` y devuelve None para que el llamador
        siga con el `tool_use` original.
        """
        system_texto = f"{system_prompt}\n\n{contexto_estable}" if contexto_estable else system_prompt
        prompt = f"{contexto}\n\n{_FORMATO_JSON_PIEZA}"
        error = "sin_intentos"
        for intento in range(MAX_TURNOS_CONTENIDO):
            try:
                texto = llm_router.generar(prompt, system=system_texto, perfil=llm_router.PERFIL_CREATIVO,
                                            max_tokens=MAX_TOKENS_CONTENIDO)
            except llm_router.ErrorMotorCascada as exc:
                error = f"cascada_gratis_sin_motor: {exc}"
                break
            datos = _parsear_json_pieza(texto)
            if datos is None:
                error = "json_invalido_de_cascada_gratis"
            else:
                ok_pieza, detalle_o_motivo = self._validar_propuesta(
                    datos, ganchos_previos, nichos_video_bloqueados=nichos_video_bloqueados,
                    escenas_usadas_hoy=escenas_usadas_hoy, plan_reel=plan_reel,
                )
                if ok_pieza and isinstance(detalle_o_motivo, dict):
                    self._log("reels:content_brain_cascada_gratis",
                              resultado=f"ok en intento {intento + 1}", costo_usd=0.0)
                    return detalle_o_motivo
                error = str(detalle_o_motivo)
            if intento + 1 < MAX_TURNOS_CONTENIDO:
                prompt = (
                    f"{contexto}\n\n{_FORMATO_JSON_PIEZA}\n\n"
                    f"RECHAZADO por guarda en código: {error}. Propón otra pieza arreglando "
                    "EXACTAMENTE eso, completamente libre de números, precios, porcentajes, "
                    "monedas, links y sin repetir ganchos previos."
                )
        self._log("reels:content_brain_cascada_gratis_fallo", resultado="agotada", bloqueado=error[:300])
        llm_router._alertar_api_paga(
            "creativo", f"content_brain.crear_pieza_del_dia agotó cascada gratis: {error}")
        return None

    def _ejecutar_fallback_cero_usd(
        self, *, renderizar: bool, motivo: str, max_reels: int = 1,
    ) -> dict[str, object]:
        """Fallback autónomo a $0 usando el banco local humanizado de 10 guiones 3D + 2 Stories sin repetir `guion_id`."""
        creadas_info: list[dict[str, object]] = []
        ultimo_res: dict[str, object] = {}
        n_objetivo = max(1, int(max_reels))
        for _ in range(n_objetivo):
            res_3d = self.producir_reel_3d_y_stories(
                renderizar_3d=bool(renderizar),
                encolar_en_bd=True,
            )
            ultimo_res = res_3d
            if not res_3d.get("ok"):
                break
            cola = dict(res_3d.get("content_queue") or {})
            reel_info = dict(cola.get("reel") or {})
            creadas_info.append({
                "id": reel_info.get("id"),
                "tipo": "video",
                "formato": res_3d.get("formato"),
                "guion_id": res_3d.get("guion_id"),
                "gancho": reel_info.get("gancho", ""),
                "estado": reel_info.get("estado", ""),
                "stories": cola.get("stories") or [],
            })
        if not creadas_info:
            return {
                "ok": False,
                "creada": False,
                "creadas": 0,
                "origen": "banco_local_cero_usd",
                "motivo": str(ultimo_res.get("motivo") or f"Fallback $0 sin piezas ({motivo})"),
                "costo_usd": 0.0,
            }
        primera = creadas_info[0]
        return {
            "ok": True,
            "creada": True,
            "creadas": len(creadas_info),
            "id": primera.get("id"),
            "tipo": "video",
            "formato": primera.get("formato"),
            "guion_id": primera.get("guion_id"),
            "estado": primera.get("estado"),
            "piezas": creadas_info,
            "origen": "banco_local_cero_usd",
            "motivo_fallback": motivo,
            "publicado": False,
            "costo_usd": 0.0,
            "render": ultimo_res.get("render") or {},
        }

    def crear_pieza_del_dia(
        self, *, tipo_forzado: str = "", renderizar: bool = True, aprobar: bool = True,
    ) -> dict[str, object]:
        formato_elegido = (
            tipo_forzado if tipo_forzado in database.CONTENT_TIPOS
            else elegir_formato_sugerido(self.conf)
        )
        if bool(self.conf.get("solo_reels")) and formato_elegido != "video":
            return {
                "ok": False,
                "creada": False,
                "motivo": (
                    f"CONTENT_SOLO_REELS=true activo: presupuesto 100% reservado para Reels ('video'); "
                    f"se omite '{formato_elegido}'."
                ),
                "costo_usd": 0.0,
            }
        bloqueados_ig = set(self.conf.get("tipos_bloqueados_ig") or ())
        if formato_elegido in bloqueados_ig:
            return {
                "ok": False,
                "creada": False,
                "motivo": (
                    f"Tipo '{formato_elegido}' tiene tope diario 0 en Instagram "
                    "(ig_publisher.limites_diarios_ig); no se genera para evitar piezas atascadas."
                ),
                "costo_usd": 0.0,
            }

        # Modo autónomo explícito a $0: usa directo el banco local rotativo 3D sin tocar Anthropic
        if bool(self.conf.get("modo_cero_usd")) and not self.simulado and formato_elegido == "video":
            creadas_v = database.content_created_today_by_tipo().get("video", 0) if database.DB_PATH.exists() else 0
            if creadas_v >= int(self.conf["max_videos"]):
                return {
                    "ok": False, "creada": False, "costo_usd": 0.0,
                    "motivo": f"Cuota diaria de Reels ya cumplida ({creadas_v}/{self.conf['max_videos']}).",
                }
            return self._ejecutar_fallback_cero_usd(renderizar=renderizar, motivo="CONTENT_MODO_CERO_USD=true")

        bloqueo = self.guardas_previas()
        if bloqueo:
            return {"ok": False, "creada": False, "motivo": bloqueo, "costo_usd": 0.0}

        system_prompt = construir_system_prompt_contenido()
        contexto_estable = construir_contexto_estable()
        # Un plan por reel, elegido por el código contra `reels_log.md`. Si la pieza de hoy no
        # es un reel no se gasta ninguno: el log solo cuenta reels.
        planes = asignar_casos(reel_plan.proponer_varios(1)) if formato_elegido == "video" else []
        contexto = construir_contexto_creativo(tipo_forzado=formato_elegido, planes=planes,
                                               incluir_estable=False)

        if self.simulado:
            return {
                "ok": True,
                "creada": False,
                "dry_run": True,
                "motivo": "dry_run_sin_api",
                "formato_sugerido": formato_elegido,
                "faltantes_hoy": calcular_faltantes_hoy(self.conf),
                # Lo cacheado completo: el prompt estable MÁS el contexto estable (nichos,
                # aprendizaje y señales). Medir solo el primero escondía 20.092 chars.
                "caracteres_prompt": len(system_prompt) + len(contexto_estable),
                "costo_usd": 0.0,
            }

        ganchos_previos = {g.lower().strip() for g in _ganchos_a_evitar()}
        nichos_video_bloqueados = _nichos_de_reel_a_evitar()
        escenas_usadas_hoy = content_manager.escenas_usadas_hoy()

        propuesta_valida = self._intentar_pieza_cascada_gratis(
            contexto, system_prompt, contexto_estable, ganchos_previos,
            nichos_video_bloqueados=nichos_video_bloqueados,
            escenas_usadas_hoy=escenas_usadas_hoy,
            plan_reel=planes[0] if planes else None,
        )
        if propuesta_valida is not None:
            if self.dry_run:
                return {
                    "ok": True, "creada": False, "dry_run": True,
                    "propuesta": propuesta_valida,
                    "motor": "cascada_gratis",
                    "costo_usd": round(self.costo_corrida, 6),
                }
            content_id = self._encolar_propuesta(propuesta_valida, aprobar=aprobar)
            salida: dict[str, object] = {
                "ok": True, "creada": True, "id": content_id,
                "tipo": propuesta_valida["tipo"], "gancho": propuesta_valida["gancho"],
                "motor": "cascada_gratis",
                "costo_usd": round(self.costo_corrida, 6),
            }
            if renderizar:
                gen = content_manager.generar(content_id)
                salida["generado"] = bool(gen.get("generado"))
                salida["archivo"] = gen.get("archivo", "")
                if not gen.get("generado"):
                    salida["error_render"] = gen.get("error", "")
            return salida

        api_key = (self.cfg.get("ANTHROPIC_API_KEY") or "").strip()
        mensajes: list[dict] = [{"role": "user", "content": contexto}]
        ultimo_error = "sin_propuesta"

        while self.turno < MAX_TURNOS_CONTENIDO:
            if self._presupuesto_agotado_en_loop():
                ultimo_error = "tope_gasto"
                break
            self.turno += 1
            import llm_router  # noqa: PLC0415

            try:
                respuesta = self.router.completar(
                    nivel=llm_router.NIVEL_ESTANDAR,
                    tipo_tarea="guion_reel",
                    modulo="reels",
                    system=_bloques_system(system_prompt, contexto_estable),
                    tools=HERRAMIENTA_PIEZA,
                    messages=mensajes,
                    max_tokens=MAX_TOKENS_CONTENIDO,
                    output_config={"effort": "low"},
                    activar_cache=True,
                )
            except (sales_agent.ErrorAPI, llm_router.ErrorRouterLLM) as err:
                self._log("reels:content_brain_error", resultado=str(err)[:400])
                if formato_elegido == "video":
                    return self._ejecutar_fallback_cero_usd(
                        renderizar=renderizar,
                        motivo=f"fallback_api_error: {str(err)[:160]}",
                    )
                return {"ok": False, "creada": False, "motivo": f"API: {err}",
                        "costo_usd": round(self.costo_corrida, 6)}

            uso = respuesta.get("usage", {}) or {}
            meta_r = respuesta.get("_router") or {}
            costo = float(meta_r.get("costo_usd") or sales_agent.calcular_costo_usd(self.modelo, uso))
            self.costo_corrida += costo
            self._log("reels:content_brain_api", resultado=f"stop={respuesta.get('stop_reason')}",
                      uso=uso, costo_usd=costo, nivel_router=str(meta_r.get("nivel") or ""))

            contenido = respuesta.get("content", []) or []
            mensajes.append({"role": "assistant", "content": contenido})
            tools = [b for b in contenido if b.get("type") == "tool_use" and b.get("name") == "proponer_pieza"]
            if not tools:
                ultimo_error = "modelo_no_llamo_proponer_pieza"
                break

            bloque = tools[0]
            datos = bloque.get("input") or {}
            ok_pieza, detalle_o_limpia = self._validar_propuesta(
                datos, ganchos_previos, nichos_video_bloqueados=nichos_video_bloqueados,
                escenas_usadas_hoy=escenas_usadas_hoy,
                plan_reel=planes[0] if planes else None,
            )
            if ok_pieza and isinstance(detalle_o_limpia, dict):
                propuesta_valida = detalle_o_limpia
                break

            motivo_txt = str(detalle_o_limpia)
            ultimo_error = motivo_txt
            self._log("content_brain_bloqueado",
                      argumentos=json.dumps(datos, ensure_ascii=False),
                      resultado="rechazado por guarda", bloqueado=motivo_txt)
            mensajes.append({
                "role": "user",
                "content": [{
                    "type": "tool_result",
                    "tool_use_id": bloque.get("id"),
                    "content": (
                        f"RECHAZADO por guarda en código: {motivo_txt}. "
                        "Propón otra pieza completamente libre de números, precios, porcentajes, "
                        "monedas, links y sin repetir ganchos previos."
                    ),
                    "is_error": True,
                }],
            })

        if not propuesta_valida:
            return {"ok": False, "creada": False, "motivo": ultimo_error,
                    "costo_usd": round(self.costo_corrida, 6)}

        if self.dry_run:
            return {
                "ok": True, "creada": False, "dry_run": True,
                "propuesta": propuesta_valida,
                "costo_usd": round(self.costo_corrida, 6),
            }

        content_id = self._encolar_propuesta(propuesta_valida, aprobar=aprobar)
        salida: dict[str, object] = {
            "ok": True, "creada": True, "id": content_id,
            "tipo": propuesta_valida["tipo"], "gancho": propuesta_valida["gancho"],
            "costo_usd": round(self.costo_corrida, 6),
        }
        if renderizar:
            gen = content_manager.generar(content_id)
            salida["generado"] = bool(gen.get("generado"))
            salida["archivo"] = gen.get("archivo", "")
            if not gen.get("generado"):
                salida["error_render"] = gen.get("error", "")
        return salida

    def planear_y_crear_lote_diario(
        self, *, renderizar: bool = True, aprobar: bool = True, max_renders_video: int = 1,
    ) -> dict[str, object]:
        """Planea en una sola llamada eficiente el mix diario faltante (ej. 2 Reels + 1 Post + 2 Historias)
        y renderiza sin ahogar el presupuesto compartido ni bloquear el ciclo comercial.
        """
        faltantes = calcular_faltantes_hoy(self.conf)
        if self.simulado:
            return {
                "ok": True,
                "creadas": 0,
                "dry_run": True,
                "motivo": "dry_run_sin_api",
                "faltantes_hoy": faltantes,
                "cuota_diaria": {
                    "video": self.conf["max_videos"],
                    "post": self.conf["max_posts"],
                    "historia": self.conf["max_historias"],
                    "carrusel": self.conf["max_carruseles"],
                    "total": self.conf["max_piezas"],
                },
                "costo_usd": 0.0,
            }

        # Si ya no faltan piezas por pensar hoy, igual adelanta renders pendientes (0 USD).
        if not faltantes:
            renders_pend = self._renderizar_pendientes_aprobadas(max_renders_video=max_renders_video) if renderizar else []
            return {
                "ok": True,
                "creadas": 0,
                "motivo": f"Cuota diaria ya planeada ({self.conf['max_piezas']}).",
                "renderizadas_pendientes": renders_pend,
                "costo_usd": 0.0,
            }

        # Modo autónomo explícito a $0: genera Reels 3D + 2 Stories directo desde el banco local sin tocar Anthropic
        if bool(self.conf.get("modo_cero_usd")) and "video" in faltantes:
            videos_faltan = sum(1 for t in faltantes if t == "video")
            cupo_latido = min(videos_faltan, max(1, int(max_renders_video)))
            return self._ejecutar_fallback_cero_usd(
                renderizar=renderizar,
                motivo="CONTENT_MODO_CERO_USD=true",
                max_reels=cupo_latido,
            )

        bloqueo = self.guardas_previas()
        if bloqueo:
            renders_pend = self._renderizar_pendientes_aprobadas(max_renders_video=max_renders_video) if renderizar else []
            return {
                "ok": False, "creadas": 0, "motivo": bloqueo,
                "renderizadas_pendientes": renders_pend, "costo_usd": 0.0,
            }

        # Si solo falta 1 pieza, usa el flujo unitario directo.
        if len(faltantes) == 1:
            unica = self.crear_pieza_del_dia(
                tipo_forzado=faltantes[0], renderizar=False, aprobar=aprobar,
            )
            renders = self._renderizar_pendientes_aprobadas(max_renders_video=max_renders_video) if renderizar else []
            unica["creadas"] = 1 if unica.get("creada") else 0
            unica["renderizadas"] = renders
            return unica

        system_prompt = construir_system_prompt_contenido()
        # Los nichos, el aprendizaje de mercado y las señales reales no cambian entre tandas:
        # viajan UNA vez en el tramo cacheado, no 7 veces a precio de entrada (ver
        # `construir_contexto_estable`).
        contexto_estable = construir_contexto_estable()
        # Los reels del día se encadenan entre sí: sin esto los dos saldrían con el mismo plan.
        planes = asignar_casos(reel_plan.proponer_varios(sum(1 for t in faltantes if t == "video")))
        api_key = (self.cfg.get("ANTHROPIC_API_KEY") or "").strip()
        ganchos_previos = {g.lower().strip() for g in _ganchos_a_evitar()}
        # Crece también dentro de este mismo lote: 2 reels del mismo día no pueden compartir nicho,
        # pero un post/historia/carrusel sí puede reforzar el nicho de un reel del día (no se le suma aquí).
        nichos_video_bloqueados = _nichos_de_reel_a_evitar()
        escenas_usadas_hoy = content_manager.escenas_usadas_hoy()

        aceptadas: list[dict] = []
        ultimo_error = "sin_propuestas"
        llamadas = 0
        corte_presupuesto = False

        # Cola, no bucle fijo: una tanda que se corta en `max_tokens` se PARTE y vuelve a
        # entrar más chica (antes se abandonaba y la llamada pagada no dejaba nada), y lo que
        # quedó sin escribir se reintenta en una segunda ronda si sobran llamadas y saldo.
        cola_tandas: list[dict] = [{"tipos": t, "breve": False} for t in _tandas_de_piezas(faltantes)]
        segunda_ronda_hecha = False
        tipos_cortados: set[str] = set()
        while cola_tandas:
            if corte_presupuesto or llamadas >= MAX_LLAMADAS_LOTE_DIARIO:
                break
            tanda = cola_tandas.pop(0)
            pendientes_pedir = list(tanda["tipos"])
            # Una tanda que ya se cortó una vez vuelve pidiendo el storyboard mínimo: lo que
            # se desborda es el storyboard, no el guion (un reel válido ocupa 1.231 tokens de
            # salida y los que se cortaron iban camino de 4.000).
            storyboard_breve = bool(tanda.get("breve"))
            # Conversación nueva por tanda: una respuesta cortada no se arrastra al
            # reintento ni se vuelve a pagar como tokens de entrada.
            videos_hechos = sum(1 for a in aceptadas if a.get("tipo") == "video")
            mensajes: list[dict] = [{"role": "user", "content": construir_contexto_creativo(
                formatos_lote=pendientes_pedir, planes=planes[videos_hechos:],
                ganchos_extra={a["gancho"] for a in aceptadas},
                escenas_ocupadas=set(escenas_usadas_hoy),
                nichos_video_extra=set(nichos_video_bloqueados),
                storyboard_breve=storyboard_breve,
                incluir_estable=False)}]

            intentos = 0
            while (pendientes_pedir and intentos < MAX_INTENTOS_POR_TANDA
                   and llamadas < MAX_LLAMADAS_LOTE_DIARIO):
                intentos += 1
                if self._presupuesto_agotado_en_loop():
                    ultimo_error = "tope_gasto"
                    corte_presupuesto = True
                    break
                self.turno += 1
                llamadas += 1
                import llm_router  # noqa: PLC0415

                try:
                    respuesta = self.router.completar(
                        nivel=llm_router.NIVEL_ESTANDAR,
                        tipo_tarea="guion_reel",
                        modulo="reels",
                        system=_bloques_system(system_prompt, contexto_estable),
                        tools=HERRAMIENTA_PLAN_DIARIO,
                        messages=mensajes,
                        max_tokens=MAX_TOKENS_PLAN_DIARIO,
                        output_config={"effort": "low"},
                        activar_cache=True,
                    )
                except (sales_agent.ErrorAPI, llm_router.ErrorRouterLLM) as err:
                    self._log("reels:content_brain_error", resultado=str(err)[:400])
                    ultimo_error = f"API: {err}"
                    break

                uso = respuesta.get("usage", {}) or {}
                meta_r = respuesta.get("_router") or {}
                costo = float(meta_r.get("costo_usd") or sales_agent.calcular_costo_usd(self.modelo, uso))
                corte = str(respuesta.get("stop_reason") or "")
                self.costo_corrida += costo
                self._log("reels:content_brain_plan_api", resultado=f"stop={corte}",
                          uso=uso, costo_usd=costo, nivel_router=str(meta_r.get("nivel") or ""))

                contenido = respuesta.get("content", []) or []
                tools = [b for b in contenido if b.get("type") == "tool_use" and b.get("name") == "proponer_plan_diario"]
                if not tools:
                    # Cuando el corte ocurre DENTRO del `tool_use`, la API no devuelve el bloque:
                    # no hay nada que parsear y la llamada queda pagada. Hasta el 2026-12-04 este
                    # camino hacía `break` SIN registrar nada —8 cortes y 0,89 USD invisibles en
                    # el panel— y la tanda se perdía entera. Ahora se anota y se RESCATA: si la
                    # tanda traía varias piezas se parte en dos y vuelve a la cola (una tanda más
                    # chica sí cabe); si era un reel solo, se reintenta una vez pidiendo el
                    # storyboard mínimo, que es justo lo que se desborda.
                    ultimo_error = (
                        f"respuesta cortada en max_tokens pidiendo {pendientes_pedir}: la tanda no cabe"
                        if corte == "max_tokens" else "modelo_no_llamo_proponer_plan_diario"
                    )
                    self._log("content_brain_bloqueado",
                              argumentos=json.dumps({"pendientes": pendientes_pedir,
                                                     "stop": corte}, ensure_ascii=False),
                              resultado=("tanda cortada sin tool_use" if corte == "max_tokens"
                                         else "el modelo no llamó a la herramienta"),
                              bloqueado=ultimo_error[:300])
                    if corte == "max_tokens":
                        tipos_cortados.update(pendientes_pedir)
                        cola_tandas[:0] = _partir_tanda(
                            pendientes_pedir, ya_rescatada=bool(tanda.get("rescatada")))
                    break

                bloque = tools[0]
                crudas = _piezas_del_bloque(bloque)
                errores_lote: list[str] = []
                restantes_por_tipo: dict[str, int] = {}
                for t in pendientes_pedir:
                    restantes_por_tipo[t] = restantes_por_tipo.get(t, 0) + 1

                for idx_p, item in enumerate(crudas):
                    if len(aceptadas) >= len(faltantes):
                        break
                    if not isinstance(item, dict):
                        errores_lote.append(f"pieza {idx_p + 1}: no llegó como objeto")
                        continue
                    # A cada reel aceptado le toca el siguiente plan de la tanda, en orden.
                    usados = sum(1 for a in aceptadas if a.get("tipo") == "video")
                    ok_p, det = self._validar_propuesta(
                        item or {}, ganchos_previos, nichos_video_bloqueados=nichos_video_bloqueados,
                        escenas_usadas_hoy=escenas_usadas_hoy,
                        plan_reel=planes[usados] if usados < len(planes) else None,
                    )
                    if not ok_p or not isinstance(det, dict):
                        errores_lote.append(f"pieza {idx_p + 1}: {det}")
                        continue
                    t_pieza = det["tipo"]
                    if restantes_por_tipo.get(t_pieza, 0) <= 0:
                        continue
                    restantes_por_tipo[t_pieza] -= 1
                    ganchos_previos.add(det["gancho"].lower().strip())
                    escenas_usadas_hoy.add(det["escena"])
                    if t_pieza == "video":
                        nichos_video_bloqueados.add(det["nicho"].lower().strip())
                    aceptadas.append(det)

                nuevos_pendientes: list[str] = []
                for t in ("video", "historia", "post", "carrusel"):
                    nuevos_pendientes.extend([t] * max(0, restantes_por_tipo.get(t, 0)))
                pendientes_pedir = nuevos_pendientes

                if not pendientes_pedir:
                    break

                ultimo_error = "; ".join(errores_lote[:4]) or "faltaron piezas válidas en el plan"
                if corte == "max_tokens":
                    # El bloque de herramienta llegó incompleto: seguir la conversación ENCIMA
                    # paga otra vez un contexto inservible (01-dic, 0,0424 USD). Pero abandonar
                    # también tira lo que falta: lo que no cupo vuelve a la cola partido, en
                    # conversación nueva. Las piezas completas de esta misma respuesta ya
                    # quedaron aceptadas arriba.
                    ultimo_error = f"{ultimo_error} (respuesta cortada: la tanda no cabe)"
                    self._log("content_brain_bloqueado",
                              argumentos=json.dumps({"pendientes": pendientes_pedir}, ensure_ascii=False),
                              resultado="tanda cortada en max_tokens", bloqueado=ultimo_error[:300])
                    tipos_cortados.update(pendientes_pedir)
                    cola_tandas[:0] = _partir_tanda(
                        pendientes_pedir, ya_rescatada=bool(tanda.get("rescatada")))
                    break
                self._log("content_brain_bloqueado",
                          argumentos=json.dumps({"pendientes": pendientes_pedir}, ensure_ascii=False),
                          resultado="reintento parcial de lote", bloqueado=ultimo_error[:300])
                mensajes.append({"role": "assistant", "content": contenido})
                mensajes.append({
                    "role": "user",
                    "content": [{
                        "type": "tool_result",
                        "tool_use_id": bloque.get("id"),
                        "content": (
                            f"Algunas piezas fueron rechazadas ({ultimo_error}). "
                            f"Entrega ÚNICAMENTE las {len(pendientes_pedir)} piezas faltantes de tipos "
                            f"{pendientes_pedir}, cero números/precios/porcentajes/links. "
                            + _recordatorio_de_estado(escenas_usadas_hoy, ganchos_previos,
                                                      nichos_video_bloqueados, pendientes_pedir)
                        ),
                        "is_error": True,
                    }],
                })

            if (not cola_tandas and not segunda_ronda_hecha and not corte_presupuesto
                    and aceptadas and len(aceptadas) < len(faltantes)):
                # Una segunda ronda por lo que faltó, UNA sola vez. Ahora sí tiene sentido
                # pagarla: el prompt ya lleva los ganchos, escenas y nichos que la corrida
                # quemó, que es justo lo que hacía fallar al primer intento. El 2026-12-04 el
                # día terminó en 4 de 5 piezas con 4 llamadas del cupo sin usar.
                #
                # `aceptadas` tiene que traer algo: si la corrida no logró NI UNA pieza, el
                # problema no es que el modelo escriba a ciegas y otra ronda es gasto doble.
                segunda_ronda_hecha = True
                nuevas = _tandas_de_piezas(_tipos_faltantes(faltantes, aceptadas))
                if llamadas + len(nuevas) <= MAX_LLAMADAS_LOTE_DIARIO:
                    cola_tandas.extend(
                        {"tipos": t, "breve": bool(tipos_cortados & set(t))} for t in nuevas)

        if not aceptadas:
            if ultimo_error.startswith("API:") and "video" in faltantes:
                videos_faltan = sum(1 for t in faltantes if t == "video")
                cupo_latido = min(videos_faltan, max(1, int(max_renders_video))) if renderizar else videos_faltan
                return self._ejecutar_fallback_cero_usd(
                    renderizar=renderizar,
                    motivo=f"fallback_api_lote: {ultimo_error[:160]}",
                    max_reels=cupo_latido,
                )
            return {"ok": False, "creadas": 0, "motivo": ultimo_error,
                    "costo_usd": round(self.costo_corrida, 6)}

        if self.dry_run:
            return {
                "ok": True, "creadas": 0, "dry_run": True,
                "propuestas": aceptadas,
                "costo_usd": round(self.costo_corrida, 6),
            }

        ids_creados: list[dict[str, object]] = []
        for prop in aceptadas:
            cid = self._encolar_propuesta(prop, aprobar=aprobar)
            ids_creados.append({"id": cid, "tipo": prop["tipo"], "gancho": prop["gancho"]})

        renders = self._renderizar_pendientes_aprobadas(max_renders_video=max_renders_video) if renderizar else []
        return {
            "ok": True,
            "creadas": len(ids_creados),
            "piezas": ids_creados,
            "renderizadas": renders,
            "costo_usd": round(self.costo_corrida, 6),
        }

    def _validar_propuesta(
        self, datos: dict, ganchos_previos: set[str], *,
        nichos_video_bloqueados: set[str] | None = None,
        escenas_usadas_hoy: set[str] | None = None,
        plan_reel: dict | None = None,
    ) -> tuple[bool, dict | str]:
        tipo = str(datos.get("tipo") or "video").strip().lower()
        if tipo not in database.CONTENT_TIPOS:
            return False, f"tipo inválido: {tipo}"
        gancho = " ".join(str(datos.get("gancho") or "").split()).strip()
        if not gancho:
            return False, "gancho vacío"
        if gancho.lower() in ganchos_previos:
            return False, f"gancho repetido: '{gancho}'"
        # Parecerse tampoco vale. Antes solo se comparaba la frase LITERAL, así que bastaba
        # cambiar unas palabras para esquivarla: el prompt decía "prohibido parecerse" y una
        # instrucción se diluye, una guarda no. Pilla el gancho reordenado (parecido por
        # palabras) y el gancho reescrito (mismo par de palabras con contenido seguidas).
        motivo_parecido = reel_plan.parecido_a_alguno(gancho, sorted(ganchos_previos))
        if motivo_parecido:
            return False, f"gancho que se parece a uno ya usado: {motivo_parecido}"

        bloques_raw = datos.get("bloques") or []
        bloques = [" ".join(str(b).split()).strip() for b in bloques_raw if str(b).strip()][:content_manager.MAX_BLOQUES]
        if tipo == "video" and len(bloques) < 2:
            return False, "un video Reel necesita al menos 2 bloques de desarrollo"
        if tipo == "video":
            # El presupuesto de duración por `ritmo` (`reel_plan`). Se rechaza, no se recorta: el
            # ÚLTIMO bloque es el cierre hablado del reel, así que truncar dejaría la pieza sin
            # cierre — peor que no tenerla. El reintento del cerebro la vuelve a escribir corta.
            ritmo_plan = (plan_reel or {}).get("ritmo")
            fallos_pre = reel_plan.revisar_presupuesto(ritmo_plan, [gancho, *bloques])
            if fallos_pre:
                return False, "presupuesto de duración: " + "; ".join(fallos_pre)
        if tipo == "carrusel":
            if len(bloques) < content_manager.MIN_LAMINAS_CARRUSEL:
                return False, (f"un carrusel necesita al menos {content_manager.MIN_LAMINAS_CARRUSEL} "
                               "láminas de desarrollo en `bloques`")
            bloques = bloques[:content_manager.MAX_LAMINAS_CARRUSEL]

        cierre_defecto = {
            "historia": "Responde esta historia con tu caso",
            "carrusel": content_manager.CIERRE_CARRUSEL_DEFECTO,
        }.get(tipo, content_manager.LINEA_MARCA)
        cierre = " ".join(str(datos.get("cierre") or cierre_defecto).split()).strip()
        caption = str(datos.get("caption") or "").strip()
        nicho = " ".join(str(datos.get("nicho") or "general").split()).strip()[:60]
        nicho_clave = nicho.lower()
        if tipo == "video" and nicho_clave in (nichos_video_bloqueados or set()):
            return False, (f"tema de video repetido: '{nicho}' ya se usó en otro REEL en los últimos "
                            f"{DIAS_SIN_REPETIR_TEMA_VIDEO} días (otros formatos sí pueden reforzar el mismo nicho)")

        try:
            escena = content_manager.normalizar_escena(str(datos.get("escena") or "contraste"))
            etiquetas = content_manager.normalizar_etiquetas(
                [str(x).replace("|", " ").replace(";", " ")[:content_manager.MAX_LARGO_ETIQUETA]
                 for x in (datos.get("etiquetas") or [])]
            )
        except ValueError as exc:
            return False, str(exc)

        usadas_hoy = escenas_usadas_hoy or set()
        # Si ya se usaron las 4 escenas hoy no hay de otra: se deja repetir en vez de trabar el día.
        if escena in usadas_hoy and len(usadas_hoy) < len(content_manager.ESCENAS):
            return False, (f"escena visual repetida: '{escena}' ya se usó hoy en otra pieza "
                            f"(quedan libres: {', '.join(e for e in content_manager.ESCENAS if e not in usadas_hoy)})")

        # Lo que sugiera el modelo pasa SIEMPRE por la rotación: pedir un formato fuera de
        # ella es una decisión humana (`generar --formato`), no del cerebro.
        formato_pieza = (content_manager.elegir_formato(str(datos.get("formato") or ""))
                         if tipo == "video" else "")
        planos = (
            content_manager.normalizar_planos(reel_visual.leer_planos(datos.get("planos")), formato_pieza)
            if tipo == "video" else []
        )
        socio: dict = {}
        textos_pantalla: list[str] = []
        if formato_pieza == "socio":
            # El storyboard se arma AQUÍ, no en el render: si el cerebro devolvió una escena
            # vacía o se saltó el plan, la pieza se rechaza antes de gastar voz y 30 min de
            # render. Es la diferencia entre "no se pudo" y "salió un video mentiroso".
            plan = dict(plan_reel or reel_plan.proponer())
            frases = [gancho, *bloques]
            try:
                armado = reel_visual.construir_visuales(frases, planos, plan)
            except reel_visual.VisualInvalido as exc:
                return False, f"storyboard: {exc}"
            textos_pantalla = reel_visual.textos_en_pantalla(armado["visuales"])
            remate = " ".join(str(datos.get("remate") or content_manager.LINEA_MARCA).split())[:60]
            socio = {"plan": plan, "remate": remate}
            textos_pantalla.append(remate)

        if tipo == "carrusel":
            # La última línea del guion es la lámina de cierre (ver `content_manager.laminas_carrusel`).
            guion = "\n".join([*bloques, cierre])
        elif formato_pieza == "socio":
            # En `socio` el cierre hablado es el último bloque, escrito con el tipo de cierre
            # que pedía el plan. El guion los lleva todos para que el storyboard cuadre uno a uno.
            guion = "\n".join(bloques)
        else:
            guion = "\n".join(bloques) if tipo in ("video", "historia") else ""
        quemado = list(textos_pantalla if socio else content_manager.tooltips_de(planos))
        motivos = sales_agent.revisar_guarda_precios(
            gancho, guion, cierre, caption, *etiquetas, *quemado)
        if motivos:
            return False, "; ".join(motivos[:5])
        # La guarda del caso: sin permiso escrito no sale el nombre del cliente, ni dicho ni
        # quemado en pantalla. Se revisa lo mismo que la de precios y por el mismo motivo.
        caso_asignado = (socio.get("plan", {}) if socio else {}).get("caso")
        if caso_asignado:
            motivos_caso = casos.revisar_textos(
                caso_asignado["caso"], gancho, guion, cierre, caption, *etiquetas, *quemado)
            if motivos_caso:
                return False, "; ".join(motivos_caso[:4])

        # Blindaje confidencial global (0 tokens): veta nombres privados y el nombre interno del agente.
        import filtro_confidencial  # noqa: PLC0415
        check_conf = filtro_confidencial.escanear_textos(
            gancho, guion, cierre, caption, *etiquetas, *quemado,
            revisar_nombres_propios=False,
        )
        if not check_conf["ok"]:
            return False, "; ".join(check_conf["hallazgos"][:4])

        plan_activo = (socio.get("plan") or {}) if socio else {}
        caso_id_prop = str(
            datos.get("caso_id") or (caso_asignado.get("caso") if isinstance(caso_asignado, dict) else "") or ""
        ).strip()
        formato_antirep = str(
            datos.get("formato_editorial") or plan_activo.get("formato") or formato_pieza or tipo
        ).strip()
        color_fondo_prop = str(datos.get("color_fondo") or "").strip()
        escenario_prop = str(datos.get("escenario") or "").strip()

        if database.DB_PATH.exists():
            motivos_rep = database.verificar_antirepeticion_global(
                caso_id=caso_id_prop,
                nicho=nicho,
                formato=formato_antirep,
                color_fondo=color_fondo_prop,
                escenario=escenario_prop,
                solo_reels_serie=bool(self.conf.get("solo_reels")),
            )
            if motivos_rep:
                return False, "; ".join(motivos_rep[:4])

        caption_completo = cierre if tipo == "historia" else (caption or cierre)
        return True, {
            "tipo": tipo,
            "nicho": nicho,
            "gancho": gancho,
            "guion": guion,
            "cierre": cierre,
            "caption_completo": caption_completo,
            "escena": escena,
            "etiquetas": etiquetas,
            "planos": planos,
            "formato": formato_pieza,
            "socio": socio,
            "caso_id": caso_id_prop,
            "color_fondo": color_fondo_prop,
            "escenario": escenario_prop,
        }

    def producir_reel_3d_y_stories(
        self,
        *,
        guion_estructurado: dict | None = None,
        formato: str = "",
        out_dir: Path | None = None,
        samples: int = 6,
        renderizar_3d: bool = True,
        regenerar_voces: bool = False,
        encolar_en_bd: bool | None = None,
    ) -> dict[str, object]:
        """Pipeline oficial `motor-reels-v2` en modo seguro ($0):
        1. Rota automáticamente entre los 4 formatos 3D (`monologo_directo`, `caminata_noir`,
           `llamada_altavoz`, `brindis_ironico`) sin repetir formato en 2 episodios seguidos ni
           repetir `guion_id` ni muletillas (máx. 1 cada 5 episodios).
        2. Envía al motor 3D local en HP GPU (`D:\\ElSocioWorker`), renderiza `.mp4` + `.ass` + `-14 LUFS`
           y deriva las 2 Stories diarias (`story_01.jpg` encuesta + `story_02.jpg` CTA al perfil) a $0.
        3. Guarda Reel + 2 Stories en `content_queue` con estado `pendiente_aprobacion` (o `generado`
           cuando `REELS_REQUIERE_APROBACION=false`). En `dry_run=True` valida en SQLite temporal aislada
           sin tocar `data/el_socio.db`.
        """
        import render_reel_3d_socio  # noqa: PLC0415

        hist = leer_historial_reels_3d(limite=20)
        hist_formatos = list(hist["formatos"])
        hist_guiones = list(hist["guion_ids"])
        hist_textos = list(hist["textos"])

        if guion_estructurado is not None:
            guion = dict(guion_estructurado)
            if not str(guion.get("formato") or "").strip():
                guion["formato"] = elegir_formato_reel_3d(hist_formatos, formato_preferido=formato)
        else:
            guion = elegir_guion_local_3d(
                formato=formato,
                historial_formatos=hist_formatos,
                historial_guion_ids=hist_guiones,
                historial_textos=hist_textos,
            )

        # En dry_run o formato forzado no bloquear por el historial real si el usuario pidió un formato explícito
        fmt_hist_val = [] if (formato or self.dry_run) else hist_formatos
        txt_hist_val = [] if self.dry_run else hist_textos
        ok_g, errs_g = render_reel_3d_socio.validar_guion_estructurado(
            guion, historial_formatos=fmt_hist_val, historial_textos=txt_hist_val,
        )
        if not ok_g:
            return {"ok": False, "motivo": "Guion rechazado: " + "; ".join(errs_g), "publicado": False}

        ep_id = str(guion.get("episodio_id") or guion.get("guion_id") or "episodio_socio_3d")
        guion_id = str(guion.get("guion_id") or ep_id)
        formato_3d = str(guion.get("formato") or "monologo_directo").strip().lower()
        dest_dir = Path(out_dir) if out_dir else (PROJECT_ROOT / "redes" / "previews" / ep_id)

        render_res: dict[str, object] = {}
        if renderizar_3d:
            render_res = render_reel_3d_socio.producir_episodio_3d(
                guion,
                dest_dir,
                samples=samples,
                regenerar_voces=regenerar_voces,
                historial_formatos=fmt_hist_val,
                historial_textos=txt_hist_val,
            )
            if not render_res.get("ok"):
                return {
                    "ok": False,
                    "motivo": str(render_res.get("motivo") or "Falló render 3D"),
                    "render": render_res,
                    "publicado": False,
                }

        requiere_aprob = requiere_aprobacion_reels(self.cfg)
        estado_destino = "pendiente_aprobacion" if requiere_aprob else "generado"
        debe_encolar = True if encolar_en_bd is None else bool(encolar_en_bd)

        def _guardar_en_cola_activa() -> dict[str, object]:
            nicho = str(guion.get("nicho") or "automatizacion-agencias-estudios")
            gancho_txt = str((guion.get("gancho") or {}).get("texto") or "")
            mono_txt = "\n".join(
                str(m.get("texto") if isinstance(m, dict) else m)
                for m in (guion.get("monologo") or [])
            )
            cta_txt = str((guion.get("remate_cta") or {}).get("texto") or "")
            guion_completo = "\n".join(x for x in (mono_txt, cta_txt) if x.strip())
            caption_reel = str(guion.get("caption") or f"{gancho_txt}\n\n{cta_txt}").strip()
            mp4_path = str(render_res.get("mp4") or "")
            meta_bloques = {
                "episodio_id": ep_id,
                "guion_id": guion_id,
                "formato": formato_3d,
                "stories": 2,
            }

            enc_reel = content_manager.encolar(
                tipo="video",
                gancho=gancho_txt,
                guion=guion_completo,
                caption=caption_reel,
                nicho=nicho,
                nota=f"motor-reels-v2 3D ({ep_id}) · guion_bloques={json.dumps(meta_bloques, ensure_ascii=False)}",
                escena="contraste",
                etiquetas=["El Socio", "Sistema activo"],
                formato="socio",
                caso_id=str(guion.get("caso_id") or ""),
                color_fondo="carbon",
                escenario=f"terraza-{formato_3d}",
            )
            reel_id = int(enc_reel["id"])
            fila_reel = database.update_content(reel_id, estado=estado_destino, archivo=mp4_path)

            stories_meta = dict(render_res.get("stories") or {})
            stories_cfg = dict(guion.get("stories") or {})
            filas_stories: list[dict[str, object]] = []
            for skey, s_def_kicker in (("story_01", "Problema y encuesta"), ("story_02", "CTA al perfil")):
                scfg = dict(stories_cfg.get(skey) or {})
                sren = dict(stories_meta.get(skey) or {})
                st_gancho = str(scfg.get("titular") or gancho_txt)
                st_guion = str(scfg.get("pregunta_encuesta") or scfg.get("cta_principal") or s_def_kicker)
                st_caption = str(scfg.get("cta_sub") or scfg.get("cuerpo") or "Responde esta historia con tu caso")
                enc_st = content_manager.encolar(
                    tipo="historia",
                    gancho=st_gancho,
                    guion=st_guion,
                    caption=st_caption,
                    nicho=nicho,
                    nota=f"story derivada de reel #{reel_id} ({ep_id}/{skey}) · guion_id={guion_id}",
                    escena="contraste",
                    etiquetas=["El Socio"],
                    caso_id=str(guion.get("caso_id") or ""),
                    color_fondo="carbon",
                    escenario=f"terraza-{formato_3d}",
                )
                st_id = int(enc_st["id"])
                fila_st = database.update_content(
                    st_id, estado=estado_destino, archivo=str(sren.get("archivo") or ""),
                )
                filas_stories.append({
                    "id": st_id,
                    "clave": skey,
                    "estado": (fila_st or {}).get("estado", estado_destino),
                    "archivo": (fila_st or {}).get("archivo", ""),
                    "gancho": st_gancho,
                })

            return {
                "reel": {
                    "id": reel_id,
                    "tipo": "video",
                    "formato": formato_3d,
                    "guion_id": guion_id,
                    "estado": (fila_reel or {}).get("estado", estado_destino),
                    "archivo": (fila_reel or {}).get("archivo", ""),
                    "gancho": gancho_txt,
                },
                "stories": filas_stories,
            }

        cola_info: dict[str, object] = {}
        if debe_encolar:
            if self.dry_run:
                import tempfile  # noqa: PLC0415
                orig_db = database.DB_PATH
                with tempfile.TemporaryDirectory(prefix="cb_3d_dryrun_") as tmp_db_dir:
                    try:
                        database.DB_PATH = Path(tmp_db_dir) / "dryrun_queue.db"
                        database.init_db()
                        cola_info = _guardar_en_cola_activa()
                        cola_info["bd_aislada_dry_run"] = True
                    finally:
                        database.DB_PATH = orig_db
            else:
                database.init_db()
                cola_info = _guardar_en_cola_activa()
                cola_info["bd_aislada_dry_run"] = False

        return {
            "ok": True,
            "dry_run": self.dry_run,
            "requiere_aprobacion": requiere_aprob,
            "estado_cola": estado_destino,
            "publicado": False,
            "costo_usd": 0.0,
            "episodio_id": ep_id,
            "guion_id": guion_id,
            "formato": formato_3d,
            "guion_estructurado": guion,
            "render": render_res,
            "content_queue": cola_info,
        }


# ------------------------------------------------------------------ Banco local $0 (10 guiones, 4 formatos, 20–30 s)

_PIE_STORY_01 = "Responde A o B en esta historia · Episodio completo en mi perfil"

BANCO_GUIONES_3D: tuple[dict[str, object], ...] = (
    # 1) monologo_directo (~57 palabras -> ~22.5 s)
    {
        "guion_id": "g01_bandeja_madrugada",
        "episodio_id": "ep_g01_bandeja_madrugada",
        "formato": "monologo_directo",
        "vaso_brindis": False,
        "titulo": "La bandeja llena en la madrugada",
        "nicho": "automatizacion-agencias-estudios",
        "caso_id": "identidad-logos-flujos",
        "gancho": {
            "texto": "Te escriben clientes de noche y contestas cuando ya cerraron en otro lado.",
            "palabra_clave": "cerraron",
        },
        "llamada_cliente": {"activo": False, "texto": "", "palabra_clave": ""},
        "monologo": [
            {
                "texto": "Básicamente haces todo el trabajo difícil para atraer gente interesada y luego los dejas enfriar en visto.",
                "palabra_clave": "enfriar",
            },
            {
                "texto": "Mientras descansas, mi sistema responde al instante, filtra al interesado real y te deja la cita lista.",
                "palabra_clave": "agendada",
            },
        ],
        "remate_cta": {
            "texto": "Deja de operar como call center personal. El enlace está en mi perfil para recuperar tus noches.",
            "palabra_clave": "noches",
            "cta_kicker": "EL SOCIO · SISTEMA ACTIVO",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Responde · Filtra · Agenda citas mientras descansas",
        },
        "caption": (
            "Te desgastas atrayendo gente interesada y luego se enfrían esperando respuesta.\n"
            "Mientras descansas, el sistema responde, filtra y agenda sin rogarte atención."
        ),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · DIAGNÓSTICO NOCTURNO",
                "titular": "¿Dejas clientes en visto hasta el otro día?",
                "palabra_clave": "visto",
                "pregunta_encuesta": "Cuando te escriben de noche, ¿qué pasa en tu negocio?",
                "opciones": ["Contesto tarde y ya se enfriaron", "Ya tengo sistema que agenda solo"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · SISTEMA ACTIVO",
                "titular": "Deja de ser el call center de tu negocio.",
                "palabra_clave": "call center",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "O responde esta historia con tu caso y lo cuadramos.",
            },
        },
    },
    # 2) caminata_noir (~54 palabras -> ~21.5 s)
    {
        "guion_id": "g02_caminata_renders_obra",
        "episodio_id": "ep_g02_caminata_renders_obra",
        "formato": "caminata_noir",
        "vaso_brindis": False,
        "titulo": "Aprobar obra mirando fotos ajenas",
        "nicho": "modelado-3d-espacios",
        "caso_id": "renders-espacios-obra",
        "gancho": {
            "texto": "Aprobaste esa cocina mirando fotos ajenas y ahora toca tumbar el mueble.",
            "palabra_clave": "tumbar",
        },
        "llamada_cliente": {"activo": False, "texto": "", "palabra_clave": ""},
        "monologo": [
            {
                "texto": "La verdad, ningún cliente entiende un plano técnico en blanco y negro. Se imagina una cosa y en obra pide otra.",
                "palabra_clave": "obra",
            },
            {
                "texto": "Con nosotros ves el espacio modelado con luz real antes de cortar una sola tabla.",
                "palabra_clave": "antes",
            },
        ],
        "remate_cta": {
            "texto": "Cierra decisiones claras antes de arrancar. El enlace está en mi perfil.",
            "palabra_clave": "claras",
            "cta_kicker": "EL SOCIO · RENDERS DE OBRA",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Muestra el espacio terminado antes de tocar un muro",
        },
        "caption": (
            "Cuando el cliente solo ve planos técnicos, los cambios siempre aparecen a mitad de obra.\n"
            "Muestra el espacio terminado antes de arrancar y evita reprocesos."
        ),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · OBRA SIN SORPRESAS",
                "titular": "¿Te cambian el diseño a mitad de obra?",
                "palabra_clave": "mitad",
                "pregunta_encuesta": "¿Cómo aprueba hoy tu cliente una remodelación?",
                "opciones": ["Viendo planos y fotos sueltas", "Con renders realistas antes de empezar"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · MODELADO DE ESPACIOS",
                "titular": "Aprueba la obra antes de cortar madera.",
                "palabra_clave": "antes",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "O responde esta historia y cuadramos tu proyecto.",
            },
        },
    },
    # 3) llamada_altavoz (~72 palabras -> ~28.0 s, cliente variada SIN "Socio, ayúdame")
    {
        "guion_id": "g03_llamada_taller_costura",
        "episodio_id": "ep_g03_llamada_taller_costura",
        "formato": "llamada_altavoz",
        "vaso_brindis": False,
        "titulo": "El lote devuelto del taller de costura",
        "nicho": "fichas-tecnicas-ropa",
        "caso_id": "fichas-coleccion-ropa",
        "gancho": {
            "texto": "¿Aló? ¿Otra vez te tocó frenar la colección por culpa del taller?",
            "palabra_clave": "frenar",
        },
        "llamada_cliente": {
            "activo": True,
            "texto": "Oye, me devolvieron el lote de costura porque el taller no entendió el escote ni las costuras.",
            "palabra_clave": "costuras",
        },
        "monologo": [
            {
                "texto": "Bueno, te explico. Mandaste fotos de referencia por chat y esperaste que adivinaran medidas y acabados.",
                "palabra_clave": "adivinaran",
            },
            {
                "texto": "Nosotros te entregamos fichas técnicas claras para que el taller corte exacto a la primera.",
                "palabra_clave": "primera",
            },
        ],
        "remate_cta": {
            "texto": "Deja de repetir muestras cada semana. El enlace está en mi perfil.",
            "palabra_clave": "muestras",
            "cta_kicker": "EL SOCIO · FICHAS DE MODA",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Fichas claras para que tu taller produzca sin adivinar",
        },
        "caption": (
            "Mandar fotos sueltas al taller de costura siempre termina en muestras repetidas.\n"
            "Una ficha técnica clara ahorra tela, semanas y dolores de cabeza."
        ),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · TALLER DE COSTURA",
                "titular": "¿Tu taller adivina medidas con fotos de chat?",
                "palabra_clave": "adivina",
                "pregunta_encuesta": "Al lanzar colección, ¿qué te frena más seguido?",
                "opciones": ["Repetir muestras mal cortadas", "Ya envío ficha técnica completa"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · FICHAS TÉCNICAS",
                "titular": "Que el taller corte bien a la primera.",
                "palabra_clave": "primera",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "O responde esta historia con tu colección.",
            },
        },
    },
    # 4) brindis_ironico (~50 palabras -> ~20.0 s, ÚNICO con vaso_brindis=True)
    {
        "guion_id": "g04_brindis_notas_voz",
        "episodio_id": "ep_g04_brindis_notas_voz",
        "formato": "brindis_ironico",
        "vaso_brindis": True,
        "titulo": "Operar el negocio a punta de notas de voz",
        "nicho": "automatizacion-agencias-estudios",
        "caso_id": "identidad-logos-flujos",
        "gancho": {
            "texto": "Salud por el dueño que todavía dirige su operación a punta de audios eternos.",
            "palabra_clave": "audios",
        },
        "llamada_cliente": {"activo": False, "texto": "", "palabra_clave": ""},
        "monologo": [
            {
                "texto": "Cada tarea vive perdida en un chat distinto y si te desconectas una tarde, todo se frena.",
                "palabra_clave": "frena",
            },
            {
                "texto": "Ordenamos tu flujo completo para que el equipo ejecute sin depender de tu memoria.",
                "palabra_clave": "flujo",
            },
        ],
        "remate_cta": {
            "texto": "Brindo por tu agenda libre. El enlace está en mi perfil.",
            "palabra_clave": "libre",
            "cta_kicker": "EL SOCIO · OPERACIÓN EN ORDEN",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Flujos claros para que tu negocio avance sin perseguir chats",
        },
        "caption": (
            "Si tu negocio se detiene cada vez que sueltas el teléfono, no tienes sistema: tienes dependencia.\n"
            "Ordena la operación de una vez."
        ),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · CAOS OPERATIVO",
                "titular": "¿Tu equipo depende de tus notas de voz?",
                "palabra_clave": "depende",
                "pregunta_encuesta": "Si te desconectas hoy toda la tarde, ¿qué pasa?",
                "opciones": ["Se frena medio negocio", "El sistema sigue andando solo"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · SISTEMA ACTIVO",
                "titular": "Quítate de encima la operación manual.",
                "palabra_clave": "manual",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "O responde esta historia con tu caso.",
            },
        },
    },
    # 5) monologo_directo (~58 palabras -> ~23.0 s)
    {
        "guion_id": "g05_monologo_fotos_tienda",
        "episodio_id": "ep_g05_monologo_fotos_tienda",
        "formato": "monologo_directo",
        "vaso_brindis": False,
        "titulo": "Buen producto con catálogo disparejo",
        "nicho": "ecommerce-catalogo-visual",
        "caso_id": "catalogo-moda-uniforme",
        "gancho": {
            "texto": "Tu producto es bueno, pero tu tienda virtual parece tomada con luces distintas.",
            "palabra_clave": "distintas",
        },
        "llamada_cliente": {"activo": False, "texto": "", "palabra_clave": ""},
        "monologo": [
            {
                "texto": "La gente juzga tu marca en el primer vistazo. Si cada foto tiene otro fondo y otro ángulo, pierdes confianza.",
                "palabra_clave": "confianza",
            },
            {
                "texto": "Armamos tu catálogo visual parejo por lote, listo para tienda y sin depender de sesiones eternas.",
                "palabra_clave": "parejo",
            },
        ],
        "remate_cta": {
            "texto": "Vende con la altura que merece tu marca. El enlace está en mi perfil.",
            "palabra_clave": "altura",
            "cta_kicker": "EL SOCIO · CATÁLOGO VISUAL",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Catálogo uniforme por lote listo para tu tienda virtual",
        },
        "caption": (
            "Un catálogo disparejo hace dudar incluso al comprador que ya quería tu producto.\n"
            "Uniformidad visual real sin frenar tus lanzamientos."
        ),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · TIENDA VIRTUAL",
                "titular": "¿Cada foto de tu tienda tiene otra luz?",
                "palabra_clave": "luz",
                "pregunta_encuesta": "¿Cómo se ve hoy el catálogo de tu tienda?",
                "opciones": ["Mezcla de fotos y fondos", "Todo uniforme y listo para vender"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · CATÁLOGO PRO",
                "titular": "Haz que tu catálogo cierre ventas solo.",
                "palabra_clave": "ventas",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "O responde esta historia con tu tienda.",
            },
        },
    },
    # 6) caminata_noir (~55 palabras -> ~22.0 s)
    {
        "guion_id": "g06_caminata_reels_sin_rumbo",
        "episodio_id": "ep_g06_caminata_reels_sin_rumbo",
        "formato": "caminata_noir",
        "vaso_brindis": False,
        "titulo": "Publicar videos sin que entiendan qué vendes",
        "nicho": "video-reels-marcas",
        "caso_id": "serie-reels-marca",
        "gancho": {
            "texto": "Subes videos todas las semanas y la gente sigue sin saber qué vendes.",
            "palabra_clave": "vendes",
        },
        "llamada_cliente": {"activo": False, "texto": "", "palabra_clave": ""},
        "monologo": [
            {
                "texto": "Improvisar grabaciones de afán solo desgasta tu agenda y llena el perfil de ruido sin dirección.",
                "palabra_clave": "ruido",
            },
            {
                "texto": "Te construimos una serie con guion claro, identidad fija y mensaje directo que sí trae clientes.",
                "palabra_clave": "identidad",
            },
        ],
        "remate_cta": {
            "texto": "Deja de improvisar frente a cámara. El enlace está en mi perfil.",
            "palabra_clave": "improvisar",
            "cta_kicker": "EL SOCIO · VIDEO PARA MARCAS",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Piezas con guion claro y estética propia para tu negocio",
        },
        "caption": (
            "Publicar por cumplir solo quema tu tiempo si nadie entiende en segundos qué resuelves.\n"
            "Dirección clara y estética consistente."
        ),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · CONTENIDO DE MARCA",
                "titular": "¿Subes videos y nadie pregunta por tu servicio?",
                "palabra_clave": "nadie",
                "pregunta_encuesta": "¿Cómo produces hoy los videos de tu marca?",
                "opciones": ["Improvisando cuando sobra tiempo", "Con serie y guion ya planeados"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · SERIE VISUAL",
                "titular": "Convierte tu perfil en vitrina que cierra.",
                "palabra_clave": "cierra",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "O responde esta historia con tu caso.",
            },
        },
    },
    # 7) llamada_altavoz (~71 palabras -> ~27.8 s, cliente variada)
    {
        "guion_id": "g07_llamada_agenda_chats",
        "episodio_id": "ep_g07_llamada_agenda_chats",
        "formato": "llamada_altavoz",
        "vaso_brindis": False,
        "titulo": "Chats acumulados al cerrar el local",
        "nicho": "automatizacion-agencias-estudios",
        "caso_id": "agente-citas-whatsapp",
        "gancho": {
            "texto": "¿Aló? ¿Volviste a amanecer con la bandeja repleta de gente molesta?",
            "palabra_clave": "repleta",
        },
        "llamada_cliente": {
            "activo": True,
            "texto": "Mira, cerramos el local ayer y se quedaron un montón de chats sin respuesta hasta esta mañana.",
            "palabra_clave": "respuesta",
        },
        "monologo": [
            {
                "texto": "Sí, obvio. El comprador que pregunta hoy no espera a que alguien abra el computador mañana.",
                "palabra_clave": "espera",
            },
            {
                "texto": "Te montamos un asistente que contesta natural, resuelve dudas y agenda citas aunque estés dormido.",
                "palabra_clave": "agenda",
            },
        ],
        "remate_cta": {
            "texto": "Atiende rápido sin esclavizarte al celular. El enlace está en mi perfil.",
            "palabra_clave": "celular",
            "cta_kicker": "EL SOCIO · ASISTENTE ACTIVO",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Responde dudas reales y agenda citas sin pausas",
        },
        "caption": (
            "Cerrar el local no debería significar cerrar las ventas hasta el otro día.\n"
            "Un sistema bien armado atiende y agenda mientras descansas."
        ),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · ATENCIÓN INMEDIATA",
                "titular": "¿Amaneces con chats que ya se enfriaron?",
                "palabra_clave": "enfriaron",
                "pregunta_encuesta": "¿Quién responde los mensajes cuando cierras el local?",
                "opciones": ["Nadie hasta el otro día", "Un sistema automático que agenda"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · CITAS EN AUTOMÁTICO",
                "titular": "Que ningún interesado se quede esperando.",
                "palabra_clave": "esperando",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "O responde esta historia y cuadramos tu flujo.",
            },
        },
    },
    # 8) brindis_ironico (~50 palabras -> ~20.0 s, vaso_brindis=True)
    {
        "guion_id": "g08_brindis_catalogo_mayorista",
        "episodio_id": "ep_g08_brindis_catalogo_mayorista",
        "formato": "brindis_ironico",
        "vaso_brindis": True,
        "titulo": "Mandar fotos sueltas al comprador mayorista",
        "nicho": "catalogo-mayorista-digital",
        "caso_id": "catalogo-mayorista-ordenado",
        "gancho": {
            "texto": "Un brindis por el mayorista que manda carpetas pesadas y fotos sueltas por chat.",
            "palabra_clave": "sueltas",
        },
        "llamada_cliente": {"activo": False, "texto": "", "palabra_clave": ""},
        "monologo": [
            {
                "texto": "El comprador abre el celular, no encuentra tallas ni referencias y termina pidiendo en otra bodega.",
                "palabra_clave": "bodega",
            },
            {
                "texto": "Te armamos un catálogo digital limpio donde el cliente elige referencias en segundos.",
                "palabra_clave": "digital",
            },
        ],
        "remate_cta": {
            "texto": "Haz fácil comprarte al por mayor. El enlace está en mi perfil.",
            "palabra_clave": "mayor",
            "cta_kicker": "EL SOCIO · CATÁLOGO MAYORISTA",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Catálogo ágil para cerrar pedidos sin archivos pesados",
        },
        "caption": (
            "Si tu comprador mayorista tiene que adivinar referencias entre fotos sueltas, pierdes el pedido.\n"
            "Ponle el catálogo claro en la mano."
        ),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · VENTAS AL POR MAYOR",
                "titular": "¿Todavía envías fotos sueltas a mayoristas?",
                "palabra_clave": "sueltas",
                "pregunta_encuesta": "¿Cómo hace pedidos hoy tu comprador mayorista?",
                "opciones": ["Pidiendo fotos por chat", "Desde catálogo digital ordenado"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · CATÁLOGO ÁGIL",
                "titular": "Cierra pedidos mayoristas sin fricción.",
                "palabra_clave": "fricción",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "O responde esta historia con tu catálogo.",
            },
        },
    },
    # 9) monologo_directo (~59 palabras -> ~23.2 s)
    {
        "guion_id": "g09_monologo_propuestas_lentas",
        "episodio_id": "ep_g09_monologo_propuestas_lentas",
        "formato": "monologo_directo",
        "vaso_brindis": False,
        "titulo": "Tardarse días armando propuestas manuales",
        "nicho": "automatizacion-agencias-estudios",
        "caso_id": "libro-4-idiomas",
        "gancho": {
            "texto": "Te demoras días armando una propuesta y cuando la mandas el cliente ya eligió.",
            "palabra_clave": "eligió",
        },
        "llamada_cliente": {"activo": False, "texto": "", "palabra_clave": ""},
        "monologo": [
            {
                "texto": "La verdad, copiar y pegar documentos a mano te roba horas productivas todas las semanas.",
                "palabra_clave": "horas",
            },
            {
                "texto": "Automatizamos tu flujo de documentos para que entregues impecable en minutos, con cero reprocesos y el mismo estándar.",
                "palabra_clave": "minutos",
            },
        ],
        "remate_cta": {
            "texto": "Quítate encima el trabajo repetitivo. El enlace está en mi perfil.",
            "palabra_clave": "repetitivo",
            "cta_kicker": "EL SOCIO · FLUJOS LIMPIOS",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Documentos y entregas listas en minutos sin trabajo manual",
        },
        "caption": (
            "Perder horas repitiendo documentos a mano te quita velocidad frente a clientes listos para decidir.\n"
            "Automatiza lo repetitivo y enfócate en cerrar."
        ),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · VELOCIDAD COMERCIAL",
                "titular": "¿Te tardas días enviando cada propuesta?",
                "palabra_clave": "días",
                "pregunta_encuesta": "¿Cómo armas hoy tus entregas o propuestas?",
                "opciones": ["Editando archivo por archivo", "Con plantilla y flujo automatizado"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · CERO REPROCESOS",
                "titular": "Entrega impecable antes que tu competencia.",
                "palabra_clave": "impecable",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "O responde esta historia con tu proceso.",
            },
        },
    },
    # 10) llamada_altavoz (~71 palabras -> ~27.8 s, cliente variada)
    {
        "guion_id": "g10_llamada_obra_cambios",
        "episodio_id": "ep_g10_llamada_obra_cambios",
        "formato": "llamada_altavoz",
        "vaso_brindis": False,
        "titulo": "Remodelación frenada por malentendido visual",
        "nicho": "modelado-3d-espacios",
        "caso_id": "renders-remodelacion-interior",
        "gancho": {
            "texto": "¿Aló? ¿Te pararon la remodelación justo cuando iban a instalar los muebles?",
            "palabra_clave": "pararon",
        },
        "llamada_cliente": {
            "activo": True,
            "texto": "Acaban de frenar la remodelación porque el dueño dice que así no se imaginaba la cocina.",
            "palabra_clave": "imaginaba",
        },
        "monologo": [
            {
                "texto": "Pasa siempre que vendes un espacio explicándolo de palabra. Nadie ve lo mismo en su cabeza.",
                "palabra_clave": "palabra",
            },
            {
                "texto": "Te entregamos imágenes realistas del proyecto completo para que aprueben todo antes de instalar.",
                "palabra_clave": "aprueben",
            },
        ],
        "remate_cta": {
            "texto": "Evita demoliciones evitables en tu próxima obra. El enlace está en mi perfil.",
            "palabra_clave": "obra",
            "cta_kicker": "EL SOCIO · VISUALIZACIÓN DE OBRA",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Visualiza el resultado real antes de mandar a fabricar",
        },
        "caption": (
            "Vender una remodelación solo de palabra siempre termina en cambios caros en tiempo y desgaste.\n"
            "Aprobación visual antes de fabricar."
        ),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · CERO DEMOLICIONES",
                "titular": "¿Tu cliente imaginó una cocina distinta?",
                "palabra_clave": "distinta",
                "pregunta_encuesta": "¿Alguna vez frenaron obra por un malentendido de diseño?",
                "opciones": ["Sí, nos tocó rehacer todo", "Siempre aprobamos con vista realista"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · MODELADO DE ESPACIOS",
                "titular": "Asegura el visto bueno antes de fabricar.",
                "palabra_clave": "fabricar",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "O responde esta historia con tu proyecto.",
            },
        },
    },
)


def _extraer_meta_guion_bloques(nota: str, escenario: str = "", formato_col: str = "") -> tuple[str, str]:
    """Extrae `(formato_3d, guion_id)` desde `nota` / `escenario` / `formato` de una fila de `content_queue`."""
    import render_reel_3d_socio  # noqa: PLC0415

    fmt = ""
    gid = ""
    txt_nota = str(nota or "")
    m_json = re.search(r"guion_bloques=(\{.*?\})", txt_nota)
    if m_json:
        try:
            obj = json.loads(m_json.group(1))
            if isinstance(obj, dict):
                fmt = str(obj.get("formato") or "").strip().lower()
                gid = str(obj.get("guion_id") or obj.get("episodio_id") or "").strip()
        except ValueError:
            pass
    if not fmt:
        esc = str(escenario or "").strip().lower()
        if esc.startswith("terraza-"):
            cand = esc.removeprefix("terraza-")
            if cand in render_reel_3d_socio.FORMATOS_REEL_3D:
                fmt = cand
    if not fmt and str(formato_col or "").strip().lower() in render_reel_3d_socio.FORMATOS_REEL_3D:
        fmt = str(formato_col).strip().lower()
    return fmt, gid


def leer_historial_reels_3d(limite: int = 20) -> dict[str, list[str]]:
    """Lee últimos Reels en `content_queue` (más recientes primero) para rotar formatos, `guion_id` y muletillas."""
    formatos: list[str] = []
    guion_ids: list[str] = []
    textos: list[str] = []
    if not database.DB_PATH.exists():
        return {"formatos": formatos, "guion_ids": guion_ids, "textos": textos}
    try:
        recientes = database.ultimas_piezas_globales(limit=max(10, int(limite) * 3))
    except Exception:
        return {"formatos": formatos, "guion_ids": guion_ids, "textos": textos}

    for row in recientes:
        if str(row.get("tipo") or "").strip().lower() != "video":
            continue
        fmt, gid = _extraer_meta_guion_bloques(
            str(row.get("nota") or ""),
            str(row.get("escenario") or ""),
            str(row.get("formato") or ""),
        )
        if fmt:
            formatos.append(fmt)
        if gid:
            guion_ids.append(gid)
        texto_ep = " ".join(
            str(row.get(k) or "") for k in ("gancho", "guion", "caption")
        ).strip()
        if texto_ep:
            textos.append(texto_ep)
        if len(textos) >= limite:
            break

    return {"formatos": formatos, "guion_ids": guion_ids, "textos": textos}


def elegir_formato_reel_3d(
    historial_formatos: list[str] | None = None,
    *,
    formato_preferido: str = "",
    formatos_activos: list[str] | None = None,
) -> str:
    """Rota automáticamente entre los formatos 3D activos, prohibiendo repetir el mismo en 2 episodios seguidos."""
    import render_reel_3d_socio  # noqa: PLC0415

    activos = list(formatos_activos or render_reel_3d_socio.FORMATOS_ACTIVOS)
    hist = [
        str(f or "").strip().lower()
        for f in (leer_historial_reels_3d()["formatos"] if historial_formatos is None else historial_formatos)
        if str(f or "").strip().lower() in render_reel_3d_socio.FORMATOS_REEL_3D
    ]
    ultimo = hist[0] if hist else ""
    pref = str(formato_preferido or "").strip().lower()
    if pref in render_reel_3d_socio.FORMATOS_REEL_3D:
        return pref

    candidatos = [f for f in activos if f != ultimo] or list(activos)
    ventana = hist[: max(4, len(activos) * 2)]
    return min(candidatos, key=lambda f: (ventana.count(f), activos.index(f)))


def elegir_guion_local_3d(
    *,
    formato: str = "",
    historial_formatos: list[str] | None = None,
    historial_guion_ids: list[str] | None = None,
    historial_textos: list[str] | None = None,
    formatos_activos: list[str] | None = None,
) -> dict[str, object]:
    """Elige el siguiente guion del banco local $0 respetando:
    1) rotación de formatos (nunca 2 seguidos),
    2) cero repetición de `guion_id` contra `content_queue`,
    3) cero repetición de muletillas en ventana de 4 episodios previos.
    """
    import copy  # noqa: PLC0415
    import render_reel_3d_socio  # noqa: PLC0415

    if historial_formatos is None or historial_guion_ids is None or historial_textos is None:
        h = leer_historial_reels_3d(limite=20)
        if historial_formatos is None:
            historial_formatos = h["formatos"]
        if historial_guion_ids is None:
            historial_guion_ids = h["guion_ids"]
        if historial_textos is None:
            historial_textos = h["textos"]

    fmt_objetivo = elegir_formato_reel_3d(
        historial_formatos, formato_preferido=formato, formatos_activos=formatos_activos,
    )
    usados_set = {str(g).strip() for g in historial_guion_ids if str(g).strip()}

    def _filtrar(pool: list[dict[str, object]], exigir_nuevo: bool) -> list[dict[str, object]]:
        res = []
        for item in pool:
            if exigir_nuevo and str(item["guion_id"]) in usados_set:
                continue
            if render_reel_3d_socio.revisar_muletillas_guion(item, historial_textos):
                continue
            res.append(item)
        return res

    del_formato = [g for g in BANCO_GUIONES_3D if g["formato"] == fmt_objetivo]
    elegibles = _filtrar(del_formato, exigir_nuevo=True)
    if not elegibles and not formato:
        # Si se agotaron los guiones de ese formato, probar otro formato distinto del último
        ultimo = historial_formatos[0] if historial_formatos else ""
        activos = list(formatos_activos or render_reel_3d_socio.FORMATOS_ACTIVOS)
        otros = [g for g in BANCO_GUIONES_3D if g["formato"] in activos and g["formato"] != ultimo]
        elegibles = _filtrar(otros, exigir_nuevo=True)
    if not elegibles:
        # Si ya se recorrió todo el banco completo, reciclar el más antiguo del formato objetivo
        orden_antiguedad = {gid: idx for idx, gid in enumerate(historial_guion_ids)}
        elegibles = sorted(
            del_formato or list(BANCO_GUIONES_3D),
            key=lambda g: -orden_antiguedad.get(str(g["guion_id"]), 999),
        )

    return copy.deepcopy(elegibles[0])


def construir_guion_estructurado_socio(
    *,
    episodio_id: str = "",
    nicho: str = "",
    caso_id: str = "",
    formato: str = "",
    incluir_llamada: bool | None = None,
    historial_formatos: list[str] | None = None,
    historial_guion_ids: list[str] | None = None,
    historial_textos: list[str] | None = None,
) -> dict[str, object]:
    """Construye un guion estructurado por bloques 100% humanizado (20–30 s, cero cifras/precios, $0)
    rotando automáticamente entre los 4 formatos 3D sin repetir `formato` ni `guion_id`."""
    fmt_req = str(formato or "").strip().lower()
    if not fmt_req and incluir_llamada is True:
        fmt_req = "llamada_altavoz"
    guion = elegir_guion_local_3d(
        formato=fmt_req,
        historial_formatos=historial_formatos,
        historial_guion_ids=historial_guion_ids,
        historial_textos=historial_textos,
    )
    if episodio_id:
        guion["episodio_id"] = episodio_id
    if nicho:
        guion["nicho"] = nicho
    if caso_id:
        guion["caso_id"] = caso_id
    return guion


def adaptar_propuesta_a_guion_3d(
    propuesta: dict[str, object],
    *,
    formato: str = "",
    historial_formatos: list[str] | None = None,
) -> dict[str, object]:
    """Adapta una propuesta validada del LLM (`_validar_propuesta`) al esquema de bloques 3D + 2 Stories."""
    import time as _time  # noqa: PLC0415

    gancho = str(propuesta.get("gancho") or "").strip()
    lineas = [ln.strip() for ln in str(propuesta.get("guion") or "").splitlines() if ln.strip()]
    cierre_txt = lineas[-1] if len(lineas) >= 2 else str(propuesta.get("cierre") or "El enlace está en mi perfil.")
    mono_lineas = lineas[:-1] if len(lineas) >= 2 else (lineas or [gancho])
    nicho = str(propuesta.get("nicho") or "general")
    caso_id = str(propuesta.get("caso_id") or "")
    ep_slug = re.sub(r"[^a-z0-9]+", "_", nicho.lower()).strip("_") or "socio"
    fmt_elegido = elegir_formato_reel_3d(
        historial_formatos,
        formato_preferido=formato,
        formatos_activos=["monologo_directo", "caminata_noir", "brindis_ironico"],
    )
    ep_id = f"ep_{ep_slug}_{int(_time.time()) % 10000}"

    return {
        "guion_id": ep_id,
        "episodio_id": ep_id,
        "formato": fmt_elegido,
        "vaso_brindis": fmt_elegido == "brindis_ironico",
        "titulo": f"El Socio — {gancho[:55]}",
        "nicho": nicho,
        "caso_id": caso_id,
        "gancho": {"texto": gancho, "palabra_clave": ""},
        "llamada_cliente": {"activo": False, "texto": "", "palabra_clave": ""},
        "monologo": [{"texto": ln, "palabra_clave": ""} for ln in mono_lineas],
        "remate_cta": {
            "texto": cierre_txt,
            "palabra_clave": "",
            "cta_kicker": "EL SOCIO · SISTEMA ACTIVO",
            "cta_titular": "EL ENLACE ESTÁ",
            "cta_titular_acento": "EN MI PERFIL",
            "cta_subtitulo": "Responde · Filtra · Agenda citas sin rogarte atención",
        },
        "caption": str(propuesta.get("caption_completo") or gancho),
        "stories": {
            "story_01": {
                "kicker": "EL SOCIO · DIAGNÓSTICO NOCTURNO",
                "titular": gancho,
                "palabra_clave": "",
                "pregunta_encuesta": "¿Esto pasa hoy en tu negocio?",
                "opciones": ["Sí, nos pasa seguido", "Ya lo tenemos resuelto"],
                "cuerpo": _PIE_STORY_01,
            },
            "story_02": {
                "kicker": "EL SOCIO · SISTEMA ACTIVO",
                "titular": cierre_txt,
                "palabra_clave": "",
                "cta_principal": "EL ENLACE ESTÁ EN MI PERFIL",
                "cta_sub": "Responde esta historia con tu caso y lo cuadramos.",
            },
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cerebro autónomo de contenido de El Socio.")
    parser.add_argument("--tipo", choices=["", "post", "video", "historia", "carrusel"], default="",
                        help="Forzar 'post', 'video' o 'historia' (vacío = elige automático).")
    parser.add_argument("--plan-diario", action="store_true",
                        help="Planea y encola todo el lote diario faltante en una sola llamada.")
    parser.add_argument("--sin-render", action="store_true",
                        help="Solo pensar y encolar en BD sin llamar al render.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Valida en seco: 0 tokens, 0 BD, 0 render.")
    parser.add_argument("--con-api", action="store_true",
                        help="Junto a --dry-run: prueba el modelo sin guardar ni renderizar.")
    parser.add_argument("--motor-3d", action="store_true",
                        help="Genera 1 Reel 3D (HP GPU D:\\ElSocioWorker) + 2 Stories derivadas en `pendiente_aprobacion` ($0).")
    parser.add_argument("--dry-run-3d", action="store_true",
                        help="Prueba end-to-end 3D (1 Reel nuevo + 2 Stories) en BD temporal aislada sin publicar ($0).")
    parser.add_argument("--formato-3d", choices=["", "monologo_directo", "caminata_noir", "llamada_altavoz", "brindis_ironico"],
                        default="", help="Formato 3D opcional (vacío = rotación automática).")
    parser.add_argument("--out-3d", default="",
                        help="Carpeta destino opcional para `--motor-3d` / `--dry-run-3d`.")
    parser.add_argument("--samples-3d", type=int, default=6,
                        help="Samples TAA EEVEE Next para render 3D (default 6).")
    args = parser.parse_args(argv)

    if args.motor_3d or args.dry_run_3d:
        es_dry = bool(args.dry_run_3d or args.dry_run)
        if not es_dry:
            database.init_db()
        cerebro = CerebroContenido(dry_run=es_dry, con_api=False)
        out_p = Path(args.out_3d).expanduser().resolve() if args.out_3d else None
        res = cerebro.producir_reel_3d_y_stories(
            formato=args.formato_3d,
            out_dir=out_p,
            samples=args.samples_3d,
            renderizar_3d=not args.sin_render,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if not args.dry_run or args.con_api:
        database.init_db()

    cerebro = CerebroContenido(dry_run=args.dry_run, con_api=args.con_api)
    if args.plan_diario and not args.tipo:
        res = cerebro.planear_y_crear_lote_diario(
            renderizar=not args.sin_render, max_renders_video=2,
        )
    else:
        res = cerebro.crear_pieza_del_dia(
            tipo_forzado=args.tipo, renderizar=not args.sin_render,
        )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
