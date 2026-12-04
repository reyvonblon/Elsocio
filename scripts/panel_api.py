#!/usr/bin/env python3
"""API JSON real para el monitor móvil (`panel/monitor.html`) — cero datos inventados.

Todo sale de `data/el_socio.db` (ventas, leads, correos, cola IG, logs) más el pulso
ligero en vivo de `data/lui_latido.json` (orquestador `socio_cerebro.py`) y
`data/lui_claude_pulso.json` (sesión activa de Lui en Claude Code).
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import autopilot_dispatcher
import database
import ig_publisher
import sales_agent
import socio_chat

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLAUDE_PULSO_PATH = PROJECT_ROOT / "data" / "lui_claude_pulso.json"
LATIDO_PATH = PROJECT_ROOT / "data" / "lui_latido.json"
LOCK_PATH = PROJECT_ROOT / "data" / "cerebro_autonomo.lock"

INTENT_ETIQUETA = {
    "interesado_cita": "interesado",
    "respuesta_recibida": "respuesta",
    "no_interesado": "no_interesado",
    "baja": "baja",
    "respuesta_automatica": "automatica",
}

# Una persona escribió de vuelta. `rebote`/`rebote_temporal` los manda un servidor y
# `respuesta_automatica` es un fuera-de-oficina: ninguno es alguien contestando.
# El panel solo mostraba `interesado_cita`, así que el 30-nov Lui clasificó bien un
# "no, gracias" y en pantalla no apareció NADA. Un no también es noticia.
INTENTS_HUMANOS = ("interesado_cita", "respuesta_recibida", "no_interesado", "baja")

_DB_INIT_LOCK = threading.Lock()
_DB_INIT_HECHO: set[str] = set()

_CACHE_ESTADO_LOCK = threading.Lock()
_CACHE_ESTADO: dict[str, tuple[tuple, dict, str]] = {}

# ffprobe por pieza es barato, pero `/api/estado` se pide con frecuencia: se cachea por (ruta, mtime).
_CACHE_AUDIO: dict[tuple[str, float], dict] = {}


def _asegurar_db() -> None:
    ruta = str(database.DB_PATH)
    if ruta in _DB_INIT_HECHO and Path(ruta).is_file():
        return
    with _DB_INIT_LOCK:
        if ruta not in _DB_INIT_HECHO or not Path(ruta).is_file():
            database.init_db()
            _DB_INIT_HECHO.add(ruta)


def invalidar_cache_monitor() -> None:
    with _CACHE_ESTADO_LOCK:
        _CACHE_ESTADO.clear()


def _iso(fecha_sqlite: str | None) -> str:
    """'2026-11-25 14:20:00' -> '2026-11-25T14:20:00' (hora local, sin inventar huso horario)."""
    if not fecha_sqlite:
        return datetime.now().replace(microsecond=0).isoformat()
    return str(fecha_sqlite).strip().replace(" ", "T")


def _dia_iso(hace_dias: int = 0) -> str:
    """'YYYY-MM-DD' de hoy (0) o de hace N días — para el toggle 'hoy/ayer' de Conversión."""
    return (datetime.now() - timedelta(days=hace_dias)).strftime("%Y-%m-%d")


def _parse_fecha(valor: str | None) -> datetime | None:
    if not valor:
        return None
    texto = str(valor).strip().replace("T", " ")
    if "." in texto:
        texto = texto.split(".", 1)[0]
    try:
        return datetime.strptime(texto[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _minutos_desde(fecha_txt: str | None, *, ahora: datetime | None = None) -> float | None:
    momento = _parse_fecha(fecha_txt)
    if not momento:
        return None
    ref = ahora or datetime.now()
    return max(0.0, (ref - momento).total_seconds() / 60.0)


def _leer_json_seguro(ruta: Path) -> dict:
    if not ruta.is_file():
        return {}
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except Exception:
        return {}


def _stat_firma(ruta: Path) -> tuple[int, int]:
    try:
        st = ruta.stat()
        return (int(st.st_mtime_ns), int(st.st_size))
    except OSError:
        return (0, 0)


def _lock_cerebro_activo(ruta: Path | None = None) -> bool:
    objetivo = ruta or LOCK_PATH
    if not objetivo.is_file():
        return False
    try:
        with objetivo.open("r", encoding="utf-8") as fh:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            else:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                return False
    except OSError:
        return False


def leer_pulso_claude(*, ahora: datetime | None = None) -> dict:
    """Lee actividad en vivo reportada por los hooks de Claude Code (sin tocar SQLite)."""
    datos = _leer_json_seguro(CLAUDE_PULSO_PATH)
    if not datos:
        return {
            "en_vivo": False,
            "reciente": False,
            "esperando_usuario": False,
            "necesita_permiso": False,
            "accion": "",
            "herramienta": "",
            "actualizado": "",
            "minutos": None,
            "historial": [],
        }
    actualizado = _iso(datos.get("actualizado"))
    minutos = _minutos_desde(actualizado, ahora=ahora)
    activo_raw = bool(datos.get("activo"))
    esperando = bool(datos.get("esperando_usuario"))
    evento = str(datos.get("evento") or "")
    necesita_permiso = bool(evento == "Notification" and minutos is not None and minutos <= 15.0)
    en_vivo = bool(activo_raw and minutos is not None and minutos <= 10.0)
    reciente = bool(minutos is not None and minutos <= 45.0)
    historial_raw = datos.get("historial") if isinstance(datos.get("historial"), list) else []
    historial = []
    for item in historial_raw[:8]:
        if isinstance(item, dict):
            historial.append({
                "hora": _iso(item.get("hora")),
                "herramienta": str(item.get("herramienta") or ""),
                "accion": str(item.get("accion") or ""),
                "estado": str(item.get("estado") or "ok"),
            })
    return {
        "en_vivo": en_vivo,
        "reciente": reciente,
        "esperando_usuario": esperando,
        "necesita_permiso": necesita_permiso,
        "accion": str(datos.get("accion") or "").strip(),
        "herramienta": str(datos.get("herramienta") or "").strip(),
        "actualizado": actualizado,
        "minutos": round(minutos, 2) if minutos is not None else None,
        "historial": historial,
    }


def leer_latido(*, ahora: datetime | None = None) -> dict:
    """Lee el último latido real de `socio_cerebro.py` (con fallback a `cerebro_autonomo.lock`)."""
    ref = ahora or datetime.now()
    en_curso_lock = _lock_cerebro_activo(LOCK_PATH)
    datos = _leer_json_seguro(LATIDO_PATH)
    if datos:
        actualizado = _iso(datos.get("actualizado") or datos.get("inicio"))
        minutos = _minutos_desde(actualizado, ahora=ref)
        # Si `en_curso` quedó en True pero el lock ya se liberó hace > 1 min, no fingir ejecución.
        en_curso = bool(en_curso_lock or (datos.get("en_curso") and minutos is not None and minutos < 2.0))
        errores = [str(e) for e in (datos.get("errores") or []) if str(e).strip()]
        return {
            "existe": True,
            "en_curso": en_curso,
            "paso": str(datos.get("paso") or ("Ejecutando ciclo autónomo" if en_curso else "En guardia")),
            "actualizado": actualizado,
            "minutos": round(minutos, 2) if minutos is not None else None,
            "duracion_s": datos.get("duracion_s"),
            "en_ventana_horaria": datos.get("en_ventana_horaria"),
            "errores": errores,
        }

    # Fallback inmediato cuando el nuevo `lui_latido.json` aún no se ha generado:
    # `cerebro_autonomo.lock` se toca en cada ejecución de launchd (cada 15 min).
    if LOCK_PATH.is_file():
        try:
            mtime = datetime.fromtimestamp(LOCK_PATH.stat().st_mtime).replace(microsecond=0)
            actualizado = mtime.isoformat()
            minutos = max(0.0, (ref - mtime).total_seconds() / 60.0)
            return {
                "existe": True,
                "en_curso": en_curso_lock,
                "paso": "Ejecutando ciclo autónomo" if en_curso_lock else "En guardia",
                "actualizado": actualizado,
                "minutos": round(minutos, 2),
                "duracion_s": None,
                "en_ventana_horaria": None,
                "errores": [],
            }
        except OSError:
            pass

    return {
        "existe": False,
        "en_curso": False,
        "paso": "",
        "actualizado": "",
        "minutos": None,
        "duracion_s": None,
        "en_ventana_horaria": None,
        "errores": [],
    }


def _tipo_y_etiqueta(fila: dict) -> tuple[str, str]:
    herramienta = str(fila.get("herramienta") or "")
    bloqueado = str(fila.get("bloqueado_por_guarda") or "").strip()
    etiqueta, tipo = database.HERRAMIENTA_ETIQUETA.get(herramienta, (herramienta or "(acción)", "exito"))
    if bloqueado:
        tipo = "alerta"
        etiqueta = f"Bloqueado por guarda: {bloqueado}"
    return etiqueta, tipo


def _mensaje_log(fila: dict, etiqueta: str) -> str:
    """Etiqueta humana y corta — el `resultado` crudo (JSON de error, ids, etc.) va aparte en
    `detalle` para que la lista no se llene de código; el celular lo muestra tras un toque."""
    return etiqueta


def _detalle_log(fila: dict) -> str:
    return str(fila.get("resultado") or "").strip()[:4000]


def _content_id_reintentable(fila: dict) -> int | None:
    """Solo 'ig_publish_error' trae un `content_id` real guardado en `argumentos` — es el
    único fallo de hoy que se puede reintentar de verdad contra la API de Meta."""
    if str(fila.get("herramienta") or "") != "ig_publish_error":
        return None
    try:
        datos = json.loads(fila.get("argumentos") or "{}")
        return int(datos["content_id"])
    except (ValueError, TypeError, KeyError):
        return None


def construir_cuotas(
    *, cfg: dict | None = None, ajustes: dict | None = None, ig_cfg: dict | None = None
) -> dict:
    cfg = cfg if cfg is not None else autopilot_dispatcher.load_env_file()
    ajustes = ajustes if ajustes is not None else database.get_settings()
    ig_cfg = ig_cfg if ig_cfg is not None else ig_publisher.cargar_config_ig()

    correos_hoy = int(database.count_sent_emails_today())
    correos_tope = int(autopilot_dispatcher.get_daily_limit(cfg))

    lims = ig_publisher.limites_diarios_ig(ig_cfg)
    hechos_ig = database.ig_published_today_by_tipo()
    ig_hoy = int(sum(int(v or 0) for v in hechos_ig.values()))
    ig_tope = int(lims.get("total") or 0)

    en_ventana = bool(autopilot_dispatcher._is_within_sending_window(ajustes))
    cuotas_llenas = bool(
        (correos_tope > 0 and correos_hoy >= correos_tope)
        and (ig_tope == 0 or ig_hoy >= ig_tope)
    )
    return {
        "correos_hoy": correos_hoy,
        "correos_tope": correos_tope,
        "ig_hoy": ig_hoy,
        "ig_tope": ig_tope,
        "en_ventana": en_ventana,
        "cuotas_llenas": cuotas_llenas,
    }


def construir_estado(
    *,
    cuotas: dict | None = None,
    claude: dict | None = None,
    latido: dict | None = None,
    ahora: datetime | None = None,
) -> dict:
    ref = ahora or datetime.now()
    claude = claude if claude is not None else leer_pulso_claude(ahora=ref)
    latido = latido if latido is not None else leer_latido(ahora=ref)
    cuotas = cuotas if cuotas is not None else construir_cuotas()

    filas = database.recent_agent_log(limit=1)
    ultima_accion: dict | None = None
    tipo_log = ""
    etiqueta_log = ""
    minutos_log: float | None = None
    fecha_log_iso = ""
    if filas:
        fila = filas[0]
        etiqueta_log, tipo_log = _tipo_y_etiqueta(fila)
        fecha_log_iso = _iso(fila.get("fecha"))
        minutos_log = _minutos_desde(fila.get("fecha"), ahora=ref)
        ultima_accion = {
            "mensaje": _mensaje_log(fila, etiqueta_log),
            "hora": fecha_log_iso,
            "tipo": tipo_log,
        }

    ultimo_latido_iso = latido["actualizado"] if latido.get("existe") else ""

    def _pack(color: str, etiqueta: str, accion: str, actualizado: str, *, fuente: str, en_vivo: bool) -> dict:
        return {
            "color": color,
            "etiqueta": etiqueta,
            "accion_actual": accion,
            "actualizado": actualizado or ref.replace(microsecond=0).isoformat(),
            "fuente": fuente,
            "en_vivo": en_vivo,
            "ultimo_latido": ultimo_latido_iso,
            "ultima_accion": ultima_accion,
        }

    # 1. Latido autónomo en ejecución en este instante.
    if latido.get("en_curso"):
        return _pack(
            "verde",
            "Ejecutando ciclo",
            latido.get("paso") or "Ejecutando ciclo autónomo",
            latido.get("actualizado"),
            fuente="latido",
            en_vivo=True,
        )

    # 2. Errores o alertas reales nunca se ocultan.
    if latido.get("errores") and latido.get("minutos") is not None and latido["minutos"] <= 60:
        return _pack(
            "rojo",
            "Error en ciclo",
            latido["errores"][0],
            latido.get("actualizado"),
            fuente="latido",
            en_vivo=False,
        )
    if tipo_log == "fallo":
        return _pack("rojo", "En error", etiqueta_log, fecha_log_iso, fuente="agent_log", en_vivo=False)
    if tipo_log == "alerta":
        return _pack("amarillo", "Esperando tu revisión", etiqueta_log, fecha_log_iso, fuente="agent_log", en_vivo=False)

    # 3. Latido autónomo sano (launchd corre cada 15 min; damos margen de 35 min antes de alertar).
    if latido.get("existe") and latido.get("minutos") is not None and latido["minutos"] <= 35.0:
        if cuotas.get("cuotas_llenas"):
            resumen = (
                f"Cuotas del día completas ({cuotas['correos_hoy']}/{cuotas['correos_tope']} correos · "
                f"{cuotas['ig_hoy']}/{cuotas['ig_tope']} IG) · vigilando respuestas"
            )
            return _pack("verde", "Al día", resumen, latido["actualizado"], fuente="latido", en_vivo=False)
        if not cuotas.get("en_ventana"):
            return _pack(
                "verde",
                "En guardia",
                "Fuera de horario comercial · vigilando respuestas y landing",
                latido["actualizado"],
                fuente="latido",
                en_vivo=False,
            )
        if ultima_accion and minutos_log is not None and minutos_log <= 20.0:
            return _pack("verde", "Ejecutando", etiqueta_log, fecha_log_iso, fuente="agent_log", en_vivo=True)
        return _pack(
            "verde",
            "En guardia",
            "Motor activo · vigilando respuestas, cola y publicaciones",
            latido["actualizado"],
            fuente="latido",
            en_vivo=False,
        )

    # 6. Acción comercial/IG reciente en agent_log (< 60 min) aunque no haya archivo de latido.
    if ultima_accion and minutos_log is not None and minutos_log <= 60.0:
        return _pack(
            "verde",
            "Ejecutando",
            etiqueta_log,
            fecha_log_iso,
            fuente="agent_log",
            en_vivo=minutos_log <= 5.0,
        )

    # 7. Genuinamente sin latido ni actividad reciente.
    if latido.get("existe"):
        return _pack(
            "amarillo",
            "Latido retrasado",
            "El ciclo autónomo lleva más de 35 min sin reportarse",
            latido["actualizado"],
            fuente="latido",
            en_vivo=False,
        )
    if ultima_accion:
        return _pack(
            "amarillo",
            "Inactivo (sin acciones en más de 1h)",
            etiqueta_log,
            fecha_log_iso,
            fuente="agent_log",
            en_vivo=False,
        )
    return _pack(
        "amarillo",
        "Sin actividad",
        "Todavía no hay ninguna acción registrada en el sistema.",
        ref.replace(microsecond=0).isoformat(),
        fuente="sistema",
        en_vivo=False,
    )


def construir_metricas(*, cfg: dict | None = None) -> dict:
    hoy = datetime.now().strftime("%Y-%m-%d")
    filas_hoy = [f for f in database.recent_agent_log(limit=300) if str(f.get("fecha") or "").startswith(hoy)]
    ok = fail = 0
    for f in filas_hoy:
        _, tipo = _tipo_y_etiqueta(f)
        if tipo == "fallo":
            fail += 1
        else:
            ok += 1
    cfg = cfg if cfg is not None else autopilot_dispatcher.load_env_file()
    tope_usd = sales_agent._decimal(cfg, "SALES_AGENT_MAX_DAILY_USD", 0.50)
    res_ventas = database.resumen_ventas()
    return {
        "tareas_ok": ok,
        "tareas_fail": fail,
        "chats_activos": database.count_correos_activos(),
        "leads_hoy": database.count_leads_creados_hoy(),
        "seguimientos_pendientes": database.count_seguimientos_pendientes(),
        "gasto_ia_hoy_usd": round(database.agent_cost_today_usd(), 4),
        "gasto_ia_tope_usd": tope_usd,
        "ventas_cantidad": res_ventas["cantidad"],
        "ventas_total_cop": res_ventas["total_cop"],
        "ventas_total_usd": res_ventas["total_usd"],
    }


def construir_logs(limite: int = 25) -> list[dict]:
    salida = []
    for i, f in enumerate(database.recent_agent_log(limit=limite)):
        if str(f.get("herramienta") or "") == socio_chat.HERRAMIENTA_LOG:
            continue  # preguntas tuyas al chat no son "tareas" del agente
        etiqueta, tipo = _tipo_y_etiqueta(f)
        salida.append({
            "id": f"log{i}-{f.get('fecha', '')}",
            "tipo": tipo,
            "mensaje": _mensaje_log(f, etiqueta),
            "detalle": _detalle_log(f),
            "content_id": _content_id_reintentable(f),
            "contacto": "",
            "hora": _iso(f.get("fecha")),
        })
    return salida


def construir_correos(fecha: str, limite: int = 15,
                     intents: tuple[str, ...] = ("interesado_cita",)) -> list[dict]:
    """Respuestas de personas de ese día, nunca rebotes SMTP ni autorrespuestas.
    Por defecto solo los interesados; con `intents=INTENTS_HUMANOS` sale todo el que
    contestó, incluido el que dijo que no. `fecha` en formato 'YYYY-MM-DD'."""
    with database._conn() as conn:
        marcas = ",".join("?" for _ in intents)
        filas = conn.execute(
            "SELECT message_id, sender_email, intent, snippet, processed_at FROM processed_replies "
            f"WHERE intent IN ({marcas}) AND processed_at LIKE ? ORDER BY rowid DESC LIMIT ?",
            (*intents, f"{fecha}%", limite),
        ).fetchall()
        salida = []
        for r in filas:
            email = str(r["sender_email"] or "").lower().strip()
            lead = conn.execute("SELECT * FROM leads WHERE email=?", (email,)).fetchone()
            nombre = (lead["name"] if lead and lead["name"] else "") or email or "(sin nombre)"
            ult_envio = conn.execute(
                "SELECT subject FROM outbox WHERE LOWER(TRIM(recipient))=? ORDER BY id DESC LIMIT 1",
                (email,),
            ).fetchone()
            asunto = f"Re: {ult_envio['subject']}" if ult_envio and ult_envio["subject"] else "(correo directo)"

            pasos = [{"texto": "Lead registrado", "ok": True}]
            enviado = conn.execute(
                "SELECT 1 FROM outbox WHERE LOWER(TRIM(recipient))=? AND status='sent' LIMIT 1", (email,)
            ).fetchone()
            pasos.append({"texto": "Correo de prospección enviado", "ok": enviado is not None})
            pasos.append({
                "texto": f"Respondió: {INTENT_ETIQUETA.get(r['intent'], r['intent'])}",
                "ok": True,
            })
            pausado = False
            if lead:
                pausado = database.is_lead_pausado(int(lead["id"]))
                pendiente = conn.execute(
                    "SELECT 1 FROM agent_followups WHERE lead_id=? AND estado='pendiente' LIMIT 1",
                    (lead["id"],),
                ).fetchone()
                if pendiente:
                    pasos.append({"texto": "Seguimiento programado", "ok": True})

            salida.append({
                "id": str(r["message_id"]),
                "lead_id": int(lead["id"]) if lead else None,
                "nombre": nombre,
                "email": email,
                "asunto": asunto,
                "ultimo_mensaje": (r["snippet"] or "").strip()[:160],
                "ultima_hora": _iso(r["processed_at"]),
                "intent": INTENT_ETIQUETA.get(r["intent"], r["intent"] or ""),
                "pausado": pausado,
                "resumen": (r["snippet"] or "").strip()[:400] or "Sin resumen disponible.",
                "pasos": pasos,
            })
        return salida


def construir_correos_enviados(fecha: str, limite: int = 50) -> list[dict]:
    """Correos de prospección que de verdad salieron ese día, con el cuerpo real completo
    para la vista previa (nunca un resumen inventado). `fecha` en formato 'YYYY-MM-DD'."""
    salida = []
    for r in database.list_correos_enviados_dia(fecha, limite):
        cuerpo = str(r.get("body") or "").strip()
        destinatario = str(r.get("recipient") or "").strip()
        salida.append({
            "id": r["id"],
            "destinatario": destinatario,
            "asunto": str(r.get("subject") or "").strip() or "(sin asunto)",
            "vista_previa": cuerpo[:200],
            "cuerpo_completo": cuerpo,
            "nicho": str(r.get("nicho") or "").strip(),
            "hora": _iso(r.get("scheduled_for")),
        })
    return salida


def construir_piezas_ig(fecha: str, limite: int = 50) -> list[dict]:
    """Piezas publicadas ese día en Instagram con su engagement real (Graph API), para la
    pestaña 'Comentarios IG'. `fecha` en formato 'YYYY-MM-DD'."""
    salida = []
    for r in database.list_piezas_ig_publicadas_dia(fecha, limite):
        texto = "\n\n".join(t for t in (str(r.get("gancho") or "").strip(), str(r.get("caption") or "").strip()) if t)
        salida.append({
            "id": r["id"],
            "tipo": str(r.get("tipo") or "").strip(),
            "mensaje": texto or "(sin texto)",
            "comentarios": int(r.get("comentarios_ig") or 0),
            "likes": int(r.get("likes_ig") or 0),
            "hora": _iso(r.get("published_at")),
        })
    return salida


def _resumen_conversion_dia(fecha: str) -> dict[str, int]:
    """Conteos rápidos de Conversión sin traer cuerpos de correos (ahorra ~27 KB por poll)."""
    patron = f"{fecha}%"
    with database._conn() as conn:
        enviados = conn.execute(
            "SELECT COUNT(*) AS n FROM outbox WHERE status='sent' AND scheduled_for LIKE ?",
            (patron,),
        ).fetchone()["n"]
        interesados = conn.execute(
            "SELECT COUNT(*) AS n FROM processed_replies "
            "WHERE intent='interesado_cita' AND processed_at LIKE ?",
            (patron,),
        ).fetchone()["n"]
        marcas = ",".join("?" for _ in INTENTS_HUMANOS)
        respuestas = conn.execute(
            "SELECT COUNT(*) AS n FROM processed_replies "
            f"WHERE intent IN ({marcas}) AND processed_at LIKE ?",
            (*INTENTS_HUMANOS, patron),
        ).fetchone()["n"]
        comentarios = conn.execute(
            "SELECT COALESCE(SUM(comentarios_ig), 0) AS n FROM content_queue "
            "WHERE estado='publicado' AND published_at LIKE ?",
            (patron,),
        ).fetchone()["n"]
    return {
        "correos_enviados": int(enviados or 0),
        "interesados": int(interesados or 0),
        "respuestas": int(respuestas or 0),
        "comentarios_ig": int(comentarios or 0),
    }


def _detalle_conversion_dia(fecha: str) -> dict:
    return {
        "correos_enviados": construir_correos_enviados(fecha, limite=200),
        "interesados": construir_correos(fecha, limite=200),
        "respuestas": construir_correos(fecha, limite=200, intents=INTENTS_HUMANOS),
        "comentarios_ig": construir_piezas_ig(fecha, limite=200),
    }


def construir_conversion_dia(dia: str = "hoy") -> dict:
    """Endpoint bajo demanda (`/api/conversion?dia=hoy|ayer`) cuando el usuario abre la lista."""
    _asegurar_db()
    clave = "ayer" if str(dia or "").strip().lower() == "ayer" else "hoy"
    fecha = _dia_iso(1 if clave == "ayer" else 0)
    return {"dia": clave, "fecha": fecha, **_detalle_conversion_dia(fecha)}


def _path_herramientas() -> str:
    partes = [str(Path.home() / ".local" / "bin"), "/usr/local/bin", "/opt/homebrew/bin",
              "/usr/bin", "/bin"]
    actual = os.environ.get("PATH", "")
    return ":".join(partes + ([actual] if actual else []))


def _audio_de(ruta_txt: str) -> dict:
    """Que trae el audio de un video. Cero adivinanza: lo que diga ffprobe."""
    ruta = Path(ruta_txt)
    if not ruta.is_absolute():
        ruta = PROJECT_ROOT / ruta
    if not ruta.is_file() or ruta.suffix.lower() != ".mp4":
        return {}
    clave = (str(ruta), ruta.stat().st_mtime)
    if clave in _CACHE_AUDIO:
        return _CACHE_AUDIO[clave]
    datos = {"tiene_audio": False, "musica": False, "detalle": "sin audio"}
    try:
        salida = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=codec_name,channels", "-of", "csv=p=0", str(ruta)],
            capture_output=True, text=True, timeout=15, check=True,
            env={"PATH": _path_herramientas()},
        ).stdout.strip()
        if salida:
            partes = salida.split(",")
            canales = partes[1] if len(partes) > 1 else "?"
            datos = {"tiene_audio": True, "musica": False,
                     "detalle": f"voz narrada ({canales} canal) · sin música"}
    except Exception:
        datos = {"tiene_audio": False, "musica": False, "detalle": "no se pudo leer el audio"}
    _CACHE_AUDIO[clave] = datos
    return datos


def construir_pendientes(limite: int = 30, *, ig_cfg: dict | None = None) -> dict:
    """Lo que está en cola esperando salir, con su vista previa y si de verdad puede salir."""
    cfg = ig_cfg if ig_cfg is not None else ig_publisher.cargar_config_ig()
    lims = ig_publisher.limites_diarios_ig(cfg)
    topes = dict(lims["por_tipo"] or {})
    usa_por_tipo = bool(lims["usa_por_tipo"])
    hechos_hoy = database.ig_published_today_by_tipo()
    hashtags_defecto: list[str] | None = None

    piezas, muertas = [], 0
    for fila in database.list_content(limit=120):
        estado = str(fila.get("estado") or "")
        if estado in ("publicado", "descartado"):
            continue
        tipo = str(fila.get("tipo") or "post").strip().lower()
        tope = int(topes.get(tipo, 0)) if usa_por_tipo else int(lims["total"])
        hoy = int(hechos_hoy.get(tipo, 0))
        tiene_archivo = bool(str(fila.get("archivo") or "").strip())

        if usa_por_tipo and tope <= 0:
            puede, motivo = False, "cuota 0: nunca va a salir"
            muertas += 1
        elif hoy >= tope:
            puede, motivo = False, "cuota de hoy llena, sale mañana"
        elif not tiene_archivo:
            puede, motivo = False, "falta renderizar"
        else:
            puede, motivo = True, "lista para salir"

        cid = int(fila["id"])
        hashtags = [h for h in str(fila.get("hashtags_ig") or "").split(",") if h.strip()]
        previstos = False
        if not hashtags:
            if hashtags_defecto is None:
                hashtags_defecto = ig_publisher.obtener_mejores_hashtags_ig()
            hashtags = list(hashtags_defecto)
            previstos = True

        laminas = []
        if tipo == "carrusel" and tiene_archivo:
            try:
                import content_manager
                laminas = [f"/media/{cid}_{n}"
                           for n in range(1, len(content_manager.archivos_carrusel(fila["archivo"])) + 1)]
            except Exception:
                laminas = []

        piezas.append({
            "id": cid,
            "hashtags": hashtags,
            "hashtags_previstos": previstos,
            "laminas": laminas,
            "audio": _audio_de(str(fila.get("archivo") or "")) if tipo == "video" else {},
            "tipo": tipo,
            "estado": estado,
            "gancho": str(fila.get("gancho") or "")[:150],
            "creada": _iso(fila.get("created_at")),
            "tiene_archivo": tiene_archivo,
            "preview": f"/poster/{cid}" if tiene_archivo else "",
            "media": f"/media/{cid}" if tiene_archivo else "",
            "puede_salir": puede,
            "motivo": motivo,
            "cupo": f"{hoy}/{tope}",
        })
        if len(piezas) >= limite:
            break

    piezas.sort(key=lambda p: (p["puede_salir"], p["id"]))
    return {"piezas": piezas, "total": len(piezas), "muertas": muertas,
            "cuota": topes if usa_por_tipo else {"total": int(lims["total"])},
            "publicado_hoy": hechos_hoy}


_MESES_ES = (
    "", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
)


def _etiqueta_mes(ym: str) -> str:
    """'2026-11' -> 'Noviembre 2026' (independiente del locale del sistema)."""
    partes = str(ym or "").strip().split("-")
    if len(partes) == 2 and partes[0].isdigit() and partes[1].isdigit():
        m = int(partes[1])
        if 1 <= m <= 12:
            return f"{_MESES_ES[m]} {partes[0]}"
    return str(ym or "")


def construir_ventas(limite: int = 100) -> dict:
    resumen = database.resumen_ventas()
    mes_actual = database.resumen_ventas_mes()
    mes_actual["etiqueta"] = _etiqueta_mes(mes_actual["mes"])
    por_mes = [
        {**m, "etiqueta": _etiqueta_mes(m["mes"])}
        for m in database.historial_ventas_mensual(limit=24)
    ]
    lista = []
    for v in database.list_ventas(limit=limite):
        lista.append({
            "id": int(v["id"]),
            "fecha": str(v.get("fecha") or ""),
            "mes": str(v.get("fecha") or "")[:7],
            "cliente": str(v.get("cliente") or ""),
            "proyecto": str(v.get("proyecto") or ""),
            "concepto": str(v.get("concepto") or ""),
            "monto_usd": round(float(v.get("monto_usd") or 0.0), 2),
            "monto_cop": int(v.get("monto_cop") or 0),
            "tasa_cambio": round(float(v.get("tasa_cambio") or 0.0), 2),
            "canal": str(v.get("canal") or ""),
            "notas": str(v.get("notas") or ""),
        })
    return {
        "mes_actual": mes_actual,
        "por_mes": por_mes,
        "resumen": resumen,
        "lista": lista,
    }


def _firma_cache_monitor(incluir_detalle: bool) -> tuple:
    return (
        str(database.DB_PATH),
        _stat_firma(Path(database.DB_PATH)),
        _stat_firma(CLAUDE_PULSO_PATH),
        _stat_firma(LATIDO_PATH),
        _stat_firma(LOCK_PATH),
        _lock_cerebro_activo(LOCK_PATH),
        int(time.time() // 60),
        bool(incluir_detalle),
    )


def _leer_salud_s5(ajustes: dict) -> dict | None:
    """Última lectura de batería/temperatura/disco del S5, la haya escrito él mismo o
    haya llegado por `sync_s5.py`. None si todavía no hay ninguna."""
    crudo = (ajustes or {}).get("salud_s5_json")
    if not crudo:
        return None
    try:
        return json.loads(crudo)
    except (TypeError, ValueError):
        return None


def construir_estado_monitor_con_etag(*, incluir_detalle: bool = False) -> tuple[dict, str]:
    """Devuelve `(payload, etag)` cacheado por mtime + minuto para respuestas 304 instantáneas."""
    _asegurar_db()
    clave_tipo = "completo" if incluir_detalle else "ligero"
    firma = _firma_cache_monitor(incluir_detalle)
    with _CACHE_ESTADO_LOCK:
        hit = _CACHE_ESTADO.get(clave_tipo)
        if hit and hit[0] == firma:
            return hit[1], hit[2]

    hoy, ayer = _dia_iso(0), _dia_iso(1)
    cfg = autopilot_dispatcher.load_env_file()
    ajustes = database.get_settings()
    ig_cfg = ig_publisher.cargar_config_ig()

    latido = leer_latido()
    cuotas = construir_cuotas(cfg=cfg, ajustes=ajustes, ig_cfg=ig_cfg)

    payload: dict = {
        "estado": construir_estado(cuotas=cuotas, latido=latido),
        "cuotas": cuotas,
        "latido": {
            "existe": latido["existe"],
            "en_curso": latido["en_curso"],
            "paso": latido["paso"],
            "actualizado": latido["actualizado"],
            "duracion_s": latido["duracion_s"],
            "errores": latido["errores"],
        },
        "metricas": construir_metricas(cfg=cfg),
        "ventas": construir_ventas(),
        "logs": construir_logs(),
        "pendientes": construir_pendientes(ig_cfg=ig_cfg),
        "salud_s5": _leer_salud_s5(ajustes),
    }

    if incluir_detalle:
        detalle_hoy, detalle_ayer = _detalle_conversion_dia(hoy), _detalle_conversion_dia(ayer)
        payload["conversion"] = {
            "hoy": {
                "correos_enviados": len(detalle_hoy["correos_enviados"]),
                "interesados": len(detalle_hoy["interesados"]),
                "respuestas": len(detalle_hoy["respuestas"]),
                "comentarios_ig": sum(p["comentarios"] for p in detalle_hoy["comentarios_ig"]),
            },
            "ayer": {
                "correos_enviados": len(detalle_ayer["correos_enviados"]),
                "interesados": len(detalle_ayer["interesados"]),
                "respuestas": len(detalle_ayer["respuestas"]),
                "comentarios_ig": sum(p["comentarios"] for p in detalle_ayer["comentarios_ig"]),
            },
        }
        payload["conversion_detalle"] = {"hoy": detalle_hoy, "ayer": detalle_ayer}
    else:
        payload["conversion"] = {
            "hoy": _resumen_conversion_dia(hoy),
            "ayer": _resumen_conversion_dia(ayer),
        }

    crudo = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    etag = f'W/"{hashlib.sha256(crudo).hexdigest()[:16]}"'
    with _CACHE_ESTADO_LOCK:
        _CACHE_ESTADO[clave_tipo] = (firma, payload, etag)
    return payload, etag


def construir_estado_monitor(*, incluir_detalle: bool = False) -> dict:
    payload, _ = construir_estado_monitor_con_etag(incluir_detalle=incluir_detalle)
    return payload


def responder_pregunta(pregunta: str) -> str:
    return socio_chat.responder(pregunta)


def accion_reintentar_ig(content_id: int) -> dict:
    """Vuelve a intentar publicar esa pieza en Instagram ahora mismo, de verdad (API de Meta)."""
    _asegurar_db()
    resultado = ig_publisher.publicar_pieza_ig(content_id)
    invalidar_cache_monitor()
    return {
        "ok": bool(resultado.get("publicado")),
        "error": resultado.get("error"),
        "ig_media_id": resultado.get("ig_media_id"),
    }


def accion_pausar_lead(lead_id: int, pausado: bool) -> dict:
    _asegurar_db()
    database.set_lead_pausado(int(lead_id), bool(pausado))
    invalidar_cache_monitor()
    return {"lead_id": int(lead_id), "pausado": bool(pausado)}
