"""Validaciones duras de la Fase 2: clamps y topes que ningún plugin puede aflojar,
pase lo que pase en su propia configuración. Nada de esto es configurable por env var
a propósito — son los topes de seguridad del núcleo, no del negocio.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import llm_router  # noqa: E402

MAX_TURNOS_DURO = 12


def clamp_turnos(n: int) -> int:
    """Nunca deja pasar más de `MAX_TURNOS_DURO` turnos, sin importar lo que pida el
    plugin (`Guardas.max_turnos`) ni ninguna otra configuración."""
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = 0
    return max(0, min(n, MAX_TURNOS_DURO))


def nivel_llm_permitido(nivel: str) -> bool:
    """False SIEMPRE para el nivel que corresponde a Opus en `llm_router.py`
    (`llm_router.NIVEL_OPUS`). Sin excepción configurable: Opus se reserva para
    arquitecto/decisiones de negocio, nunca para un plugin corriendo en el núcleo."""
    nivel_norm = str(nivel or "").strip().lower()
    return nivel_norm != llm_router.NIVEL_OPUS


if __name__ == "__main__":
    assert clamp_turnos(7) == 7
    assert clamp_turnos(999) == MAX_TURNOS_DURO
    assert clamp_turnos(-3) == 0
    print("OK: clamp_turnos respeta el tope duro de", MAX_TURNOS_DURO)

    assert nivel_llm_permitido(llm_router.NIVEL_OPUS) is False
    assert nivel_llm_permitido("OPUS") is False
    assert nivel_llm_permitido(llm_router.NIVEL_ESTANDAR) is True
    assert nivel_llm_permitido(llm_router.NIVEL_HAIKU) is True
    assert nivel_llm_permitido(llm_router.NIVEL_BARATO) is True
    print("OK: nivel_llm_permitido bloquea Opus siempre, el resto pasa")

    print("TODOS LOS TESTS DE guardas.py PASARON")
