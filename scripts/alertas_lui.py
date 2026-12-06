#!/usr/bin/env python3
"""Sistema de Alertas por Voz + Escalamiento al Mac y Celular de Raymond.

Flujo:
  1. Cuando ocurre un error o Lui necesita a Raymond, se encola una alerta (`alertas_voz.json`).
  2. `oficina.html` la recoge en <=10s y Lui la DICE HABLANDO en voz alta por el S5.
  3. Si Raymond responde ("Oye Lui, listo / entendido") o toca "✅ Ya te escuché",
     la alerta se marca atendida y NO se manda notificación.
  4. Si pasan `timeout_seg` (60s por defecto) sin respuesta (o el S5 no pudo hablar),
     se escala automáticamente:
       - Notificación push al celular vía `notificar.notificar_fallo` (ntfy.sh)
       - Notificación de escritorio al Mac vía `POST http://192.168.1.44:8799/notificar`
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ALERTAS_FILE = PROJECT_ROOT / "data" / "alertas_voz.json"
ENV_FILE = PROJECT_ROOT / ".env"
PUENTE_MAC_URL = os.environ.get("PUENTE_MAC_URL", "http://192.168.1.44:8799").rstrip("/")
COOLDOWN_SEG = 3600
COOLDOWN_LLAMADA_SEG = 1800  # Máximo 1 llamada de emergencia cada 30 minutos
_LOCK = threading.Lock()

if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import notificar  # noqa: E402


def _leer_env_var(clave: str) -> str:
    val = (os.environ.get(clave) or "").strip()
    if val:
        return val
    if ENV_FILE.is_file():
        try:
            for linea in ENV_FILE.read_text(encoding="utf-8").splitlines():
                s = linea.strip()
                if s.startswith(f"{clave}="):
                    return s.split("=", 1)[1].strip().strip('"').strip("'")
        except OSError:
            pass
    return ""


def _leer_telefono_emergencia() -> str:
    raw = _leer_env_var("RAYMOND_TELEFONO") or _leer_env_var("WHATSAPP")
    limpio = re.sub(r"[^\d+]", "", raw or "")
    return limpio if len(re.sub(r"\D", "", limpio)) >= 7 else ""


def llamar_emergencia_raymond(motivo: str = "", *, forzar: bool = False) -> dict[str, object]:
    """Realiza una llamada telefónica real desde la SIM del S5 usando `termux-telephony-call`."""
    numero = _leer_telefono_emergencia()
    if not numero:
        return {"ok": False, "motivo": "sin_numero_en_env"}
    if not shutil.which("termux-telephony-call"):
        return {"ok": False, "motivo": "sin_termux_telephony_call"}

    ahora = time.time()
    with _LOCK:
        store = _leer_store()
        ultima = float(store.get("ultima_llamada_ts") or 0)
        if not forzar and (ahora - ultima) < COOLDOWN_LLAMADA_SEG:
            return {"ok": False, "motivo": "cooldown_llamada"}
        store["ultima_llamada_ts"] = ahora
        store["ultima_llamada_motivo"] = (motivo or "")[:160]
        _guardar_store(store)

    try:
        res = subprocess.run(
            ["termux-telephony-call", numero],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return {
            "ok": res.returncode == 0,
            "numero": numero,
            "stderr": (res.stderr or "")[:160],
        }
    except Exception as exc:
        return {"ok": False, "motivo": str(exc)}


def _leer_store() -> dict:
    if not ALERTAS_FILE.is_file():
        return {"alertas": [], "cooldowns": {}}
    try:
        datos = json.loads(ALERTAS_FILE.read_text(encoding="utf-8"))
        if isinstance(datos, dict):
            datos.setdefault("alertas", [])
            datos.setdefault("cooldowns", {})
            return datos
    except Exception:
        pass
    return {"alertas": [], "cooldowns": {}}


def _guardar_store(store: dict) -> None:
    ALERTAS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = ALERTAS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ALERTAS_FILE)


def notificar_mac(titulo: str, mensaje: str) -> bool:
    try:
        raw = json.dumps({"titulo": titulo, "mensaje": mensaje}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{PUENTE_MAC_URL}/notificar",
            data=raw,
            method="POST",
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


def notificar_mac_y_celular(titulo: str, mensaje: str) -> dict[str, bool]:
    ok_cel = False
    try:
        ok_cel = bool(notificar.notificar_fallo(mensaje, titulo=titulo))
    except Exception:
        ok_cel = False
    ok_mac = notificar_mac(titulo, mensaje)
    return {"celular": ok_cel, "mac": ok_mac}


def crear_alerta(
    clave: str,
    titulo: str,
    mensaje_voz: str,
    *,
    mensaje_notif: str = "",
    timeout_seg: int = 60,
    forzar: bool = False,
    critica: bool = False,
) -> dict | None:
    ahora = time.time()
    with _LOCK:
        store = _leer_store()
        cooldowns = store["cooldowns"]
        if not forzar and (ahora - float(cooldowns.get(clave) or 0)) < COOLDOWN_SEG:
            return None

        alerta = {
            "id": uuid.uuid4().hex[:10],
            "clave": clave,
            "titulo": titulo,
            "mensaje_voz": mensaje_voz,
            "mensaje_notif": mensaje_notif or mensaje_voz,
            "creada_en": ahora,
            "timeout_seg": max(15, int(timeout_seg)),
            "hablada": False,
            "atendida": False,
            "escalada": False,
            "critica": bool(critica),
        }
        # Conservamos solo las últimas 20 alertas para mantener el archivo diminuto
        store["alertas"] = [a for a in store["alertas"][-19:] if not (a.get("clave") == clave and not a.get("atendida"))]
        store["alertas"].append(alerta)
        if not forzar:
            cooldowns[clave] = ahora
        _guardar_store(store)
        return alerta


def obtener_alerta_activa() -> dict | None:
    ahora = time.time()
    with _LOCK:
        store = _leer_store()
        for alerta in reversed(store["alertas"]):
            if not alerta.get("atendida") and (ahora - float(alerta.get("creada_en") or 0)) < 1800:
                return alerta
    return None


def marcar_hablada(alerta_id: str) -> bool:
    with _LOCK:
        store = _leer_store()
        cambio = False
        for a in store["alertas"]:
            if a.get("id") == alerta_id:
                a["hablada"] = True
                a["hablada_en"] = time.time()
                cambio = True
        if cambio:
            _guardar_store(store)
        return cambio


def marcar_atendida(alerta_id: str | None = None) -> int:
    with _LOCK:
        store = _leer_store()
        conteo = 0
        for a in store["alertas"]:
            if a.get("atendida"):
                continue
            if alerta_id is None or a.get("id") == alerta_id:
                a["atendida"] = True
                a["atendida_en"] = time.time()
                conteo += 1
        if conteo:
            _guardar_store(store)
        return conteo


def procesar_escalamientos() -> list[dict]:
    """Escala a Mac + Celular (y llamada telefónica si `critica=True`) toda alerta sin respuesta."""
    por_escalar: list[dict] = []
    ahora = time.time()
    with _LOCK:
        store = _leer_store()
        for a in store["alertas"]:
            if a.get("atendida") or a.get("escalada"):
                continue
            creada = float(a.get("creada_en") or 0)
            timeout = float(a.get("timeout_seg") or 60)
            if ahora - creada >= timeout:
                a["escalada"] = True
                a["escalada_en"] = ahora
                por_escalar.append(dict(a))
        if por_escalar:
            _guardar_store(store)

    resultados = []
    for a in por_escalar:
        titulo = str(a.get("titulo") or "Lui te necesita")
        cuerpo = f"Lui te llamó en la oficina y no hubo respuesta: {a.get('mensaje_notif') or a.get('mensaje_voz')}"
        env = notificar_mac_y_celular(titulo, cuerpo)
        llamada = None
        if a.get("critica"):
            llamada = llamar_emergencia_raymond(cuerpo)
        resultados.append({"id": a.get("id"), "titulo": titulo, "llamada": llamada, **env})
    return resultados


if __name__ == "__main__":
    print(json.dumps({"activa": obtener_alerta_activa(), "escaladas": procesar_escalamientos()}, ensure_ascii=False, indent=2))
