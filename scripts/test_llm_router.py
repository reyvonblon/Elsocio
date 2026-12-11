#!/usr/bin/env python3
"""Pruebas en seco del router multinivel (`llm_router.py`) y del semáforo VRAM.

Sin red, sin BD real: `RouterLLM.resolver_destino()` solo depende de `cfg` y de los
callbacks de gasto/llamadas que se le inyectan en el constructor.

    python3 scripts/test_llm_router.py
"""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import llm_router  # noqa: E402
import vram_lock  # noqa: E402


def _router(cfg: dict[str, str] | None = None, **kwargs) -> llm_router.RouterLLM:
    base_cfg = {"LOCAL_GPU_BASE_URL": "http://192.168.1.40:11434/v1"}
    base_cfg.update(cfg or {})
    kwargs.setdefault("gasto_hoy_fn", lambda: 0.0)
    kwargs.setdefault("llamadas_opus_hoy_fn", lambda: 0)
    return llm_router.RouterLLM(base_cfg, **kwargs)


class TestNivelHaiku(unittest.TestCase):
    def test_nivel_haiku_va_directo_a_haiku(self):
        destino = _router().resolver_destino(llm_router.NIVEL_HAIKU)
        self.assertEqual(destino["proveedor"], "anthropic")
        self.assertEqual(destino["nivel_efectivo"], llm_router.NIVEL_HAIKU)
        self.assertIn("haiku", destino["modelo"].lower())
        self.assertFalse(destino["fallback"])

    def test_nivel_haiku_no_es_mecanico_pero_no_escala_a_sonnet(self):
        # A diferencia de NIVEL_BARATO, pedir NIVEL_HAIKU con una tarea fuera de la
        # lista mecánica NO debe forzar el piso de NIVEL_ESTANDAR.
        destino = _router().resolver_destino(llm_router.NIVEL_HAIKU, tipo_tarea="diagnostico_puente")
        self.assertEqual(destino["nivel_efectivo"], llm_router.NIVEL_HAIKU)


class TestSemaforoVRAM(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._ruta_original = vram_lock.RUTA_CANDADO
        vram_lock.RUTA_CANDADO = Path(self._tmpdir.name) / "hp_render.lock"

    def tearDown(self):
        vram_lock.RUTA_CANDADO = self._ruta_original
        self._tmpdir.cleanup()

    def test_sin_candado_vram_disponible(self):
        self.assertFalse(vram_lock.activo())
        self.assertTrue(llm_router.vram_disponible())

    def test_candado_activo_bloquea_vram_disponible(self):
        with vram_lock.adquirir("job_test"):
            self.assertTrue(vram_lock.activo())
            self.assertFalse(llm_router.vram_disponible())
        # Al salir del `with` el candado se libera siempre, incluso si el bloque falla.
        self.assertFalse(vram_lock.activo())

    def test_candado_se_libera_aunque_el_bloque_falle(self):
        with self.assertRaises(ValueError):
            with vram_lock.adquirir("job_test"):
                raise ValueError("boom")
        self.assertFalse(vram_lock.activo())

    def test_candado_expira_solo_por_ttl(self):
        vram_lock.RUTA_CANDADO.parent.mkdir(parents=True, exist_ok=True)
        import json

        vram_lock.RUTA_CANDADO.write_text(
            json.dumps({"inicio_epoch": time.time() - (vram_lock.TTL_SEGUNDOS + 60)}),
            encoding="utf-8",
        )
        self.assertFalse(vram_lock.activo())

    def test_nivel_barato_cae_a_openrouter_si_hp_esta_renderizando(self):
        router = _router({"OPENROUTER_API_KEY": "sk-test"})
        with vram_lock.adquirir("job_test"):
            destino = router.resolver_destino(llm_router.NIVEL_BARATO, tipo_tarea="resumir_texto_corto")
        self.assertEqual(destino["proveedor"], "openrouter")
        self.assertTrue(destino["fallback"])
        self.assertEqual(destino["motivo_fallback"], "hp_vram_ocupada_por_blender")

    def test_nivel_barato_usa_local_gpu_si_hp_esta_libre(self):
        router = _router({"OPENROUTER_API_KEY": "sk-test"})
        destino = router.resolver_destino(llm_router.NIVEL_BARATO, tipo_tarea="resumir_texto_corto")
        self.assertEqual(destino["proveedor"], "local_gpu")
        self.assertFalse(destino["fallback"])


class TestPisosDeCalidad(unittest.TestCase):
    def test_tool_use_nunca_baja_a_barato(self):
        destino = _router().resolver_destino(llm_router.NIVEL_BARATO, requiere_tools=True)
        self.assertEqual(destino["nivel_efectivo"], llm_router.NIVEL_ESTANDAR)

    def test_tarea_mecanica_si_puede_ir_a_barato(self):
        destino = _router().resolver_destino(llm_router.NIVEL_BARATO, tipo_tarea="resumir_texto_corto")
        self.assertEqual(destino["nivel_efectivo"], llm_router.NIVEL_BARATO)


if __name__ == "__main__":
    unittest.main()
