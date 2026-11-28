#!/usr/bin/env python3
"""Convierte un video de referencia en una ficha de formato para la biblioteca.

    python3 redes/extraer_formato.py "contexto/referencias_video/mi_ref.mov" --nombre "MOKO"
    python3 redes/extraer_formato.py "mi_ref.mov" 36 60 --nombre "Novato vs Pro"

Es el Paso 1 y la Nota final de la skill `reel-del-socio` ("si Rey sube videos de referencia
nuevos, extrae de cada uno: formato, gancho, ritmo, visual y cierre") puestos en código, hasta
donde se puede medir.

La mitad de una referencia SE MIDE y la otra mitad HAY QUE VERLA. Este script hace la primera
mitad entera —duración, cortes, plano medio, cuántos cortes caen en los dos primeros segundos,
y de ahí el eje `ritmo` y cuántos bloques da el guion— y deja la segunda escrita como preguntas
concretas al lado de las imágenes que hay que abrir. No rellena a ojo lo que no midió: un eje
inventado es peor que un eje vacío, porque luego nadie sabe cuál era cuál.

La ficha se añade a `contexto/biblioteca-formatos.md`, que es de donde `reel_plan.py` saca los
formatos y los cromos cuando se amplían los ejes.
"""

from __future__ import annotations

import argparse
import statistics
import subprocess
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ANALIZAR = RAIZ / "redes" / "analizar_referencia.sh"
BIBLIOTECA = RAIZ / "contexto" / "biblioteca-formatos.md"
ANALISIS = RAIZ / "contexto" / "referencias_video" / "analisis"

# Dónde cae el `ritmo` según el plano medio. Medido sobre las referencias que ya están en el
# repo, no sacado de un manual: los reels cortados que le gustan a Raymond viven en 1-2 s.
UMBRAL_RAPIDO = 1.8
UMBRAL_MEDIO = 3.2


def _seg(v: float) -> str:
    """El shell mete el inicio tal cual en el nombre de la carpeta: '0' y '0.0' no son lo mismo."""
    return str(int(v)) if float(v).is_integer() else str(v)


def correr_analisis(video: Path, inicio: float, duracion: float | None) -> Path:
    nombre = "".join(c for c in video.stem.replace(" ", "_").replace("(", "_").replace(")", "_")
                     if c.isalnum() or c in "._-")
    salida = ANALISIS / f"{nombre}_{_seg(inicio)}"
    if not (salida / "cortes.txt").exists():
        cmd = [str(ANALIZAR), str(video), _seg(inicio)]
        if duracion:
            cmd.append(_seg(duracion))
        print("analizando la referencia (esto tarda un poco)…")
        subprocess.run(cmd, check=True)
    return salida


def medir(carpeta: Path, inicio: float, duracion: float | None) -> dict:
    cortes = [float(l) for l in (carpeta / "cortes.txt").read_text().split() if l.strip()]
    ficha = (carpeta / "ficha.txt").read_text(encoding="utf-8") if (carpeta / "ficha.txt").exists() else ""
    total = duracion
    if total is None:
        for linea in ficha.splitlines():
            try:
                total = float(linea.strip()) - inicio
                break
            except ValueError:
                continue
    total = total or (cortes[-1] - inicio if cortes else 0.0)

    intervalos = [b - a for a, b in zip(cortes, cortes[1:])]
    plano_medio = statistics.median(intervalos) if intervalos else (total or 0)
    primeros2 = sum(1 for c in cortes if c - inicio <= 2.0)
    ritmo = ("rapido" if plano_medio < UMBRAL_RAPIDO
             else "medio" if plano_medio < UMBRAL_MEDIO else "pausado")
    # Un bloque de guion por plano, pero el motor no pinta más de 8 sin que se vuelva una lista.
    bloques = max(4, min(8, round(total / plano_medio))) if plano_medio else 6
    return {
        "duracion": round(total, 1),
        "cortes": len(cortes),
        "plano_medio": round(plano_medio, 2),
        "cortes_por_10s": round(len(cortes) / total * 10, 1) if total else 0.0,
        "cortes_primeros_2s": primeros2,
        "ritmo": ritmo,
        "bloques": bloques,
        "audio": "sí" if "audio: sí" in ficha else "NO" if "audio: NO" in ficha else "?",
    }


FICHA = """
## {nombre}

- **Referencia**: `{video}`{tramo}
- **Analizada**: {fecha} · imágenes en `{carpeta}`

### Lo medido (sale del video, no de la impresión)

| | |
|---|---|
| Duración del tramo | {duracion} s |
| Cortes de plano | {cortes} ({cortes_por_10s} cada 10 s) |
| Plano medio | {plano_medio} s |
| Cortes en los 2 primeros segundos | {cortes_primeros_2s} |
| Audio | {audio} |

**Eje `ritmo` → `{ritmo}`** (por el plano medio). Da para un guion de **{bloques} bloques**.

### Lo que hay que ver (abrir `general.jpg` y los `corte_*.jpg`)

- [ ] **Formato** (Paso 1 de la skill): ¿comparativo, primera persona, B2B, caso, mito, demo,
      errores o pregunta? ¿O es uno que todavía no está en la lista? Si es nuevo, nómbralo.
- [ ] **Gancho**: mira SOLO el primer plano. ¿Abre con un número, una pregunta, una confesión,
      una afirmación polémica o una escena ya empezada?
- [ ] **Narrador**: ¿habla en "yo", en "tú" o en tercera persona?
- [ ] **Visual dominante**: ¿tipografía, interfaz, datos, objeto, pantalla partida o zoom? Si
      es algo que `src/socio/cromo.tsx` no sabe pintar, ESO es lo que hay que construir.
- [ ] **Estructura**: ¿problema→solución, cronológica, resultado primero, pregunta→respuesta
      o comparación?
- [ ] **Cierre**: mira SOLO el último plano. ¿Frase de marca, pregunta flotando, giro,
      contraste o resumen de una línea?
- [ ] **Qué se transfiere y qué no.** Lo que funciona de una referencia es la ESTRUCTURA (qué
      tensión abre en el primer segundo), nunca el contenido: eso funcionó por la audiencia, la
      cara y el momento de ese creador (`ciclo-insights.md` §6).

### Qué hacer con esto

Si el visual dominante ya existe, no hay nada que construir: basta con pedirle ese plan al
planificador (`python3 scripts/reel_plan.py --proponer --fijar visual=<el que sea>`).
Si es uno nuevo, se añade el cromo en `src/socio/cromo.tsx` y la vista en `src/socio/vistas.tsx`,
y ahí el eje `visual` crece — que es lo único que de verdad sube el techo de originalidad.
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Saca una ficha de formato de un video de referencia.")
    ap.add_argument("video")
    ap.add_argument("inicio", nargs="?", type=float, default=0.0)
    ap.add_argument("duracion", nargs="?", type=float, default=None)
    ap.add_argument("--nombre", default="", help="Cómo se llama este formato en la biblioteca.")
    args = ap.parse_args(argv)

    video = Path(args.video)
    if not video.is_absolute():
        video = (RAIZ / video) if (RAIZ / video).exists() else video
    if not video.exists():
        print(f"no existe el video: {video}", file=sys.stderr)
        return 1

    carpeta = correr_analisis(video, args.inicio, args.duracion)
    datos = medir(carpeta, args.inicio, args.duracion)
    tramo = f" (del segundo {args.inicio:.0f}" + (f" al {args.inicio + args.duracion:.0f})" if args.duracion else " al final)")
    ficha = FICHA.format(
        nombre=args.nombre or video.stem,
        video=video.relative_to(RAIZ) if str(video).startswith(str(RAIZ)) else video,
        tramo=tramo if args.inicio or args.duracion else "",
        fecha=date.today().isoformat(),
        carpeta=carpeta.relative_to(RAIZ),
        **datos,
    )
    if not BIBLIOTECA.exists():
        BIBLIOTECA.write_text(
            "# Biblioteca de formatos\n\n"
            "Una ficha por referencia estudiada. Las fichas las empieza "
            "`redes/extraer_formato.py`, que mide lo medible; las casillas sin marcar son lo "
            "que hay que mirar con los ojos antes de que el formato entre a la rotación.\n\n"
            "El techo de originalidad del motor no es el planificador (hay 162.000 "
            "combinaciones): es cuántos cromos y cuántas vistas sabe pintar. Cada ficha que "
            "acaba en un cromo nuevo sube ese techo; cada ficha que acaba en 'ya lo teníamos' "
            "confirma que no hacía falta.\n",
            encoding="utf-8")
    with BIBLIOTECA.open("a", encoding="utf-8") as fh:
        fh.write(ficha)

    print(f"\nMedido: {datos['duracion']} s · {datos['cortes']} cortes · plano medio "
          f"{datos['plano_medio']} s → ritmo `{datos['ritmo']}`, {datos['bloques']} bloques")
    print(f"Ficha añadida a {BIBLIOTECA.relative_to(RAIZ)}")
    print(f"Ahora abre: {carpeta.relative_to(RAIZ)}/general.jpg y los corte_*.jpg, "
          "y marca las casillas de la ficha.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
