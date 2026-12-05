#!/usr/bin/env python3
"""Registra los cupos REALES que Raymond lee en pantalla. Única fuente de verdad.

Por qué existe: ni Anthropic ni Google publican el cupo en el Mac. El panel llegó a
decir "Antigravity 99% libre" cuando la pantalla de Antigravity decía 6% restante —
y con eso aconsejó delegar trabajo a un plan que estaba casi vacío.

Desde aquí, el panel no adivina:
  - Claude: el % se declara y además se MIDE (los transcripts están en disco), así que
    declarar calibra el techo y a partir de ahí el panel sigue solo.
  - Antigravity: NO hace falta declararlo. `agy usage --json` da la cuota exacta y la
    hora de reinicio, y el panel la lee solo. Los flags --agy-* siguen aquí solo por si
    el CLI deja de responder.

Uso (el número sale de la app de Claude, arriba a la derecha):
    python3 scripts/calibrar_cupo.py --claude-5h 53 --claude-semana 29
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uso_agentes  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
DECLARADO = RAIZ / "data" / "cupo_declarado.json"
PRESUPUESTO = RAIZ / "contexto" / "presupuesto_agentes.json"


def _leer(p: Path) -> dict:
    try:
        return json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _escribir(p: Path, datos: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n")


def _guardar_lectura(horas: int, pct: float, por_modelo: dict) -> None:
    """Cada lectura real se guarda con el desglose por modelo: es lo que permite
    despejar después cuánto pesa Opus de más y dejar de errar siempre igual."""
    opus = sum(v for k, v in por_modelo.items() if "opus" in k.lower())
    resto = sum(v for k, v in por_modelo.items() if "opus" not in k.lower())
    lecturas = []
    ruta = uso_agentes.LECTURAS_PATH
    try:
        lecturas = json.loads(ruta.read_text())
    except (OSError, json.JSONDecodeError):
        pass
    lecturas.append({"cuando": datetime.now().strftime("%Y-%m-%d %H:%M"),
                     "ventana": horas, "pct": pct, "opus": opus, "resto": resto})
    lecturas = lecturas[-40:]  # con las últimas sobra; el plan cambia con el tiempo
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(lecturas, ensure_ascii=False, indent=1) + "\n")


def _calibrar_claude(clave: str, horas: int, usado_pct: float) -> str:
    """Con el % de la app y los tokens medidos se despeja el techo de verdad."""
    v = uso_agentes.ventana_rodante(horas)
    medido = v["total"]
    if usado_pct <= 0:
        return f"{clave}: 0% usado, no hay con qué despejar el techo (se deja igual)."
    _guardar_lectura(horas, usado_pct, v["por_modelo"])
    ajuste = uso_agentes.ajustar_modelo(horas)
    if ajuste:
        return (f"{clave}: {ajuste['lecturas']} lecturas → techo {ajuste['techo']:,} tok "
                f"y Opus pesa ×{ajuste['peso_opus']} frente a Sonnet")
    techo = int(medido / (usado_pct / 100))
    presu = _leer(PRESUPUESTO)
    presu.setdefault(clave, {})["techo"] = techo
    presu[clave]["unidad"] = "tokens"
    presu[clave]["ventana_horas"] = horas
    presu[f"_calibrado"] = presu.get("_calibrado", {})
    presu["_calibrado"][clave] = (
        f"{datetime.now():%Y-%m-%d %H:%M} · {medido:,} tok medidos = {usado_pct}% "
        f"segun la app → techo {techo:,}".replace(",", ".")
    )
    _escribir(PRESUPUESTO, presu)
    return f"{clave}: {medido:,} tok = {usado_pct}% → techo {techo:,} tok"


def _declarar(clave: str, restante_pct: float, reset: str) -> str:
    d = _leer(DECLARADO)
    d[clave] = {"restante_pct": float(restante_pct), "reset": reset,
                "leido": datetime.now().strftime("%Y-%m-%d %H:%M")}
    _escribir(DECLARADO, d)
    return f"{clave}: {restante_pct}% restante (leído ahora){' · ' + reset if reset else ''}"


def main() -> int:
    ap = argparse.ArgumentParser(description="Registra los cupos que ves en pantalla")
    ap.add_argument("--claude-5h", type=float, help="%% USADO de la ventana de 5 h (app de Claude)")
    ap.add_argument("--claude-semana", type=float, help="%% USADO del tope semanal (app de Claude)")
    ap.add_argument("--agy-gemini-semana", type=float,
                    help="%% RESTANTE semanal de los modelos Gemini (Settings de Antigravity)")
    ap.add_argument("--agy-claude-semana", type=float,
                    help="%% RESTANTE semanal de los modelos Claude/GPT en Antigravity")
    ap.add_argument("--agy-gemini-5h", type=float, help="%% RESTANTE de 5 h de Gemini")
    ap.add_argument("--reset-agy", default="", help='texto del reinicio, ej. "en 3d 8h"')
    args = ap.parse_args()

    hechos = []
    if args.claude_5h is not None:
        hechos.append(_calibrar_claude("claude_code", 5, args.claude_5h))
    if args.claude_semana is not None:
        hechos.append(_calibrar_claude("claude_semana", 168, args.claude_semana))
    if args.agy_gemini_semana is not None:
        hechos.append(_declarar("agy_gemini_semana", args.agy_gemini_semana, args.reset_agy))
    if args.agy_claude_semana is not None:
        hechos.append(_declarar("agy_claude_semana", args.agy_claude_semana, args.reset_agy))
    if args.agy_gemini_5h is not None:
        hechos.append(_declarar("agy_gemini_5h", args.agy_gemini_5h, args.reset_agy))

    if not hechos:
        ap.error("dime al menos un número de los que ves en pantalla")
    for h in hechos:
        print(" ·", h)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
