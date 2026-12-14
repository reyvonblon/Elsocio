#!/usr/bin/env python3
"""Lightweight SQLite layer for El Socio — leads, outbox, settings, replies. Zero deps."""

from __future__ import annotations

import csv
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "el_socio.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT, company TEXT, email TEXT UNIQUE, whatsapp TEXT,
    nicho TEXT, service_interest TEXT, source TEXT,
    stage TEXT DEFAULT 'nuevo_lead',
    notes TEXT, recontact_count INTEGER DEFAULT 0,
    bounced INTEGER DEFAULT 0,
    website TEXT DEFAULT '',
    dossier TEXT DEFAULT '',
    mercado TEXT DEFAULT 'CO',
    created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipient TEXT, subject TEXT, body TEXT, channel TEXT DEFAULT 'email',
    nicho TEXT, estilo TEXT DEFAULT '', scheduled_for TEXT, status TEXT DEFAULT 'pending',
    error TEXT, created_at TEXT, sent_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY, value TEXT
);
CREATE TABLE IF NOT EXISTS processed_replies (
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
);
CREATE TABLE IF NOT EXISTS landing_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT UNIQUE, mensaje TEXT, estado TEXT DEFAULT 'nuevo',
    received_at TEXT
);
CREATE TABLE IF NOT EXISTS agent_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT, lead_id INTEGER, turno INTEGER, modelo TEXT,
    herramienta TEXT, argumentos TEXT, resultado TEXT,
    tokens_entrada INTEGER DEFAULT 0, tokens_salida INTEGER DEFAULT 0,
    tokens_cache_creacion INTEGER DEFAULT 0, tokens_cache_lectura INTEGER DEFAULT 0,
    costo_usd REAL DEFAULT 0.0,
    bloqueado_por_guarda TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_agent_log_fecha ON agent_log(fecha);
CREATE TABLE IF NOT EXISTS agent_followups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER, programado_para TEXT, motivo TEXT,
    estado TEXT DEFAULT 'pendiente', created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_agent_followups_estado ON agent_followups(estado, programado_para);
CREATE TABLE IF NOT EXISTS content_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pieza_id INTEGER NOT NULL,
    ventana TEXT NOT NULL,              -- '24h' | '7d'
    alcance INTEGER DEFAULT 0,
    vistas INTEGER DEFAULT 0,
    guardados INTEGER DEFAULT 0,
    compartidos INTEGER DEFAULT 0,
    comentarios_reales INTEGER DEFAULT 0,
    comentarios_emoji INTEGER DEFAULT 0,
    likes INTEGER DEFAULT 0,
    watch_time_ms INTEGER DEFAULT 0,
    duracion_s REAL DEFAULT 0.0,
    retencion_pct REAL,                 -- NULL = no se pudo calcular (sin duracion del archivo)
    skip_rate_pct REAL,                 -- % que salta en los primeros 3 s (reels_skip_rate); NULL si Meta no lo dio
    capturado_en TEXT,
    UNIQUE (pieza_id, ventana)
);
CREATE INDEX IF NOT EXISTS idx_content_metrics_pieza ON content_metrics(pieza_id, ventana);
-- Las visitas al perfil NO existen por pieza en Graph API: son metrica de cuenta y por dia.
-- Se guardan aparte para no inventar una atribucion que Meta no da.
CREATE TABLE IF NOT EXISTS account_metrics (
    fecha TEXT PRIMARY KEY,
    alcance INTEGER DEFAULT 0,
    visitas_perfil INTEGER DEFAULT 0,
    seguidores INTEGER DEFAULT 0,
    capturado_en TEXT
);
CREATE TABLE IF NOT EXISTS content_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL DEFAULT 'post',
    nicho TEXT DEFAULT '',
    gancho TEXT NOT NULL,
    guion TEXT DEFAULT '',
    caption TEXT DEFAULT '',
    estado TEXT NOT NULL DEFAULT 'borrador',
    archivo TEXT DEFAULT '',
    nota TEXT DEFAULT '',
    ig_media_id TEXT DEFAULT '',
    error_ig TEXT DEFAULT '',
    caso_id TEXT DEFAULT '',
    formato TEXT DEFAULT '',
    color_fondo TEXT DEFAULT '',
    escenario TEXT DEFAULT '',
    created_at TEXT, updated_at TEXT, published_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_content_queue_estado ON content_queue(estado, created_at);
CREATE TABLE IF NOT EXISTS ventas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    cliente TEXT NOT NULL,
    proyecto TEXT NOT NULL,
    concepto TEXT NOT NULL,
    monto_usd REAL DEFAULT 0.0,
    monto_cop INTEGER DEFAULT 0,
    tasa_cambio REAL DEFAULT 0.0,
    canal TEXT DEFAULT 'directo',
    lead_id INTEGER,
    notas TEXT DEFAULT '',
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_ventas_fecha ON ventas(fecha);

CREATE TABLE IF NOT EXISTS agente_uso (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    agente TEXT NOT NULL,
    modelo TEXT DEFAULT '',
    tarea TEXT DEFAULT '',
    categoria TEXT DEFAULT '',
    tokens_entrada INTEGER DEFAULT 0,
    tokens_salida INTEGER DEFAULT 0,
    tokens_cache INTEGER DEFAULT 0,
    tokens_total INTEGER DEFAULT 0,
    segundos REAL DEFAULT 0.0,
    costo_usd REAL DEFAULT 0.0,
    cuota TEXT DEFAULT '',
    estado TEXT DEFAULT 'exito',
    conversacion TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_agente_uso_fecha ON agente_uso(fecha);
"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# Clasifica cada `herramienta` real que escribe `log_agent_action` para el monitor móvil
# (panel_api.py) y para decidir cuándo avisar por notificación push. Único lugar de verdad:
# si se agrega una herramienta nueva en sales_agent.py/content_brain.py/ig_publisher.py,
# se agrega aquí también o cae en el default ("(acción)", "exito").
HERRAMIENTA_ETIQUETA: dict[str, tuple[str, str]] = {
    "enviar_correo": ("Encoló un correo de prospección", "exito"),
    "llamada_api": ("Pensó la siguiente jugada con la IA", "exito"),
    "cambiar_etapa": ("Actualizó la etapa de un lead", "exito"),
    "programar_seguimiento": ("Programó un seguimiento", "exito"),
    "baja_automatica": ("Un lead se dio de baja", "exito"),
    "rechazo_lead_cerrado": ("No insistió: el lead ya estaba cerrado", "exito"),
    "descarte_encaje": ("Descartó un lead fuera de nicho sin gastar IA", "exito"),
    "venta_registrada": ("Cierre de venta registrado", "exito"),
    "avisar_al_dueno": ("Te marcó algo para revisar", "alerta"),
    "pedir_precio_al_dueno": ("Necesita que confirmes un precio", "alerta"),
    "content_brain_bloqueado": ("Contenido bloqueado por guarda de presupuesto", "alerta"),
    "content_brain_api": ("Pensó una pieza de contenido nueva", "exito"),
    "content_brain_plan_api": ("Planificó el contenido del día", "exito"),
    "ig_publish": ("Publicó en Instagram", "exito"),
    "chat_panel": ("Respondiste una pregunta tuya", "exito"),
    "error_api": ("Error llamando a la IA", "fallo"),
    "content_brain_error": ("Error generando contenido", "fallo"),
    "ig_publish_error": ("Error publicando en Instagram", "fallo"),
}
HERRAMIENTAS_FALLO = {k for k, (_, tipo) in HERRAMIENTA_ETIQUETA.items() if tipo == "fallo"}


# Columnas agregadas después de la primera versión de la tabla. Se añaden con ALTER TABLE
# para no tocar los datos que ya están en data/el_socio.db.
_MIGRACIONES = {
    "leads": [
        ("website", "TEXT DEFAULT ''"),
        ("dossier", "TEXT DEFAULT ''"),
        ("mercado", "TEXT DEFAULT 'CO'"),
    ],
    "outbox": [
        ("estilo", "TEXT DEFAULT ''"),
        # La hora REAL de salida. No existía: `update_outbox_job` solo cambiaba `status`, así que
        # el único momento guardado era `scheduled_for`, que es cuándo se ENCOLÓ. Ver
        # `count_sent_emails_today`.
        ("sent_at", "TEXT DEFAULT ''"),
    ],
    "agent_log": [
        ("tokens_cache_creacion", "INTEGER DEFAULT 0"),
        ("tokens_cache_lectura", "INTEGER DEFAULT 0"),
        ("costo_usd", "REAL DEFAULT 0.0"),
        ("nivel_router", "TEXT DEFAULT ''"),
    ],
    "content_queue": [
        ("ig_media_id", "TEXT DEFAULT ''"),
        ("error_ig", "TEXT DEFAULT ''"),
        ("hashtags_ig", "TEXT DEFAULT ''"),
        ("comentarios_ig", "INTEGER DEFAULT 0"),
        ("likes_ig", "INTEGER DEFAULT 0"),
        ("caso_id", "TEXT DEFAULT ''"),
        ("formato", "TEXT DEFAULT ''"),
        ("color_fondo", "TEXT DEFAULT ''"),
        ("escenario", "TEXT DEFAULT ''"),
    ],
    "content_metrics": [
        ("skip_rate_pct", "REAL"),
    ],
}


def _migrar_columnas(conn: sqlite3.Connection) -> None:
    for tabla, columnas in _MIGRACIONES.items():
        existe = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabla,)
        ).fetchone()
        if not existe:
            continue
        actuales = {r[1] for r in conn.execute(f"PRAGMA table_info({tabla})").fetchall()}
        for nombre, definicion in columnas:
            if nombre not in actuales:
                conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {definicion}")


# El S5 y la Mac escriben la misma base por turnos, y el panel la lee mientras el
# cerebro late. Sin WAL, cualquier lectura larga del panel bloquea la escritura del
# latido y el latido muere con "database is locked". WAL + busy_timeout es lo que
# convierte esa pelea en una espera de milisegundos.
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
            # journal_mode=WAL falla en algunos sistemas de archivos de red; el resto
            # de la app funciona igual, no vale la pena tumbarla por esto.
            pass


def conectar(ruta: Path | str = None) -> sqlite3.Connection:
    """Conexión con los PRAGMAS de la casa. Úsala también desde otros scripts."""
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


def get_settings() -> dict[str, str]:
    with _conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}


def update_settings(values: dict[str, str]) -> None:
    with _conn() as conn:
        for k, v in values.items():
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (k, str(v)),
            )


def nichos_activos() -> tuple[str, ...]:
    """Nichos en los que el motor puede trabajar hoy, leídos de `settings.nichos_activos`.

    Un interruptor, no un borrado: los demás nichos y sus leads quedan intactos y vuelven
    con solo cambiar este valor. Vacío o ausente = todos los nichos activos (como antes).

    Existe porque el 04-dic-2026 los datos dijeron algo incómodo: 165 correos a 11 nichos
    distintos dieron 1 respuesta y fue un "no", mientras el único nicho que ya había
    cobrado de verdad (`autores-kdp-amazon`) llevaba 0 correos enviados. El round-robin
    reparte parejo entre nichos, y repartir parejo entre un nicho que vende y diez que no
    es exactamente la forma de no vender.
    """
    crudo = (get_settings().get("nichos_activos") or "").strip()
    if not crudo:
        return ()
    return tuple(dict.fromkeys(n.strip() for n in crudo.split(",") if n.strip()))


def _sql_filtro_nichos(activos: tuple[str, ...], *, columna: str = "nicho") -> tuple[str, list[str]]:
    """Fragmento SQL (y sus parámetros) que limita una consulta a los nichos activos."""
    if not activos:
        return "", []
    marcas = ", ".join("?" for _ in activos)
    return f" AND COALESCE({columna}, '') IN ({marcas}) ", list(activos)


MERCADOS_EXTERIOR = ("ES", "USA")


def mercados_activos() -> tuple[str, ...]:
    """Mercados habilitados para prospección y outreach en frío.

    Por defecto apunta al exterior (España y Estados Unidos) para facturar en EUR/USD.
    Se puede sobrescribir desde `settings.mercados_activos` (p. ej. "ES,USA,CO").
    """
    crudo = (get_settings().get("mercados_activos") or "").strip()
    if not crudo:
        return MERCADOS_EXTERIOR
    elegidos = tuple(dict.fromkeys(_normalizar_mercado(m) for m in crudo.split(",") if m.strip()))
    return elegidos or MERCADOS_EXTERIOR


def list_all_known_emails() -> set[str]:
    with _conn() as conn:
        rows = conn.execute("SELECT email FROM leads").fetchall()
        return {r["email"].lower() for r in rows if r["email"]}


def leads_descartados_por_buzon(limit: int = 40) -> list[dict]:
    """Empresas reales descartadas SOLO por publicar buzón (`info@`, `ventas@`), no por otra cosa.

    El dominio y el nicho ya están verificados: volver a ellas a buscar a la persona rinde
    mucho más que descubrir una empresa nueva desde cero. Son 115 de los 161 descartes
    (04-dic-2026): el motivo más común con diferencia, y el único que tiene arreglo.

    El filtro por MOTIVO no estaba y por eso la función no servía: tomaba cualquier
    `no_interesado` ordenado por el más reciente, así que repasaba una y otra vez a los
    que se habían descartado por NO ENCAJAR —un diario, una clínica, un gremio, la
    competencia— gastando una visita a su web en gente que ya se había decidido que no es
    cliente, y sin llegar nunca a los que sí tienen arreglo. Medido: 8 dominios revisados,
    8 que no debían estar ahí, 0 personas encontradas.
    """
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM leads WHERE stage='no_interesado' "
            "AND email LIKE '%@%' "
            "AND COALESCE(bounced, 0)=0 "
            "AND COALESCE(website, '') != '' "
            # Descartado por buzón: eso es lo que se puede arreglar buscando a la persona.
            "AND (LOWER(COALESCE(notes,'')) LIKE '%buzón de empresa%' "
            "     OR LOWER(COALESCE(notes,'')) LIKE '%buzon de empresa%') "
            # Y nunca los que se descartaron por no encajar: esa decisión no se revisa aquí.
            "AND LOWER(COALESCE(notes,'')) NOT LIKE '%no encaja%' "
            "AND LOWER(COALESCE(notes,'')) NOT LIKE '%competidor%' "
            "AND LOWER(COALESCE(notes,'')) NOT LIKE '%no es un autor%' "
            "ORDER BY COALESCE(updated_at, created_at) DESC LIMIT ?",
            (max(1, limit),),
        ).fetchall()
        return [dict(r) for r in rows]


def count_leads_en_cola() -> int:
    """Personas en cola sin contactar. Sirve para mantener colchón: si el reponedor
    solo cubre el día, la cola amanece siempre en cero y el motor se queda sin a quién
    escribirle justo cuando el buscador tarda media hora en traer gente nueva."""
    with _conn() as conn:
        filtro, params = _sql_filtro_nichos(nichos_activos())
        row = conn.execute(
            "SELECT COUNT(*) FROM leads WHERE stage='nuevo_lead' AND COALESCE(bounced, 0)=0 "
            "AND email IS NOT NULL AND TRIM(email)!='' "
            "AND LOWER(TRIM(email)) NOT IN ("
            "    SELECT LOWER(TRIM(recipient)) FROM outbox WHERE status IN ('pending', 'sent')"
            ")" + filtro,
            params,
        ).fetchone()
        return int(row[0] if row else 0)


# Mercados en los que se vende. ES entró el 04-dic-2026 con el giro al nicho de autores
# KDP: el servicio cuesta en dólares, y lo que para un autor colombiano es una decisión
# grande, para un autor en España o EE. UU. es una decisión fácil. La capacidad de pago
# del prospecto es parte de la segmentación, no un detalle.
MERCADOS_VALIDOS = ("CO", "USA", "ES")


def _normalizar_mercado(valor: str | None) -> str:
    limpio = (valor or "").strip().upper()
    if limpio in ("USA", "US", "EEUU", "EE.UU.", "EE. UU."):
        return "USA"
    if limpio in ("ES", "ESP", "ESPANA", "ESPAÑA"):
        return "ES"
    return "CO"


def upsert_lead(
    *, name: str, company: str, email: str, whatsapp: str = "", nicho: str = "",
    service_interest: str = "", source: str = "", stage: str = "nuevo_lead",
    notes: str = "", website: str = "", dossier: str = "", mercado: str = "",
) -> int:
    email = email.lower().strip()
    now = _now()
    mercado_ok = _normalizar_mercado(mercado) if mercado else "CO"
    with _conn() as conn:
        existing = conn.execute("SELECT id, mercado FROM leads WHERE email=?", (email,)).fetchone()
        if existing:
            if mercado and (not existing["mercado"] or existing["mercado"] == "CO") and mercado_ok in ("USA", "ES"):
                conn.execute("UPDATE leads SET mercado=?, updated_at=? WHERE id=?", (mercado_ok, now, existing["id"]))
            return int(existing["id"])
        cur = conn.execute(
            "INSERT INTO leads (name, company, email, whatsapp, nicho, service_interest, "
            "source, stage, notes, website, dossier, mercado, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (name, company, email, whatsapp, nicho, service_interest, source, stage,
             notes, website, dossier, mercado_ok, now, now),
        )
        return int(cur.lastrowid)


def update_lead_enrichment(
    lead_id: int,
    *,
    company: str | None = None,
    name: str | None = None,
    whatsapp: str | None = None,
    website: str | None = None,
    dossier: str | None = None,
) -> dict | None:
    """Guarda perfil/dossier analizado de un lead sin sobrescribir etapa ni notas."""
    campos: list[str] = []
    valores: list[object] = []
    if company is not None and company.strip():
        campos.append("company=?")
        valores.append(company.strip())
    if name is not None and name.strip():
        campos.append("name=?")
        valores.append(name.strip())
    if whatsapp is not None and whatsapp.strip():
        campos.append("whatsapp=?")
        valores.append(whatsapp.strip())
    if website is not None:
        campos.append("website=?")
        valores.append(website.strip()[:400])
    if dossier is not None:
        campos.append("dossier=?")
        valores.append(dossier.strip()[:2500])
    if not campos:
        return get_lead_by_id(lead_id)
    campos.append("updated_at=?")
    valores.append(_now())
    valores.append(int(lead_id))
    with _conn() as conn:
        conn.execute(f"UPDATE leads SET {', '.join(campos)} WHERE id=?", valores)
        row = conn.execute("SELECT * FROM leads WHERE id=?", (int(lead_id),)).fetchone()
        return dict(row) if row else None


def get_lead_by_email(email: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM leads WHERE email=?", (email.lower().strip(),)).fetchone()
        return dict(row) if row else None


def get_lead_by_id(lead_id: int | None) -> dict | None:
    if lead_id is None:
        return None
    with _conn() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
        return dict(row) if row else None


def _ordenar_por_nicho(items: list[dict], enviados_por_nicho: dict[str, int]) -> list[dict]:
    """Rota en round-robin por nicho priorizando los nichos con menos envíos."""
    if not items:
        return []
    por_nicho: dict[str, list[dict]] = {}
    for item in items:
        clave = str(item.get("nicho") or "").strip()
        por_nicho.setdefault(clave, []).append(item)
    nichos_ordenados = sorted(
        por_nicho.keys(),
        key=lambda n: (enviados_por_nicho.get(n, 0), str(por_nicho[n][0].get("created_at") or ""), n),
    )
    salida: list[dict] = []
    while True:
        progreso = False
        for n in nichos_ordenados:
            cola = por_nicho[n]
            if cola:
                salida.append(cola.pop(0))
                progreso = True
        if not progreso:
            break
    return salida


def list_cold_leads_for_agent(limit: int = 5) -> list[dict]:
    """Leads que el agente puede contactar en frío: nuevos, sin rebote y a los que NUNCA
    se les ha escrito.

    Equilibra entre los mercados activos (`mercados_activos()`, por defecto ES y USA) empezando
    por el mercado con menos envíos hoy, y dentro de cada mercado rota en round-robin por nicho
    priorizando los nichos con menos envíos históricos. Si un mercado tiene menos leads
    disponibles, rellena con el otro.
    """
    limite = max(1, int(limit))
    hoy = datetime.now().strftime("%Y-%m-%d")
    activos_mk = set(mercados_activos())
    with _conn() as conn:
        filtro, params = _sql_filtro_nichos(nichos_activos())
        rows = conn.execute(
            "SELECT * FROM leads WHERE stage='nuevo_lead' AND COALESCE(bounced, 0)=0 "
            "AND email IS NOT NULL AND TRIM(email)!='' "
            "AND LOWER(TRIM(email)) NOT IN ("
            "    SELECT LOWER(TRIM(recipient)) FROM outbox WHERE status IN ('pending', 'sent')"
            ") " + filtro +
            "ORDER BY COALESCE(updated_at, created_at) ASC, id ASC",
            params,
        ).fetchall()
        if not rows:
            return []
        enviados_por_nicho = {
            str(r["nicho"] or "").strip(): int(r["n"])
            for r in conn.execute(
                "SELECT COALESCE(nicho, '') AS nicho, COUNT(*) AS n "
                "FROM outbox WHERE status IN ('sent', 'pending') GROUP BY COALESCE(nicho, '')"
            ).fetchall()
        }
        enviados_hoy_mercado = {m: 0 for m in MERCADOS_VALIDOS}
        for r in conn.execute(
            "SELECT COALESCE(l.mercado, 'CO') AS mercado, COUNT(*) AS n "
            "FROM outbox o LEFT JOIN leads l ON LOWER(TRIM(o.recipient)) = LOWER(TRIM(l.email)) "
            "WHERE o.status IN ('sent', 'pending') AND o.created_at LIKE ? "
            "GROUP BY COALESCE(l.mercado, 'CO')",
            (hoy + "%",),
        ).fetchall():
            mk = _normalizar_mercado(r["mercado"])
            enviados_hoy_mercado[mk] = enviados_hoy_mercado.get(mk, 0) + int(r["n"])

    por_mercado: dict[str, list[dict]] = {m: [] for m in MERCADOS_VALIDOS if m in activos_mk}
    for r in rows:
        item = dict(r)
        mk = _normalizar_mercado(item.get("mercado"))
        if mk not in activos_mk:
            continue
        por_mercado.setdefault(mk, []).append(item)

    colas = {mk: _ordenar_por_nicho(lista, enviados_por_nicho) for mk, lista in por_mercado.items() if lista}
    orden_mercados = sorted(colas.keys(), key=lambda m: (enviados_hoy_mercado.get(m, 0), m))

    salida: list[dict] = []
    while len(salida) < limite:
        progreso = False
        for mk in orden_mercados:
            if colas[mk]:
                salida.append(colas[mk].pop(0))
                progreso = True
                if len(salida) >= limite:
                    break
        if not progreso:
            break
    return salida


def resumen_mercados() -> dict[str, dict[str, int]]:
    """Métricas lado a lado por mercado (CO vs USA) para decidir qué mercado convierte mejor."""
    res: dict[str, dict[str, int]] = {
        m: {"nuevos": 0, "enviados": 0, "pendientes": 0, "respondieron": 0, "rebotes": 0}
        for m in MERCADOS_VALIDOS
    }
    with _conn() as conn:
        for r in conn.execute(
            "SELECT COALESCE(mercado, 'CO') AS m, stage, COALESCE(bounced, 0) AS b, COUNT(*) AS n "
            "FROM leads GROUP BY COALESCE(mercado, 'CO'), stage, COALESCE(bounced, 0)"
        ).fetchall():
            mk = _normalizar_mercado(r["m"])
            n = int(r["n"])
            if r["b"]:
                res[mk]["rebotes"] += n
            elif r["stage"] == "nuevo_lead":
                res[mk]["nuevos"] += n
            elif r["stage"] in ("respondio", "interesado", "propuesta_enviada", "cerrado"):
                res[mk]["respondieron"] += n
        for r in conn.execute(
            "SELECT COALESCE(l.mercado, 'CO') AS m, o.status AS st, COUNT(*) AS n "
            "FROM outbox o LEFT JOIN leads l ON LOWER(TRIM(o.recipient)) = LOWER(TRIM(l.email)) "
            "WHERE o.status IN ('sent', 'pending') GROUP BY COALESCE(l.mercado, 'CO'), o.status"
        ).fetchall():
            mk = _normalizar_mercado(r["m"])
            if r["st"] == "sent":
                res[mk]["enviados"] += int(r["n"])
            elif r["st"] == "pending":
                res[mk]["pendientes"] += int(r["n"])
    return res


def update_lead_stage(lead_id: int, stage: str, *, notes: str | None = None) -> dict | None:
    with _conn() as conn:
        if notes is not None:
            conn.execute(
                "UPDATE leads SET stage=?, notes=?, updated_at=? WHERE id=?",
                (stage, notes, _now(), lead_id),
            )
        else:
            conn.execute("UPDATE leads SET stage=?, updated_at=? WHERE id=?", (stage, _now(), lead_id))
        row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
        return dict(row) if row else None


def has_landing_message(message_id: str) -> bool:
    with _conn() as conn:
        row = conn.execute("SELECT 1 FROM landing_messages WHERE message_id=?", (message_id,)).fetchone()
        return row is not None


def add_landing_message(message_id: str, mensaje: str) -> int:
    with _conn() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO landing_messages (message_id, mensaje, estado, received_at) "
            "VALUES (?, ?, 'nuevo', ?)",
            (message_id, mensaje, _now()),
        )
        return int(cur.lastrowid)


def list_landing_messages(limit: int = 50) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM landing_messages ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def mark_lead_bounced(email: str, reason: str = "") -> None:
    with _conn() as conn:
        conn.execute(
            "UPDATE leads SET bounced=1, notes=notes || ' | REBOTADO: ' || ?, updated_at=? WHERE email=?",
            (reason, _now(), email.lower().strip()),
        )


def enqueue_email(
    *, recipient: str, subject: str, body: str, nicho: str = "",
    estilo: str = "", scheduled_for: str | None = None,
) -> int:
    # Normalizado siempre: si no, already_emailed_today y cancel_pending_outbox_for_recipient
    # (que comparan en minúsculas) no encuentran la fila.
    recipient = recipient.lower().strip()
    estilo_limpio = (estilo or "").strip()[:60]
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO outbox (recipient, subject, body, channel, nicho, estilo, scheduled_for, status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (recipient, subject, body, "email", nicho, estilo_limpio, scheduled_for or _now(), "pending", _now()),
        )
        return int(cur.lastrowid)


def get_last_sent_style_for_recipient(recipient: str) -> str:
    """Devuelve el último `estilo` realmente enviado o encolado a este correo."""
    if not DB_PATH.exists():
        return ""
    try:
        with _conn() as conn:
            row = conn.execute(
                "SELECT estilo FROM outbox WHERE LOWER(TRIM(recipient))=? "
                "AND status IN ('sent', 'pending') AND COALESCE(TRIM(estilo), '')!='' "
                "ORDER BY id DESC LIMIT 1",
                ((recipient or "").lower().strip(),),
            ).fetchone()
            return str(row["estilo"] or "").strip() if row else ""
    except sqlite3.OperationalError:
        return ""


def get_last_used_email_style(nicho: str = "") -> str:
    """Último modelo de correo usado en frío (para no repetir siempre el mismo seguido)."""
    if not DB_PATH.exists():
        return ""
    try:
        with _conn() as conn:
            if (nicho or "").strip():
                row = conn.execute(
                    "SELECT estilo FROM outbox WHERE nicho=? AND status IN ('sent', 'pending') "
                    "AND COALESCE(TRIM(estilo), '')!='' ORDER BY id DESC LIMIT 1",
                    (nicho.strip(),),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT estilo FROM outbox WHERE status IN ('sent', 'pending') "
                    "AND COALESCE(TRIM(estilo), '')!='' ORDER BY id DESC LIMIT 1"
                ).fetchone()
            return str(row["estilo"] or "").strip() if row else ""
    except sqlite3.OperationalError:
        return ""


def summarize_email_style_performance(nicho: str = "") -> dict[str, dict[str, int]]:
    """Métricas reales por modelo de correo (enviados, positivos, respuestas y bajas/negativos).

    Se alimenta únicamente de correos reales en `outbox` y respuestas reales en
    `processed_replies` / `leads`. Nunca inventa cifras.
    """
    if not DB_PATH.exists():
        return {}
    try:
        with _conn() as conn:
            params: tuple[object, ...] = ()
            filtro_nicho = ""
            if (nicho or "").strip():
                filtro_nicho = " AND nicho=?"
                params = (nicho.strip(),)
            rows = conn.execute(
                "SELECT LOWER(TRIM(recipient)) AS email, TRIM(estilo) AS estilo "
                "FROM outbox WHERE status IN ('sent', 'pending') "
                "AND COALESCE(TRIM(estilo), '')!=''" + filtro_nicho + " ORDER BY id ASC",
                params,
            ).fetchall()
            if not rows:
                return {}

            # Mapeo real de respuestas recibidas y etapas de leads.
            reply_intents: dict[str, set[str]] = {}
            for r in conn.execute(
                "SELECT LOWER(TRIM(sender_email)) AS em, intent FROM processed_replies "
                "WHERE sender_email IS NOT NULL"
            ).fetchall():
                reply_intents.setdefault(str(r["em"]), set()).add(str(r["intent"] or ""))

            lead_stages: dict[str, str] = {}
            for r in conn.execute("SELECT LOWER(TRIM(email)) AS em, stage FROM leads WHERE email IS NOT NULL").fetchall():
                lead_stages[str(r["em"])] = str(r["stage"] or "")

            stats: dict[str, dict[str, int]] = {}
            vistos_par: set[tuple[str, str]] = set()
            for r in rows:
                est = str(r["estilo"])
                em = str(r["email"])
                if not est or not em or (est, em) in vistos_par:
                    continue
                vistos_par.add((est, em))
                bucket = stats.setdefault(est, {"enviados": 0, "positivos": 0, "respuestas": 0, "negativos": 0})
                bucket["enviados"] += 1
                intents = reply_intents.get(em, set())
                stage = lead_stages.get(em, "")
                if "interesado_cita" in intents or stage in ("interesado_cita", "calificado", "esperando_precio_dueno"):
                    bucket["positivos"] += 1
                    bucket["respuestas"] += 1
                elif "respuesta_recibida" in intents or stage == "conversando":
                    bucket["respuestas"] += 1
                if "baja" in intents or "no_interesado" in intents or stage in ("baja", "no_interesado"):
                    bucket["negativos"] += 1
            return stats
    except sqlite3.OperationalError:
        return {}


def cancel_pending_outbox_for_recipient(email: str) -> None:
    with _conn() as conn:
        conn.execute(
            "UPDATE outbox SET status='cancelled' WHERE recipient=? AND status='pending'",
            (email.lower().strip(),),
        )


def list_outbox_jobs(*, status: str = "pending", limit: int = 200) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM outbox WHERE status=? ORDER BY scheduled_for ASC LIMIT ?",
            (status, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def update_outbox_job(job_id: int, status: str, error: str = "") -> None:
    """Marca el trabajo y, si de verdad salió, SELLA LA HORA en que salió.

    Antes solo escribía `status` y `error`: no quedaba en ninguna parte cuándo se envió el
    correo. Por eso el tope diario contaba por `scheduled_for` —la hora de encolado— y se
    rompía en los dos sentidos (ver `count_sent_emails_today`).
    """
    with _conn() as conn:
        if status == "sent":
            conn.execute("UPDATE outbox SET status=?, error=?, sent_at=? WHERE id=?",
                         (status, error, _now(), job_id))
        else:
            conn.execute("UPDATE outbox SET status=?, error=? WHERE id=?", (status, error, job_id))


def list_correos_enviados_dia(fecha: str, limit: int = 50) -> list[dict]:
    """Correos de prospección que de verdad salieron por SMTP ese día, con su cuerpo real —
    para la vista previa del panel móvil. `fecha` en formato 'YYYY-MM-DD'."""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, recipient, subject, body, nicho, scheduled_for FROM outbox "
            "WHERE status='sent' AND scheduled_for LIKE ? ORDER BY scheduled_for DESC LIMIT ?",
            (f"{fecha}%", limit),
        ).fetchall()
        return [dict(r) for r in rows]


def count_sent_emails_today() -> int:
    """Correos que SALIERON hoy. Es el número contra el que se compara el tope diario.

    Contaba por `scheduled_for`, que es cuándo se ENCOLÓ el correo, no cuándo salió — y
    `update_outbox_job` no guardaba la hora de salida en ninguna parte. El tope se rompía por
    los dos lados: un correo encolado ayer y enviado hoy no gastaba cupo de hoy (así se acumula
    un atraso y sale de golpe), y uno encolado hoy pero enviado mañana ya ocupaba cupo de hoy.
    Medido en `outbox`: 14-25 correos por día con el tope en 10.

    Ahora cuenta por `sent_at`. Las filas anteriores a esa columna no la tienen, así que para
    ellas se sigue usando `scheduled_for`: sin ese respaldo el conteo de hoy caería a cero y el
    tope se relajaría justo el día del arreglo.
    """
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        # `sync_s5` copia esta base entre la Mac y el S5, así que una copia con el esquema
        # viejo SÍ puede aparecer. Un tope que revienta por una columna que falta deja el
        # ciclo entero tirado, que es peor que contar por la hora de encolado un rato.
        columnas = {r[1] for r in conn.execute("PRAGMA table_info(outbox)").fetchall()}
        cuando = ("COALESCE(NULLIF(sent_at,''), scheduled_for)"
                  if "sent_at" in columnas else "scheduled_for")
        row = conn.execute(
            f"SELECT COUNT(*) AS n FROM outbox WHERE status='sent' AND {cuando} LIKE ?",
            (f"{today}%",),
        ).fetchone()
        return int(row["n"])


def count_pending_email_jobs() -> int:
    """Toda la cola sin enviar, no solo la de hoy: un correo de ayer que sigue esperando
    también se come un turno de envío de mañana."""
    with _conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS n FROM outbox WHERE status='pending'").fetchone()
        return int(row["n"])


def count_today_pending_email_jobs() -> int:
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM outbox WHERE status='pending' AND scheduled_for LIKE ?",
            (f"{today}%",),
        ).fetchone()
        return int(row["n"])


def horas_desde_ultimo_envio(recipient: str) -> float | None:
    """Horas transcurridas desde el último correo ENVIADO a esa dirección, o None si nunca.

    Candado anti-duplicado. El 03 y 04-dic-2026, con la Mac y el Galaxy S5 corriendo el
    mismo pipeline con el mismo SMTP, 15 leads recibieron dos correos el MISMO día: la
    forma más rápida de que Gmail te clasifique como spam y de que un prospecto bueno te
    reporte. La cola ya evitaba repetir el contacto en frío, pero nada revisaba el momento
    del envío, que es donde cualquier causa (dos máquinas, un reintento, el modelo
    programando de más) termina convergiendo.
    """
    correo = (recipient or "").strip().lower()
    if not correo:
        return None
    with _conn() as conn:
        row = conn.execute(
            "SELECT MAX(created_at) AS ult FROM outbox "
            "WHERE status='sent' AND LOWER(TRIM(recipient))=?",
            (correo,),
        ).fetchone()
    ult = (row["ult"] if row else None) or ""
    if not ult:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S.%f"):
        try:
            return (datetime.now() - datetime.strptime(ult[:26], fmt)).total_seconds() / 3600.0
        except ValueError:
            continue
    return None


def get_last_sent_email_datetime() -> datetime | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT created_at FROM outbox WHERE status='sent' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not row:
            return None
        try:
            return datetime.strptime(row["created_at"], "%Y-%m-%d %H:%M:%S")
        except Exception:
            return None


def has_processed_reply(message_id: str) -> bool:
    with _conn() as conn:
        row = conn.execute("SELECT 1 FROM processed_replies WHERE message_id=?", (message_id,)).fetchone()
        return row is not None


def record_processed_reply(message_id: str, sender_email: str, intent: str, snippet: str) -> None:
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
        return []


def list_reengagement_candidates(*, min_days_cold: int = 45, max_recontacts: int = 2, limit: int = 3) -> list[dict]:
    cutoff = (datetime.now() - timedelta(days=min_days_cold)).strftime("%Y-%m-%d %H:%M:%S")
    with _conn() as conn:
        filtro, fparams = _sql_filtro_nichos(nichos_activos())
        rows = conn.execute(
            "SELECT * FROM leads WHERE stage='nuevo_lead' AND bounced=0 "
            "AND recontact_count < ? AND updated_at < ? " + filtro +
            "ORDER BY updated_at ASC LIMIT ?",
            [max_recontacts, cutoff, *fparams, limit],
        ).fetchall()
        return [dict(r) for r in rows]


def queue_prudent_reengagement(lead: dict, subject: str, body: str) -> bool:
    with _conn() as conn:
        conn.execute(
            "INSERT INTO outbox (recipient, subject, body, channel, nicho, scheduled_for, status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (lead["email"], subject, body, "email", lead.get("nicho", ""), _now(), "pending", _now()),
        )
        conn.execute(
            "UPDATE leads SET recontact_count = recontact_count + 1, updated_at=? WHERE id=?",
            (_now(), lead["id"]),
        )
    return True


def import_uncontacted_prospects_from_csv(csv_path: Path, max_new: int) -> dict:
    if not csv_path.exists() or max_new <= 0:
        return {"imported": 0}
    known = list_all_known_emails()
    imported = 0
    rows_to_keep: list[dict] = []
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            email = (row.get("correo") or "").strip().lower()
            if not email or email in known or imported >= max_new:
                rows_to_keep.append(row)
                continue
            upsert_lead(
                name=row.get("nombre", ""), company=row.get("empresa", ""), email=email,
                whatsapp=row.get("whatsapp", ""), nicho=row.get("nicho", ""),
                service_interest=row.get("servicio", ""), source="csv_reserva", stage="nuevo_lead",
                notes="Importado de reserva CSV",
            )
            known.add(email)
            imported += 1
    return {"imported": imported}


# ---------------------------------------------------------------- agente de ventas

def log_agent_action(
    *, lead_id: int | None, turno: int, modelo: str, herramienta: str,
    argumentos: str = "", resultado: str = "", tokens_entrada: int = 0,
    tokens_salida: int = 0, tokens_cache_creacion: int = 0, tokens_cache_lectura: int = 0,
    costo_usd: float = 0.0, bloqueado_por_guarda: str = "", nivel_router: str = "",
) -> int:
    """Una fila por cada cosa que hace el agente. Nunca guardar secretos aquí."""
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO agent_log (fecha, lead_id, turno, modelo, herramienta, argumentos, "
            "resultado, tokens_entrada, tokens_salida, tokens_cache_creacion, "
            "tokens_cache_lectura, costo_usd, bloqueado_por_guarda, nivel_router) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (_now(), lead_id, turno, modelo, herramienta, argumentos[:2000], resultado[:2000],
             tokens_entrada, tokens_salida, tokens_cache_creacion, tokens_cache_lectura,
             float(costo_usd), bloqueado_por_guarda, nivel_router),
        )
        fila_id = int(cur.lastrowid)
    if (bloqueado_por_guarda or herramienta in HERRAMIENTAS_FALLO) and DB_PATH == PROJECT_ROOT / "data" / "el_socio.db":
        try:
            import notificar  # import perezoso: notificar.py hace red, database.py no debe depender de eso siempre

            etiqueta, _ = HERRAMIENTA_ETIQUETA.get(herramienta, (herramienta, "fallo"))
            detalle = bloqueado_por_guarda or resultado or etiqueta
            notificar.notificar_fallo(f"{etiqueta}: {detalle}"[:220])
        except Exception:
            pass  # una notificación caída nunca debe tumbar el flujo real del agente
    return fila_id


def agent_cost_today_usd() -> float:
    """Lo que el agente ya gastó hoy en USD. Es el tope duro del saldo."""
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(costo_usd),0) AS usd FROM agent_log WHERE fecha LIKE ?",
            (f"{today}%",),
        ).fetchone()
        return float(row["usd"])


def agent_cost_today_breakdown() -> list[dict[str, object]]:
    """Desglose del gasto de hoy por modelo + nivel del router. Para observabilidad real."""
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        rows = conn.execute(
            "SELECT modelo, nivel_router, COUNT(*) AS llamadas, COALESCE(SUM(costo_usd),0) AS usd "
            "FROM agent_log WHERE fecha LIKE ? GROUP BY modelo, nivel_router ORDER BY usd DESC",
            (f"{today}%",),
        ).fetchall()
        return [
            {
                "modelo": r["modelo"] or "",
                "nivel_router": r["nivel_router"] or "",
                "llamadas": int(r["llamadas"]),
                "usd": float(r["usd"]),
            }
            for r in rows
        ]


def agent_log_count_today(herramienta: str) -> int:
    """Cuántas veces se registró esta `herramienta` hoy (p.ej. tope de preguntas del chat)."""
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM agent_log WHERE herramienta=? AND fecha LIKE ?",
            (herramienta, f"{today}%"),
        ).fetchone()
        return int(row["n"])


def recent_agent_log(limit: int = 20) -> list[dict]:
    """Últimas acciones reales del sistema (para pintar 'qué está haciendo' en el panel)."""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT fecha, herramienta, argumentos, resultado, costo_usd, bloqueado_por_guarda "
            "FROM agent_log ORDER BY id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]


def agent_tokens_today() -> dict[str, int]:
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(tokens_entrada),0) AS ent, COALESCE(SUM(tokens_salida),0) AS sal "
            "FROM agent_log WHERE fecha LIKE ?",
            (f"{today}%",),
        ).fetchone()
        return {"entrada": int(row["ent"]), "salida": int(row["sal"])}


def agent_emails_queued_today() -> int:
    """Correos que el agente encoló hoy (para el tope diario, se cuenta al encolar, no al enviar)."""
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM agent_log WHERE herramienta='enviar_correo' "
            "AND bloqueado_por_guarda='' AND fecha LIKE ?",
            (f"{today}%",),
        ).fetchone()
        return int(row["n"])


def already_emailed_today(recipient: str) -> bool:
    """Evita duplicados: ¿ya hay un correo a esta dirección encolado o enviado hoy?"""
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM outbox WHERE recipient=? AND status IN ('pending','sent') "
            "AND created_at LIKE ? LIMIT 1",
            (recipient.lower().strip(), f"{today}%"),
        ).fetchone()
        return row is not None


def list_recent_subjects_today(limit: int = 30) -> list[str]:
    """Asuntos ya usados hoy en `outbox`, para evitar correos con plantilla idéntica."""
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        rows = conn.execute(
            "SELECT subject FROM outbox WHERE status IN ('pending','sent') "
            "AND created_at LIKE ? ORDER BY id DESC LIMIT ?",
            (f"{today}%", max(1, int(limit))),
        ).fetchall()
        return [str(r["subject"] or "").strip() for r in rows if r["subject"]]


# 3 seguimientos = 4 correos en total por lead (04-dic-2026). Con el tope en 1, de los 100
# prospectos contactados en 11 días la MITAD recibió un solo correo y nunca más: en correo
# frío la mayoría de las respuestas no llega en el primer toque, así que el trabajo de
# encontrar y estudiar a esa persona se tiraba a la basura después de un intento. Cuatro
# toques espaciados es lo que aguanta un prospecto sin sentirse perseguido; el quinto ya
# molesta y hace que te reporten.
MAX_FOLLOWUPS_POR_LEAD = 3


def schedule_followup(lead_id: int, dias: int, motivo: str) -> int | None:
    """Programa un seguimiento. Máximo `MAX_FOLLOWUPS_POR_LEAD` por lead (ese número + 1
    correos en total) — devuelve None si el lead ya llegó al tope."""
    if count_followups_for_lead(lead_id) >= MAX_FOLLOWUPS_POR_LEAD:
        return None
    cuando = (datetime.now() + timedelta(days=max(1, dias))).strftime("%Y-%m-%d %H:%M:%S")
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO agent_followups (lead_id, programado_para, motivo, estado, created_at) "
            "VALUES (?,?,?,'pendiente',?)",
            (lead_id, cuando, motivo, _now()),
        )
        return int(cur.lastrowid)


def count_followups_for_lead(lead_id: int) -> int:
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM agent_followups WHERE lead_id=? AND estado!='cancelado'",
            (lead_id,),
        ).fetchone()
        return int(row["n"])


def list_due_followups(limit: int = 10) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM agent_followups WHERE estado='pendiente' AND programado_para <= ? "
            "ORDER BY programado_para ASC LIMIT ?",
            (_now(), limit),
        ).fetchall()
        return [dict(r) for r in rows]


def update_followup(followup_id: int, estado: str) -> None:
    with _conn() as conn:
        conn.execute("UPDATE agent_followups SET estado=? WHERE id=?", (estado, followup_id))


def cancel_followups_for_lead(lead_id: int) -> None:
    """Si el lead responde o pide la baja, no se le persigue más."""
    with _conn() as conn:
        conn.execute(
            "UPDATE agent_followups SET estado='cancelado' WHERE lead_id=? AND estado='pendiente'",
            (lead_id,),
        )


# ---------------------------------------------------- registro real de mercado

def summarize_silent_sent_batches(*, dias: int = 7) -> list[dict]:
    """Tandas REALMENTE enviadas hace `dias` o más en las que nadie respondió.

    Es el único dato honesto de 'silencio': se cuenta cuando ya pasó el plazo, no el
    día del envío (ese día todavía nadie tuvo tiempo de contestar). Agrupa por día de
    envío y nicho, y devuelve el conteo real de correos de esa tanda.
    """
    corte = (datetime.now() - timedelta(days=max(1, dias))).strftime("%Y-%m-%d")
    with _conn() as conn:
        rows = conn.execute(
            "SELECT SUBSTR(created_at, 1, 10) AS dia, "
            "       COALESCE(NULLIF(TRIM(nicho), ''), '(sin nicho)') AS nicho, "
            "       COUNT(*) AS cantidad "
            "FROM outbox WHERE status='sent' AND created_at IS NOT NULL "
            "AND SUBSTR(created_at, 1, 10) <= ? "
            "AND LOWER(TRIM(recipient)) NOT IN ("
            "    SELECT LOWER(TRIM(sender_email)) FROM processed_replies "
            "    WHERE sender_email IS NOT NULL"
            ") "
            "GROUP BY dia, nicho ORDER BY dia ASC",
            (corte,),
        ).fetchall()
        return [dict(r) for r in rows]



# ------------------------------------------------------- cola de contenido (redes)

# Un estado por etapa real de la pieza. `descartado` y `publicado` son finales.
# `revision` (2026-11-30): la pieza está renderizada y lista, pero el portero de la puerta
# (`ig_publisher._por_que_se_parece`) la paró por parecerse demasiado a un reel ya publicado.
# NO es `descartado` —nadie la ha tirado— y no puede seguir en `generado` o el ciclo la
# reintentaría cada quince minutos y llenaría el celular de avisos. Se queda aparcada hasta
# que Raymond decida: publicarla igual (vuelve a `generado`) o tirarla.
CONTENT_ESTADOS = ("borrador", "pendiente_aprobacion", "aprobado", "generado", "revision", "publicado", "descartado")
CONTENT_TIPOS = ("post", "video", "historia", "carrusel")


def enqueue_content(
    *, tipo: str, gancho: str, guion: str = "", caption: str = "",
    nicho: str = "", nota: str = "", caso_id: str = "", formato: str = "",
    color_fondo: str = "", escenario: str = "",
) -> int:
    """Mete una pieza en la cola como `borrador`. No valida la guarda de precios:
    eso lo hace `content_manager`, que es el único que debe encolar."""
    tipo = (tipo or "post").strip().lower()
    if tipo not in CONTENT_TIPOS:
        raise ValueError(f"tipo inválido: {tipo!r}")
    gancho = (gancho or "").strip()
    if not gancho:
        raise ValueError("el gancho no puede ir vacío")
    now = _now()
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO content_queue (tipo, nicho, gancho, guion, caption, estado, "
            "nota, caso_id, formato, color_fondo, escenario, created_at, updated_at) "
            "VALUES (?,?,?,?,?,'borrador',?,?,?,?,?,?,?)",
            (tipo, nicho, gancho, guion, caption, nota,
             (caso_id or "").strip(), (formato or "").strip(),
             (color_fondo or "").strip(), (escenario or "").strip(),
             now, now),
        )
        return int(cur.lastrowid)


def get_content(content_id: int) -> dict | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM content_queue WHERE id=?", (int(content_id),)).fetchone()
        return dict(row) if row else None


def list_content(*, estado: str = "", limit: int = 100) -> list[dict]:
    with _conn() as conn:
        if estado:
            rows = conn.execute(
                "SELECT * FROM content_queue WHERE estado=? ORDER BY id DESC LIMIT ?",
                (estado, int(limit)),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM content_queue ORDER BY id DESC LIMIT ?", (int(limit),)
            ).fetchall()
        return [dict(r) for r in rows]


def update_content(
    content_id: int, *, estado: str | None = None, archivo: str | None = None,
    nota: str | None = None, ig_media_id: str | None = None, error_ig: str | None = None,
    hashtags_ig: str | None = None,
) -> dict | None:
    """Cambia estado/archivo/nota/ig de una pieza. `publicado` sella `published_at`."""
    if estado is not None and estado not in CONTENT_ESTADOS:
        raise ValueError(f"estado inválido: {estado!r}")
    campos, valores = [], []
    if estado is not None:
        campos.append("estado=?")
        valores.append(estado)
        if estado == "publicado":
            campos.append("published_at=?")
            valores.append(_now())
    if archivo is not None:
        campos.append("archivo=?")
        valores.append(archivo)
    if nota is not None:
        campos.append("nota=?")
        valores.append(nota)
    if ig_media_id is not None:
        campos.append("ig_media_id=?")
        valores.append(ig_media_id)
    if error_ig is not None:
        campos.append("error_ig=?")
        valores.append(error_ig[:500])
    if hashtags_ig is not None:
        campos.append("hashtags_ig=?")
        valores.append(hashtags_ig[:500])
    if not campos:
        return get_content(content_id)
    campos.append("updated_at=?")
    valores.append(_now())
    valores.append(int(content_id))
    with _conn() as conn:
        conn.execute(f"UPDATE content_queue SET {', '.join(campos)} WHERE id=?", valores)
    return get_content(content_id)


# ------------------------------------------------------------------ anti-repetición global
# Ventanas diferenciadas por eje (sin importar si es Reel o carrusel):
#   - caso_id     : últimos 10 posts
#   - nicho       : últimos 5 posts
#   - color_fondo : último 1 post (impide 2 fondos iguales seguidos: carbón / hueso)
#   - formato     : último 1 post cuando haya múltiples formatos
#   - escenario   : último 1 post (especialmente en modo solo Reels / SerieSocio)
VENTANAS_ANTIREPETICION = {
    "caso_id": 10,
    "nicho": 5,
    "color_fondo": 1,
    "formato": 1,
    "escenario": 1,
}


def _extraer_meta_de_nota(nota: str) -> dict[str, str]:
    """Fallback para filas antiguas de `content_queue` que guardaban metadatos solo en `nota`."""
    import json as _json
    meta = {"caso_id": "", "formato": "", "color_fondo": "", "escenario": ""}
    for linea in str(nota or "").splitlines():
        s = linea.strip()
        if s.startswith("[socio]"):
            try:
                datos = _json.loads(s.removeprefix("[socio]").strip())
                plan = (datos or {}).get("plan") or {}
                caso = plan.get("caso") or {}
                if isinstance(caso, dict) and caso.get("caso"):
                    meta["caso_id"] = str(caso["caso"]).strip()
                if plan.get("formato"):
                    meta["formato"] = str(plan["formato"]).strip()
                if plan.get("visual"):
                    meta["color_fondo"] = str(plan["visual"]).strip()
            except Exception:
                pass
        elif s.startswith("[reel]"):
            for trozo in s.removeprefix("[reel]").split(";"):
                if "=" not in trozo:
                    continue
                k, v = trozo.split("=", 1)
                k, v = k.strip().lower(), v.strip()
                if k == "formato" and v and not meta["formato"]:
                    meta["formato"] = v
                elif k == "escena" and v and not meta["escenario"]:
                    meta["escenario"] = v
    return meta


def ultimas_piezas_globales(limit: int = 10) -> list[dict]:
    """Últimas `limit` piezas activas (Reels, carruseles, posts, historias) más recientes primero."""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM content_queue WHERE estado != 'descartado' "
            "ORDER BY id DESC LIMIT ?",
            (max(1, int(limit)),),
        ).fetchall()
    salida: list[dict] = []
    for r in rows:
        item = dict(r)
        fallback = _extraer_meta_de_nota(str(item.get("nota") or ""))
        for campo in ("caso_id", "formato", "color_fondo", "escenario"):
            if not str(item.get(campo) or "").strip() and fallback[campo]:
                item[campo] = fallback[campo]
        salida.append(item)
    return salida


def verificar_antirepeticion_global(
    *,
    caso_id: str = "",
    nicho: str = "",
    formato: str = "",
    color_fondo: str = "",
    escenario: str = "",
    solo_reels_serie: bool = False,
    recientes: list[dict] | None = None,
) -> list[str]:
    """Guarda dura en SQLite con ventanas diferenciadas (todos los tipos de pieza).

    - `caso_id`     : bloquea si apareció en los últimos 10 posts.
    - `nicho`       : bloquea si apareció en los últimos 5 posts (salvo 'general' o vacío).
    - `color_fondo` : bloquea si coincide con el último 1 post (alternar carbón/hueso).
    - `formato`     : bloquea si coincide con el último 1 post cuando hay múltiples formatos;
                      en modo `solo_reels_serie=True` (SerieSocio) exige variar `escenario` en vez de `formato`.
    """
    hist = ultimas_piezas_globales(limit=10) if recientes is None else list(recientes)
    motivos: list[str] = []

    def _norm(val: object) -> str:
        return str(val or "").strip().lower()

    cid = _norm(caso_id)
    if cid:
        ventana_caso = [_norm(p.get("caso_id")) for p in hist[:VENTANAS_ANTIREPETICION["caso_id"]]]
        if cid in ventana_caso:
            motivos.append(
                f"anti-repetición global: caso_id '{caso_id}' ya se usó en los últimos "
                f"{VENTANAS_ANTIREPETICION['caso_id']} posts"
            )

    nic = _norm(nicho)
    if nic and nic != "general":
        ventana_nicho = [_norm(p.get("nicho")) for p in hist[:VENTANAS_ANTIREPETICION["nicho"]]]
        if nic in ventana_nicho:
            motivos.append(
                f"anti-repetición global: nicho '{nicho}' ya se usó en los últimos "
                f"{VENTANAS_ANTIREPETICION['nicho']} posts"
            )

    col = _norm(color_fondo)
    if col:
        ventana_color = [_norm(p.get("color_fondo")) for p in hist[:VENTANAS_ANTIREPETICION["color_fondo"]]]
        if col in ventana_color:
            motivos.append(
                f"anti-repetición global: color_fondo '{color_fondo}' repite el post inmediatamente anterior"
            )

    fmt = _norm(formato)
    esc = _norm(escenario)
    if solo_reels_serie:
        if esc:
            ventana_esc = [_norm(p.get("escenario")) for p in hist[:VENTANAS_ANTIREPETICION["escenario"]]]
            if esc in ventana_esc:
                motivos.append(
                    f"anti-repetición global: escenario '{escenario}' repite el episodio inmediatamente anterior"
                )
    else:
        if fmt:
            ventana_fmt = [_norm(p.get("formato")) for p in hist[:VENTANAS_ANTIREPETICION["formato"]]]
            if fmt in ventana_fmt:
                motivos.append(
                    f"anti-repetición global: formato '{formato}' repite el post inmediatamente anterior"
                )

    return motivos


# ------------------------------------------------------------------ metricas de contenido
# Tabla aparte de `content_queue` a proposito: las metricas son serie de tiempo (24h y 7d).
# Sobrescribir `likes_ig` pierde la curva, que es donde esta la informacion.
# Diseno completo en `contexto/ciclo-insights.md`.

VENTANAS_METRICAS = ("24h", "7d")


def guardar_metricas(
    pieza_id: int, ventana: str, *, alcance: int = 0, vistas: int = 0, guardados: int = 0,
    compartidos: int = 0, comentarios_reales: int = 0, comentarios_emoji: int = 0,
    likes: int = 0, watch_time_ms: int = 0, duracion_s: float = 0.0,
    skip_rate_pct: float | None = None,
) -> dict:
    """Guarda (o reemplaza) la captura de una pieza en una ventana."""
    if ventana not in VENTANAS_METRICAS:
        raise ValueError(f"ventana invalida: {ventana!r}")
    retencion = None
    if duracion_s and watch_time_ms:
        retencion = round((watch_time_ms / 1000.0) / float(duracion_s) * 100.0, 2)
    skip_rate = round(float(skip_rate_pct), 2) if skip_rate_pct is not None else None
    with _conn() as conn:
        conn.execute(
            "INSERT INTO content_metrics (pieza_id, ventana, alcance, vistas, guardados, "
            "compartidos, comentarios_reales, comentarios_emoji, likes, watch_time_ms, "
            "duracion_s, retencion_pct, skip_rate_pct, capturado_en) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(pieza_id, ventana) DO UPDATE SET "
            "alcance=excluded.alcance, vistas=excluded.vistas, guardados=excluded.guardados, "
            "compartidos=excluded.compartidos, comentarios_reales=excluded.comentarios_reales, "
            "comentarios_emoji=excluded.comentarios_emoji, likes=excluded.likes, "
            "watch_time_ms=excluded.watch_time_ms, duracion_s=excluded.duracion_s, "
            "retencion_pct=excluded.retencion_pct, skip_rate_pct=excluded.skip_rate_pct, "
            "capturado_en=excluded.capturado_en",
            (int(pieza_id), ventana, int(alcance), int(vistas), int(guardados), int(compartidos),
             int(comentarios_reales), int(comentarios_emoji), int(likes), int(watch_time_ms),
             float(duracion_s), retencion, skip_rate, _now()),
        )
    return metricas_de(pieza_id, ventana) or {}


def metricas_de(pieza_id: int, ventana: str = "") -> dict | list[dict] | None:
    with _conn() as conn:
        if ventana:
            row = conn.execute(
                "SELECT * FROM content_metrics WHERE pieza_id=? AND ventana=?",
                (int(pieza_id), ventana),
            ).fetchone()
            return dict(row) if row else None
        rows = conn.execute(
            "SELECT * FROM content_metrics WHERE pieza_id=? ORDER BY ventana",
            (int(pieza_id),),
        ).fetchall()
        return [dict(r) for r in rows]


def piezas_por_capturar(
    ventana: str,
    *,
    horas_minimas: float,
    tipos: tuple[str, ...] = ("video", "carrusel", "post"),
) -> list[dict]:
    """Piezas publicadas (Reels, carruseles y/o posts) listas para capturar en `ventana`."""
    if ventana not in VENTANAS_METRICAS:
        raise ValueError(f"ventana invalida: {ventana!r}")
    tipos_ok = tuple(t for t in tipos if t in CONTENT_TIPOS)
    if not tipos_ok:
        return []
    placeholders = ",".join("?" for _ in tipos_ok)
    with _conn() as conn:
        rows = conn.execute(
            f"SELECT c.* FROM content_queue c "
            f"LEFT JOIN content_metrics m ON m.pieza_id = c.id AND m.ventana = ? "
            f"WHERE c.tipo IN ({placeholders}) AND c.estado = 'publicado' "
            f"  AND IFNULL(c.ig_media_id,'') <> '' AND c.published_at IS NOT NULL "
            f"  AND m.id IS NULL "
            f"  AND IFNULL(c.error_ig,'') NOT LIKE '%media_archivada_o_borrada%' "
            f"  AND (julianday(?) - julianday(c.published_at)) * 24.0 >= ? "
            f"ORDER BY c.published_at",
            (ventana, *tipos_ok, _now(), float(horas_minimas)),
        ).fetchall()
        return [dict(r) for r in rows]


def reels_por_capturar(ventana: str, *, horas_minimas: float) -> list[dict]:
    """Reels publicados hace mas de `horas_minimas` que aun no tienen esa ventana capturada."""
    return piezas_por_capturar(ventana, horas_minimas=horas_minimas, tipos=("video",))


def guardar_metricas_cuenta(
    fecha: str, *, alcance: int = 0, visitas_perfil: int = 0, seguidores: int = 0,
) -> None:
    """Metricas de CUENTA por dia. Las visitas al perfil no existen por pieza en Graph API."""
    with _conn() as conn:
        conn.execute(
            "INSERT INTO account_metrics (fecha, alcance, visitas_perfil, seguidores, capturado_en) "
            "VALUES (?,?,?,?,?) ON CONFLICT(fecha) DO UPDATE SET "
            "alcance=excluded.alcance, visitas_perfil=excluded.visitas_perfil, "
            "seguidores=excluded.seguidores, capturado_en=excluded.capturado_en",
            (fecha, int(alcance), int(visitas_perfil), int(seguidores), _now()),
        )


def metricas_cuenta(limite: int = 30) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM account_metrics ORDER BY fecha DESC LIMIT ?", (int(limite),)
        ).fetchall()
        return [dict(r) for r in rows]


def count_content_by_estado() -> dict[str, int]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT estado, COUNT(*) AS n FROM content_queue GROUP BY estado"
        ).fetchall()
        return {r["estado"]: int(r["n"]) for r in rows}


def content_created_today() -> int:
    """Piezas activas creadas hoy (excluye descartadas) para el tope diario del cerebro."""
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM content_queue WHERE estado!='descartado' AND created_at LIKE ?",
            (f"{today}%",),
        ).fetchone()
        return int(row["n"])


def content_created_today_by_tipo() -> dict[str, int]:
    """Desglose por tipo (`video`, `post`, `historia`, `carrusel`) de piezas activas creadas hoy."""
    today = datetime.now().strftime("%Y-%m-%d")
    conteo = {t: 0 for t in CONTENT_TIPOS}
    with _conn() as conn:
        rows = conn.execute(
            "SELECT tipo, COUNT(*) AS n FROM content_queue "
            "WHERE estado!='descartado' AND created_at LIKE ? GROUP BY tipo",
            (f"{today}%",),
        ).fetchall()
        for r in rows:
            t = str(r["tipo"] or "").strip().lower()
            if t in conteo:
                conteo[t] = int(r["n"])
    return conteo


def agent_content_cost_today_usd() -> float:
    """Lo que `content_brain` / Reels ha gastado hoy dentro del presupuesto compartido."""
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(costo_usd),0) AS usd FROM agent_log "
            "WHERE (herramienta LIKE 'content_brain%' OR herramienta LIKE 'reels:%') AND fecha LIKE ?",
            (f"{today}%",),
        ).fetchone()
        return float(row["usd"])


def ig_published_today() -> int:
    """Piezas realmente publicadas hoy en Instagram (tope diario duro de publicación)."""
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM content_queue WHERE estado='publicado' AND published_at LIKE ?",
            (f"{today}%",),
        ).fetchone()
        return int(row["n"])


def ig_published_today_by_tipo() -> dict[str, int]:
    """Desglose por tipo (`video`, `post`, `historia`, `carrusel`) publicado hoy en Instagram."""
    today = datetime.now().strftime("%Y-%m-%d")
    conteo = {t: 0 for t in CONTENT_TIPOS}
    with _conn() as conn:
        rows = conn.execute(
            "SELECT tipo, COUNT(*) AS n FROM content_queue "
            "WHERE estado='publicado' AND published_at LIKE ? GROUP BY tipo",
            (f"{today}%",),
        ).fetchall()
        for r in rows:
            t = str(r["tipo"] or "").strip().lower()
            if t in conteo:
                conteo[t] = int(r["n"])
    return conteo


def last_ig_published_datetime() -> datetime | None:
    """Fecha/hora de la última publicación real en Instagram."""
    with _conn() as conn:
        row = conn.execute(
            "SELECT published_at FROM content_queue WHERE estado='publicado' "
            "AND published_at IS NOT NULL AND TRIM(published_at)!='' "
            "ORDER BY published_at DESC, id DESC LIMIT 1"
        ).fetchone()
        if not row:
            return None
        try:
            return datetime.strptime(str(row["published_at"]), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None


def list_recent_hooks(limit: int = 40) -> list[str]:
    """Últimos ganchos encolados, para que el cerebro de contenido nunca se repita."""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT gancho FROM content_queue ORDER BY id DESC LIMIT ?",
            (max(1, int(limit)),),
        ).fetchall()
        return [str(r["gancho"]).strip() for r in rows if r["gancho"]]


def list_recent_video_nichos(dias: int = 20) -> set[str]:
    """Nichos de REEL (video) ya usados en los últimos `dias` días: prohibido repetir tema."""
    corte = (datetime.now() - timedelta(days=max(1, dias))).strftime("%Y-%m-%d %H:%M:%S")
    with _conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT nicho FROM content_queue WHERE tipo='video' AND created_at >= ? "
            "AND estado != 'descartado'",
            (corte,),
        ).fetchall()
        return {str(r["nicho"]).strip().lower() for r in rows if r["nicho"]}


def ultimo_reel_por_nicho() -> dict[str, str]:
    """Cuándo salió por última vez un REEL de cada nicho. Para soltar el más antiguo cuando
    todos están bloqueados y, si no, el motor se queda sin poder escribir ninguno."""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT nicho, MAX(created_at) AS ultimo FROM content_queue "
            "WHERE tipo='video' AND estado != 'descartado' AND nicho != '' GROUP BY nicho"
        ).fetchall()
        return {str(r["nicho"]).strip().lower(): str(r["ultimo"] or "") for r in rows}


def list_recent_market_signals(limit: int = 12) -> dict[str, list[str]]:
    """Dolores y respuestas reales recientes (SIN correos ni datos personales de terceros)."""
    with _conn() as conn:
        landing = conn.execute(
            "SELECT mensaje FROM landing_messages ORDER BY id DESC LIMIT ?",
            (max(1, int(limit)),),
        ).fetchall()
        replies = conn.execute(
            "SELECT intent, snippet FROM processed_replies "
            "WHERE intent IN ('interesado_cita', 'respuesta_recibida') "
            "ORDER BY rowid DESC LIMIT ?",
            (max(1, int(limit)),),
        ).fetchall()
        return {
            "landing": [str(r["mensaje"] or "").strip()[:240] for r in landing if r["mensaje"]],
            "respuestas": [
                f"[{r['intent']}] {str(r['snippet'] or '').strip()[:240]}"
                for r in replies if r["snippet"]
            ],
        }


# ------------------------------------------------------- monitor móvil (panel_api.py)

ETAPAS_CORREO_ACTIVO = ("contactado", "conversando", "esperando_precio_dueno", "interesado_cita")


def count_correos_activos() -> int:
    """Leads con una conversación de correo en curso (ni fríos, ni cerrados)."""
    with _conn() as conn:
        signos = ",".join("?" * len(ETAPAS_CORREO_ACTIVO))
        row = conn.execute(
            f"SELECT COUNT(*) AS n FROM leads WHERE stage IN ({signos})", ETAPAS_CORREO_ACTIVO
        ).fetchone()
        return int(row["n"])


def count_leads_creados_hoy() -> int:
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM leads WHERE created_at LIKE ?", (f"{today}%",)
        ).fetchone()
        return int(row["n"])


def count_seguimientos_pendientes() -> int:
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM agent_followups WHERE estado='pendiente'"
        ).fetchone()
        return int(row["n"])


def actualizar_engagement_ig(content_id: int, *, likes: int, comentarios: int) -> None:
    """Guarda el like_count/comments_count real que trae `ig_publisher.sincronizar_resultados_ig`
    desde la Graph API de Meta, para poder sumarlo después sin volver a llamar a Meta."""
    with _conn() as conn:
        conn.execute(
            "UPDATE content_queue SET likes_ig=?, comentarios_ig=? WHERE id=?",
            (int(likes), int(comentarios), int(content_id)),
        )
        conn.commit()


def list_piezas_ig_publicadas_dia(fecha: str, limit: int = 50) -> list[dict]:
    """Piezas publicadas ese día con su engagement real (Graph API) — para la pestaña
    'Comentarios IG' del panel. `fecha` en formato 'YYYY-MM-DD'."""
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, tipo, gancho, caption, comentarios_ig, likes_ig, published_at "
            "FROM content_queue WHERE estado='publicado' AND published_at LIKE ? "
            "ORDER BY published_at DESC LIMIT ?",
            (f"{fecha}%", limit),
        ).fetchall()
        return [dict(r) for r in rows]


def _leads_pausados() -> set[int]:
    import json

    raw = get_settings().get("leads_pausados", "[]")
    try:
        return {int(x) for x in json.loads(raw)}
    except Exception:
        return set()


def is_lead_pausado(lead_id: int) -> bool:
    return int(lead_id) in _leads_pausados()


def set_lead_pausado(lead_id: int, pausado: bool) -> None:
    """Pausa real: cancela los seguimientos programados y queda marcado en `settings`.

    No detiene un envío ya encolado en `outbox` (eso lo decide Raymond desde el panel de
    contenido/correos); detiene SOLO los recontactos automáticos futuros de este lead.
    """
    import json

    actuales = _leads_pausados()
    if pausado:
        actuales.add(int(lead_id))
        cancel_followups_for_lead(int(lead_id))
    else:
        actuales.discard(int(lead_id))
    update_settings({"leads_pausados": json.dumps(sorted(actuales))})


# ------------------------------------------------------- ventas reales (cobros cerrados)

def registrar_venta(
    *,
    cliente: str,
    proyecto: str,
    concepto: str,
    monto_usd: float = 0.0,
    monto_cop: int = 0,
    tasa_cambio: float = 0.0,
    canal: str = "directo",
    fecha: str | None = None,
    lead_id: int | None = None,
    notas: str = "",
) -> int:
    """Registra una venta real cobrada en `ventas` y deja rastro en `agent_log`."""
    init_db()
    fecha_val = (fecha or datetime.now().strftime("%Y-%m-%d")).strip()
    now = _now()
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO ventas (fecha, cliente, proyecto, concepto, monto_usd, monto_cop, "
            "tasa_cambio, canal, lead_id, notas, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                fecha_val,
                cliente.strip(),
                proyecto.strip(),
                concepto.strip(),
                float(monto_usd),
                int(monto_cop),
                float(tasa_cambio),
                canal.strip() or "directo",
                lead_id,
                notas.strip(),
                now,
            ),
        )
        venta_id = int(cur.lastrowid)
        conn.commit()
    resumen = (
        f"{concepto.strip()} · {cliente.strip()} · "
        f"${int(monto_cop):,} COP (${float(monto_usd):,.0f} USD)"
    ).replace(",", ".")
    log_agent_action(
        lead_id=lead_id,
        turno=0,
        modelo="manual",
        herramienta="venta_registrada",
        argumentos=f"{proyecto.strip()} ({canal.strip() or 'directo'})",
        resultado=resumen,
    )
    return venta_id


def list_ventas(limit: int = 50) -> list[dict]:
    try:
        with _conn() as conn:
            rows = conn.execute(
                "SELECT * FROM ventas ORDER BY fecha DESC, id DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
            return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []


def resumen_ventas() -> dict:
    try:
        with _conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cantidad, COALESCE(SUM(monto_cop), 0) AS total_cop, "
                "COALESCE(SUM(monto_usd), 0.0) AS total_usd, MAX(fecha) AS ultima_fecha "
                "FROM ventas"
            ).fetchone()
            return {
                "cantidad": int(row["cantidad"] or 0),
                "total_cop": int(row["total_cop"] or 0),
                "total_usd": round(float(row["total_usd"] or 0.0), 2),
                "ultima_fecha": str(row["ultima_fecha"] or ""),
            }
    except sqlite3.OperationalError:
        return {"cantidad": 0, "total_cop": 0, "total_usd": 0.0, "ultima_fecha": ""}


def resumen_ventas_mes(mes: str | None = None) -> dict:
    """Ingresos reales del mes indicado ('YYYY-MM'; por defecto el mes calendario actual)."""
    mes_val = (mes or datetime.now().strftime("%Y-%m")).strip()
    try:
        with _conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cantidad, COALESCE(SUM(monto_cop), 0) AS total_cop, "
                "COALESCE(SUM(monto_usd), 0.0) AS total_usd "
                "FROM ventas WHERE substr(fecha, 1, 7) = ?",
                (mes_val,),
            ).fetchone()
            return {
                "mes": mes_val,
                "cantidad": int(row["cantidad"] or 0),
                "total_cop": int(row["total_cop"] or 0),
                "total_usd": round(float(row["total_usd"] or 0.0), 2),
            }
    except sqlite3.OperationalError:
        return {"mes": mes_val, "cantidad": 0, "total_cop": 0, "total_usd": 0.0}


def historial_ventas_mensual(limit: int = 24) -> list[dict]:
    """Historial agrupado por mes ('YYYY-MM'), del más reciente al más antiguo."""
    try:
        with _conn() as conn:
            rows = conn.execute(
                "SELECT substr(fecha, 1, 7) AS mes, COUNT(*) AS cantidad, "
                "COALESCE(SUM(monto_cop), 0) AS total_cop, "
                "COALESCE(SUM(monto_usd), 0.0) AS total_usd "
                "FROM ventas GROUP BY substr(fecha, 1, 7) "
                "ORDER BY mes DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
            return [
                {
                    "mes": str(r["mes"] or ""),
                    "cantidad": int(r["cantidad"] or 0),
                    "total_cop": int(r["total_cop"] or 0),
                    "total_usd": round(float(r["total_usd"] or 0.0), 2),
                }
                for r in rows
            ]
    except sqlite3.OperationalError:
        return []





# ---------------------------------------------------------------------------
# Uso de agentes (router Lui ↔ Antigravity). Cada fila es una llamada REAL que
# ya terminó: nada estimado, nada proyectado. `cuota` dice de qué bolsillo salió
# ('api_propia' = saldo de Raymond, 'antigravity' = plan de Antigravity,
# 'suscripcion_claude_code' = la sesión de Lui, que no cobra por token).
# ---------------------------------------------------------------------------

def registrar_uso_agente(
    *,
    agente: str,
    modelo: str = "",
    tarea: str = "",
    categoria: str = "",
    tokens_entrada: int = 0,
    tokens_salida: int = 0,
    tokens_cache: int = 0,
    segundos: float = 0.0,
    costo_usd: float = 0.0,
    cuota: str = "",
    estado: str = "exito",
    conversacion: str = "",
) -> int:
    total = int(tokens_entrada) + int(tokens_salida)
    with _conn() as conn:
        cur = conn.execute(
            """INSERT INTO agente_uso
               (fecha, agente, modelo, tarea, categoria, tokens_entrada, tokens_salida,
                tokens_cache, tokens_total, segundos, costo_usd, cuota, estado, conversacion)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (_now(), agente, modelo, tarea[:400], categoria, int(tokens_entrada),
             int(tokens_salida), int(tokens_cache), total, float(segundos),
             float(costo_usd), cuota, estado, conversacion),
        )
        return int(cur.lastrowid or 0)


def uso_agentes(limit: int = 60) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM agente_uso ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def resumen_uso_agentes(dias: int = 7) -> list[dict]:
    """Agrupa por agente+modelo las llamadas de los últimos `dias` días."""
    desde = (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d 00:00:00")
    with _conn() as conn:
        rows = conn.execute(
            """SELECT agente, modelo, cuota,
                      COUNT(*) AS llamadas,
                      SUM(tokens_entrada) AS entrada,
                      SUM(tokens_salida) AS salida,
                      SUM(tokens_cache) AS cache,
                      SUM(tokens_total) AS total,
                      SUM(costo_usd) AS costo,
                      SUM(segundos) AS segundos
               FROM agente_uso WHERE fecha >= ?
               GROUP BY agente, modelo, cuota
               ORDER BY total DESC""",
            (desde,),
        ).fetchall()
    return [dict(r) for r in rows]
