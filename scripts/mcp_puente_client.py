#!/usr/bin/env python3
"""Cliente mínimo de Lui hacia MCP Puente (solo stdlib).

Nunca debe tumbar el ciclo de 15 min: timeout corto y cualquier error se
traga y se devuelve como None. Lee `MCP_PUENTE_URL` y `MCP_PUENTE_TOKEN`
del entorno/.env; si faltan, `llamar()` devuelve None sin intentar nada.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

TIMEOUT_SEG = 4


def _config(cfg: dict[str, str] | None = None) -> tuple[str, str]:
    datos = cfg or {}
    url = (os.environ.get("MCP_PUENTE_URL") or datos.get("MCP_PUENTE_URL") or "").strip().rstrip("/")
    token = (os.environ.get("MCP_PUENTE_TOKEN") or datos.get("MCP_PUENTE_TOKEN") or "").strip()
    return url, token


def llamar(herramienta: str, cfg: dict[str, str] | None = None, **argumentos) -> object | None:
    """Ejecuta una herramienta de MCP Puente. Devuelve None si el puente no
    está configurado, apagado o falla por cualquier motivo — nunca lanza."""
    url, token = _config(cfg)
    if not url or not token:
        return None
    try:
        datos = json.dumps(argumentos).encode("utf-8")
        peticion = urllib.request.Request(
            f"{url}/api/tools/{herramienta}",
            data=datos,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "X-Client-Name": "Lui",
            },
            method="POST",
        )
        with urllib.request.urlopen(peticion, timeout=TIMEOUT_SEG) as resp:
            return json.loads(resp.read())["resultado"]
    except Exception:
        return None


def listar_herramientas(cfg: dict[str, str] | None = None) -> list[dict] | None:
    url, token = _config(cfg)
    if not url or not token:
        return None
    try:
        peticion = urllib.request.Request(
            f"{url}/api/tools",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json", "X-Client-Name": "Lui"},
        )
        with urllib.request.urlopen(peticion, timeout=TIMEOUT_SEG) as resp:
            return json.loads(resp.read())
    except Exception:
        return None
