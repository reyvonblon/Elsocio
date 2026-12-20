#!/usr/bin/env python3
"""Agente de ventas de El Socio con tool use. Solo stdlib (urllib), cero SDKs.

Llega hasta cliente calificado + aviso al dueño. Nunca da cifras, nunca cobra,
nunca manda links de pago, nunca envía por SMTP (solo encola en `outbox`).

Uso:
    python3 scripts/sales_agent.py --lead-email alguien@dominio.com --dry-run
    python3 scripts/sales_agent.py --lead-email alguien@dominio.com --dry-run --con-api
    python3 scripts/sales_agent.py --lead-email alguien@dominio.com --mensaje "¿cuánto cuesta un logo?"

`--dry-run` solo valida: no escribe en la BD, no encola y NO llama a la API (no gasta saldo).
Para probar contra la API real en seco hay que pedirlo con `--con-api`, y aun así respeta los topes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import autopilot_dispatcher  # noqa: E402
import database  # noqa: E402

IDENTIDAD_FILE = PROJECT_ROOT / "contexto" / "identidad.md"
ALCANCE_FILE = PROJECT_ROOT / "contexto" / "MODO_TRABAJO.md"
NICHOS_DIR = PROJECT_ROOT / "nichos"
MEMORIA_LUI_FILE = PROJECT_ROOT / "data" / "MEMORIA_LUI.md"
ESTADO_LUI_FILE = PROJECT_ROOT / "data" / "ESTADO_LUI.md"
SKILLS_CALIDAD = (
    PROJECT_ROOT / ".claude" / "skills" / "calidad" / "humanizer.md",
    PROJECT_ROOT / ".claude" / "skills" / "calidad" / "psicologia-y-estatus.md",
    PROJECT_ROOT / ".claude" / "skills" / "calidad" / "editor-implacable.md",
    PROJECT_ROOT / ".claude" / "skills" / "ventas" / "redactar-outreach.md",
)

API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"

MAX_TURNS = 6          # cortado en Python, no se confía en el modelo
MAX_ITERACIONES_AUTONOMO = 7  # tope duro del bucle autónomo de Lui (margen tras revisar_borrador)
MAX_REINTENTOS = 2     # solo para 429 / 5xx
PAUSA_REINTENTO = 1.5  # segundos * (intento + 1) antes de reintentar un 429/5xx
MAX_TOKENS_RESPUESTA = 2048
TIMEOUT_HTTP = 120

# USD por millón de tokens. Verificado contra la tabla de precios de la API.
PRECIOS_USD_MTOK = {
    "claude-sonnet-5": {"entrada": 2.00, "salida": 10.00, "cache_escritura": 2.50, "cache_lectura": 0.20},
    "claude-sonnet-5-5": {"entrada": 2.00, "salida": 10.00, "cache_escritura": 2.50, "cache_lectura": 0.20},
    "claude-haiku-4-5": {"entrada": 1.00, "salida": 5.00, "cache_escritura": 1.25, "cache_lectura": 0.10},
    "claude-opus-5": {"entrada": 5.00, "salida": 25.00, "cache_escritura": 6.25, "cache_lectura": 0.50},
}
PRECIO_FALLBACK = PRECIOS_USD_MTOK["claude-sonnet-5"]

WEB_OFICIAL = "reyvonblon.github.io"
# Hostnames que sí pueden salir en un correo. Se comparan EXACTOS, nunca "está contenido en".
DOMINIOS_PERMITIDOS = (WEB_OFICIAL, "wa.me", "api.whatsapp.com")


# ------------------------------------------------------------------ configuración

def cargar_config() -> dict[str, str]:
    """Lee `.env` + entorno. La API key nunca se imprime ni se guarda en la BD."""
    cfg = autopilot_dispatcher.load_env_file()
    for clave in (
        "ANTHROPIC_API_KEY", "SALES_AGENT_MODEL", "SALES_AGENT_MAX_EMAILS",
        "SALES_AGENT_MAX_DAILY_USD", "OPENROUTER_API_KEY", "LOCAL_GPU_BASE_URL",
        "LOCAL_GPU_MODEL", "LOCAL_GPU_API_KEY", "LLM_MODEL_BARATO",
        "LLM_MODEL_HAIKU", "LLM_MODEL_ESTANDAR", "LLM_MODEL_OPUS",
        "LLM_OPUS_MAX_DAILY_CALLS", "LLM_OPUS_BLOQUEADO",
        "LUI_CALL_COOLDOWN_MIN", "PUENTE_MAC_URL", "PUENTE_MAC_TOKEN", "PANEL_PIN",
    ):
        if os.environ.get(clave):
            cfg[clave] = os.environ[clave]
    return cfg


def _entero(cfg: dict[str, str], clave: str, por_defecto: int) -> int:
    """0 es un valor válido: es la forma de apagar el agente desde `.env`."""
    crudo = str(cfg.get(clave, "")).strip()
    if not crudo:
        return por_defecto
    try:
        return max(0, int(crudo))
    except ValueError:
        return por_defecto


def _decimal(cfg: dict[str, str], clave: str, por_defecto: float) -> float:
    crudo = str(cfg.get(clave, "")).strip()
    if not crudo:
        return por_defecto
    try:
        return max(0.0, float(crudo))
    except ValueError:
        return por_defecto


def tope_excepcional_hoy() -> float:
    """Tope de USD subido a mano para un día concreto, que se apaga solo al día siguiente.

    Subir `SALES_AGENT_MAX_DAILY_USD` en `.env` para terminar un día se queda subido para
    siempre, porque nadie se acuerda de bajarlo: al día siguiente el motor gasta el triple
    sin que nadie lo haya decidido. Esto caduca por fecha, igual que `ig_mix_excepcion`.
    Devuelve 0.0 si no hay excepción, si ya venció o si el valor está roto.
    """
    try:
        if not database.DB_PATH.exists():
            return 0.0
        crudo = (database.get_settings().get("max_usd_excepcion") or "").strip()
        if not crudo:
            return 0.0
        dato = json.loads(crudo)
        if str(dato.get("hasta") or "") < datetime.now().strftime("%Y-%m-%d"):
            return 0.0
        return max(0.0, float(dato.get("usd") or 0.0))
    except Exception:
        return 0.0


def leer_configuracion(cfg: dict[str, str]) -> dict:
    return {
        "modelo": (cfg.get("SALES_AGENT_MODEL") or "claude-sonnet-5").strip(),
        "max_emails": _entero(cfg, "SALES_AGENT_MAX_EMAILS", 15),
        "max_usd": max(_decimal(cfg, "SALES_AGENT_MAX_DAILY_USD", 0.95), tope_excepcional_hoy()),
        "tiene_api_key": bool((cfg.get("ANTHROPIC_API_KEY") or "").strip()),
    }


def calcular_costo_usd(modelo: str, uso: dict) -> float:
    p = PRECIOS_USD_MTOK.get(modelo, PRECIO_FALLBACK)
    return round(
        (int(uso.get("input_tokens", 0)) * p["entrada"]
         + int(uso.get("output_tokens", 0)) * p["salida"]
         + int(uso.get("cache_creation_input_tokens", 0)) * p["cache_escritura"]
         + int(uso.get("cache_read_input_tokens", 0)) * p["cache_lectura"]) / 1_000_000,
        8,
    )


# ------------------------------------------------------------------ guarda de precios

def _plano(texto: str) -> str:
    """Minúsculas sin acentos, para que 'millón' y 'millon' se detecten igual."""
    sin_acentos = unicodedata.normalize("NFKD", texto)
    sin_acentos = "".join(c for c in sin_acentos if not unicodedata.combining(c))
    return sin_acentos.lower()


_NUMERAL_LETRAS = (
    r"(?:un|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|"
    r"quince|dieci(?:seis|siete|ocho|nueve)|veinte|veinti(?:uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)|"
    r"treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|doscientos|trescientos|"
    r"cuatrocientos|quinientos|seiscientos|setecientos|ochocientos|novecientos|varios|unos|algunos)"
)

PATRONES_GUARDA: list[tuple[str, str]] = [
    # moneda y símbolos
    ("simbolo_moneda", r"[$€£]"),
    ("moneda_escrita", r"\b(cop|usd|eur|pesos?|dolares?|dolar|euros?)\b"),
    # palabras de precio
    ("palabra_precio", r"\b(precio|precios|vale|valen|valor(?:es)?|cuesta|cuestan|costo|costos|"
                       r"tarifa|tarifas|cobro|cobra|cobre|cobrando|cobramos|cobrar|anticipo|abono|"
                       r"presupuesto|cotizacion|descuento|promocion)\b"),
    # cifras
    ("cifra_con_escala", rf"(?:\d[\d.,]*|{_NUMERAL_LETRAS})\s*(?:mil|millon|millones)\b"),
    # Separador de miles: punto, coma o espacio ("50.000", "50,000", "50 000").
    ("cifra_separada", "\\b\\d{1,3}[.,\u00a0 ]\\d{3}\\b"),
    # identidad.md prohíbe dar porcentajes: "20%", "20 por ciento".
    ("porcentaje_numerico", r"\b\d+\s*(?:%|por\s+ciento\b)"),
    ("cifra_abreviada", r"\b\d+\s*(?:k|m|mm)\b"),
    # Entero pegado sin separador: 25000, 50000, 120000. En el cuerpo nunca van teléfonos
    # ni precios: la firma la agrega el dispatcher después, no el modelo.
    ("cifra_entera_grande", r"\b[1-9]\d{4,}\b"),
    # métodos y pasarelas de pago
    ("metodo_pago", r"\b(nequi|daviplata|wompi|mercado\s?pago|mercadopago|payu|payu\s?latam|stripe|"
                    r"paypal|pse|bancolombia|bancolombia\s?a\s?la\s?mano|davivienda|epayco|addi|bold|"
                    r"transfiya|transferencia|transferir|bre[\s-]?b|efecty|giro|consignacion|consignar|"
                    r"cuenta\s?de\s?ahorros|cuenta\s?corriente|link\s?de\s?pago|pasarela)\b"),
]

# Acortadores y pasarelas de cobro: se bloquean incluso sin ruta.
HOSTS_BLOQUEADOS = (
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "cutt.ly", "rb.gy", "is.gd", "shorturl.at",
    "acortar.link", "n9.cl", "wa.link", "mpago.la", "mpago.li", "mercadopago.com",
    "mercadopago.com.co", "paypal.me", "paypal.com", "stripe.com", "wompi.co", "payu.com",
    "payulatam.com", "epayco.co", "bold.co", "addi.com", "nequi.com.co", "daviplata.com",
    "pse.com.co", "venmo.com", "cash.app", "ko-fi.com",
)
# Primera etiqueta del host que delata una página de cobro: checkout.*, pagos.*, pay.*
SUBDOMINIOS_DE_COBRO = ("checkout", "pago", "pagos", "pagar", "pay", "payment", "payments",
                        "cobro", "cobros", "donar", "donate", "billing")

# Un solo patrón para links con y sin esquema: "https://x.com/y", "www.x.com", "mpago.la/2xYz".
_RE_ENLACE = re.compile(
    r"(?:(?:https?:)?//)?"                              # esquema opcional
    r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}"   # dominio.tld
    r"(?::\d{2,5})?"                                    # puerto
    r"(?:[/?][^\s<>\"')]*)?",                           # ruta o query ("evil.com?a=1")
    re.IGNORECASE,
)


def _hostname(bruto: str) -> str:
    """Hostname exacto del enlace, parseado de verdad. Se le pone '//' para que urlparse lo vea."""
    con_esquema = bruto if "//" in bruto[:10] else "//" + bruto
    try:
        host = urllib.parse.urlparse(con_esquema).hostname or ""
    except ValueError:
        return ""
    return host.lower().rstrip(".")


def _host_permitido(host: str) -> bool:
    """Igualdad exacta (con 'www.' opcional). Nada de 'contiene': así
    'reyvonblon.github.io.evil.com' y 'pagos.evil.com/?r=reyvonblon.github.io' NO pasan.
    """
    if host.startswith("www."):
        host = host[4:]
    return host in DOMINIOS_PERMITIDOS


def _links_externos(texto: str) -> list[str]:
    """Enlaces que no pueden salir del correo."""
    fuera = []
    for hallado in _RE_ENLACE.finditer(texto):
        bruto = hallado.group(0).rstrip(".,;:!?)")
        host = _hostname(bruto)
        if not host or "." not in host:
            continue
        if _host_permitido(host):
            continue
        bajo = bruto.lower()
        tiene_esquema = "//" in bajo[:10]
        resto = bajo.split("//", 1)[-1]
        tiene_ruta = "/" in resto
        # Un link puede llevar query sin barra: "evil.com?a=1" también es un link.
        tiene_query = "?" in resto
        etiqueta = host.split(".")[0]
        sospechoso = (host in HOSTS_BLOQUEADOS
                      or any(host.endswith("." + h) for h in HOSTS_BLOQUEADOS)
                      or etiqueta in SUBDOMINIOS_DE_COBRO)
        if tiene_esquema or tiene_ruta or tiene_query or sospechoso or bajo.startswith("www."):
            fuera.append(bruto)
    return fuera


# Del link propio solo es inofensivo el esquema + host + los dígitos del path
# (`https://wa.me/573001112233`). Todo lo que venga después se sigue revisando.
_RE_PARTE_INOFENSIVA = re.compile(r"^(?:(?:https?:)?//)?[^/?#]+(?:/[0-9/]*)?")


def _cola_legible(cola: str) -> str:
    """La cola de un link propio se vuelve palabras sueltas para poder revisarla.

    Sin esto, `?text=pagar_50000_nequi` se esconde: el '_' es carácter de palabra y
    rompe los `\b` de los patrones, así que ni la cifra ni el 'nequi' se verían.
    """
    if not cola:
        return ""
    crudo = urllib.parse.unquote_plus(cola)
    return " " + re.sub(r"[^a-z0-9]+", " ", crudo, flags=re.IGNORECASE).strip() + " "


def _sin_links_permitidos(texto: str) -> str:
    """Saca el host de los links propios antes de contar cifras: wa.me/573001112233 no es
    un precio. La query SÍ se conserva (legible): ahí se pueden esconder cifras y pagos.
    """
    def _reemplazo(hallado):
        bruto = hallado.group(0)
        recortado = bruto.rstrip(".,;:!?)")
        if not _host_permitido(_hostname(recortado)):
            return bruto
        inofensiva = _RE_PARTE_INOFENSIVA.match(recortado)
        corte = inofensiva.end() if inofensiva else len(recortado)
        return " enlace_oficial " + _cola_legible(recortado[corte:]) + bruto[len(recortado):]
    return _RE_ENLACE.sub(_reemplazo, texto)


def revisar_guarda_precios(*partes: str) -> list[str]:
    """Devuelve los motivos por los que este texto NO puede salir. Vacío = puede salir.

    Esto vive en código a propósito: el prompt puede fallar, esto no.
    """
    texto = _plano(" \n ".join(p or "" for p in partes))
    motivos = []
    # Las cifras se buscan sin los links propios; los links, sobre el texto completo.
    texto_cifras = _sin_links_permitidos(texto)
    for nombre, patron in PATRONES_GUARDA:
        hallado = re.search(patron, texto_cifras)
        if hallado:
            motivos.append(f"{nombre}: '{hallado.group(0).strip()}'")
    for url in _links_externos(texto):
        motivos.append(f"link_externo: '{url}'")
    return motivos


# ------------------------------------------------------------------ línea de baja y calidad humana

_SENALES_BAJA = (
    "darte de baja", "dar de baja", "darse de baja", "no recibir mas", "no quieres recibir",
    "no quieren recibir", "no deseas recibir", "no desean recibir", "prefieres no recibir",
    "prefieren no recibir", "no te interesa recibir", "no les interesa recibir",
    "responde baja", "responde \"baja\"", "responde 'baja'", "responde con baja",
    "respondan baja", "respondan \"baja\"", "respondan 'baja'", "respondeme baja",
    "respondeme con la palabra baja", "desuscribir", "no te escribo mas",
    "no te escribo de nuevo", "no te vuelvo a escribir", "no les vuelvo a escribir",
    "no volver a escribir", "escribe baja", "saco de la lista",
    "me dices baja", "dime baja", "me avisas baja", "no insisto mas",
)
# El pie "Si no te interesa, respóndeme BAJA y no te vuelvo a escribir" en línea
# aparte es exactamente como se ve un boletín masivo: el lector lo reconoce antes
# de leer el correo. Se conserva la palabra BAJA (es el mecanismo de baja que no
# gasta saldo de IA) pero redactada como la diría alguien escribiendo a mano.
# "te saco de la lista" confesaba que el correo era un envío masivo, justo lo contrario
# de lo que el texto intenta parecer. Se mantiene la palabra BAJA (es la que el
# clasificador de respuestas detecta y la salida real del lead) y se cae la lista.
LINEA_BAJA = "\n\nSi no te sirve, responde BAJA y no te escribo más."


def tiene_linea_de_baja(cuerpo: str) -> bool:
    plano = _plano(cuerpo)
    return any(s in plano for s in _SENALES_BAJA)


def asegurar_linea_de_baja(cuerpo: str) -> str:
    return cuerpo if tiene_linea_de_baja(cuerpo) else cuerpo.rstrip() + LINEA_BAJA


def normalizar_cuerpo_correo(cuerpo: str, *, es_frio: bool) -> str:
    """Limpia espacios excesivos, quita firmas redundantes y deja a lo sumo una línea de baja."""
    cuerpo_limpio, linea_baja = autopilot_dispatcher.limpiar_cuerpo_correo(cuerpo)
    base = cuerpo_limpio or (cuerpo or "").strip()
    if es_frio:
        if linea_baja:
            return f"{base}\n\n{linea_baja}"
        return asegurar_linea_de_baja(base)
    return base


_CLICHES_IA: tuple[tuple[str, str], ...] = (
    ("cliche_ia", "en el mundo actual"),
    ("cliche_ia", "en la era digital"),
    ("cliche_ia", "solucion integral"),
    ("cliche_ia", "lleva tu negocio al siguiente nivel"),
    ("cliche_ia", "transforma tu negocio"),
    ("cliche_ia", "no te quedes atras"),
    ("cliche_ia", "estimado cliente"),
    ("cliche_ia", "espero que este correo te encuentre bien"),
    ("cliche_ia", "espero te encuentres muy bien"),
    ("cliche_ia", "sin mas preambulos"),
    ("cliche_ia", "quedo a su entera disposicion"),
    ("cliche_ia", "saludos cordiales"),
    ("cliche_ia", "me permito escribir"),
    ("apertura_robotica", "hola, equipo de"),
    ("apertura_robotica", "una pregunta directa:"),
    ("apertura_robotica", "les escribo porque algo que veo mucho"),
    ("copia_nicho", "seguro contra errores de produccion"),
    ("copia_nicho", "cuello de botella operativo o visual"),
    ("copia_nicho", "soluciones a la medida con ia"),
)
_RE_VINETAS = re.compile(r"(?m)^\s*(?:[-•*]|\d+\.)\s+\S")
_RE_EMOJIS_SPAM = re.compile(r"[🚀🔥✨💡🎯⚡🌟🎉💥📈]")
MAX_PALABRAS_CORREO_FRIO = 130


def revisar_calidad_humana(
    asunto: str,
    cuerpo: str,
    *,
    es_frio: bool,
    asuntos_recientes: list[str] | None = None,
) -> list[str]:
    """Guarda en código contra correos robóticos, largos, con viñetas o plantillas repetidas."""
    if not es_frio:
        return []
    motivos: list[str] = []
    cuerpo_sin_baja, _ = autopilot_dispatcher.limpiar_cuerpo_correo(cuerpo)
    texto_eval = cuerpo_sin_baja or cuerpo
    plano_total = _plano(f"{asunto}\n{texto_eval}")

    for tipo, frase in _CLICHES_IA:
        if frase in plano_total:
            motivos.append(f"{tipo}: '{frase}'")

    if _RE_VINETAS.search(texto_eval):
        motivos.append("vinetas_en_correo_frio: evita listas con viñetas en primer contacto")

    if _RE_EMOJIS_SPAM.search(f"{asunto} {texto_eval}"):
        motivos.append("emojis_decorativos: quita emojis de marketing")

    if (asunto + " " + texto_eval).count("!") > 0:
        motivos.append("exceso_exclamaciones: usa 0 signos de exclamación en correos fríos (ADN Raymond)")

    if texto_eval.count("—") > 1:
        motivos.append("exceso_guiones_largos: evita guiones largos decorativos (—)")

    palabras = re.findall(r"\S+", texto_eval)
    if len(palabras) > MAX_PALABRAS_CORREO_FRIO:
        motivos.append(f"muy_largo: {len(palabras)} palabras (máximo {MAX_PALABRAS_CORREO_FRIO})")

    asunto_norm = _plano(asunto).strip()
    if len(asunto_norm) >= 12 and asuntos_recientes:
        recientes_norm = {_plano(a).strip() for a in asuntos_recientes if a}
        if asunto_norm in recientes_norm:
            motivos.append("asunto_repetido_hoy: crea un asunto único para este negocio")

    return motivos


# ------------------------------------------------------------------ modelos de correo y aprendizaje

# 4 modelos sobrios, 100% dentro de la voz real de Raymond en El Socio (asuntos cortos 1-4 palabras,
# 0 exclamaciones, saludo natural "Hola [Nombre]" o "Buen día," y cierre "Quedo atento, muchas gracias.").
MODELOS_CORREO: tuple[dict[str, str], ...] = (
    {
        "id": "muestra_directa",
        "nombre": "Muestra o ejemplo primero",
        "guia": (
            "Asunto de 1-4 palabras. Saludo natural ('Hola [Nombre],'; sin nombre, 'Buen día,' seco, nunca 'señores'). "
            "Abre con 1 detalle real del dossier (un producto, espacio o servicio concreto que ofrecen). En una frase "
            "directa propón hacerles una prueba tangible sin reunión (ej. con una foto suya devolverles el ejemplo "
            "armado). Cierra sin pedir perdón ni dar salidas sumisas ('Si te sirve, me mandas una foto y te lo "
            "muestro hecho. Quedo atento.'). 45-75 palabras, 0 exclamaciones."
        ),
    },
    {
        "id": "observacion_puntual",
        "nombre": "Observación puntual + pregunta de colega",
        "guia": (
            "Asunto de 1-4 palabras. Saludo sobrio ('Hola [Nombre],'; sin nombre, 'Buen día,' seco, nunca 'señores'). "
            "Abre con una observación concreta sobre lo que viste en su web sin halagos vacíos. Conecta en 1 frase "
            "práctica con el cuello de botella real de ese rubro y cierra con una sola pregunta directa de colega "
            "('¿Eso hoy lo resuelven interno o les quita tiempo?'). Sin muletillas de disculpa ('si ahorita no es "
            "prioridad, cero lío'). 45-75 palabras, 0 exclamaciones."
        ),
    },
    {
        "id": "caso_real",
        "nombre": "Caso real del mismo sector sin cifras",
        "guia": (
            "Asunto de 1-4 palabras. Saludo natural y presentación breve como Raymond, de El Socio. "
            "SOLO menciona un caso real si corresponde al MISMO sector del lead (historias automáticas solo para "
            "restaurantes/bares; ficha técnica solo para confección/ropa; libro en varios idiomas solo para autores). "
            "PROHIBIDO mezclar el caso de un bar con agencias, productoras u otros sectores: si no hay caso del mismo "
            "rubro, describe en 1 línea el entregable exacto que les armarías y ofrece mostrar un ejemplo concreto. "
            "Sin cifras ni disculpas sumisas. 50-80 palabras, 0 exclamaciones."
        ),
    },
    {
        "id": "ultra_breve",
        "nombre": "Nota relámpago desde el celular",
        "guia": (
            "Estilo ultra directo desde el celular (35-55 palabras, asunto de 1-3 palabras, 0 exclamaciones). "
            "Saludo corto + 1 detalle exacto de su web + el resultado concreto que entregas en El Socio + cierre seco "
            "ofreciendo mandar un ejemplo armado ('¿Te sirve si te armo una prueba rápida con algo tuyo?'). "
            "Cero adornos, cero 'si ahorita no es prioridad, cero lío'."
        ),
    },
)
MODELOS_POR_ID: dict[str, dict[str, str]] = {m["id"]: m for m in MODELOS_CORREO}
MIN_ENVIOS_EXPLORACION = 4  # envíos reales por modelo antes de favorecer al ganador


def puntaje_modelo_correo(stats: dict[str, int]) -> float:
    """Puntaje conservador suavizado: premia interesados reales y penaliza bajas/rechazos."""
    enviados = int(stats.get("enviados", 0))
    positivos = int(stats.get("positivos", 0))
    respuestas = int(stats.get("respuestas", 0))
    negativos = int(stats.get("negativos", 0))
    neutras = max(0, respuestas - positivos)
    return round((positivos * 3.0 + neutras * 1.0 - negativos * 2.0 + 0.5) / (enviados + 2.0), 4)


def _stats_para_seleccion(nicho: str = "") -> tuple[dict[str, dict[str, int]], str]:
    """Usa datos del nicho si ya hay muestra útil; si no, usa el consolidado real de todos los nichos."""
    if not database.DB_PATH.exists():
        return {}, "sin_bd"
    por_nicho = database.summarize_email_style_performance(nicho) if (nicho or "").strip() else {}
    total_nicho = sum(int(v.get("enviados", 0)) for v in por_nicho.values())
    if total_nicho >= len(MODELOS_CORREO) * MIN_ENVIOS_EXPLORACION:
        return por_nicho, f"nicho:{nicho.strip()}"
    global_stats = database.summarize_email_style_performance("")
    return global_stats, "global"


def resumen_rendimiento_modelos(nicho: str = "") -> list[dict[str, object]]:
    """Tabla limpia de rendimiento real de los 4 modelos (para diagnóstico y dry-run)."""
    stats, _ = _stats_para_seleccion(nicho)
    salida: list[dict[str, object]] = []
    for m in MODELOS_CORREO:
        st = stats.get(m["id"], {"enviados": 0, "positivos": 0, "respuestas": 0, "negativos": 0})
        salida.append({
            "id": m["id"],
            "nombre": m["nombre"],
            "enviados": int(st.get("enviados", 0)),
            "positivos": int(st.get("positivos", 0)),
            "respuestas": int(st.get("respuestas", 0)),
            "negativos": int(st.get("negativos", 0)),
            "puntaje": puntaje_modelo_correo(st),
        })
    return salida


def elegir_modelo_correo(nicho: str = "") -> dict[str, object]:
    """Elige el modelo de correo combinando exploración equilibrada + uso del ganador real.

    - Mientras algún modelo tenga menos de `MIN_ENVIOS_EXPLORACION` envíos (o no haya ninguna
      señal real todavía), rota por el menos probado evitando repetir el inmediatamente anterior.
    - Cuando ya hay datos reales, usa el modelo ganador el 75% de las veces (3 de cada 4 envíos)
      y dedica el 25% restante (1 de cada 4) a seguir probando el segundo mejor modelo sano
      (nunca uno con tasa alta de bajas) para adaptarse al mercado sin estancarse.
    """
    stats, alcance = _stats_para_seleccion(nicho)
    ultimo = database.get_last_used_email_style(nicho) or database.get_last_used_email_style("")

    evaluados: list[tuple[dict[str, str], dict[str, int], float]] = []
    for m in MODELOS_CORREO:
        st = stats.get(m["id"], {"enviados": 0, "positivos": 0, "respuestas": 0, "negativos": 0})
        evaluados.append((m, st, puntaje_modelo_correo(st)))

    total_enviados = sum(int(st["enviados"]) for _, st, _ in evaluados)
    hay_senales = any(
        int(st["positivos"]) > 0 or int(st["respuestas"]) > 0 or int(st["negativos"]) > 0
        for _, st, _ in evaluados
    )
    falta_explorar = any(int(st["enviados"]) < MIN_ENVIOS_EXPLORACION for _, st, _ in evaluados)

    if falta_explorar or not hay_senales:
        # Fase de exploración: elige el menos enviado (evitando repetir el último en empate).
        candidatos = sorted(
            evaluados,
            key=lambda item: (int(item[1]["enviados"]), 1 if item[0]["id"] == ultimo else 0),
        )
        elegido, st, score = candidatos[0]
        return {
            "id": elegido["id"],
            "nombre": elegido["nombre"],
            "guia": elegido["guia"],
            "modo": "exploracion",
            "alcance": alcance,
            "puntaje": score,
            "stats": st,
        }

    # Fase de aprendizaje: ordena de mayor a menor efectividad real.
    ordenados = sorted(
        evaluados,
        key=lambda item: (-item[2], -int(item[1]["positivos"]), int(item[1]["negativos"]), int(item[1]["enviados"])),
    )
    ganador, st_g, score_g = ordenados[0]

    # 1 de cada 4 envíos explora un retador sano (sin alta tasa de bajas) para seguir aprendiendo.
    if total_enviados % 4 == 3 and len(ordenados) > 1:
        retadores_sanos = [
            item for item in ordenados[1:]
            if not (int(item[1]["negativos"]) >= 2 and int(item[1]["negativos"]) > int(item[1]["positivos"]))
        ]
        if retadores_sanos:
            retadores_sanos.sort(key=lambda item: (int(item[1]["enviados"]), -item[2]))
            retador, st_r, score_r = retadores_sanos[0]
            return {
                "id": retador["id"],
                "nombre": retador["nombre"],
                "guia": retador["guia"],
                "modo": "aprendizaje_exploracion",
                "alcance": alcance,
                "puntaje": score_r,
                "stats": st_r,
                "ganador_actual": ganador["id"],
            }

    return {
        "id": ganador["id"],
        "nombre": ganador["nombre"],
        "guia": ganador["guia"],
        "modo": "ganador",
        "alcance": alcance,
        "puntaje": score_g,
        "stats": st_g,
    }


# Lo que escribe un lead cuando quiere que lo dejen en paz. Se actúa en CÓDIGO:
# no se depende de que el modelo llame cambiar_etapa.
_SENALES_PIDE_BAJA = (
    "no me escriban", "no me escribas", "no me escriba", "no me vuelvan a escribir",
    "no me vuelvas a escribir", "no vuelvan a escribirme", "no me contacten",
    "darme de baja", "dame de baja", "deme de baja", "darnos de baja", "quiero la baja",
    "no quiero recibir", "no deseo recibir", "no me interesa recibir", "quitenme de",
    "borren mi correo", "borra mi correo", "remover mi correo", "eliminar mi correo",
    "dejen de escribirme", "deja de escribirme", "dejenme en paz", "es spam", "esto es spam",
    "desuscribir", "desuscribeme", "unsubscribe", "remove me",
)
# Palabras que por sí solas son un opt-out, pero SOLO si son todo el mensaje: en una frase
# normal son cualquier cosa ("foto de baja resolución", "planta baja", "video stop motion").
_PALABRAS_OPT_OUT_SOLAS = ("baja", "bajame", "bajarme", "stop", "unsubscribe", "remove")
# Cortesías que no cambian el sentido de un "BAJA" a secas. Las más largas van primero.
_CORTESIAS_BREVES = tuple(sorted(
    ("por favor", "porfavor", "porfa", "muchas gracias", "gracias", "please", "thanks",
     "thank you", "hola", "buenos dias", "buenas tardes", "buenas noches", "buenas", "saludos"),
    key=len, reverse=True,
))
MAX_PALABRAS_OPT_OUT = 4


def _es_opt_out_corto(plano: str) -> bool:
    """True si TODO el mensaje es un opt-out de una palabra: 'BAJA', 'baja.', 'baja por favor'."""
    palabras = re.findall(r"[a-z0-9]+", plano)
    if not palabras or len(palabras) > MAX_PALABRAS_OPT_OUT:
        return False
    limpio = " ".join(palabras)
    for cortesia in _CORTESIAS_BREVES:
        limpio = limpio.replace(cortesia, " ")
    restantes = limpio.split()
    return len(restantes) == 1 and restantes[0] in _PALABRAS_OPT_OUT_SOLAS


def pide_la_baja(mensaje: str) -> bool:
    """True si el lead pidió que no se le vuelva a escribir.

    Las frases explícitas valen en cualquier parte del mensaje. Las palabras sueltas
    ('baja', 'stop') solo valen si son el mensaje entero, para no leer una baja en
    'tengo una foto de baja resolución' o 'render de la planta baja'.
    """
    plano = _plano(mensaje or "")
    if any(s in plano for s in _SENALES_PIDE_BAJA):
        return True
    return _es_opt_out_corto(plano)


# ------------------------------------------------------------------ definición de herramientas

# Los nombres que viaja a la API son ASCII: la API solo acepta [a-zA-Z0-9_-] en
# `name`, así que 'dueño' se escribe 'dueno' en el cable. Los alias con ñ se aceptan igual.
HERRAMIENTAS = [
    {
        "name": "enviar_correo",
        "description": ("Encola un correo para este lead. No lo envía al instante: lo pone en la cola "
                        "y el motor lo manda respetando horario y tope diario. Prohibido escribir "
                        "cifras, precios, formas de pago, links de pago, clichés de IA, firmas ni "
                        "líneas de baja duplicadas (el motor agrega firma limpia y baja automática)."),
        "input_schema": {
            "type": "object",
            "properties": {
                "asunto": {"type": "string", "description": "Asunto humano y único de 2 a 5 palabras (minúsculas naturales, sin cifras ni preguntas de vendedor)."},
                "cuerpo": {"type": "string", "description": "Texto natural de 2-3 micro-párrafos cortos (45-85 palabras en frío), sin firma ni línea de baja repetida."},
            },
            "required": ["asunto", "cuerpo"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "programar_seguimiento",
        "description": "Programa un recordatorio para volver a escribirle. Máximo 2 por lead.",
        "input_schema": {
            "type": "object",
            "properties": {
                "dias": {"type": "integer", "description": "En cuántos días volver a escribir (1 a 30)."},
                "motivo": {"type": "string", "description": "Por qué se hace el seguimiento."},
            },
            "required": ["dias", "motivo"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "cambiar_etapa",
        "description": ("Mueve al lead de etapa. Si eligen 'no_interesado' o 'baja' se cancela de "
                        "inmediato todo correo y seguimiento pendiente."),
        "input_schema": {
            "type": "object",
            "properties": {
                "etapa": {
                    "type": "string",
                    "enum": ["nuevo_lead", "contactado", "conversando", "calificado",
                             "esperando_precio_dueno", "no_interesado", "baja"],
                },
                "nota": {"type": "string", "description": "Una línea de por qué cambia."},
            },
            "required": ["etapa", "nota"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "avisar_al_dueno",
        "description": "Avisa a Raymond en su Mac. Úsalo ante dudas, quejas, temas delicados o un lead calificado.",
        "input_schema": {
            "type": "object",
            "properties": {
                "titulo": {"type": "string"},
                "resumen": {"type": "string", "description": "Qué pasó y qué necesita decidir él."},
            },
            "required": ["titulo", "resumen"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "pedir_precio_al_dueno",
        "description": ("Única vía para que haya un precio. Pasa el lead a 'esperando_precio_dueno', "
                        "le avisa a Raymond y le crea el evento en el calendario para que cotice. "
                        "Tú nunca das la cifra."),
        "input_schema": {
            "type": "object",
            "properties": {
                "encargo": {"type": "string", "description": "Qué pide el cliente, en concreto."},
                "datos_recogidos": {"type": "string", "description": "Para qué, para cuándo, archivos, contexto."},
            },
            "required": ["encargo", "datos_recogidos"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]

ALIAS_HERRAMIENTAS = {
    "avisar_al_dueño": "avisar_al_dueno",
    "pedir_precio_al_dueño": "pedir_precio_al_dueno",
    "esperando_precio_dueño": "esperando_precio_dueno",
}


# ------------------------------------------------------------------ system prompt

_SECCIONES_NICHO_PROHIBIDAS = ("precio", "queries", "tarifa", "valor")


def cargar_contexto_nicho_sin_precios(nicho: str) -> str:
    """Lee cliente ideal, dolor y ángulo de `nichos/<nicho>.md` SIN precios ni cifras.

    `nichos/*.md` incluye `## Precio de referencia` para consulta humana de Raymond.
    El código recorta esa sección entera y además filtra línea por línea con
    `revisar_guarda_precios`, de modo que ninguna cifra llegue jamás al modelo.
    """
    limpio = re.sub(r"[^a-zA-Z0-9_-]", "", (nicho or "").strip())
    if not limpio or limpio.startswith("_"):
        return ""
    ruta = NICHOS_DIR / f"{limpio}.md"
    if not ruta.exists():
        return ""

    bloques_seguros: list[str] = []
    saltar_seccion = False
    en_bloque_codigo = False
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        cruda = linea.strip()
        if cruda.startswith("```"):
            en_bloque_codigo = not en_bloque_codigo
            continue
        if en_bloque_codigo:
            continue
        if cruda.startswith("## "):
            titulo_bajo = _plano(cruda[3:])
            saltar_seccion = any(p in titulo_bajo for p in _SECCIONES_NICHO_PROHIBIDAS)
            if not saltar_seccion:
                bloques_seguros.append(cruda)
            continue
        if saltar_seccion:
            continue
        # Filtro adicional línea por línea: ni una cifra ni moneda se cuela.
        if cruda and revisar_guarda_precios(cruda):
            continue
        bloques_seguros.append(linea)

    resultado = "\n".join(bloques_seguros).strip()
    return resultado


def cargar_todos_los_nichos_sin_precios() -> str:
    """Devuelve todos los nichos activos limpios de precios (para el cerebro de contenido)."""
    if not NICHOS_DIR.is_dir():
        return ""
    partes = []
    for ruta in sorted(NICHOS_DIR.glob("*.md")):
        if ruta.name.startswith("_"):
            continue
        limpio = cargar_contexto_nicho_sin_precios(ruta.stem)
        if limpio:
            partes.append(limpio)
    return "\n\n".join(partes)


def construir_system_prompt() -> str:
    """Se lee del disco en cada corrida. Nunca se copia al código.

    Nunca se lee `contexto/precios-del-dueño.md`: el agente no maneja cifras.
    """
    if not IDENTIDAD_FILE.exists():
        raise SystemExit(f"Falta {IDENTIDAD_FILE.name}: sin identidad el agente no opera.")
    partes = [IDENTIDAD_FILE.read_text(encoding="utf-8")]
    if ALCANCE_FILE.exists():
        # identidad.md se remite explícitamente a esta sección, y manda sobre ella.
        texto = ALCANCE_FILE.read_text(encoding="utf-8")
        inicio = texto.find("## Alcance del agente")
        if inicio != -1:
            partes.append(texto[inicio:])
    for ruta_skill in SKILLS_CALIDAD:
        if ruta_skill.exists():
            # Se pasa cada línea que pudiera contradecir la regla de cero cifras con aviso claro.
            partes.append(ruta_skill.read_text(encoding="utf-8").strip())
    partes.append(
        "## Reglas del motor (las aplica el código, no tú)\n"
        "- El correo se encola, no se envía al instante. Si una herramienta te devuelve un error, "
        "corrige y vuelve a intentar con otro texto; no insistas con el mismo.\n"
        "- Cualquier cifra, número de precio, porcentaje, forma de pago o link de pago en un correo "
        "lo bloquea el código (incluso si una guía general menciona 'un número', en El Socio usa "
        "SIEMPRE casos reales cualitativos sin cifras). Si necesitas hablar de valor, usa pedir_precio_al_dueno.\n"
        "- El código también bloquea correos en frío con clichés de IA, viñetas, emojis de relleno, "
        "exceso de longitud o asuntos repetidos el mismo día.\n"
        "- NO escribas firma ('Saludos, El Socio', 'Raymond') ni líneas de baja: el motor agrega la "
        "firma minimalista y el pie de baja una sola vez al enviar.\n"
        "- **Un correo tipo `info@`, `hola@` o `ventas@` NO es motivo para descartar a nadie.** "
        "En un negocio chico ese buzón lo abre el dueño: un Gmail no tiene departamento, y en "
        "una agencia de tres personas no hay recepcionista. El 04-dic-2026 había 115 leads "
        "descartados con la nota 'buzón de empresa, no una persona que decide' — el 71% de todos "
        "los descartes — y al revisarlos eran cafés, estudios de diseño y agencias pequeñas: "
        "gente a la que sí había que escribirle. Descarta por el TAMAÑO del negocio (cadena, "
        "call center, línea de atención, vacantes, varias sedes), nunca por la forma del correo. "
        "Si no sabes el nombre de la persona, abre con 'Hola,' o 'Buenos días,' y entra directo al "
        "punto (nunca 'señores X', 'Equipo de X' ni '¿cómo están en X?').\n"
        "- Si el dossier demuestra que el negocio NO encaja con El Socio (bancos, seguros, medios de "
        "noticias, hospitales/IPS grandes, gremios, cadenas/centros comerciales, firmas contables/legales, "
        "competidores que ya venden IA/automatización, o rubro ajeno al nicho), NO envíes correo: llama "
        "`cambiar_etapa` con `no_interesado` explicando por qué.\n"
        "- Autorrespuestas, confirmaciones de `Form Submitted`, mensajes de tokens/códigos de verificación, "
        "tickets automáticos o avisos de sistema NUNCA son leads ni ventas: jamás los respondas ni avises al dueño.\n"
        "- **Quien escribe es Raymond, hombre: habla SIEMPRE en masculino sobre ti mismo.** "
        "Nunca uses femenino ('atenta', 'encantada', 'lista'). En correos en frío cierra directamente con "
        "un solo CTA concreto (pregunta u oferta breve) SIN despedidas pasivas como 'quedo atento' ni "
        "'muchas gracias' (el motor ya agrega la firma limpia). Si usas 'quedo atento' en una respuesta "
        "de hilo, siempre en masculino.\n"
        "- **En un PRIMER contacto nunca finjas una conversación que no existió.** Prohibido "
        "'lo que te comentaba', 'como hablamos', 'retomando', 'te escribí hace unos días' y "
        "cualquier variante, si es el primer correo a esa persona. Es la marca registrada del "
        "spam: el lector no recuerda haber hablado contigo, concluye que miente quien escribe, "
        "y marca el correo. Si es el primer correo, se dice que es el primer correo.\n"
        "- Tienes pocos turnos. Analiza el dossier, redacta algo realmente humano y termina."
    )
    return "\n\n".join(partes)


# ------------------------------------------------------------------ llamada a la API

class ErrorAPI(Exception):
    pass


def llamar_api(api_key: str, cuerpo: dict) -> dict:
    """POST a /v1/messages con reintentos solo en 429/5xx. Nunca loguea la key."""
    datos = json.dumps(cuerpo).encode("utf-8")
    ultimo = ""
    for intento in range(MAX_REINTENTOS + 1):
        peticion = urllib.request.Request(
            API_URL,
            data=datos,
            method="POST",
            headers={
                "content-type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": ANTHROPIC_VERSION,
            },
        )
        try:
            with urllib.request.urlopen(peticion, timeout=TIMEOUT_HTTP) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            detalle = ""
            try:
                detalle = err.read().decode("utf-8")[:300]
            except Exception:
                pass
            ultimo = f"HTTP {err.code}: {detalle}"
            transitorio = err.code == 429 or 500 <= err.code < 600
            if not transitorio or intento == MAX_REINTENTOS:
                raise ErrorAPI(ultimo) from None
            # Pausa antes de reintentar: un 429 sin espera solo gasta el cupo más rápido.
            time.sleep(PAUSA_REINTENTO * (intento + 1))
        except urllib.error.URLError as err:
            ultimo = f"red: {err.reason}"
            if intento == MAX_REINTENTOS:
                raise ErrorAPI(ultimo) from None
            time.sleep(PAUSA_REINTENTO * (intento + 1))
    raise ErrorAPI(ultimo or "sin respuesta")


# ------------------------------------------------------------------ el agente

ETAPAS_CERRADAS = ("baja", "no_interesado")


class AgenteVentas:
    def __init__(self, cfg: dict[str, str], *, dry_run: bool = False, con_api: bool = False):
        self.cfg = cfg
        self.dry_run = dry_run
        self.con_api = con_api and dry_run
        # Modo simulado = el dry-run por defecto: NI UN TOKEN de la API, ni una escritura en BD.
        self.simulado = dry_run and not self.con_api
        self.conf = leer_configuracion(cfg)
        self.modelo = self.conf["modelo"]
        self.turno = 0
        self.lead: dict | None = None
        self.estilo_actual: str = ""
        self.costo_corrida = 0.0
        self.acciones: list[str] = []

    # --- registro -------------------------------------------------------

    def _log(self, herramienta: str, *, argumentos: str = "", resultado: str = "",
             uso: dict | None = None, costo_usd: float = 0.0, bloqueado: str = "") -> None:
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
            lead_id=(self.lead or {}).get("id"),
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
        )

    # --- guardas previas ------------------------------------------------

    def _gasto_hoy_usd(self) -> float:
        """Gasto del día. En dry-run --con-api el log no se escribe, así que se suma a mano."""
        return database.agent_cost_today_usd() + (self.costo_corrida if self.dry_run else 0.0)

    def guardas_previas(self) -> str:
        """Lo que se revisa ANTES de gastar un solo token. Devuelve '' si se puede operar."""
        if self.simulado:
            # Nada que gastar y nada que escribir: no se exige API key ni se abre la BD.
            return ""
        if not self.conf["tiene_api_key"]:
            return "Falta ANTHROPIC_API_KEY en .env — el agente no llama a la API."
        encolados = database.agent_emails_queued_today()
        if encolados >= self.conf["max_emails"]:
            return f"Tope diario de correos alcanzado ({encolados}/{self.conf['max_emails']})."
        gastado = self._gasto_hoy_usd()
        if gastado >= self.conf["max_usd"]:
            return f"Tope diario de gasto alcanzado ({gastado:.4f}/{self.conf['max_usd']:.2f} USD)."
        return ""

    def motivo_lead_cerrado(self) -> str:
        """Un lead de baja, no interesado o rebotado no se toca: ni API, ni correo."""
        lead = self.lead or {}
        etapa = str(lead.get("stage") or "").strip().lower()
        if etapa in ETAPAS_CERRADAS:
            return f"Lead en etapa '{etapa}': no se le escribe ni se llama a la API."
        try:
            rebotado = int(lead.get("bounced") or 0)
        except (TypeError, ValueError):
            rebotado = 0
        if rebotado == 1:
            return "El correo de este lead rebotó (bounced=1): no se le escribe."
        return ""

    def _cupo_correos_libre(self) -> tuple[bool, str]:
        if self.simulado:
            return True, ""
        encolados = database.agent_emails_queued_today()
        if encolados >= self.conf["max_emails"]:
            return False, (f"Tope diario de correos alcanzado ({encolados}/{self.conf['max_emails']}). "
                           "No encoles más hoy.")
        return True, ""

    # --- herramientas ---------------------------------------------------

    def _tool_enviar_correo(self, args: dict, *, es_frio: bool) -> tuple[bool, str]:
        cerrado = self.motivo_lead_cerrado()
        if cerrado:
            self._log("enviar_correo", argumentos=json.dumps({"asunto": args.get("asunto", "")},
                                                             ensure_ascii=False),
                      resultado="rechazado: lead cerrado", bloqueado=cerrado)
            self.acciones.append(f"correo RECHAZADO: {cerrado}")
            return False, cerrado + " No insistas: este lead está cerrado."

        asunto = (args.get("asunto") or "").strip()
        cuerpo = (args.get("cuerpo") or "").strip()
        if not asunto or not cuerpo:
            return False, "El correo necesita asunto y cuerpo."

        motivos = revisar_guarda_precios(asunto, cuerpo)
        if motivos:
            detalle = "; ".join(motivos[:5])
            self._log("enviar_correo", argumentos=json.dumps(args, ensure_ascii=False),
                      resultado="rechazado antes de encolar", bloqueado=detalle)
            self.acciones.append(f"correo BLOQUEADO por guarda ({detalle})")
            return False, ("BLOQUEADO por la guarda de precios: " + detalle +
                           ". Reescribe el correo sin ninguna cifra, precio, moneda ni forma de pago. "
                           "Si hace falta un precio, usa pedir_precio_al_dueno.")

        destinatario = (self.lead or {}).get("email", "")
        if not destinatario:
            return False, "No hay un correo de destino para este lead."

        asuntos_hoy = []
        if not self.simulado and database.DB_PATH.exists():
            try:
                asuntos_hoy = database.list_recent_subjects_today()
            except Exception:
                asuntos_hoy = []

        defectos = revisar_calidad_humana(
            asunto, cuerpo, es_frio=es_frio, asuntos_recientes=asuntos_hoy,
        )
        if defectos:
            detalle_calidad = "; ".join(defectos[:5])
            self._log("enviar_correo", argumentos=json.dumps(args, ensure_ascii=False),
                      resultado="rechazado por calidad humana", bloqueado=f"calidad: {detalle_calidad}")
            self.acciones.append(f"correo BLOQUEADO por calidad ({detalle_calidad})")
            return False, (
                "BLOQUEADO por filtro de calidad humana: " + detalle_calidad +
                ". Reescribe como un humano real (45-85 palabras, asunto único de 2-5 palabras, "
                "sin clichés de IA, sin viñetas y sin firma)."
            )

        cuerpo = normalizar_cuerpo_correo(cuerpo, es_frio=es_frio)

        if not self.simulado and database.already_emailed_today(destinatario):
            return False, "Ya hay un correo encolado o enviado hoy a esta dirección. No dupliques."

        libre, aviso = self._cupo_correos_libre()
        if not libre:
            return False, aviso

        if self.dry_run:
            self.acciones.append(f"[dry-run] correo a {destinatario} | asunto: {asunto}")
            return True, "Correo validado y listo para encolar (dry-run: no se encoló)."

        estilo_envio = self.estilo_actual if es_frio else ""
        job_id = database.enqueue_email(
            recipient=destinatario, subject=asunto, body=cuerpo,
            nicho=(self.lead or {}).get("nicho", ""),
            estilo=estilo_envio,
        )
        self._log("enviar_correo",
                  argumentos=json.dumps({"asunto": asunto, "estilo": estilo_envio}, ensure_ascii=False),
                  resultado=f"encolado job {job_id}")
        sufijo_estilo = f" [modelo: {estilo_envio}]" if estilo_envio else ""
        self.acciones.append(f"correo encolado (job {job_id}) a {destinatario}{sufijo_estilo}")
        # Contactado en frío = ya no es un lead nuevo. Lo mueve el CÓDIGO, no el modelo:
        # si se deja en 'nuevo_lead', mañana vuelve a salir en la lista de contacto en frío.
        if es_frio and str((self.lead or {}).get("stage") or "") == "nuevo_lead" and self.lead.get("id"):
            database.update_lead_stage(self.lead["id"], "contactado")
            self.lead["stage"] = "contactado"
            self.acciones.append("etapa automática: nuevo_lead -> contactado")
        return True, f"Correo encolado (id {job_id}). Lo manda el motor respetando horario y tope."

    def _tool_programar_seguimiento(self, args: dict) -> tuple[bool, str]:
        if not self.lead:
            return False, "No hay lead."
        dias = max(1, min(30, int(args.get("dias") or 3)))
        motivo = (args.get("motivo") or "").strip()[:300]
        if self.dry_run:
            self.acciones.append(f"[dry-run] seguimiento en {dias} días: {motivo}")
            return True, f"Seguimiento validado para dentro de {dias} días (dry-run)."
        fid = database.schedule_followup(self.lead["id"], dias, motivo)
        if fid is None:
            self._log("programar_seguimiento", argumentos=json.dumps(args, ensure_ascii=False),
                      resultado=f"rechazado: ya llegó al tope de {database.MAX_FOLLOWUPS_POR_LEAD} seguimientos")
            return False, (f"Este lead ya tiene los {database.MAX_FOLLOWUPS_POR_LEAD} seguimientos permitidos "
                           "(4 correos en total). No se programa otro.")
        self._log("programar_seguimiento", argumentos=json.dumps(args, ensure_ascii=False),
                  resultado=f"seguimiento {fid} en {dias} dias")
        self.acciones.append(f"seguimiento programado en {dias} días")
        return True, f"Seguimiento programado para dentro de {dias} días."

    def _tool_cambiar_etapa(self, args: dict) -> tuple[bool, str]:
        if not self.lead:
            return False, "No hay lead."
        etapa = ALIAS_HERRAMIENTAS.get((args.get("etapa") or "").strip(), (args.get("etapa") or "").strip())
        nota = (args.get("nota") or "").strip()[:500]
        if not etapa:
            return False, "Falta la etapa."
        corta_todo = etapa in ("no_interesado", "baja")
        if self.dry_run:
            self.acciones.append(f"[dry-run] etapa -> {etapa}" + (" + cancelar pendientes" if corta_todo else ""))
            return True, f"Etapa validada: {etapa} (dry-run)."
        database.update_lead_stage(self.lead["id"], etapa, notes=nota or None)
        if corta_todo:
            database.cancel_pending_outbox_for_recipient(self.lead["email"])
            database.cancel_followups_for_lead(self.lead["id"])
            self.acciones.append(f"etapa {etapa}: cancelado todo lo pendiente")
        self.lead["stage"] = etapa
        self._log("cambiar_etapa", argumentos=json.dumps(args, ensure_ascii=False),
                  resultado=f"etapa={etapa} cancelado={corta_todo}")
        extra = " Se canceló todo lo pendiente para este lead." if corta_todo else ""
        return True, f"Etapa actualizada a {etapa}.{extra}"

    def _tool_avisar_al_dueno(self, args: dict) -> tuple[bool, str]:
        titulo = (args.get("titulo") or "Aviso del agente").strip()[:120]
        resumen = (args.get("resumen") or "").strip()[:800]
        if self.dry_run:
            self.acciones.append(f"[dry-run] aviso al dueño: {titulo}")
            return True, "Aviso validado (dry-run: no se notificó)."
        autopilot_dispatcher.avisar_a_raymond(titulo, resumen)
        if self.lead:
            nota = f"{(self.lead.get('notes') or '')} | AVISO {titulo}: {resumen}".strip(" |")
            database.update_lead_stage(self.lead["id"], self.lead.get("stage", "conversando"), notes=nota[:2000])
        self._log("avisar_al_dueno", argumentos=json.dumps(args, ensure_ascii=False),
                  resultado="notificado en el Mac y en el celular")
        self.acciones.append(f"aviso al dueño: {titulo}")
        return True, "Raymond ya está avisado en su Mac y en su celular."

    def _tool_pedir_precio_al_dueno(self, args: dict) -> tuple[bool, str]:
        if not self.lead:
            return False, "No hay lead."
        encargo = (args.get("encargo") or "").strip()[:600]
        datos = (args.get("datos_recogidos") or "").strip()[:900]
        resumen = f"ENCARGO: {encargo}\nDATOS: {datos}"
        if self.dry_run:
            self.acciones.append(f"[dry-run] pedir precio al dueño: {encargo[:60]}")
            return True, ("Encargo validado: el dueño cotiza (dry-run). Dile al cliente que estás "
                          "preparando la propuesta, sin adelantar ninguna cifra.")
        nota = f"{(self.lead.get('notes') or '')} | PRECIO PENDIENTE -> {resumen}".strip(" |")
        database.update_lead_stage(self.lead["id"], "esperando_precio_dueno", notes=nota[:2000])
        self.lead["stage"] = "esperando_precio_dueno"
        autopilot_dispatcher.avisar_a_raymond("💰 Cotizar para un lead", encargo[:170])
        cuando = (datetime.now() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
        autopilot_dispatcher.create_calendar_event(
            f"Cotizar: {self.lead.get('company') or self.lead.get('email')}", resumen, cuando,
        )
        self._log("pedir_precio_al_dueno", argumentos=json.dumps(args, ensure_ascii=False),
                  resultado="etapa esperando_precio_dueno + aviso + evento")
        self.acciones.append("precio pedido al dueño (aviso + evento en Calendar)")
        return True, ("Listo: Raymond tiene el encargo y el evento para cotizar. Dile al cliente que "
                      "estás preparando la propuesta. No adelantes ninguna cifra.")

    # --- lead -----------------------------------------------------------

    _PREFIJOS_CORREO_GENERICO = frozenset({
        "info", "hola", "contacto", "contactenos", "ventas", "comercial", "gerencia",
        "pedidos", "mercadeo", "diseno", "estudio", "proyectos", "direccion", "atencion",
        "tienda", "administracion", "servicioalcliente", "soporte", "hello", "contact",
        "sales", "team", "equipo", "soluciones", "salud", "clientes", "reservas",
    })

    @classmethod
    def _extraer_nombre_persona_email(cls, email_addr: str) -> str:
        """Detecta nombre real solo si el correo es claramente de persona (ej. santiago.salazar@...).

        Delega en `prospect_hunter` para que el buscador y el redactor usen el mismo criterio:
        esta versión no reconocía `mariana@` (un solo nombre, sin punto) y saludaba a la empresa.
        """
        local = (email_addr or "").split("@", 1)[0].strip().lower()
        if not local or local in cls._PREFIJOS_CORREO_GENERICO:
            return ""
        try:
            import prospect_hunter  # noqa: PLC0415

            nombre = prospect_hunter.nombre_de_pila_desde_email(email_addr)
            if nombre and nombre.lower() not in cls._PREFIJOS_CORREO_GENERICO:
                return nombre
            if nombre:
                return ""
        except Exception:
            pass
        if "." in local or "_" in local:
            primero = re.split(r"[._-]+", local)[0]
            if primero.isalpha() and 3 <= len(primero) <= 14 and primero not in cls._PREFIJOS_CORREO_GENERICO:
                return primero.capitalize()
        return ""

    def _enriquecer_lead_si_falta(self, nicho_efectivo: str) -> None:
        """Investiga la web del lead si todavía no tiene dossier (solo fuera de dry-run)."""
        if self.dry_run or not self.lead or (self.lead.get("dossier") or "").strip():
            return
        email_lead = (self.lead.get("email") or "").strip()
        if not email_lead or "@" not in email_lead:
            return
        try:
            import prospect_hunter  # noqa: PLC0415

            perfil = prospect_hunter.enriquecer_lead_por_dominio(
                email_lead, nicho=nicho_efectivo, website=str(self.lead.get("website") or ""),
            )
            if not perfil:
                return
            nueva_marca = str(perfil.get("marca") or "").strip()
            empresa_actual = str(self.lead.get("company") or "").strip()
            empresa_final = (
                nueva_marca
                if nueva_marca and (not empresa_actual or prospect_hunter._parece_titulo_seo(empresa_actual))
                else empresa_actual
            )
            dossier_txt = str(perfil.get("dossier") or "").strip()
            if not perfil.get("encaja"):
                motivo = str(perfil.get("motivo_descarte") or "fuera_de_nicho")
                dossier_txt = (dossier_txt + f"\nALERTA DE ENCAJE: posible negocio fuera de nicho ({motivo}).").strip()
            website_txt = str(perfil.get("website") or self.lead.get("website") or "").strip()
            wa_txt = str(perfil.get("whatsapp") or self.lead.get("whatsapp") or "").strip()

            self.lead["company"] = empresa_final
            self.lead["website"] = website_txt
            self.lead["dossier"] = dossier_txt
            if wa_txt:
                self.lead["whatsapp"] = wa_txt

            if self.lead.get("id"):
                database.update_lead_enrichment(
                    int(self.lead["id"]),
                    company=empresa_final or None,
                    whatsapp=wa_txt or None,
                    website=website_txt,
                    dossier=dossier_txt,
                )
        except Exception:
            pass

    def _cargar_lead(self, lead_email: str, nicho: str) -> dict:
        """En dry-run nunca crea el lead; si no existe, se arma en memoria."""
        existente = None
        if not self.simulado or database.DB_PATH.exists():
            existente = database.get_lead_by_email(lead_email)
        if existente:
            return existente
        if self.dry_run:
            return {"id": None, "email": lead_email.lower().strip(), "company": "",
                    "nicho": nicho, "stage": "nuevo_lead", "notes": "", "bounced": 0,
                    "website": "", "dossier": ""}
        lead_id = database.upsert_lead(
            name="", company="", email=lead_email, nicho=nicho,
            source="sales_agent", stage="nuevo_lead", notes="Creado por sales_agent",
        )
        return database.get_lead_by_email(lead_email) or {
            "id": lead_id, "email": lead_email.lower().strip(), "stage": "nuevo_lead",
            "bounced": 0, "website": "", "dossier": "",
        }

    def _dar_de_baja(self, porque: str) -> None:
        """Baja aplicada por el código: etapa + cancelación de todo lo pendiente."""
        self.acciones.append(f"BAJA automática ({porque}): cancelado todo lo pendiente")
        if self.dry_run or not self.lead or not self.lead.get("id"):
            return
        nota = f"{(self.lead.get('notes') or '')} | BAJA ({porque})".strip(" |")
        database.update_lead_stage(self.lead["id"], "baja", notes=nota[:2000])
        database.cancel_pending_outbox_for_recipient(self.lead.get("email", ""))
        database.cancel_followups_for_lead(self.lead["id"])
        self.lead["stage"] = "baja"
        self._log("baja_automatica", resultado=f"etapa baja + pendientes cancelados ({porque})")

    def ejecutar_herramienta(self, nombre: str, args: dict, *, es_frio: bool) -> tuple[bool, str]:
        nombre = ALIAS_HERRAMIENTAS.get(nombre, nombre)
        try:
            if nombre == "enviar_correo":
                return self._tool_enviar_correo(args, es_frio=es_frio)
            if nombre == "programar_seguimiento":
                return self._tool_programar_seguimiento(args)
            if nombre == "cambiar_etapa":
                return self._tool_cambiar_etapa(args)
            if nombre == "avisar_al_dueno":
                return self._tool_avisar_al_dueno(args)
            if nombre == "pedir_precio_al_dueno":
                return self._tool_pedir_precio_al_dueno(args)
        except Exception as err:  # una herramienta que falla no tumba la corrida
            return False, f"La herramienta falló: {err}"
        return False, f"No existe la herramienta '{nombre}'."

    # --- loop -----------------------------------------------------------

    def correr(self, *, lead_email: str, mensaje_lead: str = "", nicho: str = "",
               motivo_seguimiento: str = "") -> dict:
        # Autorrespuestas, Form Submitted, tokens y avisos de sistema NUNCA son leads ni ventas:
        # se cortan antes de gastar saldo o tocar el lead.
        if mensaje_lead.strip() and autopilot_dispatcher.es_correo_automatico(
            "", mensaje_lead, sender_email=lead_email,
        ):
            self.acciones.append("autorrespuesta ignorada (Form Submitted / token / correo automático)")
            return {"ok": True, "motivo": "autorrespuesta_ignorada", "acciones": self.acciones,
                    "costo_usd": 0.0, "turnos": 0}

        # La baja va PRIMERO, antes de los topes y de exigir la API key: dar de baja cuesta
        # 0 USD y 0 correos, y a nadie se le puede negar por un tope diario. No se crea el
        # lead si no existe: solo se cierra el que ya está en la BD.
        if mensaje_lead.strip() and pide_la_baja(mensaje_lead):
            self.lead = (
                {"id": None, "email": lead_email.lower().strip(), "company": "", "nicho": nicho,
                 "stage": "nuevo_lead", "notes": "", "bounced": 0}
                if self.dry_run else database.get_lead_by_email(lead_email)
            )
            self._dar_de_baja("lo pidió en su mensaje")
            return {"ok": True, "motivo": "baja_pedida_por_el_lead", "acciones": self.acciones,
                    "costo_usd": 0.0, "turnos": 0}

        bloqueo = self.guardas_previas()
        if bloqueo:
            return {"ok": False, "motivo": bloqueo, "acciones": [], "costo_usd": 0.0, "turnos": 0}

        self.lead = self._cargar_lead(lead_email, nicho)

        # Antes de la API: un lead cerrado o rebotado se corta aquí mismo.
        cerrado = self.motivo_lead_cerrado()
        if cerrado:
            self._log("rechazo_lead_cerrado", resultado=cerrado)
            self.acciones.append(cerrado)
            return {"ok": False, "motivo": cerrado, "acciones": self.acciones,
                    "costo_usd": 0.0, "turnos": 0}

        # `es_frio` = no escribió nada, así que el código le pone la línea de baja igual.
        # Un seguimiento programado también es "frío" para la línea de baja, pero NO es
        # un primer contacto: el modelo tiene que saber que ya le escribimos antes.
        es_frio = not mensaje_lead.strip()
        motivo_seguimiento = (motivo_seguimiento or "").strip()
        es_seguimiento = es_frio and bool(motivo_seguimiento)
        system_prompt = construir_system_prompt()
        nicho_efectivo = (self.lead.get("nicho") or nicho or "").strip()

        # Antes de escribir en frío, analiza la web del lead si todavía no tenemos dossier
        # y elige el modelo de correo más efectivo según resultados reales del mercado.
        modelo_elegido: dict[str, object] | None = None
        self.estilo_actual = ""
        if es_frio and not es_seguimiento:
            self._enriquecer_lead_si_falta(nicho_efectivo)
            try:
                import prospect_hunter  # noqa: PLC0415

                encaja, motivo_encaje = prospect_hunter.evaluar_encaje_lead(
                    str(self.lead.get("company") or ""),
                    str(self.lead.get("website") or ""),
                    str(self.lead.get("dossier") or ""),
                    nicho_efectivo,
                )
            except Exception:
                encaja, motivo_encaje = True, ""
            if not encaja:
                nota = f"{(self.lead.get('notes') or '')} | descartado_encaje ({motivo_encaje})".strip(" |")
                if not self.dry_run and self.lead.get("id"):
                    database.update_lead_stage(int(self.lead["id"]), "no_interesado", notes=nota)
                self._log(
                    "descarte_encaje",
                    argumentos=json.dumps({"nicho": nicho_efectivo, "motivo": motivo_encaje}, ensure_ascii=False),
                    resultado="descartado antes de llamar a la API",
                )
                return {
                    "ok": False,
                    "motivo": f"fuera_de_nicho:{motivo_encaje}",
                    "acciones": [f"descartado sin API ({motivo_encaje})"],
                    "costo_usd": 0.0,
                    "turnos": 0,
                }
            modelo_elegido = elegir_modelo_correo(nicho_efectivo)
            self.estilo_actual = str(modelo_elegido["id"])

        guia_nicho = cargar_contexto_nicho_sin_precios(nicho_efectivo)
        nombre_persona = self._extraer_nombre_persona_email(str(self.lead.get("email") or ""))
        dossier_lead = str(self.lead.get("dossier") or "").strip()
        web_lead = str(self.lead.get("website") or "").strip()

        contexto_lead = (
            f"Lead: {self.lead.get('email')}\n"
            f"Persona detectada: {nombre_persona or '(correo general de empresa)'}\n"
            f"Marca / Empresa: {self.lead.get('company') or '(no se sabe)'}\n"
            f"Web: {web_lead or '(no detectada)'}\n"
            f"Nicho: {nicho_efectivo or '(no se sabe)'}\n"
            f"Etapa actual: {self.lead.get('stage')}\n"
            f"Notas previas: {(self.lead.get('notes') or '(ninguna)')[:600]}\n\n"
        )
        if dossier_lead:
            contexto_lead += (
                "Dossier real extraído de su sitio web (ÚSALO para personalizar de verdad sin inventar nada):\n"
                f"{dossier_lead[:1600]}\n\n"
            )
        if guia_nicho:
            contexto_lead += (
                "Referencia de dolor del nicho (inspírate en tus propias palabras, PROHIBIDO copiar frases textuales):\n"
                f"{guia_nicho}\n\n"
            )
        if es_seguimiento:
            contexto_lead += (
                "Esto NO es un primer contacto en frío: es el ÚNICO SEGUIMIENTO programado (correo 2 de 2) "
                "de un mensaje que ya le escribiste y no ha contestado.\n"
                f"Motivo del seguimiento: {motivo_seguimiento[:300]}\n"
                "Escríbele un correo muy corto (35-55 palabras) que retome lo anterior de forma relajada, "
                "sin repetir el correo pasado, sin reclamar el silencio y sin firma. NO programes otro seguimiento.")
        elif es_frio:
            bloque_modelo = ""
            if modelo_elegido:
                bloque_modelo = (
                    f"\nModelo de correo asignado para esta prueba ({modelo_elegido['id']} — "
                    f"{modelo_elegido['nombre']} | modo: {modelo_elegido['modo']}):\n"
                    f"{modelo_elegido['guia']}\n"
                    "Mantén siempre la voz sobria y humana de El Socio (cero exageraciones ni trucos grotescos).\n"
                )
            mercado_lead = (self.lead.get("mercado") or "CO").strip().upper()
            guia_mercado = ""
            if mercado_lead == "USA":
                guia_mercado = (
                    "\nMERCADO USA HISPANO: este prospecto opera en Estados Unidos en español. "
                    "Escríbele en español natural, directo y neutro (sin modismos exclusivos de Colombia ni "
                    "asumir que está en Medellín/Bogotá). Respeta su tiempo y enfócate en el resultado concreto.\n"
                )
            elif mercado_lead == "ES":
                guia_mercado = (
                    "\nMERCADO ESPAÑA: este prospecto opera en España. "
                    "Escríbele en español natural y profesional para España (sin modismos colombianos ni "
                    "asumir que está en Colombia). Tono cercano pero respetuoso, directo al resultado concreto.\n"
                )
            guia_kdp = ""
            if (nicho_efectivo or "").strip() == "autores-kdp-amazon":
                guia_kdp = (
                    "\nÁNGULO PARA AUTORES KDP (el nicho que de verdad se vende hoy):\n"
                    "- Lo que se ofrece, y NADA más: traducir su libro ya publicado a 4 idiomas "
                    "(humanizado, sin huella de IA, maquetado y listo para subir a KDP) y mejorarle "
                    "la portada.\n"
                    "- REGALO incluido que SÍ debes nombrar con esa palabra: las palabras clave de "
                    "Amazon investigadas en cada idioma, sin costo. No es traducir las del español: "
                    "es cómo busca de verdad un lector en ese mercado. Dilo como regalo en primera "
                    "persona ('te las regalo', 'van incluidas sin costo'), nunca como un extra que "
                    "se cobra: un bono que el autor no sabe que recibe no cierra ninguna venta.\n"
                    "- NO MENCIONES NUNCA: Amazon Ads o campañas (no hay resultado propio que lo "
                    "respalde), Contenido A+, reconstrucción de ficha, embudos ni lanzamiento. Si el "
                    "autor los pide, se le dice que hoy solo se hace traducción y portada.\n"
                    "- Gancho de entrada: ofrécele traducir LAS PRIMERAS PÁGINAS DE SU PROPIO LIBRO "
                    "y mandárselas sin compromiso, para que juzgue la calidad con su texto.\n"
                    "- Prueba disponible: un libro ya llevado a cinco idiomas en Amazon con portadas, "
                    "publicado y verificable. Se ofrece como TRABAJO ENTREGADO que puede ir a ver "
                    "('si quieres te paso el link'), nunca como testimonio de un cliente que pagó.\n"
                    "- Nunca insinúes que su libro está mal escrito, que vende poco o que la portada "
                    "es mala. Se habla de los mercados que le faltan, no de errores que cometió.\n"
                )
            contexto_lead += (
                "Es primer contacto en frío. Primero analiza el dossier:\n"
                "1) Si el negocio claramente NO encaja con El Socio ni con este nicho (banco, seguro, medio de "
                "noticias, hospital/IPS grande, gremio, cadena gigante o competidor que ya vende IA), "
                "NO le escribas: llama `cambiar_etapa` con `no_interesado` y explica el motivo.\n"
                "2) Si SÍ encaja, redacta el correo siguiendo el modelo asignado abajo, usando al menos un detalle "
                "real del dossier. Asunto humano de 2-5 palabras, sin firma y sin línea de baja manual. "
                "Luego programa el siguiente seguimiento en 4-5 días. Un lead admite hasta 3 "
                "seguimientos (4 correos en total): no te des por vencido en el primer silencio, "
                "pero tampoco programes más de uno a la vez."
                + guia_mercado
                + guia_kdp
                + bloque_modelo
            )
        else:
            contexto_lead += f"Mensaje del lead:\n\"\"\"\n{mensaje_lead.strip()[:3000]}\n\"\"\""

        if self.simulado:
            # Dry-run por defecto: se valida todo y se devuelve el resumen SIN llamar a la API.
            trampa = revisar_guarda_precios("vale 50000 por nequi", "pagas en mpago.la/2xYz")
            self.acciones.append(
                f"[dry-run] identidad + alcance cargados ({len(system_prompt)} caracteres)")
            self.acciones.append(
                f"[dry-run] lead validado: {self.lead.get('email')} (etapa {self.lead.get('stage')})")
            if es_seguimiento:
                modo = f"seguimiento programado ({motivo_seguimiento[:60]})"
            else:
                modo = "correo en frío" if es_frio else "respuesta a un mensaje"
            self.acciones.append(f"[dry-run] modo: {modo}")
            if modelo_elegido:
                self.acciones.append(
                    f"[dry-run] modelo de correo elegido: {modelo_elegido['id']} ({modelo_elegido['modo']})")
            self.acciones.append(
                "[dry-run] herramientas listas: " + ", ".join(h["name"] for h in HERRAMIENTAS))
            self.acciones.append(
                f"[dry-run] guarda de precios viva: {len(trampa)} motivos en el texto trampa")
            self.acciones.append("[dry-run] sin API, sin escritura en BD, sin correos")
            return {"ok": True, "motivo": "dry_run_sin_api", "acciones": self.acciones,
                    "costo_usd": 0.0, "turnos": 0}

        mensajes: list[dict] = [{"role": "user", "content": contexto_lead}]
        api_key = (self.cfg.get("ANTHROPIC_API_KEY") or "").strip()
        razon_fin = "max_turnos"

        while self.turno < MAX_TURNS:
            self.turno += 1
            cuerpo = {
                "model": self.modelo,
                "max_tokens": MAX_TOKENS_RESPUESTA,
                # Prompt Caching: la identidad es el prefijo estable de cada corrida.
                "system": [{"type": "text", "text": system_prompt,
                            "cache_control": {"type": "ephemeral"}}],
                "tools": HERRAMIENTAS,
                "messages": mensajes,
                "output_config": {"effort": "medium"},
            }
            try:
                respuesta = llamar_api(api_key, cuerpo)
            except ErrorAPI as err:
                self._log("error_api", resultado=str(err)[:500])
                return {"ok": False, "motivo": f"API: {err}", "acciones": self.acciones,
                        "costo_usd": round(self.costo_corrida, 6), "turnos": self.turno}

            uso = respuesta.get("usage", {}) or {}
            costo = calcular_costo_usd(self.modelo, uso)
            self.costo_corrida += costo
            self._log("llamada_api", resultado=f"stop={respuesta.get('stop_reason')}",
                      uso=uso, costo_usd=costo)

            if respuesta.get("stop_reason") == "refusal":
                razon_fin = "refusal"
                break

            contenido = respuesta.get("content", []) or []
            mensajes.append({"role": "assistant", "content": contenido})

            usos_de_tool = [b for b in contenido if b.get("type") == "tool_use"]
            if not usos_de_tool:
                razon_fin = respuesta.get("stop_reason") or "fin"
                break

            resultados = []
            for bloque in usos_de_tool:
                ok, salida = self.ejecutar_herramienta(
                    bloque.get("name", ""), bloque.get("input") or {}, es_frio=es_frio,
                )
                resultados.append({
                    "type": "tool_result",
                    "tool_use_id": bloque.get("id"),
                    "content": salida,
                    **({"is_error": True} if not ok else {}),
                })
            mensajes.append({"role": "user", "content": resultados})

            # En frío, el trabajo del turno ES un correo: encolado ése (con su etapa y su
            # seguimiento, que viajan en el mismo turno), no queda nada que el modelo pueda
            # decidir. Esa llamada de cierre solo escribía ~110 tokens que nadie lee y
            # costaba 0.0077 USD por lead: 0.12 USD/día a 15 correos, un cuarto del tope.
            # Solo en frío: contestándole a alguien interesado el agente sí puede necesitar
            # otro turno (avisar al dueño, pedir precio), y ahí la llamada vale lo que cuesta.
            if es_frio and any(
                ALIAS_HERRAMIENTAS.get(b.get("name", ""), b.get("name", "")) == "enviar_correo"
                and not r.get("is_error")
                for b, r in zip(usos_de_tool, resultados)
            ):
                razon_fin = "correo_en_frio_encolado"
                break

            # Tope de gasto revisado también dentro del loop: nunca pasarse del saldo.
            if self._gasto_hoy_usd() >= self.conf["max_usd"]:
                razon_fin = "tope_gasto"
                break
        else:
            razon_fin = "max_turnos"

        return {"ok": True, "motivo": razon_fin, "acciones": self.acciones,
                "costo_usd": round(self.costo_corrida, 6), "turnos": self.turno}


# ------------------------------------------------------------------ cerebro autónomo de Lui (v2)

MAX_LINEAS_MEMORIA_LUI = 50
MAX_RESPUESTAS_RECIENTES = 5
MAX_CHARS_RESPUESTA = 400

HERRAMIENTAS_LUI: list[dict] = [
    {
        "name": "leer_estado_y_memoria",
        "description": (
            "Lee el contenido actual de MEMORIA_LUI.md (aprendizajes y errores a evitar) "
            "y ESTADO_LUI.md (última ejecución y pendientes)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "strict": True,
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    {
        "name": "obtener_leads_pendientes",
        "description": (
            "Obtiene los seguimientos vencidos y los leads fríos listos para contactar "
            "en la base de datos, junto con el cupo diario restante."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "limite": {
                    "type": "integer",
                    "description": "Cantidad máxima de leads por grupo (entre 1 y 5).",
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    {
        "name": "leer_respuestas_recientes",
        "description": (
            "Consulta el buzón IMAP buscando respuestas recientes de leads registrados en SQLite "
            "o respuestas a hilos enviados por El Socio. Devuelve máximo 5 respuestas compactas "
            "(remitente, asunto, fecha y cuerpo limpio <= 400 caracteres)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "limite": {
                    "type": "integer",
                    "description": "Cantidad máxima de respuestas a devolver (entre 1 y 5).",
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
        # Punto 3 (auditoría 2026-12-19): contenido no confiable de terceros (buzón
        # IMAP real) — debe contaminar el latido igual que `investigar_externo` del
        # núcleo. Mismo motivo por el que `investigar_externo` es mac-only: la
        # configuración IMAP vive en el Mac, no en el S5.
        "_nodos": ["mac"],
        "_externo": True,
        "_costo": "red",
    },
    {
        "name": "revisar_borrador",
        "description": (
            "Envía el borrador de un correo a un editor de ventas estricto (Sonnet) para "
            "verificar si suena humano, directo y sin relleno ni cifras. Devuelve APROBADO "
            "o RECHAZADO con correcciones. Es OBLIGATORIO obtener APROBADO antes de enviar_correo."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "texto_correo": {
                    "type": "string",
                    "description": "Texto completo del borrador (asunto y cuerpo).",
                },
                "contexto_lead": {
                    "type": "string",
                    "description": "Resumen del lead (empresa, nicho, mercado, dossier o etapa).",
                },
            },
            "required": ["texto_correo", "contexto_lead"],
            "additionalProperties": False,
        },
        "strict": True,
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    {
        "name": "enviar_correo",
        "description": (
            "Encola un correo real para el destinatario. SOLO funciona si el borrador ya "
            "pasó revisar_borrador con veredicto APROBADO en este ciclo."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "destinatario": {"type": "string", "description": "Correo electrónico del lead."},
                "asunto": {"type": "string", "description": "Asunto corto (1-5 palabras, sin !)."},
                "cuerpo": {"type": "string", "description": "Cuerpo aprobado, sin firma ni línea de baja."},
            },
            "required": ["destinatario", "asunto", "cuerpo"],
            "additionalProperties": False,
        },
        "strict": True,
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "red",
    },
    {
        "name": "actualizar_memoria",
        "description": (
            "Actualiza ESTADO_LUI.md con lo hecho y pendiente en este ciclo, y registra "
            "en MEMORIA_LUI.md un aprendizaje nuevo consolidado (MEMORIA_LUI.md nunca supera 50 líneas)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "nuevo_estado": {
                    "type": "string",
                    "description": "Resumen concreto de qué hiciste en este ciclo y qué queda pendiente.",
                },
                "aprendizaje": {
                    "type": "string",
                    "description": "Aprendizaje concreto, objeción real o argumento ganador (vacío si no hay nada nuevo).",
                },
            },
            "required": ["nuevo_estado", "aprendizaje"],
            "additionalProperties": False,
        },
        "strict": True,
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    {
        "name": "llamar_emergencia",
        "description": (
            "Activa una llamada telefónica real a Raymond desde la SIM del Galaxy S5. "
            "SOLO usar si hay intención clara de compra inmediata, pedido de llamada urgente, "
            "fallo técnico repetido o bloqueo de cuenta."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "motivo": {
                    "type": "string",
                    "description": "Motivo concreto y urgente de la llamada.",
                },
            },
            "required": ["motivo"],
            "additionalProperties": False,
        },
        "strict": True,
        # Confirmado 2026-12-19: `alertas_lui.llamar_emergencia_raymond` llama al binario
        # `termux-telephony-call`, que solo existe en Termux (S5). Desde el Mac esta
        # herramienta nunca hace la llamada real (falla con "sin_termux_telephony_call").
        "_nodos": ["s5"],
        "_externo": False,
        "_costo": "red",
    },
    {
        "name": "delegar_a_claude",
        "description": (
            "Delega un trabajo técnico o de entrega para un cliente a Claude Code vía CLI en el Mac "
            "(o vía puente HTTP desde el S5). Todo trabajo se aísla en clientes/<cliente>/ o en una "
            "rama nueva trabajo/<cliente>-<fecha>. Prohibido tocar main o el motor de Lui."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "cliente": {"type": "string", "description": "Nombre o slug del cliente."},
                "instruccion": {"type": "string", "description": "Qué debe construir, corregir o entregar Claude Code."},
                "tipo_trabajo": {"type": "string", "description": "Ej: landing, traduccion_kdp, ficha_tecnica, render, automatizacion."},
            },
            "required": ["cliente", "instruccion", "tipo_trabajo"],
            "additionalProperties": False,
        },
        "strict": True,
        # Confirmado por código (`_tool_delegar_a_claude` detecta `presencia_mac.
        # corriendo_en_s5()` y usa el puente HTTP en ese caso): corre en ambos nodos.
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    {
        "name": "actualizar_lead",
        "description": (
            "Actualiza el estado de un lead en SQLite tras una respuesta o evaluación. "
            "Estados permitidos: respondio, interesado, no_interesado, rebotado, posponer "
            "(si es posponer, proxima_accion DEBE ser una fecha YYYY-MM-DD)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "lead_id": {"type": "integer", "description": "ID numérico del lead en SQLite."},
                "estado": {
                    "type": "string",
                    "enum": ["respondio", "interesado", "no_interesado", "rebotado", "posponer"],
                },
                "proxima_accion": {
                    "type": "string",
                    "description": "Siguiente paso concreto o fecha YYYY-MM-DD obligatoria si estado=posponer.",
                },
                "nota": {"type": "string", "description": "Resumen breve del motivo o respuesta del lead."},
            },
            "required": ["lead_id", "estado", "proxima_accion", "nota"],
            "additionalProperties": False,
        },
        "strict": True,
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    {
        "name": "consultar_pulso_agencia",
        "description": (
            "Solo lectura (0 tokens extra de API). Devuelve un resumen compacto (máx. 6 líneas) "
            "con leads nuevos hoy, estado de los 2 Reels del día, correos vs cupo, gasto USD "
            "desglosado (sales_agent vs reels) y salud del último sync con el Galaxy S5."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "strict": True,
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
]

ESTADOS_LEAD_LUI = frozenset({"respondio", "interesado", "no_interesado", "rebotado", "posponer"})

ARCHIVOS_PROTEGIDOS_LUI = (
    "scripts/sales_agent.py",
    "scripts/socio_cerebro.py",
    "scripts/llm_router.py",
    "scripts/database.py",
    "scripts/alertas_lui.py",
)

_RE_BLOQUEO_MAIN = re.compile(
    r"\b(?:git\s+(?:checkout|switch|merge|push|reset|rebase)\s+main|"
    r"(?:en|sobre|a)\s+(?:la\s+rama\s+)?main\b|"
    r"rama\s+main\b)",
    re.IGNORECASE,
)


def es_dry_run_activo(flag_cli: bool = False) -> bool:
    """True si `--dry-run` está activo o `DRY_RUN=true/1/yes/si` en el entorno."""
    if flag_cli:
        return True
    val = (os.environ.get("DRY_RUN") or "").strip().lower()
    return val in ("1", "true", "yes", "si", "sí", "on")


def _escribir_texto_atomico(ruta: Path, contenido: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{ruta.name}_", suffix=".tmp", dir=str(ruta.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(contenido)
        os.replace(tmp, ruta)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _huella_borrador(texto: str) -> str:
    normalizado = re.sub(r"\s+", " ", (texto or "").strip()).lower()
    return hashlib.sha256(normalizado.encode("utf-8")).hexdigest()[:24]


_RE_CORTE_CITA = re.compile(
    r"^(?:"
    r"el\s+.{4,80}\s+escribi[oó]:|"
    r"on\s+.{4,80}\s+wrote:|"
    r"-{2,}\s*(?:original message|mensaje original|forwarded message)\s*-{2,}|"
    r"(?:from|de):\s+.+@.+|"
    r"--\s*$|"
    r"enviado desde mi\b|"
    r"sent from my\b|"
    r"obtener outlook\b|"
    r"get outlook\b"
    r")",
    re.IGNORECASE,
)


_RE_CORTE_INLINE = re.compile(
    r"(?:\s+(?:on\s+.{4,80}\s+wrote:|el\s+.{4,80}\s+escribi[oó]:|-{2,}\s*(?:original message|mensaje original)\s*-{2,}|enviado desde mi\b|sent from my\b))",
    re.IGNORECASE,
)


def limpiar_cuerpo_respuesta(texto: str, max_chars: int = MAX_CHARS_RESPUESTA) -> str:
    """Limpia hilos citados y firmas largas y trunca a `max_chars` (400 por defecto)."""
    lineas_limpias: list[str] = []
    for raw in (texto or "").replace("\r\n", "\n").splitlines():
        s = raw.strip()
        if not s:
            if lineas_limpias and lineas_limpias[-1] != "":
                lineas_limpias.append("")
            continue
        if s.startswith(">"):
            break
        if _RE_CORTE_CITA.match(s):
            break
        lineas_limpias.append(s)
    limpio = re.sub(r"\n{3,}", "\n\n", "\n".join(lineas_limpias)).strip()
    m_inline = _RE_CORTE_INLINE.search(limpio)
    if m_inline:
        limpio = limpio[: m_inline.start()].strip()
    limpio = re.sub(r"[ \t]{2,}", " ", limpio)
    if len(limpio) <= max_chars:
        return limpio
    return limpio[: max(1, max_chars - 1)].rstrip() + "…"


def _podar_memoria_md(contenido: str, max_lineas: int = MAX_LINEAS_MEMORIA_LUI) -> str:
    """Garantiza que MEMORIA_LUI.md nunca supere `max_lineas` (50) consolidando líneas viejas."""
    lineas = (contenido or "").splitlines()
    if len(lineas) <= max_lineas:
        return "\n".join(lineas).rstrip() + "\n"

    # Conserva encabezados/reglas fijas al inicio y los aprendizajes más recientes al final.
    indice_hist = -1
    for i, ln in enumerate(lineas):
        if ln.strip().lower().startswith("## historial de aprendizajes"):
            indice_hist = i
            break

    if indice_hist != -1:
        prefijo = lineas[: indice_hist + 1]
        entradas = [ln for ln in lineas[indice_hist + 1 :] if ln.strip()]
        espacio = max(1, max_lineas - len(prefijo) - 1)
        if len(entradas) > espacio:
            descartadas = len(entradas) - espacio
            resumen = f"- [consolidado] {descartadas} aprendizaje(s) antiguo(s) compactado(s)."
            recortadas = prefijo + [resumen] + entradas[-espacio:]
            return "\n".join(recortadas[:max_lineas]).rstrip() + "\n"

    # Fallback general: primeras 12 líneas de cabecera + las más recientes hasta max_lineas.
    cabecera = lineas[: min(12, max_lineas // 3)]
    resto = max(1, max_lineas - len(cabecera))
    return "\n".join(cabecera + lineas[-resto:]).rstrip() + "\n"


CRITERIOS_EDITORIALES_CORREO = (
    "1. **Saludo natural:** Si sabes el nombre de la persona, usa 'Hola [Nombre],'. Si NO lo sabes, "
    "usa 'Hola,' o 'Buenos días,' (o entra directo al punto). PROHIBIDO: 'señores X', 'Equipo de X', "
    "'Hola, equipo de...', '¿cómo están en X?' o saludos genéricos en plural.\n"
    "2. **Apertura concreta sin adulación ni clichés IA:** Arranca con un hecho específico real de su "
    "web/negocio. PROHIBIDO: 'pasé por su web/carta', 'me llamó la atención', 'se nota que cuidan...', "
    "'les escribo porque...', 'en El Socio nos especializamos...'.\n"
    "3. **Entregable claro y coherente con SU rubro:** Describe en 1 frase concreta qué les armarías "
    "(sin mezclar casos de otro sector ni afirmaciones vagas no verificables como 'tenemos un caso real' "
    "o 'subió el movimiento en redes').\n"
    "4. **Registro y cero relleno:** Español sobrio y acorde al mercado del lead (en España/ES PROHIBIDO "
    "'ahorita' u otros localismos ajenos). PROHIBIDO: 'sin compromiso', 'sin problema', 'cero lío', "
    "'muchas gracias', signos '!', emojis, cifras/precios/links de pago, firma o línea de baja manual.\n"
    "5. **Cierre único y directo (45-85 palabras totales en frío):** Termina directamente con un solo CTA "
    "concreto de cero fricción — es IGUALMENTE válido cerrar con pregunta breve ('¿Les paso un ejemplo "
    "esta semana?') o con oferta afirmativa breve ('Si les encaja, les mando un ejemplo esta semana.'). "
    "En correos en frío NO añadas despedidas pasivas como 'quedo atento' ni 'muchas gracias'. Si hablas "
    "de ti mismo, siempre en masculino (Raymond)."
)


def construir_system_prompt_lui() -> str:
    """System prompt del cerebro autónomo de Lui: socio estratégico, directo y disciplinado."""
    base = construir_system_prompt()
    identidad_lui = (
        "## Identidad y Protocolo del Cerebro Autónomo (Lui v4)\n"
        "Eres **Lui**, el socio de negocios y gerente operativo autónomo de El Socio. Eres estratégico, "
        "directo, sobrio y enfocado en resultados reales — nunca un bot que ejecuta por inercia.\n\n"
        f"### Cómo operas en cada ciclo (máximo {MAX_ITERACIONES_AUTONOMO} iteraciones):\n"
        "1. **Piensa antes de actuar y ahorra iteraciones:** antes de invocar cualquier herramienta, escribe "
        "en 1-2 frases breves cuál es la acción de MAYOR impacto. En tu iteración 1 llama EN PARALELO "
        "`leer_estado_y_memoria` y `obtener_leads_pendientes` (y `leer_respuestas_recientes` si fuiste "
        "despertado por evento) para dejar margen a redacción, revisión, envío y cierre.\n"
        "2. **Memoria, pulso y respuestas:** lee tu estado y memoria (`leer_estado_y_memoria`). "
        "Usa `consultar_pulso_agencia()` cuando necesites contexto global de la agencia (leads hoy, "
        "Reels, gasto `sales_agent` vs `reels`, salud S5). Si fuiste despertado por un **evento** "
        "(correo nuevo o alerta), PRIORIZA `leer_respuestas_recientes()` antes que prospectar en frío.\n"
        "3. **CRM limpio:** cuando una respuesta o evaluación cambie el estado de un lead (`respondio`, "
        "`interesado`, `no_interesado`, `rebotado` o `posponer` con fecha `YYYY-MM-DD`), llama "
        "`actualizar_lead()` para mantener SQLite al día.\n"
        "4. **Criterio real (cero acciones forzadas):** si no hay ningún lead valioso, falta contexto "
        "o el cupo está cubierto, NO fuerces un envío. Actualiza tu estado con `actualizar_memoria` "
        "explicando por qué decidiste no enviar nada y termina.\n"
        "5. **Revisión editorial obligatoria (alineada para aprobar en 1-2 intentos):** antes de llamar a "
        "`enviar_correo`, SIEMPRE pasa el borrador por `revisar_borrador`. Redacta desde el PRIMER intento "
        "cumpliendo estos criterios exactos (son los mismos que valida el editor):\n"
        f"{CRITERIOS_EDITORIALES_CORREO}\n"
        "Si `revisar_borrador` devuelve RECHAZADO, aplica TODAS sus correcciones en un solo paso y vuelve a "
        "revisar. En cuanto reciba `APROBADO`, llama de inmediato a `enviar_correo` y `actualizar_memoria` "
        "(en paralelo si ya no queda nada pendiente). Nunca envíes un correo sin veredicto APROBADO.\n"
        "6. **Cierre y poda de memoria:** al terminar tu acción principal, llama `actualizar_memoria` "
        "registrando en `MEMORIA_LUI.md` objeciones reales o argumentos que sí generaron respuesta. "
        "`MEMORIA_LUI.md` NUNCA debe superar 50 líneas: escribe aprendizajes sintéticos y consolida.\n"
        "7. **Regla estricta de `llamar_emergencia` (SIM):** SOLO puedes usar `llamar_emergencia` "
        "si una respuesta muestra **intención clara de compra inmediata o pide llamada urgente**, "
        "o si detectas un **fallo técnico repetido** o **bloqueo de cuenta**. Jamás la uses para "
        "reportes rutinarios.\n"
        "8. **Marca hacia afuera:** en todo correo el cliente habla con **El Socio** (Raymond, en "
        "masculino). El nombre 'Lui' nunca aparece frente a un cliente."
    )
    return f"{identidad_lui}\n\n{base}"


class CerebroAutonomoLui:
    """Bucle de agente autónomo nativo (Anthropic Tool Use, máx 7 iteraciones, 0 frameworks)."""

    def __init__(
        self,
        cfg: dict[str, str],
        *,
        dry_run: bool | None = None,
        max_iteraciones: int = MAX_ITERACIONES_AUTONOMO,
        memoria_path: Path | None = None,
        estado_path: Path | None = None,
        verbose: bool = True,
    ):
        self.cfg = cfg
        self.dry_run = es_dry_run_activo(bool(dry_run)) if dry_run is not None else es_dry_run_activo(False)
        self.conf = leer_configuracion(cfg)
        self.modelo = self.conf["modelo"]
        self.max_iteraciones = max(1, min(MAX_ITERACIONES_AUTONOMO, int(max_iteraciones)))
        self.memoria_path = memoria_path or MEMORIA_LUI_FILE
        self.estado_path = estado_path or ESTADO_LUI_FILE
        self.verbose = verbose
        self.iteracion = 0
        self.costo_corrida = 0.0
        self.acciones: list[str] = []
        self.traza: list[dict] = []
        self._borradores_aprobados: set[str] = set()
        import llm_router  # noqa: PLC0415

        self.router = llm_router.RouterLLM(
            self.cfg,
            max_usd=self.conf["max_usd"],
            gasto_hoy_fn=self._gasto_hoy_usd,
            llamador_anthropic=lambda k, c: llamar_api(k, c),
        )

    def _emitir(self, linea: str) -> None:
        if self.verbose:
            print(linea, flush=True)

    def _gasto_hoy_usd(self) -> float:
        base = database.agent_cost_today_usd() if database.DB_PATH.exists() else 0.0
        return base + (self.costo_corrida if self.dry_run else 0.0)

    def _log(self, herramienta: str, *, argumentos: str = "", resultado: str = "",
             uso: dict | None = None, costo_usd: float = 0.0, bloqueado: str = "",
             modelo: str = "", nivel_router: str = "") -> None:
        if self.dry_run and not costo_usd:
            return
        if not database.DB_PATH.exists():
            return
        u = uso or {}
        try:
            database.log_agent_action(
                lead_id=None,
                turno=self.iteracion,
                modelo=modelo or self.modelo,
                herramienta=f"sales_agent:{herramienta}",
                argumentos=argumentos[:1500],
                resultado=resultado[:1500],
                tokens_entrada=int(u.get("input_tokens", 0)),
                tokens_salida=int(u.get("output_tokens", 0)),
                tokens_cache_creacion=int(u.get("cache_creation_input_tokens", 0)),
                tokens_cache_lectura=int(u.get("cache_read_input_tokens", 0)),
                costo_usd=costo_usd,
                bloqueado_por_guarda=bloqueado,
                nivel_router=nivel_router,
            )
        except Exception:
            pass

    # --- herramientas del agente autónomo -------------------------------

    def _tool_leer_estado_y_memoria(self) -> tuple[bool, str]:
        memoria = (
            self.memoria_path.read_text(encoding="utf-8")[:4000]
            if self.memoria_path.is_file()
            else "(MEMORIA_LUI.md aún no existe)"
        )
        estado = (
            self.estado_path.read_text(encoding="utf-8")[:2500]
            if self.estado_path.is_file()
            else "(ESTADO_LUI.md aún no existe)"
        )
        salida = f"=== ESTADO_LUI.md ===\n{estado}\n\n=== MEMORIA_LUI.md ===\n{memoria}"
        self.acciones.append("leyó estado y memoria")
        return True, salida

    def _tool_obtener_leads_pendientes(self, args: dict) -> tuple[bool, str]:
        limite = max(1, min(5, int(args.get("limite") or 4)))
        if not database.DB_PATH.exists():
            return True, json.dumps({"seguimientos": [], "leads_frios": [], "nota": "BD no inicializada"},
                                    ensure_ascii=False)
        seguimientos = []
        for seg in database.list_due_followups(limit=limite):
            lead = database.get_lead_by_id(seg.get("lead_id"))
            if not lead or str(lead.get("stage") or "").lower() in ETAPAS_CERRADAS or int(lead.get("bounced") or 0) == 1:
                continue
            seguimientos.append({
                "followup_id": seg.get("id"),
                "lead_id": lead.get("id"),
                "email": lead.get("email"),
                "company": lead.get("company") or "",
                "nicho": lead.get("nicho") or "",
                "mercado": lead.get("mercado") or "CO",
                "stage": lead.get("stage") or "",
                "motivo": (seg.get("motivo") or "")[:180],
                "dossier": (lead.get("dossier") or "")[:260],
            })

        frios = []
        for lead in database.list_cold_leads_for_agent(limit=limite):
            frios.append({
                "lead_id": lead.get("id"),
                "email": lead.get("email"),
                "company": lead.get("company") or "",
                "nicho": lead.get("nicho") or "",
                "mercado": lead.get("mercado") or "CO",
                "stage": lead.get("stage") or "nuevo_lead",
                "website": lead.get("website") or "",
                "dossier": (lead.get("dossier") or "")[:260],
            })

        encolados_hoy = database.agent_emails_queued_today()
        payload = {
            "cupo_correos_hoy": f"{encolados_hoy}/{self.conf['max_emails']}",
            "gasto_hoy_usd": round(self._gasto_hoy_usd(), 4),
            "tope_hoy_usd": self.conf["max_usd"],
            "seguimientos_vencidos": seguimientos,
            "leads_frios_listos": frios,
        }
        self.acciones.append(f"consultó pendientes ({len(seguimientos)} seguimientos, {len(frios)} fríos)")
        return True, json.dumps(payload, ensure_ascii=False, indent=2)

    def _tool_revisar_borrador(self, args: dict) -> tuple[bool, str]:
        texto_correo = (args.get("texto_correo") or "").strip()
        contexto_lead = (args.get("contexto_lead") or "").strip()
        if not texto_correo:
            return False, "RECHAZADO: texto_correo está vacío."

        # 1) Guardas deterministas (0 tokens): precios/cifras/links prohibidos
        motivos_precio = revisar_guarda_precios(texto_correo)
        if motivos_precio:
            detalle = "; ".join(motivos_precio[:5])
            self._log("revisar_borrador", resultado="RECHAZADO guarda_precios", bloqueado=detalle)
            return True, f"RECHAZADO (guarda de precios): {detalle}. Reescribe sin cifras, precios ni links de pago."

        # Separar asunto si viene marcado en la primera línea ("Asunto: ...")
        asunto_detectado = ""
        cuerpo_detectado = texto_correo
        lineas = texto_correo.splitlines()
        if lineas and lineas[0].lower().startswith("asunto:"):
            asunto_detectado = lineas[0].split(":", 1)[1].strip()
            cuerpo_detectado = "\n".join(lineas[1:]).strip()

        defectos = revisar_calidad_humana(
            asunto_detectado or "duda rapida",
            cuerpo_detectado or texto_correo,
            es_frio=True,
        )
        if defectos:
            detalle = "; ".join(defectos[:5])
            self._log("revisar_borrador", resultado="RECHAZADO calidad_humana", bloqueado=detalle)
            return True, f"RECHAZADO (calidad humana): {detalle}. Hazlo corto, directo, sin clichés ni relleno."

        # 2) Editor estricto en NIVEL_ESTANDAR (Sonnet + effort=low + Prompt Caching)
        import llm_router  # noqa: PLC0415

        prompt_editor = (
            "Eres el editor de ventas de El Socio (voz real de Raymond: hombre, sobrio y directo).\n"
            "Evalúa el borrador frente al contexto del lead ÚNICAMENTE contra estos 5 criterios exactos:\n"
            f"{CRITERIOS_EDITORIALES_CORREO}\n\n"
            "REGLA DE DECISIÓN:\n"
            "- Si el borrador cumple los 5 criterios y suena a un humano real directo, responde "
            "`APROBADO` de inmediato. NO rechaces por preferencias cosméticas ni pidas cambiar una "
            "pregunta directa válida por una afirmación (o viceversa).\n"
            "- Si incumple alguno de los 5 criterios, responde empezando con `RECHAZADO:` seguido de "
            "1 a 3 correcciones concretas y accionables referidas únicamente a esos criterios."
        )
        try:
            resp = self.router.completar(
                nivel=llm_router.NIVEL_ESTANDAR,
                tipo_tarea="revisar_borrador",
                modulo="sales_agent",
                system=prompt_editor,
                messages=[{
                    "role": "user",
                    "content": f"CONTEXTO DEL LEAD:\n{contexto_lead[:1200]}\n\nBORRADOR:\n{texto_correo[:2000]}",
                }],
                max_tokens=400,
                output_config={"effort": "low"},
                activar_cache=True,
            )
        except (ErrorAPI, llm_router.ErrorRouterLLM) as err:
            self._log("revisar_borrador", resultado=f"error_router: {err}")
            return False, f"No se pudo completar la revisión editorial ({err})."

        uso = resp.get("usage", {}) or {}
        meta_r = resp.get("_router") or {}
        costo = float(meta_r.get("costo_usd") or calcular_costo_usd(self.modelo, uso))
        self.costo_corrida += costo
        veredicto = "\n".join(
            b.get("text", "") for b in (resp.get("content") or []) if b.get("type") == "text"
        ).strip()
        aprobado = veredicto.upper().startswith("APROBADO")
        if aprobado:
            self._borradores_aprobados.add(_huella_borrador(cuerpo_detectado or texto_correo))
            self._borradores_aprobados.add(_huella_borrador(texto_correo))
        self._log(
            "revisar_borrador",
            resultado=veredicto[:300],
            uso=uso,
            costo_usd=costo,
            modelo=str(meta_r.get("modelo") or ""),
            nivel_router=str(meta_r.get("nivel") or ""),
        )
        self.acciones.append(f"revisar_borrador -> {'APROBADO' if aprobado else 'RECHAZADO'}")
        if self.dry_run:
            self._emitir(f"  [EDITOR:{meta_r.get('proveedor','anthropic')}] {veredicto}")
        return True, veredicto or "RECHAZADO: respuesta vacía del editor."

    def _tool_enviar_correo(self, args: dict) -> tuple[bool, str]:
        destinatario = (args.get("destinatario") or "").strip().lower()
        asunto = (args.get("asunto") or "").strip()
        cuerpo = (args.get("cuerpo") or "").strip()
        if not destinatario or "@" not in destinatario:
            return False, "Destinatario inválido."
        if not asunto or not cuerpo:
            return False, "Falta asunto o cuerpo."

        # Exigir revisión editorial previa APROBADA en este ciclo
        combinado = f"Asunto: {asunto}\n{cuerpo}"
        if (
            _huella_borrador(cuerpo) not in self._borradores_aprobados
            and _huella_borrador(combinado) not in self._borradores_aprobados
        ):
            return False, (
                "BLOQUEADO: debes pasar este correo por `revisar_borrador` y recibir APROBADO "
                "antes de llamar a `enviar_correo`."
            )

        motivos = revisar_guarda_precios(asunto, cuerpo)
        if motivos:
            detalle = "; ".join(motivos[:5])
            return False, f"BLOQUEADO por guarda de precios: {detalle}."

        asuntos_hoy = []
        if database.DB_PATH.exists():
            try:
                asuntos_hoy = database.list_recent_subjects_today()
            except Exception:
                asuntos_hoy = []
        defectos = revisar_calidad_humana(asunto, cuerpo, es_frio=True, asuntos_recientes=asuntos_hoy)
        if defectos:
            return False, f"BLOQUEADO por calidad humana: {'; '.join(defectos[:5])}."

        lead = database.get_lead_by_email(destinatario) if database.DB_PATH.exists() else None
        if lead:
            etapa = str(lead.get("stage") or "").lower()
            if etapa in ETAPAS_CERRADAS or int(lead.get("bounced") or 0) == 1:
                return False, f"Lead cerrado o rebotado ({etapa}). No se puede enviar."

        if database.DB_PATH.exists() and database.already_emailed_today(destinatario):
            return False, "Ya se encoló o envió un correo hoy a esta dirección."

        if database.DB_PATH.exists() and database.agent_emails_queued_today() >= self.conf["max_emails"]:
            return False, f"Tope diario de correos alcanzado ({self.conf['max_emails']})."

        cuerpo_final = normalizar_cuerpo_correo(cuerpo, es_frio=True)
        if self.dry_run:
            self._emitir(
                f"  [DRY_RUN] ENVIARÍA CORREO -> {destinatario}\n"
                f"            Asunto: {asunto}\n"
                f"            Cuerpo:\n{cuerpo_final}\n"
            )
            self.acciones.append(f"[DRY_RUN] correo simulado a {destinatario} | {asunto}")
            return True, f"[DRY_RUN] Correo validado hacia {destinatario} (no encolado ni enviado)."

        job_id = database.enqueue_email(
            recipient=destinatario,
            subject=asunto,
            body=cuerpo_final,
            nicho=(lead or {}).get("nicho", ""),
        )
        if lead and str(lead.get("stage") or "") == "nuevo_lead" and lead.get("id"):
            database.update_lead_stage(int(lead["id"]), "contactado")
        self._log(
            "enviar_correo",
            argumentos=json.dumps({"destinatario": destinatario, "asunto": asunto}, ensure_ascii=False),
            resultado=f"encolado job {job_id}",
        )
        self.acciones.append(f"correo encolado (job {job_id}) a {destinatario}")
        return True, f"Correo encolado correctamente (job {job_id}) para {destinatario}."

    def _tool_leer_respuestas_recientes(self, args: dict) -> tuple[bool, str]:
        import email as _email_mod  # noqa: PLC0415
        import imaplib as _imaplib  # noqa: PLC0415
        from email.utils import parseaddr as _parseaddr  # noqa: PLC0415

        limite = max(1, min(MAX_RESPUESTAS_RECIENTES, int(args.get("limite") or MAX_RESPUESTAS_RECIENTES)))
        user = (self.cfg.get("SMTP_USER") or "").strip()
        password = (self.cfg.get("SMTP_PASS") or "").strip()
        imap_host = (self.cfg.get("IMAP_HOST") or "").strip() or (
            "imap.gmail.com" if "gmail" in (self.cfg.get("SMTP_HOST") or "").lower() else ""
        )
        if not (user and password and imap_host):
            return True, json.dumps({"respuestas": [], "nota": "IMAP no configurado en .env"}, ensure_ascii=False)

        # Conjunto de destinatarios a los que ya les escribimos en outbox (para detectar hilos)
        enviados: set[str] = set()
        if database.DB_PATH.exists():
            try:
                with database._conn() as conn:
                    rows = conn.execute("SELECT DISTINCT LOWER(TRIM(recipient)) FROM outbox").fetchall()
                    enviados = {str(r[0] or "").strip().lower() for r in rows if r and r[0]}
            except Exception:
                enviados = set()

        respuestas: list[dict[str, str]] = []
        try:
            with _imaplib.IMAP4_SSL(imap_host, 993, timeout=15) as imap:
                imap.login(user, password)
                # En DRY_RUN=true (y en general para no alterar estado), solo lectura + BODY.PEEK[]
                imap.select("INBOX", readonly=True if self.dry_run else False)
                status, data = imap.search(None, "ALL")
                if status != "OK" or not data or not data[0]:
                    return True, json.dumps({"respuestas": [], "modo_peek": self.dry_run}, ensure_ascii=False)
                msg_ids = data[0].split()[-30:]
                fetch_cmd = "(BODY.PEEK[])" if self.dry_run else "(BODY.PEEK[])"
                for msg_num in reversed(msg_ids):
                    if len(respuestas) >= limite:
                        break
                    st, msg_data = imap.fetch(msg_num, fetch_cmd)
                    if st != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                        continue
                    msg = _email_mod.message_from_bytes(msg_data[0][1])
                    _, remitente = _parseaddr(msg.get("From") or "")
                    remitente = remitente.strip().lower()
                    if not remitente or remitente == user.lower():
                        continue
                    lead = database.get_lead_by_email(remitente) if database.DB_PATH.exists() else None
                    asunto = autopilot_dispatcher._decode_mime_header(msg.get("Subject") or "")
                    es_hilo_nuestro = remitente in enviados or asunto.lower().startswith(("re:", "rv:", "fwd:"))
                    if not lead and not es_hilo_nuestro:
                        continue
                    cuerpo_raw = autopilot_dispatcher._extract_text_snippet(msg)
                    if autopilot_dispatcher.es_correo_automatico(asunto, cuerpo_raw, sender_email=remitente):
                        continue
                    respuestas.append({
                        "remitente": remitente,
                        "empresa": (lead or {}).get("company") or "",
                        "asunto": asunto[:120],
                        "fecha": (msg.get("Date") or "")[:40],
                        "cuerpo": limpiar_cuerpo_respuesta(cuerpo_raw, max_chars=MAX_CHARS_RESPUESTA),
                    })
                    if not self.dry_run:
                        msg_id = (msg.get("Message-ID") or "").strip() or f"imap-{msg_num.decode(errors='ignore')}"
                        if database.DB_PATH.exists():
                            database.mark_imap_processed(msg_id)
                        try:
                            imap.store(msg_num, "+FLAGS", "\\Seen")
                        except Exception:
                            pass
        except Exception as err:
            return False, f"Error consultando IMAP: {err}"

        self.acciones.append(f"leyó {len(respuestas)} respuesta(s) reciente(s)" + (" [PEEK]" if self.dry_run else ""))
        return True, json.dumps(
            {"respuestas": respuestas, "modo_peek": self.dry_run, "total": len(respuestas)},
            ensure_ascii=False,
            indent=2,
        )

    def _tool_actualizar_memoria(self, args: dict) -> tuple[bool, str]:
        nuevo_estado = (args.get("nuevo_estado") or "").strip()
        aprendizaje = (args.get("aprendizaje") or "").strip()
        if not nuevo_estado:
            return False, "nuevo_estado no puede ir vacío."

        ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
        contenido_estado = (
            "# Estado de Lui (Última Ejecución)\n\n"
            f"- **Última ejecución:** {ahora}\n"
            f"- **Resumen y pendientes:**\n{nuevo_estado}\n"
        )
        if self.dry_run:
            self._emitir(f"  [DRY_RUN] ACTUALIZARÍA ESTADO_LUI.md:\n{nuevo_estado}")
            if aprendizaje:
                self._emitir(f"  [DRY_RUN] AGREGARÍA A MEMORIA_LUI.md (máx {MAX_LINEAS_MEMORIA_LUI} líneas): - [{ahora}] {aprendizaje}")
            self.acciones.append("[DRY_RUN] memoria/estado simulados")
            return True, "[DRY_RUN] Actualización de estado y memoria simulada (archivos intactos)."

        _escribir_texto_atomico(self.estado_path, contenido_estado)
        if aprendizaje:
            previo = (
                self.memoria_path.read_text(encoding="utf-8").rstrip()
                if self.memoria_path.is_file()
                else "# Memoria de Lui (Aprendizajes Comerciales)\n\n## Historial de aprendizajes"
            )
            nuevo_mem = _podar_memoria_md(f"{previo}\n- [{ahora}] {aprendizaje}\n", MAX_LINEAS_MEMORIA_LUI)
            _escribir_texto_atomico(self.memoria_path, nuevo_mem)

        self._log("actualizar_memoria", resultado="ESTADO_LUI.md y MEMORIA_LUI.md actualizados")
        self.acciones.append("memoria y estado actualizados")
        return True, "ESTADO_LUI.md y MEMORIA_LUI.md actualizados (memoria podada <= 50 líneas)."

    def _cooldown_llamada_min(self) -> int:
        raw = (os.environ.get("LUI_CALL_COOLDOWN_MIN") or self.cfg.get("LUI_CALL_COOLDOWN_MIN") or "60").strip()
        try:
            return max(1, int(raw))
        except ValueError:
            return 60

    def _tool_llamar_emergencia(self, args: dict) -> tuple[bool, str]:
        motivo = (args.get("motivo") or "").strip()[:200]
        if not motivo:
            return False, "Debes indicar un motivo concreto para la llamada de emergencia."

        cooldown_min = self._cooldown_llamada_min()
        ahora = time.time()
        ultima_ts = 0.0
        if database.DB_PATH.exists():
            try:
                raw_ts = (database.get_settings().get("lui_ultima_llamada_sim_ts") or "").strip()
                ultima_ts = float(raw_ts) if raw_ts else 0.0
            except Exception:
                ultima_ts = 0.0

        if ultima_ts > 0.0 and (ahora - ultima_ts) < cooldown_min * 60:
            hace_min = max(0, int((ahora - ultima_ts) // 60))
            aviso = (
                f"COOLDOWN_ACTIVO: ya se realizó una llamada hace {hace_min} min. "
                "Registra el incidente en ESTADO_LUI.md sin reintentar."
            )
            if self.dry_run:
                self._emitir(f"  [DRY_RUN] {aviso}")
            self._log("llamar_emergencia", argumentos=motivo, resultado=aviso, bloqueado="cooldown_sim")
            self.acciones.append(f"llamada SIM bloqueada ({hace_min}/{cooldown_min} min)")
            return False, aviso

        if self.dry_run:
            self._emitir(f"  [DRY_RUN] ACTIVARÍA LLAMADA DE EMERGENCIA POR SIM | Motivo: {motivo}")
            self.acciones.append(f"[DRY_RUN] llamada SIM simulada: {motivo}")
            return True, f"[DRY_RUN] Llamada de emergencia SIM simulada (no se marcó). Motivo: {motivo}"

        import alertas_lui  # noqa: PLC0415

        res = alertas_lui.llamar_emergencia_raymond(motivo)
        self._log("llamar_emergencia", argumentos=motivo, resultado=json.dumps(res, ensure_ascii=False))
        self.acciones.append(f"llamada SIM: {res}")
        if res.get("ok"):
            if database.DB_PATH.exists():
                try:
                    database.update_settings({"lui_ultima_llamada_sim_ts": str(ahora)})
                except Exception:
                    pass
            return True, f"Llamada de emergencia activada hacia {res.get('numero')}."
        return False, f"No se pudo activar la llamada SIM: {res.get('motivo') or res.get('stderr') or 'error'}."

    def _tool_delegar_a_claude(self, args: dict) -> tuple[bool, str]:
        import subprocess as _sub  # noqa: PLC0415

        cliente_raw = (args.get("cliente") or "").strip()
        instruccion = (args.get("instruccion") or "").strip()
        tipo_trabajo = (args.get("tipo_trabajo") or "general").strip()[:60]
        if not cliente_raw or not instruccion:
            return False, "Faltan `cliente` o `instruccion` para delegar a Claude Code."

        # Reglas de seguridad obligatorias en código: prohibido tocar main o el motor de Lui
        texto_check = f"{cliente_raw} {instruccion} {tipo_trabajo}"
        texto_bajo = texto_check.lower()
        for protegido in ARCHIVOS_PROTEGIDOS_LUI:
            basename = protegido.rsplit("/", 1)[-1]
            if protegido in texto_bajo or basename in texto_bajo:
                aviso = f"BLOQUEADO: prohibido modificar archivos del motor de Lui ({protegido})."
                self._log("delegar_a_claude", argumentos=instruccion[:400], resultado=aviso, bloqueado="motor_lui")
                return False, aviso
        if _RE_BLOQUEO_MAIN.search(texto_check):
            aviso = "BLOQUEADO: prohibido ejecutar cambios sobre la rama `main`."
            self._log("delegar_a_claude", argumentos=instruccion[:400], resultado=aviso, bloqueado="rama_main")
            return False, aviso

        slug = re.sub(r"[^a-z0-9]+", "-", _plano(cliente_raw)).strip("-")[:40] or "cliente"
        fecha_tag = datetime.now().strftime("%Y%m%d")
        rama_trabajo = f"trabajo/{slug}-{fecha_tag}"
        carpeta_cliente = f"clientes/{slug}"

        brief = (
            f"TRABAJO DELEGADO POR LUI PARA CLIENTE: {cliente_raw}\n"
            f"TIPO DE TRABAJO: {tipo_trabajo}\n"
            f"AISLAMIENTO OBLIGATORIO:\n"
            f"- Crea/usa la rama Git `{rama_trabajo}` (NUNCA operes sobre `main`).\n"
            f"- Guarda entregables exclusivamente dentro de `{carpeta_cliente}/`.\n"
            f"- PROHIBIDO modificar {', '.join(ARCHIVOS_PROTEGIDOS_LUI)}.\n\n"
            f"INSTRUCCIÓN:\n{instruccion}"
        )

        # Comando exacto para Mac CLI o puente HTTP desde S5
        en_s5 = False
        try:
            import presencia_mac  # noqa: PLC0415

            en_s5 = bool(presencia_mac.corriendo_en_s5())
        except Exception:
            en_s5 = False

        cmd_cli = ["claude", "-p", brief]
        puente_url = (self.cfg.get("PUENTE_MAC_URL") or os.environ.get("PUENTE_MAC_URL") or "http://192.168.1.44:8799").rstrip("/")

        if self.dry_run:
            destino_str = f"POST {puente_url}/delegar_claude" if en_s5 else f"claude -p <brief> (cwd={PROJECT_ROOT})"
            self._emitir(
                f"  [DRY_RUN] DELEGARÍA A CLAUDE CODE ({destino_str})\n"
                f"            Rama/Ruta: {rama_trabajo} | {carpeta_cliente}/\n"
                f"            Brief:\n{brief}\n"
            )
            self.acciones.append(f"[DRY_RUN] delegar_a_claude -> {slug} ({rama_trabajo})")
            return True, (
                f"[DRY_RUN] Delegación validada para `{cliente_raw}` en `{rama_trabajo}` / `{carpeta_cliente}/` "
                "(no se ejecutó Claude Code ni se escribió en SQLite)."
            )

        estado_final = "error"
        resumen_final = ""
        if en_s5:
            try:
                token_puente = (
                    os.environ.get("PUENTE_MAC_TOKEN")
                    or self.cfg.get("PUENTE_MAC_TOKEN")
                    or os.environ.get("PANEL_PIN")
                    or self.cfg.get("PANEL_PIN")
                    or ""
                ).strip()
                payload = json.dumps({
                    "cliente": cliente_raw,
                    "instruccion": instruccion,
                    "tipo_trabajo": tipo_trabajo,
                    "dry_run": self.dry_run,
                }, ensure_ascii=False).encode("utf-8")
                hdrs = {"Content-Type": "application/json; charset=utf-8"}
                if token_puente:
                    hdrs["Authorization"] = f"Bearer {token_puente}"
                req = urllib.request.Request(
                    f"{puente_url}/delegar_claude",
                    data=payload,
                    method="POST",
                    headers=hdrs,
                )
                with urllib.request.urlopen(req, timeout=20) as resp:
                    estado_final = "enviado_puente" if resp.status == 200 else f"puente_http_{resp.status}"
                    resumen_final = resp.read().decode("utf-8", errors="ignore")[:500]
            except Exception as err:
                estado_final = "error_puente"
                resumen_final = str(err)[:400]
        else:
            try:
                proc = _sub.run(
                    cmd_cli,
                    cwd=str(PROJECT_ROOT),
                    capture_output=True,
                    text=True,
                    timeout=180,
                    check=False,
                )
                estado_final = "ejecutado" if proc.returncode == 0 else f"error_cli_{proc.returncode}"
                resumen_final = (proc.stdout or proc.stderr or "").strip()[:600]
            except Exception as err:
                estado_final = "error_cli"
                resumen_final = str(err)[:400]

        reg_id = 0
        if database.DB_PATH.exists():
            reg_id = database.registrar_delegacion_claude(
                cliente=cliente_raw,
                tipo_trabajo=tipo_trabajo,
                rama_o_ruta=f"{rama_trabajo} | {carpeta_cliente}/",
                estado=estado_final,
                resumen=resumen_final or brief[:300],
            )
        self._log("delegar_a_claude", argumentos=f"{cliente_raw}:{tipo_trabajo}", resultado=f"id={reg_id} estado={estado_final}")
        self.acciones.append(f"delegar_a_claude #{reg_id} ({estado_final})")
        ok_final = estado_final in ("ejecutado", "enviado_puente")
        return ok_final, f"Delegación #{reg_id} ({estado_final}) en `{rama_trabajo}` / `{carpeta_cliente}/`: {resumen_final[:240]}"

    def _tool_actualizar_lead(self, args: dict) -> tuple[bool, str]:
        try:
            lead_id = int(args.get("lead_id") or 0)
        except (TypeError, ValueError):
            return False, "lead_id debe ser un entero válido."
        if lead_id <= 0:
            return False, "lead_id inválido."

        estado = str(args.get("estado") or "").strip().lower()
        proxima_accion = str(args.get("proxima_accion") or "").strip()[:200]
        nota = str(args.get("nota") or "").strip()[:400]

        if estado not in ESTADOS_LEAD_LUI:
            return False, (
                f"Estado '{estado}' no permitido. Usa uno de: "
                + ", ".join(sorted(ESTADOS_LEAD_LUI))
            )

        dias_posponer = 0
        if estado == "posponer":
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", proxima_accion):
                return False, "Para estado 'posponer' debes indicar una fecha YYYY-MM-DD válida en proxima_accion."
            try:
                fecha_obj = datetime.strptime(proxima_accion, "%Y-%m-%d").date()
            except ValueError:
                return False, "Fecha YYYY-MM-DD inválida en proxima_accion."
            dias_posponer = max(1, min(30, (fecha_obj - datetime.now().date()).days or 1))

        lead = database.get_lead_by_id(lead_id) if database.DB_PATH.exists() else None
        if not lead:
            return False, f"No existe el lead con id={lead_id} en SQLite."

        if self.dry_run:
            self._emitir(
                f"  [DRY_RUN] ACTUALIZARÍA LEAD #{lead_id} ({lead.get('email')}) -> "
                f"estado={estado} | proxima_accion={proxima_accion} | nota={nota}"
            )
            self.acciones.append(f"[DRY_RUN] actualizar_lead #{lead_id} -> {estado}")
            return True, f"[DRY_RUN] Lead #{lead_id} validado para pasar a '{estado}' (sin escribir en SQLite)."

        nota_prev = (lead.get("notes") or "").strip()
        etiqueta = f"[{estado}] {nota}" + (f" (próxima: {proxima_accion})" if proxima_accion else "")
        nota_nueva = f"{nota_prev} | {etiqueta}".strip(" |")[:2000]
        email_lead = str(lead.get("email") or "").strip()

        if estado == "rebotado":
            database.mark_lead_bounced(email_lead, nota or "marcado por Lui")
            database.cancel_pending_outbox_for_recipient(email_lead)
            database.cancel_followups_for_lead(lead_id)
        elif estado == "no_interesado":
            database.update_lead_stage(lead_id, "no_interesado", notes=nota_nueva)
            database.cancel_pending_outbox_for_recipient(email_lead)
            database.cancel_followups_for_lead(lead_id)
        elif estado == "posponer":
            database.update_lead_stage(lead_id, str(lead.get("stage") or "contactado"), notes=nota_nueva)
            database.schedule_followup(lead_id, dias_posponer, nota or f"Posponer hasta {proxima_accion}")
        else:
            etapa_db = "calificado" if estado == "interesado" else "conversando"
            database.update_lead_stage(lead_id, etapa_db, notes=nota_nueva)

        self._log("actualizar_lead", argumentos=f"id={lead_id} estado={estado}", resultado=etiqueta[:240])
        self.acciones.append(f"lead #{lead_id} -> {estado}")
        return True, f"Lead #{lead_id} ({email_lead}) actualizado a '{estado}'."

    def _tool_consultar_pulso_agencia(self) -> tuple[bool, str]:
        """Solo lectura (0 tokens API): resumen compacto de máximo 6 líneas del pulso de El Socio."""
        if not database.DB_PATH.exists():
            return True, "Pulso agencia: BD SQLite aún no inicializada."

        hoy = datetime.now().strftime("%Y-%m-%d")
        with database._conn() as conn:
            leads_hoy = int(conn.execute(
                "SELECT COUNT(*) FROM leads WHERE created_at LIKE ?", (f"{hoy}%",)
            ).fetchone()[0])
            reels_rows = conn.execute(
                "SELECT estado, COUNT(*) FROM content_queue WHERE tipo='video' AND created_at LIKE ? GROUP BY estado",
                (f"{hoy}%",),
            ).fetchall()
            gasto_sales = float(conn.execute(
                "SELECT COALESCE(SUM(costo_usd),0) FROM agent_log "
                "WHERE fecha LIKE ? AND NOT (herramienta LIKE 'content_brain%' OR herramienta LIKE 'reels:%')",
                (f"{hoy}%",),
            ).fetchone()[0])
            gasto_reels = float(conn.execute(
                "SELECT COALESCE(SUM(costo_usd),0) FROM agent_log "
                "WHERE fecha LIKE ? AND (herramienta LIKE 'content_brain%' OR herramienta LIKE 'reels:%')",
                (f"{hoy}%",),
            ).fetchone()[0])

        reels_txt = ", ".join(f"{r[0]}={r[1]}" for r in reels_rows) if reels_rows else "0 creados"
        correos_env = database.count_sent_emails_today()
        correos_pend = database.count_pending_email_jobs()
        cupo_correos = int(self.conf["max_emails"])
        gasto_total = gasto_sales + gasto_reels
        tope_usd = float(self.conf["max_usd"])

        ajustes = database.get_settings()
        salud_s5 = "sin datos"
        try:
            s5 = json.loads(ajustes.get("salud_s5_json") or "{}")
            if isinstance(s5, dict) and s5:
                salud_s5 = f"bat {s5.get('bateria_pct','?')}% · visto {str(s5.get('ts','?'))[:16]}"
        except Exception:
            pass
        fallos_txt = "0"
        try:
            fl = json.loads(ajustes.get("lui_fallos_consecutivos") or "{}")
            activos = [f"{k}={v}" for k, v in fl.items() if int(v) > 0]
            if activos:
                fallos_txt = ", ".join(activos[:3])
        except Exception:
            pass

        lineas = [
            f"1) Leads nuevos hoy: {leads_hoy}",
            f"2) Reels del día (meta 2): {reels_txt}",
            f"3) Correos hoy: {correos_env} enviados, {correos_pend} en cola (cupo {cupo_correos})",
            f"4) Gasto USD hoy: ${gasto_total:.4f}/${tope_usd:.2f} (sales_agent=${gasto_sales:.4f} | reels=${gasto_reels:.4f})",
            f"5) Salud S5: {salud_s5} | Fallos consecutivos: {fallos_txt}",
        ]
        self.acciones.append("consultó pulso de agencia (0 tokens)")
        return True, "\n".join(lineas[:6])

    def ejecutar_herramienta(self, nombre: str, args: dict) -> tuple[bool, str]:
        try:
            if nombre == "leer_estado_y_memoria":
                return self._tool_leer_estado_y_memoria()
            if nombre == "obtener_leads_pendientes":
                return self._tool_obtener_leads_pendientes(args)
            if nombre == "leer_respuestas_recientes":
                return self._tool_leer_respuestas_recientes(args)
            if nombre == "revisar_borrador":
                return self._tool_revisar_borrador(args)
            if nombre == "enviar_correo":
                return self._tool_enviar_correo(args)
            if nombre == "actualizar_memoria":
                return self._tool_actualizar_memoria(args)
            if nombre == "llamar_emergencia":
                return self._tool_llamar_emergencia(args)
            if nombre == "delegar_a_claude":
                return self._tool_delegar_a_claude(args)
            if nombre == "actualizar_lead":
                return self._tool_actualizar_lead(args)
            if nombre == "consultar_pulso_agencia":
                return self._tool_consultar_pulso_agencia()
        except Exception as err:
            return False, f"Error ejecutando {nombre}: {err}"
        return False, f"Herramienta desconocida: '{nombre}'."

    # --- bucle principal ------------------------------------------------

    def correr_ciclo(self, instruccion_extra: str = "") -> dict:
        import llm_router  # noqa: PLC0415

        if not self.conf["tiene_api_key"]:
            return {
                "ok": False,
                "motivo": "Falta ANTHROPIC_API_KEY en .env.",
                "dry_run": self.dry_run,
                "iteraciones": 0,
                "costo_usd": 0.0,
                "acciones": [],
            }
        if self._gasto_hoy_usd() >= self.conf["max_usd"]:
            return {
                "ok": False,
                "motivo": f"Tope diario de gasto alcanzado ({self._gasto_hoy_usd():.4f}/{self.conf['max_usd']:.2f} USD).",
                "dry_run": self.dry_run,
                "iteraciones": 0,
                "costo_usd": 0.0,
                "acciones": [],
            }

        system_prompt = construir_system_prompt_lui()
        prompt_inicio = (
            f"Inicio de ciclo autónomo ({datetime.now().strftime('%Y-%m-%d %H:%M')}). "
            f"Modo: {'DRY_RUN (simulación segura: razona real, no envía correos ni llama SIM)' if self.dry_run else 'PRODUCCIÓN'}.\n"
            "Sigue tu protocolo: lee tu estado y memoria, consulta leads pendientes, decide "
            "cuál es la acción de mayor impacto hoy (o ninguna si no vale la pena), revisa "
            "cualquier borrador antes de enviarlo y cierra actualizando tu memoria."
        )
        if instruccion_extra.strip():
            prompt_inicio += f"\nInstrucción adicional del dueño: {instruccion_extra.strip()}"

        mensajes: list[dict] = [{"role": "user", "content": prompt_inicio}]
        razon_fin = "max_iteraciones"
        cache_creacion_total = 0
        cache_lectura_total = 0

        if self.dry_run:
            self._emitir("=== LUI CEREBRO V3 [DRY_RUN=true · RouterLLM + Prompt Caching] ===")

        while self.iteracion < self.max_iteraciones:
            self.iteracion += 1
            try:
                respuesta = self.router.completar(
                    nivel=llm_router.NIVEL_ESTANDAR,
                    tipo_tarea="bucle_tool_use",
                    modulo="sales_agent",
                    system=[{"type": "text", "text": system_prompt,
                             "cache_control": {"type": "ephemeral"}}],
                    tools=HERRAMIENTAS_LUI,
                    messages=mensajes,
                    max_tokens=3072,
                    output_config={"effort": "medium"},
                    activar_cache=True,
                )
            except (ErrorAPI, llm_router.ErrorRouterLLM) as err:
                self._log("error_api", resultado=str(err)[:500])
                return {
                    "ok": False,
                    "motivo": f"API: {err}",
                    "dry_run": self.dry_run,
                    "iteraciones": self.iteracion,
                    "costo_usd": round(self.costo_corrida, 6),
                    "acciones": self.acciones,
                    "traza": self.traza,
                }

            uso = respuesta.get("usage", {}) or {}
            meta_r = respuesta.get("_router") or {}
            modelo_efectivo = str(meta_r.get("modelo") or self.modelo)
            costo = float(meta_r.get("costo_usd") or calcular_costo_usd(modelo_efectivo, uso))
            self.costo_corrida += costo
            cache_creacion_total += int(uso.get("cache_creation_input_tokens") or 0)
            cache_lectura_total += int(uso.get("cache_read_input_tokens") or 0)
            self._log(
                "llamada_api",
                resultado=f"stop={respuesta.get('stop_reason')}",
                uso=uso,
                costo_usd=costo,
                modelo=modelo_efectivo,
                nivel_router=str(meta_r.get("nivel") or ""),
            )

            contenido = respuesta.get("content", []) or []
            mensajes.append({"role": "assistant", "content": contenido})

            textos = [b.get("text", "").strip() for b in contenido if b.get("type") == "text" and b.get("text")]
            if textos and self.dry_run:
                self._emitir(f"\n[Iteración {self.iteracion}/{self.max_iteraciones} · Razonamiento]\n" + "\n".join(textos))

            usos_de_tool = [b for b in contenido if b.get("type") == "tool_use"]
            self.traza.append({
                "iteracion": self.iteracion,
                "razonamiento": "\n".join(textos),
                "tools": [b.get("name") for b in usos_de_tool],
            })

            if respuesta.get("stop_reason") == "refusal" or not usos_de_tool:
                razon_fin = respuesta.get("stop_reason") or "fin"
                break

            resultados = []
            for bloque in usos_de_tool:
                nombre_tool = bloque.get("name", "")
                args_tool = bloque.get("input") or {}
                if self.dry_run:
                    self._emitir(f"  -> Tool: {nombre_tool}({json.dumps(args_tool, ensure_ascii=False)[:240]})")
                ok, salida = self.ejecutar_herramienta(nombre_tool, args_tool)
                resultados.append({
                    "type": "tool_result",
                    "tool_use_id": bloque.get("id"),
                    "content": salida,
                    **({"is_error": True} if not ok else {}),
                })
            mensajes.append({"role": "user", "content": resultados})

            if self._gasto_hoy_usd() >= self.conf["max_usd"]:
                razon_fin = "tope_gasto"
                break
        else:
            razon_fin = "max_iteraciones"

        return {
            "ok": True,
            "motivo": razon_fin,
            "modelo": self.modelo,
            "dry_run": self.dry_run,
            "iteraciones": self.iteracion,
            "costo_usd": round(self.costo_corrida, 6),
            "cache_creation_input_tokens": cache_creacion_total,
            "cache_read_input_tokens": cache_lectura_total,
            "acciones": self.acciones,
            "traza": self.traza,
        }


# ------------------------------------------------------------------ CLI

def main() -> None:
    parser = argparse.ArgumentParser(description="Agente de ventas de El Socio (tool use, solo stdlib).")
    parser.add_argument("--autonomo", action="store_true",
                        help="Ejecuta el cerebro autónomo de Lui v2 (Tool Use nativo, máx 7 iteraciones).")
    parser.add_argument("--instruccion", default="",
                        help="Instrucción opcional adicional para el ciclo autónomo (--autonomo).")
    parser.add_argument("--lead-email", default="", help="Correo del lead (modo por lead).")
    parser.add_argument("--mensaje", default="", help="Mensaje que escribió el lead (vacío = correo en frío).")
    parser.add_argument("--nicho", default="", help="Nicho, si se conoce.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Modo simulación segura (también se activa con DRY_RUN=true en el entorno).")
    parser.add_argument("--con-api", action="store_true",
                        help="Solo junto a --lead-email --dry-run: prueba contra la API real respetando topes.")
    args = parser.parse_args()

    cfg = cargar_config()
    dry_run_activo = es_dry_run_activo(args.dry_run)

    if args.autonomo:
        if not dry_run_activo and not database.DB_PATH.exists():
            database.init_db()
        cerebro = CerebroAutonomoLui(cfg, dry_run=dry_run_activo)
        resultado = cerebro.correr_ciclo(instruccion_extra=args.instruccion)
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
        return

    if not args.lead_email:
        parser.error("Debes pasar --lead-email o --autonomo.")

    # Con --dry-run --con-api hace falta la BD para poder leer los topes del día.
    if not dry_run_activo or args.con_api:
        database.init_db()

    agente = AgenteVentas(cfg, dry_run=dry_run_activo, con_api=args.con_api)
    resultado = agente.correr(lead_email=args.lead_email, mensaje_lead=args.mensaje, nicho=args.nicho)
    resultado["modelo"] = agente.modelo
    resultado["dry_run"] = dry_run_activo
    resultado["con_api"] = agente.con_api
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
