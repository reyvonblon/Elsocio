#!/usr/bin/env python3
"""Minero de casos aprobados por LISTA BLANCA estricta (0 tokens).

Reglas inquebrantables de seguridad y privacidad:
  1. NUNCA abre PDFs, imágenes, Excel, Word, binarios ni archivos de código fuente.
  2. Al escanear `~/Desktop/Proyectos_IA`, SOLO inspecciona el archivo exacto `ESTADO.md`
     en el primer nivel de cada subcarpeta de proyecto.
  3. Un proyecto de disco SOLO se incorpora si su `ESTADO.md` contiene AMBAS marcas:
       - `base aprobada` (insensible a mayúsculas/tildes)
       - la bandera explícita `publicable: si` (o `publicable: sí`)
  4. También lee los casos semilla 100% anonimizados de `data/CASOS_APROBADOS.md`.
  5. Cada caso extraído pasa obligatoriamente por `filtro_confidencial.py` (0 tokens):
     si algún resumen filtra un término vetado o nombre propio no autorizado, queda bloqueado.

Uso CLI:
    python3 scripts/minar_casos.py --json
    python3 scripts/minar_casos.py --raiz /ruta/proyectos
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
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import filtro_confidencial  # noqa: E402

RAIZ_PROYECTOS_DEFECTO = Path.home() / "Desktop" / "Proyectos_IA"
CASOS_APROBADOS_PATH = PROJECT_ROOT / "data" / "CASOS_APROBADOS.md"

# ÚNICO nombre de archivo que el escáner tiene permiso de abrir en carpetas de proyectos.
ARCHIVO_PERMITIDO = "ESTADO.md"

# Carpetas que nunca se escanean como proyectos externos.
CARPETAS_IGNORADAS = frozenset({
    "El Socio", "_plantillas", "Contexto", "node_modules", ".git", "__pycache__",
})

_RE_PUBLICABLE_SI = re.compile(r"^\s*(?:[-*]\s*)?publicable\s*:\s*s[ií]\s*$", re.IGNORECASE | re.MULTILINE)
_RE_BASE_APROBADA = re.compile(r"base\s+aprobada", re.IGNORECASE)
_RE_CAMPO_MD = re.compile(r"^\s*-\s*\*\*([a-zA-Z0-9_]+)\s*:\*\*\s*(.+)$")


def _slug(texto: str) -> str:
    nfd = unicodedata.normalize("NFD", str(texto or "").lower())
    limpio = "".join(c for c in nfd if unicodedata.category(c) != "Mn")
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", limpio)).strip("-")


def _sin_tildes_lower(texto: str) -> str:
    nfd = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


def es_estado_publicable(contenido_md: str) -> bool:
    """Devuelve True solo si el texto contiene `base aprobada` Y `publicable: si`."""
    if not contenido_md:
        return False
    norm = _sin_tildes_lower(contenido_md)
    tiene_base = bool(_RE_BASE_APROBADA.search(norm))
    tiene_flag = bool(_RE_PUBLICABLE_SI.search(norm))
    return tiene_base and tiene_flag


def cargar_casos_aprobados(ruta: Path | None = None) -> list[dict[str, str]]:
    """Parsea `data/CASOS_APROBADOS.md` en registros estructurados."""
    archivo = CASOS_APROBADOS_PATH if ruta is None else Path(ruta)
    if not archivo.is_file():
        return []

    casos: list[dict[str, str]] = []
    actual: dict[str, str] | None = None

    for linea in archivo.read_text(encoding="utf-8").splitlines():
        s = linea.strip()
        m_head = re.match(r"^##\s+\d+\.\s+([a-z0-9-]+)\s*$", s, re.IGNORECASE)
        if m_head:
            if actual:
                casos.append(actual)
            actual = {
                "caso_id": m_head.group(1).strip().lower(),
                "nicho": "",
                "titulo": "",
                "dolor": "",
                "solucion": "",
                "resultado": "",
                "fuente": str(archivo.name),
            }
            continue
        if actual is not None:
            m_campo = _RE_CAMPO_MD.match(s)
            if m_campo:
                clave = m_campo.group(1).strip().lower()
                valor = m_campo.group(2).strip()
                if clave in actual:
                    actual[clave] = valor

    if actual:
        casos.append(actual)
    return casos


def _extraer_resumen_estado(carpeta_nombre: str, contenido: str) -> dict[str, str]:
    """Extrae título y campos seguros de un `ESTADO.md` ya validado como publicable."""
    titulo = ""
    nicho = "general"
    dolor = ""
    solucion = ""
    resultado = ""
    resumen_lineas: list[str] = []

    for linea in contenido.splitlines():
        s = linea.strip()
        if not s:
            continue
        if s.startswith("# ") and not titulo:
            titulo = s[2:].strip()
            continue
        low = _sin_tildes_lower(s)
        if low.startswith("nicho:"):
            nicho = s.split(":", 1)[1].strip() or "general"
            continue
        if low.startswith("dolor:"):
            dolor = s.split(":", 1)[1].strip()
            continue
        if low.startswith("solucion:"):
            solucion = s.split(":", 1)[1].strip()
            continue
        if low.startswith("resultado:"):
            resultado = s.split(":", 1)[1].strip()
            continue
        if not s.startswith("#") and not low.startswith("publicable:") and len(resumen_lineas) < 3:
            resumen_lineas.append(s.lstrip("-* "))

    return {
        "caso_id": _slug(carpeta_nombre),
        "nicho": _slug(nicho) or "general",
        "titulo": titulo or f"Caso anonimizado ({_slug(carpeta_nombre)})",
        "dolor": dolor,
        "solucion": solucion,
        "resultado": resultado or " ".join(resumen_lineas)[:220],
        "fuente": f"{carpeta_nombre}/{ARCHIVO_PERMITIDO}",
    }


def escanear_proyectos(
    raiz: Path | None = None,
    *,
    ruta_aprobados: Path | None = None,
    ruta_confidencial: Path | None = None,
) -> dict[str, Any]:
    """Escanea `~/Desktop/Proyectos_IA` por lista blanca estricta + carga `CASOS_APROBADOS.md`.

    NUNCA abre archivos que no sean exactamente `<proyecto>/ESTADO.md` o `CASOS_APROBADOS.md`.
    """
    raiz_dir = RAIZ_PROYECTOS_DEFECTO if raiz is None else Path(raiz)
    aprobados: list[dict[str, str]] = []
    descartados: list[dict[str, str]] = []
    archivos_leidos: list[str] = []

    # 1) Casos semilla 100% anonimizados de data/CASOS_APROBADOS.md
    semillas = cargar_casos_aprobados(ruta_aprobados)
    vistos_ids: set[str] = set()
    for caso in semillas:
        check = filtro_confidencial.escanear_textos(
            caso.get("titulo", ""),
            caso.get("dolor", ""),
            caso.get("solucion", ""),
            caso.get("resultado", ""),
            ruta_confidencial=ruta_confidencial,
        )
        if check["ok"]:
            aprobados.append(caso)
            vistos_ids.add(caso["caso_id"])
        else:
            descartados.append({
                "caso_id": caso["caso_id"],
                "motivo": "bloqueado_por_filtro_confidencial: " + "; ".join(check["hallazgos"]),
            })

    # 2) Escaneo estricto de carpetas en ~/Desktop/Proyectos_IA (SOLO ESTADO.md)
    if raiz_dir.is_dir():
        try:
            entradas = sorted(raiz_dir.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            entradas = []

        for carpeta in entradas:
            if not carpeta.is_dir():
                continue
            if carpeta.name.startswith(".") or carpeta.name in CARPETAS_IGNORADAS:
                continue

            # LISTA BLANCA ESTRICTA: jamás iteramos otros archivos de la carpeta.
            # Solo consultamos directamente la ruta exacta `<carpeta>/ESTADO.md`.
            estado_md = carpeta / ARCHIVO_PERMITIDO
            if not estado_md.is_file() or estado_md.is_symlink():
                descartados.append({"proyecto": carpeta.name, "motivo": "sin_ESTADO.md"})
                continue

            try:
                contenido = estado_md.read_text(encoding="utf-8", errors="ignore")
                archivos_leidos.append(str(estado_md))
            except OSError as exc:
                descartados.append({"proyecto": carpeta.name, "motivo": f"no_legible: {exc}"})
                continue

            if not es_estado_publicable(contenido):
                descartados.append({
                    "proyecto": carpeta.name,
                    "motivo": "falta_base_aprobada_o_publicable_si",
                })
                continue

            caso = _extraer_resumen_estado(carpeta.name, contenido)
            if caso["caso_id"] in vistos_ids:
                continue

            check = filtro_confidencial.escanear_textos(
                caso.get("titulo", ""),
                caso.get("dolor", ""),
                caso.get("solucion", ""),
                caso.get("resultado", ""),
                ruta_confidencial=ruta_confidencial,
            )
            if not check["ok"]:
                descartados.append({
                    "proyecto": carpeta.name,
                    "motivo": "bloqueado_por_filtro_confidencial: " + "; ".join(check["hallazgos"]),
                })
                continue

            aprobados.append(caso)
            vistos_ids.add(caso["caso_id"])

    return {
        "ok": True,
        "total_aprobados": len(aprobados),
        "casos": aprobados,
        "descartados": descartados,
        "archivos_leidos": archivos_leidos,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Minero de casos aprobados por lista blanca (0 tokens).")
    ap.add_argument("--raiz", default="", help="Carpeta raíz de proyectos (default: ~/Desktop/Proyectos_IA).")
    ap.add_argument("--json", action="store_true", help="Imprime salida estructurada en JSON.")
    args = ap.parse_args(argv)

    res = escanear_proyectos(Path(args.raiz) if args.raiz else None)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"Casos aprobados: {res['total_aprobados']}")
        for c in res["casos"]:
            print(f"  - [{c['caso_id']}] ({c['nicho']}) {c['titulo']}  <- {c['fuente']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
