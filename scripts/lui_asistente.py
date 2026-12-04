#!/usr/bin/env python3
"""Cerebro Asistente Real de Lui para el Galaxy S5 (0 alucinaciones + acciones en vivo).

Consolida en tiempo real la verdad exacta desde:
  - `data/el_socio.db` (`outbox`, `leads`, `processed_replies`, `landing_messages`,
    `content_queue`, `content_metrics`, `account_metrics`, `agent_log`, `ventas`, `settings`)
  - `data/lui_latido.json`, `data/alertas_voz.json`, `data/tunel_url.json`, `data/mac_estado.json`
  - `.env` (solo topes/cuotas y SMTP destino; jamás expone claves)
  - `oficina_estado.py` (batería, temperatura, espacio libre, latido activo)

También gestiona la cola remota S5 <-> Mac (`data/mac_cola.json`) para que el Mac
ejecute acciones desde casa aunque Raymond viaje con el S5, y Wake-on-LAN en LAN.
"""

from __future__ import annotations

import email.mime.application
import email.mime.multipart
import email.mime.text
import json
import os
import re
import shutil
import smtplib
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "el_socio.db"
ENV_FILE = PROJECT_ROOT / ".env"
LATIDO_PATH = DATA_DIR / "lui_latido.json"
TUNEL_PATH = DATA_DIR / "tunel_url.json"
MAC_COLA_PATH = DATA_DIR / "mac_cola.json"
MAC_ESTADO_PATH = DATA_DIR / "mac_estado.json"
MAC_ENTREGAS_DIR = DATA_DIR / "mac_entregas"

if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import alertas_lui  # noqa: E402
import oficina_estado  # noqa: E402

_MAC_LOCK = threading.Lock()

# MACs del Mac de Raymond (en0 Ethernet y en1 Wi-Fi) para Wake-on-LAN
MAC_DIRECCIONES = ("40:6c:8f:13:55:cd", "00:23:12:0f:90:e0")
PUENTE_MAC_URL = os.environ.get("PUENTE_MAC_URL", "http://192.168.1.44:8799").rstrip("/")


def _leer_env_seguro() -> dict[str, str]:
    """Lee solo llaves de configuración operativas (nunca API keys ni contraseñas en respuestas)."""
    permitidas = {
        "MAX_DAILY_EMAILS",
        "SALES_AGENT_MAX_DAILY_USD",
        "CONTENT_MAX_DAILY_USD",
        "CONTENT_SALES_RESERVE_USD",
        "IG_AUTO_PUBLISH",
        "IG_DAILY_VIDEOS",
        "IG_DAILY_CAROUSELS",
        "IG_DAILY_STORIES",
        "IG_DAILY_POSTS",
        "SMTP_USER",
        "SMTP_FROM",
        "SMTP_HOST",
        "SMTP_PORT",
        "FROM_NAME",
        "RAYMOND_EMAIL",
    }
    res: dict[str, str] = {}
    if ENV_FILE.is_file():
        try:
            for linea in ENV_FILE.read_text(encoding="utf-8").splitlines():
                s = linea.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                k = k.strip()
                if k in permitidas:
                    res[k] = v.strip().strip('"').strip("'")
        except Exception:
            pass
    for k in permitidas:
        if k in os.environ and os.environ[k]:
            res[k] = os.environ[k].strip()
    return res


def _leer_smtp_secreto() -> dict[str, str]:
    """Lee credenciales SMTP únicamente para uso interno al enviar correos."""
    claves = {"SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASS", "SMTP_FROM", "FROM_NAME"}
    res: dict[str, str] = {}
    if ENV_FILE.is_file():
        try:
            for linea in ENV_FILE.read_text(encoding="utf-8").splitlines():
                s = linea.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                k = k.strip()
                if k in claves:
                    res[k] = v.strip().strip('"').strip("'")
        except Exception:
            pass
    return res


def _leer_json(ruta: Path, defecto):
    if not ruta.is_file():
        return defecto
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return defecto


def _guardar_json(ruta: Path, datos) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(ruta)


def _conectar_db() -> sqlite3.Connection | None:
    if not DB_PATH.is_file():
        return None
    conn = sqlite3.connect(str(DB_PATH), timeout=4.0)
    conn.row_factory = sqlite3.Row
    return conn


def mac_conectado_reciente(max_edad_seg: float = 90.0) -> tuple[bool, str]:
    """Indica si el Mac respondió por LAN ahora o reportó pulso remoto hace poco."""
    # 1) Ping rápido LAN (<0.6s)
    try:
        with urllib.request.urlopen(f"{PUENTE_MAC_URL}/ping", timeout=0.6) as r:
            if r.status == 200:
                return True, "lan"
    except Exception:
        pass
    # 2) Último check-in remoto por HTTPS
    est = _leer_json(MAC_ESTADO_PATH, {})
    ultimo = float(est.get("ultimo_pulso") or 0)
    if ultimo and (time.time() - ultimo) <= max_edad_seg:
        return True, "tunel"
    return False, "desconectado"


def registrar_pulso_mac(extra: dict | None = None) -> dict:
    datos = _leer_json(MAC_ESTADO_PATH, {})
    if not isinstance(datos, dict):
        datos = {}
    datos["ultimo_pulso"] = time.time()
    datos["actualizado"] = datetime.now().isoformat(timespec="seconds")
    if extra:
        datos.update(extra)
    _guardar_json(MAC_ESTADO_PATH, datos)
    return datos


def obtener_snapshot_completo() -> dict:
    """Lee el estado REAL de toda la operación de El Socio y del Galaxy S5."""
    cfg = _leer_env_seguro()
    est_oficina = oficina_estado.construir_estado()
    latido = _leer_json(LATIDO_PATH, {})
    tunel = _leer_json(TUNEL_PATH, {})

    hoy = datetime.now().strftime("%Y-%m-%d")
    tope_correos = int(float(cfg.get("MAX_DAILY_EMAILS") or 14))
    tope_usd = float(cfg.get("SALES_AGENT_MAX_DAILY_USD") or 0.75)
    reserva_ventas = float(cfg.get("CONTENT_SALES_RESERVE_USD") or 0.25)

    cuotas_ig = {
        "video": int(float(cfg.get("IG_DAILY_VIDEOS") or 2)),
        "carrusel": int(float(cfg.get("IG_DAILY_CAROUSELS") or 1)),
        "historia": int(float(cfg.get("IG_DAILY_STORIES") or 2)),
        "post": int(float(cfg.get("IG_DAILY_POSTS") or 0)),
    }
    tope_ig_total = sum(cuotas_ig.values())

    correos = {
        "enviados_hoy": 0,
        "tope_diario": tope_correos,
        "pendientes_en_cola": 0,
        "fallidos_hoy": 0,
        "por_enviar_hoy": tope_correos,
    }
    contenido = {
        "publicados_hoy_total": 0,
        "publicados_hoy": {"video": 0, "carrusel": 0, "historia": 0, "post": 0},
        "cuotas_ig": cuotas_ig,
        "tope_ig_total": tope_ig_total,
        "cola_por_estado": {},
        "listos_sin_publicar": [],
        "borradores_pendientes": [],
        "errores_ig": [],
        "motivo_bloqueo": "",
    }
    respuestas = {
        "hoy": 0,
        "landing_nuevos": 0,
        "leads_interesados": [],
        "recientes": [],
    }
    gasto_ia = {"hoy_usd": 0.0, "tope_usd": tope_usd, "reserva_ventas_usd": reserva_ventas}
    ig_metricas = {"seguidores": 0, "alcance_cuenta": 0, "ultimos_reels": []}
    ventas_resumen = {"total": 0, "monto_cop": 0}
    en_ventana = bool(latido.get("en_ventana_horaria", True))

    conn = _conectar_db()
    if conn is not None:
        try:
            # Correos outbox
            row_sent = conn.execute(
                "SELECT COUNT(*) AS c FROM outbox WHERE status='sent' AND date(COALESCE(scheduled_for, created_at))=?",
                (hoy,),
            ).fetchone()
            enviados_hoy = int(row_sent["c"]) if row_sent else 0
            row_pend = conn.execute("SELECT COUNT(*) AS c FROM outbox WHERE status='pending'").fetchone()
            pend_cola = int(row_pend["c"]) if row_pend else 0
            row_fail = conn.execute(
                "SELECT COUNT(*) AS c FROM outbox WHERE status='failed' AND date(COALESCE(scheduled_for, created_at))=?",
                (hoy,),
            ).fetchone()
            fallidos_hoy = int(row_fail["c"]) if row_fail else 0

            # En latido viene config_status.sent_today si ya corrió hoy
            if isinstance(latido, dict) and str(latido.get("actualizado", "")).startswith(hoy):
                if latido.get("correos_hoy") is not None:
                    enviados_hoy = max(enviados_hoy, int(latido["correos_hoy"]))

            correos["enviados_hoy"] = enviados_hoy
            correos["pendientes_en_cola"] = pend_cola
            correos["fallidos_hoy"] = fallidos_hoy
            correos["por_enviar_hoy"] = max(0, tope_correos - enviados_hoy)

            # Contenido publicado hoy
            for r in conn.execute(
                "SELECT tipo, COUNT(*) AS c FROM content_queue WHERE estado='publicado' AND date(published_at)=? GROUP BY tipo",
                (hoy,),
            ):
                t = str(r["tipo"] or "")
                c = int(r["c"] or 0)
                if t in contenido["publicados_hoy"]:
                    contenido["publicados_hoy"][t] = c
                contenido["publicados_hoy_total"] += c

            # Conteo general de content_queue
            for r in conn.execute("SELECT estado, tipo, COUNT(*) AS c FROM content_queue GROUP BY estado, tipo"):
                est = str(r["estado"])
                t = str(r["tipo"])
                contenido["cola_por_estado"].setdefault(est, {})[t] = int(r["c"] or 0)

            # Listos (generado/aprobado) y borradores
            for r in conn.execute(
                "SELECT id, tipo, estado, substr(gancho,1,65) AS gancho, archivo, error_ig FROM content_queue WHERE estado IN ('generado','aprobado','borrador') ORDER BY id DESC LIMIT 12"
            ):
                item = {
                    "id": int(r["id"]),
                    "tipo": r["tipo"],
                    "estado": r["estado"],
                    "gancho": r["gancho"],
                    "error_ig": (r["error_ig"] or "")[:80],
                }
                if r["estado"] == "borrador":
                    contenido["borradores_pendientes"].append(item)
                else:
                    contenido["listos_sin_publicar"].append(item)
                if r["error_ig"]:
                    contenido["errores_ig"].append(item)

            # Gasto IA hoy
            row_cost = conn.execute(
                "SELECT COALESCE(SUM(costo_usd), 0.0) AS u FROM agent_log WHERE date(fecha)=?",
                (hoy,),
            ).fetchone()
            gasto_ia["hoy_usd"] = round(float(row_cost["u"] or 0.0), 4) if row_cost else 0.0

            # Motivo real si contenido está frenado
            restante_usd = tope_usd - gasto_ia["hoy_usd"]
            if gasto_ia["hoy_usd"] >= tope_usd:
                contenido["motivo_bloqueo"] = f"tope diario de IA alcanzado ({gasto_ia['hoy_usd']:.2f}/{tope_usd:.2f} USD)"
            elif restante_usd <= reserva_ventas:
                contenido["motivo_bloqueo"] = (
                    f"reserva protegida para ventas ({gasto_ia['hoy_usd']:.2f}/{tope_usd:.2f} USD, "
                    f"quedan {max(0.0, restante_usd):.2f} USD)"
                )

            # Respuestas y leads calientes
            for r in conn.execute(
                "SELECT sender_email, intent, substr(snippet,1,90) AS snippet, processed_at FROM processed_replies ORDER BY processed_at DESC LIMIT 5"
            ):
                if str(r["processed_at"] or "").startswith(hoy):
                    respuestas["hoy"] += 1
                respuestas["recientes"].append({
                    "email": r["sender_email"],
                    "intent": r["intent"],
                    "snippet": r["snippet"],
                    "fecha": r["processed_at"],
                })
            row_land = conn.execute("SELECT COUNT(*) AS c FROM landing_messages WHERE estado='nuevo'").fetchone()
            respuestas["landing_nuevos"] = int(row_land["c"]) if row_land else 0

            for r in conn.execute(
                "SELECT id, COALESCE(NULLIF(company,''), name) AS nombre, email, stage FROM leads WHERE stage IN ('interesado_cita','interesado','reunion_agendada') ORDER BY updated_at DESC LIMIT 5"
            ):
                respuestas["leads_interesados"].append({
                    "id": int(r["id"]),
                    "nombre": r["nombre"] or r["email"],
                    "stage": r["stage"],
                })

            # Métricas IG
            row_acc = conn.execute(
                "SELECT fecha, alcance, visitas_perfil, seguidores FROM account_metrics ORDER BY fecha DESC LIMIT 1"
            ).fetchone()
            if row_acc:
                ig_metricas["seguidores"] = int(row_acc["seguidores"] or 0)
                ig_metricas["alcance_cuenta"] = int(row_acc["alcance"] or 0)

            for r in conn.execute(
                """
                SELECT cm.pieza_id, cq.tipo, substr(cq.gancho,1,45) AS gancho, cm.alcance, cm.vistas, cm.retencion_pct
                FROM content_metrics cm
                LEFT JOIN content_queue cq ON cq.id = cm.pieza_id
                ORDER BY cm.capturado_en DESC LIMIT 4
                """
            ):
                ig_metricas["ultimos_reels"].append({
                    "id": int(r["pieza_id"]),
                    "tipo": r["tipo"] or "video",
                    "gancho": r["gancho"] or "",
                    "alcance": int(r["alcance"] or 0),
                    "vistas": int(r["vistas"] or 0),
                    "retencion_pct": r["retencion_pct"],
                })

            # Ventas
            row_v = conn.execute("SELECT COUNT(*) AS c, COALESCE(SUM(monto_cop),0) AS m FROM ventas").fetchone()
            if row_v:
                ventas_resumen["total"] = int(row_v["c"] or 0)
                ventas_resumen["monto_cop"] = int(row_v["m"] or 0)
        except Exception as exc:
            print(f"[lui_asistente DB error] {exc}", flush=True)
        finally:
            conn.close()

    mac_ok, mac_via = mac_conectado_reciente()
    uso_disco = shutil.disk_usage(PROJECT_ROOT)
    mb_libres = int(uso_disco.free / (1024 * 1024))

    return {
        "hora_actual": datetime.now().strftime("%Y-%m-%d %I:%M %p"),
        "en_ventana_horaria": en_ventana,
        "latido": {
            "activo_ahora": bool(est_oficina.get("activo_ahora")),
            "paso": latido.get("paso") or "En guardia",
            "actualizado": latido.get("actualizado") or "",
            "errores": latido.get("errores") or [],
        },
        "correos": correos,
        "contenido": contenido,
        "respuestas": respuestas,
        "gasto_ia": gasto_ia,
        "ig_metricas": ig_metricas,
        "ventas": ventas_resumen,
        "salud": {
            "bateria": est_oficina.get("bateria"),
            "mb_libres": mb_libres,
            "alerta_activa": est_oficina.get("alerta_activa"),
            "tunel_url": tunel.get("monitor_url") or tunel.get("url") or "",
            "mac_conectado": mac_ok,
            "mac_via": mac_via,
        },
    }


def construir_contexto_ia(snap: dict | None = None) -> str:
    """Resumen compacto y 100% real para pasar al modelo de chat sin inventar nada."""
    s = snap or obtener_snapshot_completo()
    c = s["correos"]
    ct = s["contenido"]
    pub = ct["publicados_hoy"]
    cuo = ct["cuotas_ig"]
    g = s["gasto_ia"]
    r = s["respuestas"]
    m = s["ig_metricas"]
    sal = s["salud"]

    bat = sal.get("bateria") or {}
    bat_txt = f"{bat.get('percentage')}% ({bat.get('temperature')}°C)" if isinstance(bat, dict) and bat.get("percentage") is not None else "sin lectura"
    alerta = sal.get("alerta_activa")
    alerta_txt = alerta.get("titulo") if isinstance(alerta, dict) else "ninguna"

    lineas = [
        f"Hora Medellín: {s['hora_actual']} | Ventana laboral: {'sí' if s['en_ventana_horaria'] else 'no'}",
        f"Latido cerebro: {'corriendo ahora' if s['latido']['activo_ahora'] else 'en guardia'} (último: {s['latido']['actualizado'] or 'sin dato'}, errores: {len(s['latido']['errores'])})",
        f"Correos hoy: {c['enviados_hoy']}/{c['tope_diario']} enviados, faltan {c['por_enviar_hoy']} de cuota, {c['pendientes_en_cola']} en cola outbox, {c['fallidos_hoy']} fallidos hoy.",
        (
            f"Instagram hoy: {ct['publicados_hoy_total']}/{ct['tope_ig_total']} publicados "
            f"(videos {pub['video']}/{cuo['video']}, carruseles {pub['carrusel']}/{cuo['carrusel']}, "
            f"historias {pub['historia']}/{cuo['historia']}, posts {pub['post']}/{cuo['post']})."
        ),
        f"Cola IG sin publicar: {len(ct['listos_sin_publicar'])} listos, {len(ct['borradores_pendientes'])} borradores, {len(ct['errores_ig'])} con error.",
        f"Estado contenido: {ct['motivo_bloqueo'] or 'activo dentro de presupuesto'}.",
        f"Gasto IA hoy: {g['hoy_usd']:.4f}/{g['tope_usd']:.2f} USD (reserva ventas: {g['reserva_ventas_usd']:.2f} USD).",
        f"Respuestas hoy: {r['hoy']} correos respondidos, {r['landing_nuevos']} mensajes landing nuevos, {len(r['leads_interesados'])} leads interesados.",
        f"IG cuenta: {m['seguidores']} seguidores, alcance {m['alcance_cuenta']}.",
        f"S5: batería {bat_txt}, {sal['mb_libres']} MB libres, alerta activa: {alerta_txt}.",
        f"Mac: {'conectado (' + sal['mac_via'] + ')' if sal['mac_conectado'] else 'desconectado o dormido'}.",
    ]
    if ct["listos_sin_publicar"]:
        ej = "; ".join(f"#{x['id']} {x['tipo']} ({x['estado']}): {x['gancho']}" for x in ct["listos_sin_publicar"][:3])
        lineas.append(f"Piezas pendientes en cola: {ej}")
    if r["leads_interesados"]:
        lds = ", ".join(f"{x['nombre']} ({x['stage']})" for x in r["leads_interesados"][:3])
        lineas.append(f"Leads interesados: {lds}")
    cola_mac = _leer_cola_mac()
    if cola_mac:
        ult = [
            f"#{j.get('id')} {j.get('tipo')} [{j.get('estado')}]: {j.get('resultado') or j.get('error') or (j.get('payload') or {}).get('consulta', '')}"
            for j in cola_mac[-2:]
        ]
        lineas.append("Últimas tareas del Mac: " + " | ".join(ult))
    return "\n".join(lineas)


def responder_consulta_directa(norm: str, snap: dict | None = None) -> str | None:
    """Respuestas directas con datos reales (0 tokens) para preguntas clave de operación."""
    s = snap or obtener_snapshot_completo()
    c = s["correos"]
    ct = s["contenido"]
    pub = ct["publicados_hoy"]
    cuo = ct["cuotas_ig"]
    r = s["respuestas"]

    pide_faltantes = any(k in norm for k in (
        "que te falta", "que falta", "pendiente", "por hacer", "que queda hoy", "que has hecho", "resumen del dia",
    ))
    pide_contenido = any(k in norm for k in (
        "reel", "reels", "post", "posts", "carrusel", "historia", "instagram", "ig ", "contenido", "publicacion",
    ))
    pide_correos = any(k in norm for k in ("correo", "correos", "email", "emails", "outbox", "ventas"))
    pide_respuestas = any(k in norm for k in ("quien respondio", "respuestas", "leads calientes", "interesado", "mensajes nuevos"))
    pide_plata = any(k in norm for k in ("presupuesto", "saldo", "gasto", "cuanto hemos gastado", "cuanto llevamos"))

    if pide_respuestas:
        msg_txt = "mensaje nuevo" if r["landing_nuevos"] == 1 else "mensajes nuevos"
        if r["leads_interesados"]:
            nombres = ", ".join(x["nombre"] for x in r["leads_interesados"][:3])
            return f"Hoy van {r['hoy']} respuestas y {r['landing_nuevos']} {msg_txt} en la landing. Los interesados activos son: {nombres}."
        return f"Hoy van {r['hoy']} respuestas por correo y {r['landing_nuevos']} {msg_txt} en la landing; sin cierres pendientes por ahora."

    if pide_plata:
        g = s["gasto_ia"]
        v = s["ventas"]
        reg_txt = "registro" if v["total"] == 1 else "registros"
        return (
            f"Hoy llevamos gastados {g['hoy_usd']:.2f} de {g['tope_usd']:.2f} dólares de IA"
            + (f"; contenido está frenado por {ct['motivo_bloqueo']}." if ct["motivo_bloqueo"] else ".")
            + (f" En ventas acumuladas hay {v['total']} {reg_txt}." if v["total"] else "")
        )

    if pide_faltantes:
        partes = [
            f"De correos van {c['enviados_hoy']} de {c['tope_diario']} hoy (faltan {c['por_enviar_hoy']} y hay {c['pendientes_en_cola']} en cola)."
        ]
        partes.append(
            f"En Instagram va {ct['publicados_hoy_total']} de {ct['tope_ig_total']} "
            f"(videos {pub['video']} de {cuo['video']}, carruseles {pub['carrusel']} de {cuo['carrusel']}, historias {pub['historia']} de {cuo['historia']})."
        )
        if ct["motivo_bloqueo"]:
            partes.append(f"Contenido está pausado hoy por {ct['motivo_bloqueo']}.")
        elif ct["listos_sin_publicar"]:
            n_listos = len(ct["listos_sin_publicar"])
            partes.append(f"Hay {n_listos} {'pieza lista' if n_listos == 1 else 'piezas listas'} esperando franja horaria.")
        return " ".join(partes)

    if pide_contenido and not any(k in norm for k in ("crea ", "haz ", "genera ", "publica ", "render")):
        partes = [
            f"En Instagram hoy va {ct['publicados_hoy_total']} de {ct['tope_ig_total']}: "
            f"{pub['video']} de {cuo['video']} videos, {pub['carrusel']} de {cuo['carrusel']} carruseles y {pub['historia']} de {cuo['historia']} historias."
        ]
        if ct["listos_sin_publicar"]:
            l_posts = sum(1 for x in ct["listos_sin_publicar"] if x["tipo"] == "post")
            l_vids = sum(1 for x in ct["listos_sin_publicar"] if x["tipo"] == "video")
            n_l = len(ct["listos_sin_publicar"])
            partes.append(
                f"En cola lista hay {n_l} {'pieza' if n_l == 1 else 'piezas'} "
                f"({l_vids} {'video' if l_vids == 1 else 'videos'}, {l_posts} {'post' if l_posts == 1 else 'posts'})."
            )
        else:
            partes.append("No hay videos ni carruseles listos en cola ahora mismo.")
        if ct["motivo_bloqueo"]:
            partes.append(f"La creación nueva está frenada por {ct['motivo_bloqueo']}.")
        return " ".join(partes)

    if pide_correos and any(k in norm for k in ("como va", "cuantos", "faltan", "estado")):
        return (
            f"Hoy se han enviado {c['enviados_hoy']} de {c['tope_diario']} correos; "
            f"faltan {c['por_enviar_hoy']} por salir y hay {c['pendientes_en_cola']} en cola, con {r['hoy']} respuestas hoy."
        )

    return None


# --- COLA REMOTA S5 <-> MAC Y ACCIONES EN VIVO ---

def _leer_cola_mac() -> list[dict]:
    datos = _leer_json(MAC_COLA_PATH, [])
    return datos if isinstance(datos, list) else []


def encolar_orden_mac(tipo: str, payload: dict, *, origen: str = "voz") -> dict:
    """Encola una orden para que el Mac la ejecute (por LAN o por túnel si estás de viaje)."""
    trabajo = {
        "id": uuid.uuid4().hex[:10],
        "tipo": tipo,
        "payload": payload,
        "origen": origen,
        "estado": "pendiente",
        "creado_en": time.time(),
        "actualizado_en": time.time(),
        "resultado": "",
        "error": "",
    }
    with _MAC_LOCK:
        cola = _leer_cola_mac()
        # Mantener últimas 30 órdenes
        cola = cola[-29:]
        cola.append(trabajo)
        _guardar_json(MAC_COLA_PATH, cola)
    return trabajo


def obtener_pendientes_mac() -> list[dict]:
    with _MAC_LOCK:
        cola = _leer_cola_mac()
        ahora = time.time()
        pendientes = []
        cambio = False
        for job in cola:
            if job.get("estado") == "pendiente":
                job["estado"] = "en_proceso"
                job["actualizado_en"] = ahora
                pendientes.append(dict(job))
                cambio = True
            elif job.get("estado") == "en_proceso" and (ahora - float(job.get("actualizado_en") or 0)) > 180:
                job["actualizado_en"] = ahora
                pendientes.append(dict(job))
                cambio = True
        if cambio:
            _guardar_json(MAC_COLA_PATH, cola)
        return pendientes


def guardar_resultado_mac(job_id: str, *, ok: bool, resultado: str = "", error: str = "") -> dict | None:
    with _MAC_LOCK:
        cola = _leer_cola_mac()
        encontrado = None
        for job in cola:
            if job.get("id") == job_id:
                job["estado"] = "completado" if ok else "error"
                job["resultado"] = resultado[:500]
                job["error"] = error[:300]
                job["actualizado_en"] = time.time()
                encontrado = dict(job)
                break
        if encontrado:
            _guardar_json(MAC_COLA_PATH, cola)
        return encontrado


def obtener_estado_job(job_id: str) -> dict | None:
    if not job_id:
        return None
    for job in _leer_cola_mac():
        if job.get("id") == job_id:
            return dict(job)
    return None


def enviar_wol_mac() -> dict:
    """Envía paquete mágico Wake-on-LAN a las interfaces del Mac en la red local."""
    enviados = []
    for mac_str in MAC_DIRECCIONES:
        hex_clean = mac_str.replace(":", "").replace("-", "")
        if len(hex_clean) != 12:
            continue
        paquete = b"\xff" * 6 + bytes.fromhex(hex_clean) * 16
        for dst in ("192.168.1.255", "255.255.255.255", "192.168.1.44"):
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                sock.sendto(paquete, (dst, 9))
                sock.close()
                enviados.append(f"{mac_str}->{dst}")
            except Exception:
                pass
    return {"ok": bool(enviados), "paquetes": len(enviados)}


def enviar_correo_archivo(ruta_archivo: Path, destinatario: str = "", nota: str = "") -> dict:
    """Envía un archivo adjunto usando la cuenta SMTP ya configurada en el S5."""
    smtp_cfg = _leer_smtp_secreto()
    host = smtp_cfg.get("SMTP_HOST", "")
    port = int(smtp_cfg.get("SMTP_PORT") or 587)
    user = smtp_cfg.get("SMTP_USER", "")
    passwd = smtp_cfg.get("SMTP_PASS", "")
    remitente = smtp_cfg.get("SMTP_FROM") or user
    destino = (destinatario or user or remitente).strip()

    if not (host and user and passwd and destino):
        return {"ok": False, "error": "Falta configuración SMTP en el S5."}
    if not ruta_archivo.is_file():
        return {"ok": False, "error": f"No existe el archivo {ruta_archivo.name}."}
    if ruta_archivo.stat().st_size > 18 * 1024 * 1024:
        return {"ok": False, "error": "El archivo supera los 18 MB para adjunto de correo."}

    msg = email.mime.multipart.MIMEMultipart()
    msg["From"] = f"{smtp_cfg.get('FROM_NAME') or 'Lui (El Socio)'} <{remitente}>"
    msg["To"] = destino
    msg["Subject"] = f"Archivo enviado por Lui: {ruta_archivo.name}"
    cuerpo = nota or f"Hola Raymond, aquí tienes el archivo {ruta_archivo.name} que me pediste desde el Mac."
    msg.attach(email.mime.text.MIMEText(cuerpo, "plain", "utf-8"))

    parte = email.mime.application.MIMEApplication(ruta_archivo.read_bytes(), Name=ruta_archivo.name)
    parte["Content-Disposition"] = f'attachment; filename="{ruta_archivo.name}"'
    msg.attach(parte)

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=25) as srv:
                srv.login(user, passwd)
                srv.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=25) as srv:
                srv.starttls()
                srv.login(user, passwd)
                srv.send_message(msg)
        return {"ok": True, "destino": destino, "archivo": ruta_archivo.name}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:180]}


def enviar_correo_puntual(destinatario: str, asunto: str, cuerpo: str) -> dict:
    """Envía un correo corto puntual solicitado en vivo por Raymond."""
    smtp_cfg = _leer_smtp_secreto()
    host = smtp_cfg.get("SMTP_HOST", "")
    port = int(smtp_cfg.get("SMTP_PORT") or 587)
    user = smtp_cfg.get("SMTP_USER", "")
    passwd = smtp_cfg.get("SMTP_PASS", "")
    remitente = smtp_cfg.get("SMTP_FROM") or user
    if not (host and user and passwd and destinatario):
        return {"ok": False, "error": "Faltan datos SMTP o destinatario."}
    msg = email.mime.text.MIMEText(cuerpo, "plain", "utf-8")
    msg["From"] = f"{smtp_cfg.get('FROM_NAME') or 'Raymond / El Socio'} <{remitente}>"
    msg["To"] = destinatario
    msg["Subject"] = asunto or "Mensaje enviado desde El Socio"
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=20) as srv:
                srv.login(user, passwd)
                srv.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as srv:
                srv.starttls()
                srv.login(user, passwd)
                srv.send_message(msg)
        return {"ok": True, "destino": destinatario}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:180]}


def _correr_script_s5(script_rel: str, args: list[str] | None = None) -> bool:
    script = PROJECT_ROOT / "scripts" / script_rel
    if not script.is_file():
        return False
    cmd = ["python3", str(script), *(args or [])]
    subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return True


def ejecutar_accion_conversacional(norm: str, texto_raw: str, snap: dict | None = None) -> dict | None:
    """Ejecuta órdenes operativas reales del S5 o del Mac sin formularios."""
    s = snap or obtener_snapshot_completo()

    # 1) Correr latido / revisar correos / insights ahora
    if any(k in norm for k in ("corre un latido", "haz un latido", "ejecuta el cerebro", "revisa correos ya", "manda los correos")):
        if s["latido"]["activo_ahora"]:
            return {"respuesta": f"Ya estoy corriendo un latido en este momento, voy en {s['latido']['paso']}.", "accion_oficina": "trabajando"}
        if _correr_script_s5("socio_cerebro.py"):
            return {"respuesta": "Listo, acabo de arrancar un latido completo ahora mismo; en un par de minutos te tengo el corte.", "accion_oficina": "trabajando"}

    if any(k in norm for k in ("actualiza metricas", "revisa metricas", "revisa insights", "trae metricas")):
        if _correr_script_s5("insights_collector.py"):
            return {"respuesta": "Perfecto, ya puse a recolectar las métricas reales de Instagram.", "accion_oficina": "trabajando"}

    # 2) Encender / despertar Mac (Wake-on-LAN)
    if any(t in norm for t in ("mac", "computador", "computadora", "pc", "equipo")) and any(
        v in norm for v in ("enciende", "prende", "despierta", "arranca")
    ):
        mac_ok, via = mac_conectado_reciente()
        if mac_ok:
            return {"respuesta": f"El Mac ya está despierto y conectado por {via}.", "accion_oficina": None}
        wol = enviar_wol_mac()
        if wol.get("ok"):
            return {
                "respuesta": "Ya mandé la señal de encendido por red al Mac. Recuerda que por Wi-Fi solo despierta si está en reposo ligero o conectado por cable; si estaba apagado del todo no arranca solo.",
                "accion_oficina": None,
            }
        return {"respuesta": "No pude enviar el paquete de encendido desde la red actual.", "accion_oficina": None}

    # 3) Aprobar o descartar piezas en content_queue
    m_pieza = re.search(r"\b(aprueba|aprobar|publica|descarta|descartar|borra)\s+(?:la\s+)?pieza\s*(?:numero\s+|n\s+|#)?(\d+)\b", norm)
    if m_pieza:
        verbo = m_pieza.group(1)
        cid = int(m_pieza.group(2))
        nuevo_estado = "descartado" if verbo.startswith(("descart", "borr")) else "aprobado"
        conn = _conectar_db()
        if conn is not None:
            try:
                row = conn.execute("SELECT id, tipo, estado FROM content_queue WHERE id=?", (cid,)).fetchone()
                if not row:
                    return {"respuesta": f"No encontré ninguna pieza con ID {cid}.", "accion_oficina": None}
                conn.execute("UPDATE content_queue SET estado=?, updated_at=datetime('now','localtime') WHERE id=?", (nuevo_estado, cid))
                conn.commit()
                return {
                    "respuesta": f"Listo, marqué la pieza {cid} ({row['tipo']}) como {nuevo_estado}.",
                    "accion_oficina": None,
                }
            finally:
                conn.close()

    # 4) Enviar correo puntual dictado ("envia un correo a X@Y.com asunto ... diciendo ...")
    m_mail_to = re.search(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", texto_raw.lower())
    if m_mail_to and any(k in norm for k in ("correo", "email", "escribele", "mandale")):
        destino = m_mail_to.group(0)
        if not any(k in norm for k in ("archivo", "documento", "video", "pdf")):
            m_cuerpo = re.search(r"(?:diciendo|mensaje|texto|que\s+diga)\s*[:,-]?\s*(.+)$", texto_raw, re.IGNORECASE)
            cuerpo = (m_cuerpo.group(1).strip() if m_cuerpo else "").strip()
            if not cuerpo:
                cuerpo = re.sub(re.escape(destino), "", texto_raw, flags=re.IGNORECASE).strip(" ,:-.")
            m_asunto = re.search(r"asunto\s*[:,-]?\s*(.+?)(?:\s+diciendo|\s+mensaje|$)", texto_raw, re.IGNORECASE)
            asunto = m_asunto.group(1).strip() if m_asunto else "Mensaje de Raymond / El Socio"
            if len(cuerpo) >= 4:
                res_mail = enviar_correo_puntual(destino, asunto, cuerpo)
                if res_mail.get("ok"):
                    return {"respuesta": f"Listo, ya envié el correo a {destino}.", "accion_oficina": "trabajando"}
                return {"respuesta": f"No pude enviar el correo a {destino}: {res_mail.get('error')}", "accion_oficina": None}

    # 5) Buscar y enviar un archivo o video grande del Mac (<=18MB al correo, >18MB al S5 con link directo)
    tiene_ext = bool(re.search(r"\.[a-z0-9]{2,5}\b", norm))
    tiene_tipo_arch = any(
        k in norm
        for k in (
            "archivo", "documento", "pdf", "video", "clip", "foto", "imagen",
            "carpeta", "presentacion", "contrato", "propuesta", "guion", "proyecto",
            "excel", "word", "zip",
        )
    )
    tiene_verbo_pedir = any(
        k in norm
        for k in (
            "manda", "envia", "trae", "busca", "pasa", "dame", "necesito",
            "consigue", "comparte", "sube", "descarga", "baja", "saca",
        )
    )
    tiene_destino_o_origen = any(k in norm for k in ("mac", "pc", "computador", "computadora", "correo", "link", "aqui"))
    pide_archivo = (tiene_ext and tiene_verbo_pedir) or (
        tiene_tipo_arch and (tiene_verbo_pedir or tiene_destino_o_origen)
    ) or (tiene_verbo_pedir and any(k in norm for k in ("del mac", "de la mac", "en el mac", "en la mac", "del pc", "de mi mac")))

    m_arch = re.search(
        r"(?:envia|enviame|envies|manda|mandame|mandes|busca|buscame|trae|traeme|pasa|pasame|pases|dame|necesito|consigue|consigueme|comparte|comparteme|sube|subeme|descarga|sacame|saca)\s+(.+?)(?:\s+(?:que\s+esta\s+en|del\s+mac|de\s+la\s+mac|en\s+el\s+mac|en\s+la\s+mac|del\s+pc|de\s+mi\s+mac|a\s+mi\s+correo|por\s+correo|por\s+link).*|$)",
        norm,
    )
    if pide_archivo and m_arch:
        consulta = m_arch.group(1).strip(" ,.!?\"'")
        consulta = re.sub(
            r"^(?:que\s+me\s+|me\s+puedes\s+|puedes\s+|por\s+favor\s+|porfa\s+)*(?:envi\w*|mand\w*|busc\w*|tra\w*|pas\w*|dame|necesito|sub\w*|descarg\w*|sac\w*)?\s*",
            "",
            consulta,
        )
        consulta = re.sub(
            r"^(?:el|la|los|las|un|una|unos|unas)\s+(?:archivos?|documentos?|pdfs?|videos?|clips?|fotos?|imagenes?|imagen|carpetas?|proyectos?)\s*(?:de|del|sobre|llamado|llamada|llamados)?\s*",
            "",
            consulta,
        )
        consulta = re.sub(
            r"\b(?:llamado|llamada|llamados|que\s+se\s+llama|del\s+mac|de\s+la\s+mac|en\s+el\s+mac|en\s+la\s+mac|del\s+pc|de\s+mi\s+mac|a\s+mi\s+correo|por\s+correo|por\s+link|por\s+favor|porfa)\b",
            " ",
            consulta,
        )
        consulta = re.sub(r"\s+", " ", consulta).strip(" ,.!?\"'")
        if len(consulta) >= 2:
            destino = m_mail_to.group(0) if m_mail_to else ""
            job = encolar_orden_mac("enviar_archivo", {"consulta": consulta, "destino": destino}, origen="asistente")
            mac_ok, _ = mac_conectado_reciente()
            if mac_ok:
                return {
                    "respuesta": f"De una. Ya le pedí al Mac que busque '{consulta}'; si pesa hasta 18 megas te llega al correo y si es más pesado te dejo el link directo aquí.",
                    "accion_oficina": "trabajando",
                    "job_id": job["id"],
                }
            return {
                "respuesta": f"Dejé la orden #{job['id']} en cola para cuando el Mac esté en línea: buscar '{consulta}' y enviártelo.",
                "accion_oficina": None,
                "job_id": job["id"],
            }

    return None

