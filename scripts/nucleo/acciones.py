"""Cola de acciones remotas (`acciones_nodo`): un nodo encola algo que otro nodo debe
ejecutar (ej. crear un evento en Calendar.app, que solo existe en la Mac). Capa NUEVA y
aditiva para la Fase 2 — sin lógica de negocio todavía, solo la cola funcionando. Nada de
producción la usa aún.
"""

from __future__ import annotations

import json
import sqlite3


def asegurar_tabla(conn: sqlite3.Connection) -> None:
    """CREATE TABLE IF NOT EXISTS, idempotente."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS acciones_nodo (
          id          INTEGER PRIMARY KEY AUTOINCREMENT,
          nodo        TEXT NOT NULL,
          accion      TEXT NOT NULL,
          carga       TEXT NOT NULL,
          estado      TEXT NOT NULL DEFAULT 'pendiente'
                       CHECK (estado IN ('pendiente','hecha','fallida','caducada')),
          creada_en   TEXT NOT NULL DEFAULT (datetime('now')),
          caduca_en   TEXT NOT NULL,
          intentos    INTEGER NOT NULL DEFAULT 0,
          detalle     TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.commit()


def encolar(conn: sqlite3.Connection, nodo: str, accion: str, carga: dict, caduca_en: str) -> int:
    """Encola una acción para que `nodo` la ejecute. Devuelve el `id` de la fila nueva."""
    asegurar_tabla(conn)
    cur = conn.execute(
        "INSERT INTO acciones_nodo (nodo, accion, carga, caduca_en) VALUES (?, ?, ?, ?)",
        (nodo, accion, json.dumps(carga, ensure_ascii=False), caduca_en),
    )
    conn.commit()
    return int(cur.lastrowid)


def _fila_a_dict(fila: tuple) -> dict:
    (id_, nodo, accion, carga, estado, creada_en, caduca_en, intentos, detalle) = fila
    try:
        carga_dict = json.loads(carga) if carga else {}
    except (ValueError, TypeError):
        carga_dict = {}
    return {
        "id": id_,
        "nodo": nodo,
        "accion": accion,
        "carga": carga_dict,
        "estado": estado,
        "creada_en": creada_en,
        "caduca_en": caduca_en,
        "intentos": intentos,
        "detalle": detalle,
    }


def pendientes(conn: sqlite3.Connection, nodo: str) -> list[dict]:
    """Acciones en estado 'pendiente' para `nodo`, de más vieja a más nueva."""
    asegurar_tabla(conn)
    filas = conn.execute(
        "SELECT id, nodo, accion, carga, estado, creada_en, caduca_en, intentos, detalle "
        "FROM acciones_nodo WHERE nodo = ? AND estado = 'pendiente' ORDER BY id ASC",
        (nodo,),
    ).fetchall()
    return [_fila_a_dict(f) for f in filas]


def marcar(conn: sqlite3.Connection, id: int, estado: str, detalle: str = "") -> None:
    """Cambia el estado de una acción ('pendiente'|'hecha'|'fallida'|'caducada')."""
    asegurar_tabla(conn)
    if estado == "fallida":
        conn.execute(
            "UPDATE acciones_nodo SET estado = ?, detalle = ?, intentos = intentos + 1 "
            "WHERE id = ?",
            (estado, detalle, id),
        )
    else:
        conn.execute(
            "UPDATE acciones_nodo SET estado = ?, detalle = ? WHERE id = ?",
            (estado, detalle, id),
        )
    conn.commit()


if __name__ == "__main__":
    import os
    import tempfile
    from datetime import datetime, timedelta, timezone

    fd, ruta_tmp = tempfile.mkstemp(suffix=".db", prefix="acciones_nodo_test_")
    os.close(fd)
    conn = sqlite3.connect(ruta_tmp)
    try:
        asegurar_tabla(conn)
        caduca = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

        # Encolar dos acciones para 'mac', una para 's5'.
        id1 = encolar(conn, "mac", "crear_evento_calendar", {"titulo": "Llamada lead X"}, caduca)
        id2 = encolar(conn, "mac", "crear_evento_calendar", {"titulo": "Llamada lead Y"}, caduca)
        id3 = encolar(conn, "s5", "enviar_whatsapp", {"a": "+57300000000"}, caduca)
        assert isinstance(id1, int) and id1 > 0
        assert id2 != id1
        print(f"OK: encoladas 3 acciones (ids {id1}, {id2}, {id3})")

        # pendientes() solo trae las del nodo pedido, en orden.
        pend_mac = pendientes(conn, "mac")
        assert [p["id"] for p in pend_mac] == [id1, id2], pend_mac
        assert pend_mac[0]["carga"]["titulo"] == "Llamada lead X"
        pend_s5 = pendientes(conn, "s5")
        assert [p["id"] for p in pend_s5] == [id3]
        print("OK: pendientes() filtra por nodo y respeta orden")

        # marcar() cambia el estado y ya no sale en pendientes().
        marcar(conn, id1, "hecha", detalle="evento creado ok")
        pend_mac2 = pendientes(conn, "mac")
        assert [p["id"] for p in pend_mac2] == [id2]
        print("OK: marcar('hecha') saca la acción de pendientes()")

        # marcar() 'fallida' incrementa intentos.
        marcar(conn, id2, "fallida", detalle="timeout")
        fila = conn.execute(
            "SELECT estado, intentos, detalle FROM acciones_nodo WHERE id = ?", (id2,)
        ).fetchone()
        assert fila == ("fallida", 1, "timeout"), fila
        print("OK: marcar('fallida') incrementa intentos y guarda detalle")

        print("TODOS LOS TESTS DE acciones.py PASARON")
    finally:
        conn.close()
        for suf in ("", "-wal", "-shm", "-journal"):
            try:
                os.remove(ruta_tmp + suf)
            except OSError:
                pass
