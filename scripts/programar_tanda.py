#!/usr/bin/env python3
"""Mete una tanda de reels ya renderizados en la cola, en orden, con su día.

    python3 scripts/programar_tanda.py            # programa y deja todo listo
    python3 scripts/programar_tanda.py --dry-run  # dice qué haría, sin tocar la BD

Para qué existe: las seis muestras se renderizaron fuera del pipeline (`generar_reel_socio.py`),
así que la base de datos no las conoce y el publicador no las ve. Esto las encola como piezas
de verdad —con su caption, su plan y su storyboard— para que salgan solas.

Cómo se reparte en dos días sin inventar un campo de fecha: el publicador ya elige **la más
antigua con cupo** y alterna el tipo contra la última publicada. Encolando en el orden
R1 R2 R3 · Historia A · R4 R5 R6 · Historia B, con el mix en 3 Reels + 1 Historia al día, el
primer día salen los tres primeros reels y una historia, y el segundo los otros tres y la otra.
La excepción de mix y la pausa del cerebro **caducan solas por fecha**: nadie tiene que
acordarse de volver atrás.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import content_manager
import database
import reel_plan

OUT = RAIZ / "redes" / "video-logo" / "out"

# Los seis reels, en el orden en que Raymond los quiere ver salir.
# El caption es lo que se lee en Instagram: ni cifras de dinero, ni "link en bio", ni pedir like.
TANDA: list[dict] = [
    {
        "clave": "b2b", "archivo": "socio_b2b.mp4",
        "caption": (
            "Cuarenta y ocho horas es lo que tarda una empresa mediana en responderle a alguien "
            "que pidió información.\n"
            "Para entonces esa persona ya le escribió a otros dos, y el negocio se lo llevó el que "
            "contestó primero.\n"
            "Si tienes un canal de entrada que nadie mira los fines de semana, cuéntamelo por "
            "mensaje directo."
        ),
    },
    {
        "clave": "primera", "archivo": "socio_primera.mp4",
        "caption": (
            "Catorce notas de voz, y el lote entero salió corto.\n"
            "No fue culpa del taller: nunca le mandé una hoja con las medidas.\n"
            "Si mandas a confeccionar por audio, escríbeme y te muestro cómo se ve una ficha "
            "que no deja nada a la imaginación."
        ),
    },
    {
        "clave": "demo", "archivo": "socio_demo.mp4",
        "caption": (
            "A las once y media de la noche alguien preguntó por una cita.\n"
            "Lo leíste el lunes. Ya había reservado en otro lado.\n"
            "No te faltan clientes: te falta quién conteste. Escríbeme y te muestro cómo se ve "
            "contestando y agendando solo."
        ),
    },
    {
        "clave": "comparativo", "archivo": "socio_comparativo.mp4",
        "caption": (
            "Dos carpinteros, la misma madera y el mismo taller. Uno rehace puertas y el otro "
            "entrega el día que dijo.\n"
            "La diferencia no está en la mano: está en que el segundo enseña lo que va a entregar "
            "antes de cortar.\n"
            "¿Cuántas rehiciste este año?"
        ),
    },
    {
        "clave": "caso", "archivo": "socio_caso.mp4",
        "caption": (
            "Le armé el catálogo a una tienda con las fotos que ya tenía.\n"
            "El problema no era la cámara: era que cada producto estaba sobre un fondo distinto.\n"
            "Mismo inventario, otro catálogo. Si el tuyo se ve así, escríbeme."
        ),
    },
    {
        "clave": "errores", "archivo": "socio_errores.mp4",
        "caption": (
            "El pedido no se pierde en la visita. Se pierde en el mensaje.\n"
            "Archivo del año pasado, respuesta tarde y el pedido armado a mano: las tres salen "
            "de lo mismo.\n"
            "Un catálogo que se actualiza desde tu propia lista no envejece."
        ),
    },
]

# Una historia por día, atada al hilo de los tres reels de ese día.
HISTORIAS = [
    {
        "gancho": "Lo que se pierde no se pierde en la venta.",
        "subtexto": "Se pierde en el mensaje que nadie contestó y en la medida que nadie escribió.",
        "nicho": "general",
    },
    {
        "gancho": "Casi nadie necesita más. Necesita ordenar lo que ya tiene.",
        "subtexto": "La foto que ya tomaste, el plano que ya hiciste, la lista que ya existe.",
        "nicho": "general",
    },
]

MIX_EXCEPCION = {"video": 3, "historia": 1, "post": 0, "carrusel": 0}


def _encolar_reel(entrada: dict, guion: dict, *, dry_run: bool) -> int | None:
    archivo = OUT / entrada["archivo"]
    if not archivo.exists():
        print(f"  ✗ falta el mp4: {archivo.name}")
        return None
    bloques = guion["bloques"]
    datos = dict(
        tipo="video",
        gancho=bloques[0]["voz"],
        # El guion lleva los bloques y el cierre hablado, como espera el motor `socio`.
        guion="\n".join(b["voz"] for b in bloques[1:]),
        caption=entrada["caption"],
        nicho=guion.get("nicho", ""),
        nota=f"muestra renderizada a mano ({entrada['clave']})",
        formato="socio",
        # El storyboard completo, no un resumen: si algún día hay que volver a renderizar
        # la pieza desde la BD, tiene que poder hacerse sin volver a guiones.json.
        planos=[{"ve": b["ve"], "anim": b["anim"], "marca": b.get("marca", "")} for b in bloques],
        socio={"plan": guion["plan"], "remate": guion["remate"]},
    )
    if dry_run:
        print(f"  · encolaría {entrada['clave']:12} {archivo.name}")
        return None
    # La guarda corre igual que con cualquier pieza: el caption es texto nuevo.
    content_id = int(content_manager.encolar(**datos)["id"])
    # Ya está renderizado: pasa directo a `generado` apuntando al mp4 que existe.
    database.update_content(content_id, estado="generado", archivo=str(archivo))
    print(f"  ✓ reel #{content_id:>3}  {entrada['clave']:12} {archivo.name}")
    return content_id


def _encolar_historia(h: dict, n: int, *, dry_run: bool) -> int | None:
    if dry_run:
        print(f"  · encolaría historia {n}: «{h['gancho']}»")
        return None
    content_id = int(content_manager.encolar(
        tipo="historia", gancho=h["gancho"], guion=h["subtexto"],
        caption="Responde esta historia con tu caso", nicho=h["nicho"],
        nota=f"historia del día {n} de la tanda")["id"])
    res = content_manager.generar(content_id)
    estado = "✓" if res.get("generado") else f"✗ {res.get('error', '')[:60]}"
    print(f"  {estado} historia #{content_id}: «{h['gancho']}»")
    return content_id


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Programa la tanda de muestras de El Socio.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--desde", default="", help="Primer día de publicación (por defecto, mañana).")
    args = ap.parse_args(argv)

    dia1 = date.fromisoformat(args.desde) if args.desde else date.today() + timedelta(days=1)
    dia2 = dia1 + timedelta(days=1)
    guiones = reel_plan.cargar_guiones()

    print(f"Tanda de 6 reels + 2 historias · día 1 = {dia1} · día 2 = {dia2}\n")
    print("Día 1 (3 reels + 1 historia):")
    ids: list[int] = []
    for entrada in TANDA[:3]:
        cid = _encolar_reel(entrada, guiones[entrada["clave"]], dry_run=args.dry_run)
        if cid:
            ids.append(cid)
    _encolar_historia(HISTORIAS[0], 1, dry_run=args.dry_run)

    print("\nDía 2 (3 reels + 1 historia):")
    for entrada in TANDA[3:]:
        cid = _encolar_reel(entrada, guiones[entrada["clave"]], dry_run=args.dry_run)
        if cid:
            ids.append(cid)
    _encolar_historia(HISTORIAS[1], 2, dry_run=args.dry_run)

    if args.dry_run:
        print("\n(dry-run: no se tocó nada)")
        return 0

    # El registro anti-repetición ya tenía las seis filas, pero sin pieza. Ahora que existen
    # en la BD se les pone el content_id: es la llave que necesita `reel_aprendizaje.py`.
    _coser_registro([e["clave"] for e in TANDA], ids, guiones)

    database.update_settings({
        # No publica nada antes del día 1, aunque el interruptor ya esté encendido.
        "ig_publicar_desde": dia1.isoformat(),
        "ig_mix_excepcion": json.dumps({**MIX_EXCEPCION, "hasta": dia2.isoformat()}),
        # El cerebro no crea nada mientras haya tanda esperando: gastaría saldo en piezas que
        # saldrían días después y metería ruido en el orden de la cola.
        "content_pausa_creacion_hasta": dia2.isoformat(),
    })
    print(f"\nNo publica nada antes del {dia1}.")
    print(f"Mix excepcional 3 Reels + 1 Historia hasta el {dia2} (caduca solo).")
    print(f"Cerebro de contenido en pausa hasta el {dia2} (caduca solo).")
    return 0


def _coser_registro(claves: list[str], ids: list[int], guiones: dict) -> None:
    """Le pone el content_id a las filas de `reels_log.md` que ya estaban escritas."""
    if not reel_plan.LOG.exists() or len(ids) != len(claves):
        return
    por_gancho = {}
    for clave, cid in zip(claves, ids):
        texto = guiones[clave]["bloques"][0]["voz"]
        por_gancho[" ".join(texto.split())[:70]] = str(cid)
    lineas = reel_plan.LOG.read_text(encoding="utf-8").splitlines()
    salida, tocadas = [], 0
    for l in lineas:
        t = l.strip()
        if t.startswith("|") and not t.startswith("| # |") and not t.startswith("|---"):
            c = [x.strip() for x in t.strip("|").split("|")]
            if len(c) >= 13 and c[11] == "—" and c[12] in por_gancho:
                c[11] = por_gancho[c[12]]
                tocadas += 1
                l = "| " + " | ".join(c) + " |"
        salida.append(l)
    reel_plan.LOG.write_text("\n".join(salida) + "\n", encoding="utf-8")
    print(f"\nreels_log.md: {tocadas} filas ahora apuntan a su pieza (llave para las métricas).")


if __name__ == "__main__":
    raise SystemExit(main())
