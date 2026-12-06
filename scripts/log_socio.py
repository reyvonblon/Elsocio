#!/usr/bin/env python3
"""Un solo sitio donde los scripts de El Socio dejan constancia de lo que pasó.

Por qué existe: antes los errores se tragaban con `except Exception: pass` y lo único
que quedaba era un `cerebro.log` que crecía sin techo. En el Galaxy S5 eso es peor que
no tener log — un archivo que no deja de crecer llena el disco del teléfono que
justamente es el respaldo del viaje.

Dos decisiones que importan:
  - **Techo duro de 6 MB** (2 MB x 3 respaldos) con `RotatingFileHandler`. No hay forma
    de que este log llene el S5.
  - **JSONL, una línea por evento.** Se lee con `grep`, se cuenta con `wc -l` y se
    parsea sin librerías. Para leerlo en el panel o desde el S5 no hace falta nada.

Uso:
    from log_socio import obtener_logger, nuevo_latido_id
    log = obtener_logger("socio_cerebro", latido_id=nuevo_latido_id())
    log.info("arrancó el latido")
    try:
        ...
    except Exception:
        log.exception("se cayó el render")   # guarda el traceback completo
"""

from __future__ import annotations

import json
import logging
import logging.handlers
import os
import time
import traceback
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_PATH = PROJECT_ROOT / "data" / "el_socio_eventos.log"

MAX_BYTES = 2 * 1024 * 1024   # 2 MB por archivo
RESPALDOS = 3                 # + 3 rotados = 8 MB de techo absoluto
_NOMBRE_BASE = "el_socio"


def nuevo_latido_id() -> str:
    """Un id corto por ejecución, para hilar todas las líneas de un mismo latido."""
    return f"{time.strftime('%H%M%S')}-{uuid.uuid4().hex[:4]}"


class FormatoJSONL(logging.Formatter):
    """Una línea JSON por evento. El traceback va DENTRO del JSON, no suelto en el
    archivo: un traceback multilínea rompe cualquier lectura línea-a-línea."""

    def format(self, record: logging.LogRecord) -> str:
        evento = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(record.created)),
            "level": record.levelname,
            "modulo": getattr(record, "modulo", record.name.split(".")[-1]),
            "latido_id": getattr(record, "latido_id", ""),
            "msg": record.getMessage(),
        }
        if record.exc_info:
            evento["traceback"] = "".join(
                traceback.format_exception(*record.exc_info)
            ).strip()
        return json.dumps(evento, ensure_ascii=False)


class _Contexto(logging.LoggerAdapter):
    """Pega `modulo` y `latido_id` a cada línea sin que haya que repetirlos."""

    def process(self, msg, kwargs):
        extra = dict(kwargs.get("extra") or {})
        extra.setdefault("modulo", self.extra.get("modulo", ""))
        extra.setdefault("latido_id", self.extra.get("latido_id", ""))
        kwargs["extra"] = extra
        return msg, kwargs


def _handler() -> logging.Handler:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(
        LOG_PATH, maxBytes=MAX_BYTES, backupCount=RESPALDOS, encoding="utf-8"
    )
    h.setFormatter(FormatoJSONL())
    return h


def obtener_logger(modulo: str, latido_id: str = "") -> logging.LoggerAdapter:
    """Logger del módulo. Idempotente: llamarlo dos veces no duplica handlers."""
    base = logging.getLogger(f"{_NOMBRE_BASE}.{modulo}")
    base.setLevel(logging.INFO)
    base.propagate = False  # no ensuciar stdout del cerebro ni del cron
    if not base.handlers:
        try:
            base.addHandler(_handler())
        except OSError:
            # Disco lleno o ruta no escribible: un log que no se puede escribir no
            # debe tumbar el latido. NullHandler y seguimos.
            base.addHandler(logging.NullHandler())
    return _Contexto(base, {"modulo": modulo, "latido_id": latido_id})


def truncar_si_grande(ruta: Path | str, max_bytes: int = 5 * 1024 * 1024,
                      conservar_lineas: int = 500) -> bool:
    """Para logs que NO pasan por aquí (`cerebro.log`, `panelserver.err.log`, que los
    escribe `launchd`/Termux redirigiendo stdout). No se les puede poner rotación, así
    que se les corta la cola preventivamente. Devuelve True si cortó algo."""
    ruta = Path(ruta)
    try:
        if not ruta.is_file() or ruta.stat().st_size <= max_bytes:
            return False
        with ruta.open("r", encoding="utf-8", errors="replace") as f:
            cola = f.readlines()[-conservar_lineas:]
        tmp = ruta.with_suffix(ruta.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            f.write(f"--- truncado el {time.strftime('%Y-%m-%d %H:%M')}, "
                    f"últimas {len(cola)} líneas ---\n")
            f.writelines(cola)
        os.replace(tmp, ruta)
        return True
    except OSError:
        return False
