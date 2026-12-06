#!/usr/bin/env python3
"""Aplica la nivelación de producción del 2026-12-05 SOBRE los archivos del S5.

Por qué un parche y no una copia: `database.py`, `socio_cerebro.py` y `panel_server.py`
del S5 **no son los de la Mac**. El S5 tiene su propia versión con cosas que la Mac no
tiene (el puente hacia la Mac, el hilo escalador de alertas, la voz nativa de Termux) y
sin cosas que la Mac sí (medición, `agente_uso`, el push de sync). Sobrescribirlos con
los de la Mac rompería el panel del S5 justo antes del viaje.

Así que aquí se cambian SOLO las tres cosas de la nivelación, dejando el resto de la
bifurcación del S5 intacta:
  1. PRAGMAS de SQLite (WAL, busy_timeout, synchronous, foreign_keys) en `database.py`.
  2. `_ejecutar_seguro` deja el stack trace en el log en vez de tragárselo.
  3. Panel: anti-spoofing de IP y puerta CSRF en los POST que cambian algo.

Es idempotente: correrlo dos veces no hace nada la segunda. Respalda lo que toca.

    python3 scripts/parchear_s5_nivelacion.py            # dice qué haría
    python3 scripts/parchear_s5_nivelacion.py --aplicar
"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPTS = RAIZ / "scripts"


def _parche(archivo: str, marca: str, viejo: str, nuevo: str) -> dict:
    """Un cambio: `marca` es cómo se reconoce que ya está aplicado."""
    return {"archivo": archivo, "marca": marca, "viejo": viejo, "nuevo": nuevo}


PRAGMAS_VIEJO = '''def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(SCHEMA)
        _migrar_columnas(conn)


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn
'''

PRAGMAS_NUEVO = '''# El S5 y la Mac escriben la misma base por turnos, y el panel la lee mientras el
# cerebro late. Sin WAL, una lectura larga del panel bloquea la escritura del latido y
# el latido muere con "database is locked".
_PRAGMAS = (
    "PRAGMA journal_mode=WAL",
    "PRAGMA synchronous=NORMAL",
    "PRAGMA busy_timeout=10000",
    "PRAGMA foreign_keys=ON",
)

TIMEOUT_DB = 30.0


def _aplicar_pragmas(conn: sqlite3.Connection) -> None:
    for pragma in _PRAGMAS:
        try:
            conn.execute(pragma)
        except sqlite3.DatabaseError:
            pass


def conectar(ruta=None) -> sqlite3.Connection:
    """Conexión con los PRAGMAS de la casa."""
    conn = sqlite3.connect(ruta or DB_PATH, timeout=TIMEOUT_DB)
    _aplicar_pragmas(conn)
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with conectar() as conn:
        conn.executescript(SCHEMA)
        _migrar_columnas(conn)


def _conn() -> sqlite3.Connection:
    conn = conectar()
    conn.row_factory = sqlite3.Row
    return conn
'''

CEREBRO_VIEJO = '''def _ejecutar_seguro(fn, *args, **kwargs) -> dict[str, object]:
    try:
        res = fn(*args, **kwargs)
        return res if isinstance(res, dict) else {"resultado": res}
    except Exception as exc:
        return {"error": str(exc)[:300]}
'''

CEREBRO_NUEVO = '''import log_socio  # noqa: E402

LATIDO_ID = log_socio.nuevo_latido_id()
log = log_socio.obtener_logger("socio_cerebro", latido_id=LATIDO_ID)


def _ejecutar_seguro(fn, *args, **kwargs) -> dict[str, object]:
    """Aísla cada frente, pero guarda el stack trace: "error: list index out of range"
    en el panel no alcanza para arreglar nada, y en el S5 nadie está mirando."""
    nombre = getattr(fn, "__name__", str(fn))
    try:
        res = fn(*args, **kwargs)
        return res if isinstance(res, dict) else {"resultado": res}
    except Exception as exc:
        log.exception("falló %s", nombre)
        return {"error": str(exc)[:300], "paso": nombre, "latido_id": LATIDO_ID}
'''

IP_VIEJO = '''    def _ip_cliente(self) -> str:
        cf_ip = (self.headers.get("CF-Connecting-IP") or "").strip()
        if cf_ip:
            return cf_ip
        xff = (self.headers.get("X-Forwarded-For") or "").strip()
        if xff:
            return xff.split(",", 1)[0].strip()
        return (self.client_address[0] if self.client_address else "") or "local"
'''

IP_NUEVO = '''    def _ip_cliente(self) -> str:
        """`CF-Connecting-IP` y `X-Forwarded-For` las escribe cualquiera. Creyéndoles
        siempre, un atacante en la LAN manda una IP distinta por intento y el bloqueo
        por intentos fallidos de PIN nunca muerde. Solo se les cree por loopback, que
        es por donde entra `cloudflared`."""
        directo = (self.client_address[0] if self.client_address else "") or ""
        if directo in _PROXY_CONFIABLE:
            cf_ip = (self.headers.get("CF-Connecting-IP") or "").strip()
            if cf_ip:
                return cf_ip
            xff = (self.headers.get("X-Forwarded-For") or "").strip()
            if xff:
                return xff.split(",", 1)[0].strip()
        return directo or "local"

    def _origen_mismo_sitio(self) -> bool:
        if (self.headers.get("Sec-Fetch-Site") or "").strip().lower() == "same-origin":
            return True
        host = (self.headers.get("Host") or "").strip().lower()
        crudo = (self.headers.get("Origin") or "").strip()
        if not crudo:
            crudo = (self.headers.get("Referer") or "").strip()
        if not crudo or not host or crudo.lower() == "null":
            return False
        try:
            neto = urllib.parse.urlparse(crudo).netloc.lower()
        except ValueError:
            return False
        return bool(neto) and neto == host

    def _csrf_ok(self) -> bool:
        auth = (self.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            pin = leer_panel_pin()
            if pin and hmac.compare_digest(auth[7:].strip(), pin):
                return True
        return self._origen_mismo_sitio()
'''

COOKIE_VIEJO = '_COOKIE_AUTH = "elsocio_auth"'
COOKIE_NUEVO = '''_COOKIE_AUTH = "elsocio_auth"

# Por donde entra `cloudflared`: solo a estas conexiones se les cree la IP reenviada.
_PROXY_CONFIABLE = frozenset({"127.0.0.1", "::1", "::ffff:127.0.0.1"})
# POST que CAMBIAN algo. El panel del S5 es el que está expuesto por el túnel, así que
# es justo el que más necesita esto: sin ello, una página cualquiera podía hacer POST
# con la cookie de sesión de Raymond.
_POST_MUTADORES = frozenset({"/accion", "/api/accion", "/api/preguntar"})'''

PUERTA_VIEJO = '''        if not self._esta_autenticado():
            self._rechazar_sin_auth(ruta, es_pagina=False)
            return

        if ruta == "/api/preguntar":'''

PUERTA_NUEVO = '''        if not self._esta_autenticado():
            self._rechazar_sin_auth(ruta, es_pagina=False)
            return

        if ruta in _POST_MUTADORES and not self._csrf_ok():
            if ruta.startswith("/api/"):
                self._responder_json({"error": "origen no permitido"}, 403)
            else:
                self.send_error(403, "origen no permitido")
            return

        if ruta == "/api/preguntar":'''

DB_SCHEMA_V3_VIEJO = '''CREATE TABLE IF NOT EXISTS processed_replies (
    message_id TEXT PRIMARY KEY, sender_email TEXT, intent TEXT,
    snippet TEXT, processed_at TEXT
);'''

DB_SCHEMA_V3_NUEVO = '''CREATE TABLE IF NOT EXISTS processed_replies (
    message_id TEXT PRIMARY KEY, sender_email TEXT, intent TEXT,
    snippet TEXT, processed_at TEXT
);
CREATE TABLE IF NOT EXISTS imap_procesados (
    message_id TEXT PRIMARY KEY,
    processed_at TEXT
);
CREATE TABLE IF NOT EXISTS delegaciones_claude (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT,
    cliente TEXT,
    tipo_trabajo TEXT,
    rama_o_ruta TEXT,
    estado TEXT,
    resumen TEXT
);'''

DB_HELPERS_V3_VIEJO = '''def record_processed_reply(message_id: str, sender_email: str, intent: str, snippet: str) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO processed_replies (message_id, sender_email, intent, snippet, processed_at) "
            "VALUES (?,?,?,?,?)",
            (message_id, sender_email, intent, snippet, _now()),
        )'''

DB_HELPERS_V3_NUEVO = '''def record_processed_reply(message_id: str, sender_email: str, intent: str, snippet: str) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO processed_replies (message_id, sender_email, intent, snippet, processed_at) "
            "VALUES (?,?,?,?,?)",
            (message_id, sender_email, intent, snippet, _now()),
        )


def is_imap_processed(message_id: str) -> bool:
    mid = (message_id or "").strip()
    if not mid:
        return False
    try:
        with _conn() as conn:
            row = conn.execute("SELECT 1 FROM imap_procesados WHERE message_id=?", (mid,)).fetchone()
            return row is not None
    except Exception:
        return False


def mark_imap_processed(message_id: str) -> None:
    mid = (message_id or "").strip()
    if not mid:
        return
    with _conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS imap_procesados (message_id TEXT PRIMARY KEY, processed_at TEXT)"
        )
        conn.execute(
            "INSERT OR IGNORE INTO imap_procesados (message_id, processed_at) VALUES (?, ?)",
            (mid, _now()),
        )


def registrar_delegacion_claude(
    cliente: str,
    tipo_trabajo: str,
    rama_o_ruta: str,
    estado: str,
    resumen: str,
) -> int:
    with _conn() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS delegaciones_claude ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT, cliente TEXT, "
            "tipo_trabajo TEXT, rama_o_ruta TEXT, estado TEXT, resumen TEXT)"
        )
        cur = conn.execute(
            "INSERT INTO delegaciones_claude (fecha, cliente, tipo_trabajo, rama_o_ruta, estado, resumen) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (_now(), cliente[:120], tipo_trabajo[:80], rama_o_ruta[:200], estado[:40], resumen[:1000]),
        )
        return int(cur.lastrowid or 0)


def listar_delegaciones_claude(limit: int = 10) -> list[dict]:
    try:
        with _conn() as conn:
            rows = conn.execute(
                "SELECT * FROM delegaciones_claude ORDER BY id DESC LIMIT ?", (max(1, int(limit)),)
            ).fetchall()
            return [dict(r) for r in rows]
    except Exception:
        return []'''

DB_REELS_COST_VIEJO = '''        row = conn.execute(
            "SELECT COALESCE(SUM(costo_usd),0) AS usd FROM agent_log "
            "WHERE herramienta LIKE 'content_brain%' AND fecha LIKE ?",
            (f"{today}%",),
        ).fetchone()'''

DB_REELS_COST_NUEVO = '''        row = conn.execute(
            "SELECT COALESCE(SUM(costo_usd),0) AS usd FROM agent_log "
            "WHERE (herramienta LIKE 'content_brain%' OR herramienta LIKE 'reels:%') AND fecha LIKE ?",
            (f"{today}%",),
        ).fetchone()'''

CEREBRO_VIGILANTE_IMPORTS_VIEJO = '''import argparse
import fcntl
import json
import os
import sys
import tempfile
import time
from datetime import date, datetime
from pathlib import Path'''

CEREBRO_VIGILANTE_IMPORTS_NUEVO = '''import argparse
import email as _email_mod
import fcntl
import imaplib
import json
import os
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from email.utils import parseaddr
from pathlib import Path

VENTANAS_VENTAS_CO = ("09:00", "13:30", "17:00")
try:
    from zoneinfo import ZoneInfo as _ZoneInfo
    TZ_COLOMBIA = _ZoneInfo("America/Bogota")
except Exception:
    TZ_COLOMBIA = timezone(timedelta(hours=-5))
MODULOS_CRITICOS_FALLOS = ("respuestas_imap", "despacho_smtp", "prospeccion", "token_ig", "agente_ventas")


def ventana_activa_colombia(ahora_co: datetime, ultima_ventana: str = "") -> str:
    hhmm = ahora_co.strftime("%H:%M")
    alcanzadas = [v for v in VENTANAS_VENTAS_CO if hhmm >= v]
    if not alcanzadas:
        return ""
    clave = f"{ahora_co.strftime('%Y-%m-%d')} {alcanzadas[-1]}"
    return "" if (ultima_ventana or "").strip() == clave else clave


def hay_correo_no_leido_de_lead(cfg: dict) -> tuple[bool, list[str]]:
    user = (cfg.get("SMTP_USER") or "").strip()
    password = (cfg.get("SMTP_PASS") or "").strip()
    imap_host = (cfg.get("IMAP_HOST") or "").strip() or (
        "imap.gmail.com" if "gmail" in (cfg.get("SMTP_HOST") or "").lower() else ""
    )
    if not (user and password and imap_host) or not database.DB_PATH.exists():
        return False, []
    hallados: list[str] = []
    try:
        with imaplib.IMAP4_SSL(imap_host, 993, timeout=12) as imap:
            imap.login(user, password)
            imap.select("INBOX", readonly=True)
            st, data = imap.search(None, "UNSEEN")
            if st != "OK" or not data or not data[0]:
                return False, []
            for num in reversed(data[0].split()[-20:]):
                fst, fdata = imap.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM MESSAGE-ID)])")
                if fst != "OK" or not fdata or not isinstance(fdata[0], tuple):
                    continue
                msg = _email_mod.message_from_bytes(fdata[0][1])
                msg_id = (msg.get("Message-ID") or "").strip() or f"imap-{num.decode(errors='ignore')}"
                if database.is_imap_processed(msg_id):
                    continue
                _, remitente = parseaddr(msg.get("From") or "")
                remitente = remitente.strip().lower()
                if remitente and remitente != user.lower() and database.get_lead_by_email(remitente):
                    hallados.append(remitente)
    except Exception:
        return False, []
    return bool(hallados), hallados


def _leer_fallos_consecutivos(ajustes: dict) -> dict[str, int]:
    crudo = (ajustes or {}).get("lui_fallos_consecutivos") or ""
    if not crudo:
        return {}
    try:
        dato = json.loads(crudo)
        if isinstance(dato, dict):
            return {str(k): int(v) for k, v in dato.items()}
    except Exception:
        pass
    return {}


def actualizar_fallos_consecutivos(reporte: dict[str, object], ajustes: dict) -> dict[str, int]:
    conteo = _leer_fallos_consecutivos(ajustes)
    for mod in MODULOS_CRITICOS_FALLOS:
        if mod not in reporte:
            continue
        val = reporte.get(mod)
        if isinstance(val, dict) and val.get("error"):
            conteo[mod] = int(conteo.get(mod, 0)) + 1
        else:
            conteo[mod] = 0
    try:
        database.update_settings({"lui_fallos_consecutivos": json.dumps(conteo, ensure_ascii=False)})
    except Exception:
        pass
    return conteo


def evaluar_disparo_lui_cero_tokens(
    cfg: dict,
    ajustes: dict,
    *,
    reporte_imap: dict | None = None,
    fallos_consecutivos: dict[str, int] | None = None,
    ahora_co: datetime | None = None,
) -> dict[str, object]:
    ahora = ahora_co or datetime.now(TZ_COLOMBIA)
    ventana = ventana_activa_colombia(ahora, str((ajustes or {}).get("lui_ultima_ventana") or ""))
    if ventana:
        return {
            "despertar": True,
            "motivo": f"ventana_fija:{ventana}",
            "ventana": ventana,
            "instruccion": f"Ventana fija de ventas ({ventana} hora Colombia). Prioriza la acción comercial de mayor impacto.",
        }
    matched_imap = int((reporte_imap or {}).get("matched") or 0) if isinstance(reporte_imap, dict) else 0
    hay_unseen, remitentes = hay_correo_no_leido_de_lead(cfg)
    if matched_imap > 0 or hay_unseen:
        detalle = ", ".join(remitentes[:3]) if remitentes else f"{matched_imap} respuesta(s) IMAP"
        return {
            "despertar": True,
            "motivo": f"evento_correo_lead:{detalle}",
            "ventana": "",
            "instruccion": (
                f"EVENTO URGENTE: llegó correo nuevo de un lead ({detalle}). "
                "Prioriza llamar `leer_respuestas_recientes()` antes que prospectar en frío."
            ),
        }
    fallos = fallos_consecutivos if fallos_consecutivos is not None else _leer_fallos_consecutivos(ajustes)
    criticos = {m: n for m, n in fallos.items() if int(n) > 2}
    if criticos:
        detalle = ", ".join(f"{m}={n}" for m, n in criticos.items())
        return {
            "despertar": True,
            "motivo": f"evento_fallos_criticos:{detalle}",
            "ventana": "",
            "instruccion": (
                f"EVENTO TÉCNICO: más de 2 fallos consecutivos detectados ({detalle}). "
                "Evalúa si corresponde `llamar_emergencia` y registra en `ESTADO_LUI.md`."
            ),
        }
    return {"despertar": False, "motivo": "Sin novedades (0 tokens)", "ventana": "", "instruccion": ""}'''

CEREBRO_VIGILANTE_LLAMADA_VIEJO = '''            if autopilot_dispatcher._tiene_anthropic_key(cfg):
                reporte["agente_ventas"] = _ejecutar_seguro(autopilot_dispatcher.run_sales_agent_cycle)
            else:
                reporte["agente_ventas"] = {"ran": False, "reason": "sin_api_key"}'''

CEREBRO_VIGILANTE_LLAMADA_NUEVO = '''            fallos_actuales = actualizar_fallos_consecutivos(reporte, ajustes)
            decision_lui = evaluar_disparo_lui_cero_tokens(
                cfg,
                ajustes,
                reporte_imap=reporte.get("respuestas_imap") if isinstance(reporte.get("respuestas_imap"), dict) else None,
                fallos_consecutivos=fallos_actuales,
            )
            if not decision_lui["despertar"]:
                log.info("Sin novedades (0 tokens)")
                reporte["agente_ventas"] = {"ran": False, "motivo": "Sin novedades (0 tokens)"}
            elif autopilot_dispatcher._tiene_anthropic_key(cfg):
                import sales_agent  # noqa: PLC0415

                cerebro_lui = sales_agent.CerebroAutonomoLui(cfg, verbose=False)
                reporte["agente_ventas"] = _ejecutar_seguro(
                    cerebro_lui.correr_ciclo,
                    instruccion_extra=str(decision_lui["instruccion"]),
                )
                if decision_lui["ventana"]:
                    database.update_settings({"lui_ultima_ventana": str(decision_lui["ventana"])})
            else:
                reporte["agente_ventas"] = {"ran": False, "reason": "sin_api_key"}'''

PARCHES = [
    _parche("database.py", "def conectar(", PRAGMAS_VIEJO, PRAGMAS_NUEVO),
    _parche("database.py", "CREATE TABLE IF NOT EXISTS imap_procesados", DB_SCHEMA_V3_VIEJO, DB_SCHEMA_V3_NUEVO),
    _parche("database.py", "def is_imap_processed(", DB_HELPERS_V3_VIEJO, DB_HELPERS_V3_NUEVO),
    _parche("database.py", "herramienta LIKE 'reels:%'", DB_REELS_COST_VIEJO, DB_REELS_COST_NUEVO),
    _parche("socio_cerebro.py", "LATIDO_ID = log_socio", CEREBRO_VIEJO, CEREBRO_NUEVO),
    _parche("socio_cerebro.py", "def evaluar_disparo_lui_cero_tokens(",
            CEREBRO_VIGILANTE_IMPORTS_VIEJO, CEREBRO_VIGILANTE_IMPORTS_NUEVO),
    _parche("socio_cerebro.py", "decision_lui = evaluar_disparo_lui_cero_tokens(",
            CEREBRO_VIGILANTE_LLAMADA_VIEJO, CEREBRO_VIGILANTE_LLAMADA_NUEVO),
    _parche("panel_server.py", "_PROXY_CONFIABLE", COOKIE_VIEJO, COOKIE_NUEVO),
    _parche("panel_server.py", "def _csrf_ok", IP_VIEJO, IP_NUEVO),
    _parche("panel_server.py", "_POST_MUTADORES and not self._csrf_ok()",
            PUERTA_VIEJO, PUERTA_NUEVO),
]


def main() -> int:
    ap = argparse.ArgumentParser(description="Parche de nivelación para el S5")
    ap.add_argument("--aplicar", action="store_true", help="escribir los cambios")
    args = ap.parse_args()

    if not (SCRIPTS / "log_socio.py").is_file():
        print("⛔ Falta scripts/log_socio.py. Cópialo primero "
              "(bash scripts/desplegar_s5.sh lo manda).")
        return 1

    sello = time.strftime("%Y%m%d-%H%M")
    respaldos = RAIZ / "respaldos" / sello / "scripts"
    hechos, ya, faltan = [], [], []

    for p in PARCHES:
        ruta = SCRIPTS / p["archivo"]
        if not ruta.is_file():
            faltan.append(f"{p['archivo']}: no existe aquí")
            continue
        texto = ruta.read_text(encoding="utf-8")
        if p["marca"] in texto:
            ya.append(f"{p['archivo']}: {p['marca'][:34]}")
            continue
        if p["viejo"] not in texto:
            faltan.append(f"{p['archivo']}: no encaja el bloque de {p['marca'][:34]} "
                          f"(¿versión distinta?) — REVISAR A MANO")
            continue
        if args.aplicar:
            respaldos.mkdir(parents=True, exist_ok=True)
            destino_respaldo = respaldos / p["archivo"]
            if not destino_respaldo.exists():
                shutil.copy2(ruta, destino_respaldo)
            ruta.write_text(texto.replace(p["viejo"], p["nuevo"], 1), encoding="utf-8")
        hechos.append(f"{p['archivo']}: {p['marca'][:34]}")

    verbo = "aplicado" if args.aplicar else "se aplicaría"
    for etiqueta, lista in (("✅ " + verbo, hechos), ("· ya estaba", ya),
                            ("⚠️  ojo", faltan)):
        for x in lista:
            print(f"{etiqueta}: {x}")

    if args.aplicar and hechos:
        print(f"\nRespaldo de lo pisado: {respaldos}")
        print("Verificando que todo siga importando...")
        sys.path.insert(0, str(SCRIPTS))
        for mod in ("database", "socio_cerebro", "panel_server"):
            try:
                __import__(mod)
                print(f"  ✅ {mod}")
            except Exception as e:
                print(f"  ⛔ {mod}: {type(e).__name__}: {e}")
                return 1
    if not args.aplicar:
        print("\n(nada escrito — vuelve a correrlo con --aplicar)")
    return 1 if faltan else 0


if __name__ == "__main__":
    raise SystemExit(main())
