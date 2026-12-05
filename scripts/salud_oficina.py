#!/usr/bin/env python3
"""Vigía de salud de La Oficina de Lui (Galaxy S5).

Revisa cada 15 min:
  - Errores nuevos en `data/cerebro.err.log` o en `data/lui_latido.json`
  - Espacio libre en disco (< 400 MB)
  - Panel 8787 vivo (si cae, avisa inmediato al Mac y al celular porque el S5 no podría hablar)
  - Temperatura (>= 42 °C) y batería (<= 20% desconectado) si Termux:API está disponible

Cuando detecta algo, encola una alerta hablada vía `alertas_lui.crear_alerta`:
  1. Lui te la DICE HABLANDO en el Galaxy S5.
  2. Si en 60 segundos no respondes, escala automáticamente al Mac (notificación de escritorio)
     y a tu celular (push vía ntfy.sh).
"""

from __future__ import annotations

import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = PROJECT_ROOT / "data" / "salud_oficina_state.json"
CEREBRO_ERR_LOG = PROJECT_ROOT / "data" / "cerebro.err.log"

# Estos dos los escribe launchd/Termux redirigiendo stdout: no pasan por
# `log_socio`, así que no tienen rotación y crecen para siempre. En el S5 eso llena
# el disco del respaldo justo cuando nadie está mirando.
LOGS_SIN_ROTACION = (
    PROJECT_ROOT / "data" / "cerebro.log",
    PROJECT_ROOT / "data" / "panelserver.err.log",
)
MAX_LOG_BYTES = 5 * 1024 * 1024
CONSERVAR_LINEAS = 500
LATIDO_FILE = PROJECT_ROOT / "data" / "lui_latido.json"
COOLDOWN_SEG = 3600

if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import alertas_lui  # noqa: E402
import database  # noqa: E402
import log_socio  # noqa: E402
import oficina_estado  # noqa: E402


log = log_socio.obtener_logger("salud_oficina")


def _cargar_estado() -> dict:
    if not STATE_FILE.is_file():
        return {}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        log.exception("salud_oficina_state.json ilegible, arrancando en blanco")
        return {}


def _guardar_estado(datos: dict) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(datos, indent=2), encoding="utf-8")
    except OSError:
        # Importa: si esto falla, el cooldown de avisos no se guarda y Raymond recibe
        # la misma alerta cada 15 min. Hay que verlo, no tragarlo.
        log.exception("no se pudo guardar salud_oficina_state.json")


def _avisar_inmediato(clave: str, titulo: str, mensaje: str) -> bool:
    estado = _cargar_estado()
    ultimo = float(estado.get(clave) or 0)
    ahora = time.time()
    if ahora - ultimo < COOLDOWN_SEG:
        return False
    res = alertas_lui.notificar_mac_y_celular(titulo, mensaje)
    if res.get("celular") or res.get("mac"):
        estado[clave] = ahora
        _guardar_estado(estado)
        return True
    return False


def _revisar_errores_cerebro(estado: dict) -> str | None:
    if not CEREBRO_ERR_LOG.is_file():
        return None
    try:
        tam = CEREBRO_ERR_LOG.stat().st_size
        ultimo_offset = int(estado.get("cerebro_err_offset") or 0)
        if tam < ultimo_offset:
            ultimo_offset = 0
        if tam <= ultimo_offset:
            return None
        with CEREBRO_ERR_LOG.open("rb") as fh:
            fh.seek(ultimo_offset)
            nuevo = fh.read(16384).decode("utf-8", errors="replace").strip()
        estado["cerebro_err_offset"] = tam
        _guardar_estado(estado)
        if not nuevo:
            return None
        lineas = [ln.strip() for ln in nuevo.splitlines() if ln.strip()]
        ultima = lineas[-1][:160] if lineas else ""
        return ultima or None
    except (OSError, ValueError):
        log.exception("no se pudo leer cerebro.err.log")
        return None


def revisar() -> dict[str, object]:
    alertas: list[str] = []
    estado = _cargar_estado()

    # 1. Errores nuevos en cerebro.err.log
    err_cerebro = _revisar_errores_cerebro(estado)
    if err_cerebro:
        msg_voz = (
            f"Ey socio, tuve un error en el cerebro de El Socio y te necesito un segundo. "
            f"El fallo dice: {err_cerebro}. Dime Oye Lui listo o toca el botón cuando me escuches."
        )
        alertas.append(f"Error cerebro: {err_cerebro}")
        alertas_lui.crear_alerta(
            "cerebro_error",
            "Lui te necesita — Error en El Socio",
            msg_voz,
            mensaje_notif=f"Error en cerebro de El Socio: {err_cerebro}",
            timeout_seg=60,
        )

    # 2. Latido fallido (si lui_latido.json reportó ok=False)
    if LATIDO_FILE.is_file():
        try:
            latido = json.loads(LATIDO_FILE.read_text(encoding="utf-8"))
            if isinstance(latido, dict) and latido.get("ok") is False:
                err_txt = str(latido.get("error") or "falló el último latido")[:140]
                msg_voz = (
                    f"Ey socio, el último latido de El Socio reportó un problema: {err_txt}. "
                    "Dime Oye Lui listo si me escuchaste."
                )
                alertas.append(f"Latido fallido: {err_txt}")
                alertas_lui.crear_alerta(
                    "latido_error",
                    "Lui te necesita — Fallo en latido",
                    msg_voz,
                    mensaje_notif=f"El último latido falló: {err_txt}",
                    timeout_seg=60,
                )
        except Exception:
            log.exception("no se pudo evaluar el último latido")

    # 3. Espacio libre — primero se le corta la cola a los logs que no rotan, para no
    # avisar de "poco espacio" cuando el culpable es un log de 300 MB que nadie lee.
    truncados = [str(r.name) for r in LOGS_SIN_ROTACION
                 if log_socio.truncar_si_grande(r, MAX_LOG_BYTES, CONSERVAR_LINEAS)]
    if truncados:
        log.info("logs truncados por tamaño: %s", ", ".join(truncados))

    uso = shutil.disk_usage(PROJECT_ROOT)
    mb_libres = int(uso.free / (1024 * 1024))
    if mb_libres < 400:
        msg_voz = (
            f"Ey socio, me estoy quedando sin espacio en el Galaxy S5, quedan solo {mb_libres} megas libres. "
            "Dime Oye Lui listo si me escuchaste."
        )
        alertas.append(f"Poco espacio: {mb_libres} MB")
        alertas_lui.crear_alerta(
            "disco",
            "Oficina Lui — poco espacio",
            msg_voz,
            mensaje_notif=f"Quedan solo {mb_libres} MB libres en el Galaxy S5 de Lui.",
            timeout_seg=60,
            critica=mb_libres < 200,
        )

    # 4. Panel 8787 vivo (si cayó, el S5 no puede hablar -> escala directo a Mac + celular)
    panel_ok = False
    try:
        with urllib.request.urlopen("http://127.0.0.1:8787/oficina.html", timeout=4) as r:
            panel_ok = r.status == 200
    except Exception:
        panel_ok = False
    if not panel_ok:
        msg = "El panel 8787 de Lui en el Galaxy S5 no responde."
        alertas.append(msg)
        _avisar_inmediato("panel", "Oficina Lui — panel caído", msg)

    # 5. Batería y temperatura (si Termux:API está instalado)
    bat = oficina_estado.leer_bateria_s5()
    if isinstance(bat, dict):
        pct = bat.get("percentage")
        temp = bat.get("temperature")
        plugged = str(bat.get("plugged") or "").upper()
        if isinstance(temp, (int, float)) and temp >= 42.0:
            msg_voz = (
                f"Ey socio, el Galaxy S5 está caliente, va en {temp:.1f} grados. "
                "Revísale el cargador o la ventilación cuando puedas."
            )
            alertas.append(f"Temperatura alta: {temp:.1f}°C")
            alertas_lui.crear_alerta(
                "temp",
                "Oficina Lui — temperatura alta",
                msg_voz,
                mensaje_notif=f"El Galaxy S5 de Lui está caliente ({temp:.1f}°C).",
                timeout_seg=60,
                critica=temp >= 45.0,
            )
        if isinstance(pct, (int, float)) and pct <= 20 and plugged in ("UNPLUGGED", ""):
            msg_voz = (
                f"Ey socio, me desconectaron del cargador y voy en {int(pct)} por ciento de batería. "
                "Conéctame para no apagarme."
            )
            alertas.append(f"Batería baja: {int(pct)}%")
            alertas_lui.crear_alerta(
                "bateria",
                "Oficina Lui — batería baja",
                msg_voz,
                mensaje_notif=f"El Galaxy S5 bajó a {int(pct)}% desconectado.",
                timeout_seg=60,
                critica=pct <= 10,
            )

    # También procesamos cualquier escalamiento vencido
    escaladas = alertas_lui.procesar_escalamientos()

    # Se guarda en `settings` (no en un .json suelto) para que viaje gratis con el mismo
    # push/pull de `sync_s5.py`: el panel de la Mac ve la batería del S5 aunque la Mac
    # nunca se haya conectado directo a él (viaje, fuera de la red de casa).
    try:
        database.init_db()
        database.update_settings({"salud_s5_json": json.dumps({
            "mb_libres": mb_libres,
            "panel_ok": panel_ok,
            "bateria_pct": bat.get("percentage") if isinstance(bat, dict) else None,
            "temperatura_c": bat.get("temperature") if isinstance(bat, dict) else None,
            "cargando": str(bat.get("plugged") or "").upper() not in ("", "UNPLUGGED") if isinstance(bat, dict) else None,
            "actualizado": time.strftime("%Y-%m-%d %H:%M:%S"),
        }, ensure_ascii=False)})
    except Exception:
        # Sin esto el panel muestra batería de horas atrás y nadie sabe por qué.
        log.exception("no se pudo guardar salud_s5_json")

    return {
        "ok": len(alertas) == 0,
        "mb_libres": mb_libres,
        "panel_ok": panel_ok,
        "bateria": bat,
        "alertas": alertas,
        "escaladas": escaladas,
    }


if __name__ == "__main__":
    print(json.dumps(revisar(), ensure_ascii=False, indent=2))
