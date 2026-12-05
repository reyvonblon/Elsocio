#!/usr/bin/env python3
"""Notificaciones push al celular cuando algo real falla — vía ntfy.sh (gratis, sin cuenta).

Cómo activarlas (una sola vez):
  1. Instala la app "ntfy" en tu iPhone/Android (gratis).
  2. Elige un nombre de canal único y secreto, ej: `elsocio-raymond-9f2k` (cualquiera que
     adivine el nombre podría ver tus avisos — no uses algo obvio como "elsocio").
  3. Dentro de la app, toca "+" y suscríbete a ese mismo nombre.
  4. Pon `NTFY_TOPIC=elsocio-raymond-9f2k` en tu `.env`.
Listo — sin esa línea en `.env`, esta función no hace nada (ni un solo intento de red).
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))


def _leer_env(clave: str) -> str:
    import os

    if os.environ.get(clave):
        return os.environ[clave].strip()
    if not ENV_FILE.exists():
        return ""
    for linea in ENV_FILE.read_text(encoding="utf-8").splitlines():
        limpia = linea.strip()
        if limpia.startswith(f"{clave}="):
            return limpia.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _leer_topic() -> str:
    """Lee NTFY_TOPIC directo de `.env` (sin depender de autopilot_dispatcher ni de deps)."""
    return _leer_env("NTFY_TOPIC")


def _enviar_correo_alerta(mensaje: str, titulo: str) -> bool:
    """Respaldo cuando no hay forma de instalar la app de ntfy (ej. iCloud sin pagar
    bloqueó la App Store): un correo normal a RAYMOND_EMAIL, por el mismo SMTP que ya
    usa El Socio para vender. No necesita instalar nada — el Mail del celular ya existe."""
    destino = _leer_env("RAYMOND_EMAIL")
    if not destino:
        return False
    try:
        import autopilot_dispatcher  # noqa: PLC0415

        cfg = autopilot_dispatcher.load_env_file()
        if not cfg.get("SMTP_HOST") or not cfg.get("SMTP_USER"):
            return False
        autopilot_dispatcher.send_smtp_email(
            cfg, destino, f"🔴 {titulo}", mensaje, include_signature=False,
        )
        return True
    except Exception:
        return False


def notificar_fallo(mensaje: str, *, titulo: str = "El Socio — falló algo") -> bool:
    """Avisa al celular por los dos canales que haya configurados: push (ntfy) y correo
    (RAYMOND_EMAIL). Ninguno de los dos requiere instalar nada nuevo si ya se envía uno
    de los dos; el correo es el respaldo cuando no se puede instalar la app de ntfy."""
    ok_push = False
    topic = _leer_topic()
    if topic:
        try:
            datos = (mensaje or "").strip()[:500].encode("utf-8")
            req = urllib.request.Request(
                f"https://ntfy.sh/{topic}",
                data=datos,
                method="POST",
                headers={
                    "Title": titulo.encode("ascii", "ignore").decode("ascii") or "El Socio",
                    "Priority": "high",
                    "Tags": "warning",
                },
            )
            urllib.request.urlopen(req, timeout=5)
            ok_push = True
        except Exception:
            ok_push = False  # una notificación caída nunca debe tumbar el flujo real del agente

    ok_correo = _enviar_correo_alerta(mensaje, titulo)
    return ok_push or ok_correo


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Manda una notificación push de prueba.")
    parser.add_argument("mensaje", nargs="*", default=["Prueba de notificación de El Socio."])
    args = parser.parse_args(argv)
    ok = notificar_fallo(" ".join(args.mensaje), titulo="El Socio — prueba")
    print("Enviada." if ok else "No se envió: falta NTFY_TOPIC/RAYMOND_EMAIL en .env o falló la red.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
