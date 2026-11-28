#!/usr/bin/env python3
"""Planificador de reels: elige la combinación y lleva el registro anti-repetición.

Esto es el Paso 2 y el Paso 3 de la skill `reel-del-socio` puestos en código, para que no
dependan de que alguien se acuerde:

  - Paso 2: seis ejes (estructura, narrador, gancho, visual, ritmo, cierre). Entre un reel y
    el anterior tienen que cambiar MÍNIMO TRES. Elegir el nicho NO cuenta como eje, y por eso
    el nicho no aparece en ninguna de las tablas de aquí.
  - Paso 3: `reels_log.md`. Antes de crear un reel se leen las últimas entradas; si la
    combinación coincide en 6 o más campos con alguno de los últimos 10, se descarta.

Por qué en código y no en el prompt: el motivo por el que todos los reels salían iguales era
que la variación vivía en tablas indexadas por nicho (`objetos/elector.tsx`). Un prompt que
"recuerde variar" falla igual. Esto no.

Uso:
    python3 scripts/reel_plan.py --proponer              # propone un plan válido y lo imprime
    python3 scripts/reel_plan.py --registrar guion.json  # anota un reel ya hecho en el log
    python3 scripts/reel_plan.py --revisar b2b primera demo   # valida los guiones guardados
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
import re
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LOG = RAIZ / "reels_log.md"
GUIONES = RAIZ / "redes" / "video-logo" / "src" / "socio" / "guiones.json"

# Los ocho formatos del Paso 1 de la skill. El nicho NO es un formato.
FORMATOS = ("comparativo", "primera", "b2b", "caso", "mito", "demo", "errores", "pregunta")
PUBLICOS = ("local", "empresa", "independiente")

# Los SEIS EJES. Solo estos cuentan para la regla de "mínimo 3 cambian".
EJES = ("estructura", "narrador", "gancho", "visual", "ritmo", "cierre")
VALORES = {
    "estructura": ("problema-solucion", "cronologica", "resultado-primero", "pregunta-respuesta", "comparacion"),
    "narrador": ("tercera", "primera", "segunda"),
    "gancho": ("numero", "pregunta", "confesion", "polemica", "en-accion"),
    "visual": ("tipografia", "interfaz", "datos", "objeto", "partido", "zoom"),
    "ritmo": ("rapido", "medio", "pausado"),
    "cierre": ("marca", "pregunta-flotando", "giro", "contraste", "resumen"),
}
CAMPOS = ("formato", "publico", *EJES)

MIN_EJES_QUE_CAMBIAN = 3   # Paso 2
MAX_COINCIDENCIAS = 5      # Paso 3: 6 o más campos iguales es el mismo video
VENTANA = 10               # contra los últimos 10 reels

CABECERA = """# Registro de reels — El Socio

Lo mantiene `scripts/reel_plan.py` (skill `reel-del-socio`, Paso 3). **No editar a mano la
tabla**: se usa para impedir que dos reels sean el mismo video.

Reglas que se comprueban antes de crear un reel:

1. Entre un reel y el anterior cambian **mínimo 3 de los 6 ejes** (estructura, narrador,
   gancho, visual, ritmo, cierre). **Cambiar el nicho no cuenta** y por eso el nicho va en la
   columna de contexto, no en la combinación.
2. Si la combinación coincide en **6 o más campos** con alguno de los últimos 10 reels, se
   descarta y se elige otra.

| # | Fecha | Formato | Público | Estructura | Narrador | Gancho | Visual | Ritmo | Cierre | Nicho | Gancho usado |
|---|-------|---------|---------|------------|----------|--------|--------|-------|--------|-------|--------------|
"""


# ------------------------------------------------------------------ el registro

def leer_log() -> list[dict]:
    """Las entradas del log, de la más nueva a la más vieja."""
    if not LOG.exists():
        return []
    filas: list[dict] = []
    for linea in LOG.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea.startswith("|") or linea.startswith("|---") or "Formato" in linea:
            continue
        celdas = [c.strip() for c in linea.strip("|").split("|")]
        if len(celdas) < 12:
            continue
        filas.append({
            "n": celdas[0], "fecha": celdas[1], "formato": celdas[2], "publico": celdas[3],
            "estructura": celdas[4], "narrador": celdas[5], "gancho": celdas[6],
            "visual": celdas[7], "ritmo": celdas[8], "cierre": celdas[9],
            "nicho": celdas[10], "texto_gancho": celdas[11],
        })
    return list(reversed(filas))


def escribir_entrada(plan: dict, nicho: str, texto_gancho: str) -> int:
    """Anota el reel al final del log y devuelve su número."""
    previas = leer_log()
    numero = len(previas) + 1
    if not LOG.exists():
        LOG.write_text(CABECERA, encoding="utf-8")
    fila = "| {n} | {f} | {formato} | {publico} | {estructura} | {narrador} | {gancho} | {visual} | {ritmo} | {cierre} | {nicho} | {g} |\n".format(
        n=numero, f=date.today().isoformat(), nicho=nicho or "—",
        g=" ".join((texto_gancho or "").split())[:70], **{c: plan[c] for c in CAMPOS})
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(fila)
    return numero


# ------------------------------------------------------------------ las dos reglas

def coincidencias(a: dict, b: dict) -> int:
    """Cuántos de los ocho campos de la combinación son iguales."""
    return sum(1 for c in CAMPOS if str(a.get(c, "")) == str(b.get(c, "")))


def ejes_que_cambian(a: dict, b: dict) -> list[str]:
    """Qué ejes cambian entre dos planes. El formato y el público no son ejes."""
    return [e for e in EJES if str(a.get(e, "")) != str(b.get(e, ""))]


def validar(plan: dict, previas: list[dict]) -> list[str]:
    """Motivos por los que este plan NO puede salir. Vacío = puede salir."""
    motivos: list[str] = []
    for campo in CAMPOS:
        valor = str(plan.get(campo, ""))
        permitidos = (FORMATOS if campo == "formato" else PUBLICOS if campo == "publico" else VALORES[campo])
        if valor not in permitidos:
            motivos.append(f"{campo} inválido: {valor!r}")
    if motivos:
        return motivos
    if previas:
        cambian = ejes_que_cambian(plan, previas[0])
        if len(cambian) < MIN_EJES_QUE_CAMBIAN:
            motivos.append(
                f"solo cambian {len(cambian)} ejes contra el reel anterior "
                f"({', '.join(cambian) or 'ninguno'}); hacen falta {MIN_EJES_QUE_CAMBIAN}")
    for previa in previas[:VENTANA]:
        n = coincidencias(plan, previa)
        if n > MAX_COINCIDENCIAS:
            motivos.append(f"coincide en {n} campos con el reel #{previa['n']} ({previa['fecha']})")
    return motivos


def proponer(semilla: int | None = None) -> dict:
    """Un plan que pasa las dos reglas contra el log actual.

    Se recorre el espacio completo en orden aleatorio en vez de tirar dados y reintentar: así
    no se puede quedar colgado, y si de verdad no queda ninguna combinación libre lo dice en
    vez de devolver una repetida.
    """
    previas = leer_log()
    rng = random.Random(semilla)
    combinaciones = list(itertools.product(
        FORMATOS, PUBLICOS, *(VALORES[e] for e in EJES)))
    rng.shuffle(combinaciones)
    for combo in combinaciones:
        plan = dict(zip(CAMPOS, combo))
        if not validar(plan, previas):
            return plan
    raise RuntimeError("no queda ninguna combinación libre contra el log; amplía los ejes")


# ------------------------------------------------------------------ guiones guardados

def cargar_guiones() -> dict:
    return json.loads(GUIONES.read_text(encoding="utf-8"))


def textos_del_guion(g: dict) -> list[str]:
    """Todo lo que se oye Y todo lo que se lee en pantalla: la guarda los revisa juntos."""
    textos: list[str] = [g.get("remate", "")]
    for b in g.get("bloques", []):
        textos.append(b.get("voz", ""))
        ve = b.get("ve", {})
        for clave in ("texto", "sub", "pie", "valor", "etiqueta", "titulo", "contacto", "estado"):
            if isinstance(ve.get(clave), str):
                textos.append(ve[clave])
        for item in ve.get("items", []) or []:
            if isinstance(item, dict):
                textos += [str(item.get("et", "")), str(item.get("valor", ""))]
            else:
                textos.append(str(item))
        for m in ve.get("mensajes", []) or []:
            textos += [str(m.get("texto", "")), str(m.get("hora", ""))]
        for lado in ("a", "b"):
            if isinstance(ve.get(lado), dict):
                textos += [str(ve[lado].get("titulo", "")), str(ve[lado].get("pie", ""))]
    return [t for t in textos if t]


def revisar_guion(clave: str, g: dict) -> list[str]:
    """Las comprobaciones del Paso 5 que se pueden hacer con código."""
    fallos: list[str] = []
    bloques = g.get("bloques", [])
    if len(bloques) < 4:
        fallos.append("menos de 4 bloques: no da para un reel")
    for i, b in enumerate(bloques):
        if not b.get("voz", "").strip():
            fallos.append(f"bloque {i}: sin frase de voz")
        if not b.get("ve"):
            fallos.append(f"bloque {i}: ESCENA VACÍA — la voz dice algo y no se ve nada")
        if not b.get("anim"):
            fallos.append(f"bloque {i}: sin animación")
    # "link en bio" y los cierres de video viejo de Facebook están prohibidos por la skill
    todo = " ".join(textos_del_guion(g)).lower()
    for prohibida in ("link en bio", "linkenbio", "enlace en bio", "dale like", "comparte este video"):
        if prohibida in todo:
            fallos.append(f"texto prohibido por la skill: {prohibida!r}")
    # la guarda de precios, sobre la voz Y sobre lo que se lee en pantalla
    sys.path.insert(0, str(RAIZ / "scripts"))
    import sales_agent  # noqa: PLC0415 — se importa aquí para no exigirlo en un --proponer
    motivos = sales_agent.revisar_guarda_precios(*textos_del_guion(g))
    fallos += [f"guarda de precios: {m}" for m in motivos]
    return fallos


# ------------------------------------------------------------------ línea de comandos

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Planificador y registro de reels de El Socio.")
    ap.add_argument("--proponer", action="store_true", help="Propone un plan válido contra el log.")
    ap.add_argument("--semilla", type=int, default=None)
    ap.add_argument("--revisar", nargs="*", help="Claves de guiones de guiones.json a validar.")
    ap.add_argument("--registrar", help="Clave del guion a anotar en reels_log.md.")
    args = ap.parse_args(argv)

    if args.proponer:
        plan = proponer(args.semilla)
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    if args.revisar is not None:
        guiones = cargar_guiones()
        claves = args.revisar or list(guiones)
        previas = leer_log()
        malos = 0
        for i, clave in enumerate(claves):
            g = guiones.get(clave)
            if not g:
                print(f"✗ {clave}: no existe en guiones.json")
                malos += 1
                continue
            fallos = revisar_guion(clave, g)
            # contra el log Y contra los guiones anteriores de esta misma tanda
            contexto = [{**guiones[c]["plan"]} for c in claves[:i]][::-1] + previas
            fallos += validar(g["plan"], contexto)
            if fallos:
                malos += 1
                print(f"✗ {clave}:")
                for f in fallos:
                    print(f"    - {f}")
            else:
                anterior = contexto[0] if contexto else None
                cambios = ejes_que_cambian(g["plan"], anterior) if anterior else EJES
                print(f"✓ {clave}: {len(g['bloques'])} bloques · cambian {len(cambios)}/6 ejes "
                      f"({', '.join(cambios)})")
        return 1 if malos else 0

    if args.registrar:
        guiones = cargar_guiones()
        g = guiones[args.registrar]
        n = escribir_entrada(g["plan"], g.get("nicho", ""), g["bloques"][0]["voz"])
        print(f"anotado como reel #{n} en {LOG.name}")
        return 0

    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
