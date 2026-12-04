"""Quién manda ahora: la Mac (si está prendida y visible en la red de casa) o el S5 (respaldo).

Un solo módulo chico para que `socio_cerebro.py` y `tunel_panel.py` usen exactamente el
mismo criterio. Si cada uno lo decidiera por su cuenta, podrían no coincidir y volver
el split-brain que esto existe para evitar.
"""

from __future__ import annotations

import os
import socket
from pathlib import Path

MAC_LAN_IP = os.environ.get("MAC_LAN_IP", "192.168.1.44")
MAC_PANEL_PORT = 8787


def corriendo_en_s5() -> bool:
    return Path("/data/data/com.termux").exists()


def mac_esta_activa(timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((MAC_LAN_IP, MAC_PANEL_PORT), timeout=timeout):
            return True
    except OSError:
        return False
