#!/usr/bin/env python3
"""Hook de Claude Code: clasifica CADA mensaje de Raymond antes de que Claude lea nada.

Se engancha en `UserPromptSubmit`. Lo que imprime entra al contexto de la sesión, así
que Claude ve —sin que nadie se lo pida— a qué agente debería ir esa tarea y cuánto
cupo queda. No decide por Claude ni bloquea nada: avisa.

Dos reglas de oro, porque corre en cada mensaje:
  - Instantáneo: clasifica con reglas (cero tokens) y lee el cupo de `uso_cache.json`,
    que deja escrito el panel. Si el caché está rancio, calla lo del cupo en vez de
    barrer 48 s de transcripts.
  - Nunca estorba: cualquier error termina en silencio con código 0.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> int:
    try:
        entrada = json.loads(sys.stdin.read() or "{}")
    except (json.JSONDecodeError, ValueError):
        return 0
    prompt = str(entrada.get("prompt") or "").strip()
    if not prompt or len(prompt) < 12:
        return 0

    try:
        import socio_router
        import uso_agentes
    except ImportError:
        return 0

    try:
        d = socio_router.clasificar(prompt)
    except Exception:
        return 0

    SUBAGENTE = {"lector": "lector (Haiku, solo lee)",
                 "programador": "programador (Sonnet, escribe código)"}
    local = d.get("fallback_local") or "lui"

    partes = []
    if d["delegable"]:
        linea = (f"[router] Esta tarea es «{d['categoria']}» → conviene delegarla a Antigravity "
                 f"({d['modelo']}, modo {d['modo'] or 'normal'}): {d['razon']}. "
                 f"Ejecutar con: python3 scripts/socio_router.py \"<la tarea>\" --delegar")
        if local in SUBAGENTE:
            linea += (f". Si vuelve SIN_CUPO/ERROR: NO lo hace Opus — va al subagente "
                      f"{SUBAGENTE[local]} con la herramienta Agent.")
        partes.append(linea)
    elif local in SUBAGENTE:
        partes.append(f"[router] Esta tarea es «{d['categoria']}» → al subagente "
                      f"{SUBAGENTE[local]} con la herramienta Agent, no a Opus: {d['razon']}")
    else:
        partes.append(f"[router] Esta tarea es «{d['categoria']}» → la hace Claude aquí: {d['razon']}")

    try:
        # 600 s es el límite para creerle al caché. Si no hay nada, se dice: el
        # silencio se lee como "todo bien" y aquí todo bien no se sabe.
        cache = uso_agentes.leer_cache("resumen_hook", 600)
        if not cache:
            print("[uso] sin dato fresco (el panel no escribe hace rato). "
                  "Refresca con `python3 scripts/uso_agentes.py` antes de confiar en un número.")
            return 0
        cache = cache or {}
        anillos = {a["bolsillo"]: a for a in cache.get("anillos") or []}
        cc, agy = anillos.get("claude_code"), anillos.get("antigravity")
        sem = anillos.get("claude_semana")

        def _h(n: float) -> str:
            return f"{n/1e6:.1f}M" if n >= 1e6 else f"{n/1e3:.0f}k"

        def _barra(usado_pct: float) -> str:
            llenos = max(0, min(10, round(usado_pct / 10)))
            return "#" * llenos + "." * (10 - llenos)

        # El anillo trae un porcentaje LEÍDO a una hora concreta. Si esa lectura
        # envejeció, el número ya no describe el presente: el 2026-12-05 mostró
        # "62% gastado" durante 13 h mientras el límite real estaba en 100%. Un
        # contador que miente es peor que ninguno, así que se avisa y no se adorna.
        def _edad_min(anillo) -> float | None:
            try:
                leido = datetime.strptime(str(anillo.get("leido")), "%Y-%m-%d %H:%M")
            except (ValueError, TypeError):
                return None
            return (datetime.now() - leido).total_seconds() / 60

        edad = _edad_min(cc) if cc else None
        if cc and (edad is None or edad > 60):
            cuando = str(cc.get("leido") or "?")[-5:]
            horas = f"{edad/60:.0f} h" if edad else "¿?"
            partes.append(
                f"[uso] ⚠ el número es de las {cuando} ({horas} de atraso): NO sirve para "
                f"decidir. Refresca con `python3 scripts/uso_agentes.py` o abre el panel. "
                f"Lo último visto: 5h {cc['porcentaje']:.0f}% gastado"
                + (f", semana {sem['porcentaje']:.0f}%" if sem else "")
            )
        elif cc:
            # La barra se imprime aquí además del statusLine: el statusLine solo se
            # carga al abrir la ventana, y esto se ve en el mensaje siguiente.
            if sem:
                linea = (f"[uso] semana [{_barra(sem['porcentaje'])}] "
                         f"{_h(sem['usado'])}/{_h(sem['tope'])} ({sem['porcentaje']:.0f}% gastado)"
                         f" · 5h {_h(cc['usado'])}/{_h(cc['tope'])} ({cc['porcentaje']:.0f}%)")
            else:
                linea = f"[uso] Claude: {cc['queda']:.0f}% libre"
            if agy:
                linea += f" · Antigravity {agy['queda']:.0f}%"
            proy = cache.get("proyeccion") or {}
            if cc["queda"] <= 25 and proy.get("lleno_a"):
                linea += (f". Queda poco: si se para, vuelve completo a las {proy['lleno_a']}. "
                          f"Delegar lo que se pueda.")
            partes.append(linea)
    except Exception:
        pass

    print("\n".join(partes))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit(0)
