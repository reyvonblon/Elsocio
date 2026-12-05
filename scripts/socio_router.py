#!/usr/bin/env python3
"""Router de agentes de El Socio: decide QUIÉN hace cada tarea y registra lo que costó.

Regla de oro: no quemar tokens caros en trabajo barato, ni trabajo delicado en
modelos que no conocen las reglas de la casa.

Cinco destinos, de más barato a más caro:
  shell       → determinista, CERO tokens (buscar, contar, listar, grep).
  hydrogen    → Antigravity Gemini 4 Hydrogen: leer, resumir, digerir el repo.
  carbon      → Antigravity Gemini 4 Carbon: código simple y acotado.
  neon        → Antigravity Gemini 4 Neon: código avanzado, SIEMPRE en modo plan
                (propone y Lui aplica; ningún agente externo escribe el repo solo).
  lui         → la sesión de Claude Code. Venta, precios, nichos, reels y
                decisiones de negocio NO se delegan: dependen de humanizer.md,
                psicologia-y-estatus.md y editor-implacable.md.

El consumo de Antigravity sale del plan de Antigravity (costo_usd = 0 en dólares
de API) y el de Lui de la suscripción de Claude Code. Lo único que gasta saldo
real de API es `agent_log` (los scripts propios). El panel los muestra separados.

Uso:
  python3 scripts/socio_router.py "arregla el render del reel"      # solo decide
  python3 scripts/socio_router.py "resume nichos/*.md" --delegar    # decide y ejecuta
  python3 scripts/socio_router.py --resumen                         # consumo 7 días
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import database  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AGY_BIN = Path.home() / ".local" / "bin" / "agy"

MODELOS = {
    "hydrogen": "Gemini 4 Hydrogen (Low)",
    "hydrogen_medium": "Gemini 4 Hydrogen (Medium)",
    "carbon": "Gemini 4 Carbon (Medium)",
    "neon": "Gemini 4 Neon (High)",
}

# `agy --model` NO acepta el nombre bonito: quiere el id de `agy models`.
# El esfuerzo (low/medium/high) viene pegado al id, no va en --effort.
MODELOS_ID = {
    "hydrogen": "gemini-4-hydrogen-low",
    "hydrogen_medium": "gemini-4-hydrogen-medium",
    "carbon": "gemini-4-carbon-medium",
    "neon": "gemini-4-neon-high",
}

# Cada categoría: (patrones, destino, modo de ejecución, razón para el panel).
# El orden importa: la primera que coincide gana, y las protegidas van primero
# para que "escribe el correo del nicho de reels" no caiga en "código".
REGLAS: list[tuple[str, tuple[str, ...], str, str, str]] = [
    (
        "venta",
        ("correo", "outreach", "asunto", "copy", "mensaje al lead", "seguimiento",
         "propuesta", "cierre", "objecion", "objeción", "pitch", "oferta", "whatsapp"),
        "lui", "", "texto que ve un cliente: pasa por humanizer + psicología + editor",
    ),
    (
        "negocio",
        ("precio", "cobrar", "nicho nuevo", "competencia", "estrategia", "decidir",
         "conviene", "vale la pena", "margen", "posicionamiento"),
        "lui", "", "decisión de negocio: la discute el socio, no se delega",
    ),
    (
        "contenido",
        ("reel", "guion", "guión", "historia", "carrusel", "hook", "locucion",
         "locución", "piel", "cromo"),
        "lui", "", "contenido de marca: reel-del-socio + 6 ejes + reels_log",
    ),
    (
        "busqueda_literal",
        ("donde esta", "dónde está", "en que archivo", "en qué archivo", "cuantos",
         "cuántos", "lista los archivos", "existe el archivo", "grep", "buscar texto"),
        "shell", "", "se resuelve con grep/find: cero tokens",
    ),
    (
        "lectura",
        ("resume", "resumen", "explica", "entiende", "revisa que hace", "documenta",
         "digiere", "lee ", "analiza el repo", "que hace el archivo", "qué hace el archivo"),
        "hydrogen", "plan", "lectura y resumen: contexto largo barato, sin escribir",
    ),
    (
        "codigo_avanzado",
        ("refactor", "arquitectura", "rediseña", "migra", "optimiza", "race condition",
         "bug raro", "no entiendo por que falla", "no entiendo por qué falla",
         "debug", "falla intermitente", "reescribe"),
        "neon", "plan", "código avanzado: Neon propone el plan, Lui lo aplica",
    ),
    (
        "codigo_simple",
        ("agrega un campo", "renombra", "cambia el texto", "corrige el typo",
         "formatea", "añade un print", "sube la version", "sube la versión",
         "test simple", "ajusta el mensaje"),
        "carbon", "plan", "cambio acotado: Carbon sobra",
    ),
]

# Si Antigravity no tiene cupo, el plan B NO es Opus: es un subagente local, que
# gasta la misma suscripción de Claude Code pero a precio de Haiku o Sonnet.
#   lector      → Haiku, solo lee (Read/Glob/Grep/Bash). Investigar y resumir.
#   programador → Sonnet, escribe código acotado.
#   lui         → Opus. Solo lo que de verdad necesita cabeza: venta, precio, nicho,
#                 reel, decisiones, y revisar/integrar lo que devuelven los subagentes.
FALLBACK_LOCAL = {
    "busqueda_literal": "shell",
    "lectura": "lector",
    "codigo_simple": "programador",
    "codigo_avanzado": "programador",
    "venta": "lui",
    "negocio": "lui",
    "contenido": "lui",
    "sin_clasificar": "lui_con_lector",
}

_UMBRAL_TAREA_LARGA = 220  # caracteres: una tarea muy descrita suele ser trabajo real

# "resume scripts/reel_plan.py" es leer CÓDIGO, no hacer un reel. Si la tarea nombra
# un archivo o carpeta del repo, la regla de contenido de marca no aplica: lo que se
# está pidiendo es trabajo de ingeniería sobre un archivo que casualmente dice "reel".
_RE_RUTA_CODIGO = re.compile(
    r"(?:[\w./-]+\.(?:py|tsx?|jsx?|json|md|html|css|sh|sql|yml|yaml)\b"
    r"|\b(?:scripts|src|redes|panel|casos|nichos|contexto|data|docs)/)"
)
_CATEGORIAS_NO_APLICAN_CON_RUTA = {"contenido"}

# "mis prompts estan bloqueados por hooks" NO es contenido de marca: la palabra
# "hook" vale para el gancho de un reel y para un hook de Claude Code. Si la tarea
# habla de fierros, la regla de contenido no aplica.
_RE_TECNICO = re.compile(
    r"\b(?:hooks?|settings|permisos?|json|cli|claude ?code|antigravity|script|repo|"
    r"commit|git|terminal|bash|python|sqlite|bd|base de datos|api|token de|"
    r"configuraci[oó]n|instalar|error|traceback|falla el|no corre|no abre)\b"
)


def clasificar(tarea: str) -> dict:
    """Decide destino SIN gastar un solo token. Reglas, no modelo."""
    t = tarea.strip().lower()
    nombra_archivo = bool(_RE_RUTA_CODIGO.search(t))
    es_tecnica = bool(_RE_TECNICO.search(t))
    for categoria, patrones, destino, modo, razon in REGLAS:
        if (nombra_archivo or es_tecnica) and categoria in _CATEGORIAS_NO_APLICAN_CON_RUTA:
            continue
        if any(p in t for p in patrones):
            return _decision(categoria, destino, modo, razon, tarea)
    # Nada coincidió: por defecto lo ve Lui, que es quien tiene el contexto del
    # proyecto. Delegar a ciegas es peor que gastar un poco aquí.
    razon = "sin patrón claro: lo mira Lui antes de delegar"
    if len(tarea) > _UMBRAL_TAREA_LARGA:
        razon = "tarea larga sin patrón claro: Lui la parte y delega los pedazos"
    return _decision("sin_clasificar", "lui", "", razon, tarea)


def _decision(categoria: str, destino: str, modo: str, razon: str, tarea: str) -> dict:
    return {
        "tarea": tarea.strip(),
        "categoria": categoria,
        "destino": destino,
        "modelo": MODELOS.get(destino, ""),
        "modelo_id": MODELOS_ID.get(destino, ""),
        "fallback_local": FALLBACK_LOCAL.get(categoria, "lui"),
        "modo": modo,
        "razon": razon,
        "delegable": destino in MODELOS,
        "cuota": "antigravity" if destino in MODELOS else (
            "suscripcion_claude_code" if destino == "lui" else "ninguna"
        ),
    }


def cupo_antigravity_libre() -> dict:
    """Cuánto le queda al plan de Antigravity, según el propio CLI. No se delega a
    ciegas: el límite que muerde es el SEMANAL, y cuando está en cero la llamada
    falla igual, pero después de hacer esperar a Raymond."""
    try:
        import uso_agentes
        cupo = uso_agentes._cacheado("cupo_agy", 120, uso_agentes.cupo_antigravity,
                                     en_disco=True)
    except Exception:
        return {"ok": False, "semanal": None}
    semanal = next((c for c in cupo.get("cubetas") or [] if c["id"] == "gemini-weekly"), None)
    return {"ok": bool(semanal), "semanal": semanal["queda"] if semanal else None,
            "reset": semanal.get("reset", "") if semanal else ""}


def delegar(tarea: str, *, decision: dict | None = None, timeout: int = 900,
            forzar: bool = False) -> dict:
    """Ejecuta la tarea en Antigravity y registra el consumo real en la BD."""
    decision = decision or clasificar(tarea)
    if not decision["delegable"]:
        return {**decision, "status": "NO_DELEGABLE", "response": "", "usage": {}}
    cupo = cupo_antigravity_libre()
    if cupo["ok"] and cupo["semanal"] is not None and cupo["semanal"] < 3 and not forzar:
        return {**decision, "status": "SIN_CUPO", "usage": {},
                "response": f"Antigravity tiene {cupo['semanal']}% de su cupo semanal. "
                            f"No vale la pena gastarlo aquí. Con --forzar se manda igual."}
    if not AGY_BIN.is_file():
        return {**decision, "status": "SIN_AGY",
                "response": "Falta el CLI agy en ~/.local/bin/agy", "usage": {}}

    cmd = [str(AGY_BIN), "-p", tarea,
           "--model", decision.get("modelo_id") or MODELOS_ID.get(decision["destino"], ""),
           "--output-format", "json"]
    if decision["modo"]:
        cmd += ["--mode", decision["modo"]]
    if decision["modo"] == "plan":
        # En modo plan el agente propone pero no escribe el repo. Sin esto, en
        # print mode se cuelga esperando un permiso que nadie va a aprobar.
        cmd += ["--dangerously-skip-permissions"]

    entorno = dict(os.environ)
    entorno["PATH"] = f"{Path.home()/'.local'/'bin'}:{entorno.get('PATH','')}"
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True,
                              text=True, timeout=timeout, env=entorno)
        crudo = (proc.stdout or "").strip()
    except subprocess.TimeoutExpired:
        crudo, proc = "", None
    segundos = time.time() - t0

    datos = _primer_json(crudo)
    uso = datos.get("usage") or {}
    estado = datos.get("status") or ("TIMEOUT" if proc is None else "ERROR")

    database.init_db()
    database.registrar_uso_agente(
        agente="antigravity",
        modelo=decision["modelo"],
        tarea=tarea,
        categoria=decision["categoria"],
        tokens_entrada=int(uso.get("input_tokens") or 0),
        tokens_salida=int(uso.get("output_tokens") or 0),
        tokens_cache=int(uso.get("cache_read_tokens") or 0),
        segundos=float(datos.get("duration_seconds") or segundos),
        costo_usd=0.0,  # sale del plan de Antigravity, no del saldo de API
        cuota="antigravity",
        estado=estado,
        conversacion=str(datos.get("conversation_id") or ""),
    )
    return {**decision, "status": estado,
            "response": datos.get("response") or (crudo[:500] if not datos else ""),
            "usage": uso, "segundos": round(segundos, 1),
            "conversacion": datos.get("conversation_id") or ""}


def _primer_json(texto: str) -> dict:
    """agy puede imprimir avisos antes del JSON; toma el primer objeto válido."""
    for linea in texto.splitlines():
        linea = linea.strip()
        if linea.startswith("{"):
            try:
                return json.loads(linea)
            except json.JSONDecodeError:
                continue
    return {}


def main() -> int:
    ap = argparse.ArgumentParser(description="Router de agentes de El Socio")
    ap.add_argument("tarea", nargs="?", default="", help="qué se quiere hacer")
    ap.add_argument("--delegar", action="store_true", help="ejecutar en Antigravity")
    ap.add_argument("--resumen", action="store_true", help="consumo de los últimos 7 días")
    ap.add_argument("--forzar", action="store_true",
                    help="delegar aunque a Antigravity le quede poco cupo")
    args = ap.parse_args()

    if args.resumen:
        database.init_db()
        filas = database.resumen_uso_agentes(dias=7)
        if not filas:
            print("Sin llamadas registradas todavía.")
            return 0
        print(f"{'agente':<13}{'modelo':<28}{'llam':>5}{'tokens':>10}{'USD':>8}")
        for f in filas:
            print(f"{f['agente']:<13}{(f['modelo'] or '-')[:27]:<28}"
                  f"{f['llamadas']:>5}{f['total'] or 0:>10,}{f['costo'] or 0:>8.2f}")
        return 0

    if not args.tarea:
        ap.error("falta la tarea (o usa --resumen)")

    d = clasificar(args.tarea)
    print(f"categoría : {d['categoria']}")
    print(f"destino   : {d['destino']}{(' · ' + d['modelo']) if d['modelo'] else ''}"
          f"{(' · modo ' + d['modo']) if d['modo'] else ''}")
    print(f"cuota     : {d['cuota']}")
    print(f"razón     : {d['razon']}")

    if args.delegar:
        if not d["delegable"]:
            print("\n⛔ No se delega: esta tarea la hace Lui.")
            return 0
        print("\n⏳ Delegando a Antigravity...\n")
        r = delegar(args.tarea, decision=d, forzar=args.forzar)
        print(r["response"] or f"(sin respuesta — status {r['status']})")
        u = r.get("usage") or {}
        print(f"\n[{r['status']}] {r.get('segundos', 0)}s · "
              f"{u.get('total_tokens', 0):,} tokens de la cuota de Antigravity")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
