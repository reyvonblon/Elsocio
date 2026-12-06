#!/usr/bin/env python3
"""Pruebas del puente de aprendizaje. `python3 scripts/test_reel_aprendizaje.py`

Lo que se prueba aquí es sobre todo lo que el motor **no** debe hacer: decidir sin muestra, y
pisar la regla anti-repetición cuando por fin tenga muestra. Las dos cosas devolverían el
problema original (todos los reels iguales), la segunda disfrazada de "está optimizando".
"""

from __future__ import annotations

import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import database
import reel_aprendizaje
import reel_plan


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for objeto, atributo, valor in (
            (database, "DB_PATH", Path(self.tmp.name) / "p.db"),
            (reel_plan, "LOG", Path(self.tmp.name) / "reels_log.md"),
        ):
            parche = mock.patch.object(objeto, atributo, valor)
            parche.start()
            self.addCleanup(parche.stop)
        database.init_db()

    def _reel(self, plan: dict, *, alcance: int, guardados: int, retencion: float,
              ventana: str = "7d") -> int:
        pieza = database.enqueue_content(
            tipo="video", gancho=f"Gancho {random.random()}", guion="A\nB",
            caption="c", nicho="x", nota="")
        reel_plan.escribir_entrada(plan, "x", f"Gancho {pieza}", content_id=pieza)
        # `retencion_pct` no se guarda a mano: sale de lo visto sobre lo que dura el reel.
        duracion = 30.0
        database.guardar_metricas(
            pieza, ventana, alcance=alcance, vistas=alcance,
            guardados=guardados, compartidos=0, comentarios_reales=0, comentarios_emoji=0,
            likes=0, watch_time_ms=int(duracion * 10 * retencion), duracion_s=duracion)
        return pieza


PLAN_A = {"formato": "b2b", "publico": "empresa", "estructura": "problema-solucion",
          "narrador": "tercera", "gancho": "numero", "visual": "datos",
          "ritmo": "pausado", "cierre": "resumen"}
PLAN_B = {**PLAN_A, "visual": "interfaz", "ritmo": "rapido", "gancho": "confesion"}


class SinMuestraNoDecide(Base):
    def test_sin_ningun_reel_medido_no_hay_preferencia(self) -> None:
        self.assertEqual(reel_aprendizaje.preferencias(), {})
        self.assertFalse(reel_aprendizaje.analizar()["puede_decidir"])

    def test_cuatro_reels_buenos_no_bastan(self) -> None:
        """La muestra mínima son 5. Dos piezas buenas no son evidencia (ciclo-insights §5)."""
        for _ in range(4):
            self._reel(PLAN_A, alcance=400, guardados=40, retencion=70.0)
        self.assertEqual(reel_aprendizaje.preferencias(), {})

    def test_mucho_reel_pero_sin_alcance_tampoco_cuenta(self) -> None:
        """Es el estado real de la cuenta hoy: con 3 de alcance, 1 guardado es el 33%."""
        for _ in range(12):
            self._reel(PLAN_A, alcance=3, guardados=1, retencion=70.0)
        inf = reel_aprendizaje.analizar()
        self.assertEqual(inf["reels_que_cuentan"], 0)
        self.assertFalse(inf["puede_decidir"])
        self.assertIn("FALTA ALCANCE", " ".join(inf["faltan"]))

    def test_la_ventana_de_24h_no_decide_sola(self) -> None:
        for _ in range(8):
            self._reel(PLAN_A, alcance=400, guardados=40, retencion=70.0, ventana="24h")
        self.assertEqual(reel_aprendizaje.analizar()["reels_que_cuentan"], 0)


class ConMuestraDecide(Base):
    def setUp(self) -> None:
        super().setUp()
        for _ in range(6):
            self._reel(PLAN_A, alcance=500, guardados=60, retencion=80.0)
        for _ in range(6):
            self._reel(PLAN_B, alcance=500, guardados=5, retencion=20.0)

    def test_distingue_el_eje_que_funciona(self) -> None:
        pesos = reel_aprendizaje.preferencias()
        self.assertTrue(pesos, "con muestra de sobra debería haber preferencia")
        self.assertGreater(pesos.get("visual=datos", 0), pesos.get("visual=interfaz", 99))

    def test_el_aprendizaje_no_pisa_la_cuota_anti_repeticion(self) -> None:
        """Lo más importante del archivo: optimizar NO puede devolvernos el reel clonado.

        Con un ganador clarísimo, el planificador sigue sin poder repetir el par visual+ritmo
        dentro de la ventana ni acumular un valor de eje por encima de su cuota.
        """
        previas: list[dict] = []
        original = reel_plan.leer_log
        reel_plan.leer_log = lambda: previas
        try:
            serie = []
            for i in range(12):
                plan = reel_plan.proponer(semilla=900 + i)
                plan.pop("_relajado", None)
                serie.append(plan)
                previas.insert(0, {**plan, "n": "?", "texto_gancho": ""})
        finally:
            reel_plan.leer_log = original
        vistos: dict[tuple, int] = {}
        for i, p in enumerate(serie, 1):
            par = (p["visual"], p["ritmo"])
            if par in vistos:
                self.assertGreater(i - vistos[par], reel_plan.VENTANA_PAR,
                                   f"el ganador se repitió a los {i - vistos[par]} reels")
            vistos[par] = i

    def test_la_cuota_de_exploracion_no_se_puede_apagar(self) -> None:
        """Una de cada cuatro va a propósito a lo que no gana. Sin esto, el motor se cierra."""
        pesos = {"visual=datos": 5.0}
        candidatos = [{**PLAN_B, "visual": "interfaz"}, {**PLAN_A, "visual": "datos"}]
        with mock.patch.object(reel_aprendizaje, "preferencias", return_value=pesos):
            elegidos = [reel_plan._desempatar(list(candidatos), random.Random(s))["visual"]
                        for s in range(200)]
        exploradas = elegidos.count("interfaz") / len(elegidos)
        self.assertGreater(exploradas, 0.15, "dejó de explorar")
        self.assertLess(exploradas, 0.40, "no está aprovechando lo aprendido")


if __name__ == "__main__":
    unittest.main(verbosity=2)
