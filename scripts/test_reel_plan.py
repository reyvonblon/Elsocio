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

RAIZ = Path(__file__).resolve().parent.parent


def _simular(n: int, semilla: int = 2000) -> tuple[list[dict], int]:
    """n planes seguidos, sin tocar el log real. Devuelve (serie, cuántos se relajaron)."""
    previas: list[dict] = []
    serie: list[dict] = []
    relajados = 0
    original = rp.leer_log
    original_cola = rp.planes_en_cola
    rp.leer_log = lambda: previas  # noqa: ARG005
    # También la cola: desde que el planificador mira las piezas encoladas que aún no están
    # en el log (para no proponer mañana el plan que ya espera turno), una simulación que no
    # la aísle estaría midiendo las cuotas contra los reels REALES del proyecto.
    rp.planes_en_cola = lambda: []  # noqa: ARG005
    try:
        for i in range(n):
            plan = rp.proponer(semilla=semilla + i)
            relajados += 1 if plan.pop("_relajado", None) else 0
            serie.append(plan)
            previas.insert(0, plan)
    finally:
        rp.leer_log = original
        rp.planes_en_cola = original_cola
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


class PielPorFormato(unittest.TestCase):
    """La piel (`src/socio/piel.tsx`) tiene que cubrir los OCHO formatos, y ser distinta.

    `pielDe` termina en `?? PIEL.b2b`: un formato sin entrada no rompe el render, se queda
    silenciosamente con la piel del B2B. Es decir, el fallo volvería exactamente con la cara
    del problema original —dos reels que son el mismo video— y sin un solo error en consola.
    Por eso se comprueba aquí y no se confía en que alguien se acuerde.

    Se lee el TSX con una expresión regular a propósito: no hay forma de importar TypeScript
    desde Python y montar `node` solo para esto costaría más de lo que vale. Lo único que se
    pregunta es qué formatos tienen entrada y con qué material y tipografía, que son campos
    de una línea.
    """

    PIEL = RAIZ / "redes" / "video-logo" / "src" / "socio" / "piel.tsx"

    def _entradas(self) -> dict[str, dict[str, str]]:
        import re
        texto = self.PIEL.read_text(encoding="utf-8")
        cuerpo = texto.split("export const PIEL:", 1)[1]
        entradas: dict[str, dict[str, str]] = {}
        for formato in rp.FORMATOS:
            m = re.search(rf"^  {formato}: \{{(.*?)^  \}}", cuerpo, re.S | re.M)
            if not m:
                continue
            bloque = m.group(1)
            campos = {}
            for campo in ("material", "fuente", "esquina"):
                c = re.search(rf"\b{campo}: ([^,\n]+)", bloque)
                if c:
                    campos[campo] = c.group(1).strip()
            # `material` puede venir del ayudante `papel(...)` extendido con `...papel(`
            if "material" not in campos and "...papel(" in bloque:
                campos["material"] = '"papel"'
            entradas[formato] = campos
        return entradas

    def test_los_ocho_formatos_tienen_piel(self):
        entradas = self._entradas()
        faltan = [f for f in rp.FORMATOS if f not in entradas]
        self.assertEqual(faltan, [], f"sin piel propia (caerían en la del b2b): {faltan}")

    def test_ningun_par_de_formatos_comparte_material_y_tipografia(self):
        """Compartir material está permitido; compartir material Y tipografía, no.

        `primera` y `errores` son los dos de papel, y `caso` y `pregunta` los dos
        fotográficos: con cinco materiales y ocho formatos, dos tienen que emparejarse. Lo que
        los separa es el soporte (hoja crema contra bloc amarillo) y la familia tipográfica.
        Si además coincidiera la tipografía, serían el mismo reel con otro texto.
        """
        entradas = self._entradas()
        vistos: dict[tuple[str, str], str] = {}
        for formato, campos in entradas.items():
            clave = (campos.get("material", ""), campos.get("fuente", ""))
            self.assertNotIn(
                clave, vistos,
                f"{formato} y {vistos.get(clave)} comparten material Y tipografía: {clave}")
            vistos[clave] = formato

    def test_hay_al_menos_un_formato_sin_esquina(self):
        """La esquina `● RÓTULO … @elsociotuia` estaba en los seis reels y es el tic más
        reconocible de una pieza hecha en serie. Al menos un formato tiene que prescindir."""
        esquinas = [c.get("esquina", "") for c in self._entradas().values()]
        self.assertIn('"ninguna"', esquinas)
        self.assertGreaterEqual(len(set(esquinas)), 3, f"solo {set(esquinas)} formas de esquina")


class TestPresupuestoDeDuracion(unittest.TestCase):
    """El eje `ritmo` cambia la densidad, NO el largo (`reel_plan.PRESUPUESTO_RITMO`).

    El dato que lo manda: la pieza de 16 s retuvo el 53% y la de 23,5 s el 27%. Si el
    presupuesto creciera con el ritmo —como pedía el prompt hasta el 2026-11-30: "pausado =
    35-45 s, 7 a 8 bloques"— un tercio de los reels viviría justo ahí.
    """

    def test_ningun_ritmo_puede_pasar_de_22_segundos(self):
        for ritmo in rp.PRESUPUESTO_RITMO:
            techo_pal = rp.pared(ritmo)["palabras"][1]
            self.assertLessEqual(rp.segundos_estimados(techo_pal, ritmo), rp.TECHO_SEGUNDOS + 0.5,
                                 f"{ritmo} deja pasar un reel de más de {rp.TECHO_SEGUNDOS:.0f} s")

    def test_el_presupuesto_no_crece_con_el_ritmo(self):
        """`pausado` no puede pedir más palabras que `rapido`: se sumaría a la voz lenta."""
        palabras = {r: rp.presupuesto(r)["palabras"][1] for r in ("rapido", "medio", "pausado")}
        self.assertGreater(palabras["rapido"], palabras["pausado"],
                           f"pausado pide igual o más palabras que rapido: {palabras}")
        duraciones = {r: rp.segundos_estimados(p, r) for r, p in palabras.items()}
        self.assertLess(max(duraciones.values()) - min(duraciones.values()), 6.0,
                        f"los tres ritmos tienen que caer en la misma ventana: {duraciones}")

    def test_rechaza_los_guiones_largos_que_ya_se_hicieron(self):
        """Los números reales de los seis primeros reels, que es de donde salió la regla."""
        casos = {  # (ritmo, palabras, bloques) -> ¿debería rechazarse?
            ("pausado", 113, 8): True,    # b2b, 38,6 s
            ("pausado", 98, 8): True,     # comparativo, 34,6 s
            ("medio", 89, 8): True,       # errores, 30,2 s
            ("medio", 86, 8): True,       # demo, 30,3 s
            ("rapido", 64, 7): False,     # caso, 21,1 s
            ("rapido", 59, 8): False,     # primera, 19,8 s
        }
        for (ritmo, palabras, bloques), debe_fallar in casos.items():
            frases = ["palabra " * (palabras // bloques)] * bloques
            frases[-1] += "palabra " * (palabras - rp.contar_palabras(frases))
            self.assertEqual(rp.contar_palabras(frases), palabras)
            fallos = rp.revisar_presupuesto(ritmo, frases)
            self.assertEqual(bool(fallos), debe_fallar, f"{ritmo}/{palabras} pal -> {fallos}")

    def test_los_guiones_ya_registrados_no_se_tumban(self):
        """Un guion que ya está en `reels_log.md` es una pieza ya renderizada (en cola o
        publicada): rechazarla no la acorta, solo bloquearía un `repiel_reels.py` seguro."""
        guiones = rp.cargar_guiones()
        previas = rp.leer_log()
        for clave, g in guiones.items():
            if not rp.ya_registrado(g["bloques"][0]["voz"], previas):
                continue
            fallos = [f for f in rp.revisar_guion(clave, g) if f.startswith("presupuesto")]
            self.assertEqual(fallos, [], f"{clave} ya está en el log y se tumbó por presupuesto")

    def test_el_prompt_y_el_codigo_dicen_lo_mismo(self):
        """`texto_presupuesto()` es lo que lee el modelo: si se desincroniza del código, el
        cerebro escribe a un objetivo y la guarda rechaza con otro."""
        texto = rp.texto_presupuesto()
        for ritmo, pre in rp.PRESUPUESTO_RITMO.items():
            self.assertIn(ritmo, texto)
            self.assertIn(f"{pre['palabras'][0]} a {pre['palabras'][1]} palabras", texto)
            cmin, cmax = rp.horquilla_bloques_cerebro(ritmo)
            self.assertIn(f"{cmin} a {cmax} bloques", texto)


class LaGuardaDeEscena(unittest.TestCase):
    """La guarda que antes solo corría en la vía automática y ahora también sobre `guiones.json`.

    Nace del 30-nov: los guiones escritos a mano entraban directos al motor sin que nadie
    comprobara que la escena se podía dibujar ni que el eje `visual` del plan se respetaba.
    Era justo al revés de como tenía que ser — el guion a mano es el que nadie revisa dos
    veces. Estas pruebas rompen el guion a propósito y exigen que la guarda lo vea.
    """

    @staticmethod
    def _guion_bueno() -> dict:
        import copy
        g = copy.deepcopy(rp.cargar_guiones()["mito"])
        return g

    def test_una_escena_sin_campos_no_pasa(self):
        g = self._guion_bueno()
        g["bloques"][1]["ve"] = {"k": "dato"}          # `dato` necesita valor y pie
        fallos = rp.revisar_guion("prueba", g)
        self.assertTrue(any("escena" in f for f in fallos), fallos)

    def test_una_vista_inventada_no_pasa(self):
        g = self._guion_bueno()
        g["bloques"][1]["ve"] = {"k": "collage"}
        fallos = rp.revisar_guion("prueba", g)
        self.assertTrue(any("escena" in f for f in fallos), fallos)

    def test_una_animacion_que_no_es_un_verbo_no_pasa(self):
        g = self._guion_bueno()
        g["bloques"][1]["anim"] = "fundido"
        fallos = rp.revisar_guion("prueba", g)
        self.assertTrue(any("escena" in f for f in fallos), fallos)

    def test_el_plan_no_puede_quedar_de_adorno(self):
        """Si el plan pide `tipografia` y las escenas son otra cosa, el eje no pinta nada."""
        g = self._guion_bueno()
        for b in g["bloques"]:
            b["ve"] = {"k": "pieza", "id": "ficha"}
            b["anim"] = "entra"
        fallos = rp.revisar_guion("prueba", g)
        self.assertTrue(any("de adorno" in f for f in fallos), fallos)

    def test_los_guiones_de_verdad_siguen_pasandola(self):
        for clave, g in rp.cargar_guiones().items():
            fallos = [f for f in rp.revisar_guion(clave, g)
                      if f.startswith(("escena:",)) or "de adorno" in f]
            self.assertEqual(fallos, [], f"{clave}: {fallos}")


class NoCopiarNiCambiandoLasPalabras(unittest.TestCase):
    """El caso real del 30-nov, convertido en prueba.

    El cerebro tenía delante «La foto del apartamento vacío es lo primero que ve el
    interesado» y la orden expresa de no parecerse. Escribió «¿Por qué ese apartamento vacío
    lleva meses sin una sola oferta?». Raymond lo llamó por su nombre: cambiarle las palabras
    a un trabajo prestado. Comparten solo dos palabras con contenido de nueve —0,22 de
    parecido, por debajo de cualquier umbral razonable— y aun así son el mismo reel.
    """

    VIEJO = "La foto del apartamento vacío es lo primero que ve el interesado"
    NUEVO = "¿Por qué ese apartamento vacío lleva meses sin una sola oferta?"

    def test_el_gancho_reescrito_no_pasa(self):
        motivo = rp.parecido_a_alguno(self.NUEVO, [self.VIEJO])
        self.assertTrue(motivo, "el gancho reescrito tiene que caerse")
        self.assertIn("apartamento vacio", motivo)

    def test_el_gancho_reordenado_tampoco(self):
        motivo = rp.parecido_a_alguno("El interesado ve primero la foto vacía del apartamento",
                                      [self.VIEJO])
        self.assertTrue(motivo)

    def test_un_gancho_de_verdad_distinto_si_pasa(self):
        """La guarda no puede volverse tan dura que no deje escribir."""
        for bueno in ("Cuarenta y ocho horas.",
                      "Tres cosas hacen que pierdas el pedido en el mensaje.",
                      "El render no se hace para enamorar al cliente."):
            self.assertEqual(rp.parecido_a_alguno(bueno, [self.VIEJO]), "", bueno)

    def test_los_ocho_guiones_reales_no_chocan_entre_si(self):
        ganchos = [g["gancho"] for g in rp.escritos_a_mano()]
        for i, g in enumerate(ganchos):
            motivo = rp.parecido_a_alguno(g, ganchos[:i])
            self.assertEqual(motivo, "", f"{g!r} choca: {motivo}")


class ElPorteroDeLaPuerta(unittest.TestCase):
    """La última red, antes de que Instagram reciba la pieza.

    Raymond: *"no puedo arriesgarme a que repita mucho si estoy ocupado y no puedo auditar el
    perfil en 3-4 días, qué tal suba 2-3 reels exactamente iguales"*. Todas las demás defensas
    corren cuando la pieza se ESCRIBE; si alguna se salta —una pieza vieja que seguía en cola,
    un guion metido a mano, un arreglo a medias— nadie vuelve a mirar. Esta mira en la puerta,
    donde ya da igual cómo llegó la pieza hasta ahí.
    """

    PLAN = {"formato": "caso", "publico": "empresa", "estructura": "problema-solucion",
            "narrador": "primera", "gancho": "polemica", "visual": "zoom", "ritmo": "rapido",
            "cierre": "marca"}

    def _publicado(self, **cambios):
        return [{"id": 28, "plan": {**self.PLAN, **cambios.get("plan", {})},
                 "nicho": cambios.get("nicho", "ecommerce-catalogo-visual"),
                 "gancho": cambios.get("gancho", "Tu catálogo no necesita más fotos.")}]

    def _pieza(self, *, plan=None, nicho="otro-nicho", gancho="Un gancho cualquiera y distinto."):
        import json
        nota = f"[socio] {json.dumps({'plan': plan or self.PLAN}, ensure_ascii=False)}" if plan else ""
        return {"tipo": "video", "nicho": nicho, "gancho": gancho, "nota": nota}

    def test_frena_el_mismo_plan(self):
        import ig_publisher
        motivo = ig_publisher._por_que_se_parece(self._pieza(plan=self.PLAN), self._publicado())
        self.assertIn("campos del plan", motivo)

    def test_frena_el_mismo_nicho_que_el_anterior(self):
        import ig_publisher
        pieza = self._pieza(plan={**self.PLAN, "formato": "mito", "visual": "datos",
                                  "ritmo": "pausado", "narrador": "tercera"},
                            nicho="ecommerce-catalogo-visual")
        self.assertIn("mismo nicho", ig_publisher._por_que_se_parece(pieza, self._publicado()))

    def test_frena_el_gancho_reescrito(self):
        import ig_publisher
        pieza = self._pieza(plan={**self.PLAN, "formato": "mito", "visual": "datos",
                                  "ritmo": "pausado", "narrador": "tercera"},
                            gancho="Lo que le falta a tu catálogo no son más fotos.")
        self.assertIn("gancho", ig_publisher._por_que_se_parece(pieza, self._publicado()))

    def test_deja_salir_un_reel_de_verdad_distinto(self):
        """Un portero que no deja pasar nada es tan inútil como no tenerlo."""
        import ig_publisher
        pieza = self._pieza(
            plan={"formato": "mito", "publico": "local", "estructura": "comparacion",
                  "narrador": "tercera", "gancho": "pregunta", "visual": "tipografia",
                  "ritmo": "pausado", "cierre": "contraste"},
            nicho="autores-kdp-amazon",
            gancho="Tu libro no está mal escrito. Está mal encontrado.")
        self.assertEqual(ig_publisher._por_que_se_parece(pieza, self._publicado()), "")

    def test_una_historia_no_la_mira(self):
        """La regla es solo entre REELS: una historia puede reforzar el mismo tema."""
        import ig_publisher
        pieza = {**self._pieza(plan=self.PLAN), "tipo": "historia"}
        self.assertEqual(ig_publisher._por_que_se_parece(pieza, self._publicado()), "")


class ElDesvioNoEsUnFreno(unittest.TestCase):
    """La regla de Raymond que manda sobre el portero.

    *"Que sí publique, pero los que ya están en cola y que pasen el portero, o que genere
    otro, y que el copiado quede pendiente de revisión... porque en una cuenta con gran flujo
    un día sin publicar es más peligroso que 20 días sin publicar en una cuenta chica."*

    O sea: el portero aparta, no cierra. Quedarse sin publicar es el último recurso.
    """

    def test_existe_el_estado_revision_y_no_es_descartado(self):
        import database
        self.assertIn("revision", database.CONTENT_ESTADOS)
        self.assertIn("descartado", database.CONTENT_ESTADOS)
        self.assertNotEqual("revision", "descartado")

    def test_el_panel_la_muestra_y_deja_decidir(self):
        """Si el panel no la pinta, 'decide Raymond' es mentira: no la vería nunca."""
        import panel_mensajes
        self.assertIn("revision", panel_mensajes.CONTENIDO_COLOR)
        fuente = Path(panel_mensajes.__file__).read_text(encoding="utf-8")
        self.assertIn('est_crudo in ("generado", "revision")', fuente,
                      "sin botón de publicar, una pieza en revisión no se puede rescatar")
        self.assertIn("Publicar igual", fuente)
        self.assertIn("[frenado]", fuente, "hay que enseñar POR QUÉ se paró")

    def test_el_ciclo_intenta_un_repuesto_antes_de_rendirse(self):
        import ig_publisher
        self.assertTrue(hasattr(ig_publisher, "_intentar_pieza_de_emergencia"))
        fuente = Path(ig_publisher.__file__).read_text(encoding="utf-8")
        # El orden importa: primero se aparta la repetida, después se busca repuesto, y solo
        # al final se devuelve "sin publicar".
        i_desvio = fuente.index('estado="revision"')
        i_repuesto = fuente.index("_intentar_pieza_de_emergencia(cfg)")
        i_rendirse = fuente.index("reels_frenados_y_sin_repuesto")
        self.assertLess(i_desvio, i_repuesto)
        self.assertLess(i_repuesto, i_rendirse)

    def test_el_repuesto_nunca_tumba_el_ciclo(self):
        """Si el cerebro falla o no hay saldo, se devuelve el motivo y la vida sigue."""
        import ig_publisher
        res = ig_publisher._intentar_pieza_de_emergencia({"ANTHROPIC_API_KEY": ""})
        self.assertIn("creada", res)
        self.assertFalse(res["creada"])


class LoQueLuiVeDeLoEscritoAMano(unittest.TestCase):
    """Un guion escrito a mano no puede ser invisible para el cerebro.

    Vive en `guiones.json` y no entra en `content_queue` hasta que se renderiza; las dos
    defensas anti-repetición leían solo la cola. Resultado: el 30-nov Lui escribió un reel del
    mismo nicho y el mismo objeto que uno ya escrito esa mañana, sin poder saberlo.
    """

    def test_devuelve_nicho_y_gancho_de_cada_guion(self):
        escritos = rp.escritos_a_mano()
        self.assertGreaterEqual(len(escritos), 6)
        for g in escritos:
            self.assertTrue(g["gancho"], g)
            self.assertIn("clave", g)

    def test_el_cerebro_los_bloquea(self):
        import content_brain
        bloqueados = content_brain._nichos_de_reel_a_evitar()
        nichos_a_mano = {g["nicho"] for g in rp.escritos_a_mano() if g["nicho"]}
        # Todos menos, como mucho, el que la válvula suelta cuando no queda ninguno libre.
        fuera = nichos_a_mano - bloqueados
        self.assertLessEqual(len(fuera), 1, f"estos no se están bloqueando: {fuera}")

    def test_la_valvula_no_suelta_uno_recien_escrito_a_mano(self):
        """Soltar justo el que se acaba de escribir a mano sería el choque que esto evita."""
        import content_brain
        libres = content_brain._nichos_disponibles() - content_brain._nichos_de_reel_a_evitar()
        recien = {g["nicho"] for g in rp.escritos_a_mano()
                  if g["clave"] in ("mito", "pregunta") and g["nicho"]}
        self.assertEqual(libres & recien, set(), "soltó un nicho recién usado a mano")


class LoQueLuiSabe(unittest.TestCase):
    """El prompt del cerebro y el código tienen que decir lo mismo.

    Es la lección de §19 escrita como prueba: la tabla de familias estaba COPIADA a mano en el
    prompt, y una copia se desincroniza en la primera familia nueva — el modelo escribe contra
    una tabla y la guarda rechaza contra otra, que es un día sin contenido por una coma.
    """

    def test_el_prompt_lleva_todas_las_familias_del_codigo(self):
        import content_brain
        import reel_visual
        prompt = content_brain.construir_system_prompt_contenido()
        for visual, vistas in reel_visual.FAMILIA_VISUAL.items():
            self.assertIn(f"{visual} -> {'/'.join(vistas)}", prompt,
                          f"el prompt no le enseña a Lui la familia {visual!r}")

    def test_el_prompt_le_dice_que_el_motor_encoge_solo(self):
        import content_brain
        prompt = content_brain.construir_system_prompt_contenido()
        self.assertIn("UNA cosa por plano", prompt)

    def test_le_dice_que_no_se_preocupe_del_tamano(self):
        import reel_visual
        self.assertIn("tipografia -> palabra/sello", reel_visual.texto_familias())


class ElAltoDeCadaComposicion(unittest.TestCase):
    """`LUGAR` tiene que declarar cuánto sitio hay, o `Encaja` no puede encajar nada.

    El 30-nov el objeto pisaba el subtítulo y se arregló subiéndolo 218 px A OJO, contra las
    piezas que existían ese día. La pieza más alta siguiente lo habría roto otra vez. Ahora
    cada composición declara su `alto` y el motor encoge lo que no quepa; esta prueba es lo
    que impide que una composición nueva se quede sin declararlo.
    """

    def test_las_seis_composiciones_declaran_su_alto(self):
        src = (rp.RAIZ / "redes" / "video-logo" / "src" / "socio" / "cromo.tsx").read_text(encoding="utf-8")
        import re
        # desde el objeto literal, no desde el tipo: dentro del tipo hay un campo `soporte` que
        # el regex confundía con una composición más.
        ini = src.index("}> = {", src.index("export const LUGAR"))
        bloque = src[ini:src.index("// ------", ini)]
        composiciones = re.findall(r"^  (\w+): \{", bloque, re.M)
        self.assertEqual(len(composiciones), 6, composiciones)
        for c in composiciones:
            trozo = bloque[bloque.index(f"  {c}: {{"):]
            trozo = trozo[:trozo.index("\n  },")]
            self.assertRegex(trozo, r"alto: \d+", f"la composición {c!r} no declara `alto`")

    def test_el_motor_usa_encaja(self):
        """Si alguien quita `Encaja` del cuadro, la guarda estructural desaparece sin ruido."""
        src = (rp.RAIZ / "redes" / "video-logo" / "src" / "ReelSocio.tsx").read_text(encoding="utf-8")
        self.assertIn("<Encaja caja={caja}>", src)
        self.assertIn("lugar.alto", src)


class MaterialYSoporteNoSeRepiten(unittest.TestCase):
    """El 01-dic salieron seguidos `errores` y `primera` (ambos papel claro sobre negro).

    Aunque el `formato` era distinto, en el feed se veían como la misma hoja flotando con
    otro nicho. El planificador debe bloquear el mismo material seguido Y dos hojas claras
    seguidas (`primera`, `errores`, `comparativo`), incluso con `con_cuota=False`.
    """

    def test_mapa_material_sincronizado_con_piel_tsx(self):
        self.assertEqual(set(rp.MATERIAL_DE_FORMATO), set(rp.FORMATOS))
        entradas = PielPorFormato()._entradas()
        for fmt, campos in entradas.items():
            mat_tsx = campos.get("material", "").strip('"')
            self.assertEqual(
                rp.MATERIAL_DE_FORMATO[fmt], mat_tsx,
                f"{fmt}: reel_plan dice {rp.MATERIAL_DE_FORMATO[fmt]!r} y piel.tsx dice {mat_tsx!r}",
            )

    def test_rechaza_errores_y_primera_seguidos_aunque_cambien_todos_los_ejes(self):
        previo = {
            "formato": "errores", "publico": "local", "estructura": "problema-solucion",
            "narrador": "segunda", "gancho": "numero", "visual": "objeto",
            "ritmo": "medio", "cierre": "marca",
        }
        nuevo = {
            "formato": "primera", "publico": "empresa", "estructura": "cronologica",
            "narrador": "tercera", "gancho": "en-accion", "visual": "zoom",
            "ritmo": "pausado", "cierre": "contraste",
        }
        motivos = rp.validar(nuevo, [previo], con_cuota=False)
        self.assertTrue(any("mismo material" in m for m in motivos), motivos)

    def test_rechaza_dos_hojas_claras_seguidas(self):
        previo = {
            "formato": "comparativo", "publico": "independiente", "estructura": "comparacion",
            "narrador": "tercera", "gancho": "pregunta", "visual": "partido",
            "ritmo": "pausado", "cierre": "pregunta-flotando",
        }
        nuevo = {
            "formato": "primera", "publico": "empresa", "estructura": "cronologica",
            "narrador": "primera", "gancho": "confesion", "visual": "zoom",
            "ritmo": "rapido", "cierre": "contraste",
        }
        motivos = rp.validar(nuevo, [previo], con_cuota=False)
        self.assertTrue(any("hojas claras" in m for m in motivos), motivos)

    def test_tanda_de_30_nunca_repite_material_ni_hoja_clara_seguida(self):
        serie, relajados = _simular(30, semilla=3000)
        self.assertEqual(relajados, 0)
        for i in range(1, len(serie)):
            f_act, f_prev = serie[i]["formato"], serie[i - 1]["formato"]
            self.assertNotEqual(f_act, f_prev, f"reel {i + 1} repite formato {f_act}")
            self.assertNotEqual(
                rp.material_de(f_act), rp.material_de(f_prev),
                f"reel {i + 1} repite material {rp.material_de(f_act)} ({f_prev} -> {f_act})",
            )
            self.assertFalse(
                f_act in rp.SOPORTE_CLARO and f_prev in rp.SOPORTE_CLARO,
                f"reel {i + 1} pone dos hojas claras seguidas ({f_prev} -> {f_act})",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
