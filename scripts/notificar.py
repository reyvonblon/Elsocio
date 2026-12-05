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
import unicodedata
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


def _titulo_para_cabecera(titulo: str) -> str:
    """Pasa el título a ASCII SIN comerse letras: transcribe, no borra.

    Las cabeceras HTTP no aceptan UTF-8, y `titulo.encode("ascii","ignore")` resolvía eso
    borrando cada carácter que no cupiera: "El Socio — falló algo" llegaba al celular como
    "El Socio  fall algo", con la palabra partida a la mitad. Se ve descuidado justo en el
    aviso que tiene que dar confianza. Transcribiendo, queda "El Socio - fallo algo".
    """
    base = unicodedata.normalize("NFKD", titulo or "")
    sin_tildes = "".join(c for c in base if not unicodedata.combining(c))
    for raro, llano in (("—", "-"), ("–", "-"), ("’", "'"), ("“", '"'), ("”", '"'), ("…", "...")):
        sin_tildes = sin_tildes.replace(raro, llano)
    limpio = sin_tildes.encode("ascii", "ignore").decode("ascii")
    return " ".join(limpio.split()) or "El Socio"


def _leer_topic() -> str:
    """Lee NTFY_TOPIC directo de `.env` (sin depender de autopilot_dispatcher ni de deps)."""
    return _leer_env("NTFY_TOPIC")


def _enviar_correo_alerta(mensaje: str, titulo: str, *, es_fallo: bool = True) -> bool:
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
            cfg, destino, f"{'🔴' if es_fallo else '🔥'} {titulo}", mensaje,
            include_signature=False,
        )
        return True
    except Exception:
        return False


def avisar_al_celular(mensaje: str, *, titulo: str = "El Socio", es_fallo: bool = True,
                     tags: str = "") -> bool:
    """Avisa AL CELULAR por los dos canales configurados: push (ntfy, vibra) y correo.

    Este canal existía solo para fallos, y por eso lo importante no llegaba: un lead que
    responde interesado, un cliente que escribe por la landing o una cotización pendiente
    avisaban ÚNICAMENTE con un globo en el Mac (`notify_mac_desktop`, que además arranca
    con `if sys.platform != "darwin": return False`). Con el Mac apagado —un viaje, la
    noche— nadie se enteraba de la única cosa que importa: que alguien quiere comprar.

    `es_fallo=False` cambia el icono y el tono, pero NO baja la prioridad: una venta
    merece vibrar tanto como una caída.
    """
    import os

    if (
        "unittest" in sys.modules
        or "pytest" in sys.modules
        or os.environ.get("PYTEST_CURRENT_TEST")
    ) and os.environ.get("EL_SOCIO_FORZAR_NOTIFICACION") != "1":
        return False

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
                    "Title": _titulo_para_cabecera(titulo),
                    # 4 = high: es la prioridad que hace vibrar el celular y sonar aunque
                    # la pantalla esté bloqueada. 5 (max/urgent) se reserva para nada:
                    # si todo es urgente, se silencia la app y se pierde el canal.
                    "Priority": "high",
                    "Tags": tags or ("warning" if es_fallo else "fire"),
                },
            )
            urllib.request.urlopen(req, timeout=5)
            ok_push = True
        except Exception:
            ok_push = False  # una notificación caída nunca debe tumbar el flujo real del agente

    ok_correo = _enviar_correo_alerta(mensaje, titulo, es_fallo=es_fallo)
    return ok_push or ok_correo


def notificar_fallo(mensaje: str, *, titulo: str = "El Socio — falló algo") -> bool:
    """Avisa al celular de que algo se rompió. Nombre conservado: lo llaman 6 módulos."""
    return avisar_al_celular(mensaje, titulo=titulo, es_fallo=True)


def notificar_oportunidad(mensaje: str, *, titulo: str = "El Socio — alguien quiere comprar") -> bool:
    """Avisa al celular de algo BUENO: un lead interesado, un cliente nuevo, una cotización.

    Es la mitad que faltaba. Sin esto, irse de viaje significaba no enterarse de una venta.
    """
    return avisar_al_celular(mensaje, titulo=titulo, es_fallo=False, tags="fire")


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
