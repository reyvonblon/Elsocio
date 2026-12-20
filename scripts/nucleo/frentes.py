"""Versión genérica de `_ejecutar_seguro()` (el patrón ya probado en
`socio_cerebro.py`, cerca de la línea 100) para el núcleo nuevo. La versión original
de `socio_cerebro.py` NO se toca ni se borra — sigue siendo el camino de producción
actual; esta es la que usa `MotorLui` para los `Frente` de cualquier plugin.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import log_socio  # noqa: E402

_LOG = log_socio.obtener_logger("nucleo.frentes")


def ejecutar_seguro(nombre: str, fn) -> dict:
    """Aísla un frente: que falle uno no debe tumbar el latido completo. El stack
    trace completo queda en el log, nunca se traga con un `except: pass`."""
    try:
        resultado = fn()
        return {"ok": True, "resultado": resultado}
    except Exception as exc:
        _LOG.exception("falló el frente '%s'", nombre)
        return {"ok": False, "error": str(exc)}


if __name__ == "__main__":
    ok1 = ejecutar_seguro("prueba_ok", lambda: 1 + 1)
    assert ok1 == {"ok": True, "resultado": 2}, ok1
    print("OK: ejecutar_seguro devuelve {ok: True, resultado: ...} si no falla")

    def _revienta():
        raise ValueError("boom de prueba")

    ok2 = ejecutar_seguro("prueba_falla", _revienta)
    assert ok2["ok"] is False and "boom de prueba" in ok2["error"], ok2
    print("OK: ejecutar_seguro devuelve {ok: False, error: ...} y no propaga la excepción")

    print("TODOS LOS TESTS DE frentes.py PASARON")
