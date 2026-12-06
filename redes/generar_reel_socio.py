#!/usr/bin/env python3
"""Genera un reel con el motor `ReelSocio`, desde un guion de `src/socio/guiones.json`.

    python3 redes/generar_reel_socio.py b2b primera demo

Lo que hace, en orden:
  1. Valida el guion con `scripts/reel_plan.py`: ninguna escena vacía, nada de "link en bio",
     la guarda de precios sobre la voz Y sobre lo que se lee en pantalla, y las dos reglas
     anti-repetición (mínimo 3 de 6 ejes cambian; no coincidir en 6+ campos con los últimos 10).
  2. Aplana el guion a los props de Remotion. Las tres claves que lee `voice_engine.py`
     (`gancho`, `bloques`, `cierre`) salen de las frases; lo que se ve y cómo se mueve viaja
     en paralelo (`visuales`, `animaciones`, `marcas`), uno por frase.
  3. Llama a `generar_video.sh`, que ya se encarga de la voz humana (`voz_definitiva_socio`,
     Giuseppe multilingüe), el diseño sonoro a -14 LUFS, el lock de render y el mp4.
  4. Anota el reel en `reels_log.md`.

No renderiza dos reels a la vez: el lock de `generar_video.sh` los pondría en cola igual, y en
este Mac cada uno cuesta 13-20 minutos.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import reel_plan  # noqa: E402

GENERAR = RAIZ / "redes" / "generar_video.sh"
SALIDA = RAIZ / "redes" / "video-logo" / "out"


def props_de(guion: dict) -> dict:
    """Aplana el guion a los props de `ReelSocio`.

    `voice_engine.py` parte el guion en gancho / bloques / cierre para darle su prosodia de
    cuatro tiempos, y devuelve los tiempos medidos sobre el audio real. Por eso las frases
    viajan en esas tres claves y no en una lista: así cada bloque dura exactamente lo que
    dura su frase, y la animación no se despega de la voz.
    """
    bloques = guion["bloques"]
    return {
        "plan": guion["plan"],
        "nicho": guion.get("nicho", ""),
        "numero": guion.get("numero", 1),
        "remate": guion["remate"],
        "gancho": bloques[0]["voz"],
        "bloques": [b["voz"] for b in bloques[1:-1]],
        "cierre": bloques[-1]["voz"],
        "visuales": [b["ve"] for b in bloques],
        "animaciones": [b["anim"] for b in bloques],
        "marcas": [b.get("marca") for b in bloques],
    }


def generar(clave: str, guiones: dict, previas: list[dict]) -> Path:
    guion = guiones.get(clave)
    if not guion:
        raise SystemExit(f"no existe el guion {clave!r} en guiones.json")

    fallos = reel_plan.revisar_guion(clave, guion) + reel_plan.validar(guion["plan"], previas)
    if fallos:
        raise SystemExit(f"{clave} no puede salir:\n  - " + "\n  - ".join(fallos))

    props = props_de(guion)
    nombre = f"socio_{clave}"
    print(f"\n=== {clave} · {guion['plan']['formato']} · {guion['plan']['visual']} · "
          f"{guion['plan']['ritmo']} · {len(guion['bloques'])} bloques ===")
    proc = subprocess.run(
        [str(GENERAR), "--reel", json.dumps(props, ensure_ascii=False), nombre],
        env={**__import__("os").environ, "REEL_MOTOR": "ReelSocio"},
        text=True,
    )
    if proc.returncode != 0:
        raise SystemExit(f"falló el render de {clave} (código {proc.returncode})")

    mp4 = SALIDA / f"{nombre}.mp4"
    n = reel_plan.escribir_entrada(guion["plan"], guion.get("nicho", ""), guion["bloques"][0]["voz"])
    print(f"listo: {mp4}  (anotado como reel #{n} en reels_log.md)")
    return mp4


def main(argv: list[str]) -> int:
    guiones = reel_plan.cargar_guiones()
    claves = argv or list(guiones)
    fallos: list[str] = []
    for clave in claves:
        # el log se relee en cada vuelta: el reel 2 se valida contra el 1 ya anotado
        previas = reel_plan.leer_log()
        try:
            generar(clave, guiones, previas)
        except SystemExit as e:
            fallos.append(f"{clave}: {e}")
            print(f"  ERROR en {clave}: {e}")
    if fallos:
        print("\nfallaron: " + ", ".join(f.split(":")[0] for f in fallos))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
