#!/usr/bin/env python3
"""Batería en seco del Cerebro Autónomo Completo: voz humana, contenido, IG oficial y panel.

Cero red real, cero gasto de API y cero cambios en `data/el_socio.db` ni en
`contexto/RESULTADOS_MERCADO.md` (verificados con huella SHA-256 en cada prueba).
"""

from __future__ import annotations

import email
import hashlib
import json
import logging
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import autopilot_dispatcher  # noqa: E402
import content_brain  # noqa: E402
import content_manager
import casos  # noqa: E402
import reel_plan  # noqa: E402
import database  # noqa: E402
import ig_publisher  # noqa: E402
import instalar_piloto  # noqa: E402
import log_socio  # noqa: E402
import panel_mensajes  # noqa: E402
import panel_server  # noqa: E402
import prospect_hunter  # noqa: E402
import sales_agent  # noqa: E402
import socio_cerebro  # noqa: E402
import tunel_panel  # noqa: E402
import voice_engine  # noqa: E402

DB_REAL = PROJECT_ROOT / "data" / "el_socio.db"
RESULTADOS_REAL = PROJECT_ROOT / "contexto" / "RESULTADOS_MERCADO.md"

CABECERA_RESULTADOS = (
    "# Resultados de mercado\n\n## Registro\n"
    "<!-- filas al FINAL. Nada debajo de la tabla. -->\n"
    "| Fecha | Nicho | Ángulo usado | Canal | Cantidad | Resultado | Nota |\n"
    "|---|---|---|---|---|---|---|\n"
    "| 2026-01-01 | fila-base | prueba | correo | 2 | silencio | Intocable. |\n"
)


def huella(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest() if ruta.exists() else "(no existe)"


class BaseAutonoma(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)
        self.db = self.tmp_dir / "test.db"
        self.resultados = self.tmp_dir / "RESULTADOS_MERCADO.md"
        self.resultados.write_text(CABECERA_RESULTADOS, encoding="utf-8")

        self.p_db = mock.patch.object(database, "DB_PATH", self.db)
        self.p_res1 = mock.patch.object(autopilot_dispatcher, "RESULTADOS_FILE", self.resultados)
        self.p_res2 = mock.patch.object(content_brain, "RESULTADOS_FILE", self.resultados)
        self.p_run_cm = mock.patch.object(
            content_manager.subprocess, "run",
            return_value=mock.Mock(returncode=0, stdout="ok", stderr=""),
        )
        self.p_db.start()
        self.p_res1.start()
        self.p_res2.start()
        self.mock_render = self.p_run_cm.start()
        database.init_db()

        # Estas pruebas apuntan al `tool_use` pagado (reintentos, guardas, `api.call_count`).
        # La cascada $0 va primero en `crear_pieza_del_dia`, así que hay que cortarla en seco
        # aquí para no pegarle de verdad a `claude -p` en cada corrida: su propia cobertura
        # vive en `test_llm_router.py` / `test_casos.py`.
        self.parche_cascada_gratis = mock.patch.object(
            content_brain.llm_router, "generar",
            side_effect=content_brain.llm_router.ErrorMotorCascada("cascada deshabilitada en test"),
        )
        self.parche_cascada_gratis.start()
        self.addCleanup(self.parche_cascada_gratis.stop)

        # `reels_log.md` es un archivo REAL del proyecto, igual que la BD: si una prueba lo
        # escribe, bloquea combinaciones de verdad y el render siguiente se cae con
        # "ya salió 2 veces en los últimos 12". Pasó el 2026-11-28 y tumbó dos muestras.
        self.reels_log = Path(self.tmp.name) / "reels_log.md"
        self.parche_log = mock.patch.object(reel_plan, "LOG", self.reels_log)
        self.parche_log.start()
        self.addCleanup(self.parche_log.stop)

        # `casos_log.md` es lo mismo para el banco de casos: un ángulo anotado por una prueba
        # queda quemado PARA SIEMPRE (un ángulo se usa una vez y no vuelve). Pasó el 30-nov:
        # las pruebas se comieron cuatro ángulos reales antes de que nadie publicara nada.
        self.casos_log = Path(self.tmp.name) / "casos_log.md"
        self.parche_casos = mock.patch.object(casos, "LOG", self.casos_log)
        self.parche_casos.start()
        self.addCleanup(self.parche_casos.stop)

        # `guiones.json` es el tercero de la lista, y se sumó el 30-nov: desde que el cerebro
        # también mira los guiones ESCRITOS A MANO para no repetirlos (eran invisibles y podía
        # escribir dos veces el mismo reel), una prueba que leyera el archivo real se
        # encontraría los ocho nichos del proyecto bloqueados y fallaría por algo que no tiene
        # nada que ver con lo que prueba.
        self.guiones = Path(self.tmp.name) / "guiones.json"
        self.guiones.write_text("{}", encoding="utf-8")
        self.parche_guiones = mock.patch.object(reel_plan, "GUIONES", self.guiones)
        self.parche_guiones.start()
        self.addCleanup(self.parche_guiones.stop)

        # El plan de seis ejes es aleatorio por diseño (dentro de lo que permite el registro),
        # que es lo que queremos en producción y lo que haría inestables estas pruebas.
        self.parche_plan = mock.patch.object(
            reel_plan, "proponer_varios",
            side_effect=lambda n, semilla=None: [dict(PLAN_PRUEBA) for _ in range(n)])
        self.parche_plan.start()
        self.addCleanup(self.parche_plan.stop)

        self.addCleanup(self._verificar_reales_intactos, huella(DB_REAL), huella(RESULTADOS_REAL))
        self.addCleanup(self.p_run_cm.stop)
        self.addCleanup(self.p_res2.stop)
        self.addCleanup(self.p_res1.stop)
        self.addCleanup(self.p_db.stop)
        self.addCleanup(self.tmp.cleanup)

    def _verificar_reales_intactos(self, db_antes: str, md_antes: str) -> None:
        self.assertEqual(huella(DB_REAL), db_antes, "se modificó data/el_socio.db")
        self.assertEqual(huella(RESULTADOS_REAL), md_antes, "se modificó RESULTADOS_MERCADO.md")


# ----------------------------------------- 1. Nichos sin precios y Landing
class TestAutoresDeAmazon(unittest.TestCase):
    """El descubrimiento de autores parte de Amazon, que es donde están de verdad.

    Un buscador web preguntado por "autor libro contacto" devuelve medios que ESCRIBEN
    sobre libros: el 04-dic-2026 los 4 únicos leads del nicho KDP eran El Comercio,
    Xataka y una app. En Amazon, en cambio, el autor ya demostró que paga por publicar.
    Estas pruebas usan HTML fijo: no tocan la red.
    """

    # Estructura real de una tarjeta de resultado de amazon.es (diciembre 2026).
    def _tarjeta(self, asin: str, titulo: str, autor: str) -> str:
        return (
            f'data-asin="{asin}"'
            f'<h2 aria-label="{titulo}" class="a-size-medium"><span>{titulo}</span></h2></a> '
            f'<div class="a-row a-size-base a-color-secondary"><div class="a-row">'
            f'<span class="a-size-base">de </span>'
            f'<span class="a-size-base">{autor}</span>'
            f'<span class="a-letter-space"></span>'
        )

    def _doc(self, filas) -> str:
        return "<html><body>" + "".join(
            self._tarjeta(a, t, au) for a, t, au in filas) + 'data-asin="ZZZZZZZZZZ"</body></html>'

    def test_extrae_autor_y_titulo_reales(self) -> None:
        doc = self._doc([
            ("B0AAAAAAAA", "Construye hábitos inquebrantables: crea rutinas", "René Torres Jugo"),
            ("B0BBBBBBBB", "Tu fuerza te pertenece: autoestima y hábitos", "Daniel Mayoral Moreno"),
        ])
        with mock.patch.object(prospect_hunter, "_fetch_url", return_value=(200, doc)):
            res = prospect_hunter.amazon_buscar_autores("libro habitos", mercado="ES")
        self.assertEqual([r["autor"] for r in res],
                         ["René Torres Jugo", "Daniel Mayoral Moreno"])
        self.assertEqual(res[0]["asin"], "B0AAAAAAAA")
        self.assertIn("hábitos inquebrantables", res[0]["titulo"])
        self.assertEqual(res[0]["mercado"], "ES")

    def test_descarta_autores_de_editorial_grande(self) -> None:
        """Un autor con editorial detrás ya tiene quien le traduzca: no es cliente."""
        doc = self._doc([
            ("B0CCCCCCCC", "Deja de ser tú: la mente crea la realidad", "Joe Dispenza"),
            ("B0DDDDDDDD", "El poder de merecer: un método de cuatro pasos", "Claudia Martínez"),
        ])
        with mock.patch.object(prospect_hunter, "_fetch_url", return_value=(200, doc)):
            res = prospect_hunter.amazon_buscar_autores("libro coaching", mercado="ES")
        self.assertEqual([r["autor"] for r in res], ["Claudia Martínez"])

    def test_exige_titulo_en_espanol(self) -> None:
        """La búsqueda mezcla inglés y portugués aunque se le pida es_ES."""
        doc = self._doc([
            ("B0EEEEEEEE", "The Habit Trap: Start the New Year off right", "Markham Heid"),
            ("B0FFFFFFFF", "Quem Agradece Não Reclama: o segredo do mindset", "Michel Helal"),
            ("B0GGGGGGGG", "Empieza ahora: principios para recuperar tu tiempo", "Carlos Margheritti"),
        ])
        with mock.patch.object(prospect_hunter, "_fetch_url", return_value=(200, doc)):
            res = prospect_hunter.amazon_buscar_autores("libro productividad", mercado="ES")
        self.assertEqual([r["autor"] for r in res], ["Carlos Margheritti"])

    def test_descarta_lo_que_no_es_nombre_de_persona(self) -> None:
        for basura in ("Vendido por:", "A.M. A.M.", "Edición en Inglés", "X", "Varios autores",
                       "Autor 123", "de"):
            with self.subTest(basura=basura):
                self.assertFalse(prospect_hunter._amz_nombre_valido(basura))
        for bueno in ("Marcelo Cruz", "César García-Rincón de Castro", "Laura Falces"):
            with self.subTest(bueno=bueno):
                self.assertTrue(prospect_hunter._amz_nombre_valido(bueno))

    def test_amazon_caido_no_rompe_nada(self) -> None:
        """amazon.com devuelve 503 a cualquier petición sin navegador: no es excepción."""
        with mock.patch.object(prospect_hunter, "_fetch_url", return_value=(503, "")):
            self.assertEqual(prospect_hunter.amazon_buscar_autores("x", mercado="USA"), [])

    def test_sin_correo_real_el_autor_no_entra(self) -> None:
        """Cero datos inventados: sin web o sin correo verificado, el autor se descarta."""
        doc = self._doc([("B0HHHHHHHH", "El método de la claridad: guía para tu vida",
                          "Gisella Meneses Olmos")])
        with mock.patch.object(prospect_hunter, "_fetch_url", return_value=(200, doc)), \
             mock.patch.object(prospect_hunter, "search_duckduckgo_urls", return_value=[]), \
             mock.patch.object(prospect_hunter, "guardar_prospectos") as guardar, \
             mock.patch.object(prospect_hunter.time, "sleep"):
            res = prospect_hunter.descubrir_autores_amazon(
                needed=2, mercados=("ES",), max_categorias=1, dry_run=True)
        self.assertEqual(res["listos"], 0)
        self.assertEqual(res["sin_web"], 1)
        guardar.assert_not_called()

    def test_el_dossier_lleva_el_libro_para_que_el_correo_sea_concreto(self) -> None:
        doc = self._doc([("B0IIIIIIII", "Volver a empezar: hábitos para la vida", "Marcela Ríos")])
        ficha = {"nombre": "Marcela Ríos", "empresa": "Marcela Ríos", "correo": "hola@marcelarios.es",
                 "website": "https://marcelarios.es", "dossier": "Coach de hábitos.", "whatsapp": ""}
        with mock.patch.object(prospect_hunter, "_fetch_url", return_value=(200, doc)), \
             mock.patch.object(prospect_hunter, "search_duckduckgo_urls",
                               return_value=["https://marcelarios.es/"]), \
             mock.patch.object(prospect_hunter, "scrape_site_contact", return_value=ficha), \
             mock.patch.object(prospect_hunter, "verify_domain_mx", return_value=True), \
             mock.patch.object(prospect_hunter.time, "sleep"):
            res = prospect_hunter.descubrir_autores_amazon(
                needed=1, mercados=("ES",), max_categorias=1, dry_run=True)
        self.assertEqual(res["listos"], 1)
        item = res["items"][0]
        self.assertEqual(item["correo"], "hola@marcelarios.es")
        self.assertEqual(item["nicho"], "autores-kdp-amazon")
        self.assertEqual(item["mercado"], "ES")
        # Sin el título real, el correo en frío vuelve a ser genérico.
        self.assertIn("Volver a empezar", item["dossier"])
        self.assertIn("B0IIIIIIII", item["dossier"])
        self.assertIn("solo en español", item["dossier"])

    def test_no_le_escribe_a_un_desconocido_citando_un_libro_que_no_escribio(self) -> None:
        """La web hallada debe ser PROBABLEMENTE del autor, o el autor se descarta.

        Preguntado por el nombre de un autor real, el buscador devolvió zoominfo,
        corporationwiki y un periódico. Sin esta prueba el motor tomaba el primer sitio
        con correo y le escribía "vi que tu libro X está en Amazon" a alguien que nunca
        escribió ese libro: no es un correo perdido, es quedar como un estafador.
        """
        ph = prospect_hunter
        titulo = "Empieza ahora: principios para recuperar tu tiempo"
        self.assertTrue(ph._web_es_del_autor(
            "<html><h1>Carlos Margheritti</h1><p>Autor. Contacto</p></html>",
            "Carlos Margheritti", titulo, "carlosm.es"))
        # El dominio armado con su nombre también es prueba.
        self.assertTrue(ph._web_es_del_autor(
            "<html>Bienvenido a mi sitio</html>", "Marcela Rios", titulo, "marcelarios.es"))
        # Los apellidos juntos bastan: en su propia web puede firmar solo así.
        self.assertTrue(ph._web_es_del_autor(
            "<html>Blog de Meneses Olmos, psicologa</html>",
            "Gisella Meneses Olmos", titulo, "gmo.es"))
        # El título SOLO no basta, y no es teoría: en la corrida del 04-dic-2026 una
        # fundación que menciona el tema del libro pasó por autora de ese libro. Una web
        # que cite el título sin nombrar a quien lo escribió puede ser una librería, una
        # reseña o una página del mismo tema.
        for basura in ("<html>ZoomInfo company directory. Find contacts.</html>",
                       "<html>CorporationWiki: buscar empresas</html>",
                       "<html>Publimetro: noticias de hoy</html>",
                       "<html>Fundacion Kairos: Empieza ahora es nuestro lema</html>",
                       ""):
            with self.subTest(basura=basura[:28]):
                self.assertFalse(ph._web_es_del_autor(
                    basura, "Carlos Margheritti", titulo, "zoominfo.com"))

    def test_una_web_ajena_no_se_convierte_en_lead(self) -> None:
        """De punta a punta: el buscador devuelve basura y NO sale ningún lead."""
        ph = prospect_hunter
        doc = self._doc([("B0JJJJJJJJ", "Empieza ahora: recupera tu tiempo", "Carlos Margheritti")])
        ficha_ajena = {"nombre": "ZoomInfo", "empresa": "ZoomInfo",
                       "correo": "sales@empresa-ajena.com", "website": "https://empresa-ajena.com",
                       "dossier": "", "whatsapp": ""}
        with mock.patch.object(ph, "_fetch_url", side_effect=lambda url, **kw: (
                (200, doc) if "amazon" in url else (200, "<html>ZoomInfo directory</html>"))), \
             mock.patch.object(ph, "search_duckduckgo_urls",
                               return_value=["https://empresa-ajena.com/"]), \
             mock.patch.object(ph, "scrape_site_contact", return_value=ficha_ajena) as raspar, \
             mock.patch.object(ph, "verify_domain_mx", return_value=True), \
             mock.patch.object(ph.time, "sleep"):
            res = ph.descubrir_autores_amazon(
                needed=1, mercados=("ES",), max_categorias=1, dry_run=True)
        self.assertEqual(res["listos"], 0)
        self.assertEqual(res["web_no_era_del_autor"], 1)
        # Ni se gastó el raspado del sitio ajeno.
        raspar.assert_not_called()

    def test_un_buzon_de_negocio_chico_lo_lee_el_dueno(self) -> None:
        """`info@` NO descarta a nadie por sí solo: decide el tamaño del negocio.

        La regla vieja ("buzón de empresa, no una persona que decide") es de empresa
        grande y se le aplicaba a micro-negocios: el 04-dic-2026 había 115 leads
        descartados así, el 71% de TODOS los descartes, y al revisarlos a mano eran
        cafés, estudios de diseño y agencias de tres personas. Buscarles "la persona
        real" no sirvió (0 de 10): esa persona no existe en su web porque el buzón ES
        la persona.
        """
        ph = prospect_hunter
        chico = "<html>Somos un estudio de diseño. Portafolio. Contacto.</html>"
        grande = ("<html>Trabaja con nosotros. Nuestras sedes. PQRS. "
                  "Línea de atención al cliente.</html>")

        # Dominio gratuito = negocio chico, sin discusión: un Gmail no tiene departamento.
        self.assertTrue(ph.buzon_lo_lee_el_dueno("cafealtoperfil@gmail.com", grande))
        # Dominio propio + web sin señales de recepción = el dueño lo abre.
        self.assertTrue(ph.buzon_lo_lee_el_dueno("info@plusdigitalweb.com", chico))
        self.assertTrue(ph.buzon_lo_lee_el_dueno("tato@tatoestudio.com", chico))
        # Con señales de empresa con filtro humano, ahí sí se descarta.
        self.assertFalse(ph.buzon_lo_lee_el_dueno("info@granempresa.com", grande))
        self.assertFalse(ph.buzon_lo_lee_el_dueno("", chico))

    def test_el_rescate_solo_mira_descartados_por_buzon(self) -> None:
        """Volver a un lead descartado por NO ENCAJAR es gastar una visita en balde.

        La consulta decía buscar "los descartados por publicar buzón" y en realidad
        tomaba cualquier `no_interesado` ordenado por el más reciente: repasaba un
        diario, una clínica y un gremio —ya decididos— y no llegaba nunca a los que sí
        tenían arreglo. Medido: 8 dominios revisados, 8 que no debían estar ahí.
        """
        import sqlite3
        import tempfile

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "p.db"
        with mock.patch.object(database, "DB_PATH", db):
            database.init_db()
            casos = [
                ("si@chico.com", "Buzón", "Descartado: buzón de empresa, no una persona.", 1),
                ("no@diario.com", "Diario", "No encaja: es un medio de noticias.", 0),
                ("no@rival.com", "Rival", "Es un competidor: vende lo mismo.", 0),
                ("no@sinweb.com", "Sin web", "Descartado: buzón de empresa.", 0),  # sin website
            ]
            for correo, empresa, notas, _ in casos:
                database.upsert_lead(
                    name="", company=empresa, email=correo, nicho="x", source="t",
                    stage="no_interesado", notes=notas,
                    website="" if empresa == "Sin web" else f"https://{correo.split('@')[1]}")
            hallados = {f["email"] for f in database.leads_descartados_por_buzon(limit=50)}
        self.assertEqual(hallados, {"si@chico.com"})

    def test_espana_y_mexico_ya_no_estan_bloqueados(self) -> None:
        """La ficha pedía esos autores y el buscador los tiraba por su dominio."""
        for dom in ("marcelarios.es", "autorcoach.mx", "libro.com.mx"):
            with self.subTest(dom=dom):
                self.assertFalse(prospect_hunter._is_blocked_domain(dom))
        # Pero el Estado, las universidades y los medios siguen fuera.
        for dom in ("sep.gob.mx", "unal.edu.co", "elpais.com", "expansion.com", "xataka.com"):
            with self.subTest(dom=dom):
                self.assertTrue(prospect_hunter._is_blocked_domain(dom))

    def test_el_mercado_es_existe_de_verdad(self) -> None:
        self.assertEqual(database._normalizar_mercado("ES"), "ES")
        self.assertEqual(database._normalizar_mercado("España"), "ES")
        self.assertEqual(database._normalizar_mercado("USA"), "USA")
        self.assertEqual(database._normalizar_mercado(""), "CO")
        self.assertIn("ES", database.resumen_mercados())


class TestNichoSinPreciosYLanding(unittest.TestCase):
    def test_recorta_precios_de_todos_los_nichos_reales(self) -> None:
        esperados = {
            "automatizacion-agencias-estudios",
            "ecommerce-catalogo-visual",
            "fichas-tecnicas-ropa",
            "modelado-3d-espacios",
        }
        archivos = [p.stem for p in sorted(sales_agent.NICHOS_DIR.glob("*.md")) if not p.name.startswith("_")]
        self.assertTrue(esperados.issubset(set(archivos)), f"faltan nichos: {archivos}")
        for slug in archivos:
            with self.subTest(slug=slug):
                limpio = sales_agent.cargar_contexto_nicho_sin_precios(slug)
                self.assertTrue(limpio, "quedó vacío")
                self.assertIn("Dolor", limpio)
                self.assertNotIn("Precio de referencia", limpio)
                self.assertNotIn("Queries", limpio)
                self.assertEqual(sales_agent.revisar_guarda_precios(limpio), [],
                                 f"se coló un precio en {slug}: {limpio}")
        consolidado = sales_agent.cargar_todos_los_nichos_sin_precios()
        self.assertTrue(consolidado)
        self.assertEqual(sales_agent.revisar_guarda_precios(consolidado), [])

    def test_nichos_activos_enfocan_el_motor_en_un_solo_nicho(self) -> None:
        """El interruptor `settings.nichos_activos` limita a quién se busca y a quién se escribe.

        Existe porque el round-robin reparte parejo entre nichos, y el 04-dic-2026 eso
        significaba repartir 165 correos entre 11 nichos sin una sola venta mientras el
        único que ya había cobrado (`autores-kdp-amazon`) llevaba 0 correos enviados.
        """
        with mock.patch.object(database, "nichos_activos", return_value=("autores-kdp-amazon",)):
            queries = prospect_hunter.load_nicho_queries()
        self.assertTrue(queries, "con un nicho activo el buscador se quedó sin consultas")
        self.assertEqual({nicho for _, _, nicho in queries}, {"autores-kdp-amazon"})

        # Vacío = todos los nichos, igual que antes de que el interruptor existiera.
        with mock.patch.object(database, "nichos_activos", return_value=()):
            todas = prospect_hunter.load_nicho_queries()
        self.assertGreater(len({nicho for _, _, nicho in todas}), 1)

    def test_prospect_hunter_intercala_nichos_cubre_4_ciudades_y_filtra_ruido(self) -> None:
        # El intercalado se prueba con TODOS los nichos a la vista: `settings.nichos_activos`
        # puede estar enfocando el motor en uno solo (así quedó el 04-dic con KDP) y eso es
        # correcto en producción, pero aquí taparía justo lo que este test mide.
        with mock.patch.object(database, "nichos_activos", return_value=()):
            queries = prospect_hunter.load_nicho_queries()
        self.assertGreaterEqual(len(queries), 40)
        # Primeras 4 queries deben venir de 4 nichos distintos (round-robin real).
        primeros_4_nichos = {nicho for _, _, nicho in queries[:4]}
        self.assertEqual(len(primeros_4_nichos), 4, queries[:4])
        texto_total = " ".join(q for q, _, _ in queries)
        for ciudad in ("Madrid", "Barcelona", "Miami", "Houston"):
            self.assertIn(ciudad, texto_total)

        self.assertTrue(prospect_hunter._is_blocked_domain("unidadeditorial.es"))
        self.assertTrue(prospect_hunter._is_blocked_domain("alcaldia.gov.co"))
        self.assertTrue(prospect_hunter._is_blocked_domain("unal.edu.co"))
        self.assertFalse(prospect_hunter._is_blocked_domain("estudiocreativo.com.co"))

        cands = prospect_hunter._clean_email_candidates(
            "mailto:gestionhumana@marca.com.co info@marca.com.co attcliente@unidadeditorial.es",
            "marca.com.co",
        )
        self.assertEqual(cands, ["info@marca.com.co"])

        antes_db = huella(DB_REAL)
        with mock.patch.object(prospect_hunter, "search_duckduckgo_urls", return_value=["https://marca1.es/"]), \
             mock.patch.object(prospect_hunter, "scrape_site_contact", return_value={
                 "nombre": "Equipo Marca", "empresa": "Marca", "correo": "hola@marca1.es",
                 "whatsapp": "", "nicho": "ecommerce-catalogo-visual",
                 "industria": "E-commerce", "servicio": "E-commerce", "mercado": "ES",
             }):
            res = prospect_hunter.discover_new_prospects(needed=1, max_queries=2, dry_run=True)
        self.assertEqual(len(res), 1)
        self.assertEqual(huella(DB_REAL), antes_db)

    def test_bloquea_path_traversal_en_nicho(self) -> None:
        self.assertEqual(sales_agent.cargar_contexto_nicho_sin_precios("../../.env"), "")
        self.assertEqual(sales_agent.cargar_contexto_nicho_sin_precios("_plantilla"), "")

    def test_system_prompt_carga_skills_de_calidad(self) -> None:
        prompt = sales_agent.construir_system_prompt()
        self.assertIn("Humanizer", prompt)
        self.assertIn("Psicología y estatus", prompt)
        self.assertIn("Editor implacable", prompt)

    def test_extraer_campos_landing_conserva_telefono_y_correo(self) -> None:
        raw = (
            "From: Web3Forms <notify@web3forms.com>\r\n"
            "Subject: Nuevo mensaje — landing El Socio\r\n"
            "Content-Type: text/plain; charset=utf-8\r\n\r\n"
            "telefono: +57 300 555 8899\r\n"
            "email: cliente@marca.co\r\n"
            "mensaje: Necesito fichas técnicas urgentes para mi colección.\r\n"
        ).encode("utf-8")
        msg = email.message_from_bytes(raw)
        campos = autopilot_dispatcher.extraer_campos_landing(msg, correo_propio="elsociotuia@gmail.com")
        self.assertEqual(campos["telefono"], "+57 300 555 8899")
        self.assertEqual(campos["correo"], "cliente@marca.co")
        self.assertIn("WhatsApp: +57 300 555 8899", campos["resumen"])
        self.assertIn("fichas técnicas", campos["resumen"])


# ----------------------------------------- 2. Motor de Voz Humana Sincronizada

class TestVozHumanaSincronizada(unittest.TestCase):
    def test_limpiar_para_locucion_quita_punto_medio_y_urls(self) -> None:
        limpio = voice_engine.limpiar_para_locucion(
            "Cuéntanos tu problema · link en bio https://reyvonblon.github.io/Elsocio/"
        )
        self.assertNotIn("·", limpio)
        self.assertNotIn("https://", limpio)
        # "linc" y no "link": `RESPELEO_LOCUCION` reescribe los extranjerismos como SUENAN en
        # español porque la voz es de base italiana y los lee en su idioma. Solo afecta a la
        # locución, nunca al subtítulo en pantalla.
        self.assertEqual(limpio, "Cuéntanos tu problema. linc en bio.")

    def test_sec_ms_gec_v2_tiene_formato_criptografico_valido(self) -> None:
        tok = voice_engine.generar_sec_ms_gec(1700000100.0)
        partes = tok.split("-")
        self.assertEqual(len(partes), 2)
        self.assertEqual(len(partes[0]), 16)
        self.assertEqual(len(partes[1]), 64)
        self.assertEqual(tok, voice_engine.generar_sec_ms_gec(1700000150.0),
                         "dentro de la misma ventana de 5 min el token debe ser estable")

    def test_timeline_sincroniza_cada_bloque_sin_cortar_frases_largas(self) -> None:
        # Gancho largo de 3.4s + 2 bloques + cierre de 2.2s
        tl = voice_engine.calcular_timeline_reel([3.4, 1.2, 2.5, 2.2], n_bloques=2)
        t_bloques = tl["tiemposBloques"]
        t_cierre = tl["tiempoCierre"]
        self.assertEqual(len(t_bloques), 2)
        self.assertGreater(t_bloques[0], 3.5, "el bloque 1 pisó al gancho largo")
        self.assertGreater(t_bloques[1], t_bloques[0] + 1.8)
        self.assertGreater(t_cierre, t_bloques[1] + 2.5, "el cierre pisó al bloque 2")
        self.assertGreaterEqual(tl["duracion_total_seg"], t_cierre + 2.2 + 0.5)

    def test_voz_bloquea_precios_antes_de_llamar_a_red(self) -> None:
        props = {
            "gancho": "Te cobro 80000 pesos por el render",
            "bloques": ["Uno", "Dos"],
            "cierre": "Escríbeme",
        }
        with self.assertRaises(voice_engine.GuardaVozBloqueada):
            voice_engine.narrar_reel(props, Path("/tmp/no_se_crea.m4a"), dry_run=True)

    def test_narrar_reel_dry_run_devuelve_props_sincronizados_sin_red(self) -> None:
        props = {
            "gancho": "El taller te entregó algo distinto a lo que pediste.",
            "bloques": ["Otra vez.", "No fue mala suerte.", "Fue la ficha técnica."],
            "cierre": "Cuéntanos tu problema · link en bio",
            "escena": "contraste",
        }
        res = voice_engine.narrar_reel(props, Path("/tmp/no_se_crea.m4a"), dry_run=True)
        self.assertTrue(res["ok"])
        self.assertTrue(res["dry_run"])
        self.assertEqual(len(res["props"]["tiemposBloques"]), 3)
        self.assertGreater(res["props"]["duracionFrames"], 180)

    def test_seleccion_automatica_de_proveedor_humano(self) -> None:
        self.assertEqual(voice_engine.elegir_proveedor({}), "edge_neural")
        self.assertEqual(voice_engine.elegir_proveedor({"OPENAI_API_KEY": "sk-x"}), "openai")
        self.assertEqual(voice_engine.elegir_proveedor(
            {"OPENAI_API_KEY": "sk-x", "ELEVENLABS_API_KEY": "el-x"}), "elevenlabs")

    def test_humanizar_texto_para_voz_agrega_pausas_de_contraste_y_cierre(self) -> None:
        bloque = voice_engine.humanizar_texto_para_voz(
            "En el segundo cortan a la primera pero sin perder tela", rol="bloque"
        )
        self.assertIn("En el segundo, cortan", bloque)
        self.assertIn(", pero sin perder tela.", bloque)

        cierre = voice_engine.humanizar_texto_para_voz(
            "No seas el Taller A Sé el Taller B Con El Socio, te lo solucionamos",
            rol="cierre",
        )
        self.assertEqual(
            cierre,
            'No seas el Taller "A". Sé el Taller "B". Con El Socio te lo solucionamos.',
        )
        self.assertNotIn("Taller, A", cierre)

        remate = voice_engine.humanizar_texto_para_voz(
            "Te va a salir algo... de otra calidad totalmente diferente.", rol="bloque"
        )
        self.assertIn("...", remate)

    def test_inferir_xml_lang_y_rate_relativo_4_tiempos(self) -> None:
        self.assertEqual(voice_engine.inferir_xml_lang("es-CO-GonzaloNeural"), "es-CO")
        self.assertEqual(voice_engine.inferir_xml_lang("es-MX-JorgeNeural"), "es-MX")
        self.assertEqual(voice_engine.inferir_xml_lang("it-IT-GiuseppeMultilingualNeural"), "es-CO")
        self.assertTrue(voice_engine.es_voz_multilingual("it-IT-GiuseppeMultilingualNeural"))
        self.assertFalse(voice_engine.es_voz_multilingual("es-CO-GonzaloNeural"))
        self.assertEqual(voice_engine.ajustar_rate_relativo("+4%", 4), "+8%")
        self.assertEqual(voice_engine.ajustar_rate_relativo("+4%", -6), "-2%")

    def test_agrupar_fases_reel_separa_gancho_lado_a_pivote_b_y_cierre(self) -> None:
        frases = [
            "Dos marcas sacan colección esta semana.",
            "Una manda una foto por WhatsApp al taller.",
            "En el primer taller, el patronista adivina las medidas.",
            "En el segundo, cortan a la primera.",
            'No seas el Taller "A". Sé el Taller "B". Con El Socio te lo solucionamos.',
        ]
        fases = voice_engine.agrupar_fases_reel(frases, n_bloques=3)
        self.assertEqual([f["fase"] for f in fases], ["gancho", "lado_a", "pivote_b", "cierre"])
        self.assertEqual(fases[1]["indices"], [1, 2])
        self.assertEqual(fases[2]["indices"], [3])
        self.assertGreater(fases[1]["delta_rate"], fases[3]["delta_rate"],
                           "el cierre debe bajar velocidad frente al desarrollo")
        self.assertAlmostEqual(fases[2]["pausa_previa_seg"], voice_engine.PAUSA_PIVOTE_AB_SEG)

    def test_el_eje_ritmo_cambia_de_verdad_la_voz(self) -> None:
        """Los tres ritmos del plan tienen que SONAR distinto, no solo verse distinto.

        Hasta el 2026-11-29 `rapido`, `medio` y `pausado` se locutaban exactamente igual: el
        eje decidía el cromo y nada más. Era la mitad de "son los mismos videos". Esta prueba
        fija las dos palancas (tasa de palabra y respiración) y que no se pisen entre sí.
        """
        frases = [
            "Cuarenta y ocho horas.",
            "Ese es el promedio de una empresa mediana.",
            "Nadie espera dos días.",
            "El Socio hace que ninguno se quede sin respuesta.",
        ]
        base = "+4%"
        tasas = {}
        for ritmo in ("rapido", "medio", "pausado"):
            fases = voice_engine.agrupar_fases_reel(frases, n_bloques=2, ritmo=ritmo)
            rb = voice_engine.ajustar_rate_relativo(base, voice_engine.DELTAS_RATE_RITMO[ritmo])
            tasas[ritmo] = [
                int(voice_engine.ajustar_rate_relativo(rb, int(f["delta_rate"])).rstrip("%"))
                for f in fases
            ]
            # la respiración acompaña a la tasa: un locutor rápido no solo habla rápido
            self.assertAlmostEqual(
                float(fases[-1]["pausa_previa_seg"]),
                round(voice_engine.PAUSA_PRE_CIERRE_SEG * voice_engine.FACTOR_PAUSA_RITMO[ritmo], 3),
                places=2,
            )

        # La comparación va FASE A FASE, no entre los rangos completos: el cierre de un reel
        # rápido puede ir más lento que el desarrollo de uno medio, y eso es la dinámica de
        # cuatro tiempos funcionando, no un fallo. Lo que no puede pasar es que la MISMA fase
        # suene igual en dos ritmos — que es justo lo que pasaría si los topes de
        # `ajustar_rate_relativo` clampearan y nadie se enterara.
        for i in range(len(tasas["medio"])):
            self.assertGreater(tasas["rapido"][i], tasas["medio"][i], f"fase {i}: {tasas}")
            self.assertGreater(tasas["medio"][i], tasas["pausado"][i], f"fase {i}: {tasas}")
        # y la dinámica de cuatro tiempos sobrevive dentro de cada ritmo
        for ritmo, t in tasas.items():
            self.assertGreater(t[1], t[-1], f"{ritmo}: el cierre debe frenar frente al desarrollo")

        # un plan sin ritmo (o con uno inventado) no puede romper la locución
        self.assertEqual(voice_engine.ritmo_de_props({"plan": {"ritmo": "pausado"}}), "pausado")
        self.assertEqual(voice_engine.ritmo_de_props({"plan": {"ritmo": "turbo"}}), "medio")
        self.assertEqual(voice_engine.ritmo_de_props({}), "medio")

    def test_esculpir_pausas_pcm_recorta_silencio_muerto_y_remapea_tiempos(self) -> None:
        import array
        import math
        sr = 24000
        # 0.40s tono + 0.96s silencio muerto + 0.40s tono (1.76s total)
        tono = array.array("h", [int(12000 * math.sin(2 * math.pi * 220 * i / sr)) for i in range(int(0.40 * sr))])
        silencio_muerto = array.array("h", [0] * int(0.96 * sr))
        crudo = array.array("h", list(tono) + list(silencio_muerto) + list(tono))

        esculpido, mapa = voice_engine.esculpir_pausas_pcm(crudo, sr, max_pausa_seg=0.22)
        dur_esculpida = len(esculpido) / sr
        self.assertLess(dur_esculpida, 1.25, "el silencio muerto de 0.96s debió recortarse a ~0.22s")
        self.assertGreater(dur_esculpida, 0.90, "no debe comerse la voz activa")

        # El segundo tono arrancaba en 1.36s; tras recortar ~0.74s debe mapearse cerca de ~0.62s.
        t_segundo = voice_engine.mapear_tiempo_esculpido(1.36, mapa)
        self.assertGreater(t_segundo, 0.50)
        self.assertLess(t_segundo, 0.78)

        unido, offsets = voice_engine.unir_fases_pcm([(tono, 0.0), (tono, 0.38)], sr=sr)
        self.assertEqual(len(offsets), 2)
        self.assertAlmostEqual(offsets[0], 0.0, places=2)
        self.assertAlmostEqual(offsets[1], 0.78, places=2)
        self.assertGreater(len(unido), len(tono) * 2)

    def test_extraer_inicios_desde_marcas_soporta_varias_oraciones_por_bloque(self) -> None:
        frases = [
            "Dos marcas sacan colección.",
            "Una improvisa. La otra usa ficha.",
            "No seas el Taller A. Sé el Taller B. Con El Socio, te lo solucionamos.",
        ]
        marcas = [
            {"offset_seg": 0.0},
            {"offset_seg": 2.0},
            {"offset_seg": 3.5},
            {"offset_seg": 5.2},
            {"offset_seg": 6.4},
            {"offset_seg": 7.6},
        ]
        inicios = voice_engine._extraer_inicios_desde_marcas(frases, marcas, 9.5)
        self.assertEqual(len(inicios), 3)
        self.assertAlmostEqual(inicios[0], round(voice_engine.INICIO_LOCUCION_SEG + 0.0, 3))
        self.assertAlmostEqual(inicios[1], round(voice_engine.INICIO_LOCUCION_SEG + 2.0, 3))
        self.assertAlmostEqual(inicios[2], round(voice_engine.INICIO_LOCUCION_SEG + 5.2, 3))



# ----------------------------------------- 3. Cerebro Autónomo de Contenido

# El plan de seis ejes lo elige `reel_plan` al azar dentro de lo que permite el registro, que
# es justo lo que queremos en producción y justo lo que no queremos en una prueba. Aquí se fija
# uno con visual `objeto` (familia pieza/lista) y los storyboards de los fixtures lo respetan.
PLAN_PRUEBA = {
    "formato": "caso", "publico": "local", "estructura": "problema-solucion",
    "narrador": "tercera", "gancho": "confesion", "visual": "objeto",
    "ritmo": "medio", "cierre": "resumen",
}


def _planos_pieza(*piezas: str) -> list[dict]:
    """Un storyboard válido del motor `socio`: una pieza dibujada por frase."""
    return [{"ve": "pieza", "pieza": pz, "anim": an, "etiqueta": "EN PANTALLA"}
            for pz, an in zip(piezas, ("entra", "cae", "barre", "empuja", "golpe", "late", "apila", "entra"))]


class TestCerebroContenido(BaseAutonoma):
    CFG = {
        "ANTHROPIC_API_KEY": "clave-falsa",
        "SALES_AGENT_MODEL": "claude-sonnet-5",
        "SALES_AGENT_MAX_DAILY_USD": "0.50",
        "CONTENT_MAX_DAILY_PIECES": "1",
    }

    def _respuesta_pieza(self, **campos) -> dict:
        base = {
            "tipo": "video",
            "nicho": "fichas-tecnicas-ropa",
            "gancho": "El patronista adivinó las medidas de tu colección.",
            # 4 bloques + gancho = 5 frases y 45 palabras: cae dentro del presupuesto de
            # `reel_plan` para CUALQUIERA de los tres ritmos (el plan lo elige el código y
            # cambia en cada corrida). Antes eran 23 palabras, que el suelo rechaza: un reel
            # de 7 segundos no tiene arco.
            "bloques": [
                "No fue culpa del taller ni de la máquina.",
                "Le faltaba el plano técnico con costuras y avíos.",
                "Nos mandas tu boceto y lo dejamos especificado.",
                "El taller produce exacto y el lote sale igual.",
            ],
            "cierre": "Cuéntanos tu problema · link en bio",
            "caption": "Mandar a confeccionar sin ficha clara sale caro en tela y tiempo.\nCuéntanos qué vas a producir en el link de la bio.",
            "escena": "contraste",
            "etiquetas": ["SIN FICHA", "RESUELTO"],
            "planos": _planos_pieza("regla", "lista", "ficha", "grid", "boton"),
            "remate": "El taller deja de adivinar.",
        }
        base.update(campos)
        return {
            "stop_reason": "tool_use",
            "content": [{"type": "tool_use", "id": "tu_c1", "name": "proponer_pieza", "input": base}],
            "usage": {"input_tokens": 1000, "output_tokens": 200},
        }

    def test_vender_va_primero_no_llama_api_si_tope_usd_lleno(self) -> None:
        database.log_agent_action(
            lead_id=1, turno=1, modelo="claude-sonnet-5",
            herramienta="llamada_api", costo_usd=0.50,
        )
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("gastó sobre el tope")) as api:
            res = content_brain.CerebroContenido(dict(self.CFG)).crear_pieza_del_dia()
        self.assertFalse(res["ok"])
        self.assertIn("Vender va primero", res["motivo"])
        self.assertEqual(api.call_count, 0)

    def test_respeta_cuota_diaria_de_piezas_antes_de_la_api(self) -> None:
        content_manager.encolar(tipo="post", gancho="Ya había una pieza hoy.")
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("excedió cuota diaria")) as api:
            res = content_brain.CerebroContenido(dict(self.CFG)).crear_pieza_del_dia()
        self.assertFalse(res["ok"])
        self.assertIn("Cuota diaria", res["motivo"])
        self.assertEqual(api.call_count, 0)

    def test_autocorrige_si_el_modelo_cuela_un_precio_y_suma_al_tope_compartido(self) -> None:
        con_precio = self._respuesta_pieza(gancho="Ahorra 50000 pesos en tu taller")
        limpia = self._respuesta_pieza()
        with mock.patch.object(sales_agent, "llamar_api", side_effect=[con_precio, limpia]) as api:
            res = content_brain.CerebroContenido(dict(self.CFG)).crear_pieza_del_dia(renderizar=True)
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["creada"])
        self.assertEqual(api.call_count, 2)
        self.assertGreater(database.agent_cost_today_usd(), 0.0)
        pieza = database.get_content(int(res["id"]))
        self.assertEqual(pieza["estado"], "generado")

    def test_storyboard_del_modelo_llega_a_la_cola_y_tooltip_con_cifra_se_autocorrige(self) -> None:
        # Sucio por dos motivos a la vez: una etiqueta con una cifra (la guarda de precios
        # revisa también lo que se LEE en pantalla, no solo la voz) y un plano sin `ve`,
        # que es una escena vacía y tumba la pieza entera.
        planos_sucios = [
            {"ve": "pieza", "pieza": "regla", "anim": "entra", "etiqueta": "Desde 50.000"},
            {"ve": "pieza", "pieza": "lista", "anim": "cae"},
            {},
            {"ve": "pieza", "pieza": "grid", "anim": "apila"},
            {"ve": "pieza", "pieza": "boton", "anim": "late"},
        ]
        planos_ok = _planos_pieza("regla", "lista", "ficha", "grid", "boton")
        sucia = self._respuesta_pieza(planos=planos_sucios)
        limpia = self._respuesta_pieza(planos=planos_ok)
        with mock.patch.object(sales_agent, "llamar_api", side_effect=[sucia, limpia]) as api:
            res = content_brain.CerebroContenido(dict(self.CFG)).crear_pieza_del_dia(renderizar=False)
        self.assertTrue(res["ok"], res)
        self.assertEqual(api.call_count, 2)
        pieza = database.get_content(int(res["id"]))
        self.assertEqual(content_manager.leer_planos(pieza["nota"]), planos_ok)

    def test_dos_reels_del_dia_salen_con_formato_de_la_rotacion(self) -> None:
        """Los reels del día salen con un formato de la rotación, lo sugiera el cerebro o no.

        Antes esta prueba exigía que dos reels seguidos no repitieran formato. Desde el
        2026-11-28 la rotación tiene un solo miembro (`objetos`), así que repetir es lo
        correcto: lo que sigue valiendo es que un formato fuera de rotación nunca salga solo.
        """
        cfg = dict(self.CFG, CONTENT_MAX_DAILY_PIECES="2")
        r1 = self._respuesta_pieza(formato="collage")
        r2 = self._respuesta_pieza(
            nicho="modelado-3d-espacios", escena="flujo",
            gancho="Uno de estos locales va a romper la pared equivocada.", formato="collage",
        )
        with mock.patch.object(sales_agent, "llamar_api", side_effect=[r1, r2]):
            a = content_brain.CerebroContenido(cfg).crear_pieza_del_dia(renderizar=False)
            b = content_brain.CerebroContenido(cfg).crear_pieza_del_dia(renderizar=False)
        self.assertTrue(a["ok"] and b["ok"], (a, b))
        fa = content_manager.leer_formato(database.get_content(int(a["id"]))["nota"])
        fb = content_manager.leer_formato(database.get_content(int(b["id"]))["nota"])
        for f in (fa, fb):
            self.assertIn(f, content_manager.FORMATOS_EN_ROTACION)
        if len(content_manager.FORMATOS_EN_ROTACION) > 1:
            self.assertNotEqual(fa, fb)

    def test_rechaza_ganchos_repetidos(self) -> None:
        repetido = "El patronista adivinó las medidas de tu colección."
        content_manager.encolar(tipo="post", gancho=repetido)
        # Subimos cuota a 2 para probar filtro anti-repetición.
        cfg = dict(self.CFG, CONTENT_MAX_DAILY_PIECES="2")
        r1 = self._respuesta_pieza(gancho=repetido)
        r2 = self._respuesta_pieza(gancho="Construir tu local sin render es firmar a ciegas.", escena="flujo")
        with mock.patch.object(sales_agent, "llamar_api", side_effect=[r1, r2]):
            res = content_brain.CerebroContenido(cfg).crear_pieza_del_dia(renderizar=False)
        self.assertTrue(res["creada"], res)
        self.assertIn("Construir tu local", res["gancho"])


# ----------------------------------------- 4. Publicador Oficial Instagram Graph API

class TestInstagramGraphOficial(BaseAutonoma):
    CFG_IG = {
        "IG_USER_ID": "17841400000000000",
        "IG_ACCESS_TOKEN": "IGAAsecretoDePruebaNoImprimir",
        "IG_AUTO_PUBLISH": "1",
        "IG_MAX_DAILY_POSTS": "1",
    }

    def _pieza_generada(self, tipo: str = "video") -> tuple[int, Path]:
        ext = ".mp4" if tipo == "video" else ".png"
        archivo = self.tmp_dir / f"pieza{ext}"
        archivo.write_bytes(b"contenido-multimedia-falso")
        cid = content_manager.encolar(
            tipo=tipo,
            gancho="Construir sin ver el espacio antes sale caro.",
            guion="Tu idea en mente\nEl plano real",
            caption="Míralo resuelto antes de mover un ladrillo.",
            nicho="modelado-3d-espacios",
        )["id"]
        database.update_content(cid, estado="generado", archivo=str(archivo))
        return cid, archivo

    def test_elige_host_oficial_segun_prefijo_de_token(self) -> None:
        self.assertIn("graph.instagram.com", ig_publisher._url_base_graph({"IG_ACCESS_TOKEN": "IGAA123"}))
        self.assertIn("graph.facebook.com", ig_publisher._url_base_graph({"IG_ACCESS_TOKEN": "EAAB123"}))

    def test_candado_reels_requiere_aprobacion_bloquea_autopublicacion(self) -> None:
        database.update_settings({"ig_auto_publish": "1"})
        cfg_bloqueado = dict(self.CFG_IG, REELS_REQUIERE_APROBACION="true")
        self.assertFalse(ig_publisher.modo_autonomo_activo(cfg_bloqueado))
        res = ig_publisher.ciclo_publicacion_autonoma(cfg=cfg_bloqueado, dry_run=True)
        self.assertFalse(res["ejecutado"])
        self.assertEqual(res["razon"], "modo_preview_esperando_aprobacion")

    def test_flujo_completo_reel_oficial_con_polling_finished(self) -> None:
        cid, _ = self._pieza_generada("video")
        with mock.patch.object(ig_publisher, "obtener_url_publica_https",
                               return_value="https://files.ejemplo.com/pieza.mp4"), \
             mock.patch.object(ig_publisher, "_graph_post",
                               side_effect=[{"id": "cont_99"}, {"id": "ig_live_777"}]) as m_post, \
             mock.patch.object(ig_publisher, "_graph_get",
                               side_effect=[{"status_code": "IN_PROGRESS"}, {"status_code": "FINISHED"}]), \
             mock.patch.object(ig_publisher.time, "sleep"):
            res = ig_publisher.publicar_pieza_ig(cid, cfg=dict(self.CFG_IG))

        self.assertTrue(res["publicado"], res)
        self.assertEqual(res["ig_media_id"], "ig_live_777")
        self.assertEqual(m_post.call_args_list[0].args[1]["media_type"], "REELS")
        pieza = database.get_content(cid)
        self.assertEqual(pieza["estado"], "publicado")
        self.assertEqual(pieza["ig_media_id"], "ig_live_777")
        self.assertEqual(database.ig_published_today(), 1)

    def test_post_png_se_convierte_a_jpeg_antes_de_meta(self) -> None:
        cid, png = self._pieza_generada("post")

        def simular_sips(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(b"\xff\xd8\xff\xe0jpeg")
            return mock.Mock(returncode=0, stdout="", stderr="")

        with mock.patch.object(ig_publisher.subprocess, "run", side_effect=simular_sips) as m_sips, \
             mock.patch.object(ig_publisher, "obtener_url_publica_https",
                               return_value="https://files.ejemplo.com/pieza.jpg") as m_up, \
             mock.patch.object(ig_publisher, "_graph_post",
                               side_effect=[{"id": "cont_img"}, {"id": "ig_img_1"}]), \
             mock.patch.object(ig_publisher, "_graph_get",
                               return_value={"status_code": "FINISHED"}):
            res = ig_publisher.publicar_pieza_ig(cid, cfg=dict(self.CFG_IG))

        self.assertTrue(res["publicado"], res)
        self.assertEqual(m_sips.call_count, 1)
        self.assertEqual(m_up.call_args.args[0].suffix, ".jpg")
        self.assertTrue(png.exists(), "no debe borrar el PNG local del panel")

    def test_rollback_limpio_si_meta_falla_y_oculta_el_token(self) -> None:
        cid, _ = self._pieza_generada("video")
        antes_md = huella(self.resultados)
        secreto = self.CFG_IG["IG_ACCESS_TOKEN"]
        with mock.patch.object(ig_publisher, "obtener_url_publica_https",
                               return_value="https://files.ejemplo.com/pieza.mp4"), \
             mock.patch.object(
                 ig_publisher, "_graph_post",
                 side_effect=ig_publisher.ErrorIG(
                     ig_publisher._sanitizar_error_meta(f"fallo con {secreto}", secreto)
                 ),
             ):
            res = ig_publisher.publicar_pieza_ig(cid, cfg=dict(self.CFG_IG))

        self.assertFalse(res["publicado"])
        pieza = database.get_content(cid)
        self.assertEqual(pieza["estado"], "generado", "marcó publicado pese al fallo de Meta")
        self.assertNotIn(secreto, pieza["error_ig"], "filtró el token en la BD")
        self.assertIn("[REDACTED]", pieza["error_ig"])
        self.assertEqual(huella(self.resultados), antes_md, "escribió en RESULTADOS tras fallar")

    def test_tope_diario_e_interruptor_preview_frenan_publicacion(self) -> None:
        cid, _ = self._pieza_generada("video")
        # 1) Modo Preview (0) no publica solo
        ig_publisher.cambiar_modo_autonomo(False)
        r_prev = ig_publisher.ciclo_publicacion_autonoma(cfg=dict(self.CFG_IG))
        self.assertFalse(r_prev["ejecutado"])
        self.assertEqual(r_prev["razon"], "modo_preview_esperando_aprobacion")

        # 2) Modo Autónomo (1) pero tope lleno tampoco publica
        ig_publisher.cambiar_modo_autonomo(True)
        otra, _ = self._pieza_generada("video")
        database.update_content(otra, estado="publicado", ig_media_id="ya_salio")
        r_tope = ig_publisher.ciclo_publicacion_autonoma(cfg=dict(self.CFG_IG))
        self.assertFalse(r_tope["ejecutado"])
        self.assertEqual(r_tope["razon"], "tope_diario_ig_alcanzado")
        self.assertEqual(database.get_content(cid)["estado"], "generado")

    def test_sincronizar_resultados_ig_escribe_comentarios_reales_y_silencio_vencido(self) -> None:
        c1, _ = self._pieza_generada("video")
        database.update_content(c1, estado="publicado", ig_media_id="ig_con_comentarios")
        c2, _ = self._pieza_generada("post")
        database.update_content(c2, estado="publicado", ig_media_id="ig_viejo_mudo")
        hace_10_dias = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE content_queue SET published_at=? WHERE id=?", (hace_10_dias, c2))

        def fake_get(url, params, token):
            if "ig_con_comentarios" in url:
                return {"comments_count": 3, "like_count": 14}
            return {"comments_count": 0, "like_count": 2}

        with mock.patch.object(ig_publisher, "_graph_get", side_effect=fake_get):
            res = ig_publisher.sincronizar_resultados_ig(
                cfg=dict(self.CFG_IG), ruta_resultados=self.resultados,
            )
            # Segunda corrida no duplica nada
            res2 = ig_publisher.sincronizar_resultados_ig(
                cfg=dict(self.CFG_IG), ruta_resultados=self.resultados,
            )

        self.assertEqual(res["registradas"], 2)
        self.assertEqual(res2["registradas"], 0)
        texto_md = self.resultados.read_text(encoding="utf-8")
        self.assertIn("| instagram | 3 | respondió |", texto_md)
        self.assertIn("| instagram | 1 | silencio |", texto_md)

    def test_autodescubre_user_id_solo_con_el_token(self) -> None:
        cid, _ = self._pieza_generada("video")
        cfg_solo_token = {
            "IG_USER_ID": "",
            "IG_ACCESS_TOKEN": "IGAAtokenSoloSinId",
            "IG_AUTO_PUBLISH": "1",
            "IG_MAX_DAILY_POSTS": "1",
        }
        with mock.patch.object(ig_publisher, "obtener_url_publica_https",
                               return_value="https://files.ejemplo.com/pieza.mp4"), \
             mock.patch.object(
                 ig_publisher, "_graph_get",
                 side_effect=[
                     {"user_id": "1784999888", "username": "elsocio.ia"},
                     {"status_code": "FINISHED"},
                 ],
             ), \
             mock.patch.object(ig_publisher, "_graph_post",
                               side_effect=[{"id": "c_auto"}, {"id": "ig_auto_ok"}]) as m_post:
            res = ig_publisher.publicar_pieza_ig(cid, cfg=cfg_solo_token)

        self.assertTrue(res["publicado"], res)
        self.assertIn("/1784999888/media", m_post.call_args_list[0].args[0])
        self.assertEqual(database.get_settings().get("ig_user_id"), "1784999888")
        self.assertEqual(database.get_settings().get("ig_username"), "elsocio.ia")

    def test_autorenueva_token_ig_a_los_25_dias(self) -> None:
        hace_30_dias = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
        database.update_settings({
            "ig_access_token": "IGAAviejo",
            "ig_token_refreshed_at": hace_30_dias,
        })
        with mock.patch.object(ig_publisher, "_graph_get",
                               return_value={"access_token": "IGAAnuevo60dias"}):
            res = ig_publisher.renovar_token_ig_si_toca()
        self.assertTrue(res["renovado"], res)
        self.assertEqual(database.get_settings().get("ig_access_token"), "IGAAnuevo60dias")


# ----------------------------------------- 5. Panel 8787 y Dry-Runs Globales

class TestPanelSeguridadYDryRuns(BaseAutonoma):
    def test_panel_escapa_xss_en_nuevos_campos_y_no_sirve_archivos_fuera_de_redes(self) -> None:
        html_out = panel_mensajes.render(
            [],
            [{
                "id": 1, "gancho": "ok", "tipo": "video", "estado": "generado",
                "archivo": "", "caption": "<script>evil()</script>",
                "guion": "<img onerror=x>", "error_ig": "<b>boom</b>",
            }],
            estado_motor={"aviso": "<script>robar()</script>", "auto_publish": True},
            interactivo=True,
        )
        self.assertNotIn("<script>evil", html_out)
        self.assertNotIn("<script>robar", html_out)
        self.assertNotIn("<img onerror", html_out)

        # Intentar apuntar `archivo` de BD a `.env` -> `/media/1` debe negarlo (None).
        cid = content_manager.encolar(tipo="post", gancho="Frase limpia")["id"]
        database.update_content(cid, estado="generado", archivo=str(PROJECT_ROOT / ".env"))
        self.assertIsNone(panel_server._archivo_seguro_de_pieza(cid))

    def test_panel_pin_bloquea_sin_sesion_y_permite_tras_login_con_cookie(self) -> None:
        import io
        import os
        import urllib.parse

        # Validar firma HMAC y expiración de cookie
        tok = panel_server.crear_cookie_sesion("pin-demo-99", ahora=1000.0)
        self.assertTrue(panel_server.verificar_cookie_sesion(tok, "pin-demo-99", ahora=1005.0))
        self.assertFalse(panel_server.verificar_cookie_sesion(tok, "otro-pin", ahora=1005.0))
        self.assertFalse(panel_server.verificar_cookie_sesion(tok, "pin-demo-99", ahora=1000.0 + 31 * 86400))
        self.assertFalse(panel_server.verificar_cookie_sesion(tok + "x", "pin-demo-99", ahora=1005.0))

        def pedir(metodo: str, ruta: str, *, headers: dict[str, str] | None = None, body: str = "") -> tuple[int, dict[str, str], bytes]:
            hdrs = dict(headers or {})
            body_bytes = body.encode("utf-8")
            if body_bytes and "Content-Length" not in hdrs:
                hdrs["Content-Length"] = str(len(body_bytes))
            raw_req = f"{metodo} {ruta} HTTP/1.1\r\nHost: 127.0.0.1\r\n"
            for k, v in hdrs.items():
                raw_req += f"{k}: {v}\r\n"
            raw_req += "\r\n"

            class _FakeSocket:
                def __init__(self, payload: bytes) -> None:
                    self._in = io.BytesIO(payload)
                    self._out = io.BytesIO()

                def makefile(self, mode: str, *_args: object, **_kw: object) -> io.BytesIO:
                    return self._in if "r" in mode else self._out

                def sendall(self, data: bytes) -> None:
                    self._out.write(data)

            sock = _FakeSocket(raw_req.encode("utf-8") + body_bytes)
            panel_server.ManejadorPanel(sock, ("127.0.0.1", 55555), None)
            crudo = sock._out.getvalue()
            cabecera, _, cuerpo = crudo.partition(b"\r\n\r\n")
            lineas = cabecera.decode("iso-8859-1").split("\r\n")
            status = int(lineas[0].split(" ", 2)[1])
            resp_hdrs: dict[str, str] = {}
            for linea in lineas[1:]:
                if ":" in linea:
                    k, v = linea.split(":", 1)
                    resp_hdrs[k.strip().lower()] = v.strip()
            return status, resp_hdrs, cuerpo

        panel_server._INTENTOS_FALLIDOS.clear()
        try:
            with mock.patch.dict(os.environ, {"PANEL_PIN": "pin-demo-99"}):
                # 1. Assets PWA públicos (ícono + manifest) para que iOS/Android puedan instalar la app
                st, _, _ = pedir("GET", "/assets/manifest.webmanifest")
                self.assertEqual(st, 200)

                # 2. /monitor.html sin cookie redirige a /login
                st, hdrs, _ = pedir("GET", "/monitor.html")
                self.assertEqual(st, 302)
                self.assertIn("/login", hdrs.get("location", ""))

                # 3. /api/estado sin cookie devuelve 401 JSON
                st, _, cuerpo = pedir("GET", "/api/estado")
                self.assertEqual(st, 401)
                self.assertEqual(json.loads(cuerpo.decode("utf-8")).get("error"), "auth_required")

                # 4. Login con clave mala -> 401
                body_mal = urllib.parse.urlencode({"pin": "incorrecta", "next": "/monitor.html"})
                st, _, _ = pedir("POST", "/login", body=body_mal, headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "CF-Connecting-IP": "203.0.113.10",
                })
                self.assertEqual(st, 401)

                # 5. Login con clave correcta -> 303 + cookie HttpOnly + Secure bajo HTTPS
                body_ok = urllib.parse.urlencode({"pin": "pin-demo-99", "next": "/monitor.html"})
                st, hdrs, _ = pedir("POST", "/login", body=body_ok, headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "X-Forwarded-Proto": "https",
                    "CF-Connecting-IP": "203.0.113.10",
                })
                self.assertEqual(st, 303)
                self.assertEqual(hdrs.get("location"), "/monitor.html")
                set_cookie = hdrs.get("set-cookie", "")
                self.assertIn("elsocio_auth=", set_cookie)
                self.assertIn("HttpOnly", set_cookie)
                self.assertIn("Secure", set_cookie)
                cookie_par = set_cookie.split(";", 1)[0]

                # 6. Con la cookie, /api/estado devuelve 200 con JSON real
                st, _, cuerpo = pedir("GET", "/api/estado", headers={"Cookie": cookie_par})
                self.assertEqual(st, 200)
                datos_ok = json.loads(cuerpo.decode("utf-8"))
                self.assertIn("estado", datos_ok)
                self.assertIn("metricas", datos_ok)

                # 7. Fuerza bruta: 5 fallos seguidos desde otra IP -> 6to intento bloqueado (429)
                for _ in range(5):
                    st, _, _ = pedir("POST", "/login", body=body_mal, headers={
                        "Content-Type": "application/x-www-form-urlencoded",
                        "CF-Connecting-IP": "203.0.113.77",
                    })
                    self.assertEqual(st, 401)
                st, _, _ = pedir("POST", "/login", body=body_ok, headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "CF-Connecting-IP": "203.0.113.77",
                })
                self.assertEqual(st, 429)
        finally:
            panel_server._INTENTOS_FALLIDOS.clear()

    def test_tunel_se_niega_a_abrir_sin_panel_pin(self) -> None:
        import os

        with mock.patch.dict(os.environ, {"PANEL_PIN": ""}):
            rc = tunel_panel.ejecutar_tunel(port=8787)
        self.assertEqual(rc, 2)


class TestDryRunCLIReal(unittest.TestCase):
    def test_todos_los_modulos_nuevos_en_dry_run_respetan_bd_y_resultados_reales(self) -> None:
        antes_db, antes_md = huella(DB_REAL), huella(RESULTADOS_REAL)
        comandos = [
            [sys.executable, str(PROJECT_ROOT / "scripts" / "socio_cerebro.py"), "--dry-run"],
            [sys.executable, str(PROJECT_ROOT / "scripts" / "content_brain.py"), "--dry-run"],
            [sys.executable, str(PROJECT_ROOT / "scripts" / "ig_publisher.py"), "--dry-run"],
            [sys.executable, str(PROJECT_ROOT / "scripts" / "voice_engine.py"), "--texto", "Hola socio", "--dry-run"],
            [sys.executable, str(PROJECT_ROOT / "scripts" / "panel_server.py"), "--dry-run"],
            [sys.executable, str(PROJECT_ROOT / "scripts" / "tunel_panel.py"), "--dry-run"],
            [sys.executable, str(PROJECT_ROOT / "scripts" / "instalar_piloto.py"), "--dry-run"],
        ]
        for cmd in comandos:
            with self.subTest(script=Path(cmd[1]).name):
                proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=30)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                salida = json.loads(proc.stdout)
                self.assertTrue(salida.get("dry_run"), salida)
        self.assertEqual(huella(DB_REAL), antes_db)
        self.assertEqual(huella(RESULTADOS_REAL), antes_md)

    def test_plists_launchd_incluyen_path_para_ffmpeg_y_node(self) -> None:
        plists = instalar_piloto.construir_plists()
        self.assertIn("com.elsocio.cerebro", plists)
        self.assertIn("com.elsocio.panelserver", plists)
        self.assertIn("com.elsocio.tunel", plists)
        self.assertIn("/usr/local/bin", plists["com.elsocio.cerebro"]["EnvironmentVariables"]["PATH"])


# ----------------------------------------- 6. Nivel Visual/Sonoro + Mix Diario 5 Piezas + Stories

class TestMixDiarioStoriesYReservaVentas(BaseAutonoma):
    def test_diseno_sonoro_stdlib_y_cortes_menores_a_3s(self) -> None:
        # Un bloque largo de 6.0 s debe partirse solo en sub-cortes < 2.6 s
        cortes = voice_engine.calcular_cortes_visuales([2.2, 8.2], 10.5, 13.5)
        puntos = [0.0, *cortes, 13.5]
        saltos = [puntos[i + 1] - puntos[i] for i in range(len(puntos) - 1)]
        self.assertLessEqual(max(saltos), 2.6, f"hubo plano estático > 2.6s: {saltos}")

        wav_out = self.tmp_dir / "cama_sfx.wav"
        voice_engine.generar_diseno_sonoro_wav(wav_out, 6.0, [2.1, 4.2], 4.8)
        self.assertTrue(wav_out.exists())
        self.assertGreater(wav_out.stat().st_size, 24000 * 6 * 2)

    def test_mix_por_defecto_es_2_videos_1_post_2_historias_1_carrusel_intercalados(self) -> None:
        conf = content_brain.leer_config_contenido({"ANTHROPIC_API_KEY": "k", "CONTENT_SOLO_REELS": "false"})
        self.assertEqual(conf["max_videos"], 2)
        self.assertEqual(conf["max_posts"], 1)
        self.assertEqual(conf["max_historias"], 2)
        self.assertEqual(conf["max_carruseles"], 1)
        self.assertEqual(conf["max_piezas"], 6)
        faltantes = content_brain.calcular_faltantes_hoy(conf)
        self.assertEqual(faltantes, ["video", "historia", "post", "carrusel", "video", "historia"])

    def test_reserva_de_saldo_protege_a_ventas_antes_del_tope_de_050(self) -> None:
        # Con 0.36 USD gastados de 0.50 USD, el último colchón (0.15 USD) queda blindado para ventas.
        database.log_agent_action(
            lead_id=2, turno=1, modelo="claude-sonnet-5",
            herramienta="llamada_api", costo_usd=0.36,
        )
        cfg = {
            "ANTHROPIC_API_KEY": "clave-falsa",
            "SALES_AGENT_MAX_DAILY_USD": "0.50",
        }
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("invadió la reserva de ventas")) as api:
            res = content_brain.CerebroContenido(cfg).planear_y_crear_lote_diario()
        self.assertFalse(res["ok"])
        self.assertIn("Reserva de saldo protegida para ventas", res["motivo"])
        self.assertIn("Vender va primero", res["motivo"])
        self.assertEqual(api.call_count, 0)

    def test_una_respuesta_cortada_no_se_reintenta_encima_de_si_misma(self) -> None:
        """2026-12-01: el plan del día se cortó en `max_tokens`, el reintento se montó sobre la
        respuesta truncada y entre los dos se fueron 0.2679 USD de un tope de 0.50 sin crear
        ni una pieza. Una tanda cortada se abandona: no se paga dos veces el mismo contexto."""
        cortada = {
            "stop_reason": "max_tokens",
            "content": [{"type": "tool_use", "id": "plan_1", "name": "proponer_plan_diario",
                         "input": {"piezas": [{"tipo": "video", "gancho": "Frase a medio escribir"}]}}],
            "usage": {"input_tokens": 4500, "output_tokens": 2000},
        }
        cfg = {"ANTHROPIC_API_KEY": "clave-falsa", "SALES_AGENT_MAX_DAILY_USD": "0.50",
               "CONTENT_SOLO_REELS": "false"}
        with mock.patch.object(sales_agent, "llamar_api", return_value=cortada) as api:
            res = content_brain.CerebroContenido(cfg).planear_y_crear_lote_diario(renderizar=False)

        self.assertFalse(res["ok"])
        self.assertEqual(res["creadas"], 0)
        self.assertIn("cortada", res["motivo"])
        # Ninguna llamada se monta ENCIMA de la respuesta truncada: cada intento arranca con
        # su propia conversación de un solo mensaje (el 01-dic ese apilado costó 0,0424 USD
        # extra por un contexto inservible).
        for llamada in api.call_args_list:
            self.assertEqual(len(llamada.args[1]["messages"]), 1,
                             "una tanda cortada no se reintenta encima de sí misma")
        # 4 tandas (2 reels + 3 ligeras + 1 ligera) y UN rescate por tanda partible: la tanda
        # de 3 ligeras se parte en 1+2 y vuelve más chica, porque una tanda más chica sí cabe.
        # Las de una sola pieza no se reparten (volver a pedir lo mismo es una moneda al aire a
        # 0,06 USD el tiro) y lo que ya nació de un rescate no se vuelve a partir.
        self.assertEqual(api.call_count, 6, "un rescate por tanda partible, y ni uno más")

    def test_lo_que_no_cambia_entre_tandas_viaja_cacheado_y_no_en_cada_mensaje(self) -> None:
        """2026-12-04, medido en `agent_log`: el mensaje de usuario pesaba 25.224 chars y 20.092
        de esos (nichos + aprendizaje de mercado + señales) eran IDÉNTICOS en las 7 llamadas del
        día — ~5.500 tokens repagados a 2,00 USD/MTok en cada reintento (0,0099 USD por llamada,
        0,069 del día). Cacheados cuestan 0,20 y la escritura se paga una vez por corrida."""
        estable = content_brain.construir_contexto_estable()
        self.assertIn("Nichos activos", estable)
        self.assertIn("Aprendizaje real de mercado", estable)

        vivo = content_brain.construir_contexto_creativo(
            formatos_lote=["video"], planes=[], incluir_estable=False)
        self.assertNotIn("Nichos activos", vivo)
        self.assertNotIn("Aprendizaje real de mercado", vivo)
        self.assertLess(len(vivo), len(estable) // 3,
                        "el mensaje de cada tanda tiene que quedarse solo con lo vivo")

        # Un ÚNICO punto de corte, en el último bloque: cachea todo el prefijo de una vez, así
        # que la corrida paga una escritura de caché en vez de dos.
        bloques = content_brain._bloques_system("PROMPT", estable)
        self.assertEqual([b.get("cache_control") for b in bloques],
                         [None, {"type": "ephemeral"}])
        self.assertEqual([b["text"] for b in bloques], ["PROMPT", estable])

    def test_la_tanda_siguiente_sabe_que_gancho_y_escena_quemo_la_anterior(self) -> None:
        """2026-12-04: las piezas aceptadas se encolan al FINAL de la corrida, así que la tanda 2
        pedía su guion sin saber nada de la tanda 1 y repetía gancho o escena. 4 de las 6
        llamadas del día murieron así (0,145 USD) y el segundo reel no se escribió nunca."""
        vivo = content_brain.construir_contexto_creativo(
            formatos_lote=["historia"], planes=[],
            ganchos_extra={"Tu taller corta la tela al revés."},
            escenas_ocupadas={"contraste", "agenda"},
            nichos_video_extra={"fichas-tecnicas-ropa"},
            incluir_estable=False)
        self.assertIn("Tu taller corta la tela al revés.", vivo)
        self.assertIn("flujo", vivo)
        self.assertIn("espacio3d", vivo)
        self.assertIn("fichas-tecnicas-ropa", vivo)

        # Y cuando se agotan las cuatro escenas hay que DECIRLO: la guarda deja repetir a
        # propósito (`_validar_propuesta`), y si el modelo no lo sabe gasta la llamada en nada.
        lleno = content_brain.construir_contexto_creativo(
            formatos_lote=["historia"], planes=[],
            escenas_ocupadas=set(content_manager.ESCENAS), incluir_estable=False)
        self.assertIn("SÍ puedes reutilizar", lleno)

        # El reintento tampoco puede ser genérico: dice lo que está quemado AHORA.
        recordatorio = content_brain._recordatorio_de_estado(
            {"contraste"}, {"Un gancho ya usado."}, {"modelado-3d-espacios"}, ["video"])
        self.assertIn("flujo", recordatorio)
        self.assertIn("Un gancho ya usado.", recordatorio)
        self.assertIn("modelado-3d-espacios", recordatorio)

    def test_una_tanda_cortada_se_parte_y_rescata_las_piezas_que_si_caben(self) -> None:
        """Los 8 cortes en `max_tokens` desde el 25-nov costaron 0,89 USD y dejaron 0 piezas, y
        el camino sin bloque `tool_use` ni se registraba. Lo que no cupo vuelve partido."""
        cortada = {
            "stop_reason": "max_tokens",
            "content": [{"type": "text", "text": "a medio escribir"}],
            "usage": {"input_tokens": 4500, "output_tokens": 4000},
        }
        ligeras = [
            {"tipo": "historia", "nicho": "automatizacion-agencias-estudios",
             "gancho": "Tu equipo copia reportes a mano cada lunes.",
             "bloques": ["Ese trabajo repetido lo hace un sistema mientras vendes."],
             "cierre": "Responde esta historia con tu caso", "caption": "Responde con tu caso",
             "escena": "flujo", "etiquetas": ["MANUAL", "SOLO"], "planos": "[]"},
            {"tipo": "post", "nicho": "general",
             "gancho": "El cuello de botella de tu negocio es resolverlo todo tú solo.",
             "bloques": [], "cierre": "Cuéntanos tu problema", "caption": "Delega la ejecución.",
             "escena": "contraste", "etiquetas": ["SOLO", "CON SOCIO"], "planos": "[]"},
            {"tipo": "carrusel", "nicho": "ecommerce-catalogo-visual",
             "gancho": "Buen producto con foto floja parece barato.",
             "bloques": ["Tu catálogo arranca con fotos tomadas con el celular sobre la mesa.",
                         "El comprador compara, duda y se va a otra tienda.",
                         "Con un catálogo visual parejo nadie duda de lo que vendes."],
             "cierre": "Escríbenos tu caso por mensaje directo",
             "caption": "Guárdalo para tu próximo catálogo.",
             "escena": "espacio3d", "etiquetas": ["FOTO FLOJA", "PAREJO"], "planos": "[]"},
        ]
        def respuesta(piezas: list[dict]) -> dict:
            return {"stop_reason": "tool_use",
                    "content": [{"type": "tool_use", "id": "p", "name": "proponer_plan_diario",
                                 "input": {"piezas": piezas}}],
                    "usage": {"input_tokens": 4500, "output_tokens": 600}}

        cfg = {"ANTHROPIC_API_KEY": "clave-falsa", "SALES_AGENT_MAX_DAILY_USD": "0.50",
               "CONTENT_SOLO_REELS": "false",
               "CONTENT_DAILY_VIDEOS": "0", "CONTENT_DAILY_POSTS": "1",
               "CONTENT_DAILY_STORIES": "1", "CONTENT_DAILY_CAROUSELS": "1"}
        # La tanda de 3 se corta; partida en 1 + 2, las dos mitades sí caben.
        lados = [cortada, respuesta(ligeras[:1]), respuesta(ligeras[1:])]
        with mock.patch.object(sales_agent, "llamar_api", side_effect=lados) as api:
            res = content_brain.CerebroContenido(cfg).planear_y_crear_lote_diario(renderizar=False)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["creadas"], 3, "una tanda cortada ya no se pierde entera")
        self.assertEqual(api.call_count, 3)
        # Y el corte sin bloque `tool_use` queda ANOTADO: antes era invisible en el panel.
        cortes = [f for f in database.recent_agent_log(limit=40)
                  if "cortada sin tool_use" in str(f.get("resultado") or "")]
        self.assertEqual(len(cortes), 1, "un corte pagado tiene que verse en el log")

    def test_la_segunda_ronda_no_corre_si_la_corrida_no_logro_ni_una_pieza(self) -> None:
        """La segunda ronda existe para lo que falló por escribir a ciegas (4-dic: el día
        terminó en 4 de 5 piezas con 4 llamadas del cupo sin usar). Si NO salió ni una pieza,
        el problema es otro y pagar otra ronda es gasto doble."""
        vacia = {"stop_reason": "tool_use",
                 "content": [{"type": "tool_use", "id": "p", "name": "proponer_plan_diario",
                              "input": {"piezas": [{"tipo": "historia", "gancho": ""}]}}],
                 "usage": {"input_tokens": 4500, "output_tokens": 200}}
        cfg = {"ANTHROPIC_API_KEY": "clave-falsa", "SALES_AGENT_MAX_DAILY_USD": "0.50",
               "CONTENT_SOLO_REELS": "false",
               "CONTENT_DAILY_VIDEOS": "0", "CONTENT_DAILY_POSTS": "1",
               "CONTENT_DAILY_STORIES": "1", "CONTENT_DAILY_CAROUSELS": "0"}
        with mock.patch.object(sales_agent, "llamar_api", return_value=vacia) as api:
            res = content_brain.CerebroContenido(cfg).planear_y_crear_lote_diario(renderizar=False)
        self.assertFalse(res["ok"])
        self.assertEqual(api.call_count, content_brain.MAX_INTENTOS_POR_TANDA,
                         "sin ni una pieza, no hay segunda ronda que pagar")

    def test_un_reel_desbordado_no_le_quita_el_turno_a_las_demas_piezas(self) -> None:
        """01-dic: los dos reels se desbordaron, se comieron el cupo compartido de llamadas y
        la última historia no se llegó a pedir nunca. Cada tanda tiene su propio reintento."""
        self.assertEqual(content_brain.MAX_INTENTOS_POR_TANDA, 2)
        tandas = content_brain._tandas_de_piezas(
            ["video", "historia", "post", "carrusel", "video", "historia"])
        self.assertGreaterEqual(
            content_brain.MAX_LLAMADAS_LOTE_DIARIO,
            len(tandas) * content_brain.MAX_INTENTOS_POR_TANDA,
            "el cupo global tiene que alcanzar para que cada tanda use sus dos intentos")

    def test_las_piezas_valen_como_objeto_o_como_texto_json(self) -> None:
        """2026-12-01: el modelo mandó cada pieza como cadena JSON y el lote reventó con
        AttributeError DESPUÉS de pagar la llamada (0.1672 USD). Se parsea, no se cae."""
        pieza = {"tipo": "historia", "gancho": "Una frase"}
        self.assertEqual(
            content_brain._piezas_del_bloque({"input": {"piezas": [json.dumps(pieza)]}}),
            [pieza], "una pieza serializada como texto tiene que valer igual")
        self.assertEqual(
            content_brain._piezas_del_bloque({"input": {"piezas": json.dumps([pieza])}}),
            [pieza], "la lista entera serializada también")
        # Basura: lista vacía, nunca una excepción con la llamada ya pagada.
        for roto in ({"input": {"piezas": "{no es json"}}, {"input": {"piezas": 7}}, {}):
            self.assertEqual(content_brain._piezas_del_bloque(roto), [])
        # Y lo que no sea objeto se rechaza como pieza inválida, sin tumbar la tanda.
        self.assertEqual(content_brain._piezas_del_bloque({"input": {"piezas": ["x", pieza]}}),
                         ["x", pieza])

    def test_al_modelo_solo_le_viaja_lo_que_dice_como_ESCRIBIR(self) -> None:
        """El system prompt eran 100.889 chars (~28.000 tokens): escribir su caché costaba
        0,127 USD CADA día, un tercio del presupuesto de contenido. La guía entera es el
        cuaderno del MOTOR y encima enseñaba el vocabulario de `ReelMundo`, descartado."""
        sp = content_brain.construir_system_prompt_contenido()
        self.assertLess(len(sp), 45000, f"el prompt se volvió a inflar: {len(sp)} chars")

        # Lo que el modelo SÍ necesita para escribir y tiene que seguir llegando.
        self.assertIn("EL LARGO NO LO DECIDE EL RITMO", sp, "sin esto no sabe el presupuesto")
        self.assertIn("Qué NO copiar", sp)
        self.assertIn("Estructura de guion", sp)

        # Vocabulario del motor descartado: enseñárselo es pedirle un storyboard inválido.
        guia = content_brain.GUIA_VIDEO_FILE.read_text(encoding="utf-8")
        podada = content_brain._guia_podada(guia)
        self.assertIn("Storyboard (`planos`)", guia, "la sección sigue en el archivo de Raymond")
        self.assertNotIn("Storyboard (`planos`)", podada, "pero no viaja al modelo")
        for muerto in ("ReelMundo", "Tiempos reales de un reel", "§18 quater"):
            self.assertNotIn(muerto, podada, f"'{muerto}' es cuaderno del motor, no se manda")

    def test_el_gasto_en_seco_con_api_SI_se_anota(self) -> None:
        """`--dry-run --con-api` llama a la API de verdad y cobra de verdad. No anotarlo
        dejaba un gasto real invisible para el tope diario y para el panel: el 2026-12-01 se
        fueron ~0,73 USD por ese agujero. Lo que se paga se anota; lo demás sigue sin tocarse."""
        respuesta = {"stop_reason": "end_turn", "content": [{"type": "text", "text": "no"}],
                     "usage": {"input_tokens": 1000, "output_tokens": 100}}
        cfg = {"ANTHROPIC_API_KEY": "clave-falsa", "SALES_AGENT_MAX_DAILY_USD": "0.50",
               "CONTENT_SOLO_REELS": "false"}
        antes = database.agent_cost_today_usd()
        with mock.patch.object(sales_agent, "llamar_api", return_value=respuesta):
            content_brain.CerebroContenido(cfg, dry_run=True, con_api=True).crear_pieza_del_dia(
                tipo_forzado="historia", renderizar=False)
        self.assertGreater(database.agent_cost_today_usd(), antes,
                           "una llamada pagada en seco tiene que quedar registrada")

        # Y en seco SIN API no se anota nada: ahí no se paga nada.
        antes = database.agent_cost_today_usd()
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("dry-run puro no llama a la API")):
            content_brain.CerebroContenido(cfg, dry_run=True).crear_pieza_del_dia(
                tipo_forzado="historia", renderizar=False)
        self.assertEqual(database.agent_cost_today_usd(), antes)

    def test_si_renombran_una_seccion_revienta_en_vez_de_encoger_callado(self) -> None:
        """Un prompt que encoge solo es un modelo que dejó de saber una regla, y nadie se
        entera hasta que sale una pieza mala."""
        with self.assertRaises(SystemExit) as ctx:
            content_brain._guia_podada("# Otra cosa\n\n## 99. Seccion que no existe\n\ntexto")
        self.assertIn("SECCIONES_GUIA_AL_MODELO", str(ctx.exception))

    def test_la_medicion_diaria_la_guarda_el_latido_sola(self) -> None:
        """El colector de insights no lo llamaba NADIE y por eso había 4 reels medidos de 12.
        La medición no puede repetir ese error: si depende de que alguien corra consultas a
        mano, la semana de medición se pierde igual que se perdieron el 2 y 3-dic."""
        import inspect, socio_cerebro
        fuente = inspect.getsource(socio_cerebro.correr_latido_autonomo)
        self.assertIn("medicion.snapshot", fuente,
                      "la fila del día tiene que escribirla el latido, no una persona")

    def test_la_medicion_cuenta_duplicados_y_no_inventa_la_cola_de_ayer(self) -> None:
        """Dos cosas que la medición tiene que hacer bien o no sirve para decidir:
        contar los correos que salieron DOS veces al mismo destinatario (13 entre el 3 y el
        4-dic, por dos procesos enviando la misma cola), y no escribir el tamaño de la cola de
        hoy en la fila de un día pasado, que dentro de una semana se leería como real."""
        import medicion
        ayer = "2026-11-20"
        with database._conn() as conn:
            for i, (dest, hora) in enumerate([
                ("uno@ejemplo.com", "09:24:18"), ("dos@ejemplo.com", "09:24:22"),
                ("uno@ejemplo.com", "13:36:33"),  # el mismo, horas después: duplicado
            ]):
                conn.execute(
                    "INSERT INTO outbox (recipient, subject, body, channel, nicho, "
                    "scheduled_for, status, created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (dest, "s", "b", "email", "general", f"{ayer} {hora}", "sent", f"{ayer} {hora}"))
            # Captura de madrugada = día a medias, no comparable con una de la tarde.
            conn.execute("INSERT INTO account_metrics (fecha, alcance, visitas_perfil, "
                         "seguidores, capturado_en) VALUES (?,?,?,?,?)",
                         (ayer, 37, 0, 7, f"{ayer} 10:01:14"))

        medicion.snapshot(ayer)
        fila = [f for f in medicion.filas(desde=ayer) if f["fecha"] == ayer][0]
        self.assertEqual(fila["correos_enviados"], 3)
        self.assertEqual(fila["correos_destinatarios"], 2)
        self.assertEqual(fila["correos_duplicados"], 1, "un destinatario recibió dos correos")
        self.assertEqual(fila["ig_hora_captura"], 10)
        self.assertEqual(fila["ig_parcial"], 1, "una captura de las 10:01 no es un día completo")
        self.assertIsNone(fila["cola_frio"], "la cola de un día pasado no se puede reconstruir")

        # Y la lectura lo tiene que GRITAR, no esconderlo en una columna.
        res = medicion.lectura(desde=ayer)
        self.assertTrue(res["ok"])
        self.assertEqual(res["dias_ig_parciales"], 1)
        self.assertTrue(any("DUPLICADO" in v for v in res["veredicto"]), res["veredicto"])

    def test_el_latido_captura_insights(self) -> None:
        """`insights_collector` no lo llamaba NADIE: ni el cerebro ni launchd. Corrió una vez
        a mano el 2026-11-29 y por eso había 4 reels medidos de 12, con el aprendizaje montado
        encima de esos cuatro. Sin esto, 'por qué no pasamos de 200 vistas' no tiene respuesta."""
        import socio_cerebro  # noqa: PLC0415

        fuente = Path(socio_cerebro.__file__).read_text(encoding="utf-8")
        self.assertIn("insights_collector.capturar", fuente,
                      "el latido tiene que capturar métricas, o el motor vuelve a quedar ciego")
        self.assertIn("import insights_collector", fuente)

    def test_el_mix_del_dia_se_reparte_en_tandas_que_caben(self) -> None:
        # Un Reel trae storyboard completo (un plano por frase): va solo en su llamada.
        self.assertEqual(
            content_brain._tandas_de_piezas(["video", "historia", "post", "carrusel", "video", "historia"]),
            [["video"], ["video"], ["historia", "post", "carrusel"], ["historia"]],
        )
        self.assertEqual(content_brain._tandas_de_piezas(["historia"]), [["historia"]])
        self.assertEqual(content_brain._tandas_de_piezas([]), [])

    def test_planear_lote_diario_crea_6_piezas_por_tandas_y_dosifica_renders(self) -> None:
        lote_5 = [
            {
                "tipo": "video",
                "nicho": "modelado-3d-espacios",
                "gancho": "Dos locales abren en la misma cuadra.",
                "bloques": [
                    "Uno improvisó la obra sobre la marcha.",
                    "Tuvo que tumbar muros ya pintados.",
                    "El otro vio el espacio exacto antes de empezar.",
                    "Entregó su plano y sus referencias.",
                    "Ajustó luces y circulación en pantalla.",
                    "Abrió sin sorpresas ni reprocesos.",
                ],
                "cierre": "Cuéntanos tu problema · link en bio",
                "caption": "Ver tu espacio resuelto antes de construir evita errores caros.",
                "escena": "espacio3d",
                "etiquetas": ["IMPROVISADO", "VISTA REAL", "APROBADO"],
                "planos": _planos_pieza("plano", "cuarto", "cuartoOk", "ventana", "plano", "grid", "boton"),
                "remate": "Ver el espacio antes de construirlo.",
            },
            {
                "tipo": "historia",
                "nicho": "automatizacion-agencias-estudios",
                "gancho": "Tu equipo sigue copiando reportes a mano.",
                "bloques": ["Ese trabajo repetitivo lo hace un sistema mientras vendes."],
                "cierre": "Responde esta historia con tu caso",
                "caption": "Responde esta historia con tu caso",
                "escena": "flujo",
                "etiquetas": ["MANUAL", "AUTOMÁTICO"],
            },
            {
                "tipo": "post",
                "nicho": "general",
                "gancho": "El cuello de botella de tu negocio es resolverlo todo tú solo.",
                "bloques": [],
                "cierre": "Cuéntanos tu problema · link en bio",
                "caption": "Delega la ejecución pesada con criterio.",
                "escena": "contraste",
                "etiquetas": ["SOLO", "CON SOCIO"],
            },
            {
                "tipo": "video",
                "nicho": "fichas-tecnicas-ropa",
                "gancho": "Mandar a coser por audio siempre termina en discusión.",
                "bloques": [
                    "El taller interpreta costuras como puede.",
                    "La muestra llega con otro calce.",
                    "Con plano técnico nadie adivina.",
                    "Nos pasas tu boceto o prenda guía.",
                    "Dejamos costuras y avíos especificados.",
                    "El taller produce exacto lo que imaginaste.",
                ],
                "cierre": "Cuéntanos tu problema · link en bio",
                "caption": "Producción textil clara desde el inicio.",
                "escena": "agenda",
                "etiquetas": ["POR AUDIO", "PLANO CLARO", "EXACTO"],
                "planos": _planos_pieza("regla", "gridMal", "ficha", "lista", "ficha", "grid", "boton"),
                "remate": "El taller produce lo que imaginaste.",
            },
            {
                "tipo": "carrusel",
                "nicho": "fichas-tecnicas-ropa",
                "gancho": "Tu taller no se equivoca: le estás mandando audios.",
                "bloques": [
                    "Cada colección arranca con notas de voz, fotos borrosas y medidas al ojo.",
                    "El patronista adivina, la muestra sale mal y toca repetirla.",
                    "Con una ficha técnica clara nadie adivina medidas ni costuras.",
                    "Tu lote sale igual a lo que imaginaste desde la primera muestra.",
                ],
                "cierre": "Escríbenos tu caso por mensaje directo",
                "caption": "Guárdalo para tu próxima colección.",
                "escena": "contraste",
                "etiquetas": ["AUDIOS", "FICHA"],
            },
            {
                "tipo": "historia",
                "nicho": "ecommerce-catalogo-visual",
                "gancho": "Buen producto con foto floja parece barato.",
                "bloques": ["Elevamos tu catálogo visual sin montar estudio físico."],
                "cierre": "Responde esta historia con tu caso",
                "caption": "Responde esta historia con tu caso",
                "escena": "contraste",
                "etiquetas": ["FOTO FLOJA", "CATÁLOGO PRO"],
            },
        ]
        respuesta_api = {
            "stop_reason": "tool_use",
            "content": [{"type": "tool_use", "id": "plan_1", "name": "proponer_plan_diario",
                         "input": {"piezas": lote_5}}],
            "usage": {"input_tokens": 4500, "output_tokens": 900, "cache_creation_input_tokens": 4000},
        }
        cfg = {"ANTHROPIC_API_KEY": "clave-falsa", "SALES_AGENT_MAX_DAILY_USD": "0.50",
               "CONTENT_SOLO_REELS": "false"}
        with mock.patch.object(sales_agent, "llamar_api", return_value=respuesta_api) as api:
            res = content_brain.CerebroContenido(cfg).planear_y_crear_lote_diario(max_renders_video=1)

        self.assertTrue(res["ok"], res)
        # Un Reel trae storyboard completo y no cabe junto a los demás: una tanda por reel
        # (2) más las ligeras de a tres (3+1 = 2 tandas). Pedir las 6 de golpe se cortaba en
        # `max_tokens` y costaba 0.2255 USD sin dejar una sola pieza válida.
        self.assertEqual(api.call_count, 4, "una tanda por reel y las ligeras de a tres")
        self.assertEqual(res["creadas"], 6)
        self.assertEqual(database.content_created_today_by_tipo(),
                         {"post": 1, "video": 2, "historia": 2, "carrusel": 1})
        # Primer latido: las rápidas (1 post + 2 historias + 1 carrusel) + 1 video = 5; el 2do video queda aprobado
        self.assertEqual(len(res["renderizadas"]), 5)
        self.assertEqual(database.count_content_by_estado(), {"generado": 5, "aprobado": 1})
        carrusel = [p for p in database.list_content(limit=10) if p["tipo"] == "carrusel"][0]
        self.assertTrue(carrusel["archivo"].endswith("_01.png"))
        self.assertEqual(
            content_manager.laminas_carrusel(carrusel["gancho"], carrusel["guion"])[-1],
            "Escríbenos tu caso por mensaje directo",
        )

        # Segundo latido: 0 llamadas a la API, renderiza el video restante gratis
        with mock.patch.object(sales_agent, "llamar_api", side_effect=AssertionError("no debe llamar API")):
            res2 = content_brain.CerebroContenido(cfg).planear_y_crear_lote_diario(max_renders_video=1)
        self.assertTrue(res2["ok"])
        self.assertEqual(res2["creadas"], 0)
        self.assertEqual(len(res2["renderizadas_pendientes"]), 1)
        self.assertEqual(database.count_content_by_estado(), {"generado": 6})

    def test_carrusel_con_pocas_laminas_o_cifras_se_rechaza(self) -> None:
        cerebro = content_brain.CerebroContenido({"ANTHROPIC_API_KEY": "k"})
        base = {
            "tipo": "carrusel", "nicho": "general", "gancho": "Lo que haces a mano te roba la semana.",
            "bloques": ["Copias datos de un lado a otro."], "cierre": "Escríbenos tu caso",
            "caption": "Guárdalo.", "escena": "flujo", "etiquetas": [],
        }
        ok, motivo = cerebro._validar_propuesta(base, set())
        self.assertFalse(ok)
        self.assertIn("láminas", str(motivo))
        base["bloques"] = ["Copias datos a mano.", "Pierdes la tarde.", "Desde $50.000 lo resolvemos."]
        ok, _ = cerebro._validar_propuesta(base, set())
        self.assertFalse(ok, "un precio dentro de una lámina no puede salir")

    def test_carrusel_se_publica_como_carousel_oficial_con_laminas_hijas(self) -> None:
        carpeta = self.tmp_dir / "carruseles"
        carpeta.mkdir()
        for i in range(1, 5):
            (carpeta / f"content_0042_{i:02d}.png").write_bytes(b"png-falso")
        cid = content_manager.encolar(
            tipo="carrusel",
            gancho="Tu taller no se equivoca: le estás mandando audios.",
            guion="Notas de voz y fotos borrosas.\nLa muestra sale mal.\nEscríbenos tu caso",
            caption="Guárdalo para tu próxima colección.",
        )["id"]
        database.update_content(cid, estado="generado", archivo=str(carpeta / "content_0042_01.png"))

        def simular_sips(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(b"\xff\xd8\xff\xe0jpeg")
            return mock.Mock(returncode=0, stdout="", stderr="")

        cfg_ig = {"IG_USER_ID": "17841400000000000", "IG_ACCESS_TOKEN": "IGAAtok", "IG_AUTO_PUBLISH": "1"}
        respuestas = [{"id": f"hijo_{i}"} for i in range(4)] + [{"id": "padre"}, {"id": "ig_carrusel_1"}]
        with mock.patch.object(ig_publisher.subprocess, "run", side_effect=simular_sips), \
             mock.patch.object(ig_publisher, "obtener_url_publica_https",
                               return_value="https://files.ejemplo.com/lamina.jpg") as m_url, \
             mock.patch.object(ig_publisher, "_graph_post", side_effect=respuestas) as m_post, \
             mock.patch.object(ig_publisher, "_graph_get", return_value={"status_code": "FINISHED"}):
            res = ig_publisher.publicar_pieza_ig(cid, cfg=dict(cfg_ig))

        self.assertTrue(res["publicado"], res)
        self.assertEqual(m_url.call_count, 4)
        for llamada in m_post.call_args_list[:4]:
            self.assertEqual(llamada.args[1]["is_carousel_item"], "true")
        padre = m_post.call_args_list[4].args[1]
        self.assertEqual(padre["media_type"], "CAROUSEL")
        self.assertEqual(padre["children"], "hijo_0,hijo_1,hijo_2,hijo_3")
        self.assertIn("caption", padre)
        self.assertEqual(m_post.call_args_list[5].args[1], {"creation_id": "padre"})

    def test_historia_oficial_meta_usa_media_type_stories_y_respeta_pausa_y_topes(self) -> None:
        png = self.tmp_dir / "historia.png"
        png.write_bytes(b"png-falso")
        cid = content_manager.encolar(
            tipo="historia",
            gancho="Lo que no automatizas te quita el fin de semana.",
            guion="Hablemos de tu flujo actual.",
            caption="Responde esta historia con tu caso",
        )["id"]
        database.update_content(cid, estado="generado", archivo=str(png))

        def simular_sips(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(b"\xff\xd8\xff\xe0jpeg")
            return mock.Mock(returncode=0, stdout="", stderr="")

        cfg_ig = {
            "IG_USER_ID": "17841400000000000",
            "IG_ACCESS_TOKEN": "IGAAtokenStoriesOficial",
            "IG_AUTO_PUBLISH": "1",
        }
        with mock.patch.object(ig_publisher.subprocess, "run", side_effect=simular_sips), \
             mock.patch.object(ig_publisher, "obtener_url_publica_https",
                               return_value="https://files.ejemplo.com/historia.jpg"), \
             mock.patch.object(ig_publisher, "_graph_post",
                               side_effect=[{"id": "cont_story_1"}, {"id": "ig_story_999"}]) as m_post, \
             mock.patch.object(ig_publisher, "_graph_get",
                               return_value={"status_code": "FINISHED"}):
            res = ig_publisher.publicar_pieza_ig(cid, cfg=dict(cfg_ig))

        self.assertTrue(res["publicado"], res)
        params_enviados = m_post.call_args_list[0].args[1]
        self.assertEqual(params_enviados["media_type"], "STORIES")
        self.assertIn("image_url", params_enviados)
        self.assertNotIn("caption", params_enviados, "STORIES oficial no lleva caption de feed")
        self.assertNotIn("share_to_feed", params_enviados)

        # Si hay otra pieza lista 1 minuto después con pausa orgánica activa (75 min por defecto), espera
        otra_png = self.tmp_dir / "post.png"
        otra_png.write_bytes(b"png-falso")
        cid2 = content_manager.encolar(tipo="post", gancho="Otra verdad limpia de socio.")["id"]
        database.update_content(cid2, estado="generado", archivo=str(otra_png))
        # Fuera de una franja de reel la pausa manda. Se fija a None en vez de confiar en la
        # hora a la que se corra la prueba: dentro de la franja de la 1pm esto pasaba por suerte.
        with mock.patch.object(ig_publisher, "_franja_de_reel", return_value=None), \
             mock.patch.object(ig_publisher, "_en_antesala_de_franja", return_value=None):
            ciclo_inmediato = ig_publisher.ciclo_publicacion_autonoma(cfg=dict(cfg_ig))
        self.assertFalse(ciclo_inmediato["ejecutado"])
        self.assertEqual(ciclo_inmediato["razon"], "pausa_organica_entre_publicaciones")

        # Pero DENTRO de una franja cuyo reel no ha salido, la franja le gana a la pausa: el
        # 2026-12-01 una historia de las 12:40 desplazaba el reel de la 1pm a las 13:55.
        with mock.patch.object(ig_publisher, "_franja_de_reel", return_value=13), \
             mock.patch.object(ig_publisher, "_reel_ya_salio_en_franja", return_value=False):
            self.assertEqual(
                ig_publisher.ciclo_publicacion_autonoma(cfg=dict(cfg_ig), dry_run=True).get("razon"),
                None, "la pausa no puede desplazar el ancla del día")

        # Y en la antesala no se cuela una pieza menor que se coma el alcance del reel.
        with mock.patch.object(ig_publisher, "_franja_de_reel", return_value=None), \
             mock.patch.object(ig_publisher, "_en_antesala_de_franja", return_value=13):
            antesala = ig_publisher.ciclo_publicacion_autonoma(cfg=dict(cfg_ig))
        self.assertFalse(antesala["ejecutado"])
        self.assertEqual(antesala["razon"], "antesala_del_reel_de_las_13")

        # Y sincronizar_resultados_ig no inventa silencio sobre historias de 24h
        hace_10_dias = (datetime.now() - timedelta(days=10)).strftime("%Y-%m-%d %H:%M:%S")
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE content_queue SET published_at=? WHERE id=?", (hace_10_dias, cid))
        with mock.patch.object(ig_publisher, "_graph_get",
                               side_effect=AssertionError("no debe pedir comments_count de STORIES")):
            sync_st = ig_publisher.sincronizar_resultados_ig(
                cfg=dict(cfg_ig), ruta_resultados=self.resultados,
            )
        self.assertEqual(sync_st["registradas"], 0)

    def test_content_brain_no_genera_tipo_con_tope_ig_en_cero(self) -> None:
        """Si `IG_DAILY_POSTS=0`, `content_brain` no debe planear ni generar posts (0 USD)."""
        cfg = {
            "ANTHROPIC_API_KEY": "clave-falsa",
            "IG_DAILY_POSTS": "0",
            "CONTENT_SOLO_REELS": "false",
        }
        conf = content_brain.leer_config_contenido(cfg)
        self.assertEqual(conf["max_posts"], 0)
        self.assertIn("post", conf["tipos_bloqueados_ig"])
        faltantes = content_brain.calcular_faltantes_hoy(conf)
        self.assertNotIn("post", faltantes)

        # Incluso con `CONTENT_MAX_DAILY_PIECES` explícito o `--tipo post`, nunca llama a la API.
        cfg_explicito = dict(cfg, CONTENT_MAX_DAILY_PIECES="6")
        self.assertNotIn("post", content_brain.calcular_faltantes_hoy(
            content_brain.leer_config_contenido(cfg_explicito)
        ))
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("no debe gastar API en tipo con tope 0")):
            res = content_brain.CerebroContenido(cfg).crear_pieza_del_dia(
                tipo_forzado="post", renderizar=False,
            )
        self.assertFalse(res["ok"])
        self.assertFalse(res["creada"])
        self.assertIn("tope diario 0", str(res["motivo"]))

    def test_vigilar_cola_estancada_registra_anomalia_sin_borrar(self) -> None:
        """Piezas con >48h en `'generado'` dejan WARNING en `el_socio_eventos.log` sin borrarse."""
        cid_vieja = content_manager.encolar(tipo="post", gancho="Post atascado hace dias.")["id"]
        cid_nueva = content_manager.encolar(tipo="video", gancho="Reel fresco de hoy.")["id"]
        database.update_content(cid_vieja, estado="generado", archivo="/tmp/vieja.png")
        database.update_content(cid_nueva, estado="generado", archivo="/tmp/nueva.mp4")
        ahora = datetime(2026, 12, 6, 10, 0, 0)
        hace_50h = (ahora - timedelta(hours=50)).strftime("%Y-%m-%d %H:%M:%S")
        hace_10h = (ahora - timedelta(hours=10)).strftime("%Y-%m-%d %H:%M:%S")
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE content_queue SET updated_at=? WHERE id=?", (hace_50h, cid_vieja))
            con.execute("UPDATE content_queue SET updated_at=? WHERE id=?", (hace_10h, cid_nueva))

        log_tmp = self.tmp_dir / "el_socio_eventos.log"
        base_logger = logging.getLogger("el_socio.ig_publisher")
        handlers_previos = list(base_logger.handlers)
        base_logger.handlers.clear()
        try:
            with mock.patch.object(log_socio, "LOG_PATH", log_tmp):
                estancadas = ig_publisher.vigilar_cola_estancada(ahora=ahora, latido_id="test-48h")
        finally:
            for h in list(base_logger.handlers):
                h.close()
            base_logger.handlers[:] = handlers_previos

        self.assertEqual([e["id"] for e in estancadas], [cid_vieja])
        lineas = [json.loads(ln) for ln in log_tmp.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(lineas), 1)
        self.assertEqual(lineas[0]["level"], "WARNING")
        self.assertIn(f"id={cid_vieja}", lineas[0]["msg"])
        self.assertEqual(database.get_content(cid_vieja)["estado"], "generado")


if __name__ == "__main__":
    unittest.main(verbosity=2)
