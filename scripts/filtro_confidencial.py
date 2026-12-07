#!/usr/bin/env python3
"""Blindaje de confidencialidad (0 tokens) para guiones, subtítulos y captions de El Socio.

Escanea cualquier texto o estructura JSON ANTES de sintetizar voz o renderizar:
  1. Bloquea cualquier término/frase en `data/CONFIDENCIAL.txt` + vetos base inquebrantables
     (incluyendo el nombre interno del agente orquestador, que JAMÁS sale hacia afuera).
  2. Detecta y bloquea nombres propios no autorizados (personas, clientes, marcas privadas)
     fuera de una lista blanca estricta de nombres públicos/técnicos permitidos.

Cero API, cero tokens, 100% Python stdlib.

Uso CLI:
    python3 scripts/filtro_confidencial.py --texto "Me llamaron a medianoche..."
    python3 scripts/filtro_confidencial.py --json ruta/episodio.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIDENCIAL_PATH = PROJECT_ROOT / "data" / "CONFIDENCIAL.txt"

# Regla inquebrantable de identidad: el nombre interno del agente nunca sale hacia afuera,
# incluso si `data/CONFIDENCIAL.txt` no existiera en disco.
VETOS_BASE = ("lui",)

# Lista blanca de nombres propios públicos, plataformas, idiomas y términos técnicos permitidos.
NOMBRES_PROPIOS_AUTORIZADOS = frozenset({
    # Marca propia
    "el socio", "socio", "tu socio",
    # Plataformas y herramientas públicas
    "amazon", "amazon kdp", "kdp", "kindle", "audible", "instagram", "facebook",
    "meta", "whatsapp", "youtube", "tiktok", "linkedin", "google", "spotify",
    "chatgpt", "zerogpt", "gptzero", "remotion", "capcut", "excel", "word",
    "shopify", "stripe", "notion", "canva", "figma", "blender", "python",
    "reels", "reel", "stories", "shorts", "iphone", "android", "mac", "windows",
    # Idiomas y regiones generales (no clientes privados)
    "español", "espanol", "inglés", "ingles", "francés", "frances",
    "portugués", "portugues", "alemán", "aleman", "italiano",
    "latinoamérica", "latinoamerica", "europa", "colombia", "españa", "espana",
    "méxico", "mexico", "argentina", "chile", "perú", "peru", "brasil",
    "estados unidos", "medellín", "medellin", "bogotá", "bogota", "madrid",
    # Abreviaturas editoriales comunes en Title Case
    "máx", "max", "mín", "min", "cap", "ep", "vol", "nro", "núm", "num",
    "lunes", "martes", "miércoles", "miercoles", "jueves", "viernes", "sábado", "sabado", "domingo",
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "octubre", "noviembre", "diciembre",
})

# Palabras funcionales en español que pueden aparecer capitalizadas al inicio de frase
# junto a un nombre propio real (ej. "Cuando Carlos llamó...") sin ser parte del nombre.
_INICIO_COMUN = frozenset({
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "al",
    "en", "con", "sin", "por", "para", "sobre", "entre", "desde", "hasta",
    "me", "te", "se", "nos", "le", "les", "lo", "mi", "tu", "su", "mis", "tus", "sus",
    "si", "sí", "no", "ni", "y", "o", "pero", "porque", "cuando", "donde", "como", "cómo",
    "qué", "que", "quien", "quién", "este", "esta", "esto", "ese", "esa", "eso",
    "aquí", "aqui", "ahí", "ahi", "allá", "alla", "hoy", "ayer", "mañana", "manana",
    "primero", "luego", "después", "despues", "mientras", "nunca", "siempre", "todo", "toda",
    "todos", "todas", "cada", "otro", "otra", "otros", "otras", "más", "mas", "menos",
    "solo", "sólo", "cuatro", "tres", "dos", "uno", "cero", "cien",
    "bueno", "mira", "escucha", "imagina", "piensa", "habla", "escríbenos", "escribenos",
    "cuéntanos", "cuentanos", "responde", "envía", "envia", "manda", "pide",
})

_RE_SEPARADOR_ORACION = re.compile(r"(?:[.!?¡¿\n;:|·—]+|\s-\s)")
_RE_TOKEN = re.compile(r"[A-Za-zÁÉÍÓÚÑÜáéíóúñü0-9]+(?:'[A-Za-z]+)?")
_RE_TITLE_CASE = re.compile(r"^[A-ZÁÉÍÓÚÑÜ][a-záéíóúñü]{1,}$")


class ErrorConfidencialidad(Exception):
    """Se lanzó un veto de confidencialidad: el flujo DEBE abortar antes de renderizar."""

    def __init__(self, hallazgos: list[str]) -> None:
        self.hallazgos = hallazgos
        super().__init__("CONFIDENCIALIDAD BLOQUEADA: " + " | ".join(hallazgos[:6]))


def normalizar(texto: str) -> str:
    """Minúsculas sin tildes ni espacios duplicados para comparación robusta."""
    nfd = unicodedata.normalize("NFD", str(texto or "").lower())
    sin_tildes = "".join(c for c in nfd if unicodedata.category(c) != "Mn")
    return " ".join(sin_tildes.split())


def cargar_terminos_vetados(ruta: Path | None = None) -> list[str]:
    """Carga términos de `data/CONFIDENCIAL.txt` + `VETOS_BASE` (sin duplicados)."""
    archivo = CONFIDENCIAL_PATH if ruta is None else Path(ruta)
    terminos: list[str] = list(VETOS_BASE)
    vistos = {normalizar(t) for t in terminos}

    if archivo.is_file():
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            limpia = linea.strip()
            if not limpia or limpia.startswith("#"):
                continue
            norm = normalizar(limpia)
            if norm and norm not in vistos:
                vistos.add(norm)
                terminos.append(limpia)
    return terminos


def _buscar_vetos(texto: str, terminos: list[str]) -> list[str]:
    """Busca coincidencias de palabra/frase completa normalizada (evita falsos positivos)."""
    norm_texto = normalizar(texto)
    if not norm_texto:
        return []
    hallazgos: list[str] = []
    for original in terminos:
        norm_term = normalizar(original)
        if not norm_term:
            continue
        patron = re.compile(rf"(?<![a-z0-9]){re.escape(norm_term)}(?![a-z0-9])")
        if patron.search(norm_texto):
            hallazgos.append(f"término vetado detectado: '{original}'")
    return hallazgos


def _detectar_nombres_propios(
    texto: str,
    autorizados: frozenset[str] | set[str],
) -> list[str]:
    """Detecta nombres propios no autorizados en medio de oración o pares capitalizados."""
    hallazgos: list[str] = []
    vistos: set[str] = set()
    permitidos_norm = {normalizar(x) for x in autorizados}

    for segmento in _RE_SEPARADOR_ORACION.split(str(texto or "")):
        segmento = segmento.strip()
        if not segmento:
            continue
        tokens = _RE_TOKEN.findall(segmento)
        if not tokens:
            continue

        # 1) Secuencias de 2+ palabras en Title Case (ej. "Carlos Pérez", "Editorial Planeta"),
        #    incluso al principio de oración, salvo si arrancan en palabra funcional común
        #    seguida de palabra permitida (ej. "El Socio") o toda la frase está autorizada.
        i = 0
        while i < len(tokens):
            if _RE_TITLE_CASE.match(tokens[i]):
                j = i + 1
                while j < len(tokens) and _RE_TITLE_CASE.match(tokens[j]):
                    j += 1
                bloque = tokens[i:j]
                if len(bloque) >= 2:
                    frase = " ".join(bloque)
                    frase_norm = normalizar(frase)
                    # Ignorar si la frase entera está autorizada (ej. "El Socio", "Amazon KDP")
                    if frase_norm in permitidos_norm:
                        i = j
                        continue
                    # Si empieza en posición 0 con palabra funcional ("En Amazon", "Con El Socio"),
                    # evaluamos la cola sin esa palabra funcional.
                    cola = bloque[1:] if (i == 0 and normalizar(bloque[0]) in _INICIO_COMUN) else bloque
                    cola_norm = normalizar(" ".join(cola))
                    if cola and cola_norm not in permitidos_norm and not all(
                        normalizar(w) in permitidos_norm for w in cola
                    ):
                        clave = f"np:{cola_norm}"
                        if clave not in vistos:
                            vistos.add(clave)
                            hallazgos.append(f"nombre propio no autorizado: '{' '.join(cola)}'")
                    i = j
                    continue
            i += 1

        # 2) Palabra suelta en Title Case en medio de la oración (posición >= 1).
        for idx in range(1, len(tokens)):
            tok = tokens[idx]
            if not _RE_TITLE_CASE.match(tok):
                continue
            tok_norm = normalizar(tok)
            if tok_norm in permitidos_norm:
                continue
            # Si forma parte de un par ya autorizado (ej. "El Socio" o "Amazon KDP"), saltar.
            prev_par = normalizar(f"{tokens[idx - 1]} {tok}")
            next_par = normalizar(f"{tok} {tokens[idx + 1]}") if idx + 1 < len(tokens) else ""
            if prev_par in permitidos_norm or next_par in permitidos_norm:
                continue
            # Ignorar siglas/etiquetas cortas de 2 letras si ya están en permitidos o todo mayúsculas
            # (_RE_TITLE_CASE ya excluye TODO MAYÚSCULAS).
            clave = f"np:{tok_norm}"
            if clave not in vistos:
                vistos.add(clave)
                hallazgos.append(f"nombre propio no autorizado: '{tok}'")

    return hallazgos


def _extraer_cadenas(obj: Any) -> list[str]:
    """Extrae recursivamente todos los valores de texto de un dict/list/str."""
    if obj is None:
        return []
    if isinstance(obj, str):
        return [obj] if obj.strip() else []
    if isinstance(obj, dict):
        salida: list[str] = []
        # Claves puramente técnicas/rutas que no son texto visible ni hablado
        claves_tecnicas = {
            "archivo", "cover_url", "ruta", "path", "color_fondo", "caso_id",
            "formato", "nicho", "escenario", "id", "audio_src", "logo_src",
            "accent", "bg", "color",
        }
        for k, v in obj.items():
            if str(k).strip().lower() in claves_tecnicas:
                continue
            salida.extend(_extraer_cadenas(v))
        return salida
    if isinstance(obj, (list, tuple, set)):
        salida = []
        for item in obj:
            salida.extend(_extraer_cadenas(item))
        return salida
    return []


def escanear_textos(
    *textos: str,
    ruta_confidencial: Path | None = None,
    nombres_autorizados: set[str] | frozenset[str] | None = None,
    revisar_nombres_propios: bool = True,
) -> dict[str, Any]:
    """Escanea textos con 0 tokens y devuelve `{'ok': bool, 'hallazgos': [...]}`."""
    terminos = cargar_terminos_vetados(ruta_confidencial)
    autorizados = (
        NOMBRES_PROPIOS_AUTORIZADOS
        if nombres_autorizados is None
        else (NOMBRES_PROPIOS_AUTORIZADOS | frozenset(nombres_autorizados))
    )
    hallazgos: list[str] = []
    vistos: set[str] = set()

    for t in textos:
        if not t or not str(t).strip():
            continue
        encontrados = _buscar_vetos(str(t), terminos)
        if revisar_nombres_propios:
            encontrados.extend(_detectar_nombres_propios(str(t), autorizados))
        for h in encontrados:
            if h not in vistos:
                vistos.add(h)
                hallazgos.append(h)

    return {
        "ok": len(hallazgos) == 0,
        "hallazgos": hallazgos,
        "terminos_cargados": len(terminos),
    }


def validar_o_abortar(
    payload: Any,
    *,
    ruta_confidencial: Path | None = None,
    nombres_autorizados: set[str] | frozenset[str] | None = None,
    revisar_nombres_propios: bool = True,
) -> dict[str, Any]:
    """Valida str/dict/list y lanza `ErrorConfidencialidad` si hay cualquier fuga."""
    cadenas = _extraer_cadenas(payload)
    res = escanear_textos(
        *cadenas,
        ruta_confidencial=ruta_confidencial,
        nombres_autorizados=nombres_autorizados,
        revisar_nombres_propios=revisar_nombres_propios,
    )
    if not res["ok"]:
        raise ErrorConfidencialidad(res["hallazgos"])
    return res


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Filtro de confidencialidad (0 tokens) de El Socio.")
    ap.add_argument("--texto", action="append", default=[], help="Texto a escanear (repetible).")
    ap.add_argument("--json", dest="archivo_json", default="", help="Archivo JSON (guión/props) a escanear.")
    ap.add_argument("--confidencial", default="", help="Ruta alternativa a CONFIDENCIAL.txt.")
    args = ap.parse_args(argv)

    ruta_conf = Path(args.confidencial) if args.confidencial else None
    entradas: list[Any] = list(args.texto or [])
    if args.archivo_json:
        entradas.append(json.loads(Path(args.archivo_json).read_text(encoding="utf-8")))
    if not entradas:
        ap.print_help()
        return 1

    try:
        res = validar_o_abortar(entradas, ruta_confidencial=ruta_conf)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except ErrorConfidencialidad as exc:
        print(json.dumps({"ok": False, "hallazgos": exc.hallazgos}, ensure_ascii=False, indent=2),
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
