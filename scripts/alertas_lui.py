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
import sys
import threading
import time
import urllib.request
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ALERTAS_FILE = PROJECT_ROOT / "data" / "alertas_voz.json"
PUENTE_MAC_URL = os.environ.get("PUENTE_MAC_URL", "http://192.168.1.44:8799").rstrip("/")
COOLDOWN_SEG = 3600
_LOCK = threading.Lock()

if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import notificar  # noqa: E402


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
    """Escala a Mac + Celular toda alerta sin respuesta tras `timeout_seg`."""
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
        resultados.append({"id": a.get("id"), "titulo": titulo, **env})
    return resultados


if __name__ == "__main__":
    print(json.dumps({"activa": obtener_alerta_activa(), "escaladas": procesar_escalamientos()}, ensure_ascii=False, indent=2))
