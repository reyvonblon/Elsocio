#!/usr/bin/env python3
"""Pruebas del planificador de reels. `python3 scripts/test_reel_plan.py`

Lo que se prueba aquí es la respuesta a la pregunta de Raymond: *"¿pueden mantener la
originalidad después de subir varios videos?"*. No basta con que no se repita la combinación
exacta — eso con 162.000 combinaciones no pasa nunca. Lo que hay que impedir es el aire de
familia, y eso solo se ve simulando una tanda larga.
"""

from __future__ import annotations

import collections
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reel_plan as rp


def _simular(n: int, semilla: int = 2000) -> tuple[list[dict], int]:
    """n planes seguidos, sin tocar el log real. Devuelve (serie, cuántos se relajaron)."""
    previas: list[dict] = []
    serie: list[dict] = []
    relajados = 0
    original = rp.leer_log
    rp.leer_log = lambda: previas  # noqa: ARG005
    try:
        for i in range(n):
            plan = rp.proponer(semilla=semilla + i)
            relajados += 1 if plan.pop("_relajado", None) else 0
            serie.append(plan)
            previas.insert(0, plan)
    finally:
        rp.leer_log = original
    return serie, relajados


class TandaLarga(unittest.TestCase):
    """Una tanda de 30 reels: lo que de verdad va a ver el feed."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.serie, cls.relajados = _simular(30)

    def test_no_se_traba(self):
        self.assertEqual(len(self.serie), 30)

    def test_no_hace_falta_relajar_la_cuota(self):
        """Si esto falla, el espacio se cerró: toca ampliar visuales o vistas, no bajar la regla."""
        self.assertEqual(self.relajados, 0)

    def test_minimo_tres_ejes_cambian_siempre(self):
        for i in range(1, len(self.serie)):
            cambian = rp.ejes_que_cambian(self.serie[i], self.serie[i - 1])
            self.assertGreaterEqual(len(cambian), rp.MIN_EJES_QUE_CAMBIAN,
                                    f"reel {i + 1}: solo cambian {cambian}")

    def test_el_par_visual_ritmo_no_se_repite_pronto(self):
        """Es lo que el ojo reconoce antes de leer. Antes de la cuota se repetía en el reel 4."""
        vistos: dict[tuple, int] = {}
        for i, p in enumerate(self.serie, 1):
            par = (p["visual"], p["ritmo"])
            if par in vistos:
                self.assertGreaterEqual(i - vistos[par], rp.VENTANA_PAR + 1,
                                        f"el par {par} vuelve a los {i - vistos[par]} reels")
            vistos[par] = i

    def test_ningun_eje_se_acumula(self):
        """Un eje de 3 valores no puede bajar de ~7 de cada 20; sin cuota se iba a 13."""
        for eje in rp.EJES:
            peor = max(collections.Counter(p[eje] for p in self.serie[:20]).values())
            self.assertLessEqual(peor, 7, f"{eje} se repite {peor} veces en 20 reels")


class GanchoEnPalabras(unittest.TestCase):
    """El plan puede ser nuevo y el reel sonar igual: ocho nichos duelen por lo mismo."""

    LOG = [{"n": "1", "texto_gancho": "Le mandé catorce notas de voz a un taller."}]

    def test_el_mismo_gancho_reordenado_se_detecta(self):
        self.assertTrue(rp.gancho_repetido(
            "A un taller le mandé catorce notas de voz, nada más.", self.LOG))

    def test_un_gancho_de_verdad_nuevo_pasa(self):
        self.assertEqual(rp.gancho_repetido(
            "Tu catálogo lleva dos años con las mismas fotos.", self.LOG), "")

    def test_un_gancho_cortisimo_no_dispara_falsos(self):
        self.assertEqual(rp.gancho_repetido("Cuarenta y ocho horas.", self.LOG), "")


class GuionesGuardados(unittest.TestCase):
    """Los tres guiones de muestra tienen que seguir siendo válidos como guion."""

    def test_sin_escenas_vacias_ni_textos_prohibidos(self):
        guiones = rp.cargar_guiones()
        self.assertTrue(guiones)
        for clave, g in guiones.items():
            fallos = [f for f in rp.revisar_guion(clave, g) if not f.startswith("el gancho")]
            self.assertEqual(fallos, [], f"{clave}: {fallos}")

    def test_cada_frase_trae_su_visual_y_su_animacion(self):
        for clave, g in rp.cargar_guiones().items():
            for i, b in enumerate(g["bloques"]):
                self.assertTrue(b.get("voz"), f"{clave}[{i}] sin voz")
                self.assertTrue(b.get("ve"), f"{clave}[{i}] ESCENA VACÍA")
                self.assertTrue(b.get("anim"), f"{clave}[{i}] sin animación")


if __name__ == "__main__":
    unittest.main(verbosity=2)
