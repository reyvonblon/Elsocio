#!/usr/bin/env python3
"""Semáforo de VRAM entre Ollama (Nivel 1 del router) y el render Blender en la HP.

La GTX 1650 tiene 4 GB: un render de Blender y una llamada a Ollama al mismo tiempo
revientan la VRAM o degradan el render. `hp_worker.render_3d_remoto()` corre siempre
desde el Mac por SSH (bloqueante), así que el candado vive aquí, en el Mac, y nunca en
la HP: un archivo local en `data/` marca "Blender está renderizando ahora".

Regla dura: el candado SOLO afecta si `llm_router` intenta Ollama (Nivel 1). Nunca
toca ni puede tumbar el render — si algo falla liberando el candado, expira solo
por `TTL_SEGUNDOS` para no bloquear Ollama para siempre.
"""

from __future__ import annotations

import contextlib
import json
import os
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RUTA_CANDADO = PROJECT_ROOT / "data" / "hp_render.lock"

# Un reel tarda 13-20 min en la GTX 1650 (ver memoria `project_render_mac`). 40 min
# de margen generoso por si el render se alarga, para que un crash no deje el
# candado pegado y bloquee Ollama indefinidamente.
TTL_SEGUNDOS = 40 * 60


def activo() -> bool:
    """True si hay un render Blender en curso (o el candado no expiró todavía)."""
    try:
        datos = json.loads(RUTA_CANDADO.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return False
    inicio = float(datos.get("inicio_epoch") or 0)
    return (time.time() - inicio) < TTL_SEGUNDOS


@contextlib.contextmanager
def adquirir(job_id: str = ""):
    """Marca el render activo durante el bloque y libera el candado siempre al salir."""
    RUTA_CANDADO.parent.mkdir(parents=True, exist_ok=True)
    RUTA_CANDADO.write_text(
        json.dumps({"inicio_epoch": time.time(), "pid": os.getpid(), "job_id": job_id}),
        encoding="utf-8",
    )
    try:
        yield
    finally:
        with contextlib.suppress(FileNotFoundError, OSError):
            RUTA_CANDADO.unlink()
