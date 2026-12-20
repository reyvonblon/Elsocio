"""Lease de negocio en SQLite: quién de los nodos (Mac / S5) tiene permiso de operar un
`negocio` ahora mismo. Capa NUEVA y aditiva para la Fase 2 (ningún llamador de producción
la usa todavía) — aquí solo se construye y se prueba la infraestructura.

Reglas de `tomar()`:
  - Sin lease previo, o lease vencido (`now > vence_en`): el nodo que pide se lo queda,
    la `epoca` sube en 1 (o arranca en 0 si nunca hubo lease), y se devuelve el lease nuevo.
  - Lease vigente del MISMO nodo: se renueva (se extiende `vence_en`), la `epoca` no cambia.
  - Lease vigente de OTRO nodo: no se toca nada; se devuelve el lease actual tal cual, y
    quien llama debe interpretar que no lo obtuvo.

Fechas en UTC ISO 8601 (`datetime.now(timezone.utc).isoformat()`).
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

MINUTOS_VIGENCIA_DEFECTO = 25


def _ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(valor: str) -> datetime:
    dt = datetime.fromisoformat(valor)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def asegurar_tabla(conn: sqlite3.Connection) -> None:
    """CREATE TABLE IF NOT EXISTS, idempotente. Seguro de llamar en cada arranque."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS lui_lease (
          negocio       TEXT PRIMARY KEY,
          nodo          TEXT NOT NULL,
          tomado_en     TEXT NOT NULL,
          vence_en      TEXT NOT NULL,
          epoca         INTEGER NOT NULL DEFAULT 0,
          motivo        TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.commit()


def obtener(conn: sqlite3.Connection, negocio: str) -> dict | None:
    """Fila cruda del lease de `negocio`, o None si no existe."""
    fila = conn.execute(
        "SELECT negocio, nodo, tomado_en, vence_en, epoca, motivo "
        "FROM lui_lease WHERE negocio = ?",
        (negocio,),
    ).fetchone()
    if fila is None:
        return None
    return {
        "negocio": fila[0],
        "nodo": fila[1],
        "tomado_en": fila[2],
        "vence_en": fila[3],
        "epoca": fila[4],
        "motivo": fila[5],
    }


def _vencido(lease: dict, ahora: datetime) -> bool:
    try:
        return ahora > _parse_iso(lease["vence_en"])
    except ValueError:
        # Fecha ilegible: se trata como vencido, mejor tomarlo de nuevo que quedarse
        # bloqueado por un dato corrupto.
        return True


def tomar(
    conn: sqlite3.Connection,
    negocio: str,
    nodo: str,
    minutos_vigencia: int = MINUTOS_VIGENCIA_DEFECTO,
) -> dict:
    """Intenta tomar (o renovar) el lease de `negocio` para `nodo`. Ver reglas arriba."""
    asegurar_tabla(conn)
    ahora_dt = datetime.now(timezone.utc)
    ahora = ahora_dt.isoformat()
    vence = (ahora_dt + timedelta(minutes=minutos_vigencia)).isoformat()

    conn.execute("BEGIN IMMEDIATE")
    try:
        actual = obtener(conn, negocio)

        if actual is None:
            nueva_epoca = 0
            conn.execute(
                "INSERT INTO lui_lease (negocio, nodo, tomado_en, vence_en, epoca, motivo) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (negocio, nodo, ahora, vence, nueva_epoca, "tomado_libre"),
            )
            conn.commit()
            return obtener(conn, negocio)

        if actual["nodo"] == nodo:
            if not _vencido(actual, ahora_dt):
                # Mismo nodo, vigente: renovar sin tocar la epoca.
                conn.execute(
                    "UPDATE lui_lease SET tomado_en = ?, vence_en = ?, motivo = ? "
                    "WHERE negocio = ?",
                    (ahora, vence, "renovado", negocio),
                )
                conn.commit()
                return obtener(conn, negocio)
            # Mismo nodo pero vencido: se re-toma, la epoca sube igual.
            nueva_epoca = int(actual["epoca"]) + 1
            conn.execute(
                "UPDATE lui_lease SET nodo = ?, tomado_en = ?, vence_en = ?, epoca = ?, "
                "motivo = ? WHERE negocio = ?",
                (nodo, ahora, vence, nueva_epoca, "retomado_tras_vencer", negocio),
            )
            conn.commit()
            return obtener(conn, negocio)

        # Nodo distinto.
        if _vencido(actual, ahora_dt):
            nueva_epoca = int(actual["epoca"]) + 1
            conn.execute(
                "UPDATE lui_lease SET nodo = ?, tomado_en = ?, vence_en = ?, epoca = ?, "
                "motivo = ? WHERE negocio = ?",
                (nodo, ahora, vence, nueva_epoca, "tomado_tras_vencer_otro_nodo", negocio),
            )
            conn.commit()
            return obtener(conn, negocio)

        # Vigente y es de otro nodo: no se toca nada.
        conn.rollback()
        return actual
    except Exception:
        conn.rollback()
        raise


def tiene_lease(conn: sqlite3.Connection, negocio: str, nodo: str) -> bool:
    """True si `nodo` es dueño vigente del lease de `negocio` ahora mismo."""
    actual = obtener(conn, negocio)
    if actual is None:
        return False
    if actual["nodo"] != nodo:
        return False
    return not _vencido(actual, datetime.now(timezone.utc))


if __name__ == "__main__":
    import tempfile
    import os

    def _nueva_conn_temporal() -> tuple[sqlite3.Connection, str]:
        fd, ruta = tempfile.mkstemp(suffix=".db", prefix="lui_lease_test_")
        os.close(fd)
        conn = sqlite3.connect(ruta)
        asegurar_tabla(conn)
        return conn, ruta

    conn, ruta_tmp = _nueva_conn_temporal()
    try:
        negocio = "negocio_prueba"

        # (a) tomar un lease libre funciona.
        l1 = tomar(conn, negocio, "mac", minutos_vigencia=25)
        assert l1["nodo"] == "mac", l1
        assert l1["epoca"] == 0, l1
        print("(a) OK: lease libre tomado por 'mac', epoca=0")

        # (b) tomarlo de nuevo desde el mismo nodo lo renueva sin cambiar epoca.
        l2 = tomar(conn, negocio, "mac", minutos_vigencia=25)
        assert l2["nodo"] == "mac"
        assert l2["epoca"] == 0, l2
        assert l2["tomado_en"] >= l1["tomado_en"]
        print("(b) OK: renovado por 'mac', epoca sigue en 0")

        # (c) intentar tomarlo desde otro nodo mientras está vigente NO se lo quita.
        l3 = tomar(conn, negocio, "s5", minutos_vigencia=25)
        assert l3["nodo"] == "mac", l3  # sigue siendo de mac
        assert l3["epoca"] == 0, l3
        assert not tiene_lease(conn, negocio, "s5")
        assert tiene_lease(conn, negocio, "mac")
        print("(c) OK: 's5' no pudo quitarle el lease vigente a 'mac'")

        # (d) tras forzar vence_en al pasado, el otro nodo SÍ puede tomarlo y la epoca sube en 1.
        pasado = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        conn.execute("UPDATE lui_lease SET vence_en = ? WHERE negocio = ?", (pasado, negocio))
        conn.commit()
        l4 = tomar(conn, negocio, "s5", minutos_vigencia=25)
        assert l4["nodo"] == "s5", l4
        assert l4["epoca"] == 1, l4
        assert tiene_lease(conn, negocio, "s5")
        assert not tiene_lease(conn, negocio, "mac")
        print("(d) OK: 's5' tomó el lease vencido, epoca subió a 1")

        print("TODOS LOS TESTS DE lease.py PASARON")
    finally:
        conn.close()
        for suf in ("", "-wal", "-shm", "-journal"):
            try:
                os.remove(ruta_tmp + suf)
            except OSError:
                pass
