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

PARCHES = [
    _parche("database.py", "def conectar(", PRAGMAS_VIEJO, PRAGMAS_NUEVO),
    _parche("socio_cerebro.py", "LATIDO_ID = log_socio", CEREBRO_VIEJO, CEREBRO_NUEVO),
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
