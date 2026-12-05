#!/usr/bin/env python3
"""Abre el panel de El Socio en la pantalla del S5, desde el Mac.

El S5 es un Android con Termux: la Mac entra por SSH con su propia llave y lanza el
navegador con un intent. No instala nada ni deja nada corriendo en el teléfono.

El panel pide PIN la primera vez; la cookie dura 30 días, así que se hace una sola vez.

Uso:
    python3 scripts/proyectar_s5.py            # abre /uso.html
    python3 scripts/proyectar_s5.py monitor    # abre /monitor.html
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LLAVE = RAIZ / "tools" / "s5" / "id_ed25519_s5"
S5_IP = os.environ.get("S5_IP", "192.168.1.63")
S5_PUERTO = os.environ.get("S5_SSH_PORT", "8022")
S5_USUARIO = os.environ.get("S5_SSH_USER", "u0_a149")
PANEL_PUERTO = os.environ.get("PANEL_PUERTO", "8787")

PAGINAS = {"uso": "/uso.html", "monitor": "/monitor.html", "mensajes": "/"}


def ip_del_mac() -> str:
    """La IP de la WiFi, no 'localhost': el teléfono tiene que poder llegar."""
    for interfaz in ("en0", "en1"):
        try:
            ip = subprocess.run(["ipconfig", "getifaddr", interfaz],
                                capture_output=True, text=True, timeout=5).stdout.strip()
            if ip:
                return ip
        except (subprocess.SubprocessError, OSError):
            continue
    return ""


def main() -> int:
    pagina = PAGINAS.get((sys.argv[1] if len(sys.argv) > 1 else "uso").lower())
    if not pagina:
        print(f"Página desconocida. Opciones: {', '.join(PAGINAS)}")
        return 1
    ip = ip_del_mac()
    if not ip:
        print("No encontré la IP del Mac en la WiFi. ¿Está conectado?")
        return 1
    if not LLAVE.is_file():
        print(f"Falta la llave SSH del S5 en {LLAVE}")
        return 1

    url = f"http://{ip}:{PANEL_PUERTO}{pagina}"
    cmd = ["ssh", "-i", str(LLAVE), "-p", S5_PUERTO,
           "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=8",
           f"{S5_USUARIO}@{S5_IP}",
           f'am start -a android.intent.action.VIEW -d "{url}" >/dev/null 2>&1 && echo ok']
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except subprocess.SubprocessError as e:
        print(f"No se pudo hablar con el S5: {e}")
        return 1
    if "ok" in (proc.stdout or ""):
        print(f"Abierto en el S5: {url}")
        print("Si pide PIN, es la primera vez: la sesión queda guardada 30 días.")
        return 0
    print(f"El S5 no abrió el navegador. Salida: {(proc.stderr or proc.stdout or '').strip()[:200]}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
