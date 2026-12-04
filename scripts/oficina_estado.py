#!/usr/bin/env python3
"""Estado en vivo de La Oficina de Lui (`/api/oficina`) para el Galaxy S5.

Lee el latido real (`data/lui_latido.json`), el lock del cerebro y `el_socio.db`
para decirle a `oficina.html` si Lui está trabajando activamente en este instante
o si está libre para parcharse (terraza, videojuegos, weed, música, dormir, fiesta).
"""

from __future__ import annotations

import fcntl
import json
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LATIDO_PATH = PROJECT_ROOT / "data" / "lui_latido.json"
LOCK_PATH = PROJECT_ROOT / "data" / "cerebro_autonomo.lock"


def _cerebro_corriendo() -> bool:
    if not LOCK_PATH.exists():
        return False
    try:
        with LOCK_PATH.open("a+") as fh:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                return False
            except BlockingIOError:
                return True
    except OSError:
        return False


def _leer_latido() -> dict:
    if not LATIDO_PATH.is_file():
        return {}
    try:
        datos = json.loads(LATIDO_PATH.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


_BAT_CACHE: dict[str, object] = {"ts": 0.0, "val": None}


def leer_bateria_s5(forzar: bool = False) -> dict | None:
    ahora = time.time()
    if not forzar and (ahora - float(_BAT_CACHE["ts"])) < 120.0:
        return _BAT_CACHE["val"]  # type: ignore[return-value]
    _BAT_CACHE["ts"] = ahora
    if not shutil.which("termux-battery-status"):
        _BAT_CACHE["val"] = None
        return None
    try:
        res = subprocess.run(
            ["termux-battery-status"],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        # termux-api puede imprimir un warning antes del JSON; buscamos el primer '{'
        out = res.stdout or ""
        idx = out.find("{")
        if res.returncode == 0 and idx >= 0:
            _BAT_CACHE["val"] = json.loads(out[idx:])
            return _BAT_CACHE["val"]  # type: ignore[return-value]
    except Exception:
        pass
    return _BAT_CACHE["val"]  # type: ignore[return-value]


def construir_estado() -> dict[str, object]:
    latido = _leer_latido()
    activo_ahora = _cerebro_corriendo()

    correos = latido.get("correos_hoy")
    tope = latido.get("correos_tope")
    resumen_texto = ""
    if correos is not None and tope:
        resumen_texto = f"Hoy: {correos}/{tope} correos"
    elif latido.get("ok") is True:
        resumen_texto = "Al día con El Socio"

    # Si el cerebro está corriendo ahora mismo o acaba de terminar hace <90s, Lui trabaja en escritorio
    trabajando_reciente = False
    if LATIDO_PATH.is_file():
        edad = time.time() - LATIDO_PATH.stat().st_mtime
        if edad < 90:
            trabajando_reciente = True

    estado: str | None = None
    detalle = ""
    if activo_ahora:
        estado = "trabajando"
        detalle = f"Latido en curso — cazando leads y correos ({resumen_texto or 'en vivo'})"
    elif trabajando_reciente:
        estado = "trabajando"
        detalle = f"Acabó latido · {resumen_texto}" if resumen_texto else "Revisando leads y correos..."
    else:
        # None => oficina.html deja a Lui hacer sus cosas de parche automáticamente
        estado = None
        detalle = f"{resumen_texto} · próximo latido en unos min" if resumen_texto else ""

    alerta_activa = None
    try:
        import alertas_lui  # noqa: PLC0415
        alerta_activa = alertas_lui.obtener_alerta_activa()
    except Exception:
        alerta_activa = None

    oido_state = None
    oido_path = PROJECT_ROOT / "data" / "oido_estado.json"
    if oido_path.is_file():
        try:
            oido_state = json.loads(oido_path.read_text(encoding="utf-8"))
        except Exception:
            oido_state = None

    return {
        "estado": estado,
        "detalle": detalle,
        "activo_ahora": activo_ahora,
        "resumen": resumen_texto,
        "bateria": leer_bateria_s5(),
        "alerta_activa": alerta_activa,
        "oido": oido_state,
        "actualizado": datetime.now().isoformat(timespec="seconds"),
    }


if __name__ == "__main__":
    print(json.dumps(construir_estado(), ensure_ascii=False, indent=2))
