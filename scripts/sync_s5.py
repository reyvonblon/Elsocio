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

`sqlite3 .backup` en ambos lados: nunca copia un archivo a medio escribir.
"""

from __future__ import annotations

import os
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


# `agent_log` solo se escribe cuando hay llamada a la IA: un ciclo de solo-envíos o
# solo-render no lo toca. Se combina con otras tablas que SÍ se tocan casi siempre,
# para no confundir "sin llamadas a la IA" con "sin actividad".
_SQL_ULTIMA_ACTIVIDAD = (
    "SELECT MAX(x) FROM ("
    "SELECT MAX(fecha) AS x FROM agent_log "
    "UNION ALL SELECT MAX(created_at) FROM outbox "
    "UNION ALL SELECT MAX(updated_at) FROM leads "
    "UNION ALL SELECT MAX(updated_at) FROM content_queue"
    ");"
)


def _max_fecha_remota() -> str:
    try:
        r = subprocess.run(
            _ssh_cmd(f'sqlite3 {S5_DB_REL} "{_SQL_ULTIMA_ACTIVIDAD}"'),
            capture_output=True, text=True, timeout=TIMEOUT_CORTO,
        )
        return (r.stdout or "").strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _max_fecha_local(db_path: Path) -> str:
    try:
        r = subprocess.run(
            ["sqlite3", str(db_path), _SQL_ULTIMA_ACTIVIDAD],
            capture_output=True, text=True, timeout=TIMEOUT_CORTO,
        )
        return (r.stdout or "").strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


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

    r = subprocess.run(
        _ssh_cmd(f'sqlite3 {S5_DB_REL} ".backup {S5_DB_TMP_REL}"'),
        capture_output=True, text=True, timeout=TIMEOUT_COPIA,
    )
    if r.returncode != 0:
        return {"ok": False, "motivo": f"backup_remoto_falló: {(r.stderr or '')[:200]}"}

    tmp_local = db_path.with_suffix(".tmp_pull")
    if not _scp(f"{_ssh_destino()}:{S5_DB_TMP_REL}", str(tmp_local), timeout=TIMEOUT_COPIA):
        return {"ok": False, "motivo": "scp_de_bajada_falló"}

    tmp_local.replace(db_path)
    subprocess.run(_ssh_cmd(f"rm -f {S5_DB_TMP_REL}"), capture_output=True, timeout=TIMEOUT_CORTO)
    return {"ok": True, "motivo": "adoptada_base_del_s5", "fecha_remota": remota, "fecha_local_previa": local}


def empujar_a_s5(db_path: Path) -> dict[str, object]:
    """Solo desde la Mac, al terminar un latido: deja al S5 con copia fresca de respaldo."""
    if not _listo() or not db_path.is_file():
        return {"ok": False, "motivo": "sin_llave_o_sin_db"}

    tmp_local = db_path.with_suffix(".tmp_push")
    try:
        r = subprocess.run(
            ["sqlite3", str(db_path), f".backup '{tmp_local}'"],
            capture_output=True, text=True, timeout=TIMEOUT_COPIA,
        )
        if r.returncode != 0:
            return {"ok": False, "motivo": f"backup_local_falló: {(r.stderr or '')[:200]}"}

        if not _scp(str(tmp_local), f"{_ssh_destino()}:{S5_DB_TMP_REL}", timeout=TIMEOUT_COPIA):
            return {"ok": False, "motivo": "scp_de_subida_falló_o_s5_apagado"}
    finally:
        tmp_local.unlink(missing_ok=True)

    r2 = subprocess.run(
        _ssh_cmd(f"mv {S5_DB_TMP_REL} {S5_DB_REL}"),
        capture_output=True, text=True, timeout=TIMEOUT_CORTO,
    )
    if r2.returncode != 0:
        return {"ok": False, "motivo": f"mv_remoto_falló: {(r2.stderr or '')[:200]}"}
    return {"ok": True, "motivo": "s5_actualizado"}
