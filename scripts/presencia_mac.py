"""Quién manda ahora: la Mac (si está prendida y visible en la red de casa) o el S5 (respaldo).

Un solo módulo chico para que `socio_cerebro.py` y `tunel_panel.py` usen exactamente el
mismo criterio. Si cada uno lo decidiera por su cuenta, podrían no coincidir y volver
el split-brain que esto existe para evitar.
"""

from __future__ import annotations

import os
import socket
import time
from pathlib import Path

MAC_LAN_IP = os.environ.get("MAC_LAN_IP", "192.168.1.44")
MAC_PANEL_PORT = 8787


def corriendo_en_s5() -> bool:
    return Path("/data/data/com.termux").exists()


def mac_esta_activa(timeout: float = 1.5, intentos: int = 3, pausa: float = 0.8) -> bool:
    """Un "no" aquí despierta al S5 y arranca el relevo. Un microcorte de WiFi de dos
    segundos no es motivo para eso: se reintenta antes de declarar la Mac caída. Un
    "sí" se devuelve al primer intento, así que el camino normal no se hace más lento.
    Solo el fallo cuesta (~1,5 s x 3 + 2 pausas ≈ 6 s en el peor caso)."""
    for n in range(max(1, intentos)):
        try:
            with socket.create_connection((MAC_LAN_IP, MAC_PANEL_PORT), timeout=timeout):
                return True
        except OSError:
            if n < max(1, intentos) - 1:
                time.sleep(pausa)
    return False
