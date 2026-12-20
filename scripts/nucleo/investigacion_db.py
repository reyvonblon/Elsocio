"""BD de control de investigación externa (Fase 2): cooldown por objetivo + tope diario
por negocio, para que Lui no se pase el día entero buscando en la web. Mismo patrón de
`asegurar_tabla()` idempotente que `lease.py`/`acciones.py`/`divergencia.py`.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

COOLDOWN_DIAS = {"nicho": 7, "marca": 30}
MAX_INVOCACIONES_DIA = 4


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
        CREATE TABLE IF NOT EXISTS investigaciones (
          id              INTEGER PRIMARY KEY AUTOINCREMENT,
          negocio         TEXT NOT NULL,
          modo            TEXT NOT NULL CHECK (modo IN ('nicho','marca')),
          clave_objetivo  TEXT NOT NULL,
          objetivo_humano TEXT NOT NULL DEFAULT '',
          estado          TEXT NOT NULL DEFAULT 'ok' CHECK (estado IN ('ok','parcial','fallida')),
          origen          TEXT NOT NULL DEFAULT 'lui' CHECK (origen IN ('lui','raymond','claude_code')),
          backend         TEXT NOT NULL DEFAULT 'urllib',
          n_busquedas     INTEGER NOT NULL DEFAULT 0,
          n_descargas     INTEGER NOT NULL DEFAULT 0,
          bytes_red       INTEGER NOT NULL DEFAULT 0,
          n_verificados   INTEGER NOT NULL DEFAULT 0,
          n_inferidos     INTEGER NOT NULL DEFAULT 0,
          ruta_informe    TEXT NOT NULL DEFAULT '',
          creada_en       TEXT NOT NULL DEFAULT (datetime('now')),
          vence_en        TEXT NOT NULL,
          detalle         TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_inv_objetivo ON investigaciones "
        "(negocio, modo, clave_objetivo, creada_en DESC)"
    )
    conn.commit()


def _ultima_investigacion(
    conn: sqlite3.Connection, *, negocio: str, modo: str, clave_objetivo: str
) -> dict | None:
    fila = conn.execute(
        "SELECT id, negocio, modo, clave_objetivo, objetivo_humano, estado, origen, "
        "backend, n_busquedas, n_descargas, bytes_red, n_verificados, n_inferidos, "
        "ruta_informe, creada_en, vence_en, detalle "
        "FROM investigaciones WHERE negocio = ? AND modo = ? AND clave_objetivo = ? "
        "ORDER BY creada_en DESC LIMIT 1",
        (negocio, modo, clave_objetivo),
    ).fetchone()
    if fila is None:
        return None
    campos = (
        "id", "negocio", "modo", "clave_objetivo", "objetivo_humano", "estado",
        "origen", "backend", "n_busquedas", "n_descargas", "bytes_red",
        "n_verificados", "n_inferidos", "ruta_informe", "creada_en", "vence_en",
        "detalle",
    )
    return dict(zip(campos, fila))


def _invocaciones_hoy(conn: sqlite3.Connection, *, negocio: str) -> int:
    ahora = datetime.now(timezone.utc)
    inicio_dia = ahora.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    fila = conn.execute(
        "SELECT COUNT(*) FROM investigaciones WHERE negocio = ? AND creada_en >= ?",
        (negocio, inicio_dia),
    ).fetchone()
    return int(fila[0]) if fila else 0


def puede_investigar(
    conn: sqlite3.Connection,
    *,
    negocio: str,
    modo: str,
    clave_objetivo: str,
    forzar: bool = False,
    origen: str = "lui",
) -> tuple:
    """Cooldown: 7 días para modo='nicho', 30 días para modo='marca', salvo
    `forzar=True` CON `origen in ('raymond','claude_code')`. Si `origen='lui'` y
    `forzar=True`, el forzar se ignora silenciosamente (un latido autónomo no puede
    saltarse su propio cooldown). Límite adicional: máximo 4 invocaciones por día por
    negocio, sin importar modo ni forzar.
    """
    asegurar_tabla(conn)

    forzar_valido = bool(forzar) and origen in ("raymond", "claude_code")

    if not forzar_valido:
        n_hoy = _invocaciones_hoy(conn, negocio=negocio)
        if n_hoy >= MAX_INVOCACIONES_DIA:
            return False, (
                f"límite diario alcanzado: {n_hoy}/{MAX_INVOCACIONES_DIA} investigaciones "
                f"hoy para '{negocio}'. Vuelve a intentar mañana."
            )

    ultima = _ultima_investigacion(
        conn, negocio=negocio, modo=modo, clave_objetivo=clave_objetivo
    )
    if ultima is None:
        return True, ""

    if forzar_valido:
        return True, ""

    dias_cooldown = COOLDOWN_DIAS.get(modo, 7)
    creada_en_dt = _parse_iso(ultima["creada_en"])
    vence_cooldown = creada_en_dt + timedelta(days=dias_cooldown)
    ahora_dt = datetime.now(timezone.utc)

    if ahora_dt < vence_cooldown:
        return False, (
            f"en cooldown para '{modo}:{clave_objetivo}' hasta "
            f"{vence_cooldown.isoformat()} (última investigación: "
            f"{ultima['creada_en']}, informe: '{ultima['ruta_informe'] or 'sin ruta'}')."
        )

    return True, ""


def registrar(conn: sqlite3.Connection, **kwargs) -> int:
    """Inserta una fila en `investigaciones`, devuelve el id."""
    asegurar_tabla(conn)

    negocio = kwargs["negocio"]
    modo = kwargs["modo"]
    clave_objetivo = kwargs["clave_objetivo"]
    objetivo_humano = kwargs.get("objetivo_humano", "")
    estado = kwargs.get("estado", "ok")
    origen = kwargs.get("origen", "lui")
    backend = kwargs.get("backend", "urllib")
    n_busquedas = kwargs.get("n_busquedas", 0)
    n_descargas = kwargs.get("n_descargas", 0)
    bytes_red = kwargs.get("bytes_red", 0)
    n_verificados = kwargs.get("n_verificados", 0)
    n_inferidos = kwargs.get("n_inferidos", 0)
    ruta_informe = kwargs.get("ruta_informe", "")
    detalle = kwargs.get("detalle", "")

    dias_cooldown = COOLDOWN_DIAS.get(modo, 7)
    vence_en = kwargs.get(
        "vence_en",
        (datetime.now(timezone.utc) + timedelta(days=dias_cooldown)).isoformat(),
    )
    creada_en = kwargs.get("creada_en", _ahora_iso())

    cur = conn.execute(
        "INSERT INTO investigaciones (negocio, modo, clave_objetivo, objetivo_humano, "
        "estado, origen, backend, n_busquedas, n_descargas, bytes_red, n_verificados, "
        "n_inferidos, ruta_informe, creada_en, vence_en, detalle) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            negocio, modo, clave_objetivo, objetivo_humano, estado, origen, backend,
            n_busquedas, n_descargas, bytes_red, n_verificados, n_inferidos,
            ruta_informe, creada_en, vence_en, detalle,
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


if __name__ == "__main__":
    import os
    import tempfile

    fd, ruta_tmp = tempfile.mkstemp(suffix=".db", prefix="investigacion_test_")
    os.close(fd)
    conn = sqlite3.connect(ruta_tmp)
    try:
        asegurar_tabla(conn)

        # (a) primera investigación de un objetivo nuevo: permitida.
        ok, motivo = puede_investigar(
            conn, negocio="el_socio", modo="nicho", clave_objetivo="kdp-autores"
        )
        assert ok is True, motivo
        registrar(
            conn, negocio="el_socio", modo="nicho", clave_objetivo="kdp-autores",
            objetivo_humano="Autores de KDP", origen="lui",
        )
        print("(a) OK: primera investigación permitida")

        # (b) segunda inmediata del mismo objetivo/modo sin forzar: bloqueada.
        ok, motivo = puede_investigar(
            conn, negocio="el_socio", modo="nicho", clave_objetivo="kdp-autores"
        )
        assert ok is False
        assert "cooldown" in motivo
        print("(b) OK: bloqueada en cooldown, motivo claro:", motivo[:60])

        # (c) con forzar=True, origen='raymond': permitida aunque esté en cooldown.
        ok, motivo = puede_investigar(
            conn, negocio="el_socio", modo="nicho", clave_objetivo="kdp-autores",
            forzar=True, origen="raymond",
        )
        assert ok is True, motivo
        print("(c) OK: forzar=True + origen='raymond' salta el cooldown")

        # (d) con forzar=True, origen='lui': bloqueada igual (el forzar se ignora).
        ok, motivo = puede_investigar(
            conn, negocio="el_socio", modo="nicho", clave_objetivo="kdp-autores",
            forzar=True, origen="lui",
        )
        assert ok is False, motivo
        print("(d) OK: forzar=True + origen='lui' se ignora, sigue bloqueada")

        # (e) 4 investigaciones hoy del mismo negocio (distintos objetivos) -> la 5ª se
        # bloquea por el límite diario aunque el cooldown de cada objetivo individual
        # no aplique (son objetivos nuevos).
        for i in range(3):  # ya hay 1 registrada arriba (kdp-autores) -> suma 4 en total
            clave = f"objetivo-nuevo-{i}"
            ok, motivo = puede_investigar(
                conn, negocio="el_socio", modo="marca", clave_objetivo=clave
            )
            assert ok is True, (clave, motivo)
            registrar(conn, negocio="el_socio", modo="marca", clave_objetivo=clave)

        ok, motivo = puede_investigar(
            conn, negocio="el_socio", modo="marca", clave_objetivo="objetivo-nuevo-99"
        )
        assert ok is False, motivo
        assert "límite diario" in motivo
        print("(e) OK: 5ª investigación del día bloqueada por límite diario:", motivo[:60])

        print("TODOS LOS TESTS DE investigacion_db.py PASARON")
    finally:
        conn.close()
        for suf in ("", "-wal", "-shm", "-journal"):
            try:
                os.remove(ruta_tmp + suf)
            except OSError:
                pass
