#!/usr/bin/env python3
"""Puente HTTP del Mac para el Galaxy S5 (puerto 8799). Solo stdlib.

Endpoints:
  - GET  /ping            : verifica que el Mac está vivo.
  - POST /notificar       : notificación de escritorio en macOS.
  - POST /delegar_claude  : recibe {cliente, instruccion, tipo_trabajo} autenticado
                            con `PUENTE_MAC_TOKEN` (o `PANEL_PIN`) y ejecuta
                            `delegar_a_claude` con todas las reglas de seguridad
                            (nunca `main`, nunca motor de Lui, aislado en cliente/rama).
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import autopilot_dispatcher  # noqa: E402
import sales_agent  # noqa: E402

PUERTO_DEFECTO = 8799


def obtener_token_puente(cfg: dict[str, str] | None = None) -> str:
    """Lee el secreto compartido del puente (`PUENTE_MAC_TOKEN` o fallback `PANEL_PIN`)."""
    datos = cfg if cfg is not None else sales_agent.cargar_config()
    for clave in ("PUENTE_MAC_TOKEN", "PANEL_PIN"):
        val = (os.environ.get(clave) or datos.get(clave) or "").strip()
        if val:
            return val
    return ""


def token_autorizado(headers: dict[str, str], cfg: dict[str, str] | None = None) -> bool:
    esperado = obtener_token_puente(cfg)
    if not esperado:
        return False
    norm = {str(k).lower(): str(v).strip() for k, v in (headers or {}).items()}
    auth = norm.get("authorization", "")
    candidato = auth[7:].strip() if auth.lower().startswith("bearer ") else norm.get("x-puente-token", "")
    return bool(candidato) and hmac.compare_digest(candidato, esperado)


def procesar_delegar_claude(
    headers: dict[str, str],
    payload: dict,
    *,
    cfg: dict[str, str] | None = None,
    dry_run: bool | None = None,
) -> tuple[int, dict[str, object]]:
    """Valida auth + reglas de seguridad y ejecuta `delegar_a_claude` en el Mac."""
    datos_cfg = cfg if cfg is not None else sales_agent.cargar_config()
    if not token_autorizado(headers, datos_cfg):
        return 401, {"ok": False, "error": "no_autorizado"}

    if not isinstance(payload, dict):
        return 400, {"ok": False, "error": "payload_invalido"}

    cliente = str(payload.get("cliente") or "").strip()
    instruccion = str(payload.get("instruccion") or "").strip()
    tipo_trabajo = str(payload.get("tipo_trabajo") or "general").strip()
    if not cliente or not instruccion:
        return 400, {"ok": False, "error": "faltan_cliente_o_instruccion"}

    dry_efectivo = (
        bool(dry_run)
        if dry_run is not None
        else (bool(payload.get("dry_run")) or sales_agent.es_dry_run_activo(False))
    )
    cerebro = sales_agent.CerebroAutonomoLui(datos_cfg, dry_run=dry_efectivo, verbose=False)
    ok, mensaje = cerebro._tool_delegar_a_claude({
        "cliente": cliente,
        "instruccion": instruccion,
        "tipo_trabajo": tipo_trabajo,
    })
    if not ok and "BLOQUEADO" in mensaje:
        return 403, {"ok": False, "error": mensaje, "dry_run": dry_efectivo}
    return (200 if ok else 500), {"ok": ok, "mensaje": mensaje, "dry_run": dry_efectivo}


class HandlerPuenteMac(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:  # noqa: D401
        return

    def _responder(self, codigo: int, cuerpo: dict[str, object]) -> None:
        raw = json.dumps(cuerpo, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _leer_json(self) -> dict:
        largo = int(self.headers.get("Content-Length") or 0)
        if largo <= 0 or largo > 65536:
            return {}
        try:
            data = json.loads(self.rfile.read(largo).decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def do_GET(self) -> None:
        if self.path.rstrip("/") == "/ping":
            self._responder(200, {"ok": True, "servicio": "puente_mac"})
            return
        self._responder(404, {"ok": False, "error": "no_encontrado"})

    def do_POST(self) -> None:
        ruta = self.path.split("?", 1)[0].rstrip("/")
        payload = self._leer_json()
        if ruta == "/notificar":
            titulo = str(payload.get("titulo") or "El Socio")[:120]
            mensaje = str(payload.get("mensaje") or "")[:400]
            autopilot_dispatcher.notify_mac_desktop(titulo, mensaje)
            self._responder(200, {"ok": True})
            return
        if ruta == "/delegar_claude":
            hdrs = {k: v for k, v in self.headers.items()}
            codigo, resp = procesar_delegar_claude(hdrs, payload)
            self._responder(codigo, resp)
            return
        self._responder(404, {"ok": False, "error": "no_encontrado"})


def main() -> None:
    ap = argparse.ArgumentParser(description="Puente HTTP del Mac para el Galaxy S5 (puerto 8799).")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=PUERTO_DEFECTO)
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), HandlerPuenteMac)
    print(f"Puente Mac activo en http://{args.host}:{args.port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
