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
import math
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
# Espejo exacto de `src/socio/piel.tsx`: dos formatos del mismo material (`primera` y `errores`
# son ambos papel; `b2b` y `mito` ambos técnico; `caso` y `pregunta` ambos foto) o dos hojas
# claras flotando (`primera`, `errores`, `comparativo`) seguidas se ven en el feed como el
# mismo reel cambiando solo el nicho.
MATERIAL_DE_FORMATO: dict[str, str] = {
    "primera": "papel",
    "errores": "papel",
    "caso": "foto",
    "pregunta": "foto",
    "b2b": "tecnico",
    "mito": "tecnico",
    "comparativo": "imprenta",
    "demo": "pantalla",
}
SOPORTE_CLARO = frozenset({"primera", "errores", "comparativo"})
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

# ------------------------------------------------------------------ cuotas (la tercera regla)
#
# Las dos reglas de la skill impiden la combinación repetida, pero NO el aire de familia.
# Medido sobre 20 reels simulados con solo esas dos: el narrador salía en tercera persona 13
# veces, el ritmo pausado 9, y el par (visual, ritmo) —que es lo que el ojo reconoce antes de
# leer una palabra— se repetía ya en el reel 4. Con 162.000 combinaciones posibles eso no es
# falta de espacio: es que un plan puede cambiar tres ejes baratos y conservar el look.
#
# La cuota reparte: un valor no puede salir más de dos veces en una ventana de vez y media la
# vuelta a su eje. Calibrado a mano: con el factor en 1,75 o más el planificador se traba en
# el reel 7 (un eje de 3 valores no da para más), y con 1,25 o menos vuelve a acumularse.
# Con 1,5: 40 reels seguidos sin trabarse, el par visual+ritmo no se repite hasta el 13, y el
# eje más cargado baja de 13 de cada 20 a 8 (el suelo teórico de un eje de 3 valores es 6,7).
VENTANA_PAR = 6
MAX_POR_VALOR = 2
FACTOR_VENTANA = 1.5


def _cuota(campo: str) -> tuple[int, int]:
    """(ventana, máximo de veces que un valor puede salir en esa ventana)."""
    n = len(FORMATOS if campo == "formato" else PUBLICOS if campo == "publico" else VALORES[campo])
    return math.ceil(FACTOR_VENTANA * n), MAX_POR_VALOR


# ------------------------------------------------------------ presupuesto de duración
#
# El eje `ritmo` ya se OYE desde el 29-nov (`voice_engine.DELTAS_RATE_RITMO` y
# `FACTOR_PAUSA_RITMO`): tasa de palabra y respiración. Pero eso son ±13%. Lo que de verdad
# decide cuánto dura un reel es el NÚMERO DE PALABRAS, y eso no lo regulaba nadie: los seis
# primeros guiones salieron TODOS con 8 bloques (el techo técnico de `content_manager`) y entre
# 59 y 113 palabras — de 19,8 s a 38,6 s.
#
# Medido sobre esos seis (palabras ÷ duración real del mp3 locutado):
#   rapido ≈ 3,62 pal/s · medio ≈ 3,27 pal/s · pausado ≈ 3,18 pal/s
#
# Por qué el presupuesto NO crece con el ritmo (y el prompt viejo decía justo lo contrario,
# "pausado = 35-45 s, 7 a 8 bloques, frases más largas"): si creciera, un `pausado` sería lento
# Y largo —las dos cosas se suman en la misma dirección— y un tercio de los reels viviría en
# 35-42 s. La única señal de retención real que hay dice que ahí se muere: la pieza de 16 s
# retuvo el 53% y la de 23,5 s el 27%, y ésa fue la única con 0 guardados y 0 compartidos.
#
# Así que `ritmo` decide DENSIDAD, no duración: los tres aterrizan en la misma ventana corta
# (14-20 s) y lo que cambia es cuántas frases caben dentro. Rápido = muchas frases apretadas;
# pausado = pocas con aire. Va en código y no en el prompt porque un prompt se diluye en tres
# semanas (es exactamente lo que pasó aquí) y una guarda no se negocia.
PAL_POR_SEGUNDO = {"rapido": 3.62, "medio": 3.27, "pausado": 3.18}

# Lo que se le PIDE al cerebro: la horquilla de densidad de cada ritmo.
PRESUPUESTO_RITMO = {
    "rapido":  {"bloques": (6, 7), "palabras": (60, 72)},
    "medio":   {"bloques": (5, 6), "palabras": (52, 64)},
    "pausado": {"bloques": (4, 5), "palabras": (44, 56)},
}
RITMO_DEFECTO = "medio"

# Y la PARED, que es otra cosa. Dos números separados a propósito:
#
#   - La horquilla de arriba es un objetivo de estilo y va en el prompt. Un modelo que pide 60-72
#     palabras aterriza en 74 de vez en cuando, y tumbar la pieza por eso costaría un día sin
#     contenido (solo hay 2 reintentos). Eso rompería la regla de "todo automático".
#   - La pared es de DURACIÓN, que es lo único con un dato detrás (16 s → 53% de retención ·
#     23,5 s → 27%). Se rechaza la pieza cuando se pasa de 22 s hablados estimados, venga del
#     ritmo que venga. Los seis primeros guiones: 113 y 98 palabras se habrían rechazado, 89 y
#     86 también, 64 y 59 habrían pasado.
#
# Así el guion se escribe a un objetivo apretado y solo se tira a la basura lo que de verdad
# está largo. La pared en palabras se deriva de los pal/s medidos: no hay un número a mano que
# alguien tenga que mantener sincronizado.
TECHO_SEGUNDOS = 22.0
SUELO_SEGUNDOS = 11.0
MARGEN_BLOQUES = 1   # un bloque de más se perdona; dos no


def presupuesto(ritmo: str | None) -> dict:
    """(bloques, palabras) permitidos para ese ritmo. Un ritmo desconocido cae en `medio`."""
    return PRESUPUESTO_RITMO.get((ritmo or "").strip().lower(), PRESUPUESTO_RITMO[RITMO_DEFECTO])


def max_bloques(ritmo: str | None) -> int:
    return presupuesto(ritmo)["bloques"][1]


def segundos_estimados(palabras: int, ritmo: str | None) -> float:
    """Duración hablada estimada. Es una estimación: la real la da el mp3 locutado."""
    return palabras / PAL_POR_SEGUNDO.get((ritmo or "").strip().lower(), PAL_POR_SEGUNDO[RITMO_DEFECTO])


def contar_palabras(frases) -> int:
    return sum(len(str(f).split()) for f in frases if str(f).strip())


def pared(ritmo: str | None) -> dict:
    """Dónde se rechaza de verdad: (bloques, palabras) máximos y mínimos."""
    pps = PAL_POR_SEGUNDO.get((ritmo or "").strip().lower(), PAL_POR_SEGUNDO[RITMO_DEFECTO])
    pre = presupuesto(ritmo)
    return {
        "bloques": (max(4, pre["bloques"][0] - MARGEN_BLOQUES), pre["bloques"][1] + MARGEN_BLOQUES),
        "palabras": (int(SUELO_SEGUNDOS * pps), int(TECHO_SEGUNDOS * pps)),
    }


def revisar_presupuesto(ritmo: str | None, frases: list[str]) -> list[str]:
    """Fallos de presupuesto de un guion ya escrito (frases habladas, en orden). Contra la PARED."""
    muro = pared(ritmo)
    bmin, bmax = muro["bloques"]
    pmin, pmax = muro["palabras"]
    n = len([f for f in frases if str(f).strip()])
    pal = contar_palabras(frases)
    fallos: list[str] = []
    if n > bmax:
        fallos.append(f"ritmo {ritmo}: {n} bloques, el techo es {bmax}")
    elif n < bmin:
        fallos.append(f"ritmo {ritmo}: {n} bloques, el suelo es {bmin}")
    if pal > pmax:
        fallos.append(f"ritmo {ritmo}: {pal} palabras (~{segundos_estimados(pal, ritmo):.0f} s "
                      f"hablados), el techo son {pmax} (~{TECHO_SEGUNDOS:.0f} s)")
    elif pal < pmin:
        fallos.append(f"ritmo {ritmo}: {pal} palabras (~{segundos_estimados(pal, ritmo):.0f} s), "
                      f"el suelo son {pmin}: no da para un reel")
    return fallos


def horquilla_bloques_cerebro(ritmo: str | None) -> tuple[int, int]:
    """La horquilla para el campo `bloques` del cerebro: el gancho va en su propio campo.

    En `guiones.json` la primera frase hablada ES el gancho (`frases = [gancho, *bloques]` en
    `content_brain`), así que el presupuesto cuenta el total y aquí se le resta uno.
    """
    bmin, bmax = presupuesto(ritmo)["bloques"]
    return max(2, bmin - 1), max(2, bmax - 1)


def texto_presupuesto() -> str:
    """La misma tabla, escrita para el prompt del cerebro. Una sola fuente de verdad."""
    filas = []
    for r in ("rapido", "medio", "pausado"):
        pre = PRESUPUESTO_RITMO[r]
        bmin, bmax = pre["bloques"]
        pmin, pmax = pre["palabras"]
        cmin, cmax = horquilla_bloques_cerebro(r)
        filas.append(f"{r} = {cmin} a {cmax} bloques (el gancho es la primera frase y va aparte: "
                     f"{bmin} a {bmax} frases habladas en total) y {pmin} a {pmax} palabras EN TOTAL "
                     f"contando el gancho (~{segundos_estimados(pmin, r):.0f}-"
                     f"{segundos_estimados(pmax, r):.0f} s hablados)")
    return (" · ".join(filas) + ". Ningún reel pasa de 22 s: el ritmo cambia la DENSIDAD "
            "(cuántas frases caben), no el largo. `pausado` NO es más largo, es menos frases "
            "con más aire. El código rechaza la pieza si se pasa.")


CABECERA = """# Registro de reels — El Socio

Lo mantiene `scripts/reel_plan.py` (skill `reel-del-socio`, Paso 3). **No editar a mano la
tabla**: se usa para impedir que dos reels sean el mismo video.

Reglas que se comprueban antes de crear un reel:

1. Entre un reel y el anterior cambian **mínimo 3 de los 6 ejes** (estructura, narrador,
   gancho, visual, ritmo, cierre). **Cambiar el nicho no cuenta** y por eso el nicho va en la
   columna de contexto, no en la combinación.
2. Si la combinación coincide en **6 o más campos** con alguno de los últimos 10 reels, se
   descarta y se elige otra.

| # | Fecha | Formato | Público | Estructura | Narrador | Gancho | Visual | Ritmo | Cierre | Nicho | Pieza | Gancho usado |
|---|-------|---------|---------|------------|----------|--------|--------|-------|--------|-------|-------|--------------|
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
        if len(celdas) < 13:
            continue
        filas.append({
            "n": celdas[0], "fecha": celdas[1], "formato": celdas[2], "publico": celdas[3],
            "estructura": celdas[4], "narrador": celdas[5], "gancho": celdas[6],
            "visual": celdas[7], "ritmo": celdas[8], "cierre": celdas[9],
            "nicho": celdas[10], "pieza": celdas[11], "texto_gancho": celdas[12],
        })
    return list(reversed(filas))


def planes_en_cola() -> list[dict]:
    """Planes de reels YA ENCOLADOS que todavía no llegaron a `reels_log.md`.

    El log se escribe solo cuando el render sale bien, y por un buen motivo: anotarlo al
    encolar haría que una pieza fallida bloqueara su combinación para siempre. Pero entre que
    el cerebro encola un reel y le toca el turno de render pasan horas o un día entero
    (`max_renders_video=1` por latido), y en esa ventana **su plan es invisible**: el
    planificador podía proponer para mañana una combinación casi idéntica a la que ya está
    esperando turno, y los dos se publicaban con un día de diferencia.

    Es exactamente el escenario que Raymond puso sobre la mesa: tres o cuatro días sin poder
    auditar el perfil y dos reels casi iguales subidos. Un plan encolado se RESERVA mientras
    la pieza está viva; si se descarta, se libera solo (las descartadas no se leen).
    """
    try:  # noqa: PLC0415 — import perezoso: `--revisar` no necesita la base de datos
        import content_manager
        import database
        if not database.DB_PATH.exists():
            return []
        filas = database.list_content(limit=40)
    except Exception:  # noqa: BLE001 — sin BD el planificador sigue, solo pierde una red
        return []
    salida: list[dict] = []
    for fila in filas:
        if str(fila.get("tipo")) != "video":
            continue
        if str(fila.get("estado")) in ("descartado", "publicado"):
            continue
        plan = (content_manager.leer_socio(fila.get("nota")) or {}).get("plan")
        if not isinstance(plan, dict) or not all(c in plan for c in CAMPOS):
            continue
        salida.append({**plan, "n": f"cola#{fila.get('id')}",
                       "texto_gancho": str(fila.get("gancho") or "")})
    return salida


def previas_para_plan() -> list[dict]:
    """Todo contra lo que se compara un plan nuevo, de lo más reciente a lo más viejo.

    Tres sitios, porque un reel puede estar en cualquiera de ellos: encolado sin renderizar,
    escrito a mano en `guiones.json`, o ya anotado en el log. Durante un tiempo solo se miró
    el último, y los otros dos fueron puntos ciegos.
    """
    yaRegistrados = leer_log()
    vistos = {tuple(str(p.get(c, "")) for c in CAMPOS) for p in yaRegistrados}
    extra = [p for p in planes_en_cola()
             if tuple(str(p.get(c, "")) for c in CAMPOS) not in vistos]
    return extra + yaRegistrados


def escribir_entrada(plan: dict, nicho: str, texto_gancho: str, content_id: int | None = None) -> int:
    """Anota el reel al final del log y devuelve su número. No duplica si esa pieza ya figura."""
    previas = leer_log()
    if content_id is not None:
        pieza_str = str(content_id)
        for previa in previas:
            if str(previa.get("pieza", "")) == pieza_str:
                try:
                    return int(previa.get("n") or len(previas))
                except ValueError:
                    return len(previas)
    numero = len(previas) + 1
    if not LOG.exists():
        LOG.write_text(CABECERA, encoding="utf-8")
    fila = ("| {n} | {f} | {formato} | {publico} | {estructura} | {narrador} | {gancho} | "
            "{visual} | {ritmo} | {cierre} | {nicho} | {pieza} | {g} |\n").format(
        n=numero, f=date.today().isoformat(), nicho=nicho or "—",
        pieza=content_id if content_id else "—",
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


def material_de(formato: str | None) -> str:
    """Material físico que verá el espectador (`papel`, `foto`, `tecnico`, `imprenta`, `pantalla`)."""
    return MATERIAL_DE_FORMATO.get(str(formato or "").strip(), "")


def validar(plan: dict, previas: list[dict], *, con_cuota: bool = True) -> list[str]:
    """Motivos por los que este plan NO puede salir. Vacío = puede salir.

    `con_cuota=False` deja solo las reglas duras (mínimo 3 ejes distintos, no repetir
    combinación, y nunca dos reels seguidos con el mismo material o la misma hoja clara).
    """
    motivos: list[str] = []
    for campo in CAMPOS:
        valor = str(plan.get(campo, ""))
        permitidos = (FORMATOS if campo == "formato" else PUBLICOS if campo == "publico" else VALORES[campo])
        if valor not in permitidos:
            motivos.append(f"{campo} inválido: {valor!r}")
    if motivos:
        return motivos
    fmt = str(plan["formato"])
    mat = material_de(fmt)
    if previas:
        cambian = ejes_que_cambian(plan, previas[0])
        if len(cambian) < MIN_EJES_QUE_CAMBIAN:
            motivos.append(
                f"solo cambian {len(cambian)} ejes contra el reel anterior "
                f"({', '.join(cambian) or 'ninguno'}); hacen falta {MIN_EJES_QUE_CAMBIAN}")
        fmt_prev = str(previas[0].get("formato", ""))
        mat_prev = material_de(fmt_prev)
        if fmt == fmt_prev:
            motivos.append(f"repite el mismo formato seguido ({fmt})")
        elif mat and mat == mat_prev:
            motivos.append(f"repite el mismo material seguido ({mat}: {fmt_prev} -> {fmt})")
        elif fmt in SOPORTE_CLARO and fmt_prev in SOPORTE_CLARO:
            motivos.append(f"dos hojas claras seguidas ({fmt_prev} -> {fmt}); alternar con piel oscura")
    for previa in previas[:VENTANA]:
        n = coincidencias(plan, previa)
        if n > MAX_COINCIDENCIAS:
            motivos.append(f"coincide en {n} campos con el reel #{previa.get('n', '?')}")
    if not con_cuota:
        return motivos
    # En cuota: además no repetir el mismo material en los últimos 2 reels (deja respirar el feed).
    if mat and len(previas) >= 2 and material_de(previas[1].get("formato")) == mat:
        motivos.append(f"material={mat!r} ya salió hace 2 reels ({previas[1].get('formato')})")
    # cuota por eje: que no se acumule el mismo valor aunque la combinación sea nueva
    for campo in CAMPOS:
        ventana, tope = _cuota(campo)
        usadas = sum(1 for p in previas[:ventana] if str(p.get(campo, "")) == str(plan[campo]))
        if usadas >= tope:
            motivos.append(f"{campo}={plan[campo]!r} ya salió {usadas} veces en los últimos {ventana}")
    # el par que el ojo reconoce primero: mismo visual con el mismo ritmo
    par = (plan["visual"], plan["ritmo"])
    for previa in previas[:VENTANA_PAR]:
        if (previa.get("visual"), previa.get("ritmo")) == par:
            motivos.append(f"mismo visual+ritmo que el reel #{previa.get('n', '?')} ({par[0]}/{par[1]})")
            break
    return motivos


def _desempatar(candidatos: list[dict], rng: random.Random) -> dict:
    """Entre planes YA válidos, se queda con el que mejor ha funcionado. Con dos frenos.

    1. Solo si `reel_aprendizaje` tiene muestra de verdad. Sin muestra devuelve {} y aquí se
       elige al azar, que es lo correcto cuando no se sabe nada.
    2. Cuota de exploración (`ciclo-insights.md` §5): una de cada cuatro veces se elige al azar
       aunque haya un ganador claro. Sin esto el motor encuentra un plan que sirve, lo repite
       siempre, y nunca descubre el que servía el doble — y de paso vuelve el problema que
       originó todo esto: todos los reels iguales.

    Nótese lo que NO hace: no toca la cuota ni las dos reglas de la skill. Todos los
    candidatos que llegan aquí ya eran publicables; esto solo ordena entre ellos.
    """
    try:
        import reel_aprendizaje  # noqa: PLC0415 — import perezoso: `--proponer` no necesita la BD
        pesos = reel_aprendizaje.preferencias()
        exploracion = reel_aprendizaje.EXPLORACION
    except Exception:  # noqa: BLE001 — sin BD o sin métricas se elige al azar, como siempre
        pesos = {}
        exploracion = 0.25
    if not pesos or rng.random() < exploracion:
        return candidatos[0]
    def puntaje(plan: dict) -> float:
        valores = [pesos.get(f"{c}={plan[c]}") for c in CAMPOS]
        reales = [v for v in valores if v is not None]
        return sum(reales) / len(reales) if reales else 0.0
    return max(candidatos, key=puntaje)


def proponer(semilla: int | None = None, fijar: dict | None = None) -> dict:
    """Un plan que pasa las tres reglas contra el log actual.

    Primero se tiran dados unas cuantas miles de veces, que con 162.000 combinaciones acierta
    enseguida. Solo si eso falla se recorre el espacio entero en orden aleatorio, que es caro
    pero da una respuesta definitiva: o sale un plan, o de verdad no queda ninguno libre y hay
    que ampliar los ejes en vez de devolver un reel repetido.
    """
    previas = previas_para_plan()
    rng = random.Random(semilla)
    # `fijar` sirve para pedir un eje concreto: probar un cromo que nunca se ha renderizado,
    # o usar el que enseñó una referencia nueva. El resto del plan se busca alrededor, con
    # las mismas reglas: fijar un eje no es saltarse la cuota.
    fijar = {k: v for k, v in (fijar or {}).items() if k in CAMPOS}
    opciones = [
        (fijar[c],) if c in fijar
        else (FORMATOS if c == "formato" else PUBLICOS if c == "publico" else VALORES[c])
        for c in CAMPOS
    ]

    # Dos pasadas: primero con la cuota, y si el espacio se cerró, sin ella. El piloto
    # automático no se puede quedar sin reel por una regla de estilo; lo que sí se queda es
    # el aviso, para saber que toca ampliar los ejes.
    for con_cuota in (True, False):
        candidatos: list[dict] = []
        for _ in range(6000):
            plan = dict(zip(CAMPOS, [rng.choice(o) for o in opciones]))
            if validar(plan, previas, con_cuota=con_cuota):
                continue
            candidatos.append(plan)
            # Se juntan unos cuantos VÁLIDOS antes de elegir, para que el aprendizaje tenga
            # entre qué desempatar. Si no hay nada aprendido todavía, se queda el primero y
            # esto cuesta lo mismo que antes.
            if len(candidatos) >= 24:
                break
        if candidatos:
            elegido = _desempatar(candidatos, rng)
            return {**elegido, "_relajado": "sin cuota"} if not con_cuota else elegido
        combinaciones = list(itertools.product(*opciones))
        rng.shuffle(combinaciones)
        for combo in combinaciones:
            plan = dict(zip(CAMPOS, combo))
            if not validar(plan, previas, con_cuota=con_cuota):
                return {**plan, "_relajado": "sin cuota"} if not con_cuota else plan
    raise RuntimeError(
        "no queda ninguna combinación libre ni relajando la cuota: toca ampliar los ejes "
        "(más visuales en src/socio/cromo.tsx, o más vistas en src/socio/vistas.tsx)")


def proponer_varios(n: int, semilla: int | None = None) -> list[dict]:
    """`n` planes para una misma tanda, encadenados entre sí.

    Hace falta porque el log solo se escribe cuando un reel se RENDERIZA, y un plan diario
    propone dos reels antes de renderizar ninguno: sin encadenar, los dos saldrían con el
    mismo plan y el día entero tendría dos veces el mismo video.
    """
    original = previas_para_plan
    previas = original()
    globals()["previas_para_plan"] = lambda: previas
    try:
        salida = []
        for i in range(max(0, n)):
            plan = proponer(None if semilla is None else semilla + i)
            plan.pop("_relajado", None)
            salida.append(plan)
            previas = [{**plan, "n": "?", "texto_gancho": ""}, *previas]
            globals()["previas_para_plan"] = lambda: previas
        return salida
    finally:
        globals()["previas_para_plan"] = original


# ------------------------------------------------------------------ el gancho, en palabras

# El plan puede ser nuevo y el reel sonar igual: con ocho nichos que duelen por lo mismo
# ("nadie contesta", "el taller adivinó", "la foto está borrosa"), las PALABRAS se repiten
# mucho antes que el formato. Esto compara el gancho nuevo contra los anteriores del log.
_VACIAS = {
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "al", "a", "en", "y",
    "o", "que", "se", "le", "les", "lo", "su", "sus", "por", "para", "con", "sin", "es", "son",
    "no", "ya", "te", "tu", "tus", "me", "mi", "esa", "ese", "esto", "esta", "como", "mas",
}
# 0,5 dejaba pasar lo que Raymond llamó "cambiarle las palabras a un trabajo prestado": el
# 30-nov el cerebro escribió «¿Por qué ese apartamento vacío lleva meses sin una sola oferta?»
# teniendo delante, y con la orden de no parecerse, «La foto del apartamento vacío es lo
# primero que ve el interesado». Comparten la IDEA y el objeto, pero solo dos palabras con
# contenido de nueve: 0,22 de parecido. Por debajo del umbral, y aun así es el mismo reel.
MAX_PARECIDO_GANCHO = 0.38


def _palabras(texto: str) -> set[str]:
    limpio = (texto or "").lower()
    limpio = limpio.translate(str.maketrans("áéíóúüñ", "aeiouun"))
    return {w for w in re.findall(r"[a-z0-9]+", limpio) if len(w) > 2 and w not in _VACIAS}


def ya_registrado(texto: str, previas: list[dict]) -> dict | None:
    """La entrada del log que es ESTE mismo reel (no uno parecido), o None."""
    # El log guarda el gancho recortado a 70 caracteres, así que comparar los conjuntos de
    # palabras completos daba falso negativo en los ganchos largos y el mismo reel parecía uno
    # nuevo que rompía todas las reglas. Basta con que lo guardado esté contenido en lo nuevo.
    nuevas = _palabras(texto)
    if not nuevas:
        return None
    for previa in previas:
        guardado = previa.get("texto_gancho", "")
        viejas = _palabras(guardado)
        # La última palabra de lo guardado puede venir partida por el recorte de 70 caracteres
        # ("terminan" quedó en "termina"), así que no cuenta para la comparación.
        if guardado and not guardado.endswith((" ", ".", "?", "!")):
            viejas -= {_palabras(guardado.split()[-1]).pop()} if guardado.split() and _palabras(guardado.split()[-1]) else set()
        if viejas and viejas <= nuevas:
            return previa
    return None


def _bigramas(texto: str) -> set[tuple[str, str]]:
    """Pares de palabras con contenido SEGUIDAS, saltándose las vacías.

    Es la huella de la idea, no de la frase. «apartamento vacío» aparece igual en los dos
    ganchos del ejemplo de arriba aunque el resto cambie entero, y dos ganchos que comparten
    un par así son el mismo reel escrito de otra manera. El Jaccard no lo veía porque mide
    cuántas palabras comparten, no CUÁLES ni en qué orden.
    """
    limpio = (texto or "").lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))
    palabras = [w for w in re.findall(r"[a-z0-9]+", limpio) if len(w) > 2 and w not in _VACIAS]
    return {(a, b) for a, b in zip(palabras, palabras[1:])}


def parecido_a_alguno(texto: str, anteriores: list[str]) -> str:
    """'' si el gancho es nuevo; si no, a cuál se parece y por qué.

    Dos redes, porque una sola se esquiva: el parecido por palabras (Jaccard) pilla el mismo
    gancho reordenado, y el par de palabras seguidas pilla el mismo gancho reescrito.
    """
    nuevas = _palabras(texto)
    bi_nuevo = _bigramas(texto)
    for previo in anteriores:
        if not previo:
            continue
        viejas = _palabras(previo)
        if viejas and nuevas:
            parecido = len(nuevas & viejas) / len(nuevas | viejas)
            if parecido > MAX_PARECIDO_GANCHO:
                return f"se parece un {parecido:.0%} a un gancho ya usado: {previo!r}"
        comunes = bi_nuevo & _bigramas(previo)
        if comunes:
            par = " ".join(sorted(comunes)[0])
            return (f"repite la idea {par!r} de un gancho ya usado: {previo!r}. "
                    "Cambiar las palabras de alrededor no lo hace nuevo: cambia la IDEA.")
    return ""


def gancho_repetido(texto: str, previas: list[dict], ventana: int = 20) -> str:
    """'' si el gancho es nuevo; si no, cuál se le parece y cuánto.

    Se compara por palabras con contenido (Jaccard), no por la frase literal: "nadie te
    contestó el domingo" y "el domingo nadie contestó" son el mismo gancho con otro orden.
    """
    if len(_palabras(texto)) < 3:
        return ""
    for previa in previas[:ventana]:
        motivo = parecido_a_alguno(texto, [previa.get("texto_gancho", "")])
        if motivo:
            return f"el gancho #{previa.get('n', '?')} {motivo}"
    return ""


# ------------------------------------------------------------------ guiones guardados

def cargar_guiones() -> dict:
    return json.loads(GUIONES.read_text(encoding="utf-8"))


def escritos_a_mano() -> list[dict]:
    """Nicho y gancho de cada guion de `guiones.json`.

    Existe por un agujero que encontró Raymond el 30-nov: un guion escrito a mano vive en
    `guiones.json` (de ahí lo lee el motor de video) y NO entra en `content_queue` hasta que
    se renderiza. Las dos defensas anti-repetición del cerebro leen solo la cola, así que
    para Lui esos guiones son invisibles y puede escribir el mismo reel sin enterarse — pasó
    con el del apartamento vacío. Esto los hace visibles desde que se escriben.
    """
    try:
        guiones = cargar_guiones()
    except Exception:  # noqa: BLE001 — sin guiones el cerebro sigue, solo pierde una red
        return []
    salida = []
    for clave, g in guiones.items():
        bloques = g.get("bloques") or []
        salida.append({
            "clave": clave,
            "nicho": str(g.get("nicho") or "").strip().lower(),
            "gancho": str(bloques[0].get("voz", "")).strip() if bloques else "",
        })
    return [x for x in salida if x["gancho"]]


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
    previas = leer_log()
    primera_voz = bloques[0].get("voz", "") if bloques else ""
    repetido = gancho_repetido(primera_voz, previas)
    if repetido:
        fallos.append(repetido)
    # El presupuesto de duración solo se le exige a un guion NUEVO. Un guion que ya está en el
    # log es una pieza ya locutada y renderizada (en cola o publicada): rechazarla aquí no la
    # acorta, solo bloquearía un `repiel_reels.py` que es seguro. Los seis primeros se quedan
    # como están a propósito.
    if not ya_registrado(primera_voz, previas):
        fallos += [f"presupuesto: {m}"
                   for m in revisar_presupuesto(g.get("plan", {}).get("ritmo"),
                                                [b.get("voz", "") for b in bloques])]
    # Que cada escena se pueda DIBUJAR y que el plan no quede de adorno.
    #
    # Esto ya se le exigía al cerebro (`reel_visual.construir_visuales`) y no a los guiones
    # escritos a mano, que entraban directos a `guiones.json`. Es justo al revés de como
    # tenía que ser: el guion a mano es el que nadie valida dos veces. Comprueba lo mismo —
    # que la vista existe, que trae los campos que necesita, que la animación es un verbo
    # del vocabulario y que al menos la mitad de los bloques salen de la familia que pidió el
    # eje `visual`, porque si no el plan de seis ejes sería decorativo.
    sys.path.insert(0, str(RAIZ / "scripts"))
    import reel_visual  # noqa: PLC0415
    for i, b in enumerate(bloques):
        try:
            reel_visual.normalizar_plano(b, i)
        except reel_visual.VisualInvalido as e:
            fallos.append(f"escena: {e}")
    familia = reel_visual.FAMILIA_VISUAL.get(g.get("plan", {}).get("visual", ""), ())
    if familia and bloques:
        dentro = sum(1 for b in bloques if isinstance(b.get("ve"), dict) and b["ve"].get("k") in familia)
        if dentro * 2 < len(bloques):
            fallos.append(
                f"el plan pide visual {g['plan']['visual']!r} ({', '.join(familia)}) y solo "
                f"{dentro} de {len(bloques)} bloques lo usan: el plan quedaría de adorno")

    # la guarda de precios, sobre la voz Y sobre lo que se lee en pantalla
    import sales_agent  # noqa: PLC0415 — se importa aquí para no exigirlo en un --proponer
    motivos = sales_agent.revisar_guarda_precios(*textos_del_guion(g))
    fallos += [f"guarda de precios: {m}" for m in motivos]
    return fallos


# ------------------------------------------------------------------ línea de comandos

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Planificador y registro de reels de El Socio.")
    ap.add_argument("--proponer", action="store_true", help="Propone un plan válido contra el log.")
    ap.add_argument("--semilla", type=int, default=None)
    ap.add_argument("--fijar", nargs="*", default=[], metavar="campo=valor",
                    help="Fuerza un eje (p. ej. --fijar visual=partido). El resto se busca alrededor.")
    ap.add_argument("--revisar", nargs="*", help="Claves de guiones de guiones.json a validar.")
    ap.add_argument("--registrar", help="Clave del guion a anotar en reels_log.md.")
    args = ap.parse_args(argv)

    if args.proponer:
        fijar = dict(f.split("=", 1) for f in args.fijar if "=" in f)
        plan = proponer(args.semilla, fijar)
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    if args.revisar is not None:
        guiones = cargar_guiones()
        claves = args.revisar or list(guiones)
        previas = leer_log()
        malos = 0
        # Los guiones de la tanda que YA están en el log no se encadenan como si fueran
        # nuevos: ya salieron por `previas`, y contarlos dos veces disparaba las cuotas
        # («gancho='polemica' ya salió 2 veces») en un `--revisar` sin argumentos, que revisa
        # los ocho de golpe. Solo encadena lo que de verdad va a entrar al log después.
        nuevas = [c for c in claves
                  if guiones.get(c) and not ya_registrado(guiones[c]["bloques"][0]["voz"], previas)]
        for i, clave in enumerate(claves):
            g = guiones.get(clave)
            if not g:
                print(f"✗ {clave}: no existe en guiones.json")
                malos += 1
                continue
            registrado = ya_registrado(g["bloques"][0]["voz"], previas)
            if registrado:
                print(f"• {clave}: ya está en el log como reel #{registrado['n']} "
                      f"({registrado['fecha']}) — nada que validar")
                continue
            fallos = revisar_guion(clave, g)
            # contra el log Y contra los guiones anteriores de esta misma tanda
            anteriores = [c for c in nuevas[:nuevas.index(clave)]] if clave in nuevas else []
            contexto = [{**guiones[c]["plan"]} for c in anteriores][::-1] + previas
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
