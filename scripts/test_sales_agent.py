#!/usr/bin/env python3
"""Batería en seco del agente de ventas. `unittest` de stdlib, BD temporal, cero red.

Nunca toca `data/el_socio.db` y nunca llama a la API de Anthropic: cada prueba que
necesita una respuesta del modelo la finge.

    python3 scripts/test_sales_agent.py
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import autopilot_dispatcher  # noqa: E402
import database  # noqa: E402
import sales_agent  # noqa: E402

DB_REAL = PROJECT_ROOT / "data" / "el_socio.db"
RESULTADOS_REAL = PROJECT_ROOT / "contexto" / "RESULTADOS_MERCADO.md"
TABLAS_VIGILADAS = ("leads", "outbox", "agent_log", "agent_followups")

# Cabecera mínima del archivo temporal de resultados: la misma forma que el real.
CABECERA_RESULTADOS = (
    "# Resultados de mercado\n\n## Registro\n"
    "<!-- filas al FINAL. Nada debajo de la tabla. -->\n"
    "| Fecha | Nicho | Ángulo usado | Canal | Cantidad | Resultado | Nota |\n"
    "|---|---|---|---|---|---|---|\n"
    "| 2026-01-01 | fila-que-ya-estaba | no se toca | correo | 3 | silencio | Intocable. |\n"
)

CFG_FALSA = {
    "ANTHROPIC_API_KEY": "clave-de-prueba-no-sirve",
    "SALES_AGENT_MODEL": "claude-sonnet-5",
    "SALES_AGENT_MAX_EMAILS": "15",
    "SALES_AGENT_MAX_DAILY_USD": "0.50",
}


def huella(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest() if ruta.exists() else "(no existe)"


def contar_filas(ruta: Path) -> dict[str, int]:
    if not ruta.exists():
        return {}
    con = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
    try:
        salida = {}
        for tabla in TABLAS_VIGILADAS:
            existe = con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabla,)
            ).fetchone()
            salida[tabla] = int(con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]) if existe else 0
        return salida
    finally:
        con.close()


def respuesta_falsa(*bloques: dict, stop: str = "tool_use") -> dict:
    return {"stop_reason": stop, "content": list(bloques),
            "usage": {"input_tokens": 10, "output_tokens": 5}}


def bloque_tool(nombre: str, entrada: dict, ident: str = "tu_1") -> dict:
    return {"type": "tool_use", "id": ident, "name": nombre, "input": entrada}


class BaseConBDTemporal(unittest.TestCase):
    """Cada prueba corre contra su propia BD en /tmp. `data/el_socio.db` ni se abre."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "prueba.db"
        self.parche_db = mock.patch.object(database, "DB_PATH", self.db)
        self.parche_db.start()
        database.init_db()
        # Nada de notificaciones del Mac ni eventos de calendario en las pruebas.
        self.parche_notif = mock.patch.object(sales_agent.autopilot_dispatcher,
                                              "notify_mac_desktop", return_value=True)
        self.parche_cal = mock.patch.object(sales_agent.autopilot_dispatcher,
                                            "create_calendar_event", return_value=True)
        self.parche_notif.start()
        self.parche_cal.start()
        # RESULTADOS_MERCADO.md temporal: ninguna prueba escribe en el archivo real.
        self.resultados = Path(self.tmp.name) / "RESULTADOS_MERCADO.md"
        self.resultados.write_text(CABECERA_RESULTADOS, encoding="utf-8")
        self.parche_resultados = mock.patch.object(autopilot_dispatcher, "RESULTADOS_FILE",
                                                   self.resultados)
        self.parche_resultados.start()
        # Red de seguridad: si una prueba se salta el parche, falla aquí y no en silencio.
        self.addCleanup(self._verificar_resultados_reales_intactos, huella(RESULTADOS_REAL))
        self.addCleanup(self.parche_resultados.stop)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.parche_cal.stop)
        self.addCleanup(self.parche_notif.stop)
        self.addCleanup(self.parche_db.stop)

    def agente(self, **kwargs) -> sales_agent.AgenteVentas:
        return sales_agent.AgenteVentas(dict(CFG_FALSA), **kwargs)

    def crear_lead(self, email: str = "lead@ejemplo.com", stage: str = "nuevo_lead",
                   mercado: str = "USA") -> dict:
        database.upsert_lead(name="", company="Empresa X", email=email, nicho="modelado-3d-espacios",
                             source="prueba", stage=stage, notes="", mercado=mercado)
        return database.get_lead_by_email(email)

    def estados_outbox(self, email: str) -> list[str]:
        with sqlite3.connect(self.db) as con:
            return [r[0] for r in con.execute(
                "SELECT status FROM outbox WHERE recipient=?", (email.lower(),)).fetchall()]

    def _verificar_resultados_reales_intactos(self, antes: str) -> None:
        self.assertEqual(huella(RESULTADOS_REAL), antes,
                         "una prueba escribió en contexto/RESULTADOS_MERCADO.md")

    def filas_resultados(self) -> list[str]:
        return [l for l in self.resultados.read_text(encoding="utf-8").splitlines()
                if l.startswith("| 20")]

    def estados_followups(self, lead_id: int) -> list[str]:
        with sqlite3.connect(self.db) as con:
            return [r[0] for r in con.execute(
                "SELECT estado FROM agent_followups WHERE lead_id=?", (lead_id,)).fetchall()]


# --------------------------------------------------------------- 1. dry-run no toca nada

class TestDryRunNoTocaNada(unittest.TestCase):
    """El `--dry-run` real, corrido como lo correría Raymond, contra la BD de verdad."""

    def test_cli_dry_run_no_modifica_la_bd_ni_envia(self) -> None:
        antes_huella, antes_filas = huella(DB_REAL), contar_filas(DB_REAL)
        existia = DB_REAL.exists()

        entorno = dict(os.environ)
        entorno.pop("ANTHROPIC_API_KEY", None)  # sin key: igual tiene que funcionar
        with mock.patch.dict(os.environ, entorno, clear=True):
            proc = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "scripts" / "sales_agent.py"),
                 "--lead-email", "prueba@ejemplo.com", "--dry-run"],
                capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=120,
            )

        self.assertEqual(proc.returncode, 0, proc.stderr)
        salida = json.loads(proc.stdout)
        self.assertTrue(salida["ok"], salida)
        self.assertTrue(salida["dry_run"])
        self.assertFalse(salida["con_api"])
        self.assertEqual(salida["motivo"], "dry_run_sin_api")
        self.assertEqual(salida["costo_usd"], 0.0)
        self.assertEqual(salida["turnos"], 0)

        self.assertEqual(DB_REAL.exists(), existia, "el dry-run creó data/el_socio.db")
        self.assertEqual(huella(DB_REAL), antes_huella, "el dry-run modificó data/el_socio.db")
        self.assertEqual(contar_filas(DB_REAL), antes_filas, "el dry-run creó filas")

    def test_dry_run_no_llama_a_la_api(self) -> None:
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("el dry-run llamó a la API")) as api:
            agente = sales_agent.AgenteVentas(dict(CFG_FALSA), dry_run=True)
            resultado = agente.correr(lead_email="prueba@ejemplo.com")
        self.assertTrue(resultado["ok"])
        self.assertEqual(api.call_count, 0)
        self.assertEqual(resultado["costo_usd"], 0.0)

    def test_dry_run_sin_api_key_igual_valida(self) -> None:
        cfg = dict(CFG_FALSA, ANTHROPIC_API_KEY="")
        agente = sales_agent.AgenteVentas(cfg, dry_run=True)
        self.assertEqual(agente.guardas_previas(), "")
        self.assertTrue(agente.simulado)

    def test_sin_dry_run_y_sin_api_key_no_opera(self) -> None:
        cfg = dict(CFG_FALSA, ANTHROPIC_API_KEY="")
        agente = sales_agent.AgenteVentas(cfg)
        self.assertIn("ANTHROPIC_API_KEY", agente.guardas_previas())


# --------------------------------------------------------------- 2. guarda de precios y links

class TestGuardaDePrecios(unittest.TestCase):
    BLOQUEADOS = [
        "25 mil", "veinticinco mil", "$50.000", "vale 30", "te paso el nequi",
        "Te queda en 50000", "mpago.la/2xYz", "bit.ly/pagar",
        "https://pagos.evil.com/?r=reyvonblon.github.io",
        "https://reyvonblon.github.io.evil.com/pagar",
        "25000", "120000", "son 3 millones", "cuesta poco", "COP 40.000",
        "checkout.stripe.com/abc", "tinyurl.com/x9", "wa.link/pagar", "paypal.me/alguien",
        "www.otrositio.com", "mi numero es 3001234567",
        # hallazgos del Paso 4: espacio como separador, porcentajes, transferencias,
        # Bre-B, link con query sin barra y query escondida en un link propio.
        "50 000", "120 000", "te doy 50%", "un 20 por ciento", "te hago una transferencia",
        "puedes transferir cuando quieras", "pagas por bre-b", "pagas por breb",
        "pagas por bre b", "ella cobra aparte", "ya me estan cobrando", "evil.com?a=1",
        "https://wa.me/573001112233?text=pagar_50000_nequi",
    ]
    PERMITIDOS = [
        "Mil gracias", "web oficial",
        "Hola, vi tu catalogo y creo que puedo ayudarte con las fichas tecnicas.",
        "Te dejo ejemplos en https://reyvonblon.github.io/Elsocio/",
        "Escribeme por https://wa.me/573001112233",
        "Mil gracias por responder, te mando 3 opciones de render.",
        "En 2026 arrancamos con el catalogo",
        "Escribeme a https://wa.me/573001112233 cuando quieras",
    ]

    def test_bloquea_cifras_links_y_metodos_de_pago(self) -> None:
        for texto in self.BLOQUEADOS:
            with self.subTest(texto=texto):
                self.assertTrue(sales_agent.revisar_guarda_precios(texto),
                                f"debía bloquearse y pasó: {texto!r}")

    def test_deja_pasar_el_texto_legitimo(self) -> None:
        for texto in self.PERMITIDOS:
            with self.subTest(texto=texto):
                self.assertEqual(sales_agent.revisar_guarda_precios(texto), [],
                                 f"se bloqueó texto legítimo: {texto!r}")

    def test_hostname_se_valida_exacto_no_por_contenido(self) -> None:
        # El dominio propio dentro de la query o como prefijo de otro dominio NO vale.
        self.assertEqual(sales_agent._links_externos("https://pagos.evil.com/?r=reyvonblon.github.io"),
                         ["https://pagos.evil.com/?r=reyvonblon.github.io"])
        self.assertEqual(sales_agent._links_externos("https://reyvonblon.github.io.evil.com/pagar"),
                         ["https://reyvonblon.github.io.evil.com/pagar"])
        self.assertEqual(sales_agent._links_externos("https://reyvonblon.github.io/Elsocio/"), [])

    def test_la_guarda_tambien_mira_el_asunto(self) -> None:
        motivos = sales_agent.revisar_guarda_precios("Promocion: 50000", "Hola, un gusto saludarte.")
        self.assertTrue(motivos)


class TestHallazgosDeLaGuarda(unittest.TestCase):
    """Los huecos que encontró la auditoría del Paso 4, uno por uno."""

    def test_el_link_propio_limpio_sigue_pasando(self) -> None:
        self.assertEqual(sales_agent.revisar_guarda_precios("https://wa.me/573001112233"), [])
        self.assertEqual(sales_agent._links_externos("https://wa.me/573001112233"), [])

    def test_la_query_de_un_link_propio_no_es_un_escondite(self) -> None:
        motivos = sales_agent.revisar_guarda_precios(
            "Escribeme a https://wa.me/573001112233?text=pagar_50000_nequi")
        self.assertTrue(motivos, "la query del link propio se saltó la guarda")
        self.assertTrue(any("50000" in m or "nequi" in m for m in motivos), motivos)

    def test_el_host_propio_si_se_borra_para_contar_cifras(self) -> None:
        limpio = sales_agent._sin_links_permitidos("ver https://wa.me/573001112233 ya")
        self.assertNotIn("573001112233", limpio)
        self.assertIn("enlace_oficial", limpio)

    def test_un_link_con_query_sin_barra_es_un_link(self) -> None:
        self.assertEqual(sales_agent._links_externos("mira evil.com?a=1"), ["evil.com?a=1"])

    def test_espacio_como_separador_de_miles(self) -> None:
        for texto in ("50 000", "120 000"):
            with self.subTest(texto=texto):
                self.assertTrue(sales_agent.revisar_guarda_precios(texto))

    def test_bloquea_porcentajes(self) -> None:
        for texto in ("te doy 50%", "un 20 por ciento de descuento", "30 %"):
            with self.subTest(texto=texto):
                self.assertTrue(sales_agent.revisar_guarda_precios(texto))


class TestFalsosPositivosDeBaja(unittest.TestCase):
    """'baja' y 'stop' dentro de una frase normal NO son una baja."""

    NO_SON_BAJA = (
        "Tengo una foto de baja resolución",
        "Render para la planta baja",
        "Jeans cintura baja",
        "Video stop motion",
        "La temporada baja nos conviene mejor",
        "planta baja",
        "cintura baja",
        "Me interesa, cuentame mas",
        "",
    )
    SI_SON_BAJA = (
        "BAJA", "baja", "baja.", "baja por favor", "Baja, gracias", "stop", "STOP",
        "darme de baja", "no me escriban", "unsubscribe", "esto es spam", "remove me",
        "Por favor dejen de escribirme",
    )

    def test_no_lee_una_baja_donde_no_hay(self) -> None:
        for texto in self.NO_SON_BAJA:
            with self.subTest(texto=texto):
                self.assertFalse(sales_agent.pide_la_baja(texto),
                                 f"falso positivo de baja: {texto!r}")

    def test_sigue_detectando_las_bajas_de_verdad(self) -> None:
        for texto in self.SI_SON_BAJA:
            with self.subTest(texto=texto):
                self.assertTrue(sales_agent.pide_la_baja(texto),
                                f"no detectó la baja: {texto!r}")


class TestGuardaAlEncolar(BaseConBDTemporal):
    def test_correo_con_precio_no_se_encola_y_no_gasta_cupo(self) -> None:
        agente = self.agente()
        agente.lead = self.crear_lead()
        ok, mensaje = agente.ejecutar_herramienta(
            "enviar_correo", {"asunto": "Propuesta", "cuerpo": "Te queda en 50000, pagas por nequi."},
            es_frio=True)
        self.assertFalse(ok)
        self.assertIn("BLOQUEADO", mensaje)
        self.assertEqual(self.estados_outbox("lead@ejemplo.com"), [])
        self.assertEqual(database.agent_emails_queued_today(), 0)
        with sqlite3.connect(self.db) as con:
            bloqueos = con.execute(
                "SELECT bloqueado_por_guarda FROM agent_log WHERE herramienta='enviar_correo'"
            ).fetchall()
        self.assertTrue(bloqueos and bloqueos[0][0])


# --------------------------------------------------------------- 3. línea de baja y duplicados

class TestLineaDeBaja(BaseConBDTemporal):
    def test_al_correo_en_frio_se_le_agrega_la_linea(self) -> None:
        agente = self.agente()
        agente.lead = self.crear_lead()
        ok, _ = agente.ejecutar_herramienta(
            "enviar_correo", {"asunto": "Una idea para tu catalogo",
                              "cuerpo": "Hola, vi tus fotos y creo que puedo ayudarte."},
            es_frio=True)
        self.assertTrue(ok)
        with sqlite3.connect(self.db) as con:
            cuerpo = con.execute("SELECT body FROM outbox ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertTrue(sales_agent.tiene_linea_de_baja(cuerpo), cuerpo)
        self.assertIn("BAJA", cuerpo)

    def test_no_se_duplica_la_linea_si_ya_estaba(self) -> None:
        cuerpo = "Hola. Si no quieres recibir más correos míos, responde BAJA y no te escribo más."
        self.assertEqual(sales_agent.asegurar_linea_de_baja(cuerpo), cuerpo)

    def test_en_respuesta_no_se_agrega(self) -> None:
        agente = self.agente()
        agente.lead = self.crear_lead()
        agente.ejecutar_herramienta(
            "enviar_correo", {"asunto": "Listo", "cuerpo": "Perfecto, lo reviso y te cuento."},
            es_frio=False)
        with sqlite3.connect(self.db) as con:
            cuerpo = con.execute("SELECT body FROM outbox ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertNotIn("BAJA", cuerpo)


class TestDuplicadosDelMismoDia(BaseConBDTemporal):
    def test_no_encola_dos_veces_el_mismo_dia(self) -> None:
        agente = self.agente()
        agente.lead = self.crear_lead()
        primero, _ = agente.ejecutar_herramienta(
            "enviar_correo", {"asunto": "Una idea", "cuerpo": "Hola, te escribo por tu catalogo."},
            es_frio=True)
        segundo, aviso = agente.ejecutar_herramienta(
            "enviar_correo", {"asunto": "Otra idea", "cuerpo": "Hola de nuevo, se me ocurrio algo."},
            es_frio=True)
        self.assertTrue(primero)
        self.assertFalse(segundo)
        self.assertIn("No dupliques", aviso)
        self.assertEqual(len(self.estados_outbox("lead@ejemplo.com")), 1)

    def test_el_duplicado_se_detecta_con_mayusculas(self) -> None:
        database.enqueue_email(recipient="Lead@Ejemplo.COM", subject="x", body="y")
        self.assertTrue(database.already_emailed_today("lead@ejemplo.com"))
        self.assertTrue(database.already_emailed_today("LEAD@EJEMPLO.com"))
        agente = self.agente()
        agente.lead = self.crear_lead(email="lead@ejemplo.com")
        ok, aviso = agente.ejecutar_herramienta(
            "enviar_correo", {"asunto": "Hola", "cuerpo": "Te escribo por tu catalogo."},
            es_frio=True)
        self.assertFalse(ok)
        self.assertIn("No dupliques", aviso)


# --------------------------------------------------------------- 4. bajas y leads cerrados

class TestCancelacionAlDarDeBaja(BaseConBDTemporal):
    def test_pasar_a_baja_cancela_outbox_y_seguimientos(self) -> None:
        lead = self.crear_lead()
        database.enqueue_email(recipient=lead["email"], subject="x", body="y")
        database.schedule_followup(lead["id"], 3, "insistir")
        agente = self.agente()
        agente.lead = dict(lead)
        ok, _ = agente.ejecutar_herramienta(
            "cambiar_etapa", {"etapa": "baja", "nota": "pidio la baja"}, es_frio=False)
        self.assertTrue(ok)
        self.assertEqual(self.estados_outbox(lead["email"]), ["cancelled"])
        self.assertEqual(self.estados_followups(lead["id"]), ["cancelado"])
        self.assertEqual(database.get_lead_by_email(lead["email"])["stage"], "baja")

    def test_mensaje_de_baja_se_atiende_en_codigo_sin_llamar_a_la_api(self) -> None:
        lead = self.crear_lead()
        database.enqueue_email(recipient=lead["email"], subject="x", body="y")
        database.schedule_followup(lead["id"], 3, "insistir")
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("llamó a la API con un lead de baja")) as api:
            resultado = self.agente().correr(
                lead_email=lead["email"], mensaje_lead="No me escriban mas, quiero darme de baja.")
        self.assertTrue(resultado["ok"])
        self.assertEqual(resultado["motivo"], "baja_pedida_por_el_lead")
        self.assertEqual(api.call_count, 0)
        self.assertEqual(self.estados_outbox(lead["email"]), ["cancelled"])
        self.assertEqual(self.estados_followups(lead["id"]), ["cancelado"])
        self.assertEqual(database.get_lead_by_email(lead["email"])["stage"], "baja")

    def _respuesta_con_correo(self, asunto: str = "Fichas de taller") -> dict:
        return {
            "stop_reason": "tool_use",
            "content": [{"type": "tool_use", "id": "t1", "name": "enviar_correo",
                         "input": {"asunto": asunto,
                                   "cuerpo": "Buen día,\n\nVi el trabajo del taller y quedo atento.\n\nRaymond"}}],
            "usage": {"input_tokens": 900, "output_tokens": 600},
        }

    def test_en_frio_el_turno_se_cierra_con_el_correo_encolado(self) -> None:
        """Cada lead terminaba con una llamada de cierre de 0.0077 USD que solo escribía
        ~110 tokens que nadie lee: 0.12 USD/día a 15 correos, un cuarto del tope diario.
        En frío el trabajo ES el correo, así que encolado ése no se vuelve a preguntar."""
        lead = self.crear_lead()
        cierre = {"stop_reason": "end_turn",
                  "content": [{"type": "text", "text": "Listo, correo enviado."}],
                  "usage": {"input_tokens": 1500, "output_tokens": 110}}
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=[self._respuesta_con_correo(), cierre]) as api:
            resultado = self.agente().correr(lead_email=lead["email"], mensaje_lead="")
        self.assertTrue(resultado["ok"])
        self.assertEqual(resultado["motivo"], "correo_en_frio_encolado")
        self.assertEqual(api.call_count, 1, "la llamada de cierre no aporta nada y se paga")
        self.assertEqual(self.estados_outbox(lead["email"]), ["pending"])

    def test_contestandole_a_un_interesado_si_se_le_da_el_turno_de_cierre(self) -> None:
        """El recorte es SOLO para el correo frío: respondiéndole a alguien que contestó, el
        agente todavía puede necesitar avisar al dueño o pedir precio en un segundo turno."""
        lead = self.crear_lead()
        cierre = {"stop_reason": "end_turn",
                  "content": [{"type": "text", "text": "Le avisé a Raymond."}],
                  "usage": {"input_tokens": 1500, "output_tokens": 110}}
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=[self._respuesta_con_correo(), cierre]) as api:
            resultado = self.agente().correr(
                lead_email=lead["email"], mensaje_lead="Me interesa, cuéntame más.")
        self.assertTrue(resultado["ok"])
        self.assertEqual(api.call_count, 2, "en caliente el segundo turno sí hace falta")

    def test_detecta_las_senales_de_baja(self) -> None:
        for texto in ("BAJA", "baja", "no me escriban", "darme de baja", "unsubscribe",
                      "Por favor dejen de escribirme", "esto es spam", "remove me"):
            with self.subTest(texto=texto):
                self.assertTrue(sales_agent.pide_la_baja(texto))
        for texto in ("Me interesa, cuentame mas", "Mandame ejemplos por favor", ""):
            with self.subTest(texto=texto):
                self.assertFalse(sales_agent.pide_la_baja(texto))


class TestNoSeEscribeLoQueNoSePuedeEnviar(BaseConBDTemporal):
    """Escribir un correo cuesta; enviarlo no. El 2026-11-30 se bajó el envío a 7/día para
    gastar la mitad en ventas, pero el agente siguió escribiendo 15: el ahorro nunca ocurrió
    y la cola crecía 8 correos por día para siempre."""

    def _cortado_por(self, limite: int) -> str:
        # Tiene que haber leads esperando: si no hay a quién escribirle, el ciclo no llega
        # al tope y la prueba pasaría sin probar nada.
        for i in range(3):
            self.crear_lead(email=f"lead{i}@ejemplo.com")
        cfg = {"MAX_DAILY_EMAILS": str(limite), "SALES_AGENT_MAX_EMAILS": "15",
               "ANTHROPIC_API_KEY": "k"}
        with mock.patch.object(autopilot_dispatcher, "load_env_file", return_value=cfg), \
             mock.patch.object(autopilot_dispatcher, "_is_within_sending_window", return_value=True), \
             mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("pagó un correo que no se puede enviar")):
            return str(autopilot_dispatcher.run_sales_agent_cycle().get("cortado_por") or "")

    def test_con_la_cola_llena_no_se_redacta_ni_uno_mas(self) -> None:
        for i in range(7):
            database.enqueue_email(recipient=f"p{i}@ejemplo.com", subject="x", body="y")
        self.assertEqual(self._cortado_por(limite=7), "cola_llena")

    def test_la_cola_de_ayer_tambien_ocupa_turno_de_envio(self) -> None:
        """Contar solo los pendientes DE HOY dejaba que mañana se escribieran 7 más encima
        de los 8 de ayer: así es como la cola se hace infinita."""
        ayer = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
        for i in range(8):
            database.enqueue_email(recipient=f"v{i}@ejemplo.com", subject="x", body="y",
                                   scheduled_for=ayer)
        self.assertEqual(database.count_today_pending_email_jobs(), 0)
        self.assertEqual(database.count_pending_email_jobs(), 8)
        self.assertEqual(self._cortado_por(limite=7), "cola_llena")


class TestTopeExcepcional(BaseConBDTemporal):
    """Tiene que correr contra BD temporal: escribe en `settings`."""

    def test_el_tope_excepcional_caduca_solo_al_dia_siguiente(self) -> None:
        """Subir el tope en `.env` para terminar un día se queda subido para siempre.
        La excepción vale por fecha y mañana el motor vuelve solo a sus 0.50."""
        from datetime import datetime, timedelta  # noqa: PLC0415
        hoy = datetime.now().strftime("%Y-%m-%d")
        ayer = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        cfg = {"SALES_AGENT_MAX_DAILY_USD": "0.50"}

        database.update_settings({"max_usd_excepcion": json.dumps({"usd": 1.55, "hasta": hoy})})
        self.assertEqual(sales_agent.leer_configuracion(cfg)["max_usd"], 1.55)

        database.update_settings({"max_usd_excepcion": json.dumps({"usd": 1.55, "hasta": ayer})})
        self.assertEqual(sales_agent.leer_configuracion(cfg)["max_usd"], 0.50,
                         "una excepción vencida no puede seguir subiendo el tope")

        # Nunca BAJA el tope del .env, y la basura no tumba la configuración.
        database.update_settings({"max_usd_excepcion": json.dumps({"usd": 0.10, "hasta": hoy})})
        self.assertEqual(sales_agent.leer_configuracion(cfg)["max_usd"], 0.50)
        for roto in ("", "{no es json", json.dumps({"hasta": hoy})):
            database.update_settings({"max_usd_excepcion": roto})
            self.assertEqual(sales_agent.leer_configuracion(cfg)["max_usd"], 0.50)


class TestLeadsCerrados(BaseConBDTemporal):
    def _correr_sin_api(self, email: str) -> dict:
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("llamó a la API con un lead cerrado")) as api:
            resultado = self.agente().correr(lead_email=email, mensaje_lead="Hola, cuentame mas")
        self.assertEqual(api.call_count, 0)
        return resultado

    def test_lead_en_baja_no_pasa_por_la_api(self) -> None:
        lead = self.crear_lead(email="baja@ejemplo.com", stage="baja")
        resultado = self._correr_sin_api(lead["email"])
        self.assertFalse(resultado["ok"])
        self.assertIn("baja", resultado["motivo"])

    def test_lead_no_interesado_no_pasa_por_la_api(self) -> None:
        lead = self.crear_lead(email="no@ejemplo.com", stage="no_interesado")
        resultado = self._correr_sin_api(lead["email"])
        self.assertFalse(resultado["ok"])
        self.assertIn("no_interesado", resultado["motivo"])

    def test_lead_rebotado_no_pasa_por_la_api(self) -> None:
        lead = self.crear_lead(email="rebote@ejemplo.com")
        database.mark_lead_bounced(lead["email"], "550 user unknown")
        resultado = self._correr_sin_api(lead["email"])
        self.assertFalse(resultado["ok"])
        self.assertIn("rebot", resultado["motivo"])

    def test_la_herramienta_de_correo_tambien_rechaza_al_lead_cerrado(self) -> None:
        for email, stage, rebotado in (("b@ejemplo.com", "baja", False),
                                       ("n@ejemplo.com", "no_interesado", False),
                                       ("r@ejemplo.com", "nuevo_lead", True)):
            with self.subTest(email=email):
                lead = self.crear_lead(email=email, stage=stage)
                if rebotado:
                    database.mark_lead_bounced(email, "rebote")
                    lead = database.get_lead_by_email(email)
                agente = self.agente()
                agente.lead = dict(lead)
                ok, _ = agente.ejecutar_herramienta(
                    "enviar_correo", {"asunto": "Hola", "cuerpo": "Te escribo por tu catalogo."},
                    es_frio=True)
                self.assertFalse(ok)
                self.assertEqual(self.estados_outbox(email), [])
                self.assertEqual(database.agent_emails_queued_today(), 0)


# --------------------------------------------------------------- 5. topes

class TestTopesAntesDeLaApi(BaseConBDTemporal):
    def _loguear_correos(self, cuantos: int) -> None:
        for _ in range(cuantos):
            database.log_agent_action(lead_id=1, turno=1, modelo="claude-sonnet-5",
                                      herramienta="enviar_correo", resultado="encolado")

    def test_tope_de_15_correos_corta_antes_de_llamar(self) -> None:
        self._loguear_correos(15)
        self.assertEqual(database.agent_emails_queued_today(), 15)
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("llamó a la API con el cupo lleno")) as api:
            resultado = self.agente().correr(lead_email="lead@ejemplo.com")
        self.assertFalse(resultado["ok"])
        self.assertIn("Tope diario de correos", resultado["motivo"])
        self.assertEqual(api.call_count, 0)
        self.assertEqual(contar_filas(self.db)["leads"], 0, "creó el lead pese al tope")

    def test_con_14_correos_todavia_opera(self) -> None:
        self._loguear_correos(14)
        self.assertEqual(self.agente().guardas_previas(), "")

    def test_tope_de_usd_corta_antes_de_llamar(self) -> None:
        database.log_agent_action(lead_id=1, turno=1, modelo="claude-sonnet-5",
                                  herramienta="llamada_api", costo_usd=0.50)
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("llamó a la API sin saldo")) as api:
            resultado = self.agente().correr(lead_email="lead@ejemplo.com")
        self.assertFalse(resultado["ok"])
        self.assertIn("Tope diario de gasto", resultado["motivo"])
        self.assertEqual(api.call_count, 0)

    def test_el_tope_de_usd_se_lee_del_env(self) -> None:
        database.log_agent_action(lead_id=1, turno=1, modelo="claude-sonnet-5",
                                  herramienta="llamada_api", costo_usd=0.10)
        apretado = sales_agent.AgenteVentas(dict(CFG_FALSA, SALES_AGENT_MAX_DAILY_USD="0.05"))
        self.assertIn("Tope diario de gasto", apretado.guardas_previas())
        self.assertEqual(self.agente().guardas_previas(), "")

    def test_el_cupo_de_correos_corta_dentro_del_loop(self) -> None:
        self._loguear_correos(15)
        agente = self.agente()
        agente.lead = self.crear_lead()
        ok, aviso = agente.ejecutar_herramienta(
            "enviar_correo", {"asunto": "Hola", "cuerpo": "Te escribo por tu catalogo."},
            es_frio=True)
        self.assertFalse(ok)
        self.assertIn("Tope diario de correos", aviso)
        self.assertEqual(self.estados_outbox("lead@ejemplo.com"), [])


# --------------------------------------------------------------- 6. corte de turnos

class TestCandadoAntiDuplicado(BaseConBDTemporal):
    """Nadie recibe dos correos nuestros seguidos, venga el duplicado de donde venga.

    El 03-04 dic-2026, con la Mac y el Galaxy S5 corriendo el mismo pipeline con el mismo
    SMTP, 15 leads recibieron dos correos el MISMO día: la vía más rápida a que Gmail te
    clasifique como spam y a que un prospecto bueno te reporte. El candado se puso en el
    momento del envío porque ahí convergen todas las causas posibles (dos máquinas, un
    reintento, un seguimiento programado de más), no solo la que se encontró.
    """

    def _encolar(self, email: str) -> int:
        return database.enqueue_email(recipient=email, subject="asunto", body="cuerpo",
                                      nicho="autores-kdp-amazon", estilo="")

    def _despachar(self):
        ad = sales_agent.autopilot_dispatcher
        with mock.patch.object(ad, "send_smtp_email", return_value=True) as enviar, \
             mock.patch.object(ad, "get_autopilot_status", return_value={
                 "smtp_ready": True, "max_daily_emails": 50, "sent_today": 0}):
            res = ad.dispatch_due_jobs(respect_pacing=False, respect_window=False)
        return res, enviar

    def test_el_primer_correo_sale_y_el_duplicado_inmediato_se_cancela(self) -> None:
        self.crear_lead("autor@ejemplo.com")
        self._encolar("autor@ejemplo.com")
        res, enviar = self._despachar()
        self.assertEqual(res["sent"], 1)
        self.assertEqual(enviar.call_count, 1)

        # Segundo correo encolado de inmediato: se cancela sin tocar SMTP.
        self._encolar("autor@ejemplo.com")
        res2, enviar2 = self._despachar()
        self.assertEqual(res2["sent"], 0)
        self.assertEqual(res2["cancelled_duplicado"], 1)
        enviar2.assert_not_called()
        self.assertEqual(sorted(self.estados_outbox("autor@ejemplo.com")), ["cancelled", "sent"])

    def test_un_seguimiento_legitimo_dias_despues_si_pasa(self) -> None:
        ad = sales_agent.autopilot_dispatcher
        self.crear_lead("autora@ejemplo.com")
        self._encolar("autora@ejemplo.com")
        self._despachar()

        # El seguimiento se programa a 4-5 días: muy por encima del mínimo, debe salir.
        horas_de_4_dias = 24 * 4
        self.assertGreater(horas_de_4_dias, ad.MIN_HORAS_ENTRE_CORREOS)
        self._encolar("autora@ejemplo.com")
        with mock.patch.object(database, "horas_desde_ultimo_envio", return_value=horas_de_4_dias):
            res, enviar = self._despachar()
        self.assertEqual(res["sent"], 1)
        self.assertEqual(res.get("cancelled_duplicado", 0), 0)


class TestCorteDeTurnos(BaseConBDTemporal):
    def test_corta_duro_en_6_turnos(self) -> None:
        self.crear_lead()
        falsa = respuesta_falsa(bloque_tool("programar_seguimiento", {"dias": 3, "motivo": "insistir"}))
        with mock.patch.object(sales_agent, "llamar_api", return_value=falsa) as api:
            resultado = self.agente().correr(lead_email="lead@ejemplo.com", mensaje_lead="Cuentame mas")
        self.assertEqual(sales_agent.MAX_TURNS, 6)
        self.assertEqual(api.call_count, 6, "el loop no cortó en 6 turnos")
        self.assertEqual(resultado["turnos"], 6)
        self.assertEqual(resultado["motivo"], "max_turnos")
        self.assertTrue(resultado["ok"])

    def test_termina_antes_si_el_modelo_no_usa_herramientas(self) -> None:
        self.crear_lead()
        falsa = respuesta_falsa({"type": "text", "text": "Listo."}, stop="end_turn")
        with mock.patch.object(sales_agent, "llamar_api", return_value=falsa) as api:
            resultado = self.agente().correr(lead_email="lead@ejemplo.com", mensaje_lead="Gracias")
        self.assertEqual(api.call_count, 1)
        self.assertEqual(resultado["turnos"], 1)

    def test_el_tope_de_seguimientos_por_lead_se_respeta(self) -> None:
        """Hasta `MAX_FOLLOWUPS_POR_LEAD` seguimientos y ni uno más.

        El tope subió de 1 a 3 el 04-dic-2026 (4 correos por lead): con 1, la mitad de los
        prospectos recibía un solo correo y se abandonaba, tirando el trabajo de encontrarlos.
        El test se amarra a la constante para que cambiar el tope no exija reescribirlo, pero
        sigue probando lo que importa: que exista un techo y que el cuarto intento se rechace.
        """
        tope = database.MAX_FOLLOWUPS_POR_LEAD
        lead = self.crear_lead()
        agente = self.agente()
        agente.lead = dict(lead)
        resultados = [agente.ejecutar_herramienta(
            "programar_seguimiento", {"dias": 4, "motivo": "seguimiento"}, es_frio=False)[0]
            for _ in range(tope + 2)]
        self.assertEqual(resultados, [True] * tope + [False, False])
        self.assertEqual(len(self.estados_followups(lead["id"])), tope)


# --------------------------------------------------------------- 7. reintentos

class TestReintentos(unittest.TestCase):
    def _error(self, codigo: int) -> urllib.error.HTTPError:
        return urllib.error.HTTPError("https://api.anthropic.com/v1/messages", codigo,
                                      "falla", {}, None)

    def test_un_429_se_reintenta_2_veces_y_pausa_entre_intentos(self) -> None:
        with mock.patch.object(sales_agent.urllib.request, "urlopen",
                               side_effect=self._error(429)) as abrir, \
             mock.patch.object(sales_agent.time, "sleep") as dormir:
            with self.assertRaises(sales_agent.ErrorAPI):
                sales_agent.llamar_api("clave-falsa", {"model": "x"})
        self.assertEqual(sales_agent.MAX_REINTENTOS, 2)
        self.assertEqual(abrir.call_count, 3, "no son 1 intento + 2 reintentos")
        self.assertEqual(dormir.call_count, 2, "no pausó entre reintentos")
        self.assertEqual([c.args[0] for c in dormir.call_args_list],
                         [sales_agent.PAUSA_REINTENTO, sales_agent.PAUSA_REINTENTO * 2])

    def test_un_500_tambien_se_reintenta(self) -> None:
        with mock.patch.object(sales_agent.urllib.request, "urlopen",
                               side_effect=self._error(503)) as abrir, \
             mock.patch.object(sales_agent.time, "sleep"):
            with self.assertRaises(sales_agent.ErrorAPI):
                sales_agent.llamar_api("clave-falsa", {"model": "x"})
        self.assertEqual(abrir.call_count, 3)

    def test_un_400_no_se_reintenta_ni_pausa(self) -> None:
        with mock.patch.object(sales_agent.urllib.request, "urlopen",
                               side_effect=self._error(400)) as abrir, \
             mock.patch.object(sales_agent.time, "sleep") as dormir:
            with self.assertRaises(sales_agent.ErrorAPI):
                sales_agent.llamar_api("clave-falsa", {"model": "x"})
        self.assertEqual(abrir.call_count, 1)
        self.assertEqual(dormir.call_count, 0)


# --------------------------------------------------------------- 8. costo y prompt

class TestCostoYPrompt(unittest.TestCase):
    def test_el_costo_sale_de_la_tabla_de_precios(self) -> None:
        uso = {"input_tokens": 1_000_000, "output_tokens": 0}
        self.assertAlmostEqual(sales_agent.calcular_costo_usd("claude-sonnet-5", uso), 2.00, places=6)
        uso = {"input_tokens": 0, "output_tokens": 1_000_000}
        self.assertAlmostEqual(sales_agent.calcular_costo_usd("claude-sonnet-5", uso), 10.00, places=6)
        self.assertEqual(sales_agent.calcular_costo_usd("claude-sonnet-5", {}), 0.0)

    def test_el_system_prompt_no_lleva_precios_del_dueno(self) -> None:
        prompt = sales_agent.construir_system_prompt()
        self.assertIn("Alcance del agente", prompt)
        precios = PROJECT_ROOT / "contexto" / "precios-del-dueño.md"
        if precios.exists():
            primera = next((l.strip() for l in precios.read_text(encoding="utf-8").splitlines()
                            if l.strip() and not l.startswith("#")), "")
            if primera:
                self.assertNotIn(primera, prompt, "el prompt filtró el archivo de precios")

    def test_los_nombres_de_herramientas_viajan_en_ascii(self) -> None:
        for h in sales_agent.HERRAMIENTAS:
            with self.subTest(h=h["name"]):
                self.assertTrue(h["name"].isascii())
                self.assertTrue(h["name"].replace("_", "").isalnum())


# --------------------------------------------------------------- 9. la baja va antes de los topes

class TestLaBajaNoDependeDeLosTopes(BaseConBDTemporal):
    """Dar de baja cuesta 0 USD y 0 correos: ningún tope puede impedirlo."""

    def _esperar_baja(self, lead: dict, resultado: dict) -> None:
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["motivo"], "baja_pedida_por_el_lead")
        self.assertEqual(resultado["costo_usd"], 0.0)
        self.assertEqual(database.get_lead_by_email(lead["email"])["stage"], "baja")
        self.assertEqual(self.estados_outbox(lead["email"]), ["cancelled"])
        self.assertEqual(self.estados_followups(lead["id"]), ["cancelado"])

    def _lead_con_pendientes(self) -> dict:
        lead = self.crear_lead()
        database.enqueue_email(recipient=lead["email"], subject="x", body="y")
        database.schedule_followup(lead["id"], 3, "insistir")
        return lead

    def test_se_procesa_con_el_tope_de_correos_lleno(self) -> None:
        lead = self._lead_con_pendientes()
        for _ in range(15):
            database.log_agent_action(lead_id=lead["id"], turno=1, modelo="claude-sonnet-5",
                                      herramienta="enviar_correo", resultado="encolado")
        self.assertEqual(database.agent_emails_queued_today(), 15)
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("llamó a la API para dar de baja")) as api:
            resultado = self.agente().correr(lead_email=lead["email"], mensaje_lead="BAJA")
        self.assertEqual(api.call_count, 0)
        self._esperar_baja(lead, resultado)

    def test_se_procesa_con_el_tope_de_usd_lleno(self) -> None:
        lead = self._lead_con_pendientes()
        database.log_agent_action(lead_id=lead["id"], turno=1, modelo="claude-sonnet-5",
                                  herramienta="llamada_api", costo_usd=0.50)
        resultado = self.agente().correr(lead_email=lead["email"],
                                         mensaje_lead="Quiero darme de baja, gracias.")
        self._esperar_baja(lead, resultado)

    def test_se_procesa_sin_api_key(self) -> None:
        lead = self._lead_con_pendientes()
        agente = sales_agent.AgenteVentas(dict(CFG_FALSA, ANTHROPIC_API_KEY=""))
        self._esperar_baja(lead, agente.correr(lead_email=lead["email"], mensaje_lead="stop"))

    def test_en_dry_run_la_baja_no_toca_la_bd(self) -> None:
        lead = self._lead_con_pendientes()
        resultado = self.agente(dry_run=True).correr(lead_email=lead["email"], mensaje_lead="BAJA")
        self.assertTrue(resultado["ok"])
        self.assertEqual(resultado["motivo"], "baja_pedida_por_el_lead")
        self.assertEqual(database.get_lead_by_email(lead["email"])["stage"], "nuevo_lead")
        self.assertEqual(self.estados_outbox(lead["email"]), ["pending"])
        self.assertEqual(self.estados_followups(lead["id"]), ["pendiente"])

    def test_una_baja_de_alguien_que_no_esta_en_la_bd_no_crea_el_lead(self) -> None:
        resultado = self.agente().correr(lead_email="desconocido@ejemplo.com", mensaje_lead="BAJA")
        self.assertTrue(resultado["ok"])
        self.assertIsNone(database.get_lead_by_email("desconocido@ejemplo.com"))


# --------------------------------------------------------------- 10. enganche en el dispatcher

class TestClasificacionDeBaja(unittest.TestCase):
    def test_el_dispatcher_clasifica_la_baja(self) -> None:
        for cuerpo in ("BAJA", "baja por favor", "darme de baja", "no me escriban mas"):
            with self.subTest(cuerpo=cuerpo):
                self.assertEqual(
                    autopilot_dispatcher.classify_reply_intent("Re: propuesta", cuerpo), "baja")

    def test_no_clasifica_baja_una_frase_normal(self) -> None:
        intent = autopilot_dispatcher.classify_reply_intent(
            "Re: render", "Tengo una foto de baja resolución, sirve?")
        self.assertNotEqual(intent, "baja")

    def test_un_autorespondedor_no_es_una_baja(self) -> None:
        intent = autopilot_dispatcher.classify_reply_intent(
            "Fuera de oficina", "Estoy fuera de oficina. unsubscribe")
        self.assertEqual(intent, "respuesta_automatica")


class BaseDispatcherEnSeco(BaseConBDTemporal):
    """BD temporal + cero red: SMTP, IMAP y la API quedan mockeados."""

    CFG_SMTP = {
        "SMTP_HOST": "smtp.ejemplo.com", "SMTP_PORT": "587", "SMTP_USER": "yo@ejemplo.com",
        "SMTP_PASS": "x", "SMTP_FROM": "yo@ejemplo.com", "MAX_DAILY_EMAILS": "15",
    }

    def setUp(self) -> None:
        super().setUp()
        self.cfg = dict(self.CFG_SMTP)
        self.parche_env = mock.patch.object(autopilot_dispatcher, "load_env_file",
                                            side_effect=lambda: dict(self.cfg))
        self.parche_smtp = mock.patch.object(autopilot_dispatcher, "send_smtp_email")
        self.parche_notif_d = mock.patch.object(autopilot_dispatcher, "notify_mac_desktop",
                                                return_value=True)
        self.parche_cal_d = mock.patch.object(autopilot_dispatcher, "create_calendar_event",
                                              return_value=True)
        self.parche_env.start()
        self.smtp = self.parche_smtp.start()
        self.notif = self.parche_notif_d.start()
        self.cal = self.parche_cal_d.start()
        for parche in (self.parche_cal_d, self.parche_notif_d, self.parche_smtp, self.parche_env):
            self.addCleanup(parche.stop)


class TestDobleSeguroAlEnviar(BaseDispatcherEnSeco):
    def test_no_envia_a_un_lead_que_paso_a_baja_y_cancela_el_job(self) -> None:
        for email, stage, rebotado in (("b@ejemplo.com", "baja", False),
                                       ("n@ejemplo.com", "no_interesado", False),
                                       ("r@ejemplo.com", "nuevo_lead", True)):
            with self.subTest(email=email):
                self.crear_lead(email=email, stage=stage)
                if rebotado:
                    database.mark_lead_bounced(email, "550 user unknown")
                database.enqueue_email(recipient=email, subject="Hola", body="Te escribo.")
                res = autopilot_dispatcher.dispatch_due_jobs()
                self.assertEqual(res["sent"], 0, "le envió a un lead cerrado")
                self.assertEqual(self.estados_outbox(email), ["cancelled"])
        self.assertEqual(self.smtp.call_count, 0)

    def test_al_lead_activo_si_le_envia(self) -> None:
        self.crear_lead(email="ok@ejemplo.com", stage="nuevo_lead")
        database.enqueue_email(recipient="ok@ejemplo.com", subject="Hola", body="Te escribo.")
        res = autopilot_dispatcher.dispatch_due_jobs()
        self.assertEqual(res["sent"], 1, res)
        self.assertEqual(res["cancelled_closed_lead"], 0)
        self.assertEqual(self.smtp.call_count, 1)
        self.assertEqual(self.estados_outbox("ok@ejemplo.com"), ["sent"])


class TestCancelacionDeSeguimientosAlResponder(BaseDispatcherEnSeco):
    """sync_imap_replies con un IMAP falso: toda respuesta mata los seguimientos."""

    def _correo_falso(self, remitente: str, asunto: str, cuerpo: str) -> bytes:
        return (f"From: {remitente}\r\nSubject: {asunto}\r\n"
                f"Message-ID: <{abs(hash(cuerpo))}@ejemplo.com>\r\n"
                f"Content-Type: text/plain; charset=utf-8\r\n\r\n{cuerpo}\r\n").encode("utf-8")

    def _imap_falso(self, crudo: bytes):
        imap = mock.MagicMock()
        imap.__enter__.return_value = imap
        imap.__exit__.return_value = False
        imap.search.return_value = ("OK", [b"1"])
        imap.fetch.return_value = ("OK", [(b"1 (RFC822 {0}", crudo)])
        return imap

    def _sincronizar(self, cuerpo: str, *, con_api_key: bool = False) -> dict:
        self.cfg.update({"IMAP_HOST": "imap.ejemplo.com"})
        if con_api_key:
            self.cfg["ANTHROPIC_API_KEY"] = "clave-de-prueba-no-sirve"
        crudo = self._correo_falso("lead@ejemplo.com", "Re: propuesta", cuerpo)
        with mock.patch.object(autopilot_dispatcher.imaplib, "IMAP4_SSL",
                               return_value=self._imap_falso(crudo)):
            return autopilot_dispatcher.sync_imap_replies()

    def test_una_respuesta_cancela_outbox_y_seguimientos(self) -> None:
        lead = self.crear_lead()
        database.enqueue_email(recipient=lead["email"], subject="x", body="y")
        database.schedule_followup(lead["id"], 3, "insistir")
        res = self._sincronizar("Me interesa, agendemos una llamada.")
        self.assertEqual(res["matched"], 1, res)
        self.assertEqual(self.estados_outbox(lead["email"]), ["cancelled"])
        self.assertEqual(self.estados_followups(lead["id"]), ["cancelado"])

    def test_una_baja_cancela_todo_y_no_llama_al_agente(self) -> None:
        lead = self.crear_lead()
        database.enqueue_email(recipient=lead["email"], subject="x", body="y")
        database.schedule_followup(lead["id"], 3, "insistir")
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("llamó a la API por una baja")) as api:
            res = self._sincronizar("BAJA", con_api_key=True)
        self.assertEqual(api.call_count, 0)
        self.assertEqual(res["agent_runs"], 0)
        self.assertEqual(database.get_lead_by_email(lead["email"])["stage"], "baja")
        self.assertEqual(self.estados_outbox(lead["email"]), ["cancelled"])
        self.assertEqual(self.estados_followups(lead["id"]), ["cancelado"])

    def test_una_respuesta_interesada_si_invoca_al_agente(self) -> None:
        self.crear_lead()
        with mock.patch.object(sales_agent.AgenteVentas, "correr",
                               return_value={"ok": True}) as correr:
            res = self._sincronizar("Me interesa, agendemos una llamada.", con_api_key=True)
        self.assertEqual(res["agent_runs"], 1, res)
        self.assertEqual(correr.call_count, 1)
        self.assertEqual(correr.call_args.kwargs["lead_email"], "lead@ejemplo.com")

    def test_sin_api_key_no_se_invoca_al_agente(self) -> None:
        self.crear_lead()
        with mock.patch.object(sales_agent.AgenteVentas, "correr") as correr:
            res = self._sincronizar("Me interesa, agendemos una llamada.")
        self.assertEqual(correr.call_count, 0)
        self.assertEqual(res["agent_runs"], 0)

    def test_si_el_agente_revienta_el_sync_sigue_vivo(self) -> None:
        lead = self.crear_lead()
        with mock.patch.object(sales_agent.AgenteVentas, "correr",
                               side_effect=RuntimeError("el agente explotó")):
            res = self._sincronizar("Me interesa, agendemos una llamada.", con_api_key=True)
        self.assertEqual(res["matched"], 1, res)
        self.assertNotIn("error", res)
        self.assertEqual(res["agent_runs"], 0)
        self.assertEqual(database.get_lead_by_email(lead["email"])["stage"], "interesado_cita")


class TestCicloDelAgente(BaseDispatcherEnSeco):
    def setUp(self) -> None:
        super().setUp()
        self.cfg["ANTHROPIC_API_KEY"] = "clave-de-prueba-no-sirve"
        # La ventana horaria no puede hacer fallar la batería según la hora del día.
        self.parche_ventana = mock.patch.object(autopilot_dispatcher, "_is_within_sending_window",
                                                return_value=True)
        self.parche_ventana.start()
        self.addCleanup(self.parche_ventana.stop)
        # cargar_config leería el .env real: se fuerza la cfg de prueba.
        self.parche_cfg = mock.patch.object(sales_agent, "cargar_config",
                                            side_effect=lambda: dict(self.cfg))
        self.parche_cfg.start()
        self.addCleanup(self.parche_cfg.stop)

    def _vencer_seguimiento(self, lead_id: int) -> int:
        fid = database.schedule_followup(lead_id, 1, "insistir")
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE agent_followups SET programado_para='2000-01-01 00:00:00' WHERE id=?",
                        (fid,))
        return fid

    def test_sin_api_key_sale_limpio(self) -> None:
        self.cfg.pop("ANTHROPIC_API_KEY")
        res = autopilot_dispatcher.run_sales_agent_cycle()
        self.assertFalse(res["ran"])
        self.assertEqual(res["reason"], "sin_api_key")

    def test_fuera_de_la_ventana_no_corre(self) -> None:
        with mock.patch.object(autopilot_dispatcher, "_is_within_sending_window",
                               return_value=False):
            res = autopilot_dispatcher.run_sales_agent_cycle()
        self.assertFalse(res["ran"])
        self.assertEqual(res["reason"], "outside_window")

    def test_procesa_un_seguimiento_vencido_y_lo_marca_hecho(self) -> None:
        lead = self.crear_lead(stage="contactado")
        fid = self._vencer_seguimiento(lead["id"])
        with mock.patch.object(sales_agent.AgenteVentas, "correr",
                               return_value={"ok": True}) as correr:
            res = autopilot_dispatcher.run_sales_agent_cycle()
        self.assertEqual(res["followups_corridos"], 1, res)
        self.assertEqual(correr.call_args.kwargs["lead_email"], lead["email"])
        with sqlite3.connect(self.db) as con:
            estado = con.execute("SELECT estado FROM agent_followups WHERE id=?", (fid,)).fetchone()[0]
        self.assertEqual(estado, "hecho")

    def test_un_seguimiento_de_lead_cerrado_se_cancela_sin_api(self) -> None:
        for email, stage, rebotado in (("b@ejemplo.com", "baja", False),
                                       ("n@ejemplo.com", "no_interesado", False),
                                       ("r@ejemplo.com", "contactado", True)):
            with self.subTest(email=email):
                lead = self.crear_lead(email=email, stage=stage)
                if rebotado:
                    database.mark_lead_bounced(email, "rebote")
                fid = self._vencer_seguimiento(lead["id"])
                with mock.patch.object(sales_agent, "llamar_api",
                                       side_effect=AssertionError("llamó a la API")) as api:
                    res = autopilot_dispatcher.run_sales_agent_cycle()
                self.assertEqual(api.call_count, 0)
                self.assertGreaterEqual(res["followups_cancelados"], 1, res)
                with sqlite3.connect(self.db) as con:
                    estado = con.execute("SELECT estado FROM agent_followups WHERE id=?",
                                         (fid,)).fetchone()[0]
                self.assertEqual(estado, "cancelado")

    def test_corre_los_leads_nuevos_en_frio_hasta_el_maximo(self) -> None:
        for i in range(4):
            self.crear_lead(email=f"frio{i}@ejemplo.com")
        with mock.patch.object(sales_agent.AgenteVentas, "correr",
                               return_value={"ok": True}) as correr:
            res = autopilot_dispatcher.run_sales_agent_cycle(max_leads=2)
        self.assertEqual(res["leads_en_frio"], 2, res)
        self.assertEqual(correr.call_count, 2)

    def test_no_toca_un_lead_con_correo_pendiente(self) -> None:
        self.crear_lead(email="conpendiente@ejemplo.com")
        database.enqueue_email(recipient="conpendiente@ejemplo.com", subject="x", body="y")
        with mock.patch.object(sales_agent.AgenteVentas, "correr",
                               return_value={"ok": True}) as correr:
            res = autopilot_dispatcher.run_sales_agent_cycle()
        self.assertEqual(res["leads_en_frio"], 0, res)
        self.assertEqual(correr.call_count, 0)

    def test_corta_de_inmediato_con_el_tope_de_correos_lleno(self) -> None:
        self.crear_lead()
        for _ in range(15):
            database.log_agent_action(lead_id=1, turno=1, modelo="claude-sonnet-5",
                                      herramienta="enviar_correo", resultado="encolado")
        with mock.patch.object(sales_agent.AgenteVentas, "correr") as correr:
            res = autopilot_dispatcher.run_sales_agent_cycle()
        self.assertEqual(res["cortado_por"], "tope_correos", res)
        self.assertEqual(correr.call_count, 0)

    def test_corta_de_inmediato_con_el_tope_de_usd_lleno(self) -> None:
        self.crear_lead()
        database.log_agent_action(lead_id=1, turno=1, modelo="claude-sonnet-5",
                                  herramienta="llamada_api", costo_usd=0.95)
        with mock.patch.object(sales_agent.AgenteVentas, "correr") as correr:
            res = autopilot_dispatcher.run_sales_agent_cycle()
        self.assertEqual(res["cortado_por"], "tope_usd", res)
        self.assertEqual(correr.call_count, 0)

    def test_en_dry_run_no_marca_el_seguimiento_ni_llama_a_la_api(self) -> None:
        lead = self.crear_lead(stage="contactado")
        fid = self._vencer_seguimiento(lead["id"])
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("el dry-run llamó a la API")) as api:
            res = autopilot_dispatcher.run_sales_agent_cycle(dry_run=True)
        self.assertEqual(api.call_count, 0)
        self.assertTrue(res["dry_run"])
        self.assertEqual(res["followups_corridos"], 1, res)
        with sqlite3.connect(self.db) as con:
            estado = con.execute("SELECT estado FROM agent_followups WHERE id=?", (fid,)).fetchone()[0]
        self.assertEqual(estado, "pendiente", "el dry-run marcó el seguimiento")


class TestCicloDelAgenteNoTocaLaBDReal(unittest.TestCase):
    """`--run-agent --dry-run` corrido como lo correría Raymond, contra la BD de verdad."""

    def test_cli_run_agent_dry_run_no_modifica_la_bd(self) -> None:
        antes_huella, antes_filas = huella(DB_REAL), contar_filas(DB_REAL)
        existia = DB_REAL.exists()
        proc = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "scripts" / "autopilot_dispatcher.py"),
             "--run-agent", "--dry-run"],
            capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=120,
            env=dict(os.environ, ELSOCIO_QUIET="1"),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        salida = json.loads(proc.stdout)
        self.assertIn("ran", salida)
        self.assertEqual(DB_REAL.exists(), existia, "el dry-run creó data/el_socio.db")
        self.assertEqual(huella(DB_REAL), antes_huella, "el dry-run modificó data/el_socio.db")
        self.assertEqual(contar_filas(DB_REAL), antes_filas, "el dry-run creó filas")


# ------------------------------------------- 11. el contacto en frío no se repite nunca

class TestContactoEnFrioNoSeRepite(BaseConBDTemporal):
    """Hallazgo del Paso 5: el filtro mirava solo 'hoy', así que un lead contactado ayer
    volvía a salir en frío cada mañana = spam diario a la misma dirección.
    """

    def _enviado_el(self, email: str, cuando: str) -> None:
        database.enqueue_email(recipient=email, subject="Hola", body="Te escribo.")
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE outbox SET status='sent', created_at=?, scheduled_for=? "
                        "WHERE recipient=?", (cuando, cuando, email))

    def test_un_lead_contactado_ayer_no_vuelve_a_salir_en_frio(self) -> None:
        self.crear_lead(email="ayer@ejemplo.com")
        ayer = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        self._enviado_el("ayer@ejemplo.com", ayer)
        correos = [l["email"] for l in database.list_cold_leads_for_agent(limit=20)]
        self.assertNotIn("ayer@ejemplo.com", correos)

    def test_tampoco_vuelve_a_salir_el_contactado_hace_meses(self) -> None:
        self.crear_lead(email="viejo@ejemplo.com")
        hace_meses = (datetime.now() - timedelta(days=120)).strftime("%Y-%m-%d %H:%M:%S")
        self._enviado_el("viejo@ejemplo.com", hace_meses)
        self.assertEqual(database.list_cold_leads_for_agent(limit=20), [])

    def test_el_que_nunca_recibio_nada_si_sale(self) -> None:
        self.crear_lead(email="virgen@ejemplo.com")
        correos = [l["email"] for l in database.list_cold_leads_for_agent(limit=20)]
        self.assertEqual(correos, ["virgen@ejemplo.com"])

    def test_el_filtro_no_se_confunde_con_mayusculas_ni_espacios(self) -> None:
        self.crear_lead(email="mix@ejemplo.com")
        with sqlite3.connect(self.db) as con:
            con.execute("INSERT INTO outbox (recipient, status, created_at) "
                        "VALUES (' MIX@Ejemplo.com ', 'sent', '2020-01-01 10:00:00')")
        self.assertEqual(database.list_cold_leads_for_agent(limit=20), [])

    def test_un_correo_cancelado_no_bloquea_el_contacto_en_frio(self) -> None:
        self.crear_lead(email="cancel@ejemplo.com")
        database.enqueue_email(recipient="cancel@ejemplo.com", subject="x", body="y")
        database.cancel_pending_outbox_for_recipient("cancel@ejemplo.com")
        correos = [l["email"] for l in database.list_cold_leads_for_agent(limit=20)]
        self.assertEqual(correos, ["cancel@ejemplo.com"])


class TestEtapaAutomaticaAlContactar(BaseConBDTemporal):
    def test_el_correo_en_frio_mueve_el_lead_a_contactado(self) -> None:
        lead = self.crear_lead(email="frio@ejemplo.com")
        agente = self.agente()
        agente.lead = dict(lead)
        ok, _ = agente._tool_enviar_correo(
            {"asunto": "Una idea para tu local", "cuerpo": "Hola, te escribo por tus renders."},
            es_frio=True)
        self.assertTrue(ok)
        self.assertEqual(database.get_lead_by_email("frio@ejemplo.com")["stage"], "contactado")
        self.assertEqual(agente.lead["stage"], "contactado")
        # Y por lo tanto ya no vuelve a aparecer como lead en frío.
        self.assertEqual(database.list_cold_leads_for_agent(limit=20), [])

    def test_una_respuesta_no_cambia_la_etapa_sola(self) -> None:
        lead = self.crear_lead(email="resp@ejemplo.com", stage="conversando")
        agente = self.agente()
        agente.lead = dict(lead)
        ok, _ = agente._tool_enviar_correo(
            {"asunto": "Te respondo", "cuerpo": "Claro que sí, lo vemos."}, es_frio=False)
        self.assertTrue(ok)
        self.assertEqual(database.get_lead_by_email("resp@ejemplo.com")["stage"], "conversando")

    def test_en_dry_run_la_etapa_no_se_mueve(self) -> None:
        lead = self.crear_lead(email="seco@ejemplo.com")
        agente = self.agente(dry_run=True)
        agente.lead = dict(lead)
        ok, _ = agente._tool_enviar_correo(
            {"asunto": "Idea", "cuerpo": "Hola, te escribo."}, es_frio=True)
        self.assertTrue(ok)
        self.assertEqual(database.get_lead_by_email("seco@ejemplo.com")["stage"], "nuevo_lead")


# ------------------------------------------------- 12. --dry-run del motor completo

class TestDryRunDelMotor(BaseDispatcherEnSeco):
    """`autopilot_dispatcher.py --dry-run` sin `--run-agent` solo puede mirar."""

    def _correr_main(self, *flags: str) -> dict:
        with mock.patch.object(sys, "argv", ["autopilot_dispatcher.py", *flags]), \
             mock.patch.object(autopilot_dispatcher, "ensure_daily_pipeline",
                               return_value={}) as llenar, \
             mock.patch.object(autopilot_dispatcher, "dispatch_due_jobs",
                               return_value={}) as despachar, \
             mock.patch.object(autopilot_dispatcher, "sync_landing_messages",
                               return_value={}) as landing, \
             mock.patch("builtins.print") as imprimir:
            autopilot_dispatcher.main()
        return {"llenar": llenar, "despachar": despachar, "landing": landing,
                "salida": json.loads(imprimir.call_args[0][0])}

    def test_dry_run_no_llena_la_cola_ni_despacha_ni_toca_la_landing(self) -> None:
        res = self._correr_main("--dry-run")
        self.assertEqual(res["llenar"].call_count, 0, "--dry-run llamó a ensure_daily_pipeline")
        self.assertEqual(res["despachar"].call_count, 0, "--dry-run llamó a dispatch_due_jobs")
        self.assertEqual(res["landing"].call_count, 0, "--dry-run llamó a sync_landing_messages")
        self.assertEqual(self.smtp.call_count, 0, "--dry-run abrió SMTP")
        self.assertTrue(res["salida"]["dry_run"])

    def test_el_resumen_en_seco_cuenta_lo_que_hay_sin_escribir(self) -> None:
        self.crear_lead(email="frio1@ejemplo.com")
        antes = contar_filas(self.db)
        res = self._correr_main("--dry-run")
        self.assertEqual(res["salida"]["leads_en_frio_disponibles"], 1, res["salida"])
        self.assertEqual(contar_filas(self.db), antes, "el resumen en seco escribió en la BD")
        self.assertEqual(self.filas_resultados(), [l for l in CABECERA_RESULTADOS.splitlines()
                                                   if l.startswith("| 20")])

    def test_sin_dry_run_si_corre_el_motor_de_verdad(self) -> None:
        res = self._correr_main()
        self.assertEqual(res["llenar"].call_count, 1)
        self.assertEqual(res["despachar"].call_count, 1)

    def test_el_ciclo_del_agente_en_seco_no_crea_la_bd(self) -> None:
        with mock.patch.object(database, "DB_PATH", Path(self.tmp.name) / "no-existe.db"):
            res = autopilot_dispatcher.run_sales_agent_cycle(dry_run=True)
            self.assertFalse(res["ran"])
            self.assertEqual(res["reason"], "dry_run_sin_bd")
            self.assertFalse((Path(self.tmp.name) / "no-existe.db").exists())


class TestDryRunDelMotorNoTocaNadaReal(unittest.TestCase):
    """`autopilot_dispatcher.py --dry-run` corrido como lo correría Raymond."""

    def test_cli_dry_run_no_modifica_la_bd_ni_los_resultados(self) -> None:
        antes_db, antes_filas = huella(DB_REAL), contar_filas(DB_REAL)
        antes_md = huella(RESULTADOS_REAL)
        existia = DB_REAL.exists()
        proc = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "scripts" / "autopilot_dispatcher.py"), "--dry-run"],
            capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=120,
            env=dict(os.environ, ELSOCIO_QUIET="1"),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["dry_run"])
        self.assertEqual(DB_REAL.exists(), existia, "el dry-run creó data/el_socio.db")
        self.assertEqual(huella(DB_REAL), antes_db, "el dry-run modificó data/el_socio.db")
        self.assertEqual(contar_filas(DB_REAL), antes_filas, "el dry-run creó filas")
        self.assertEqual(huella(RESULTADOS_REAL), antes_md,
                         "el dry-run escribió en RESULTADOS_MERCADO.md")


# ------------------------------------------------- 13. seguimientos y motivo

class TestSeguimientosBienManejados(TestCicloDelAgente):
    def test_si_el_agente_falla_el_seguimiento_queda_pendiente(self) -> None:
        lead = self.crear_lead(stage="contactado")
        fid = self._vencer_seguimiento(lead["id"])
        with mock.patch.object(sales_agent.AgenteVentas, "correr",
                               return_value={"ok": False, "motivo": "API: HTTP 529"}):
            res = autopilot_dispatcher.run_sales_agent_cycle()
        self.assertEqual(res["followups_corridos"], 0, res)
        self.assertEqual(res["followups_fallidos"], 1, res)
        with sqlite3.connect(self.db) as con:
            estado = con.execute("SELECT estado FROM agent_followups WHERE id=?", (fid,)).fetchone()[0]
        self.assertEqual(estado, "pendiente", "se marcó 'hecho' un seguimiento que no salió")

    def test_si_el_agente_revienta_el_seguimiento_queda_pendiente(self) -> None:
        lead = self.crear_lead(stage="contactado")
        fid = self._vencer_seguimiento(lead["id"])
        with mock.patch.object(sales_agent.AgenteVentas, "correr",
                               side_effect=RuntimeError("se cayó la red")):
            res = autopilot_dispatcher.run_sales_agent_cycle()
        self.assertEqual(res["followups_corridos"], 0, res)
        with sqlite3.connect(self.db) as con:
            estado = con.execute("SELECT estado FROM agent_followups WHERE id=?", (fid,)).fetchone()[0]
        self.assertEqual(estado, "pendiente")

    def test_el_seguimiento_llega_con_su_motivo(self) -> None:
        lead = self.crear_lead(stage="contactado")
        database.schedule_followup(lead["id"], 1, "le mandé el ejemplo de render")
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE agent_followups SET programado_para='2000-01-01 00:00:00'")
        with mock.patch.object(sales_agent.AgenteVentas, "correr",
                               return_value={"ok": True}) as correr:
            autopilot_dispatcher.run_sales_agent_cycle()
        self.assertEqual(correr.call_args.kwargs["motivo_seguimiento"],
                         "le mandé el ejemplo de render")

    def test_un_lead_en_frio_no_lleva_motivo_de_seguimiento(self) -> None:
        self.crear_lead(email="frio@ejemplo.com")
        with mock.patch.object(sales_agent.AgenteVentas, "correr",
                               return_value={"ok": True}) as correr:
            autopilot_dispatcher.run_sales_agent_cycle()
        self.assertEqual(correr.call_args.kwargs["motivo_seguimiento"], "")


class TestContextoDelSeguimiento(BaseConBDTemporal):
    """El modelo tiene que saber que un seguimiento NO es un primer contacto."""

    def _contexto(self, **kwargs) -> str:
        self.crear_lead(email="seg@ejemplo.com", stage="contactado")
        agente = self.agente()
        capturado = {}

        def espia(api_key, cuerpo):
            capturado["texto"] = cuerpo["messages"][0]["content"]
            return respuesta_falsa(stop="end_turn")

        with mock.patch.object(sales_agent, "llamar_api", side_effect=espia):
            agente.correr(lead_email="seg@ejemplo.com", **kwargs)
        return capturado.get("texto", "")

    def test_con_motivo_el_contexto_dice_que_es_un_seguimiento(self) -> None:
        texto = self._contexto(motivo_seguimiento="le mandé el ejemplo de render")
        self.assertIn("SEGUIMIENTO programado", texto)
        self.assertIn("le mandé el ejemplo de render", texto)
        self.assertNotIn("primer contacto en frío. Escríbele", texto)

    def test_sin_motivo_sigue_siendo_primer_contacto_en_frio(self) -> None:
        texto = self._contexto()
        self.assertIn("primer contacto en frío", texto)
        self.assertNotIn("SEGUIMIENTO programado", texto)

    def test_el_seguimiento_tambien_lleva_linea_de_baja(self) -> None:
        self.crear_lead(email="seg2@ejemplo.com", stage="contactado")
        agente = self.agente()
        respuestas = [
            respuesta_falsa(bloque_tool("enviar_correo",
                                        {"asunto": "Retomo lo del render",
                                         "cuerpo": "Te escribí la semana pasada, sigo disponible."})),
            respuesta_falsa(stop="end_turn"),
        ]
        with mock.patch.object(sales_agent, "llamar_api", side_effect=respuestas):
            agente.correr(lead_email="seg2@ejemplo.com", motivo_seguimiento="insistir una vez")
        with sqlite3.connect(self.db) as con:
            cuerpo = con.execute("SELECT body FROM outbox WHERE recipient='seg2@ejemplo.com'").fetchone()[0]
        self.assertIn("BAJA", cuerpo)


# ------------------------------------------------- 14. clasificación que cuida el saldo

class TestClasificacionQueCuidaElSaldo(unittest.TestCase):
    def test_una_pregunta_de_precio_es_un_interesado(self) -> None:
        for cuerpo in ("¿Cuánto cuesta un render?", "cuanto cuesta eso?", "Mándame precios",
                       "¿cuál es el precio?", "Cuéntame más", "necesito fichas técnicas",
                       "¿me puedes ayudar con unas fotos?", "¿tienen ejemplos?",
                       "quiero más información", "¿pueden hacer un render de mi local?"):
            with self.subTest(cuerpo=cuerpo):
                self.assertEqual(
                    autopilot_dispatcher.classify_reply_intent("Re: propuesta", cuerpo),
                    "interesado_cita")

    def test_el_ruido_de_bandeja_sigue_siendo_ruido(self) -> None:
        for cuerpo in ("ok recibido", "Listo, gracias.", "Adjunto la factura del mes.",
                       "Reenvío este correo."):
            with self.subTest(cuerpo=cuerpo):
                self.assertEqual(
                    autopilot_dispatcher.classify_reply_intent("Re: propuesta", cuerpo),
                    "respuesta_recibida")

    def test_el_ruido_no_esta_en_la_lista_que_gasta_saldo(self) -> None:
        self.assertEqual(autopilot_dispatcher.INTENTS_PARA_EL_AGENTE, ("interesado_cita",))
        self.assertNotIn("respuesta_recibida", autopilot_dispatcher.INTENTS_PARA_EL_AGENTE)


class TestElRuidoNoGastaSaldo(TestCancelacionDeSeguimientosAlResponder):
    def test_un_ok_recibido_no_dispara_la_api(self) -> None:
        self.crear_lead()
        with mock.patch.object(sales_agent.AgenteVentas, "correr") as correr:
            res = self._sincronizar("ok recibido", con_api_key=True)
        self.assertEqual(res["matched"], 1, res)
        self.assertEqual(res["agent_runs"], 0, "el ruido de bandeja quemó saldo")
        self.assertEqual(correr.call_count, 0)
        self.assertEqual(database.get_lead_by_email("lead@ejemplo.com")["stage"],
                         "respuesta_recibida")

    def test_una_pregunta_de_precio_si_dispara_la_api(self) -> None:
        self.crear_lead()
        with mock.patch.object(sales_agent.AgenteVentas, "correr",
                               return_value={"ok": True}) as correr:
            res = self._sincronizar("¿Cuánto cuesta un render?", con_api_key=True)
        self.assertEqual(res["agent_runs"], 1, res)
        self.assertEqual(correr.call_count, 1)

    def test_el_sync_en_seco_no_escribe_ni_avisa(self) -> None:
        lead = self.crear_lead()
        database.enqueue_email(recipient=lead["email"], subject="x", body="y")
        database.schedule_followup(lead["id"], 3, "insistir")
        antes = contar_filas(self.db)
        self.cfg.update({"IMAP_HOST": "imap.ejemplo.com"})
        crudo = self._correo_falso("lead@ejemplo.com", "Re: propuesta", "Me interesa, agendemos.")
        with mock.patch.object(autopilot_dispatcher.imaplib, "IMAP4_SSL",
                               return_value=self._imap_falso(crudo)):
            res = autopilot_dispatcher.sync_imap_replies(dry_run=True)
        self.assertEqual(res["matched"], 1, res)
        self.assertEqual(contar_filas(self.db), antes, "el sync en seco escribió en la BD")
        self.assertEqual(database.get_lead_by_email(lead["email"])["stage"], "nuevo_lead")
        self.assertEqual(self.estados_outbox(lead["email"]), ["pending"])
        self.assertEqual(self.estados_followups(lead["id"]), ["pendiente"])
        self.assertEqual(self.notif.call_count, 0, "el sync en seco notificó en el Mac")
        self.assertEqual(self.cal.call_count, 0, "el sync en seco creó un evento en Calendar")
        self.assertEqual(len(self.filas_resultados()), 1, "el sync en seco registró una fila")


# ------------------------------------------------- 15. Paso 6: RESULTADOS_MERCADO.md

class TestRegistroDeResultados(BaseConBDTemporal):
    """Todo contra el archivo TEMPORAL. El real no se toca ni una vez (lo vigila la base)."""

    def registrar(self, *args, **kwargs) -> dict:
        kwargs.setdefault("ruta", self.resultados)
        return autopilot_dispatcher.registrar_resultado_mercado(*args, **kwargs)

    def test_agrega_la_fila_valida_al_final(self) -> None:
        res = self.registrar("modelado-3d-espacios", "render del local", "correo", 4,
                             "respondió", "Una respuesta real.")
        self.assertTrue(res["escrito"], res)
        lineas = self.resultados.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lineas[-1], res["fila"])
        self.assertIn("| modelado-3d-espacios | render del local | correo | 4 | respondió |",
                      lineas[-1])

    def test_no_toca_ni_borra_las_filas_que_ya_estaban(self) -> None:
        antes = self.resultados.read_text(encoding="utf-8")
        self.registrar("nicho", "angulo", "correo", 1, "rebote", "x")
        despues = self.resultados.read_text(encoding="utf-8")
        self.assertTrue(despues.startswith(antes), "reescribió o reordenó el archivo")
        self.assertIn("fila-que-ya-estaba", despues)

    def test_sanitiza_pipes_y_saltos_de_linea(self) -> None:
        res = self.registrar("ni|cho", "angulo\ncon\nsaltos", "correo", 1, "respondió",
                             "nota | con pipe\ny salto\ttab")
        self.assertTrue(res["escrito"], res)
        fila = self.resultados.read_text(encoding="utf-8").splitlines()[-1]
        self.assertEqual(fila.count("|"), 8, f"la tabla se rompió: {fila}")
        self.assertNotIn("\n", fila)
        self.assertIn("ni/cho", fila)
        self.assertIn("nota / con pipe y salto tab", fila)

    def test_la_tabla_sigue_teniendo_7_columnas_en_toda_fila(self) -> None:
        self.registrar("n", "a", "landing", 2, "agendó", "ok")
        for fila in self.filas_resultados():
            self.assertEqual(len(fila.strip("|").split("|")), 7, fila)

    def test_rechaza_un_canal_que_no_existe(self) -> None:
        for canal in ("telegram", "", "tiktok", "correo electronico"):
            with self.subTest(canal=canal):
                res = self.registrar("n", "a", canal, 1, "respondió", "x")
                self.assertFalse(res["escrito"], res)
                self.assertIn("canal inválido", res["error"])
        self.assertEqual(len(self.filas_resultados()), 1)

    def test_rechaza_un_resultado_que_no_existe(self) -> None:
        for resultado in ("vendido", "", "quizás", "cerrado"):
            with self.subTest(resultado=resultado):
                res = self.registrar("n", "a", "correo", 1, resultado, "x")
                self.assertFalse(res["escrito"], res)
                self.assertIn("resultado inválido", res["error"])
        self.assertEqual(len(self.filas_resultados()), 1)

    def test_acepta_los_cinco_canales_y_los_cinco_resultados(self) -> None:
        for canal in autopilot_dispatcher.CANALES_VALIDOS:
            for resultado in autopilot_dispatcher.RESULTADOS_VALIDOS:
                with self.subTest(canal=canal, resultado=resultado):
                    self.assertTrue(
                        self.registrar("n", "a", canal, 1, resultado, "x", dry_run=True)["dry_run"])

    def test_normaliza_el_resultado_sin_acento(self) -> None:
        res = self.registrar("n", "a", "correo", 1, "respondio", "x")
        self.assertIn("| respondió |", res["fila"])

    def test_rechaza_una_cantidad_que_no_es_un_conteo_real(self) -> None:
        for cantidad in (0, -3, "muchos", None):
            with self.subTest(cantidad=cantidad):
                res = self.registrar("n", "a", "correo", cantidad, "respondió", "x")
                self.assertFalse(res["escrito"], res)
        self.assertEqual(len(self.filas_resultados()), 1)

    def test_en_dry_run_no_escribe_en_disco(self) -> None:
        antes = self.resultados.read_text(encoding="utf-8")
        res = self.registrar("n", "a", "correo", 9, "agendó", "x", dry_run=True)
        self.assertFalse(res["escrito"])
        self.assertTrue(res["dry_run"])
        self.assertIn("| 9 | agendó |", res["fila"])
        self.assertEqual(self.resultados.read_text(encoding="utf-8"), antes)

    def test_si_el_archivo_no_existe_no_lo_inventa(self) -> None:
        inexistente = Path(self.tmp.name) / "no-esta.md"
        res = autopilot_dispatcher.registrar_resultado_mercado(
            "n", "a", "correo", 1, "respondió", "x", ruta=inexistente)
        self.assertFalse(res["escrito"])
        self.assertFalse(inexistente.exists())


class TestSilenciosReales(BaseConBDTemporal):
    """El silencio se registra con plazo cumplido y conteo real, nunca el día del envío."""

    def _enviar(self, email: str, dias_atras: int, nicho: str = "modelado-3d-espacios") -> None:
        cuando = (datetime.now() - timedelta(days=dias_atras)).strftime("%Y-%m-%d %H:%M:%S")
        database.enqueue_email(recipient=email, subject="x", body="y", nicho=nicho)
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE outbox SET status='sent', created_at=? WHERE recipient=?",
                        (cuando, email))

    def registrar(self, **kwargs) -> dict:
        kwargs.setdefault("ruta", self.resultados)
        return autopilot_dispatcher.registrar_silencios_vencidos(**kwargs)

    def test_una_tanda_de_hoy_no_se_registra_como_silencio(self) -> None:
        self._enviar("hoy@ejemplo.com", 0)
        self.assertEqual(self.registrar()["registradas"], 0)
        self.assertEqual(len(self.filas_resultados()), 1)

    def test_una_tanda_vencida_sin_respuesta_se_registra_con_el_conteo_real(self) -> None:
        for i in range(3):
            self._enviar(f"viejo{i}@ejemplo.com", 10)
        res = self.registrar()
        self.assertEqual(res["registradas"], 1, res)
        fila = self.filas_resultados()[-1]
        self.assertIn("| modelado-3d-espacios |", fila)
        self.assertIn("| correo | 3 | silencio |", fila)

    def test_no_cuenta_a_quien_si_respondio(self) -> None:
        for i in range(3):
            self._enviar(f"v{i}@ejemplo.com", 10)
        database.record_processed_reply("<m1@x>", "v1@ejemplo.com", "interesado_cita", "me interesa")
        self.registrar()
        self.assertIn("| correo | 2 | silencio |", self.filas_resultados()[-1])

    def test_el_mismo_evento_no_se_registra_dos_veces(self) -> None:
        self._enviar("v@ejemplo.com", 10)
        self.assertEqual(self.registrar()["registradas"], 1)
        self.assertEqual(self.registrar()["registradas"], 0, "duplicó la tanda")
        self.assertEqual(self.registrar()["registradas"], 0)
        self.assertEqual(len(self.filas_resultados()), 2)

    def test_en_dry_run_no_escribe_nada(self) -> None:
        self._enviar("v@ejemplo.com", 10)
        antes = self.resultados.read_text(encoding="utf-8")
        res = self.registrar(dry_run=True)
        self.assertEqual(res["registradas"], 1, res)
        self.assertEqual(self.resultados.read_text(encoding="utf-8"), antes)

    def test_sin_bd_no_inventa_nada(self) -> None:
        with mock.patch.object(database, "DB_PATH", Path(self.tmp.name) / "no-hay.db"):
            res = self.registrar()
        self.assertEqual(res["registradas"], 0)
        self.assertEqual(res["razon"], "sin_bd")


class TestRegistroDeEventosRealesDelMotor(BaseDispatcherEnSeco):
    def test_una_respuesta_interesada_queda_registrada(self) -> None:
        self.crear_lead()
        self.cfg.update({"IMAP_HOST": "imap.ejemplo.com"})
        crudo = (b"From: lead@ejemplo.com\r\nSubject: Re: propuesta\r\n"
                 b"Message-ID: <uno@ejemplo.com>\r\nContent-Type: text/plain\r\n\r\n"
                 b"Me interesa, agendemos una llamada.\r\n")
        imap = mock.MagicMock()
        imap.__enter__.return_value = imap
        imap.__exit__.return_value = False
        imap.search.return_value = ("OK", [b"1"])
        imap.fetch.return_value = ("OK", [(b"1 (RFC822 {0}", crudo)])
        with mock.patch.object(autopilot_dispatcher.imaplib, "IMAP4_SSL", return_value=imap):
            autopilot_dispatcher.sync_imap_replies()
        fila = self.filas_resultados()[-1]
        self.assertIn("| correo | 1 | respondió |", fila)
        self.assertIn("lead@ejemplo.com", fila)

    def test_un_rebote_permanente_marca_el_lead_y_queda_registrado(self) -> None:
        self.crear_lead(email="mala@ejemplo.com")
        database.enqueue_email(recipient="mala@ejemplo.com", subject="x", body="y",
                               nicho="fichas-tecnicas-ropa")
        self.smtp.side_effect = autopilot_dispatcher.smtplib.SMTPRecipientsRefused(
            {"mala@ejemplo.com": (550, b"User unknown")})
        res = autopilot_dispatcher.dispatch_due_jobs()
        self.assertEqual(res["bounced"], 1, res)
        self.assertEqual(int(database.get_lead_by_email("mala@ejemplo.com")["bounced"]), 1)
        self.assertIn("| correo | 1 | rebote |", self.filas_resultados()[-1])

    def test_un_fallo_temporal_no_es_un_rebote(self) -> None:
        self.crear_lead(email="ok@ejemplo.com")
        database.enqueue_email(recipient="ok@ejemplo.com", subject="x", body="y")
        self.smtp.side_effect = TimeoutError("se cayó la red")
        res = autopilot_dispatcher.dispatch_due_jobs()
        self.assertEqual(res["failed"], 1, res)
        self.assertEqual(res["bounced"], 0, "quemó un lead por un error temporal")
        self.assertEqual(int(database.get_lead_by_email("ok@ejemplo.com")["bounced"]), 0)
        self.assertEqual(len(self.filas_resultados()), 1)


class TestHumanizacionYAnalisisProspecto(BaseConBDTemporal):
    def test_correo_fluido_sin_tabla_520_sin_doble_firma_ni_doble_baja(self) -> None:
        crudo = (
            "Hola, estuve viendo Nuva Studio.\r\n\r\n\r\n\r\n"
            "Trabajamos renders de espacios antes de obra para estudios en Bogotá.\r\n\r\n"
            "Si quieren les muestro dos ejemplos.\r\n\r\n"
            "Si no quieren recibir más correos, solo respondan \"baja\".\r\n\r\n"
            "Saludos,\r\nEl Socio\r\n\r\n"
            "Si no quieres recibir más correos míos, respóndeme con la palabra BAJA y no te vuelvo a escribir."
        )
        texto, html_doc = autopilot_dispatcher.build_email_parts(CFG_FALSA, crudo, include_signature=True)
        self.assertNotIn("width=\"520\"", html_doc)
        self.assertNotIn("<table", html_doc.lower())
        self.assertNotIn("Verdana", html_doc)
        self.assertIn("viewport", html_doc)
        self.assertIn("<p style=", html_doc)
        self.assertNotIn("\n\n\n", texto)
        self.assertNotIn("Saludos,", texto)
        # Solo una línea de baja en todo el correo (ni duplicada ni repetida en plural + singular).
        self.assertEqual(len(re.findall(r"\bbaja\b", texto.lower())), 1, texto)
        self.assertEqual(len(re.findall(r"\bbaja\b", html_doc.lower())), 1, html_doc)
        self.assertIn("Raymond Vonblon", html_doc)

    def test_guarda_anti_ia_bloquea_cliches_vinetas_emojis_y_asunto_repetido(self) -> None:
        agente = self.agente()
        agente.lead = self.crear_lead(email="contacto@nuva.co")
        casos_malos = [
            ("duda rápida", "Hola, equipo de Nuva. Les escribo porque algo que veo mucho en estudios."),
            ("pregunta", "Una pregunta directa: ¿te gustaría una solución integral para tu negocio?"),
            ("idea", "Hola, te ayudo con:\n- Renders\n- Planos\n- Acústica"),
            ("novedad", "Hola, mira esta idea 🚀 para tu marca!!"),
            ("entusiasta", "Buen día, señores Nuva, les quiero mostrar esto!"),
            ("formal", "Buen día, señores Nuva. Quedo a su entera disposición. Saludos cordiales."),
            ("largo", "Hola " + " ".join(["palabra"] * 135)),
        ]
        for asunto, cuerpo in casos_malos:
            with self.subTest(asunto=asunto):
                ok, aviso = agente.ejecutar_herramienta(
                    "enviar_correo", {"asunto": asunto, "cuerpo": cuerpo}, es_frio=True,
                )
                self.assertFalse(ok, aviso)
                self.assertIn("calidad humana", aviso)

        # Un correo humano limpio sí pasa y se normaliza sin duplicar firma ni baja.
        ok, _ = agente.ejecutar_herramienta(
            "enviar_correo",
            {
                "asunto": "duda sobre Nuva Studio",
                "cuerpo": (
                    "Hola, vi los proyectos de mobiliario a medida de Nuva en Bogotá.\n\n"
                    "Hacemos renders rápidos antes de obra para que el cliente apruebe sin vueltas. "
                    "Si les sirve, les muestro dos ejemplos nuestros.\n\nSaludos,\nEl Socio"
                ),
            },
            es_frio=True,
        )
        self.assertTrue(ok)
        with sqlite3.connect(self.db) as con:
            guardado = con.execute("SELECT body FROM outbox ORDER BY id DESC LIMIT 1").fetchone()[0]
        self.assertNotIn("Saludos,", guardado)
        self.assertEqual(len(re.findall(r"\bbaja\b", guardado.lower())), 1, guardado)

        # Segundo lead el mismo día NO puede repetir exactamente el mismo asunto largo.
        agente.lead = self.crear_lead(email="hola@otroestudio.co")
        ok_rep, aviso_rep = agente.ejecutar_herramienta(
            "enviar_correo",
            {"asunto": "duda sobre Nuva Studio", "cuerpo": "Hola, vi sus proyectos en Medellín."},
            es_frio=True,
        )
        self.assertFalse(ok_rep)
        self.assertIn("asunto_repetido_hoy", aviso_rep)

    def test_prospect_hunter_extrae_marca_real_dossier_y_filtra_ruido(self) -> None:
        import prospect_hunter  # noqa: PLC0415

        html_tienda = """
        <html lang="es"><head>
          <title>Tienda de Cosmética Natural en Medellín | Makeno Lab</title>
          <meta property="og:site_name" content="Makeno Lab" />
          <meta name="description" content="Sérums faciales artesanales hechos en Medellín. Envío desde $45.000 COP." />
        </head><body>
          <h1>Cuidado facial botánico hecho en Medellín</h1>
          <h2>Sérums y aceites puros</h2>
          <script src="https://cdn.shopify.com/s/files/theme.js"></script>
          <a href="https://instagram.com/makenolab">IG</a>
          <a href="https://wa.me/573001112233">WhatsApp</a>
          <p>Creamos fórmulas naturales para piel sensible en Colombia.</p>
        </body></html>
        """
        perfil = prospect_hunter.analizar_sitio_web(
            html_tienda, "https://makenolab.co/", nicho="ecommerce-catalogo-visual",
        )
        self.assertEqual(perfil["marca"], "Makeno Lab")
        self.assertEqual(perfil["ciudad"], "Medellín")
        self.assertEqual(perfil["plataforma"], "Shopify")
        self.assertEqual(perfil["instagram"], "@makenolab")
        self.assertEqual(perfil["whatsapp"], "+57 300 111 2233")
        self.assertTrue(perfil["encaja"])
        self.assertNotIn("45.000", perfil["dossier"])

        # Títulos SEO sin og:site_name deben caer a la marca real, no al título largo.
        self.assertEqual(
            prospect_hunter._clean_business_name("Diseño de interiores y mobiliario a medida en Bogotá | Nuva Studio", "nuvastudio.co"),
            "Nuva Studio",
        )
        self.assertEqual(
            prospect_hunter._clean_business_name("Remodelación y diseño de interiores en Bogotá", "lalupastudio.com"),
            "Lalupastudio",
        )

        # Filtra Claro, notificaciones* y gmails basura.
        cands = prospect_hunter._clean_email_candidates(
            "notificacionesclaro@claro.com.co xf6501985@gmail.com hola@nuvastudio.co",
            "nuvastudio.co",
        )
        self.assertEqual(cands, ["hola@nuvastudio.co"])

        # Filtra clínica médica pura en nicho e-commerce.
        html_clinica = """
        <html lang="es"><head><title>Dermatología Estética y Salud Capilar en Cali</title></head>
        <body><h1>Clínica dermatológica y medicina estética</h1><p>Agenda tu consulta médica en Cali.</p></body></html>
        """
        perfil_clinica = prospect_hunter.analizar_sitio_web(
            html_clinica, "https://clinicaejemplo.co/", nicho="ecommerce-catalogo-visual",
        )
        self.assertFalse(perfil_clinica["encaja"])

    def test_agente_inyecta_dossier_y_nombre_persona_en_contexto(self) -> None:
        database.upsert_lead(
            name="Santiago", company="Ecore Studio", email="santiago.salazar@ejemplo.com",
            nicho="automatizacion-agencias-estudios", stage="nuevo_lead",
            website="https://ecore.co/",
            dossier="Web: https://ecore.co/\nMarca real: Ecore Studio\nCiudad detectada: Medellín\nDescripción en su web: Agencia de pauta y contenido.",
        )
        capturado: dict[str, object] = {}

        def _fake_api(_key, cuerpo):
            capturado["cuerpo"] = cuerpo
            return respuesta_falsa({"type": "text", "text": "Listo"})

        with mock.patch.object(sales_agent, "llamar_api", side_effect=_fake_api):
            self.agente().correr(lead_email="santiago.salazar@ejemplo.com")

        prompt_usr = capturado["cuerpo"]["messages"][0]["content"]
        self.assertIn("Persona detectada: Santiago", prompt_usr)
        self.assertIn("Dossier real extraído de su sitio web", prompt_usr)
        self.assertIn("Agencia de pauta y contenido", prompt_usr)
        self.assertIn("Modelo de correo asignado", prompt_usr)
        self.assertEqual(capturado["cuerpo"]["output_config"]["effort"], "medium")

    def test_modelos_de_correo_rotan_y_aprenden_del_mas_efectivo(self) -> None:
        # 1) Fase de exploración: sin envíos, debe rotar por los 4 modelos sobrios.
        vistos = []
        for idx in range(4):
            elegido = sales_agent.elegir_modelo_correo("modelado-3d-espacios")
            self.assertEqual(elegido["modo"], "exploracion")
            vistos.append(elegido["id"])
            database.enqueue_email(
                recipient=f"exp{idx}@ejemplo.com", subject=f"asunto {idx}",
                body="Hola", nicho="modelado-3d-espacios", estilo=str(elegido["id"]),
            )
        self.assertEqual(set(vistos), {m["id"] for m in sales_agent.MODELOS_CORREO})

        # 2) Completa 4 envíos por cada modelo (total 16) con resultados reales distintos:
        #    `ultra_breve` trae 3 interesados, `caso_real` recibe 3 bajas, los otros 2 silencio.
        for modelo_id in [m["id"] for m in sales_agent.MODELOS_CORREO]:
            for n in range(1, sales_agent.MIN_ENVIOS_EXPLORACION):
                em = f"{modelo_id}_{n}@ejemplo.com"
                database.upsert_lead(name="L", company="C", email=em, nicho="modelado-3d-espacios", stage="contactado")
                database.enqueue_email(
                    recipient=em, subject=f"idea {modelo_id} {n}", body="Hola",
                    nicho="modelado-3d-espacios", estilo=modelo_id,
                )
                if modelo_id == "ultra_breve":
                    database.record_processed_reply(f"m-{em}", em, "interesado_cita", "Me interesa")
                elif modelo_id == "caso_real":
                    database.record_processed_reply(f"m-{em}", em, "baja", "Baja por favor")

        # Con total=16 (16 % 4 == 0), debe elegir al ganador real (`ultra_breve`).
        ganador = sales_agent.elegir_modelo_correo("modelado-3d-espacios")
        self.assertEqual(ganador["id"], "ultra_breve")
        self.assertEqual(ganador["modo"], "ganador")

        # Al llegar a total=19 (19 % 4 == 3), dedica 1 de cada 4 envíos a explorar un retador SANO
        # (nunca `caso_real` que tuvo 3 bajas).
        for k in range(3):
            database.enqueue_email(
                recipient=f"extra{k}@ejemplo.com", subject=f"extra {k}", body="Hola",
                nicho="modelado-3d-espacios", estilo="ultra_breve",
            )
        exploracion_activa = sales_agent.elegir_modelo_correo("modelado-3d-espacios")
        self.assertEqual(exploracion_activa["modo"], "aprendizaje_exploracion")
        self.assertIn(exploracion_activa["id"], ("muestra_directa", "observacion_puntual"))
        self.assertNotEqual(exploracion_activa["id"], "caso_real")

    def test_agente_guarda_estilo_y_imap_lo_atribuye(self) -> None:
        self.crear_lead(email="cliente@ejemplo.com")
        falsa = respuesta_falsa(
            bloque_tool(
                "enviar_correo",
                {"asunto": "duda sobre su tienda", "cuerpo": "Hola, vi su catálogo en línea y podemos ayudarles."},
            ),
            stop="tool_use",
        )
        fin = respuesta_falsa({"type": "text", "text": "Listo"})
        with mock.patch.object(sales_agent, "llamar_api", side_effect=[falsa, fin]):
            self.agente().correr(lead_email="cliente@ejemplo.com")

        estilo_guardado = database.get_last_sent_style_for_recipient("cliente@ejemplo.com")
        self.assertIn(estilo_guardado, sales_agent.MODELOS_POR_ID)

    def test_form_submitted_tokens_y_autorrespuestas_no_son_leads_ni_ventas(self) -> None:
        casos_auto = [
            ("Form Submitted", "Thank you! Your form was submitted. Contact us on WhatsApp for more info.", {}, "contacto@marca.co"),
            ("New Form Submission", "Hemos recibido tu solicitud, pronto te contactamos por teléfono.", {}, "info@marca.co"),
            ("Your access token", "Here is your verification token: 998877. Do not share.", {}, "hola@servicio.com"),
            ("Código de verificación", "Tu código de verificación para iniciar sesión es 445566.", {}, "soporte@app.com"),
            ("Confirmación", "Gracias por escribirnos, un asesor se comunicará contigo muy pronto.", {}, "ventas@marca.co"),
            ("Re: duda", "Hola, este es un mensaje automático, no responda a este correo.", {}, "hola@marca.co"),
            ("Re: fotos", "Recibido con gusto, pronto hablamos.", {"X-Autoreply": "yes"}, "hola@marca.co"),
            ("Re: catálogo", "Gracias, cuéntame más.", {}, "noreply@marca.co"),
        ]
        for asunto, cuerpo, hdrs, remitente in casos_auto:
            with self.subTest(asunto=asunto, remitente=remitente):
                self.assertEqual(
                    autopilot_dispatcher.classify_reply_intent(asunto, cuerpo, headers=hdrs, sender_email=remitente),
                    "respuesta_automatica",
                )

        # Un lead real pidiendo ayuda con un formulario web SÍ sigue siendo lead caliente.
        intent_real = autopilot_dispatcher.classify_reply_intent(
            "Re: duda sobre su tienda",
            "Hola, sí me interesa. Necesito automatizar un formulario de pedidos en mi tienda.",
            sender_email="laura@tiendareal.co",
        )
        self.assertEqual(intent_real, "interesado_cita")

        # En el agente de ventas, una autorrespuesta de Form Submitted / token se ignora con 0 llamadas a la API.
        self.crear_lead(email="bot@ejemplo.com")
        with mock.patch.object(sales_agent, "llamar_api",
                               side_effect=AssertionError("llamó a la API por una autorrespuesta")) as api:
            res = self.agente().correr(
                lead_email="bot@ejemplo.com",
                mensaje_lead="Form Submitted: thanks for reaching out, we received your message.",
            )
        self.assertTrue(res["ok"])
        self.assertEqual(res["motivo"], "autorrespuesta_ignorada")
        self.assertEqual(api.call_count, 0)


class TestSoloLePidoPersonasReales(unittest.TestCase):
    """El error que nos costó los primeros 26 correos: 18 fueron a buzones de empresa
    (info@, ventas@, hola@) y respondieron 0. Un buzón lo lee una recepcionista o nadie."""

    def test_buzon_de_empresa_y_marca_no_pasan_como_persona(self) -> None:
        import prospect_hunter  # noqa: PLC0415

        for correo in (
            "info@empresa.com", "ventas@kiel.com.co", "hola@agencia.com",
            "cafealtoperfil@gmail.com", "acuattro@gmail.com", "taro@tatoestudio.com",
            "ccialviva@ccviva.com", "integraespacioscali@gmail.com",
            "weare.cuero@gmail.com", "papeleria.pdepapel@gmail.com",
            "lmvjewelry@joyas.com", "creaciones.scsas@gmail.com",
        ):
            local, dom = correo.split("@", 1)
            with self.subTest(correo=correo):
                self.assertFalse(
                    prospect_hunter._parece_correo_de_persona(local, dom),
                    f"{correo} pasó como persona y es un buzón o la marca",
                )

    def test_personas_reales_si_pasan_y_se_saludan_por_su_nombre(self) -> None:
        import prospect_hunter  # noqa: PLC0415

        esperado = {
            "santiago.salazar@estudio.com": "Santiago",
            "mariana@tienda.com": "Mariana",
            "yesidcan@gmail.com": "Yesid",
            # El bug del strip: "camilacarmona27" quedaba con un espacio al final,
            # fallaba .isalpha() y una persona real se iba a la basura.
            "camilacarmona27@gmail.com": "Camila",
            "alejandra.r@empresa.com.co": "Alejandra",
            "etc.erikatarazona@gmail.com": "Erika",
        }
        for correo, nombre in esperado.items():
            local, dom = correo.split("@", 1)
            with self.subTest(correo=correo):
                self.assertTrue(prospect_hunter._parece_correo_de_persona(local, dom))
                self.assertEqual(prospect_hunter.nombre_de_pila_desde_email(correo), nombre)

    def test_si_el_nombre_es_dudoso_saluda_a_la_empresa(self) -> None:
        import prospect_hunter  # noqa: PLC0415

        # "Hola Fpedraza" o saludar Luisa a un Luis quema el correo en la primera línea.
        for correo in ("fpedraza.acc@gmail.com", "luisalfesp@gmail.com", "j.perez@x.com"):
            with self.subTest(correo=correo):
                self.assertEqual(prospect_hunter.nombre_de_pila_desde_email(correo), "")

    def test_un_diminutivo_no_se_recorta_a_otra_persona(self) -> None:
        import prospect_hunter  # noqa: PLC0415

        # 2026-11-30: a juanita.villa@sensorial.com.co le llegó "Hola Juan" y contestó
        # que no. Recortar el diminutivo cambia de persona (y de género): mejor empresa.
        for correo in (
            "juanita.villa@sensorial.com.co", "juanita@x.com", "juana.perez@x.com",
            "marianita.lopez@x.com", "danielita.ruiz@x.com", "carmencita@x.com",
        ):
            with self.subTest(correo=correo):
                self.assertEqual(prospect_hunter.nombre_de_pila_desde_email(correo), "")

        # Y los nombres completos siguen saludándose por su nombre.
        for correo, espera in (
            ("juan.perez@x.com", "Juan"), ("mariana@x.com", "Mariana"),
            ("maria.lopez@x.com", "Maria"), ("yesidcan@gmail.com", "Yesid"),
        ):
            with self.subTest(correo=correo):
                self.assertEqual(prospect_hunter.nombre_de_pila_desde_email(correo), espera)

    def test_escapes_json_no_ensucian_el_correo(self) -> None:
        import prospect_hunter  # noqa: PLC0415

        # Sin limpiar \u003e el correo salía como "u003einfo@megapredios.com.co".
        cands = prospect_hunter._clean_email_candidates(
            "escribenos \\u003einfo@megapredios.com.co\\u003c", "megapredios.com.co",
        )
        self.assertNotIn("u003einfo@megapredios.com.co", cands)


class TestColchonDeLaCola(BaseConBDTemporal):
    """El reponedor solo cubría el día: la cola amanecía en cero y el buscador tarda
    ~30 min en traer gente real, así que el motor se quedaba sin a quién escribirle."""

    def test_busca_hasta_llenar_el_colchon_no_solo_el_dia(self) -> None:
        database.update_settings({"autopilot_buffer_leads": "45"})
        llamadas: list[int] = []

        def falso_descubrir(needed: int, **_kw: object) -> list[dict[str, str]]:
            llamadas.append(needed)
            return []

        import prospect_hunter  # noqa: PLC0415

        # Las fuentes de respaldo salen a internet: en pruebas se tapan todas, o la
        # suite se vuelve lenta y frágil (pasó de 15 segundos a 8 minutos).
        with mock.patch.object(prospect_hunter, "discover_new_prospects", falso_descubrir), \
             mock.patch.object(prospect_hunter, "rescatar_personas_de_descartados",
                               return_value={"guardados": 0}), \
             mock.patch.object(prospect_hunter, "descubrir_por_openstreetmap",
                               return_value={"guardados": 0}), \
             mock.patch.object(autopilot_dispatcher, "get_daily_limit", return_value=15):
            res = autopilot_dispatcher.ensure_daily_pipeline(force=True)

        self.assertTrue(llamadas, "no buscó prospectos")
        self.assertGreaterEqual(llamadas[0], 45, "siguió buscando solo para el día")
        self.assertEqual(res["colchon_objetivo"], 45)


class TestSegmentacionYRotacionNichos(BaseConBDTemporal):
    """Bloqueo de bancos/medios/hospitales/competidores de IA sin gastar API y rotación por nicho."""

    def test_descarta_empresas_ajenas_y_deja_pasar_pymes_reales(self) -> None:
        import prospect_hunter  # noqa: PLC0415

        malos = [
            ("BBVA", "https://www.bbva.com/", "Banca empresas", "herramientas-internas-pymes"),
            ("DAVIbank", "https://www.davibank.com/", "Tu banco ideal", "fichas-tecnicas-ropa"),
            ("Datacrédito", "https://www.datacredito.com.co/", "Central de riesgo", "cocinas-closets-render"),
            ("El Comercio", "https://www.elcomercio.com/", "Noticias de Ecuador", "autores-kdp-amazon"),
            ("Asísomos", "https://asisomos.co/", "Agencia de IA y automatización de ventas", "automatizacion-agencias-estudios"),
            ("AyG Contadores", "https://aygcontadores.com.co/", "Contadores públicos", "automatizacion-agencias-estudios"),
            ("Petplus", "https://petplusclinica.com/", "Manejamos 18 sedes y urgencias 24 horas", "agente-whatsapp-citas"),
            ("Bienestar IPS", "https://bienestarips.com/", "Somos una IPS nacional", "agente-whatsapp-citas"),
            ("Mayorca", "https://mayorca.com.co/", "Centro Comercial en Medellín", "fichas-tecnicas-ropa"),
            ("La Lonja", "https://lonja.org.co/", "Somos el gremio inmobiliario", "home-staging-inmobiliario"),
        ]
        for empresa, web, dossier, nicho in malos:
            ok, motivo = prospect_hunter.evaluar_encaje_lead(empresa, web, dossier, nicho)
            self.assertFalse(ok, f"Debió rechazar {empresa} ({nicho})")
            self.assertTrue(motivo)

        buenos = [
            ("Carpintería Los Laureles", "https://carpinterialoslaureles.com/", "Cocinas integrales y closets en Medellín", "cocinas-closets-render"),
            ("Nova Inmobiliaria", "https://novainmobiliaria.co/", "Inmobiliaria boutique en Bogotá", "home-staging-inmobiliario"),
            ("Clínica Dra Luz Marina", "https://draluzmarinadiaz.com/", "Dermatología y estética privada", "agente-whatsapp-citas"),
            ("Gari Sushi", "https://garisushi.com/", "Restaurante japonés en Medellín", "contenido-restaurantes-bares"),
            ("AyG Contadores", "https://aygcontadores.com.co/", "Contadores públicos y revisoría fiscal", "herramientas-internas-pymes"),
            ("Centro Comercial La Central", "https://lacentral.com.co/", "Centro comercial en Medellín", "video-reels-marcas"),
        ]
        for empresa, web, dossier, nicho in buenos:
            ok, motivo = prospect_hunter.evaluar_encaje_lead(empresa, web, dossier, nicho)
            self.assertTrue(ok, f"No debió rechazar {empresa}: {motivo}")

    def test_agente_descarta_fuera_de_nicho_con_cero_llamadas_api(self) -> None:
        lid = database.upsert_lead(
            name="Contacto", company="DAVIbank", email="hola@davibank.com",
            nicho="fichas-tecnicas-ropa", stage="nuevo_lead",
        )
        database.update_lead_enrichment(lid, website="https://www.davibank.com/", dossier="Tu banco ideal en Bogotá")
        with mock.patch.object(sales_agent, "llamar_api", side_effect=AssertionError("NO debe llamar API")):
            res = self.agente().correr(lead_email="hola@davibank.com", nicho="fichas-tecnicas-ropa")
        self.assertFalse(res["ok"])
        self.assertEqual(res["costo_usd"], 0.0)
        self.assertIn("fuera_de_nicho:", res["motivo"])
        self.assertEqual(database.get_lead_by_email("hola@davibank.com")["stage"], "no_interesado")

    def test_rotacion_de_nichos_prioriza_los_menos_enviados(self) -> None:
        # Simula 10 envíos previos en agencias y 0 en cocinas e inmobiliario.
        for i in range(10):
            database.enqueue_email(
                recipient=f"viejo{i}@ag.com", subject="s", body="b", nicho="automatizacion-agencias-estudios",
            )
        database.upsert_lead(name="A1", company="Ag1", email="a1@ag.com", nicho="automatizacion-agencias-estudios", stage="nuevo_lead", mercado="USA")
        database.upsert_lead(name="A2", company="Ag2", email="a2@ag.com", nicho="automatizacion-agencias-estudios", stage="nuevo_lead", mercado="USA")
        database.upsert_lead(name="C1", company="Coc1", email="c1@coc.com", nicho="cocinas-closets-render", stage="nuevo_lead", mercado="USA")
        database.upsert_lead(name="H1", company="Hom1", email="h1@hom.com", nicho="home-staging-inmobiliario", stage="nuevo_lead", mercado="USA")

        elegidos = database.list_cold_leads_for_agent(limit=3)
        nichos = [l["nicho"] for l in elegidos]
        self.assertEqual(set(nichos[:2]), {"cocinas-closets-render", "home-staging-inmobiliario"})
        self.assertEqual(nichos[2], "automatizacion-agencias-estudios")

    def test_rotacion_50_50_espana_y_usa_y_pausa_colombia(self) -> None:
        for i in range(4):
            database.upsert_lead(
                name=f"CO{i}", company=f"EmpCO{i}", email=f"co{i}@emp.co",
                nicho="cocinas-closets-render", stage="nuevo_lead", mercado="CO",
            )
            database.upsert_lead(
                name=f"ES{i}", company=f"EmpES{i}", email=f"es{i}@empes.es",
                nicho="cocinas-closets-render", stage="nuevo_lead", mercado="ES",
            )
            database.upsert_lead(
                name=f"US{i}", company=f"EmpUS{i}", email=f"us{i}@empusa.com",
                nicho="autores-kdp-amazon", stage="nuevo_lead", mercado="USA",
            )
        elegidos = database.list_cold_leads_for_agent(limit=6)
        mercados = [l["mercado"] for l in elegidos]
        self.assertEqual(mercados.count("ES"), 3)
        self.assertEqual(mercados.count("USA"), 3)
        self.assertEqual(mercados.count("CO"), 0)

    def test_el_tope_diario_cuenta_la_hora_REAL_de_salida_no_la_de_encolado(self) -> None:
        """Medido en `outbox`: 14-25 correos por día con el tope en 10. `count_sent_emails_today`
        contaba por `scheduled_for` —cuándo se ENCOLÓ— y `update_outbox_job` no guardaba en
        ninguna parte cuándo salió. El tope se rompía por los dos lados: un correo encolado ayer
        y enviado hoy no gastaba cupo de hoy (así se acumula atraso y sale de golpe, que es como
        se multa una cuenta de Gmail)."""
        import autopilot_dispatcher, database
        with database._conn() as conn:
            # Encolado AYER, todavía pendiente.
            conn.execute(
                "INSERT INTO outbox (recipient, subject, body, channel, nicho, scheduled_for, "
                "status, created_at) VALUES (?,?,?,?,?,?,?,?)",
                ("viejo@ejemplo.com", "s", "b", "email", "general",
                 "2026-11-20 09:00:00", "pending", "2026-11-20 09:00:00"))
            job_id = int(conn.execute(
                "SELECT id FROM outbox WHERE recipient='viejo@ejemplo.com'").fetchone()["id"])

        self.assertEqual(database.count_sent_emails_today(), 0)
        database.update_outbox_job(job_id, "sent")
        # Se envió HOY, aunque se encolara hace dos semanas: tiene que gastar cupo de HOY.
        self.assertEqual(database.count_sent_emails_today(), 1,
                         "un correo encolado ayer y enviado hoy ocupa el tope de hoy")
        with database._conn() as conn:
            sellada = conn.execute("SELECT sent_at, scheduled_for FROM outbox WHERE id=?",
                                   (job_id,)).fetchone()
        self.assertTrue(sellada["sent_at"], "la hora de salida tiene que quedar sellada")
        self.assertTrue(sellada["scheduled_for"].startswith("2026-11-20"),
                        "y la de encolado no se toca: son dos cosas distintas")

        # Un fallo no sella hora de salida: no salió nada.
        with database._conn() as conn:
            conn.execute(
                "INSERT INTO outbox (recipient, subject, body, channel, nicho, scheduled_for, "
                "status, created_at) VALUES (?,?,?,?,?,?,?,?)",
                ("falla@ejemplo.com", "s", "b", "email", "general",
                 "2026-11-20 09:00:00", "pending", "2026-11-20 09:00:00"))
            otro = int(conn.execute(
                "SELECT id FROM outbox WHERE recipient='falla@ejemplo.com'").fetchone()["id"])
        database.update_outbox_job(otro, "failed", "550 rechazado")
        self.assertEqual(database.count_sent_emails_today(), 1)

    def test_el_respaldo_no_envia_si_la_mac_esta_viva(self) -> None:
        """El tope diario no sirve de nada con dos remitentes: desde el 1-2 dic el S5 corría el
        pipeline en paralelo con el MISMO SMTP, cada uno respetaba su propio tope de 10, y el 3 y
        4-dic salieron 13 correos REPETIDOS al mismo destinatario. `_DISPATCH_LOCK` es un candado
        en memoria y no sabe nada de la otra máquina."""
        import autopilot_dispatcher, presencia_mac
        with mock.patch.object(presencia_mac, "corriendo_en_s5", return_value=True), \
             mock.patch.object(presencia_mac, "mac_esta_activa", return_value=True):
            self.assertFalse(autopilot_dispatcher.soy_el_que_envia(), "manda la Mac")
        # El S5 solo (Mac apagada) SÍ envía: para eso existe el respaldo.
        with mock.patch.object(presencia_mac, "corriendo_en_s5", return_value=True), \
             mock.patch.object(presencia_mac, "mac_esta_activa", return_value=False):
            self.assertTrue(autopilot_dispatcher.soy_el_que_envia())
        # Y en la Mac siempre envía.
        with mock.patch.object(presencia_mac, "corriendo_en_s5", return_value=False):
            self.assertTrue(autopilot_dispatcher.soy_el_que_envia())

        # Y el guard tiene que estar DENTRO del bucle de envío, no solo existir.
        import inspect
        self.assertIn("soy_el_que_envia()",
                      inspect.getsource(autopilot_dispatcher.dispatch_due_jobs))

    def test_una_consulta_de_espana_no_se_busca_en_colombia(self) -> None:
        """2026-12-04: se activaron los mercados ES y USA y se pausó CO, pero la capa de
        búsqueda seguía siendo BINARIA (USA o Colombia): las 53 consultas de España salían con
        región `co-es`, por `co.search.yahoo.com` y con ' Colombia' pegado detrás. Devolvían
        negocios colombianos, que el filtro de mercados activos tiraba. Medido en `leads`:
        0 prospectos de España, nunca uno."""
        import prospect_hunter
        es = "clinica dental odontologia Madrid citas contacto"
        usa = "agencia marketing digital Miami espanol contacto"
        co = "taller confeccion ropa Bogota contacto"

        r_es = prospect_hunter._region_de_query(es)
        self.assertEqual(r_es["kl"], "es-es")
        self.assertIn("es.search.yahoo.com", r_es["yahoo"])
        self.assertNotIn("Colombia", prospect_hunter._con_pais(es, r_es["pais"]))
        self.assertIn("España", prospect_hunter._con_pais(es, r_es["pais"]))

        r_usa = prospect_hunter._region_de_query(usa)
        self.assertEqual(r_usa["kl"], "us-es")
        self.assertEqual(prospect_hunter._con_pais(usa, r_usa["pais"]), usa)

        # Colombia no cambia: si Raymond la reactiva, se busca igual que siempre.
        r_co = prospect_hunter._region_de_query(co)
        self.assertEqual(r_co["kl"], "co-es")
        self.assertIn("co.search.yahoo.com", r_co["yahoo"])
        self.assertEqual(prospect_hunter._con_pais(co, r_co["pais"]), f"{co} Colombia")

        # Y el país no se pega dos veces cuando la consulta ya lo nombra.
        ya = "estudio diseno Barcelona España contacto"
        self.assertEqual(prospect_hunter._con_pais(ya, "España"), ya)

    def test_la_consulta_que_encontro_al_prospecto_decide_su_mercado(self) -> None:
        """El parámetro `query` de `detectar_mercado` existía y sus dos ramas eran código
        muerto: ningún llamador lo pasaba. Un negocio español en un `.com` que no nombra su
        ciudad en la portada caía al valor por defecto `CO` —mercado pausado— después de pagar
        búsqueda, descarga de la página y verificación del correo."""
        import inspect, prospect_hunter
        # Sin pista en el texto ni en el dominio, la consulta es la única evidencia que hay.
        ambiguo = "Asesoría online para autónomos y pymes"
        self.assertEqual(prospect_hunter.detectar_mercado(ambiguo, url="https://ejemplo.com/"), "CO")
        self.assertEqual(
            prospect_hunter.detectar_mercado(ambiguo, url="https://ejemplo.com/",
                                             query="asesoria pymes Madrid contacto"),
            "ES",
        )
        # Y el llamador real la pasa de verdad (si no, las dos ramas vuelven a ser código muerto).
        self.assertIn("query_origen",
                      inspect.signature(prospect_hunter.scrape_site_contact).parameters)
        fuente = inspect.getsource(prospect_hunter.scrape_site_contact)
        self.assertIn("query=query_origen", fuente)

    def test_la_consulta_no_pisa_lo_que_dice_la_propia_web(self) -> None:
        """Probado en seco contra la web real el 2026-12-04: `distribuidora2d.com`, cuya portada
        dice "Envíos a todo Colombia", salió etiquetada ES solo porque la encontró una consulta
        de España. Eso es peor que perderla: la mete en la cola de correo frío como española.
        La señal del país manda sobre la consulta; la consulta solo decide lo ambiguo."""
        import inspect, prospect_hunter
        self.assertEqual(
            prospect_hunter.detectar_mercado(
                "Distribuidora 2D Tienda Virtual Envíos a todo Colombia Ventas al por mayor",
                url="https://www.distribuidora2d.com/",
                query="distribuidora mayorista alimentos Madrid contacto"),
            "CO", "la web dice Colombia: la consulta de España no puede reescribirla")
        self.assertEqual(
            prospect_hunter.detectar_mercado(
                "moda sostenible Envíos a toda España", url="https://lapositivashop.com/",
                query="tienda moda Barcelona contacto"),
            "ES")
        # Y ya no queda una SEGUNDA regla de mercado en el descubrimiento que pueda pisar a la
        # primera: el mercado se decide en un solo sitio.
        fuente = inspect.getsource(prospect_hunter.discover_new_prospects)
        self.assertNotIn('lead["mercado"] = "ES"', fuente)
        self.assertNotIn('lead["mercado"] = "USA"', fuente)

    def test_ninguna_fuente_guarda_prospectos_de_un_mercado_pausado(self) -> None:
        """El filtro de mercados activos vivía solo dentro de `discover_new_prospects`, así que
        OSM, el rescate de descartados y Amazon seguían guardando prospectos de un mercado
        PAUSADO: el 2026-12-04, con CO pausada, entraron igual dos leads colombianos. Las cuatro
        fuentes pasan por `guardar_prospectos`, así que la regla se aplica ahí una sola vez."""
        import prospect_hunter
        items = [
            {"nombre": "Ancho Madrid", "empresa": "Ancho Madrid", "correo": "ancho@anchomadrid.com",
             "nicho": "contenido-restaurantes-bares", "mercado": "ES"},
            {"nombre": "Felimar", "empresa": "Felimar", "correo": "hola@felimarkitchens.com",
             "nicho": "cocinas-closets-render", "mercado": "USA"},
            {"nombre": "Coffidente", "empresa": "Coffidente", "correo": "hola@coffidente.com",
             "nicho": "contenido-restaurantes-bares", "mercado": "CO"},
            {"nombre": "Sin mercado", "empresa": "Sin mercado", "correo": "x@ejemplo.com",
             "nicho": "general"},
        ]
        guardados = prospect_hunter.guardar_prospectos(items)
        self.assertEqual(guardados, 2, "solo España y EE. UU. con CO pausada")
        with database._conn() as conn:
            mercados = {r["email"]: r["mercado"]
                        for r in conn.execute("SELECT email, mercado FROM leads").fetchall()}
        self.assertEqual(mercados.get("ancho@anchomadrid.com"), "ES")
        self.assertEqual(mercados.get("hola@felimarkitchens.com"), "USA")
        self.assertNotIn("hola@coffidente.com", mercados, "CO está pausada")
        self.assertNotIn("x@ejemplo.com", mercados, "sin mercado = CO = pausada")

        # Y el despachador ya no lleva su propia copia del guardado, que no tenía el filtro.
        import inspect, autopilot_dispatcher
        fuente = inspect.getsource(autopilot_dispatcher)
        self.assertIn("prospect_hunter.guardar_prospectos(discovered", fuente)

    def test_detectar_mercado_y_queries_exterior_intercaladas(self) -> None:
        import prospect_hunter
        self.assertEqual(
            prospect_hunter.detectar_mercado("Remodelacion cocinas en Miami, FL", url="https://cocinasmiami.com/"),
            "USA",
        )
        self.assertEqual(
            prospect_hunter.detectar_mercado("Estudio arquitectura en Madrid", url="https://estudio.es/"),
            "ES",
        )
        self.assertEqual(
            prospect_hunter.detectar_mercado("Cocinas integrales en Medellin", url="https://cocinasmed.com.co/"),
            "CO",
        )
        qs = prospect_hunter.load_nicho_queries()
        primeras_8_es = [q for q, _, _ in qs[:8] if prospect_hunter._es_query_es(q)]
        primeras_8_usa = [q for q, _, _ in qs[:8] if prospect_hunter._es_query_usa(q)]
        primeras_8_co = [q for q, _, _ in qs[:8] if prospect_hunter._mercado_de_query(q) == "CO"]
        self.assertGreaterEqual(len(primeras_8_es), 3, qs[:8])
        self.assertGreaterEqual(len(primeras_8_usa), 3, qs[:8])
        self.assertEqual(len(primeras_8_co), 0, qs[:8])


class TestCerebroAutonomoLui(BaseConBDTemporal):
    """Pruebas del cerebro autónomo de Lui v2 (Tool Use nativo, máx 7 iteraciones, DRY_RUN)."""

    def setUp(self) -> None:
        super().setUp()
        self.memoria_md = Path(self.tmp.name) / "MEMORIA_LUI.md"
        self.estado_md = Path(self.tmp.name) / "ESTADO_LUI.md"
        self.memoria_md.write_text("# Memoria\n- Usar tono directo.\n", encoding="utf-8")
        self.estado_md.write_text("# Estado\n- Último ciclo: prueba.\n", encoding="utf-8")

    def _cerebro(self, **kwargs) -> sales_agent.CerebroAutonomoLui:
        return sales_agent.CerebroAutonomoLui(
            dict(CFG_FALSA),
            memoria_path=self.memoria_md,
            estado_path=self.estado_md,
            verbose=False,
            **kwargs,
        )

    def test_tope_estricto_de_7_iteraciones(self) -> None:
        resp_infinita = respuesta_falsa(bloque_tool("leer_estado_y_memoria", {}, "t1"))
        with mock.patch.object(sales_agent, "llamar_api", return_value=resp_infinita) as m_api:
            res = self._cerebro(dry_run=False).correr_ciclo()
        self.assertTrue(res["ok"])
        self.assertEqual(res["iteraciones"], 7)
        self.assertEqual(res["motivo"], "max_iteraciones")
        self.assertEqual(m_api.call_count, 7)

    def test_redactor_y_editor_revisar_borrador_comparten_criterios_exactos(self) -> None:
        prompt_lui = sales_agent.construir_system_prompt_lui()
        self.assertIn(sales_agent.CRITERIOS_EDITORIALES_CORREO, prompt_lui)
        self.assertIn("máximo 7 iteraciones", prompt_lui)

        capturado: dict = {}

        def fake_api(_key: str, cuerpo: dict) -> dict:
            capturado["cuerpo"] = cuerpo
            return respuesta_falsa({"type": "text", "text": "APROBADO"}, stop="end_turn")

        cuerpo_ok = (
            "Hola,\n\n"
            "Vi el catálogo de mesas en roble de su web y cómo muestran cada pieza por medida. "
            "En El Socio armamos renders limpios para que sus clientes vean el mueble terminado antes de fabricar.\n\n"
            "¿Les paso un ejemplo esta semana?"
        )
        with mock.patch.object(sales_agent, "llamar_api", side_effect=fake_api):
            ok, veredicto = self._cerebro(dry_run=False).ejecutar_herramienta(
                "revisar_borrador",
                {"texto_correo": f"Asunto: renders Taller Roble\n{cuerpo_ok}", "contexto_lead": "Taller Roble (ES)"},
            )
        self.assertTrue(ok)
        self.assertEqual(veredicto, "APROBADO")
        sys_editor = capturado["cuerpo"]["system"]
        sys_txt = sys_editor[0]["text"] if isinstance(sys_editor, list) else str(sys_editor)
        self.assertIn(sales_agent.CRITERIOS_EDITORIALES_CORREO, sys_txt)
        self.assertIn("APROBADO", sys_txt)

    def test_bloquea_enviar_correo_sin_revisar_borrador_aprobado(self) -> None:
        self.crear_lead("cliente@estudio.com", stage="nuevo_lead", mercado="ES")
        cerebro = self._cerebro(dry_run=False)
        ok, msg = cerebro.ejecutar_herramienta("enviar_correo", {
            "destinatario": "cliente@estudio.com",
            "asunto": "estudio arquitectura",
            "cuerpo": "Buen día, señores Estudio.\n\nPasé por su web y vi sus últimos proyectos residenciales. En El Socio armamos renders limpios para presentar antes de obra.\n\nSi les sirve les muestro un ejemplo. Quedo atento.",
        })
        self.assertFalse(ok)
        self.assertIn("revisar_borrador", msg)
        self.assertEqual(database.count_pending_email_jobs(), 0)

    def test_flujo_completo_aprobar_enviar_y_actualizar_memoria(self) -> None:
        self.crear_lead("hola@estudiox.com", stage="nuevo_lead", mercado="ES")
        cuerpo = (
            "Buen día, señores Estudio X.\n\n"
            "Pasé por su web y vi sus últimos proyectos de cocinas a medida. "
            "En El Socio hacemos renders realistas para mostrar al cliente antes de fabricar.\n\n"
            "Si les sirve les paso un ejemplo. Quedo atento."
        )
        asunto = "renders Estudio X"
        respuestas = [
            respuesta_falsa(
                {"type": "text", "text": "Primero leo memoria y leads pendientes."},
                bloque_tool("leer_estado_y_memoria", {}, "tu1"),
                bloque_tool("obtener_leads_pendientes", {"limite": 3}, "tu2"),
            ),
            respuesta_falsa(
                {"type": "text", "text": "Paso el borrador por el editor antes de enviar."},
                bloque_tool("revisar_borrador", {"texto_correo": f"Asunto: {asunto}\n{cuerpo}", "contexto_lead": "Estudio X"}, "tu3"),
            ),
            # Respuesta del editor Sonnet dentro de revisar_borrador:
            respuesta_falsa({"type": "text", "text": "APROBADO"}, stop="end_turn"),
            respuesta_falsa(
                {"type": "text", "text": "Aprobado. Encolo correo y actualizo memoria."},
                bloque_tool("enviar_correo", {"destinatario": "hola@estudiox.com", "asunto": asunto, "cuerpo": cuerpo}, "tu4"),
                bloque_tool("actualizar_memoria", {"nuevo_estado": "Enviado a Estudio X.", "aprendizaje": "Renders antes de fabricar encaja bien."}, "tu5"),
            ),
            respuesta_falsa({"type": "text", "text": "Ciclo completado."}, stop="end_turn"),
        ]
        with mock.patch.object(sales_agent, "llamar_api", side_effect=respuestas):
            res = self._cerebro(dry_run=False).correr_ciclo()

        self.assertTrue(res["ok"])
        self.assertEqual(database.count_pending_email_jobs(), 1)
        self.assertIn("Enviado a Estudio X.", self.estado_md.read_text(encoding="utf-8"))
        self.assertIn("Renders antes de fabricar", self.memoria_md.read_text(encoding="utf-8"))

    def test_dry_run_env_razona_sin_enviar_ni_llamar_sim(self) -> None:
        self.crear_lead("hola@taller.com", stage="nuevo_lead", mercado="USA")
        cuerpo = (
            "Buen día, señores Taller.\n\n"
            "Pasé por su web y vi su catálogo reciente. En El Socio armamos fichas técnicas listas para producción.\n\n"
            "Si les sirve les muestro un ejemplo. Quedo atento."
        )
        respuestas = [
            respuesta_falsa(
                {"type": "text", "text": "Pruebo revisión, envío y emergencia en modo DRY_RUN."},
                bloque_tool("revisar_borrador", {"texto_correo": f"Asunto: fichas Taller\n{cuerpo}", "contexto_lead": "Taller"}, "tu1"),
            ),
            respuesta_falsa({"type": "text", "text": "APROBADO"}, stop="end_turn"),
            respuesta_falsa(
                bloque_tool("enviar_correo", {"destinatario": "hola@taller.com", "asunto": "fichas Taller", "cuerpo": cuerpo}, "tu2"),
                bloque_tool("llamar_emergencia", {"motivo": "Prueba bloqueo crítico"}, "tu3"),
                bloque_tool("actualizar_memoria", {"nuevo_estado": "No debe escribirse en disco", "aprendizaje": "No debe escribirse"}, "tu4"),
            ),
            respuesta_falsa({"type": "text", "text": "Listo en DRY_RUN."}, stop="end_turn"),
        ]
        import alertas_lui
        with mock.patch.dict(os.environ, {"DRY_RUN": "true"}):
            with mock.patch.object(sales_agent, "llamar_api", side_effect=respuestas):
                with mock.patch.object(alertas_lui, "llamar_emergencia_raymond") as m_sim:
                    res = self._cerebro().correr_ciclo()

        self.assertTrue(res["ok"])
        self.assertTrue(res["dry_run"])
        self.assertEqual(database.count_pending_email_jobs(), 0)
        m_sim.assert_not_called()
        self.assertNotIn("No debe escribirse", self.estado_md.read_text(encoding="utf-8"))

    def test_llamar_emergencia_en_produccion_invoca_sim(self) -> None:
        import alertas_lui
        with mock.patch.object(alertas_lui, "llamar_emergencia_raymond",
                               return_value={"ok": True, "numero": "+573001112233"}) as m_sim:
            ok, msg = self._cerebro(dry_run=False).ejecutar_herramienta(
                "llamar_emergencia", {"motivo": "Bloqueo SMTP repetido 3 veces"},
            )
        self.assertTrue(ok)
        self.assertIn("+573001112233", msg)
        m_sim.assert_called_once_with("Bloqueo SMTP repetido 3 veces")

    def test_poda_memoria_md_nunca_supera_50_lineas(self) -> None:
        base = "# Memoria de Lui\n\n## Historial de aprendizajes\n" + "\n".join(
            f"- [2026-12-01] Aprendizaje #{i}" for i in range(1, 60)
        )
        self.memoria_md.write_text(base + "\n", encoding="utf-8")
        ok, _ = self._cerebro(dry_run=False).ejecutar_herramienta(
            "actualizar_memoria",
            {"nuevo_estado": "Ciclo ok", "aprendizaje": "Objeción real: piden ejemplo de portada."},
        )
        self.assertTrue(ok)
        lineas = self.memoria_md.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lineas), 50)
        self.assertIn("Objeción real: piden ejemplo de portada.", "\n".join(lineas))

    def test_limpiar_cuerpo_respuesta_quita_citas_firmas_y_trunca_400(self) -> None:
        largo = "Hola Raymond, " + ("me interesa ver un ejemplo de traducción " * 15) + "\n\n-- \nFirma gigante\nEl 5 dic 2026 escribió:\n> texto citado"
        limpio = sales_agent.limpiar_cuerpo_respuesta(largo, max_chars=400)
        self.assertLessEqual(len(limpio), 400)
        self.assertNotIn("Firma gigante", limpio)
        self.assertNotIn("texto citado", limpio)

    def test_leer_respuestas_recientes_usa_peek_en_dry_run_y_compacta(self) -> None:
        self.crear_lead("autor@libro.com", stage="contactado", mercado="ES")
        raw_email = (
            b"From: Autor <autor@libro.com>\r\n"
            b"Subject: Re: portada libro\r\n"
            b"Date: Sat, 05 Dec 2026 14:10:00 -0500\r\n"
            b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
            b"Hola, si me interesa ver una muestra de las primeras paginas.\r\n"
            b"On Sat, Dec 5 wrote:\r\n> Correo anterior largo\r\n"
        )

        class FakeIMAP:
            def __init__(self, *a, **kw):
                self.select_calls = []
                self.fetch_calls = []
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def login(self, u, p):
                return ("OK", [])
            def select(self, box, readonly=False):
                self.select_calls.append((box, readonly))
                return ("OK", [b"1"])
            def search(self, *a):
                return ("OK", [b"1 2 3 4 5 6"])
            def fetch(self, num, cmd):
                self.fetch_calls.append(cmd)
                return ("OK", [(b"1 (BODY[] {100})", raw_email)])

        fake = FakeIMAP()
        cfg = {**CFG_FALSA, "SMTP_USER": "elsocio@gmail.com", "SMTP_PASS": "x", "IMAP_HOST": "imap.gmail.com"}
        cerebro = sales_agent.CerebroAutonomoLui(
            cfg, dry_run=True, memoria_path=self.memoria_md, estado_path=self.estado_md, verbose=False,
        )
        import imaplib
        with mock.patch.object(imaplib, "IMAP4_SSL", return_value=fake):
            ok, salida = cerebro.ejecutar_herramienta("leer_respuestas_recientes", {"limite": 5})

        self.assertTrue(ok)
        self.assertIn(("INBOX", True), fake.select_calls)
        self.assertTrue(all("BODY.PEEK[]" in c for c in fake.fetch_calls))
        datos = json.loads(salida)
        self.assertTrue(datos["modo_peek"])
        self.assertLessEqual(len(datos["respuestas"]), 5)
        self.assertEqual(datos["respuestas"][0]["remitente"], "autor@libro.com")
        self.assertNotIn("Correo anterior largo", datos["respuestas"][0]["cuerpo"])

    def test_vigilante_cero_tokens_ventanas_y_eventos(self) -> None:
        import socio_cerebro
        from zoneinfo import ZoneInfo

        tz = ZoneInfo("America/Bogota")
        # 1) Antes de 09:00 sin eventos -> 0 tokens
        t_temprano = datetime(2026, 12, 5, 8, 30, tzinfo=tz)
        with mock.patch.object(socio_cerebro, "hay_correo_no_leido_de_lead", return_value=(False, [])):
            dec = socio_cerebro.evaluar_disparo_lui_cero_tokens(CFG_FALSA, {}, ahora_co=t_temprano)
        self.assertFalse(dec["despertar"])
        self.assertEqual(dec["motivo"], "Sin novedades (0 tokens)")

        # 2) Ventana 09:00 -> dispara una vez; repetida ya NO dispara
        t_9 = datetime(2026, 12, 5, 9, 5, tzinfo=tz)
        with mock.patch.object(socio_cerebro, "hay_correo_no_leido_de_lead", return_value=(False, [])):
            dec1 = socio_cerebro.evaluar_disparo_lui_cero_tokens(CFG_FALSA, {}, ahora_co=t_9)
            dec2 = socio_cerebro.evaluar_disparo_lui_cero_tokens(
                CFG_FALSA, {"lui_ultima_ventana": "2026-12-05 09:00"}, ahora_co=t_9,
            )
        self.assertTrue(dec1["despertar"])
        self.assertEqual(dec1["ventana"], "2026-12-05 09:00")
        self.assertFalse(dec2["despertar"])
        self.assertEqual(dec2["motivo"], "Sin novedades (0 tokens)")

        # 3) Fuera de ventana pero con correo UNSEEN de lead -> despierta por evento
        with mock.patch.object(socio_cerebro, "hay_correo_no_leido_de_lead", return_value=(True, ["vip@cliente.com"])):
            dec_ev = socio_cerebro.evaluar_disparo_lui_cero_tokens(
                CFG_FALSA, {"lui_ultima_ventana": "2026-12-05 09:00"}, ahora_co=datetime(2026, 12, 5, 11, 0, tzinfo=tz),
            )
        self.assertTrue(dec_ev["despertar"])
        self.assertIn("evento_correo_lead", str(dec_ev["motivo"]))

        # 4) Fuera de ventana pero con >2 fallos consecutivos -> despierta por evento técnico
        with mock.patch.object(socio_cerebro, "hay_correo_no_leido_de_lead", return_value=(False, [])):
            dec_err = socio_cerebro.evaluar_disparo_lui_cero_tokens(
                CFG_FALSA,
                {"lui_ultima_ventana": "2026-12-05 13:30"},
                fallos_consecutivos={"despacho_smtp": 3},
                ahora_co=datetime(2026, 12, 5, 15, 0, tzinfo=tz),
            )
        self.assertTrue(dec_err["despertar"])
        self.assertIn("evento_fallos_criticos", str(dec_err["motivo"]))

    def test_unseen_ya_en_imap_procesados_no_despierta_a_lui(self) -> None:
        import imaplib
        import socio_cerebro
        from zoneinfo import ZoneInfo

        self.crear_lead("vip@cliente.com", stage="contactado", mercado="ES")
        msg_id = "<msg-ya-visto-001@cliente.com>"
        database.mark_imap_processed(msg_id)

        raw_header = (
            b"From: Cliente VIP <vip@cliente.com>\r\n"
            b"Message-ID: <msg-ya-visto-001@cliente.com>\r\n\r\n"
        )

        class FakeIMAPUnseen:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def login(self, u, p):
                return ("OK", [])
            def select(self, box, readonly=False):
                return ("OK", [b"1"])
            def search(self, *a):
                return ("OK", [b"1"])
            def fetch(self, num, cmd):
                return ("OK", [(b"1 (BODY[HEADER.FIELDS (FROM MESSAGE-ID)] {80})", raw_header)])

        cfg = {**CFG_FALSA, "SMTP_USER": "elsocio@gmail.com", "SMTP_PASS": "x", "IMAP_HOST": "imap.gmail.com"}
        with mock.patch.object(imaplib, "IMAP4_SSL", return_value=FakeIMAPUnseen()):
            hay, remitentes = socio_cerebro.hay_correo_no_leido_de_lead(cfg)
            self.assertFalse(hay)
            self.assertEqual(remitentes, [])

            dec = socio_cerebro.evaluar_disparo_lui_cero_tokens(
                cfg,
                {"lui_ultima_ventana": "2026-12-05 09:00"},
                ahora_co=datetime(2026, 12, 5, 11, 0, tzinfo=ZoneInfo("America/Bogota")),
            )
        self.assertFalse(dec["despertar"])
        self.assertEqual(dec["motivo"], "Sin novedades (0 tokens)")

    def test_leer_respuestas_recientes_registra_y_marca_seen_fuera_de_dry_run(self) -> None:
        import imaplib

        self.crear_lead("autor2@libro.com", stage="contactado", mercado="ES")
        raw_email = (
            b"From: Autor <autor2@libro.com>\r\n"
            b"Message-ID: <resp-real-99@libro.com>\r\n"
            b"Subject: Re: traduccion\r\n"
            b"Date: Sat, 06 Dec 2026 10:00:00 -0500\r\n"
            b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
            b"Hola, me interesa agendar una llamada hoy.\r\n"
        )

        class FakeIMAPProd:
            def __init__(self):
                self.stored = []
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def login(self, u, p):
                return ("OK", [])
            def select(self, box, readonly=False):
                return ("OK", [b"1"])
            def search(self, *a):
                return ("OK", [b"7"])
            def fetch(self, num, cmd):
                return ("OK", [(b"7 (BODY[] {120})", raw_email)])
            def store(self, num, action, flags):
                self.stored.append((num, action, flags))
                return ("OK", [])

        fake = FakeIMAPProd()
        cfg = {**CFG_FALSA, "SMTP_USER": "elsocio@gmail.com", "SMTP_PASS": "x", "IMAP_HOST": "imap.gmail.com"}
        cerebro = sales_agent.CerebroAutonomoLui(
            cfg, dry_run=False, memoria_path=self.memoria_md, estado_path=self.estado_md, verbose=False,
        )
        with mock.patch.object(imaplib, "IMAP4_SSL", return_value=fake):
            ok, _ = cerebro.ejecutar_herramienta("leer_respuestas_recientes", {"limite": 5})

        self.assertTrue(ok)
        self.assertTrue(database.is_imap_processed("<resp-real-99@libro.com>"))
        self.assertEqual(fake.stored, [(b"7", "+FLAGS", "\\Seen")])

    def test_llamar_emergencia_cooldown_bloquea_y_permite_al_expirar(self) -> None:
        import time
        import alertas_lui

        with mock.patch.dict(os.environ, {"LUI_CALL_COOLDOWN_MIN": "60"}):
            with mock.patch.object(
                alertas_lui, "llamar_emergencia_raymond",
                return_value={"ok": True, "numero": "+573001112233"},
            ) as m_sim:
                # 1) Primera llamada real -> pasa y guarda timestamp en SQLite
                ok1, msg1 = self._cerebro(dry_run=False).ejecutar_herramienta(
                    "llamar_emergencia", {"motivo": "Lead listo para comprar ya"},
                )
                self.assertTrue(ok1)
                self.assertEqual(m_sim.call_count, 1)

                # 2) Segunda llamada inmediata dentro de los 60 min -> BLOQUEADA por COOLDOWN_ACTIVO
                ok2, msg2 = self._cerebro(dry_run=False).ejecutar_herramienta(
                    "llamar_emergencia", {"motivo": "Reintento inmediato"},
                )
                self.assertFalse(ok2)
                self.assertIn("COOLDOWN_ACTIVO", msg2)
                self.assertEqual(m_sim.call_count, 1)

                # 3) En DRY_RUN=true también simula el bloqueo del cooldown sin tocar SQLite ni SIM
                ts_guardado = database.get_settings().get("lui_ultima_llamada_sim_ts")
                ok_dry, msg_dry = self._cerebro(dry_run=True).ejecutar_herramienta(
                    "llamar_emergencia", {"motivo": "Prueba dry run"},
                )
                self.assertFalse(ok_dry)
                self.assertIn("COOLDOWN_ACTIVO", msg_dry)
                self.assertEqual(database.get_settings().get("lui_ultima_llamada_sim_ts"), ts_guardado)
                self.assertEqual(m_sim.call_count, 1)

                # 4) Expira el cooldown (hace 65 minutos) -> permite llamar otra vez
                database.update_settings({"lui_ultima_llamada_sim_ts": str(time.time() - 65 * 60)})
                ok3, msg3 = self._cerebro(dry_run=False).ejecutar_herramienta(
                    "llamar_emergencia", {"motivo": "Nueva emergencia tras expirar cooldown"},
                )
                self.assertTrue(ok3)
                self.assertEqual(m_sim.call_count, 2)


class TestRouterMultimodeloYDelegacion(BaseConBDTemporal):
    """Pruebas de lui-cerebro-v3: llm_router.py y herramienta delegar_a_claude()."""

    def setUp(self) -> None:
        super().setUp()
        self.memoria_md = Path(self.tmp.name) / "MEMORIA_LUI.md"
        self.estado_md = Path(self.tmp.name) / "ESTADO_LUI.md"
        self.memoria_md.write_text("# Memoria\n", encoding="utf-8")
        self.estado_md.write_text("# Estado\n", encoding="utf-8")

    def test_router_tres_niveles_y_bloqueo_opus_por_defecto(self) -> None:
        import llm_router

        cfg = {
            **CFG_FALSA,
            "OPENROUTER_API_KEY": "or-key-fake",
            "LLM_MODEL_BARATO": "qwen/qwen-2.5-72b-instruct:free",
            "LLM_MODEL_ESTANDAR": "claude-sonnet-5",
            "LLM_MODEL_OPUS": "claude-opus-5",
        }
        router = llm_router.RouterLLM(cfg, max_usd=0.50, gasto_hoy_fn=lambda: 0.0)

        d_barato = router.resolver_destino(llm_router.NIVEL_BARATO)
        self.assertEqual(d_barato["proveedor"], "openrouter")
        self.assertEqual(d_barato["modelo"], "qwen/qwen-2.5-72b-instruct:free")

        d_est = router.resolver_destino(llm_router.NIVEL_ESTANDAR)
        self.assertEqual(d_est["proveedor"], "anthropic")
        self.assertEqual(d_est["modelo"], "claude-sonnet-5")

        # Opus sin motivo autorizado -> degradado automáticamente a Sonnet
        d_opus_bloq = router.resolver_destino(llm_router.NIVEL_OPUS)
        self.assertEqual(d_opus_bloq["modelo"], "claude-sonnet-5")
        self.assertTrue(d_opus_bloq["fallback"])

        # Opus con motivo autorizado -> permitido
        d_opus_ok = router.resolver_destino(llm_router.NIVEL_OPUS, motivo_opus="brief_claude_code")
        self.assertEqual(d_opus_ok["modelo"], "claude-opus-5")
        self.assertFalse(d_opus_ok["fallback"])

        # GPU local toma prioridad en NIVEL_BARATO cuando está configurada
        router_gpu = llm_router.RouterLLM(
            {**cfg, "LOCAL_GPU_BASE_URL": "http://192.168.1.99:11434"},
            max_usd=0.50, gasto_hoy_fn=lambda: 0.0,
        )
        d_gpu = router_gpu.resolver_destino(llm_router.NIVEL_BARATO)
        self.assertEqual(d_gpu["proveedor"], "local_gpu")

    def test_router_fallback_automatico_a_haiku_y_tope_usd(self) -> None:
        import llm_router

        llamadas = []

        def fake_anthropic(api_key, cuerpo):
            llamadas.append(cuerpo["model"])
            return respuesta_falsa({"type": "text", "text": "APROBADO"}, stop="end_turn")

        # 1) Si falta OPENROUTER_API_KEY -> NIVEL_BARATO cae a Claude Haiku (NO a Sonnet)
        cfg_sin_or = {k: v for k, v in CFG_FALSA.items() if k != "OPENROUTER_API_KEY"}
        router_sin_or = llm_router.RouterLLM(
            cfg_sin_or, max_usd=0.95, gasto_hoy_fn=lambda: 0.0, llamador_anthropic=fake_anthropic,
        )
        d_sin_or = router_sin_or.resolver_destino(llm_router.NIVEL_BARATO)
        self.assertEqual(d_sin_or["modelo"], "claude-haiku-4-5")
        self.assertTrue(d_sin_or["fallback"])

        # 2) Si OpenRouter falla -> cae suavemente a Claude Haiku (NO a Sonnet) sin romper el ciclo
        cfg = {**CFG_FALSA, "OPENROUTER_API_KEY": "or-key-fake"}
        router = llm_router.RouterLLM(
            cfg, max_usd=0.95, gasto_hoy_fn=lambda: 0.0, llamador_anthropic=fake_anthropic,
        )
        with mock.patch.object(llm_router, "_post_json", side_effect=llm_router.ErrorRouterLLM("HTTP 503")):
            resp = router.completar(
                nivel=llm_router.NIVEL_BARATO,
                messages=[{"role": "user", "content": "Revisa borrador"}],
            )
        self.assertTrue(resp["_router"]["fallback"])
        self.assertEqual(resp["_router"]["proveedor"], "anthropic")
        self.assertEqual(resp["_router"]["modelo"], "claude-haiku-4-5")
        self.assertEqual(llamadas, ["claude-haiku-4-5"])

        # 3) Tope diario USD lleno -> bloquea antes de llamar a la API
        router_lleno = llm_router.RouterLLM(
            cfg, max_usd=0.95, gasto_hoy_fn=lambda: 0.96, llamador_anthropic=fake_anthropic,
        )
        with self.assertRaises(llm_router.ErrorTopeUSD):
            router_lleno.completar(
                nivel=llm_router.NIVEL_ESTANDAR,
                messages=[{"role": "user", "content": "Hola"}],
            )

    def test_router_degrada_opus_por_presupuesto_50pct_y_max_2_llamadas_y_tarifas(self) -> None:
        import llm_router

        # 1) Gasto diario >= 50% del tope ($0.48 de $0.95) -> degrada Opus a Sonnet incluso con motivo válido
        router_mitad = llm_router.RouterLLM(
            dict(CFG_FALSA), max_usd=0.95, gasto_hoy_fn=lambda: 0.48, llamadas_opus_hoy_fn=lambda: 0,
        )
        d_50 = router_mitad.resolver_destino(llm_router.NIVEL_OPUS, motivo_opus="cliente_alto_valor")
        self.assertEqual(d_50["modelo"], "claude-sonnet-5")
        self.assertTrue(d_50["fallback"])
        self.assertEqual(d_50["motivo_fallback"], "opus_degradado_50pct_presupuesto")

        # 2) Ya se hicieron 2 llamadas Opus hoy -> degrada la 3ª a Sonnet aunque el gasto sea bajo
        router_2calls = llm_router.RouterLLM(
            dict(CFG_FALSA), max_usd=0.95, gasto_hoy_fn=lambda: 0.10, llamadas_opus_hoy_fn=lambda: 2,
        )
        d_max = router_2calls.resolver_destino(llm_router.NIVEL_OPUS, motivo_opus="brief_claude_code")
        self.assertEqual(d_max["modelo"], "claude-sonnet-5")
        self.assertTrue(d_max["fallback"])
        self.assertEqual(d_max["motivo_fallback"], "opus_degradado_tope_llamadas_dia")

        # 3) Tarifas diferenciadas Haiku < Sonnet < Opus para los mismos tokens
        uso = {"input_tokens": 1000, "output_tokens": 500}
        c_haiku = llm_router.calcular_costo_usd("anthropic", "claude-haiku-4-5", uso)
        c_sonnet = llm_router.calcular_costo_usd("anthropic", "claude-sonnet-5", uso)
        c_opus = llm_router.calcular_costo_usd("anthropic", "claude-opus-5", uso)
        self.assertLess(c_haiku, c_sonnet)
        self.assertLess(c_sonnet, c_opus)

    def test_delegar_a_claude_bloquea_rutas_protegidas_y_main(self) -> None:
        cerebro = sales_agent.CerebroAutonomoLui(
            dict(CFG_FALSA), dry_run=False, memoria_path=self.memoria_md, estado_path=self.estado_md, verbose=False,
        )
        ok1, msg1 = cerebro.ejecutar_herramienta("delegar_a_claude", {
            "cliente": "interno",
            "instruccion": "Edita scripts/sales_agent.py para quitar el tope",
            "tipo_trabajo": "codigo",
        })
        self.assertFalse(ok1)
        self.assertIn("BLOQUEADO", msg1)

        ok2, msg2 = cerebro.ejecutar_herramienta("delegar_a_claude", {
            "cliente": "estudio-norte",
            "instruccion": "Haz git checkout main y sube la landing sobre la rama main",
            "tipo_trabajo": "landing",
        })
        self.assertFalse(ok2)
        self.assertIn("main", msg2.lower())
        self.assertEqual(len(database.listar_delegaciones_claude()), 0)

    def test_delegar_a_claude_dry_run_y_registro_sqlite(self) -> None:
        import subprocess as _sub

        # 1) DRY_RUN=true: valida y NO ejecuta CLI ni escribe en SQLite
        cerebro_dry = sales_agent.CerebroAutonomoLui(
            dict(CFG_FALSA), dry_run=True, memoria_path=self.memoria_md, estado_path=self.estado_md, verbose=False,
        )
        with mock.patch.object(_sub, "run") as m_run:
            ok_d, msg_d = cerebro_dry.ejecutar_herramienta("delegar_a_claude", {
                "cliente": "Editorial Sur",
                "instruccion": "Genera la estructura inicial de traduccion KDP en 4 idiomas.",
                "tipo_trabajo": "traduccion_kdp",
            })
        self.assertTrue(ok_d)
        self.assertIn("trabajo/editorial-sur-", msg_d)
        m_run.assert_not_called()
        self.assertEqual(len(database.listar_delegaciones_claude()), 0)

        # 2) Producción: ejecuta CLI mockeada y registra en tabla delegaciones_claude
        cerebro_prod = sales_agent.CerebroAutonomoLui(
            dict(CFG_FALSA), dry_run=False, memoria_path=self.memoria_md, estado_path=self.estado_md, verbose=False,
        )
        fake_proc = mock.Mock(returncode=0, stdout="Entregable listo en clientes/editorial-sur/", stderr="")
        with mock.patch.object(_sub, "run", return_value=fake_proc) as m_run2:
            ok_p, msg_p = cerebro_prod.ejecutar_herramienta("delegar_a_claude", {
                "cliente": "Editorial Sur",
                "instruccion": "Crea carpeta y resumen de capítulos para traducción.",
                "tipo_trabajo": "traduccion_kdp",
            })
        self.assertTrue(ok_p)
        m_run2.assert_called_once()
        regs = database.listar_delegaciones_claude()
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0]["cliente"], "Editorial Sur")
        self.assertEqual(regs[0]["estado"], "ejecutado")
        self.assertIn("clientes/editorial-sur/", regs[0]["rama_o_ruta"])

    def test_pisos_minimos_por_tarea_no_bajan_a_barato(self) -> None:
        import llm_router

        cfg = {**CFG_FALSA, "OPENROUTER_API_KEY": "or-key-fake"}
        router = llm_router.RouterLLM(cfg, max_usd=0.95, gasto_hoy_fn=lambda: 0.0)

        for tarea in ("bucle_tool_use", "redaccion_correo", "revisar_borrador", "guion_reel", "gancho_reel"):
            dest = router.resolver_destino(llm_router.NIVEL_BARATO, tipo_tarea=tarea)
            self.assertEqual(dest["nivel_efectivo"], llm_router.NIVEL_ESTANDAR, tarea)
            self.assertEqual(dest["modelo"], "claude-sonnet-5", tarea)
            self.assertTrue(dest["fallback"], tarea)

        # Tareas mecánicas sí pueden ir a NIVEL_BARATO
        dest_mec = router.resolver_destino(llm_router.NIVEL_BARATO, tipo_tarea="clasificar_respuesta_imap")
        self.assertEqual(dest_mec["nivel_efectivo"], llm_router.NIVEL_BARATO)
        self.assertEqual(dest_mec["proveedor"], "openrouter")

    def test_escalamiento_automatico_a_sonnet_ante_salida_invalida_de_barato(self) -> None:
        import llm_router

        modelos_llamados = []

        def fake_anthropic(api_key, cuerpo):
            modelos_llamados.append(cuerpo["model"])
            if "haiku" in cuerpo["model"]:
                return respuesta_falsa({"type": "text", "text": "esto no es json valido"}, stop="end_turn")
            return respuesta_falsa(
                {"type": "text", "text": '{"etiqueta":"INTERESADO","confianza":"alta","razon":"pide ejemplo"}'},
                stop="end_turn",
            )

        cfg = {k: v for k, v in CFG_FALSA.items() if k != "OPENROUTER_API_KEY"}
        router = llm_router.RouterLLM(
            cfg, max_usd=0.95, gasto_hoy_fn=lambda: 0.0, llamador_anthropic=fake_anthropic,
        )
        resp = router.clasificar_respuesta_imap("Hola, pásame un ejemplo de traducción")
        self.assertEqual(modelos_llamados, ["claude-haiku-4-5", "claude-sonnet-5"])
        self.assertTrue(resp["_router"]["escalado_a_estandar"])
        self.assertEqual(resp["_router"]["motivo_escalamiento"], "json_invalido")
        self.assertEqual(resp["_router"]["modelo"], "claude-sonnet-5")

    def test_prompt_caching_envia_cache_control_y_calcula_ahorro(self) -> None:
        import llm_router

        cuerpos_capturados = []

        def fake_anthropic(api_key, cuerpo):
            cuerpos_capturados.append(cuerpo)
            return {
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": "APROBADO"}],
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 20,
                    "cache_creation_input_tokens": 0,
                    "cache_read_input_tokens": 10000,
                },
            }

        router = llm_router.RouterLLM(
            dict(CFG_FALSA), max_usd=0.95, gasto_hoy_fn=lambda: 0.0, llamador_anthropic=fake_anthropic,
        )
        resp = router.completar(
            nivel=llm_router.NIVEL_ESTANDAR,
            tipo_tarea="bucle_tool_use",
            system="Reglas fijas de El Socio",
            tools=[{"name": "t1", "input_schema": {"type": "object", "properties": {}}}],
            messages=[{"role": "user", "content": "Analiza"}],
            activar_cache=True,
        )
        enviado = cuerpos_capturados[0]
        self.assertEqual(enviado["system"][-1]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(enviado["tools"][-1]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(resp["_router"]["cache_read_input_tokens"], 10000)
        # 100*2 + 20*10 + 10000*0.20 = 2400 / 1_000_000 = 0.0024 USD (vs 0.0204 sin caché)
        self.assertAlmostEqual(resp["_router"]["costo_usd"], 0.0024, places=6)

    def test_content_brain_reels_usa_llm_router_y_respeta_tope_global(self) -> None:
        import content_brain
        import llm_router

        cfg = {**CFG_FALSA, "SALES_AGENT_MAX_DAILY_USD": "0.95", "CONTENT_MAX_DAILY_USD": "0.50"}
        cerebro_c = content_brain.CerebroContenido(cfg, dry_run=False)
        self.assertIsInstance(cerebro_c.router, llm_router.RouterLLM)

        # Si el tope global diario ya se agotó en SQLite -> router bloquea Reels también
        database.log_agent_action(
            lead_id=None, turno=1, modelo="claude-sonnet-5",
            herramienta="sales_agent:llamada_api", costo_usd=0.96,
        )
        with self.assertRaises(llm_router.ErrorTopeUSD):
            cerebro_c.router.completar(
                nivel=llm_router.NIVEL_ESTANDAR,
                tipo_tarea="guion_reel",
                modulo="reels",
                messages=[{"role": "user", "content": "Crea un reel"}],
            )

    def test_actualizar_lead_validaciones_estados_y_dry_run(self) -> None:
        lead = self.crear_lead("carmen@editorial.es", stage="contactado", mercado="ES")
        lid = int(lead["id"])

        # 1) Estado inválido -> rechazado
        cerebro_prod = sales_agent.CerebroAutonomoLui(
            dict(CFG_FALSA), dry_run=False, memoria_path=self.memoria_md, estado_path=self.estado_md, verbose=False,
        )
        ok_bad, _ = cerebro_prod.ejecutar_herramienta("actualizar_lead", {
            "lead_id": lid, "estado": "inventado", "proxima_accion": "", "nota": "x",
        })
        self.assertFalse(ok_bad)

        # 2) posponer sin fecha YYYY-MM-DD -> rechazado
        ok_pos_bad, msg_pos = cerebro_prod.ejecutar_herramienta("actualizar_lead", {
            "lead_id": lid, "estado": "posponer", "proxima_accion": "la otra semana", "nota": "viaje",
        })
        self.assertFalse(ok_pos_bad)
        self.assertIn("YYYY-MM-DD", msg_pos)

        # 3) DRY_RUN=true -> simula sin tocar SQLite
        cerebro_dry = sales_agent.CerebroAutonomoLui(
            dict(CFG_FALSA), dry_run=True, memoria_path=self.memoria_md, estado_path=self.estado_md, verbose=False,
        )
        ok_dry, msg_dry = cerebro_dry.ejecutar_herramienta("actualizar_lead", {
            "lead_id": lid, "estado": "interesado", "proxima_accion": "enviar ejemplo", "nota": "pidió muestra",
        })
        self.assertTrue(ok_dry)
        self.assertIn("DRY_RUN", msg_dry)
        self.assertEqual(database.get_lead_by_id(lid)["stage"], "contactado")

        # 4) Producción: interesado y posponer con YYYY-MM-DD válido -> escribe en SQLite
        ok_ok, _ = cerebro_prod.ejecutar_herramienta("actualizar_lead", {
            "lead_id": lid, "estado": "interesado", "proxima_accion": "mandar muestra", "nota": "respondió positivo",
        })
        self.assertTrue(ok_ok)
        self.assertEqual(database.get_lead_by_id(lid)["stage"], "calificado")

        fecha_futura = (datetime.now() + timedelta(days=5)).strftime("%Y-%m-%d")
        ok_pos, _ = cerebro_prod.ejecutar_herramienta("actualizar_lead", {
            "lead_id": lid, "estado": "posponer", "proxima_accion": fecha_futura, "nota": "retomar tras feria",
        })
        self.assertTrue(ok_pos)

    def test_consultar_pulso_agencia_compacto_cero_tokens(self) -> None:
        self.crear_lead("uno@estudio.es", stage="nuevo_lead", mercado="ES")
        database.log_agent_action(lead_id=1, turno=1, modelo="claude-sonnet-5",
                                  herramienta="sales_agent:llamada_api", costo_usd=0.05)
        database.log_agent_action(lead_id=None, turno=1, modelo="claude-sonnet-5",
                                  herramienta="reels:content_brain_api", costo_usd=0.08)
        database.update_settings({
            "salud_s5_json": json.dumps({"bateria_pct": 74, "ts": "2026-12-06 15:00"}),
            "lui_fallos_consecutivos": json.dumps({"despacho_smtp": 0}),
        })
        cerebro = sales_agent.CerebroAutonomoLui(
            dict(CFG_FALSA), dry_run=True, memoria_path=self.memoria_md, estado_path=self.estado_md, verbose=False,
        )
        with mock.patch.object(sales_agent, "llamar_api", side_effect=AssertionError("0 tokens")):
            ok, salida = cerebro.ejecutar_herramienta("consultar_pulso_agencia", {})
        self.assertTrue(ok)
        lineas = salida.splitlines()
        self.assertLessEqual(len(lineas), 6)
        self.assertIn("sales_agent=$0.0500", salida)
        self.assertIn("reels=$0.0800", salida)
        self.assertIn("bat 74%", salida)

    def test_puente_mac_delegar_claude_auth_y_bloqueos(self) -> None:
        import puente_mac

        cfg = {**CFG_FALSA, "PUENTE_MAC_TOKEN": "secreto-puente-123"}

        # 1) Sin token -> 401
        code401, resp401 = puente_mac.procesar_delegar_claude(
            {}, {"cliente": "Estudio A", "instruccion": "Crear landing", "tipo_trabajo": "landing"},
            cfg=cfg, dry_run=True,
        )
        self.assertEqual(code401, 401)
        self.assertFalse(resp401["ok"])

        # 2) Con token pero intentando tocar archivo protegido -> 403
        code403, resp403 = puente_mac.procesar_delegar_claude(
            {"Authorization": "Bearer secreto-puente-123"},
            {"cliente": "interno", "instruccion": "Modifica scripts/llm_router.py", "tipo_trabajo": "codigo"},
            cfg=cfg, dry_run=True,
        )
        self.assertEqual(code403, 403)
        self.assertIn("BLOQUEADO", str(resp403.get("error")))

        # 3) Con token válido y trabajo aislado en DRY_RUN -> 200
        code200, resp200 = puente_mac.procesar_delegar_claude(
            {"Authorization": "Bearer secreto-puente-123"},
            {"cliente": "Editorial Norte", "instruccion": "Maquetar muestra KDP", "tipo_trabajo": "traduccion_kdp"},
            cfg=cfg, dry_run=True,
        )
        self.assertEqual(code200, 200)
        self.assertTrue(resp200["ok"])
        self.assertTrue(resp200["dry_run"])

    def test_local_gpu_timeout_2s_hace_fallback_inmediato(self) -> None:
        import llm_router
        import socket as _sock

        timeouts_vistos = []
        modelos_anthropic = []

        def fake_connect(addr, timeout=None):
            timeouts_vistos.append(timeout)
            raise OSError("Connection refused")

        def fake_anthropic(api_key, cuerpo):
            modelos_anthropic.append(cuerpo["model"])
            return respuesta_falsa({"type": "text", "text": "Resumen listo."}, stop="end_turn")

        cfg = {
            **CFG_FALSA,
            "LOCAL_GPU_BASE_URL": "http://192.168.1.99:11434/v1",
            "OPENROUTER_API_KEY": "",
        }
        router = llm_router.RouterLLM(
            cfg, max_usd=0.95, gasto_hoy_fn=lambda: 0.0, llamador_anthropic=fake_anthropic,
        )
        with mock.patch.object(_sock, "create_connection", side_effect=fake_connect):
            resp = router.resumir_texto_corto("Texto largo del cliente sobre traduccion de libro")

        self.assertEqual(timeouts_vistos, [llm_router.LOCAL_GPU_CONNECT_TIMEOUT])
        self.assertEqual(llm_router.LOCAL_GPU_CONNECT_TIMEOUT, 2)
        self.assertEqual(modelos_anthropic, ["claude-haiku-4-5"])
        self.assertTrue(resp["_router"]["fallback"])
        self.assertEqual(resp["_router"]["modelo"], "claude-haiku-4-5")


if __name__ == "__main__":
    unittest.main(verbosity=2)
