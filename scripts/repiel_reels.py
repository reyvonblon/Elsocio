#!/usr/bin/env python3
"""Vuelve a renderizar un reel que YA está en la cola, con la piel nueva, sin romper nada.

    python3 scripts/repiel_reels.py errores caso comparativo

Por qué no vale `redes/generar_reel_socio.py` para esto. Ese script es para reels NUEVOS y
hace dos cosas que aquí harían daño:

  1. Escribe en `reels_log.md` una entrada nueva. Estos reels ya están anotados (son el #1 al
     #6): volver a anotarlos metería seis duplicados en el registro anti-repetición y a partir
     de ahí el planificador creería que esos planes se usaron el doble de veces.
  2. Renderiza DIRECTAMENTE sobre `out/socio_<clave>.mp4`, que es el archivo exacto que el
     orquestador (`com.elsocio.cerebro`, cada 15 min) le pasa a Instagram. Un render dura
     25-30 minutos en este Mac: si la pieza le toca publicar a mitad, Meta recibe un mp4 a
     medio escribir.

Aquí: se renderiza a un nombre temporal y el archivo definitivo solo se pisa al final, de un
golpe (`os.replace`, atómico), y únicamente si la pieza SIGUE en estado `generado`. Si mientras
tanto se publicó, el temporal se queda donde está y se avisa — una pieza ya publicada no se
toca, porque su mp4 es el que Instagram tiene enlazado.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "redes"))

import database  # noqa: E402
import reel_plan  # noqa: E402
from generar_reel_socio import props_de  # noqa: E402

GENERAR = RAIZ / "redes" / "generar_video.sh"
SALIDA = RAIZ / "redes" / "video-logo" / "out"


def pieza_de(mp4: Path) -> dict | None:
    """La fila de `content_queue` cuyo `archivo` es este mp4."""
    for fila in database.list_content(limit=200):
        if str(fila.get("archivo") or "").strip() == str(mp4):
            return fila
    return None


def repiel(clave: str, guiones: dict) -> bool:
    guion = guiones.get(clave)
    if not guion:
        print(f"✗ {clave}: no existe en guiones.json")
        return False

    # Se revisa el guion (escenas vacías, guarda de precios, textos prohibidos) pero NO las
    # reglas anti-repetición: este reel ya pasó por ellas cuando se creó y ya está en el log.
    fallos = reel_plan.revisar_guion(clave, guion)
    fallos = [f for f in fallos if "el gancho se parece" not in f]
    if fallos:
        print(f"✗ {clave} no puede salir:\n  - " + "\n  - ".join(fallos))
        return False

    final = SALIDA / f"socio_{clave}.mp4"
    pieza = pieza_de(final)
    if pieza and str(pieza.get("estado")) != "generado":
        print(f"• {clave}: la pieza #{pieza['id']} ya está {pieza['estado']} — no se toca")
        return True

    temporal = f"socio_{clave}__piel"
    plan = guion["plan"]
    print(f"\n=== {clave} · {plan['formato']} · {plan['visual']} · ritmo {plan['ritmo']} "
          f"· pieza #{pieza['id'] if pieza else '?'} ===")
    proc = subprocess.run(
        [str(GENERAR), "--reel", json.dumps(props_de(guion), ensure_ascii=False), temporal],
        env={**os.environ, "REEL_MOTOR": "ReelSocio"}, text=True,
    )
    nuevo = SALIDA / f"{temporal}.mp4"
    if proc.returncode != 0 or not nuevo.exists() or nuevo.stat().st_size < 100_000:
        print(f"✗ {clave}: el render falló (código {proc.returncode})")
        return False

    # Se vuelve a mirar el estado AHORA, no el de hace media hora: el orquestador ha tenido
    # dos vueltas para publicar esta pieza mientras se renderizaba.
    pieza = pieza_de(final)
    if pieza and str(pieza.get("estado")) != "generado":
        print(f"⚠ {clave}: la pieza #{pieza['id']} se publicó durante el render. "
              f"El mp4 nuevo queda sin usar en {nuevo} y el publicado NO se toca.")
        return True

    os.replace(nuevo, final)
    print(f"✓ {clave}: {final} ({final.stat().st_size // 1024} KB)")
    return True


def main(argv: list[str]) -> int:
    guiones = reel_plan.cargar_guiones()
    claves = argv or list(guiones)
    malos = [c for c in claves if not repiel(c, guiones)]
    if malos:
        print("\nfallaron: " + ", ".join(malos))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
