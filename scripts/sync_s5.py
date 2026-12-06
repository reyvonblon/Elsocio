"""Sincroniza `data/el_socio.db` entre la Mac y el S5 en los bordes del relevo.

Solo UNA máquina escribe a la vez (lo decide `presencia_mac`): aquí no hay escritura
concurrente que mezclar, así que "el más nuevo gana, copia completa" es suficiente y
simple. Este módulo solo corre en la Mac — es quien inicia el SSH hacia el S5 con su
propia llave; el S5 nunca necesita una llave hacia la Mac.

Dos movimientos, ambos iniciados por la Mac:
  - `adoptar_lo_mas_reciente()`: al EMPEZAR cada latido en la Mac. Si el S5 estuvo
    solo (viaje, Mac apagada) y avanzó más, trae su base antes de seguir — para no
    reprocesar ni duplicar lo que el S5 ya hizo.
  - `empujar_a_s5()`: al TERMINAR cada latido en la Mac. Deja al S5 con una copia
    fresca (máx. 15 min vieja) para que, si la Mac se apaga de repente, el S5 no
    tenga que adivinar ni perder nada al tomar el control.

`sqlite3.Connection.backup()` en ambos lados: nunca copia un archivo a medio
escribir, y nunca reemplaza el archivo de la base. Con WAL activo, un `mv` o un
`os.replace` sobre `el_socio.db` en caliente deja los `-wal`/`-shm` del dueño
anterior apuntando a una base que ya no existe: eso es corrupción, no relevo. Por
eso la restauración es SIEMPRE transaccional (`src.backup(dst)` sobre la conexión
viva) y siempre precedida de `PRAGMA quick_check` sobre la copia recibida: si la
copia llegó rota, se aborta sin tocar la base sana.
"""

from __future__ import annotations

import base64
import json
import os
import sqlite3
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SSH_KEY = PROJECT_ROOT / "tools" / "s5" / "id_ed25519_s5"
S5_IP = os.environ.get("S5_IP", "192.168.1.63")
S5_SSH_PORT = os.environ.get("S5_SSH_PORT", "8022")
S5_SSH_USER = os.environ.get("S5_SSH_USER", "u0_a149")
S5_DB_REL = "el_socio/data/el_socio.db"
S5_DB_TMP_REL = "el_socio/data/_sync_tmp.db"
TIMEOUT_CORTO = 8
TIMEOUT_COPIA = 30
TIMEOUT_DB = 30.0


def _listo() -> bool:
    return SSH_KEY.is_file()


def _ssh_destino() -> str:
    return f"{S5_SSH_USER}@{S5_IP}"


def _ssh_cmd(comando_remoto: str) -> list[str]:
    return [
        "ssh", "-i", str(SSH_KEY), "-p", str(S5_SSH_PORT),
        "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=accept-new",
        "-o", "BatchMode=yes",
        _ssh_destino(), comando_remoto,
    ]


def _comando_python_remoto(codigo: str) -> str:
    """Empaqueta `codigo` en base64 para correrlo con `python3 -c` sin pelear con las
    comillas de SQL/JSON al pasar por SSH + shell remoto."""
    cod_b64 = base64.b64encode(codigo.encode("utf-8")).decode("ascii")
    return f"python3 -c \"import base64;exec(base64.b64decode('{cod_b64}'))\""


def _scp(origen: str, destino: str, *, timeout: int) -> bool:
    cmd = [
        "scp", "-i", str(SSH_KEY), "-P", str(S5_SSH_PORT),
        "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=accept-new",
        "-o", "BatchMode=yes",
        origen, destino,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# "El más nuevo gana, copia completa" solo es seguro si de verdad una sola máquina
# escribe a la vez. Y eso NO era cierto: `salud_oficina.py` del S5 escribe
# `settings.salud_s5_json` cada 15 minutos para siempre, aunque el S5 no haga nada
# más. Con esa clave dentro de la comparación, el S5 casi siempre se veía "más
# reciente" y la Mac adoptaba su base entera ENCIMA del trabajo que la Mac acababa de
# hacer. Medido el 2026-12-05: una fila escrita en `agente_uso` a las 10:39 en la Mac
# desapareció en el latido de las 11:00 al adoptar la base del S5.
#
# Así que la comparación vuelve a mirar SOLO trabajo real (leads, correos, contenido,
# llamadas a la IA). La telemetría del S5 no justifica reemplazar una base: se trae
# aparte con `traer_salud_s5()`, que es una clave de `settings`, no 18 MB de base.
_SQL_ULTIMA_ACTIVIDAD = (
    "SELECT MAX(x) FROM ("
    "SELECT MAX(fecha) AS x FROM agent_log "
    "UNION ALL SELECT MAX(created_at) FROM outbox "
    "UNION ALL SELECT MAX(updated_at) FROM leads "
    "UNION ALL SELECT MAX(updated_at) FROM content_queue "
    ");"
)

_SQL_SALUD_S5 = "SELECT value FROM settings WHERE key = 'salud_s5_json';"

# Termux (el S5) no trae el binario `sqlite3` (solo la librería que usa Python), así
# que las operaciones remotas corren vía `python3 -c` en vez del CLI — el CLI directo
# fallaba en silencio (ok, pero "sin datos") y la Mac NUNCA llegó a adoptar la base del
# S5 por esta vía desde que se armó el respaldo.
def _max_fecha_remota() -> str:
    codigo = (
        "import sqlite3\n"
        f"c = sqlite3.connect('{S5_DB_REL}')\n"
        f"r = c.execute({_SQL_ULTIMA_ACTIVIDAD!r}).fetchone()\n"
        "print(r[0] or '')\n"
    )
    try:
        r = subprocess.run(
            _ssh_cmd(_comando_python_remoto(codigo)),
            capture_output=True, text=True, timeout=TIMEOUT_CORTO,
        )
        return (r.stdout or "").strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _max_fecha_local(db_path: Path) -> str:
    """Igual que la remota, pero con el `sqlite3` de Python. El binario CLI no está
    garantizado en ningún lado (Termux no lo trae) y usar dos motores distintos para la
    misma pregunta es cómo se cuelan los silencios: antes devolvía "" y la Mac creía
    estar atrasada."""
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=TIMEOUT_DB)
    except sqlite3.Error:
        return ""
    try:
        fila = conn.execute(_SQL_ULTIMA_ACTIVIDAD).fetchone()
        return str(fila[0] or "") if fila else ""
    except sqlite3.Error:
        return ""
    finally:
        conn.close()


def _borrar_con_sidecars(ruta: Path) -> None:
    """Abrir una base para revisarla crea `-wal` y `-shm` a su lado. Borrar solo el
    archivo principal dejaba esos dos huérfanos en `data/` para siempre (y el primer
    commit después de activar WAL se los llevó al repo)."""
    for sufijo in ("", "-wal", "-shm", "-journal"):
        Path(str(ruta) + sufijo).unlink(missing_ok=True)


def integridad_ok(db_path: Path) -> bool:
    """`PRAGMA quick_check` sobre una copia recibida. Portero antes de restaurar:
    pisar la base sana con una copia truncada por un scp a medias es la única forma
    real de perder los leads."""
    if not Path(db_path).is_file() or Path(db_path).stat().st_size == 0:
        return False
    try:
        conn = sqlite3.connect(str(db_path), timeout=TIMEOUT_DB)
    except sqlite3.Error:
        return False
    try:
        fila = conn.execute("PRAGMA quick_check").fetchone()
        return bool(fila) and str(fila[0]).lower() == "ok"
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def restaurar_en_caliente(origen: Path, destino: Path) -> tuple[bool, str]:
    """Copia `origen` DENTRO de `destino` sin reemplazar el archivo destino.

    No usa `replace`/`mv` a propósito: con WAL, cambiar el archivo por debajo de las
    conexiones abiertas (`panel_server.py` está leyendo siempre) corrompe la base.
    `src.backup(dst)` hace la escritura en una transacción del propio SQLite."""
    if not integridad_ok(origen):
        return False, "copia_recibida_corrupta"
    try:
        src = sqlite3.connect(f"file:{origen}?mode=ro", uri=True, timeout=TIMEOUT_DB)
    except sqlite3.Error as e:
        return False, f"no_abre_copia: {e}"
    try:
        dst = sqlite3.connect(str(destino), timeout=TIMEOUT_DB)
        try:
            dst.execute("PRAGMA busy_timeout=10000")
            src.backup(dst)
            dst.commit()
        finally:
            dst.close()
    except sqlite3.Error as e:
        return False, f"restauracion_falló: {e}"
    finally:
        src.close()
    return True, "restaurada"


def traer_salud_s5(db_path: Path) -> dict[str, object]:
    """Trae SOLO la batería/disco del S5 y la guarda como una clave de `settings`.

    Esto existe para no tener que elegir entre dos males: antes, la única forma de que
    la Mac viera la batería del S5 era adoptar su base completa, y eso borraba el
    trabajo de la Mac. Una clave de texto no borra nada."""
    if not _listo():
        return {"ok": False, "motivo": "sin_llave_ssh"}
    codigo = (
        "import sqlite3\n"
        f"c = sqlite3.connect('{S5_DB_REL}')\n"
        f"r = c.execute({_SQL_SALUD_S5!r}).fetchone()\n"
        "print(r[0] if r else '')\n"
    )
    try:
        r = subprocess.run(_ssh_cmd(_comando_python_remoto(codigo)),
                           capture_output=True, text=True, timeout=TIMEOUT_CORTO)
    except (OSError, subprocess.SubprocessError):
        return {"ok": False, "motivo": "s5_no_responde"}
    crudo = (r.stdout or "").strip()
    if r.returncode != 0 or not crudo.startswith("{"):
        return {"ok": False, "motivo": "s5_sin_salud"}
    try:
        datos = json.loads(crudo)
    except json.JSONDecodeError:
        return {"ok": False, "motivo": "salud_ilegible"}
    try:
        import database
        database.update_settings({"salud_s5_json": crudo})
    except Exception as exc:
        return {"ok": False, "motivo": f"no_se_guardo: {str(exc)[:80]}"}
    return {"ok": True, "motivo": "salud_s5_al_dia",
            "bateria_pct": datos.get("bateria_pct"),
            "actualizado": datos.get("actualizado")}


def adoptar_lo_mas_reciente(db_path: Path) -> dict[str, object]:
    """Solo desde la Mac. Trae la base del S5 si él avanzó más mientras la Mac no estaba."""
    if not _listo():
        return {"ok": False, "motivo": "sin_llave_ssh"}
    remota = _max_fecha_remota()
    if not remota:
        return {"ok": True, "motivo": "s5_no_responde_o_sin_datos"}
    local = _max_fecha_local(db_path)
    if local and remota <= local:
        return {"ok": True, "motivo": "mac_al_dia"}

    codigo_backup = (
        "import sqlite3\n"
        f"src = sqlite3.connect('{S5_DB_REL}')\n"
        f"dst = sqlite3.connect('{S5_DB_TMP_REL}')\n"
        "src.backup(dst)\n"
        "dst.close()\n"
        "src.close()\n"
    )
    r = subprocess.run(
        _ssh_cmd(_comando_python_remoto(codigo_backup)),
        capture_output=True, text=True, timeout=TIMEOUT_COPIA,
    )
    if r.returncode != 0:
        return {"ok": False, "motivo": f"backup_remoto_falló: {(r.stderr or '')[:200]}"}

    tmp_local = db_path.with_suffix(".tmp_pull")
    try:
        if not _scp(f"{_ssh_destino()}:{S5_DB_TMP_REL}", str(tmp_local), timeout=TIMEOUT_COPIA):
            return {"ok": False, "motivo": "scp_de_bajada_falló"}
        ok, motivo = restaurar_en_caliente(tmp_local, db_path)
        if not ok:
            # La base local NO se tocó: se sigue trabajando con la sana.
            return {"ok": False, "motivo": motivo}
    finally:
        _borrar_con_sidecars(tmp_local)
        _limpiar_tmp_remoto()
    return {"ok": True, "motivo": "adoptada_base_del_s5", "fecha_remota": remota, "fecha_local_previa": local}


def _limpiar_tmp_remoto() -> None:
    try:
        subprocess.run(_ssh_cmd(f"rm -f {S5_DB_TMP_REL}"),
                       capture_output=True, timeout=TIMEOUT_CORTO)
    except (OSError, subprocess.SubprocessError):
        pass


def empujar_a_s5(db_path: Path) -> dict[str, object]:
    """Solo desde la Mac, al terminar un latido: deja al S5 con copia fresca de respaldo."""
    if not _listo() or not db_path.is_file():
        return {"ok": False, "motivo": "sin_llave_o_sin_db"}

    tmp_local = db_path.with_suffix(".tmp_push")
    try:
        ok, motivo = respaldar_a_archivo(db_path, tmp_local)
        if not ok:
            return {"ok": False, "motivo": f"backup_local_falló: {motivo}"}

        if not _scp(str(tmp_local), f"{_ssh_destino()}:{S5_DB_TMP_REL}", timeout=TIMEOUT_COPIA):
            return {"ok": False, "motivo": "scp_de_subida_falló_o_s5_apagado"}
    finally:
        _borrar_con_sidecars(tmp_local)

    # Antes esto era `mv tmp el_socio.db`. Con WAL eso le dejaba al S5 un `-wal`
    # huérfano de la base anterior: la siguiente apertura mezclaba dos bases. Ahora el
    # S5 valida la copia y la restaura dentro de su propio archivo, transaccionalmente.
    r2 = subprocess.run(
        _ssh_cmd(_comando_python_remoto(_CODIGO_RESTAURAR_REMOTO)),
        capture_output=True, text=True, timeout=TIMEOUT_COPIA,
    )
    salida = (r2.stdout or "").strip().splitlines()
    veredicto = salida[-1] if salida else ""
    if r2.returncode != 0 or veredicto != "OK":
        return {"ok": False,
                "motivo": f"restauracion_remota_falló: {veredicto or (r2.stderr or '')[:200]}"}
    return {"ok": True, "motivo": "s5_actualizado"}


def respaldar_a_archivo(db_path: Path, destino: Path) -> tuple[bool, str]:
    """Backup consistente con el `sqlite3` de Python (no el binario CLI, que en Termux
    no existe y en la Mac podría no estar en el PATH del launchd)."""
    try:
        src = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=TIMEOUT_DB)
    except sqlite3.Error as e:
        return False, str(e)
    try:
        dst = sqlite3.connect(str(destino), timeout=TIMEOUT_DB)
        try:
            src.backup(dst)
        finally:
            dst.close()
    except sqlite3.Error as e:
        _borrar_con_sidecars(Path(destino))
        return False, str(e)
    finally:
        src.close()
    return True, "ok"


# Corre EN EL S5 (Termux, sin CLI `sqlite3`). Mismo contrato que
# `integridad_ok` + `restaurar_en_caliente`, pero escrito plano porque viaja por SSH.
# Corre EN EL S5 (Termux, sin CLI `sqlite3`). Mismo contrato que `integridad_ok` +
# `restaurar_en_caliente`, pero escrito plano porque viaja por SSH en base64.
_CODIGO_RESTAURAR_REMOTO = f"""
import os, sqlite3, sys
tmp = {S5_DB_TMP_REL!r}
real = {S5_DB_REL!r}
try:
    if not os.path.isfile(tmp) or os.path.getsize(tmp) == 0:
        print('TMP_VACIO'); sys.exit(0)
    c = sqlite3.connect(tmp, timeout=30.0)
    estado = (c.execute('PRAGMA quick_check').fetchone() or [''])[0]
    c.close()
    if str(estado).lower() != 'ok':
        print('COPIA_CORRUPTA'); sys.exit(0)
    src = sqlite3.connect('file:' + tmp + '?mode=ro', uri=True, timeout=30.0)
    dst = sqlite3.connect(real, timeout=30.0)
    dst.execute('PRAGMA busy_timeout=10000')
    src.backup(dst)
    dst.commit(); dst.close(); src.close()
    print('OK')
except Exception as e:
    print('ERROR:' + str(e)[:150])
finally:
    try:
        os.remove(tmp)
    except OSError:
        pass
"""
