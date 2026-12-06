#!/usr/bin/env python3
"""Pruebas unitarias del monitor móvil eficiente y el pulso en vivo de Lui (autónomo + Claude).

Cero red real y cero modificación de `data/el_socio.db` (verificado con SHA-256).
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import database  # noqa: E402
import panel_api  # noqa: E402
import panel_server  # noqa: E402
import registrar_pulso_claude  # noqa: E402

DB_REAL = PROJECT_ROOT / "data" / "el_socio.db"


def _huella(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest() if ruta.exists() else "(no existe)"


class _FakeSocket:
    def __init__(self, raw_request: bytes) -> None:
        self._r = io.BytesIO(raw_request)
        self._w = io.BytesIO()

    def makefile(self, mode: str, *args, **kwargs):
        return self._r if "r" in mode else self._w

    def sendall(self, data: bytes) -> None:
        self._w.write(data)

    def close(self) -> None:
        pass

    @property
    def response_bytes(self) -> bytes:
        return self._w.getvalue()


def _simular_http(raw_request: bytes) -> tuple[int, dict[str, str], bytes]:
    sock = _FakeSocket(raw_request)
    panel_server.ManejadorPanel(sock, ("127.0.0.1", 55555), None)
    bruto = sock.response_bytes
    cabeza, _, cuerpo = bruto.partition(b"\r\n\r\n")
    lineas = cabeza.decode("iso-8859-1").splitlines()
    status = int(lineas[0].split()[1])
    headers: dict[str, str] = {}
    for ln in lineas[1:]:
        if ":" in ln:
            k, v = ln.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    return status, headers, cuerpo


class TestPanelMonitorEficiente(unittest.TestCase):
    def setUp(self) -> None:
        self.db_real_antes = _huella(DB_REAL)
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)
        self.db = self.tmp_dir / "panel_test.db"
        self.claude_path = self.tmp_dir / "lui_claude_pulso.json"
        self.latido_path = self.tmp_dir / "lui_latido.json"
        self.lock_path = self.tmp_dir / "cerebro_autonomo.lock"

        self.patches = [
            mock.patch.object(database, "DB_PATH", self.db),
            mock.patch.object(panel_api, "CLAUDE_PULSO_PATH", self.claude_path),
            mock.patch.object(panel_api, "LATIDO_PATH", self.latido_path),
            mock.patch.object(panel_api, "LOCK_PATH", self.lock_path),
            mock.patch.object(panel_server, "leer_panel_pin", return_value=""),
        ]
        for p in self.patches:
            p.start()
        panel_api._DB_INIT_HECHO.clear()
        panel_api.invalidar_cache_monitor()
        database.init_db()

    def tearDown(self) -> None:
        panel_api.invalidar_cache_monitor()
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()
        self.assertEqual(_huella(DB_REAL), self.db_real_antes, "se modificó data/el_socio.db")

    def test_hook_claude_sanitiza_secretos_y_colapsa_pre_post(self) -> None:
        t1 = datetime(2026, 11, 30, 18, 0, 0)
        p1 = registrar_pulso_claude.procesar_evento(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Bash",
                "tool_input": {
                    "command": "ANTHROPIC_API_KEY=sk-ant-1234567890abcdef python3 scripts/test_casos.py"
                },
                "session_id": "sess-1",
            },
            ruta=self.claude_path,
            ahora=t1,
        )
        self.assertTrue(p1["activo"])
        self.assertNotIn("sk-ant-", p1["accion"])
        self.assertIn("[oculto]", p1["accion"])

        t2 = t1 + timedelta(seconds=4)
        p2 = registrar_pulso_claude.procesar_evento(
            {
                "hook_event_name": "PostToolUse",
                "tool_name": "Bash",
                "tool_input": {"description": "Correr pruebas de casos"},
                "session_id": "sess-1",
            },
            ruta=self.claude_path,
            ahora=t2,
        )
        self.assertEqual(len(p2["historial"]), 1, "PostToolUse debe reemplazar su PreToolUse inmediato")
        self.assertIn("Ejecutó", p2["accion"])

        p3 = registrar_pulso_claude.procesar_evento(
            {"hook_event_name": "Stop", "session_id": "sess-1"},
            ruta=self.claude_path,
            ahora=t2 + timedelta(seconds=5),
        )
        self.assertFalse(p3["activo"])
        self.assertTrue(p3["esperando_usuario"])

    def test_estado_no_marca_inactivo_cuando_latido_vivo_y_cuotas_llenas(self) -> None:
        ahora = datetime(2026, 11, 30, 18, 0, 0)
        hace_3h = (ahora - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S")
        with database._conn() as conn:
            conn.execute(
                "INSERT INTO agent_log (fecha, lead_id, turno, modelo, herramienta, argumentos, resultado) "
                "VALUES (?, NULL, 0, 'ig', 'ig_publish', '{}', 'ok')",
                (hace_3h,),
            )

        self.latido_path.write_text(
            json.dumps({
                "en_curso": False,
                "paso": "En guardia",
                "actualizado": (ahora - timedelta(minutes=8)).isoformat(),
                "errores": [],
            }),
            encoding="utf-8",
        )
        cuotas_llenas = {
            "correos_hoy": 15,
            "correos_tope": 15,
            "ig_hoy": 4,
            "ig_tope": 4,
            "en_ventana": True,
            "cuotas_llenas": True,
        }
        est = panel_api.construir_estado(cuotas=cuotas_llenas, ahora=ahora)
        self.assertEqual(est["color"], "verde")
        self.assertEqual(est["etiqueta"], "Al día")
        self.assertIn("15/15 correos", est["accion_actual"])
        self.assertEqual(est["ultima_accion"]["mensaje"], "Publicó en Instagram")

    def test_estado_ignora_sesion_claude_y_detecta_latido_atrasado(self) -> None:
        ahora = datetime(2026, 11, 30, 18, 10, 0)
        registrar_pulso_claude.procesar_evento(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Edit",
                "tool_input": {"file_path": str(PROJECT_ROOT / "panel" / "monitor.html")},
            },
            ruta=self.claude_path,
            ahora=ahora - timedelta(seconds=10),
        )
        # Aunque haya sesión activa de Claude, el estado debe reflejar solo a Lui (latido/agent_log)
        self.latido_path.write_text(
            json.dumps({
                "en_curso": False,
                "paso": "En guardia",
                "actualizado": (ahora - timedelta(minutes=50)).isoformat(),
                "errores": [],
            }),
            encoding="utf-8",
        )
        est_atrasado = panel_api.construir_estado(ahora=ahora)
        self.assertEqual(est_atrasado["color"], "amarillo")
        self.assertEqual(est_atrasado["etiqueta"], "Latido retrasado")
        self.assertNotEqual(est_atrasado["fuente"], "claude")

    def test_api_estado_ligero_gzip_etag_304_y_conversion_bajo_demanda(self) -> None:
        hoy = datetime.now().strftime("%Y-%m-%d")
        cuerpo_largo = "Hola, este es un correo real de prospección. " * 40
        with database._conn() as conn:
            conn.execute(
                "INSERT INTO outbox (recipient, subject, body, channel, nicho, scheduled_for, status, created_at) "
                "VALUES (?, ?, ?, 'email', 'fichas-ropa', ?, 'sent', ?)",
                ("cliente@ejemplo.co", "Fichas técnicas", cuerpo_largo, f"{hoy} 10:00:00", f"{hoy} 10:00:00"),
            )

        status, hdrs, body = _simular_http(
            b"GET /api/estado HTTP/1.1\r\nHost: localhost\r\nAccept-Encoding: gzip\r\n\r\n"
        )
        self.assertEqual(status, 200)
        self.assertEqual(hdrs.get("content-encoding"), "gzip")
        self.assertTrue(hdrs.get("etag"))
        datos = json.loads(gzip.decompress(body).decode("utf-8"))
        self.assertNotIn("conversion_detalle", datos, "/api/estado ligero no debe incluir cuerpos de correo")
        self.assertEqual(datos["conversion"]["hoy"]["correos_enviados"], 1)
        self.assertIn("cuotas", datos)
        self.assertNotIn("claude", datos)

        # Segunda petición con el mismo ETag -> 304 Not Modified y 0 bytes
        etag = hdrs["etag"]
        st2, hdrs2, body2 = _simular_http(
            f"GET /api/estado HTTP/1.1\r\nHost: localhost\r\nIf-None-Match: {etag}\r\n\r\n".encode("utf-8")
        )
        self.assertEqual(st2, 304)
        self.assertEqual(body2, b"")
        self.assertEqual(hdrs2.get("etag"), etag)

        # Carga bajo demanda del detalle de conversión
        st3, hdrs3, body3 = _simular_http(
            b"GET /api/conversion?dia=hoy HTTP/1.1\r\nHost: localhost\r\nAccept-Encoding: gzip\r\n\r\n"
        )
        self.assertEqual(st3, 200)
        raw3 = gzip.decompress(body3) if hdrs3.get("content-encoding") == "gzip" else body3
        conv = json.loads(raw3.decode("utf-8"))
        self.assertEqual(len(conv["correos_enviados"]), 1)
        self.assertEqual(conv["correos_enviados"][0]["cuerpo_completo"], cuerpo_largo.strip())

    def test_el_panel_nunca_sirve_un_secreto(self) -> None:
        """El panel vive en una URL pública (`elsocio-panel...workers.dev`) y carga la tabla
        `settings` entera para leer cuotas. Hoy solo saca de ahí números, pero está a un
        `payload["ajustes"] = ajustes` de publicar la clave de Anthropic en internet. Esta
        guarda lo convierte en un fallo de pruebas en vez de en una filtración."""
        secretos = {
            "anthropic_api_key": "sk-ant-usr-PRUEBA-no-es-real-0123456789abcdef",
            "ig_access_token": "EAGprueba0123456789abcdefghijklmnopqrstuvwxyz",
            "smtp_password": "contrasena-de-prueba-123",
        }
        database.update_settings(secretos)
        payload, _ = panel_api.construir_estado_monitor_con_etag(incluir_detalle=True)
        texto = json.dumps(payload, ensure_ascii=False, default=str)
        for clave, valor in secretos.items():
            self.assertNotIn(valor, texto, f"el panel está sirviendo '{clave}'")
        # Ni el valor entero ni un trozo suficiente para usarlo.
        for valor in secretos.values():
            self.assertNotIn(valor[:24], texto)

    def test_media_range_streaming_parcial(self) -> None:
        archivo_fake = self.tmp_dir / "clip.mp4"
        contenido = bytes(range(256)) * 4  # 1024 bytes
        archivo_fake.write_bytes(contenido)
        with mock.patch.object(panel_server, "_archivo_seguro_de_pieza", return_value=archivo_fake):
            status, hdrs, body = _simular_http(
                b"GET /media/99 HTTP/1.1\r\nHost: localhost\r\nRange: bytes=10-25\r\n\r\n"
            )
        self.assertEqual(status, 206)
        self.assertEqual(hdrs.get("content-range"), "bytes 10-25/1024")
        self.assertEqual(body, contenido[10:26])


if __name__ == "__main__":
    unittest.main(verbosity=2)
