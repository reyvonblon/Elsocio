"""BD de control de procedimientos (Fase 2 — memoria de procedimientos): índice de los
.md en `procedimientos` (el .md es la fuente de verdad, la BD solo cachea para consultar
rápido) + historial de ejecuciones y pasos. Mismo patrón de `asegurar_tabla()`
idempotente que `lease.py`/`acciones.py`/`investigacion_db.py`.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_PROJECT_ROOT = _SCRIPTS_DIR.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from scripts.nucleo import procedimientos  # noqa: E402


def asegurar_tabla(conn: sqlite3.Connection) -> None:
    """CREATE TABLE IF NOT EXISTS, idempotente. Seguro de llamar en cada arranque."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS procedimientos (
          slug            TEXT PRIMARY KEY,
          negocio         TEXT NOT NULL,
          titulo          TEXT NOT NULL,
          estado          TEXT NOT NULL DEFAULT 'borrador' CHECK (estado IN ('borrador','vigente','retirado')),
          origen          TEXT NOT NULL CHECK (origen IN ('raymond','claude_code','lui_propuesta')),
          version         INTEGER NOT NULL DEFAULT 1,
          n_pasos         INTEGER NOT NULL DEFAULT 0,
          ruta_md         TEXT NOT NULL,
          creado_en       TEXT NOT NULL DEFAULT (datetime('now')),
          actualizado_en  TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS procedimiento_ejecuciones (
          id            INTEGER PRIMARY KEY AUTOINCREMENT,
          slug          TEXT NOT NULL REFERENCES procedimientos(slug),
          version_proc  INTEGER NOT NULL,
          contexto      TEXT NOT NULL DEFAULT '{}',
          estado        TEXT NOT NULL DEFAULT 'abierta' CHECK (estado IN ('abierta','ok','fallida','abandonada')),
          abierta_en    TEXT NOT NULL DEFAULT (datetime('now')),
          cerrada_en    TEXT NOT NULL DEFAULT '',
          resultado     TEXT NOT NULL DEFAULT '',
          revisada      INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS procedimiento_pasos_log (
          id           INTEGER PRIMARY KEY AUTOINCREMENT,
          ejecucion_id INTEGER NOT NULL REFERENCES procedimiento_ejecuciones(id),
          paso_id      TEXT NOT NULL,
          estado       TEXT NOT NULL CHECK (estado IN ('ok','fallido','saltado','manual_pendiente')),
          nota         TEXT NOT NULL DEFAULT '',
          registrado_en TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_pasos_log_ej ON procedimiento_pasos_log (ejecucion_id)"
    )
    conn.commit()


def sincronizar_indice(conn: sqlite3.Connection, negocio: str, carpeta_procedimientos) -> int:
    """Lee todos los .md en `carpeta_procedimientos` y hace UPSERT en `procedimientos`.
    El .md es la fuente de verdad: si hay discrepancia, gana el archivo. Devuelve cuántos
    procedimientos se sincronizaron."""
    asegurar_tabla(conn)

    from pathlib import Path

    carpeta = Path(carpeta_procedimientos)
    if not carpeta.exists():
        return 0

    n = 0
    for ruta_md in sorted(carpeta.glob("*.md")):
        try:
            proc = procedimientos.parsear(ruta_md)
        except Exception:
            continue
        if proc.negocio and proc.negocio != negocio:
            continue
        conn.execute(
            """
            INSERT INTO procedimientos
              (slug, negocio, titulo, estado, origen, version, n_pasos, ruta_md, actualizado_en)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(slug) DO UPDATE SET
              negocio = excluded.negocio,
              titulo = excluded.titulo,
              estado = excluded.estado,
              origen = excluded.origen,
              version = excluded.version,
              n_pasos = excluded.n_pasos,
              ruta_md = excluded.ruta_md,
              actualizado_en = datetime('now')
            """,
            (
                proc.slug, negocio, proc.titulo, proc.estado, proc.origen,
                proc.version, len(proc.pasos), str(ruta_md),
            ),
        )
        n += 1
    conn.commit()
    return n


def abrir_ejecucion(conn: sqlite3.Connection, slug: str, contexto: dict) -> int:
    """Inserta en `procedimiento_ejecuciones` con estado='abierta' y la `version` actual
    del procedimiento (de la tabla `procedimientos`). Devuelve el id nuevo."""
    asegurar_tabla(conn)
    fila = conn.execute(
        "SELECT version FROM procedimientos WHERE slug = ?", (slug,)
    ).fetchone()
    version_proc = int(fila[0]) if fila else 1
    cur = conn.execute(
        "INSERT INTO procedimiento_ejecuciones (slug, version_proc, contexto) VALUES (?, ?, ?)",
        (slug, version_proc, json.dumps(contexto or {}, ensure_ascii=False)),
    )
    conn.commit()
    return int(cur.lastrowid)


def registrar_paso(conn: sqlite3.Connection, ejecucion_id: int, paso_id: str, estado: str, nota: str = "") -> None:
    """Agrega una fila al log de pasos de una ejecución."""
    asegurar_tabla(conn)
    conn.execute(
        "INSERT INTO procedimiento_pasos_log (ejecucion_id, paso_id, estado, nota) "
        "VALUES (?, ?, ?, ?)",
        (ejecucion_id, paso_id, estado, nota),
    )
    conn.commit()


def cerrar_ejecucion(conn: sqlite3.Connection, ejecucion_id: int, exito: bool, resultado: str = "") -> None:
    """estado='ok' si exito, 'fallida' si no. Si no exito, `revisada` queda en 0 — esa es
    la deuda pendiente que `deuda_procedimientos_pendiente()` reportará."""
    asegurar_tabla(conn)
    estado = "ok" if exito else "fallida"
    conn.execute(
        "UPDATE procedimiento_ejecuciones SET estado = ?, cerrada_en = datetime('now'), "
        "resultado = ? WHERE id = ?",
        (estado, resultado, ejecucion_id),
    )
    conn.commit()


def ejecuciones_fallidas_sin_revisar(conn: sqlite3.Connection, negocio: str) -> list:
    """Filas de `procedimiento_ejecuciones` con estado='fallida' AND revisada=0, para el
    `negocio` dado (join con `procedimientos` por slug para filtrar por negocio)."""
    asegurar_tabla(conn)
    filas = conn.execute(
        """
        SELECT e.id, e.slug, e.version_proc, e.contexto, e.estado, e.abierta_en,
               e.cerrada_en, e.resultado, e.revisada
        FROM procedimiento_ejecuciones e
        JOIN procedimientos p ON p.slug = e.slug
        WHERE p.negocio = ? AND e.estado = 'fallida' AND e.revisada = 0
        ORDER BY e.id ASC
        """,
        (negocio,),
    ).fetchall()
    campos = (
        "id", "slug", "version_proc", "contexto", "estado", "abierta_en",
        "cerrada_en", "resultado", "revisada",
    )
    return [dict(zip(campos, f)) for f in filas]


def marcar_revisada(conn: sqlite3.Connection, ejecucion_id: int) -> None:
    asegurar_tabla(conn)
    conn.execute(
        "UPDATE procedimiento_ejecuciones SET revisada = 1 WHERE id = ?", (ejecucion_id,)
    )
    conn.commit()


if __name__ == "__main__":
    import os
    import sys
    import tempfile
    from pathlib import Path

    _PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
    if str(_PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(_PROJECT_ROOT))

    from scripts.nucleo.procedimientos import Paso, Procedimiento  # noqa: E402
    from scripts.nucleo.procedimientos import escribir  # noqa: E402

    fd, ruta_tmp_db = tempfile.mkstemp(suffix=".db", prefix="procedimientos_test_")
    os.close(fd)
    conn = sqlite3.connect(ruta_tmp_db)
    try:
        with tempfile.TemporaryDirectory() as tmpdir_md:
            carpeta = Path(tmpdir_md)

            proc_a = Procedimiento(
                slug="proc-a", negocio="el_socio", titulo="Procedimiento A",
                estado="vigente", origen="raymond", version=1,
                objetivo="x", cuando_se_usa="y", que_hace_falta="z",
                pasos=[
                    Paso(id="p1", orden=10, titulo="Uno", texto="texto 1", herramienta="ninguna", critico=False, version=1),
                    Paso(id="p2", orden=20, titulo="Dos", texto="texto 2", herramienta="ninguna", critico=False, version=1),
                ],
                ruta=carpeta / "proc-a.md",
            )
            proc_b = Procedimiento(
                slug="proc-b", negocio="el_socio", titulo="Procedimiento B",
                estado="borrador", origen="lui_propuesta", version=1,
                objetivo="x", cuando_se_usa="y", que_hace_falta="z",
                pasos=[Paso(id="p1", orden=10, titulo="Único", texto="texto único", herramienta="ninguna", critico=False, version=1)],
                ruta=carpeta / "proc-b.md",
            )
            escribir(proc_a)
            escribir(proc_b)

            n = sincronizar_indice(conn, "el_socio", carpeta)
            assert n == 2, n
            print("(1) OK: sincronizar_indice indexó 2 procedimientos")

            fila_a = conn.execute(
                "SELECT estado, version, n_pasos FROM procedimientos WHERE slug = 'proc-a'"
            ).fetchone()
            assert fila_a == ("vigente", 1, 2), fila_a
            print("(2) OK: UPSERT refleja estado/version/n_pasos del .md")

            ejecucion_id = abrir_ejecucion(conn, "proc-a", {"motivo": "prueba"})
            assert isinstance(ejecucion_id, int) and ejecucion_id > 0
            registrar_paso(conn, ejecucion_id, "p1", "ok", nota="salió bien")
            registrar_paso(conn, ejecucion_id, "p2", "ok", nota="también")
            cerrar_ejecucion(conn, ejecucion_id, exito=True, resultado="todo ok")
            print("(3) OK: ejecución abierta, 2 pasos registrados, cerrada con éxito")

            ejecucion_id_2 = abrir_ejecucion(conn, "proc-a", {})
            registrar_paso(conn, ejecucion_id_2, "p1", "fallido", nota="se cayó la red")
            cerrar_ejecucion(conn, ejecucion_id_2, exito=False, resultado="falló p1")

            fallidas = ejecuciones_fallidas_sin_revisar(conn, "el_socio")
            assert [f["id"] for f in fallidas] == [ejecucion_id_2], fallidas
            print("(4) OK: ejecución fallida aparece en ejecuciones_fallidas_sin_revisar")

            marcar_revisada(conn, ejecucion_id_2)
            fallidas_despues = ejecuciones_fallidas_sin_revisar(conn, "el_socio")
            assert fallidas_despues == []
            print("(5) OK: marcar_revisada la saca de la lista")

        print("TODOS LOS TESTS DE procedimientos_db.py PASARON")
    finally:
        conn.close()
        for suf in ("", "-wal", "-shm", "-journal"):
            try:
                os.remove(ruta_tmp_db + suf)
            except OSError:
                pass
