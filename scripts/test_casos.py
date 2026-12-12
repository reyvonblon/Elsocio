#!/usr/bin/env python3
"""Pruebas del banco de casos reales y del detector. `python3 scripts/test_casos.py`

Lo que se prueba aquí es lo que puede costar un cliente:

  - que un ángulo usado NO vuelva (es el "sin repetir" de verdad),
  - que sin permiso escrito el nombre del cliente no salga ni dicho ni quemado en pantalla,
  - que un proyecto que solo tiene README —un proyecto PLANEADO— no se convierta en un caso de
    éxito, porque eso es una mentira que se descubre en la primera conversación de venta,
  - y que las pruebas no se coman los ángulos reales del banco.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import casos  # noqa: E402
import casos_scout  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent

FICHA = """# Caso: prueba

```caso
clave: {clave}
permiso: {permiso}
nombre_real: Panadería La Espiga
como_se_dice: una panadería de barrio
nicho: nicho-{clave}
que_cambio: pasó de apuntar los pedidos en una libreta a tenerlos en una sola pantalla
ve: lista, ficha, bandeja
prohibido: {prohibido}
```

```angulos
uno-{clave} | La libreta de pedidos se mojó y con ella se fue el lunes entero.
dos-{clave} | Nadie sabe cuántos panes salieron si el que apuntaba no vino hoy.
```
"""


class BaseBanco(unittest.TestCase):
    """Cada prueba corre contra un banco y un log de juguete. Los reales no se tocan.

    Esto no es paranoia: el 30-nov las pruebas del cerebro anotaron en el `casos_log.md` real y
    quemaron cuatro ángulos de verdad antes de que nadie publicara un solo reel. Un ángulo
    quemado no se recupera: la regla es que se usa una vez y no vuelve.
    """

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.banco = raiz / "casos"
        self.banco.mkdir()
        self.log = raiz / "casos_log.md"
        for clave, permiso, prohibido in (("panaderia", "no", "La Espiga, Espiga"),
                                          ("taller", "si", "regalías")):
            (self.banco / f"{clave}.md").write_text(
                FICHA.format(clave=clave, permiso=permiso, prohibido=prohibido), encoding="utf-8")
        self.parches = [
            mock.patch.object(casos, "CASOS_DIR", self.banco),
            mock.patch.object(casos, "LOG", self.log),
        ]
        for p in self.parches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)


class TestAntiRepeticion(BaseBanco):

    def test_un_angulo_usado_no_vuelve_nunca(self) -> None:
        primero = casos.elegir(semilla=1)
        casos.registrar(primero["caso"], primero["angulo"], 1)
        vistos = {(primero["caso"], primero["angulo"])}
        # Quedan tres ángulos entre los dos casos: ninguno puede repetirse.
        for _ in range(3):
            siguiente = casos.elegir(semilla=2)
            par = (siguiente["caso"], siguiente["angulo"])
            self.assertNotIn(par, vistos, f"el ángulo {par} salió dos veces")
            vistos.add(par)
            casos.registrar(*par, 1)
        with self.assertRaises(casos.SinCasos):
            casos.elegir()

    def test_dos_reels_seguidos_no_salen_del_mismo_caso(self) -> None:
        primero = casos.elegir(semilla=3)
        casos.registrar(primero["caso"], primero["angulo"], 1)
        segundo = casos.elegir(semilla=3)
        self.assertNotEqual(primero["caso"], segundo["caso"],
                            "dos reels seguidos contaron el mismo caso")

    def test_sin_angulos_libres_no_se_inventa_nada(self) -> None:
        """La respuesta correcta a un banco agotado es decirlo, no escribir un caso falso."""
        for clave, caso in casos.cargar().items():
            for angulo in caso["angulos"]:
                casos.registrar(clave, angulo, 1)
        with self.assertRaises(casos.SinCasos) as ctx:
            casos.elegir()
        self.assertIn("No se inventa", str(ctx.exception).replace("no se inventa", "No se inventa"))


class TestGuardaDelNombre(BaseBanco):

    def test_sin_permiso_el_nombre_no_sale_ni_en_pantalla(self) -> None:
        caso = casos.cargar()["panaderia"]
        # Da igual si va en la voz o en una etiqueta quemada: las dos son públicas.
        self.assertTrue(casos.revisar_textos(caso, "Lo hicimos con Panadería La Espiga"))
        self.assertTrue(casos.revisar_textos(caso, "", "ETIQUETA: LA ESPIGA"))
        self.assertTrue(casos.revisar_textos(caso, "la espiga lo pidió"),
                        "la guarda tiene que ignorar mayúsculas y tildes")

    def test_con_permiso_el_nombre_si_puede_salir(self) -> None:
        caso = casos.cargar()["taller"]
        self.assertEqual(casos.revisar_textos(caso, "Panadería La Espiga nos dejó contarlo"), [])

    def test_la_lista_prohibido_bloquea_aunque_haya_permiso(self) -> None:
        """`permiso` tapa el nombre; `prohibido` es otra cosa y manda igual (datos privados)."""
        caso = casos.cargar()["taller"]
        self.assertTrue(casos.revisar_textos(caso, "le subimos las regalías"))

    def test_no_bloquea_una_palabra_que_solo_contiene_el_nombre(self) -> None:
        """Buscar por trozo bloquearía el habla normal y tumbaría reels buenos."""
        caso = casos.cargar()["panaderia"]
        self.assertEqual(casos.revisar_textos(caso, "la espigada mesa del taller"), [])

    def test_el_prompt_lleva_escrita_la_prohibicion(self) -> None:
        """Si la prohibición solo vive en la guarda, se paga una llamada para que la rechace."""
        sin_permiso = next(e for e in (casos.elegir(semilla=n) for n in range(10))
                           if not e["permiso"])
        self.assertIn("PROHIBIDO NOMBRAR AL CLIENTE", casos.texto_para_prompt(sin_permiso))


class TestPruebaDeEntregable(unittest.TestCase):
    """Un README no es un trabajo: lo que separa un caso de un proyecto planeado."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self.tmp.name)
        self.banco = self.raiz / "casos"
        self.banco.mkdir()
        self.proyectos = self.raiz / "Proyectos"
        self.proyectos.mkdir()
        self.parches = [
            mock.patch.object(casos, "CASOS_DIR", self.banco),
            mock.patch.object(casos, "LOG", self.raiz / "casos_log.md"),
            mock.patch.object(casos_scout, "RAICES", (self.proyectos,)),
            mock.patch.object(casos_scout, "DESCARTES", self.raiz / "descartados.json"),
        ]
        for p in self.parches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def _proyecto(self, nombre: str, *, docs: bool = True, entregables: int = 0) -> Path:
        ruta = self.proyectos / nombre
        (ruta / "out").mkdir(parents=True)
        if docs:
            (ruta / "README.md").write_text(f"# {nombre}\n\nLo que hace.", encoding="utf-8")
        for i in range(entregables):
            (ruta / "out" / f"pieza_{i}.mp4").write_bytes(b"x")
        return ruta

    def _veredicto(self, nombre: str) -> dict:
        return next(c for c in casos_scout.escanear() if c["nombre"] == nombre)

    def test_un_proyecto_planeado_no_es_un_caso(self) -> None:
        self._proyecto("Solo Plan", entregables=0)
        v = self._veredicto("Solo Plan")
        self.assertEqual(v["veredicto"], "todavia_no")
        self.assertIn("planeado", v["motivo"])

    def test_un_proyecto_con_entregables_si_entra(self) -> None:
        self._proyecto("Hecho De Verdad", entregables=4)
        self.assertEqual(self._veredicto("Hecho De Verdad")["veredicto"], "si")

    def test_una_carpeta_sin_documentacion_no_entra(self) -> None:
        self._proyecto("Muda", docs=False, entregables=9)
        self.assertEqual(self._veredicto("Muda")["veredicto"], "no")

    def test_un_caso_escrito_a_mano_tapa_sus_carpetas(self) -> None:
        """Sin esto el mismo trabajo tendría dos fichas y saldría dos veces en el feed."""
        self._proyecto("Carpeta Vieja", entregables=5)
        ficha = FICHA.format(clave="mio", permiso="no", prohibido="nada").replace(
            "clave: mio", "clave: mio\nproyectos: Carpeta Vieja")
        (self.banco / "mio.md").write_text(ficha, encoding="utf-8")
        self.assertEqual(self._veredicto("Carpeta Vieja")["veredicto"], "ya_en_el_banco")

    def test_un_proyecto_marcado_como_privado_no_se_mira(self) -> None:
        """El trabajo confidencial existe y es buen caso, pero el modelo no sabe qué es secreto."""
        ruta = self._proyecto("Disenos Privados", entregables=9)
        (ruta / ".sin-casos").write_text("", encoding="utf-8")
        v = self._veredicto("Disenos Privados")
        self.assertEqual(v["veredicto"], "privado")
        self.assertEqual(v["docs"], "", "ni siquiera se leyeron sus documentos")

    def test_sin_motores_ni_api_key_no_escribe_nada(self) -> None:
        """Sin cascada gratis disponible y sin ANTHROPIC_API_KEY, no hay a qué caer."""
        self._proyecto("Hecho De Verdad", entregables=4)
        with mock.patch.object(casos_scout.llm_router, "generar",
                                side_effect=casos_scout.llm_router.ErrorMotorCascada("sin motores")):
            res = casos_scout.incorporar(cfg={})
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "cascada_gratis_fallo_y_sin_api_key")
        self.assertEqual(list(self.banco.glob("*.md")), [])

    def test_un_proyecto_que_falla_dos_veces_queda_en_cuarentena(self) -> None:
        """Si no, Lui paga la misma llamada rechazada todos los días."""
        self._proyecto("Imposible", entregables=4)
        with mock.patch.object(casos_scout, "redactar",
                               return_value={"ok": False, "error": "guarda: palabra_precio"}):
            self.assertFalse(casos_scout.incorporar(cfg={"ANTHROPIC_API_KEY": "k"})["ok"])
        self.assertEqual(self._veredicto("Imposible")["veredicto"], "descartado")
        self.assertEqual(casos_scout.incorporar(cfg={"ANTHROPIC_API_KEY": "k"})["nuevos"], 0)
        # pero pedirlo por su nombre sí vuelve a intentarlo: la cuarentena frena el ciclo
        # automático, no a Raymond
        with mock.patch.object(casos_scout, "redactar",
                               return_value={"ok": False, "error": "otra vez"}) as redactar:
            casos_scout.incorporar("Imposible", cfg={"ANTHROPIC_API_KEY": "k"})
        self.assertEqual(redactar.call_count, 1)


class TestRevisarBorrador(unittest.TestCase):
    """El borrador del modelo pasa por una pared antes de entrar al banco."""

    BUENO = {
        "como_se_dice": "una panadería de barrio",
        "que_cambio": "pasó de la libreta a una sola pantalla",
        "nicho": "panaderia",
        "ve": ["lista", "ficha", "bandeja"],
        "angulos": [
            {"clave": "uno", "tension": "La libreta se mojó y se fue el lunes entero."},
            {"clave": "dos", "tension": "Nadie sabe cuántos panes salieron si faltó quien apunta."},
            {"clave": "tres", "tension": "El pedido grande llegó por una nota de voz a las once."},
        ],
    }

    def test_un_borrador_limpio_pasa(self) -> None:
        self.assertEqual(casos_scout.revisar_borrador(dict(self.BUENO)), [])

    def test_objeto_que_el_motor_no_dibuja_se_rechaza(self) -> None:
        malo = dict(self.BUENO, ve=["lista", "dragon", "ficha"])
        self.assertTrue(any("no sabe dibujar" in f for f in casos_scout.revisar_borrador(malo)))

    def test_una_cadena_donde_el_esquema_pide_lista_no_rompe_nada(self) -> None:
        """Pasó de verdad: llegó "lista, ficha, bandeja" y el código la leyó letra por letra."""
        malo = dict(self.BUENO, ve="lista, ficha, bandeja")
        self.assertEqual(casos_scout.revisar_borrador(malo), [])

    def test_dos_angulos_iguales_con_otras_palabras_se_rechazan(self) -> None:
        malo = dict(self.BUENO, angulos=[
            {"clave": "uno", "tension": "La libreta se mojó y se fue el lunes entero."},
            {"clave": "dos", "tension": "Se mojó la libreta y el lunes entero se fue."},
            {"clave": "tres", "tension": "El pedido grande llegó por una nota de voz a las once."},
        ])
        self.assertTrue(any("son el mismo" in f for f in casos_scout.revisar_borrador(malo)))

    def test_una_cifra_en_pantalla_se_rechaza(self) -> None:
        malo = dict(self.BUENO, que_cambio="pasó de 4 horas a 1 hora")
        self.assertTrue(casos_scout.revisar_borrador(malo))

    def test_un_precio_se_rechaza(self) -> None:
        malo = dict(self.BUENO, que_cambio="bajó el precio de la hora de trabajo")
        self.assertTrue(casos_scout.revisar_borrador(malo))


class TestBancoRealIntacto(unittest.TestCase):
    """El banco de verdad tiene que ser legible y coherente, y nadie debe haberlo tocado."""

    def test_los_casos_reales_se_cargan_todos(self) -> None:
        reales = casos.cargar()
        self.assertGreaterEqual(len(reales), 4, "el banco real perdió casos")
        for clave, caso in reales.items():
            self.assertGreaterEqual(len(caso["angulos"]), 3, f"{clave} tiene menos de 3 ángulos")
            for v in caso["ve"]:
                self.assertIn(v, casos_scout.VOCABULARIO_VE,
                              f"{clave} pide un objeto que el motor no dibuja: {v}")

    def test_ningun_caso_sin_permiso_se_delata_a_si_mismo(self) -> None:
        """El nombre real vive en el archivo; lo que no puede es colarse en `como_se_dice`."""
        for clave, caso in casos.cargar().items():
            if caso["permiso"]:
                continue
            motivos = casos.revisar_textos(caso, caso["como_se_dice"], caso["que_cambio"],
                                           *caso["angulos"].values())
            self.assertEqual(motivos, [], f"{clave} nombra al cliente en su propio material")


if __name__ == "__main__":
    unittest.main(verbosity=2)
