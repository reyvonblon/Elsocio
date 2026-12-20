"""`PluginFactoria`: La Factoría del Clip bajo el núcleo genérico de Lui.

Sigue el contrato `NegocioPlugin` de `scripts/nucleo/plugin.py` tal cual (no se toca).
Lui decide aquí qué VOD escanear y qué clip publicar; la tubería mecánica (descarga,
transcripción, render, publicación real) vive aparte en el S5 (`scheduler_s5.py`,
`auto_watcher.py`, `hp_clip_worker.py`) y este plugin NUNCA la duplica ni la toca.

IMPORTANTE sobre `ruta_db()`: mientras se construye y prueba este plugin (Fase de
desarrollo en el Mac), `ruta_db()` apunta a una COPIA LOCAL de prueba de
`factoria.db`, nunca al archivo real del S5. En producción (fase de despliegue al S5,
pendiente) debe apuntar a `~/factoria_clip/data/factoria.db` en ese nodo — ver
`RUTA_DB_PRODUCCION_S5` más abajo, que documenta esa ruta real sin usarla todavía.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent
_PROJECT_ROOT = _SCRIPTS_DIR.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import llm_router  # noqa: E402

from scripts.nucleo.plugin import Decision, Guardas, NegocioPlugin  # noqa: E402

# Documentativo: la ruta real en producción. NUNCA se usa como default de ruta_db()
# en esta fase — el despliegue al S5 es un paso posterior, separado de este plugin.
RUTA_DB_PRODUCCION_S5 = "~/factoria_clip/data/factoria.db"

# Ruta de la copia LOCAL de prueba usada mientras se construye/prueba el plugin en el
# Mac. Puede sobreescribirse con la env var FACTORIA_DB_PRUEBA (p.ej. desde el test
# manual) para no hardcodear una ruta de /private/tmp en el código del repo.
_RUTA_PRUEBA_DEFAULT = str(
    Path.home() / "Desktop" / "Proyectos_IA" / "El Socio" / "data" / "factoria_prueba.db"
)

_SCORE_GRIS_MIN = 55
_SCORE_GRIS_MAX = 75
_MAX_INTENTOS = 3

_RUTA_APRENDIZAJES = _PROJECT_ROOT / "data" / "memoria" / "factoria" / "aprendizajes.md"


# ---------------------------------------------------------------------------
# Herramientas puras: cada una abre su propia conexión sqlite3 y devuelve
# (ok: bool, mensaje: str). Nada de estado compartido entre llamadas.
# ---------------------------------------------------------------------------

def listar_vods_pendientes(ruta_db: str) -> tuple[bool, str]:
    try:
        conn = sqlite3.connect(ruta_db)
        conn.row_factory = sqlite3.Row
        try:
            filas = conn.execute(
                """
                SELECT v.id, v.titulo, v.duracion_seg, v.url_vod, v.intentos,
                       s.nombre AS streamer_nombre, s.prioridad, s.rpm_promedio_usd,
                       s.vistas_totales
                FROM streams_vods v
                JOIN streamers_objetivo s ON s.id = v.streamer_id
                WHERE v.estado = 'pendiente'
                ORDER BY s.prioridad DESC, v.detectado_en ASC
                """
            ).fetchall()
        finally:
            conn.close()
        datos = [dict(f) for f in filas]
        return True, json.dumps(datos, ensure_ascii=False)
    except sqlite3.Error as err:
        return False, f"error_sql: {err}"


def decidir_procesar_vod(ruta_db: str, vod_id: int, procesar: bool, motivo: str) -> tuple[bool, str]:
    nuevo_estado = "escaneado" if procesar else "error"
    try:
        conn = sqlite3.connect(ruta_db)
        try:
            cur = conn.execute(
                "UPDATE streams_vods SET estado = ?, motivo_lui = ? WHERE id = ?",
                (nuevo_estado, motivo, vod_id),
            )
            if cur.rowcount == 0:
                conn.rollback()
                return False, f"vod_id {vod_id} no existe"
            conn.execute(
                """
                INSERT INTO decisiones_lui (negocio, entidad, accion, resultado, motivo, nodo)
                VALUES ('factoria', ?, 'decidir_procesar_vod', ?, ?, 'mac')
                """,
                (f"vod:{vod_id}", nuevo_estado, motivo),
            )
            conn.commit()
        finally:
            conn.close()
        return True, f"vod {vod_id} -> estado={nuevo_estado}"
    except sqlite3.Error as err:
        return False, f"error_sql: {err}"


def decidir_publicacion(
    ruta_db: str,
    clip_id: int,
    publicar: bool,
    motivo: str,
    titulo_alt: str | None = None,
) -> tuple[bool, str]:
    nuevo_estado = "en_cola" if publicar else "descartado"
    try:
        conn = sqlite3.connect(ruta_db)
        try:
            if titulo_alt:
                cur = conn.execute(
                    "UPDATE clips SET estado = ?, motivo_lui = ?, titulo_amarillista = ? WHERE id = ?",
                    (nuevo_estado, motivo, titulo_alt, clip_id),
                )
            else:
                cur = conn.execute(
                    "UPDATE clips SET estado = ?, motivo_lui = ? WHERE id = ?",
                    (nuevo_estado, motivo, clip_id),
                )
            if cur.rowcount == 0:
                conn.rollback()
                return False, f"clip_id {clip_id} no existe"
            conn.execute(
                """
                INSERT INTO decisiones_lui (negocio, entidad, accion, resultado, motivo, nodo)
                VALUES ('factoria', ?, 'decidir_publicacion', ?, ?, 'mac')
                """,
                (f"clip:{clip_id}", nuevo_estado, motivo),
            )
            conn.commit()
        finally:
            conn.close()
        return True, f"clip {clip_id} -> estado={nuevo_estado}"
    except sqlite3.Error as err:
        return False, f"error_sql: {err}"


def reintentar_vod(ruta_db: str, vod_id: int, motivo: str) -> tuple[bool, str]:
    try:
        conn = sqlite3.connect(ruta_db)
        try:
            fila = conn.execute(
                "SELECT intentos FROM streams_vods WHERE id = ?", (vod_id,)
            ).fetchone()
            if fila is None:
                return False, f"vod_id {vod_id} no existe"
            intentos_actual = int(fila[0])
            if intentos_actual >= _MAX_INTENTOS:
                return False, f"vod {vod_id} ya tiene {intentos_actual} intentos (tope {_MAX_INTENTOS}), no se reintenta"
            conn.execute(
                "UPDATE streams_vods SET estado = 'pendiente', intentos = intentos + 1, motivo_lui = ? WHERE id = ?",
                (motivo, vod_id),
            )
            conn.execute(
                """
                INSERT INTO decisiones_lui (negocio, entidad, accion, resultado, motivo, nodo)
                VALUES ('factoria', ?, 'reintentar_vod', 'pendiente', ?, 'mac')
                """,
                (f"vod:{vod_id}", motivo),
            )
            conn.commit()
        finally:
            conn.close()
        return True, f"vod {vod_id} -> reintento {intentos_actual + 1}/{_MAX_INTENTOS}"
    except sqlite3.Error as err:
        return False, f"error_sql: {err}"


def ajustar_streamer(
    ruta_db: str,
    streamer_id: int,
    motivo: str,
    prioridad: int | None = None,
    activo: bool | None = None,
) -> tuple[bool, str]:
    if prioridad is None and activo is None:
        return False, "nada que ajustar: prioridad y activo vienen ambos vacíos"
    try:
        conn = sqlite3.connect(ruta_db)
        try:
            campos = []
            valores = []
            if prioridad is not None:
                campos.append("prioridad = ?")
                valores.append(int(prioridad))
            if activo is not None:
                campos.append("activo = ?")
                valores.append(1 if activo else 0)
            valores.append(streamer_id)
            cur = conn.execute(
                f"UPDATE streamers_objetivo SET {', '.join(campos)} WHERE id = ?",
                valores,
            )
            if cur.rowcount == 0:
                conn.rollback()
                return False, f"streamer_id {streamer_id} no existe"
            conn.execute(
                """
                INSERT INTO decisiones_lui (negocio, entidad, accion, resultado, motivo, nodo)
                VALUES ('factoria', ?, 'ajustar_streamer', ?, ?, 'mac')
                """,
                (f"streamer:{streamer_id}", ", ".join(campos), motivo),
            )
            conn.commit()
        finally:
            conn.close()
        return True, f"streamer {streamer_id} ajustado ({', '.join(campos)})"
    except sqlite3.Error as err:
        return False, f"error_sql: {err}"


def consultar_rendimiento(ruta_db: str, dias: int = 14) -> tuple[bool, str]:
    try:
        conn = sqlite3.connect(ruta_db)
        conn.row_factory = sqlite3.Row
        try:
            filas = conn.execute(
                """
                SELECT c.id AS clip_id, c.titulo_amarillista, c.score_viral, c.estado,
                       m.vistas, m.likes, m.comentarios, m.compartidos, m.guardados,
                       m.retencion_pct, mo.ingresos_usd, mo.rpm_usd
                FROM clips c
                LEFT JOIN publicaciones p ON p.clip_id = c.id
                LEFT JOIN metricas_video m ON m.publicacion_id = p.id
                LEFT JOIN monetizacion_video mo ON mo.publicacion_id = p.id
                WHERE c.creado_en >= datetime('now', ?)
                ORDER BY c.creado_en DESC
                """,
                (f"-{int(dias)} days",),
            ).fetchall()
        finally:
            conn.close()
        datos = [dict(f) for f in filas]
        return True, json.dumps(datos, ensure_ascii=False)
    except sqlite3.Error as err:
        return False, f"error_sql: {err}"


def anotar_aprendizaje(texto: str, etiqueta: str = "") -> tuple[bool, str]:
    try:
        _RUTA_APRENDIZAJES.parent.mkdir(parents=True, exist_ok=True)
        existe = _RUTA_APRENDIZAJES.exists()
        fecha = datetime.now().strftime("%Y-%m-%d %H:%M")
        etiqueta_fmt = f" [{etiqueta}]" if etiqueta else ""
        linea = f"- [{fecha}]{etiqueta_fmt} {texto.strip()}\n"
        with open(_RUTA_APRENDIZAJES, "a", encoding="utf-8") as f:
            if not existe:
                f.write("# Aprendizajes de Lui — La Factoría del Clip\n\n")
            f.write(linea)
        return True, "aprendizaje anotado"
    except OSError as err:
        return False, f"error_io: {err}"


# ---------------------------------------------------------------------------
# Plugin
# ---------------------------------------------------------------------------

HERRAMIENTAS_FACTORIA: list[dict] = [
    {
        "name": "listar_vods_pendientes",
        "description": "Lista los VODs con estado='pendiente', con su streamer (nombre, prioridad, rpm promedio, vistas totales), duración y título.",
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
        "strict": True,
    },
    {
        "name": "decidir_procesar_vod",
        "description": "Decide si un VOD pendiente se escanea (estado -> escaneado) o se descarta (estado -> error), dejando el motivo registrado.",
        "input_schema": {
            "type": "object",
            "properties": {
                "vod_id": {"type": "integer"},
                "procesar": {"type": "boolean"},
                "motivo": {"type": "string"},
            },
            "required": ["vod_id", "procesar", "motivo"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "decidir_publicacion",
        "description": "Decide si un clip se publica (estado -> en_cola) o se descarta (estado -> descartado), con motivo y título alternativo opcional.",
        "input_schema": {
            "type": "object",
            "properties": {
                "clip_id": {"type": "integer"},
                "publicar": {"type": "boolean"},
                "motivo": {"type": "string"},
                "titulo_alt": {"type": "string"},
            },
            "required": ["clip_id", "publicar", "motivo"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "reintentar_vod",
        "description": "Reintenta un VOD en error (estado -> pendiente, intentos+1). Rechazado si ya tiene 3 o más intentos.",
        "input_schema": {
            "type": "object",
            "properties": {
                "vod_id": {"type": "integer"},
                "motivo": {"type": "string"},
            },
            "required": ["vod_id", "motivo"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "ajustar_streamer",
        "description": "Ajusta prioridad y/o estado activo de un streamer objetivo, con motivo.",
        "input_schema": {
            "type": "object",
            "properties": {
                "streamer_id": {"type": "integer"},
                "prioridad": {"type": "integer"},
                "activo": {"type": "boolean"},
                "motivo": {"type": "string"},
            },
            "required": ["streamer_id", "motivo"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "consultar_rendimiento",
        "description": "Trae clips de los últimos N días con sus métricas (vistas, likes, retención) y monetización si existe.",
        "input_schema": {
            "type": "object",
            "properties": {"dias": {"type": "integer"}},
            "required": [],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "name": "anotar_aprendizaje",
        "description": "Anota un aprendizaje en data/memoria/factoria/aprendizajes.md para no repetir el mismo análisis.",
        "input_schema": {
            "type": "object",
            "properties": {
                "texto": {"type": "string"},
                "etiqueta": {"type": "string"},
            },
            "required": ["texto"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


class PluginFactoria(NegocioPlugin):
    clave = "factoria"
    nombre_humano = "La Factoría del Clip"

    def ruta_db(self):
        # Fase de desarrollo/prueba: copia local. En producción (pendiente de
        # desplegar) será RUTA_DB_PRODUCCION_S5 en el nodo s5.
        return os.environ.get("FACTORIA_DB_PRUEBA", _RUTA_PRUEBA_DEFAULT)

    def frentes(self) -> list:
        # La tubería mecánica de Factoría (descarga, scraping, render) ya existe
        # aparte en scheduler_s5.py / auto_watcher.py / hp_clip_worker.py. No se
        # duplica aquí: por ahora sin frentes propios.
        return []

    def evaluar_despertar(self, reportes: dict, fallos: dict) -> Decision:
        try:
            from zoneinfo import ZoneInfo
            ahora_co = datetime.now(ZoneInfo("America/Bogota"))
        except Exception:
            from datetime import timedelta, timezone
            ahora_co = datetime.now(timezone.utc) - timedelta(hours=5)

        es_lunes_9am = ahora_co.weekday() == 0 and ahora_co.hour == 9

        try:
            ok, datos_raw = listar_vods_pendientes(self.ruta_db())
            vods_pendientes = json.loads(datos_raw) if ok else []
        except (json.JSONDecodeError, TypeError):
            vods_pendientes = []

        vods_sin_motivo = [v for v in vods_pendientes if not v.get("motivo_lui")]

        vods_error = 0
        try:
            conn = sqlite3.connect(self.ruta_db())
            try:
                vods_error = conn.execute(
                    "SELECT COUNT(*) FROM streams_vods WHERE estado = 'error' AND intentos < ?",
                    (_MAX_INTENTOS,),
                ).fetchone()[0]
            finally:
                conn.close()
        except sqlite3.Error:
            vods_error = 0

        clips_zona_gris = 0
        try:
            conn = sqlite3.connect(self.ruta_db())
            try:
                clips_zona_gris = conn.execute(
                    "SELECT COUNT(*) FROM clips WHERE score_viral BETWEEN ? AND ? AND estado = 'en_cola'",
                    (_SCORE_GRIS_MIN, _SCORE_GRIS_MAX),
                ).fetchone()[0]
            finally:
                conn.close()
        except sqlite3.Error:
            clips_zona_gris = 0

        if vods_sin_motivo:
            return Decision(
                despertar=True,
                motivo=f"{len(vods_sin_motivo)} VOD(s) pendiente(s) sin decisión de Lui",
                instruccion="Revisa listar_vods_pendientes y decide cuáles procesar.",
                urgencia="normal",
            )
        if clips_zona_gris >= 1:
            return Decision(
                despertar=True,
                motivo=f"{clips_zona_gris} clip(s) en zona gris de score ({_SCORE_GRIS_MIN}-{_SCORE_GRIS_MAX})",
                instruccion="Revisa esos clips y decide publicar o descartar.",
                urgencia="normal",
            )
        if vods_error >= 2:
            return Decision(
                despertar=True,
                motivo=f"{vods_error} VOD(s) en error con intentos < {_MAX_INTENTOS}",
                instruccion="Evalúa si conviene reintentar_vod en alguno.",
                urgencia="normal",
            )
        if es_lunes_9am:
            return Decision(
                despertar=True,
                motivo="chequeo semanal (lunes 09:00 Colombia)",
                instruccion="Revisa consultar_rendimiento de los últimos 14 días y ajusta prioridades de streamers si hace falta.",
                urgencia="normal",
            )
        return Decision(despertar=False, motivo="sin_novedades_factoria")

    def system_prompt(self) -> str:
        return (
            "Eres Lui decidiendo, para La Factoría del Clip, qué VOD de streaming "
            "procesar y qué clip ya generado publicar o descartar. No generas clips "
            "ni los editas: solo decides sobre lo que ya existe en la base (VODs "
            "pendientes y clips en zona gris de score). Antes de decidir, si existe "
            "data/memoria/factoria/aprendizajes.md, léelo para no repetir errores ya "
            "identificados. Prioriza streamers con mayor prioridad y mejor rpm "
            "promedio. Un VOD solo se reintenta si tiene menos de 3 intentos. Cada "
            "decisión debe traer un motivo breve y verificable, nunca una excusa "
            "genérica. No inventes datos que no vienen de las herramientas."
        )

    def contexto_inicial(self) -> str:
        partes = []
        ok, datos = listar_vods_pendientes(self.ruta_db())
        if ok:
            partes.append(f"VODs pendientes: {datos}")
        else:
            partes.append(f"VODs pendientes: error al leer ({datos})")

        try:
            conn = sqlite3.connect(self.ruta_db())
            conn.row_factory = sqlite3.Row
            try:
                filas = conn.execute(
                    "SELECT id, titulo_amarillista, score_viral FROM clips WHERE score_viral BETWEEN ? AND ? AND estado = 'en_cola'",
                    (_SCORE_GRIS_MIN, _SCORE_GRIS_MAX),
                ).fetchall()
            finally:
                conn.close()
            partes.append(f"Clips en zona gris ({_SCORE_GRIS_MIN}-{_SCORE_GRIS_MAX}): {json.dumps([dict(f) for f in filas], ensure_ascii=False)}")
        except sqlite3.Error as err:
            partes.append(f"Clips en zona gris: error al leer ({err})")

        if _RUTA_APRENDIZAJES.exists():
            partes.append(f"Hay aprendizajes previos en {_RUTA_APRENDIZAJES}")

        return "\n".join(partes)

    def herramientas(self) -> list:
        return list(HERRAMIENTAS_FACTORIA)

    def nivel_llm(self) -> str:
        return llm_router.NIVEL_HAIKU

    def ejecutar_herramienta(self, nombre: str, args: dict):
        args = args or {}
        ruta = self.ruta_db()
        if nombre == "listar_vods_pendientes":
            return listar_vods_pendientes(ruta)
        if nombre == "decidir_procesar_vod":
            return decidir_procesar_vod(ruta, args["vod_id"], args["procesar"], args.get("motivo", ""))
        if nombre == "decidir_publicacion":
            return decidir_publicacion(
                ruta, args["clip_id"], args["publicar"], args.get("motivo", ""), args.get("titulo_alt"),
            )
        if nombre == "reintentar_vod":
            return reintentar_vod(ruta, args["vod_id"], args.get("motivo", ""))
        if nombre == "ajustar_streamer":
            return ajustar_streamer(
                ruta, args["streamer_id"], args.get("motivo", ""), args.get("prioridad"), args.get("activo"),
            )
        if nombre == "consultar_rendimiento":
            return consultar_rendimiento(ruta, args.get("dias", 14))
        if nombre == "anotar_aprendizaje":
            return anotar_aprendizaje(args["texto"], args.get("etiqueta", ""))
        return False, f"herramienta desconocida: {nombre}"

    def pulso(self) -> dict:
        return {"clave": self.clave, "nombre_humano": self.nombre_humano}

    def guardas(self) -> Guardas:
        return Guardas(
            max_turnos=5,
            clave_tope_env="FACTORIA_MAX_DAILY_USD",
            requiere_editor=frozenset({"decidir_publicacion"}),
        )
