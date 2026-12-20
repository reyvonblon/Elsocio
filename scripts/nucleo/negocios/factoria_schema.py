"""Migraciones idempotentes para `factoria.db` (La Factoría del Clip, vive en el S5).

Pensado para correr vía SSH contra `~/factoria_clip/data/factoria.db` en el nodo s5, o
contra una copia local de prueba durante el desarrollo del `PluginFactoria`. Cada
sentencia es segura de re-ejecutar: los `ALTER TABLE ... ADD COLUMN` ignoran
puntualmente el error "duplicate column name", y las tablas nuevas usan
`CREATE TABLE IF NOT EXISTS`.

Uso:
    python3 scripts/nucleo/negocios/factoria_schema.py /ruta/a/factoria.db
    python3 scripts/nucleo/negocios/factoria_schema.py   # usa RUTA_DB_PRODUCCION (documentativa)
"""

from __future__ import annotations

import sqlite3
import sys

# Documentativo: en producción la base vive en el S5, no en este Mac. Este módulo
# nunca asume esa ruta por defecto porque no existe localmente — hay que pasarla
# explícita (local de prueba) o correr este script vía SSH en el propio S5.
RUTA_DB_PRODUCCION_S5 = "~/factoria_clip/data/factoria.db"

ALTERS = [
    ("streams_vods", "motivo_lui", "ALTER TABLE streams_vods ADD COLUMN motivo_lui TEXT NOT NULL DEFAULT ''"),
    ("streams_vods", "intentos", "ALTER TABLE streams_vods ADD COLUMN intentos INTEGER NOT NULL DEFAULT 0"),
    ("clips", "motivo_lui", "ALTER TABLE clips ADD COLUMN motivo_lui TEXT NOT NULL DEFAULT ''"),
]

CREATES = [
    """
    CREATE TABLE IF NOT EXISTS lui_lease (
      negocio   TEXT PRIMARY KEY,
      nodo      TEXT NOT NULL,
      tomado_en TEXT NOT NULL,
      vence_en  TEXT NOT NULL,
      epoca     INTEGER NOT NULL DEFAULT 0,
      motivo    TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS acciones_nodo (
      id        INTEGER PRIMARY KEY AUTOINCREMENT,
      nodo      TEXT NOT NULL,
      accion    TEXT NOT NULL,
      carga     TEXT NOT NULL,
      estado    TEXT NOT NULL DEFAULT 'pendiente'
                 CHECK (estado IN ('pendiente','hecha','fallida','caducada')),
      creada_en TEXT NOT NULL DEFAULT (datetime('now')),
      caduca_en TEXT NOT NULL,
      intentos  INTEGER NOT NULL DEFAULT 0,
      detalle   TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS decisiones_lui (
      id        INTEGER PRIMARY KEY AUTOINCREMENT,
      negocio   TEXT NOT NULL,
      entidad   TEXT NOT NULL,
      accion    TEXT NOT NULL,
      resultado TEXT NOT NULL,
      motivo    TEXT NOT NULL,
      nodo      TEXT NOT NULL,
      modelo    TEXT NOT NULL DEFAULT '',
      costo_usd REAL NOT NULL DEFAULT 0.0,
      fecha     TEXT NOT NULL DEFAULT (datetime('now'))
    )
    """,
]


def _es_duplicate_column(err: sqlite3.OperationalError) -> bool:
    return "duplicate column name" in str(err).lower()


def aplicar_migraciones(ruta_db: str, verbose: bool = True) -> dict:
    """Aplica todas las migraciones contra `ruta_db`. Seguro de re-ejecutar: cada
    ALTER que ya está aplicado se ignora silenciosamente (solo ese error puntual)."""
    aplicadas = []
    ya_existian = []

    conn = sqlite3.connect(ruta_db)
    try:
        for tabla, columna, sql in ALTERS:
            try:
                conn.execute(sql)
                conn.commit()
                aplicadas.append(f"{tabla}.{columna}")
                if verbose:
                    print(f"[OK] agregada columna {tabla}.{columna}")
            except sqlite3.OperationalError as err:
                if _es_duplicate_column(err):
                    ya_existian.append(f"{tabla}.{columna}")
                    if verbose:
                        print(f"[=] {tabla}.{columna} ya existía, se ignora")
                else:
                    raise

        for sql in CREATES:
            conn.execute(sql)
            conn.commit()
        if verbose:
            print("[OK] tablas lui_lease / acciones_nodo / decisiones_lui aseguradas (IF NOT EXISTS)")
    finally:
        conn.close()

    return {"aplicadas": aplicadas, "ya_existian": ya_existian}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(
            "Uso: python3 factoria_schema.py <ruta_a_factoria.db>\n"
            f"(producción real vive en el S5: {RUTA_DB_PRODUCCION_S5} — "
            "correr este script vía SSH ahí, nunca copiar la ruta local al código)"
        )
        sys.exit(1)

    ruta = sys.argv[1]
    resultado = aplicar_migraciones(ruta)
    print("\nResumen:", resultado)
