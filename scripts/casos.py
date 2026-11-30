#!/usr/bin/env python3
"""Banco de casos reales: el material del que Lui saca los reels de prueba.

Por qué existe. El motor ya tenía un formato `caso` en la rotación de ocho (el reel #28 salió
así), pero no tenía de dónde sacar un caso: se inventaba un taller genérico. Un caso inventado
no convierte y además se cae en la primera conversación de venta. Esto le da a Lui el trabajo
que SÍ se hizo —el libro en Amazon, la app que ordena archivos, las historias del bar, la serie
animada— y le impide repetirlo.

Las tres reglas, en código y no en el prompt:

  1. **Un ángulo se usa UNA vez y no vuelve.** Eso es el "sin repetir" de verdad: no basta con
     cambiar el nicho ni con reescribir la misma frase, porque el caso es el mismo y el
     espectador lo reconoce. Cuando se agotan los ángulos de un caso, ese caso descansa hasta
     que alguien le escriba uno nuevo en su archivo.
  2. **Dos reels de caso seguidos no salen del mismo caso.** Aunque le queden ángulos.
  3. **Sin permiso escrito no sale el nombre.** `permiso: no` significa que el nombre real del
     cliente y las palabras de su lista `prohibido` NO pueden aparecer ni en la voz ni en
     pantalla. La guarda revisa los dos sitios, igual que la de precios: lo que se lee quemado
     en el video es tan público como lo que se oye.

Y una regla que no es negociable: **aquí solo entra trabajo que se hizo de verdad**. Si el
banco se queda sin ángulos, Lui NO inventa un caso: dice que no hay y escribe otro formato.

Uso:
    python3 scripts/casos.py --listar              # qué hay y cuántos ángulos quedan
    python3 scripts/casos.py --proponer            # el siguiente caso+ángulo válido
    python3 scripts/casos.py --revisar libro-amazon "texto a revisar"
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CASOS_DIR = RAIZ / "casos"
LOG = RAIZ / "casos_log.md"

# Los campos que el código necesita de cada archivo. Si falta uno, el caso no se carga: es
# mejor quedarse sin caso que publicar uno a medias.
OBLIGATORIOS = ("clave", "permiso", "nombre_real", "como_se_dice", "nicho", "que_cambio", "ve")

CABECERA = """# Registro de casos usados — El Socio

Lo mantiene `scripts/casos.py`. **No editar la tabla a mano**: es lo que impide que dos reels
cuenten el mismo caso con el mismo ángulo.

Un ángulo se usa UNA vez y no vuelve. Dos reels de caso seguidos no salen del mismo caso. Los
ángulos nuevos se escriben en el bloque ` ```angulos ``` ` del archivo del caso, en `casos/`.

| # | Fecha | Caso | Ángulo | Pieza |
|---|-------|------|--------|-------|
"""


class SinCasos(Exception):
    """No queda ningún caso con ángulos sin usar. No se inventa: se cambia de formato."""


# ------------------------------------------------------------------ leer los archivos

def _bloque(texto: str, nombre: str) -> str:
    m = re.search(rf"```{nombre}\s*\n(.*?)```", texto, re.S)
    return m.group(1) if m else ""


def _parsear(ruta: Path) -> dict | None:
    texto = ruta.read_text(encoding="utf-8")
    campos: dict = {}
    for linea in _bloque(texto, "caso").splitlines():
        if ":" not in linea or linea.strip().startswith("#"):
            continue
        k, v = linea.split(":", 1)
        campos[k.strip()] = v.strip()
    if any(not campos.get(c) for c in OBLIGATORIOS):
        return None
    campos["ve"] = [p.strip() for p in campos.get("ve", "").split(",") if p.strip()]
    campos["prohibido"] = [p.strip() for p in campos.get("prohibido", "").split(",") if p.strip()]
    campos["permiso"] = campos["permiso"].strip().lower() in ("si", "sí", "1", "true")
    angulos: dict[str, str] = {}
    for linea in _bloque(texto, "angulos").splitlines():
        if "|" not in linea:
            continue
        clave, frase = linea.split("|", 1)
        if clave.strip() and frase.strip():
            angulos[clave.strip()] = frase.strip()
    if not angulos:
        return None
    campos["angulos"] = angulos
    # Relativa cuando el caso vive en el proyecto; absoluta si no (las pruebas usan un banco
    # temporal fuera de la raíz y `relative_to` reventaba ahí).
    try:
        campos["archivo"] = str(ruta.relative_to(RAIZ))
    except ValueError:
        campos["archivo"] = str(ruta)
    return campos


def cargar() -> dict:
    """Los casos del banco, por clave. Los que están a medias se quedan fuera."""
    casos: dict = {}
    if not CASOS_DIR.exists():
        return casos
    for ruta in sorted(CASOS_DIR.glob("*.md")):
        if ruta.name.startswith("_"):
            continue
        caso = _parsear(ruta)
        if caso:
            casos[caso["clave"]] = caso
    return casos


# ------------------------------------------------------------------ el registro

def leer_log() -> list[dict]:
    """Las entradas del log, de la más nueva a la más vieja."""
    if not LOG.exists():
        return []
    filas: list[dict] = []
    for linea in LOG.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea.startswith("|") or linea.startswith("|---") or "Ángulo" in linea:
            continue
        celdas = [c.strip() for c in linea.strip("|").split("|")]
        if len(celdas) < 5:
            continue
        filas.append({"n": celdas[0], "fecha": celdas[1], "caso": celdas[2],
                      "angulo": celdas[3], "pieza": celdas[4]})
    return filas[::-1]


def registrar(caso: str, angulo: str, pieza: str | int | None = None) -> None:
    previas = leer_log()
    n = len(previas) + 1
    if not LOG.exists():
        LOG.write_text(CABECERA, encoding="utf-8")
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"| {n} | {date.today().isoformat()} | {caso} | {angulo} | {pieza or '-'} |\n")


def usados(previas: list[dict] | None = None) -> set[tuple[str, str]]:
    return {(p["caso"], p["angulo"]) for p in (previas if previas is not None else leer_log())}


def disponibles(previas: list[dict] | None = None) -> dict[str, list[str]]:
    """Qué ángulos le quedan a cada caso. Un caso sin ángulos libres no aparece."""
    ya = usados(previas)
    libres: dict[str, list[str]] = {}
    for clave, caso in cargar().items():
        quedan = [a for a in caso["angulos"] if (clave, a) not in ya]
        if quedan:
            libres[clave] = quedan
    return libres


# ------------------------------------------------------------------ elegir

def elegir(previas: list[dict] | None = None, nicho: str | None = None,
           semilla: int | None = None) -> dict:
    """El siguiente caso + ángulo. `SinCasos` si no queda ninguno (no se inventa)."""
    previas = leer_log() if previas is None else previas
    libres = disponibles(previas)
    if not libres:
        raise SinCasos(
            "todos los ángulos de todos los casos ya se usaron: escribe ángulos nuevos en "
            "`casos/*.md` o agrega un caso. No se inventa un caso que no pasó.")

    casos = cargar()
    candidatos = dict(libres)
    # Regla 2: dos reels de caso seguidos no salen del mismo caso.
    ultimo = previas[0]["caso"] if previas else None
    if ultimo and len(candidatos) > 1:
        candidatos.pop(ultimo, None)
    # Si el nicho pedido coincide con el de un caso, ése tiene preferencia (pero nunca rompe la
    # regla 2: el caso de ayer sigue fuera).
    if nicho:
        preferidos = {c: a for c, a in candidatos.items() if casos[c]["nicho"] == nicho}
        candidatos = preferidos or candidatos
    # Se reparte: primero el caso al que le quedan más ángulos sin usar, para que el banco se
    # consuma parejo en vez de agotar uno y repetir los otros.
    maximo = max(len(a) for a in candidatos.values())
    empatados = sorted(c for c, a in candidatos.items() if len(a) == maximo)
    rnd = random.Random(semilla)
    clave = rnd.choice(empatados)
    angulo = rnd.choice(sorted(candidatos[clave]))
    caso = casos[clave]
    return {
        "caso": clave,
        "angulo": angulo,
        "tension": caso["angulos"][angulo],
        "como_se_dice": caso["como_se_dice"],
        "que_cambio": caso["que_cambio"],
        "nicho": caso["nicho"],
        "permiso": caso["permiso"],
        "ve": caso["ve"],
        "prohibido": caso["prohibido"],
        "quedan": len(candidatos[clave]) - 1,
    }


# ------------------------------------------------------------------ la guarda del nombre

def _normalizar(texto: str) -> str:
    sin = unicodedata.normalize("NFD", (texto or "").lower())
    return "".join(c for c in sin if unicodedata.category(c) != "Mn")


def _aparece(aguja: str, pajar: str) -> bool:
    """Busca por palabra completa, para no bloquear por un trozo dentro de otra palabra."""
    aguja = _normalizar(aguja).strip()
    if not aguja:
        return False
    patron = r"(?<![a-z0-9])" + r"\W+".join(re.escape(p) for p in aguja.split()) + r"(?![a-z0-9])"
    return re.search(patron, pajar) is not None


def revisar_textos(caso: dict | str, *textos: str) -> list[str]:
    """Motivos por los que esta pieza NO puede salir con este caso. Vacío = puede salir.

    Se revisa todo junto —la voz Y lo que queda quemado en pantalla—, igual que la guarda de
    precios: un nombre de cliente dentro de una etiqueta es tan público como dicho en voz alta.
    """
    if isinstance(caso, str):
        caso = cargar().get(caso) or {}
    if not caso:
        return []
    pajar = _normalizar(" ".join(t for t in textos if t))
    motivos: list[str] = []
    if not caso.get("permiso"):
        for parte in str(caso.get("nombre_real", "")).replace("·", ",").split(","):
            parte = parte.strip()
            if len(parte) > 2 and _aparece(parte, pajar):
                motivos.append(f"sin permiso escrito no puede salir el nombre del cliente: {parte!r}")
    for palabra in caso.get("prohibido", []):
        if _aparece(palabra, pajar):
            motivos.append(f"palabra prohibida por el caso {caso['clave']}: {palabra!r}")
    return sorted(set(motivos))


# ------------------------------------------------------------------ lo que lee Lui

def texto_para_prompt(elegido: dict) -> str:
    """El bloque que va al prompt. Todo lo que la guarda va a revisar se dice ANTES."""
    caso = cargar().get(elegido["caso"], {})
    lineas = [
        "CASO REAL para este reel (es trabajo que SÍ se hizo: no lo adornes y no inventes nada "
        "que no esté aquí):",
        f"  ángulo (la tensión que abre el reel): {elegido['tension']}",
        f"  cómo se presenta al cliente: {elegido['como_se_dice']}",
        f"  qué cambió: {elegido['que_cambio']}",
        f"  objetos que el motor sabe dibujar para este caso: {', '.join(elegido['ve'])}",
    ]
    if not elegido["permiso"]:
        lineas.append(
            "  PROHIBIDO NOMBRAR AL CLIENTE: no hay permiso escrito. Ni su nombre, ni su marca, "
            "ni el título de su producto, ni en la voz ni en pantalla. Se habla de él como dice "
            "la línea de arriba.")
    if elegido["prohibido"]:
        lineas.append(f"  palabras prohibidas en esta pieza: {', '.join(elegido['prohibido'])}")
    detalle = caso.get("archivo")
    if detalle:
        lineas.append(f"  (el caso completo está en {detalle}; no hace falta leerlo para escribir el reel)")
    lineas.append(
        "  No prometas nada que el caso no diga, no des cifras y no digas que el cliente lo "
        "hacía mal: el enemigo es el problema, nunca la persona.")
    return "\n".join(lineas)


# ------------------------------------------------------------------ línea de comandos

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Banco de casos reales de El Socio.")
    ap.add_argument("--listar", action="store_true", help="Qué casos hay y cuántos ángulos quedan.")
    ap.add_argument("--proponer", action="store_true", help="El siguiente caso + ángulo válido.")
    ap.add_argument("--semilla", type=int, default=None)
    ap.add_argument("--revisar", nargs="+", metavar="CASO TEXTO",
                    help="Pasa la guarda del nombre sobre un texto.")
    args = ap.parse_args(argv)

    if args.listar:
        casos = cargar()
        if not casos:
            print("no hay casos en `casos/`")
            return 1
        libres = disponibles()
        for clave, caso in casos.items():
            quedan = libres.get(clave, [])
            permiso = "con permiso" if caso["permiso"] else "SIN permiso (anónimo)"
            print(f"• {clave}: {len(quedan)}/{len(caso['angulos'])} ángulos libres · {permiso}")
            for a in quedan:
                print(f"    - {a}: {caso['angulos'][a]}")
        return 0

    if args.proponer:
        try:
            print(json.dumps(elegir(semilla=args.semilla), ensure_ascii=False, indent=2))
        except SinCasos as exc:
            print(f"✗ {exc}")
            return 1
        return 0

    if args.revisar:
        clave, *textos = args.revisar
        motivos = revisar_textos(clave, *textos)
        if motivos:
            for m in motivos:
                print(f"✗ {m}")
            return 1
        print("✓ pasa la guarda del caso")
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
