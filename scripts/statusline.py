#!/usr/bin/env python3
"""Barra de uso arriba de la ventana de Claude Code: cuánto de la semana queda.

Dos números, porque son dos límites distintos y los dos muerden:
  semana → el que decide si la suscripción aguanta hasta el lunes.
  5 h    → el que te para en seco en media tarde y se repone solo.

Verde = sobra · amarillo = llenándose · rojo = muriendo.

Lee `data/uso_cache.json`, que ya deja escrito el panel: cero cálculo, cero tokens.
Si el caché no está o está rancio, lo dice con `~` en vez de inventar un número.
Cualquier error termina en silencio: una barra rota no puede tapar la terminal.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CACHE = RAIZ / "data" / "uso_cache.json"

VERDE, AMARILLO, ROJO, GRIS, FIN = "\033[32m", "\033[33m", "\033[31m", "\033[90m", "\033[0m"
BLOQUES = 10


def color(usado_pct: float) -> str:
    """Pinta por lo gastado: <60% verde, <85% amarillo, el resto rojo."""
    if usado_pct < 60:
        return VERDE
    if usado_pct < 85:
        return AMARILLO
    return ROJO


def humano(n: float) -> str:
    if n >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n/1_000:.0f}k"
    return f"{n:.0f}"


def barra(usado_pct: float) -> str:
    llenos = max(0, min(BLOQUES, round(usado_pct / 100 * BLOQUES)))
    c = color(usado_pct)
    return f"{c}{'█' * llenos}{GRIS}{'▁' * (BLOQUES - llenos)}{FIN}"


def main() -> int:
    try:
        sys.stdin.read()  # Claude Code manda JSON de la sesión; no hace falta
    except Exception:
        pass

    try:
        bruto = json.loads(CACHE.read_text())
        entrada = bruto.get("resumen_hook") or {}
        edad = time.time() - float(entrada.get("t") or 0)
        anillos = {a["bolsillo"]: a for a in (entrada.get("v") or {}).get("anillos") or []}
    except Exception:
        print(f"{GRIS}uso: sin datos (abre el panel){FIN}")
        return 0

    # Ojo: `edad` es del caché. Lo que de verdad importa es cuándo se LEYÓ el
    # cupo: un caché recién escrito puede traer una lectura de hace 13 h.
    def _edad_lectura(anillo) -> float | None:
        try:
            from datetime import datetime
            leido = datetime.strptime(str(anillo.get("leido")), "%Y-%m-%d %H:%M")
        except (ValueError, TypeError):
            return None
        return (datetime.now() - leido).total_seconds()

    ref = anillos.get("claude_code") or anillos.get("claude_semana") or {}
    lectura = _edad_lectura(ref)
    rancio = lectura is None or lectura > 3600
    viejo = "~" if (edad > 1800 or rancio) else ""
    if rancio:
        print(f"{ROJO}uso: dato viejo ({str(ref.get('leido') or '?')[-5:]}) — refresca el panel{FIN}")
        return 0
    partes = []

    sem = anillos.get("claude_semana")
    if sem:
        pct = float(sem.get("porcentaje") or 0)
        partes.append(f"{barra(pct)} {color(pct)}{humano(sem['usado'])}/"
                      f"{humano(sem['tope'])}{FIN} semana{viejo}")

    cinco = anillos.get("claude_code")
    if cinco:
        pct = float(cinco.get("porcentaje") or 0)
        partes.append(f"{color(pct)}5h {humano(cinco['usado'])}/{humano(cinco['tope'])}{FIN}")

    agy = anillos.get("antigravity")
    if agy:
        queda = float(agy.get("queda") or 0)
        partes.append(f"{color(100 - queda)}agy {queda:.0f}%{FIN}")

    print(f"{GRIS} · {FIN}".join(partes) if partes else f"{GRIS}uso: sin datos{FIN}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit(0)
