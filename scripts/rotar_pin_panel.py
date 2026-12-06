#!/usr/bin/env python3
"""Cambia el PIN del panel y reinicia lo que haga falta. Para cuando el PIN se filtró.

Importa porque el panel no vive solo en la WiFi: `com.elsocio.tunel` lo publica en
internet por Cloudflare, y el PIN es la única cerradura. Desde ahí se aprueba y se
publica contenido, así que un PIN quemado es un problema de verdad.

Qué hace:
  1. Genera un PIN nuevo (aleatorio de verdad, `secrets`).
  2. Lo escribe en `.env` conservando el resto del archivo y los permisos.
  3. Reinicia el panel para que tome el PIN nuevo.
  4. Lo imprime UNA vez en esta terminal. Todas las sesiones abiertas se cierran:
     hay que volver a entrar en el Mac y en el S5.

NO pegues el PIN nuevo en un chat: ahí vuelve a quedar guardado.

Uso:
    python3 scripts/rotar_pin_panel.py
"""

from __future__ import annotations

import os
import re
import secrets
import subprocess
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENV = RAIZ / ".env"
ALFABETO = "abcdefghijkmnpqrstuvwxyz23456789"  # sin l/o/0/1: se teclea en el celular


def nuevo_pin() -> str:
    tramos = ["".join(secrets.choice(ALFABETO) for _ in range(4)) for _ in range(3)]
    return "socio-" + "-".join(tramos)


def main() -> int:
    if not ENV.is_file():
        print(f"No encuentro {ENV}")
        return 1
    pin = nuevo_pin()
    texto = ENV.read_text()
    if re.search(r"(?m)^PANEL_PIN=", texto):
        texto = re.sub(r"(?m)^PANEL_PIN=.*$", f"PANEL_PIN={pin}", texto)
    else:
        texto = texto.rstrip("\n") + f"\nPANEL_PIN={pin}\n"
    permisos = ENV.stat().st_mode & 0o777
    ENV.write_text(texto)
    os.chmod(ENV, permisos)

    etiqueta = f"gui/{os.getuid()}/com.elsocio.panelserver"
    try:
        subprocess.run(["launchctl", "kickstart", "-k", etiqueta],
                       capture_output=True, timeout=30)
        reinicio = "panel reiniciado"
    except (subprocess.SubprocessError, OSError):
        reinicio = ("no pude reiniciar el panel solo; hazlo con:\n"
                    f'  launchctl kickstart -k "{etiqueta}"')

    print(f"\nPIN nuevo:  {pin}")
    print(f"{reinicio}")
    print(f"Guardado en .env ({datetime.now():%Y-%m-%d %H:%M}).")
    print("\nTodas las sesiones se cerraron. Entra de nuevo en el Mac y en el S5.")
    print("No pegues este PIN en un chat.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
