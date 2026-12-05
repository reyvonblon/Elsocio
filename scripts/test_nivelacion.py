#!/usr/bin/env python3
"""Pruebas de la nivelación de producción previa al viaje (2026-12-05).

Todo lo que se prueba aquí es algo que, si se rompe, se rompe en silencio y nadie se
entera hasta que ya hay daño: una base corrupta, un log que llena el disco del S5, un
bloqueo de PIN que no bloquea, o un relevo que se dispara por un microcorte de WiFi.

Cero red real, cero SSH real y la `data/el_socio.db` del proyecto NO se toca (se
verifica con SHA-256 al final de la clase de BD).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import database  # noqa: E402
import log_socio  # noqa: E402
import panel_server  # noqa: E402
import presencia_mac  # noqa: E402
import socio_router  # noqa: E402
import sync_s5  # noqa: E402


def _sha(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest() if ruta.is_file() else ""


def _base_con_datos(ruta: Path, filas: int = 3) -> None:
    conn = sqlite3.connect(str(ruta))
    conn.execute("CREATE TABLE leads (id INTEGER PRIMARY KEY, email TEXT)")
    conn.executemany("INSERT INTO leads (email) VALUES (?)",
                     [(f"l{i}@x.com",) for i in range(filas)])
    conn.commit()
    conn.close()


class PragmasSQLite(unittest.TestCase):
    """Sin WAL, una lectura larga del panel y una escritura del latido se pelean y el
    latido muere con "database is locked". Esto comprueba que la configuración viaja
    en TODAS las conexiones, no solo en la que alguien se acordó de configurar."""

    @classmethod
    def setUpClass(cls):
        cls.sha_db_real = _sha(database.DB_PATH)

    @classmethod
    def tearDownClass(cls):
        if cls.sha_db_real:
            assert _sha(database.DB_PATH) == cls.sha_db_real, "¡el test tocó la BD real!"

    def test_conectar_aplica_los_cuatro_pragmas(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "t.db"
            with database.conectar(db) as c:
                self.assertEqual(c.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
                self.assertEqual(c.execute("PRAGMA busy_timeout").fetchone()[0], 10000)
                self.assertEqual(c.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                self.assertEqual(c.execute("PRAGMA synchronous").fetchone()[0], 1)  # NORMAL

    def test_init_db_y_conn_heredan_los_pragmas(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "el_socio.db"
            with mock.patch.object(database, "DB_PATH", db):
                database.init_db()
                with database._conn() as c:
                    self.assertEqual(c.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
                    self.assertEqual(c.execute("PRAGMA busy_timeout").fetchone()[0], 10000)
            # WAL queda grabado en el archivo: una apertura pelada también lo ve.
            c2 = sqlite3.connect(str(db))
            self.assertEqual(c2.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
            c2.close()

    def test_timeout_de_30s_en_la_conexion(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "t.db"
            with mock.patch.object(database.sqlite3, "connect",
                                   wraps=database.sqlite3.connect) as spy:
                database.conectar(db).close()
            self.assertEqual(spy.call_args.kwargs.get("timeout"), 30.0)


class SyncRestauracionSegura(unittest.TestCase):
    """El bug que esto previene: con WAL activo, `mv`/`os.replace` sobre
    `el_socio.db` en caliente deja los `-wal` del dueño anterior apuntando a una base
    que ya no existe. La siguiente apertura mezcla dos bases: eso es corrupción."""

    def test_integridad_ok_acepta_base_sana(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "sana.db"
            _base_con_datos(db)
            self.assertTrue(sync_s5.integridad_ok(db))

    def test_integridad_ok_rechaza_truncada_vacia_y_ausente(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            sana = raiz / "sana.db"
            _base_con_datos(sana)

            rota = raiz / "rota.db"
            rota.write_bytes(sana.read_bytes()[:40])   # scp cortado a la mitad
            self.assertFalse(sync_s5.integridad_ok(rota))

            vacia = raiz / "vacia.db"
            vacia.write_bytes(b"")
            self.assertFalse(sync_s5.integridad_ok(vacia))

            self.assertFalse(sync_s5.integridad_ok(raiz / "no_existe.db"))

    def test_restaurar_no_reemplaza_el_archivo_destino(self):
        """El inodo del destino debe ser el MISMO después de restaurar: eso es lo que
        distingue `backup()` de `mv`, y es lo que evita el `-wal` huérfano."""
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            destino = raiz / "el_socio.db"
            _base_con_datos(destino, filas=1)
            inodo_antes = destino.stat().st_ino

            origen = raiz / "del_s5.db"
            _base_con_datos(origen, filas=7)

            ok, motivo = sync_s5.restaurar_en_caliente(origen, destino)
            self.assertTrue(ok, motivo)
            self.assertEqual(destino.stat().st_ino, inodo_antes)
            conn = sqlite3.connect(str(destino))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0], 7)
            conn.close()

    def test_copia_corrupta_no_pisa_la_base_sana(self):
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            destino = raiz / "el_socio.db"
            _base_con_datos(destino, filas=5)
            sha_antes = _sha(destino)

            rota = raiz / "rota.db"
            rota.write_bytes(b"SQLite format 3\x00" + b"\x00" * 200)

            ok, motivo = sync_s5.restaurar_en_caliente(rota, destino)
            self.assertFalse(ok)
            self.assertEqual(motivo, "copia_recibida_corrupta")
            self.assertEqual(_sha(destino), sha_antes, "¡pisó la base sana!")

    def test_respaldar_a_archivo_usa_python_no_el_cli(self):
        """Termux no trae el binario `sqlite3`. Si esto volviera a usar el CLI, el
        respaldo fallaría en silencio en el S5 como ya pasó una vez."""
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            src = raiz / "a.db"
            _base_con_datos(src, filas=4)
            dst = raiz / "b.db"
            with mock.patch.object(sync_s5.subprocess, "run",
                                   side_effect=AssertionError("no debe llamar a ningún binario")):
                ok, motivo = sync_s5.respaldar_a_archivo(src, dst)
            self.assertTrue(ok, motivo)
            self.assertTrue(sync_s5.integridad_ok(dst))

    def test_max_fecha_local_sin_binario_sqlite3(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "el_socio.db"
            with mock.patch.object(database, "DB_PATH", db):
                database.init_db()
            with database.conectar(db) as c:
                c.execute("INSERT INTO leads (email, updated_at) VALUES (?, ?)",
                          ("a@x.com", "2026-12-05 10:00:00"))
                c.commit()
            with mock.patch.object(sync_s5.subprocess, "run",
                                   side_effect=AssertionError("no debe llamar al CLI sqlite3")):
                self.assertEqual(sync_s5._max_fecha_local(db), "2026-12-05 10:00:00")

    def test_max_fecha_local_no_explota_con_base_inexistente(self):
        self.assertEqual(sync_s5._max_fecha_local(Path("/tmp/no_existe_jamas.db")), "")

    def test_el_codigo_remoto_valida_antes_de_restaurar(self):
        """El código que viaja al S5 se compila y se revisa aquí: si tuviera un error
        de sintaxis, nos enteraríamos en medio del viaje y por SSH."""
        codigo = sync_s5._CODIGO_RESTAURAR_REMOTO
        compile(codigo, "<remoto>", "exec")
        self.assertIn("quick_check", codigo)
        self.assertIn("src.backup(dst)", codigo)
        self.assertNotIn("os.rename", codigo)
        self.assertNotIn("os.replace", codigo)

    def test_borrar_temporal_se_lleva_los_sidecars(self):
        """Abrir una base para revisarla crea `-wal` y `-shm`. Borrar solo el archivo
        principal dejaba esos dos huérfanos en `data/` para siempre."""
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            destino = raiz / "el_socio.db"
            _base_con_datos(destino, filas=2)
            origen = raiz / "el_socio.tmp_pull"
            _base_con_datos(origen, filas=9)
            # Forzar los sidecars del temporal, como hace integridad_ok().
            c = sqlite3.connect(str(origen))
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("INSERT INTO leads (email) VALUES ('x@x.com')")
            c.commit()
            c.close()

            ok, motivo = sync_s5.restaurar_en_caliente(origen, destino)
            self.assertTrue(ok, motivo)
            sync_s5._borrar_con_sidecars(origen)
            sobrantes = [p.name for p in raiz.iterdir()
                         if p.name.startswith("el_socio.tmp_pull")]
            self.assertEqual(sobrantes, [], f"quedaron huérfanos: {sobrantes}")

    def test_push_no_usa_mv_remoto(self):
        fuente = Path(sync_s5.__file__).read_text(encoding="utf-8")
        self.assertNotIn(f"mv {sync_s5.S5_DB_TMP_REL}", fuente)


class AdopcionNoBorraTrabajoDeLaMac(unittest.TestCase):
    """El bug medido el 2026-12-05: una fila escrita en la Mac a las 10:39 desapareció
    en el latido de las 11:00. `salud_oficina.py` del S5 escribe `salud_s5_json` cada
    15 min para siempre, así que con esa clave dentro de la comparación el S5 se veía
    "más reciente" casi siempre y la Mac adoptaba su base ENCIMA de su propio trabajo."""

    def test_la_telemetria_del_s5_no_cuenta_como_actividad(self):
        self.assertNotIn("salud_s5_json", sync_s5._SQL_ULTIMA_ACTIVIDAD)
        for tabla in ("agent_log", "outbox", "leads", "content_queue"):
            self.assertIn(tabla, sync_s5._SQL_ULTIMA_ACTIVIDAD, tabla)

    def test_s5_que_solo_reporta_bateria_no_dispara_adopcion(self):
        """El escenario exacto del bug: el S5 solo escribió salud; la Mac trabajó."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "el_socio.db"
            with mock.patch.object(database, "DB_PATH", db):
                database.init_db()
            with database.conectar(db) as c:
                c.execute("INSERT INTO leads (email, updated_at) VALUES (?, ?)",
                          ("nuevo@x.com", "2026-12-05 10:39:00"))
                c.execute("INSERT INTO settings (key, value) VALUES (?, ?)",
                          ("salud_s5_json",
                           json.dumps({"actualizado": "2026-12-05 10:57:21"})))
                c.commit()
            # Lo que la Mac considera "su última actividad real" ignora la salud.
            self.assertEqual(sync_s5._max_fecha_local(db), "2026-12-05 10:39:00")

            # El S5 reporta su salud (10:57) pero no hizo trabajo: no hay adopción.
            with mock.patch.object(sync_s5, "_listo", return_value=True), \
                 mock.patch.object(sync_s5, "_max_fecha_remota",
                                   return_value="2026-12-05 10:39:00"), \
                 mock.patch.object(sync_s5, "_scp",
                                   side_effect=AssertionError("¡no debe copiar nada!")):
                r = sync_s5.adoptar_lo_mas_reciente(db)
            self.assertEqual(r["motivo"], "mac_al_dia")

    def test_s5_con_trabajo_real_si_dispara_adopcion(self):
        """El otro lado: si el S5 de verdad avanzó (viaje, Mac apagada), hay que traerlo."""
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "el_socio.db"
            with mock.patch.object(database, "DB_PATH", db):
                database.init_db()
            with database.conectar(db) as c:
                c.execute("INSERT INTO leads (email, updated_at) VALUES (?, ?)",
                          ("viejo@x.com", "2026-12-01 08:00:00"))
                c.commit()
            llamadas = []
            with mock.patch.object(sync_s5, "_listo", return_value=True), \
                 mock.patch.object(sync_s5, "_max_fecha_remota",
                                   return_value="2026-12-04 20:00:00"), \
                 mock.patch.object(sync_s5.subprocess, "run",
                                   return_value=mock.Mock(returncode=0, stdout="", stderr="")), \
                 mock.patch.object(sync_s5, "_scp",
                                   side_effect=lambda *a, **k: llamadas.append(a) or False):
                r = sync_s5.adoptar_lo_mas_reciente(db)
            self.assertTrue(llamadas, "debería haber intentado traer la base del S5")
            self.assertFalse(r["ok"])  # el scp falso falla a propósito

    def test_traer_salud_s5_guarda_solo_una_clave(self):
        salud = {"bateria_pct": 39, "mb_libres": 10400,
                 "actualizado": "2026-12-05 10:57:21"}
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "el_socio.db"
            with mock.patch.object(database, "DB_PATH", db):
                database.init_db()
                with mock.patch.object(sync_s5, "_listo", return_value=True), \
                     mock.patch.object(sync_s5.subprocess, "run",
                                       return_value=mock.Mock(
                                           returncode=0,
                                           stdout=json.dumps(salud), stderr="")), \
                     mock.patch.object(sync_s5, "_scp",
                                       side_effect=AssertionError("no copia bases")):
                    r = sync_s5.traer_salud_s5(db)
                self.assertTrue(r["ok"], r)
                self.assertEqual(r["bateria_pct"], 39)
                self.assertEqual(
                    json.loads(database.get_settings()["salud_s5_json"])["mb_libres"],
                    10400)

    def test_salud_ilegible_no_rompe_el_latido(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "el_socio.db"
            with mock.patch.object(database, "DB_PATH", db):
                database.init_db()
            with mock.patch.object(sync_s5, "_listo", return_value=True), \
                 mock.patch.object(sync_s5.subprocess, "run",
                                   return_value=mock.Mock(returncode=0,
                                                          stdout="no soy json", stderr="")):
                r = sync_s5.traer_salud_s5(db)
            self.assertFalse(r["ok"])
            self.assertEqual(r["motivo"], "s5_sin_salud")


class PresenciaConReintentos(unittest.TestCase):
    """Un "no" aquí despierta al S5 y arranca el relevo. Un microcorte de WiFi de dos
    segundos no es motivo para eso."""

    def test_un_si_devuelve_al_primer_intento(self):
        with mock.patch.object(presencia_mac.socket, "create_connection") as con, \
             mock.patch.object(presencia_mac.time, "sleep") as dormir:
            con.return_value.__enter__ = lambda s: s
            con.return_value.__exit__ = lambda s, *a: False
            self.assertTrue(presencia_mac.mac_esta_activa())
            self.assertEqual(con.call_count, 1)
            dormir.assert_not_called()

    def test_microcorte_no_declara_la_mac_caida(self):
        intentos = [OSError("timeout"), OSError("timeout"), mock.MagicMock()]
        intentos[2].__enter__ = lambda s: s
        intentos[2].__exit__ = lambda s, *a: False
        with mock.patch.object(presencia_mac.socket, "create_connection",
                               side_effect=intentos) as con, \
             mock.patch.object(presencia_mac.time, "sleep"):
            self.assertTrue(presencia_mac.mac_esta_activa())
            self.assertEqual(con.call_count, 3)

    def test_mac_realmente_apagada_devuelve_false_tras_agotar_intentos(self):
        with mock.patch.object(presencia_mac.socket, "create_connection",
                               side_effect=OSError("sin ruta")) as con, \
             mock.patch.object(presencia_mac.time, "sleep") as dormir:
            self.assertFalse(presencia_mac.mac_esta_activa())
            self.assertEqual(con.call_count, 3)
            self.assertEqual(dormir.call_count, 2)  # no duerme después del último

    def test_intentos_uno_sigue_funcionando(self):
        with mock.patch.object(presencia_mac.socket, "create_connection",
                               side_effect=OSError("x")) as con, \
             mock.patch.object(presencia_mac.time, "sleep") as dormir:
            self.assertFalse(presencia_mac.mac_esta_activa(intentos=1))
            self.assertEqual(con.call_count, 1)
            dormir.assert_not_called()


class _HandlerFalso:
    """El `BaseHTTPRequestHandler` real abre sockets en __init__. Aquí se prueban los
    métodos de decisión solos, que es donde está la lógica de seguridad."""

    def __init__(self, headers: dict, client: str):
        self.headers = headers
        self.client_address = (client, 54321)

    _ip_cliente = panel_server.ManejadorPanel._ip_cliente
    _origen_mismo_sitio = panel_server.ManejadorPanel._origen_mismo_sitio
    _csrf_ok = panel_server.ManejadorPanel._csrf_ok


class IpCliente(unittest.TestCase):
    """Antes se le creía siempre a `CF-Connecting-IP`. Como cualquiera puede escribir
    esa cabecera, un atacante en la LAN mandaba una IP inventada por intento y el
    bloqueo de "demasiados intentos" nunca se activaba: PIN de 4 dígitos sin límite."""

    def test_lan_directa_ignora_la_cabecera_falsificada(self):
        h = _HandlerFalso({"CF-Connecting-IP": "1.2.3.4",
                           "X-Forwarded-For": "9.9.9.9"}, "192.168.1.77")
        self.assertEqual(h._ip_cliente(), "192.168.1.77")

    def test_por_loopback_si_se_cree_la_cabecera(self):
        """Es por donde entra `cloudflared`: ahí la cabecera la pone él, no el cliente."""
        for loop in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            h = _HandlerFalso({"CF-Connecting-IP": "1.2.3.4"}, loop)
            self.assertEqual(h._ip_cliente(), "1.2.3.4", loop)

    def test_xff_toma_el_primero_de_la_cadena(self):
        h = _HandlerFalso({"X-Forwarded-For": "1.2.3.4, 10.0.0.1"}, "127.0.0.1")
        self.assertEqual(h._ip_cliente(), "1.2.3.4")

    def test_sin_cabeceras_usa_el_socket(self):
        self.assertEqual(_HandlerFalso({}, "192.168.1.50")._ip_cliente(), "192.168.1.50")
        self.assertEqual(_HandlerFalso({}, "")._ip_cliente(), "local")


class Csrf(unittest.TestCase):
    """Sin esto, una página cualquiera podía hacer POST a /accion con la cookie de
    sesión de Raymond y pausar leads o disparar acciones del panel."""

    def test_rutas_mutadoras_declaradas(self):
        self.assertEqual(panel_server._POST_MUTADORES,
                         frozenset({"/accion", "/api/accion", "/api/preguntar"}))

    def test_origen_propio_pasa(self):
        h = _HandlerFalso({"Host": "panel.local:8787",
                           "Origin": "http://panel.local:8787"}, "192.168.1.5")
        self.assertTrue(h._csrf_ok())

    def test_origen_ajeno_se_rechaza(self):
        h = _HandlerFalso({"Host": "panel.local:8787",
                           "Origin": "https://sitio-malo.com"}, "192.168.1.5")
        self.assertFalse(h._csrf_ok())

    def test_referer_vale_cuando_no_hay_origin(self):
        """El navegador del S5 es viejo y no siempre manda `Origin` en un POST."""
        h = _HandlerFalso({"Host": "127.0.0.1:8787",
                           "Referer": "http://127.0.0.1:8787/monitor.html"}, "127.0.0.1")
        self.assertTrue(h._csrf_ok())

    def test_referer_ajeno_se_rechaza(self):
        h = _HandlerFalso({"Host": "127.0.0.1:8787",
                           "Referer": "http://sitio-malo.com/trampa.html"}, "127.0.0.1")
        self.assertFalse(h._csrf_ok())

    def test_sin_origin_ni_referer_se_rechaza(self):
        h = _HandlerFalso({"Host": "127.0.0.1:8787"}, "127.0.0.1")
        self.assertFalse(h._csrf_ok())

    def test_origin_null_se_rechaza(self):
        h = _HandlerFalso({"Host": "127.0.0.1:8787", "Origin": "null"}, "127.0.0.1")
        self.assertFalse(h._csrf_ok())

    def test_sec_fetch_site_same_origin_basta(self):
        h = _HandlerFalso({"Host": "127.0.0.1:8787",
                           "Sec-Fetch-Site": "same-origin"}, "127.0.0.1")
        self.assertTrue(h._csrf_ok())

    def test_bearer_con_pin_correcto_queda_exento(self):
        """Los scripts propios llaman con Bearer; un sitio ajeno no puede poner esa
        cabecera, así que no hace falta exigirle Origin."""
        with mock.patch.object(panel_server, "leer_panel_pin", return_value="pin-secreto"):
            h = _HandlerFalso({"Authorization": "Bearer pin-secreto"}, "192.168.1.5")
            self.assertTrue(h._csrf_ok())

    def test_bearer_con_pin_malo_no_exime(self):
        with mock.patch.object(panel_server, "leer_panel_pin", return_value="pin-secreto"):
            h = _HandlerFalso({"Authorization": "Bearer pin-equivocado",
                               "Host": "a.local", "Origin": "https://malo.com"}, "192.168.1.5")
            self.assertFalse(h._csrf_ok())

    def test_la_puerta_esta_puesta_en_do_post(self):
        fuente = Path(panel_server.__file__).read_text(encoding="utf-8")
        self.assertIn("if ruta in _POST_MUTADORES and not self._csrf_ok():", fuente)


class LogConRotacion(unittest.TestCase):
    """Un log sin techo en el S5 llena el disco del respaldo justo cuando nadie mira."""

    def test_jsonl_una_linea_por_evento_con_campos(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "eventos.log"
            with mock.patch.object(log_socio, "LOG_PATH", destino):
                log = log_socio.obtener_logger("prueba_jsonl", latido_id="abc123")
                log.info("arrancó")
            lineas = destino.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lineas), 1)
            d = json.loads(lineas[0])
            self.assertEqual(
                {"ts", "level", "modulo", "latido_id", "msg"}, set(d))
            self.assertEqual((d["modulo"], d["latido_id"], d["level"]),
                             ("prueba_jsonl", "abc123", "INFO"))

    def test_el_traceback_va_dentro_del_json_no_suelto(self):
        """Un traceback multilínea en el archivo rompería cualquier lectura
        línea-a-línea, que es justo para lo que existe el formato JSONL."""
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "eventos.log"
            with mock.patch.object(log_socio, "LOG_PATH", destino):
                log = log_socio.obtener_logger("prueba_tb", latido_id="x")
                try:
                    raise ValueError("se cayó el render")
                except ValueError:
                    log.exception("falló render_reel")
            lineas = destino.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lineas), 1)
            d = json.loads(lineas[0])
            self.assertEqual(d["level"], "ERROR")
            self.assertIn("ValueError: se cayó el render", d["traceback"])

    def test_rotacion_con_techo_duro(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "eventos.log"
            with mock.patch.object(log_socio, "LOG_PATH", destino), \
                 mock.patch.object(log_socio, "MAX_BYTES", 2048), \
                 mock.patch.object(log_socio, "RESPALDOS", 2):
                log = log_socio.obtener_logger("prueba_rota")
                for i in range(400):
                    log.info("linea de relleno numero %d con texto suficiente", i)
            archivos = sorted(p.name for p in Path(tmp).iterdir())
            self.assertIn("eventos.log", archivos)
            self.assertLessEqual(len(archivos), 3, archivos)  # activo + 2 respaldos
            total = sum(p.stat().st_size for p in Path(tmp).iterdir())
            self.assertLess(total, 2048 * 3 + 2048, f"{total} bytes, techo roto")

    def test_llamar_dos_veces_no_duplica_lineas(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "eventos.log"
            with mock.patch.object(log_socio, "LOG_PATH", destino):
                log_socio.obtener_logger("prueba_idem").info("una")
                log_socio.obtener_logger("prueba_idem").info("dos")
            self.assertEqual(
                len(destino.read_text(encoding="utf-8").strip().splitlines()), 2)

    def test_truncar_si_grande_conserva_la_cola(self):
        with tempfile.TemporaryDirectory() as tmp:
            gordo = Path(tmp) / "cerebro.log"
            gordo.write_text("\n".join(f"linea {i}" for i in range(5000)), encoding="utf-8")
            self.assertTrue(log_socio.truncar_si_grande(gordo, max_bytes=1000,
                                                        conservar_lineas=50))
            texto = gordo.read_text(encoding="utf-8")
            self.assertIn("linea 4999", texto)
            self.assertNotIn("linea 100\n", texto)
            self.assertIn("truncado el", texto)

    def test_truncar_no_toca_lo_que_esta_chico(self):
        with tempfile.TemporaryDirectory() as tmp:
            chico = Path(tmp) / "chico.log"
            chico.write_text("dos líneas\nnada más\n", encoding="utf-8")
            antes = _sha(chico)
            self.assertFalse(log_socio.truncar_si_grande(chico, max_bytes=5 * 1024 * 1024))
            self.assertEqual(_sha(chico), antes)


class RouterDeAgentes(unittest.TestCase):
    """El router decide con reglas y CERO tokens. Lo que hay que proteger es que lo
    delicado (venta, precios, reels) nunca se delegue a un agente externo que no
    conoce humanizer.md ni psicologia-y-estatus.md."""

    def test_venta_precios_y_contenido_no_se_delegan(self):
        for tarea in ("escribe el correo de outreach para el lead de la panadería",
                      "cuánto deberíamos cobrar por un reel",
                      "hazme un reel para el nicho de barberías",
                      "redacta el pitch de cierre"):
            d = socio_router.clasificar(tarea)
            self.assertEqual(d["destino"], "lui", tarea)
            self.assertFalse(d["delegable"], tarea)

    def test_busqueda_literal_no_gasta_tokens(self):
        d = socio_router.clasificar("dónde está la función que publica en instagram")
        self.assertEqual(d["destino"], "shell")
        self.assertEqual(d["cuota"], "ninguna")

    def test_lectura_va_al_modelo_barato_en_modo_plan(self):
        d = socio_router.clasificar("resume scripts/reel_plan.py")
        self.assertEqual((d["destino"], d["modo"]), ("hydrogen", "plan"))

    def test_codigo_avanzado_va_a_neon_siempre_en_plan(self):
        """Modo plan no es un detalle: es la regla de que ningún agente externo
        escribe el repo solo."""
        d = socio_router.clasificar("refactor de scripts/sync_s5.py")
        self.assertEqual((d["destino"], d["modo"]), ("neon", "plan"))

    def test_nombrar_un_archivo_gana_a_la_palabra_reel(self):
        """"resume scripts/reel_plan.py" es leer CÓDIGO, no hacer un reel."""
        self.assertEqual(socio_router.clasificar("resume scripts/reel_plan.py")["categoria"],
                         "lectura")
        self.assertEqual(socio_router.clasificar("hazme un reel de barberías")["categoria"],
                         "contenido")

    def test_sin_patron_se_queda_en_casa(self):
        d = socio_router.clasificar("hola, mira esto un momento")
        self.assertEqual(d["destino"], "lui")
        self.assertFalse(d["delegable"])

    def test_no_delega_si_a_antigravity_le_queda_casi_nada(self):
        with mock.patch.object(socio_router, "cupo_antigravity_libre",
                               return_value={"ok": True, "semanal": 1.0, "reset": ""}), \
             mock.patch.object(socio_router.subprocess, "run",
                               side_effect=AssertionError("no debe llamar a agy")):
            r = socio_router.delegar("resume scripts/reel_plan.py")
        self.assertEqual(r["status"], "SIN_CUPO")

    def test_los_modelos_del_router_existen_con_ese_nombre_exacto(self):
        """Si Antigravity renombra un modelo, el router manda un `--model` que no
        existe y la tarea falla después de hacer esperar a Raymond."""
        esperados = {"Gemini 4 Hydrogen (Low)", "Gemini 4 Hydrogen (Medium)",
                     "Gemini 4 Carbon (Medium)", "Gemini 4 Neon (High)"}
        self.assertEqual(set(socio_router.MODELOS.values()), esperados)


if __name__ == "__main__":
    unittest.main(verbosity=2)
