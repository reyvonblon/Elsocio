"""Detección de divergencia entre la base de la Mac y la del S5 — solo el detector, NO el
merge. Capa mínima para la Fase 1: standalone, no se invoca todavía desde `sync_s5.py`.

Hoy `sync_s5.py::adoptar_lo_mas_reciente()` compara únicamente la fecha de última
actividad real (leads, correos, contenido, llamadas a la IA) entre Mac y S5, y si la del
S5 es más nueva, adopta su base completa sin preguntar. Eso es seguro mientras de verdad
UNA sola máquina escriba a la vez. `detectar_divergencia()` es el chequeo que haría falta
antes de adoptar: si la Mac también escribió después del último push conocido, adoptar la
base remota perdería ese trabajo — hay divergencia real y el llamador no debe adoptar.

La integración real (guardar la copia divergente, notificar por ntfy, abortar el adopt) es
la Fase 2. Aquí solo queda la función lista y probada.
"""

from __future__ import annotations


def detectar_divergencia(
    epoca_local: int,
    epoca_remota: int,
    hubo_escritura_local_tras_ultimo_push: bool,
) -> bool:
    """True si hay divergencia real: epocas distintas Y hubo escritura local después del
    último push conocido. En ese caso el llamador NO debe adoptar la base remota."""
    return epoca_local != epoca_remota and bool(hubo_escritura_local_tras_ultimo_push)


if __name__ == "__main__":
    # Caso 1: misma epoca => sin divergencia, hubo o no escritura local.
    assert detectar_divergencia(3, 3, True) is False
    assert detectar_divergencia(3, 3, False) is False
    print("OK caso 1: misma epoca -> sin divergencia")

    # Caso 2: epoca distinta SIN escritura local -> sin divergencia (falso positivo
    # seguro: no hay nada local que perder, adoptar la base remota es seguro).
    assert detectar_divergencia(3, 4, False) is False
    print("OK caso 2: epoca distinta sin escritura local -> sin divergencia")

    # Caso 3: epoca distinta CON escritura local -> divergencia real.
    assert detectar_divergencia(3, 4, True) is True
    print("OK caso 3: epoca distinta con escritura local -> divergencia")

    # Caso 4 (simétrico al 3, por si el local va adelante del remoto conocido).
    assert detectar_divergencia(5, 2, True) is True
    print("OK caso 4: epocas distintas en cualquier dirección, con escritura local -> divergencia")

    print("TODOS LOS TESTS DE divergencia.py PASARON")
