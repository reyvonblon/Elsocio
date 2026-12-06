#!/usr/bin/env python3
"""Túnel HTTPS de Cloudflare para abrir el panel 8787 de El Socio desde fuera de casa.

Corre gestionado por `launchd` (`com.elsocio.tunel`).
  - Exige `PANEL_PIN` configurado en `.env`: nunca abre un túnel público sin candado.
  - Si existe `CF_TUNNEL_TOKEN` en `.env`, usa túnel con dominio fijo; si no, abre un
    Quick Tunnel gratis (`https://*.trycloudflare.com`) apuntando a `http://127.0.0.1:8787`.
  - Guarda el enlace activo en `data/tunel_url.json` y avisa por `ntfy` si cambió.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
TUNEL_JSON = PROJECT_ROOT / "data" / "tunel_url.json"
RE_TRYCLOUDFLARE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com", re.IGNORECASE)

if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import database  # noqa: E402
import notificar  # noqa: E402
import panel_server  # noqa: E402
import presencia_mac  # noqa: E402


def _leer_env(clave: str) -> str:
    if clave in os.environ:
        return (os.environ.get(clave) or "").strip()
    if not ENV_FILE.is_file():
        return ""
    try:
        for linea in ENV_FILE.read_text(encoding="utf-8").splitlines():
            limpia = linea.strip()
            if limpia.startswith(f"{clave}="):
                return limpia.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def localizar_cloudflared() -> Path | None:
    candidatos = [
        Path.home() / ".local" / "bin" / "cloudflared",
        Path("/usr/local/bin/cloudflared"),
        Path("/opt/homebrew/bin/cloudflared"),
    ]
    for ruta in candidatos:
        if ruta.is_file() and os.access(ruta, os.X_OK):
            return ruta
    encontrado = shutil.which("cloudflared")
    return Path(encontrado) if encontrado else None


def leer_url_guardada() -> dict[str, str]:
    if not TUNEL_JSON.is_file():
        return {}
    try:
        datos = json.loads(TUNEL_JSON.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def guardar_url_tunel(url_base: str) -> bool:
    """Guarda la URL HTTPS actual y devuelve True si cambió respecto a la anterior."""
    url_limpia = url_base.rstrip("/")
    anterior = leer_url_guardada().get("url", "")
    proxy_fijo = _leer_env("PANEL_PROXY_URL").rstrip("/")
    registro = {
        "url": url_limpia,
        "monitor_url": f"{proxy_fijo}/monitor.html" if proxy_fijo else f"{url_limpia}/monitor.html",
        "mensajes_url": f"{proxy_fijo}/mensajes.html" if proxy_fijo else f"{url_limpia}/mensajes.html",
        "fixed_url": f"{proxy_fijo}/monitor.html" if proxy_fijo else "",
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }
    TUNEL_JSON.parent.mkdir(parents=True, exist_ok=True)
    tmp = TUNEL_JSON.with_suffix(".tmp")
    tmp.write_text(json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(TUNEL_JSON)
    try:
        database.init_db()
        database.update_settings({"panel_tunel_url": registro["monitor_url"]})
    except Exception:
        pass
    return url_limpia != anterior


def actualizar_proxy_fijo(url_base: str, *, intentos: int = 5) -> bool:
    """Empuja la URL temporal actual al Worker fijo de Cloudflare para mantener el link permanente."""
    import time
    import urllib.request

    proxy_url = _leer_env("PANEL_PROXY_URL").rstrip("/")
    proxy_key = _leer_env("PANEL_PROXY_KEY")
    if not proxy_url or not proxy_key:
        return False

    payload = json.dumps({"url": url_base.rstrip("/")}).encode("utf-8")
    destino = f"{proxy_url}/__tunel_update"
    for intento in range(1, intentos + 1):
        try:
            req = urllib.request.Request(
                destino,
                data=payload,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "X-Update-Key": proxy_key,
                    "User-Agent": "ElSocio-Tunel/1.0",
                },
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if 200 <= resp.status < 300:
                    print(f"PROXY FIJO ACTUALIZADO: {proxy_url}/monitor.html -> {url_base}", flush=True)
                    return True
        except Exception as exc:
            print(f"Aviso sync proxy fijo (intento {intento}/{intentos}): {exc}", file=sys.stderr, flush=True)
        if intento < intentos:
            time.sleep(min(10, intento * 2))
    return False


def construir_comando_tunel(binario: Path, *, port: int = 8787) -> tuple[list[str], str]:
    token = _leer_env("CF_TUNNEL_TOKEN")
    if token:
        return [str(binario), "tunnel", "--no-autoupdate", "run", "--token", token], "named"
    return [
        str(binario),
        "tunnel",
        "--no-autoupdate",
        "--protocol", "http2",
        "--url", f"http://127.0.0.1:{port}",
    ], "quick"


# Cada cuánto se revisa quién debe mandar, y cada cuánto se refresca el Worker aunque
# nada haya cambiado (una escritura KV de más es gratis; un panel muerto no).
VIGILANCIA_SEG = 60
REFRESCO_SEG = 900


def me_toca_publicar() -> bool:
    """La Mac manda siempre que esté viva. El S5 solo cuando la Mac no responde."""
    if not presencia_mac.corriendo_en_s5():
        return True
    return not presencia_mac.mac_esta_activa()


def vigilar_dueno(url: str, *, intervalo: int = VIGILANCIA_SEG, refresco: int = REFRESCO_SEG) -> None:
    """Mantiene el Worker fijo apuntando al túnel que de verdad está vivo.

    Publicar una sola vez al arrancar era el agujero: el 06-dic el Worker quedó apuntando
    al túnel muerto de la Mac porque el proceso del S5 ya había hecho su único intento
    días antes. Quién manda cambia cada vez que la Mac se prende o se apaga, así que la
    decisión se revisa en bucle, no una vez.
    """
    publicando = False
    ultimo_push = 0.0
    while True:
        try:
            toca = me_toca_publicar()
            ahora = time.time()
            if toca and (not publicando or ahora - ultimo_push >= refresco):
                if actualizar_proxy_fijo(url, intentos=2):
                    ultimo_push = ahora
                    if not publicando:
                        print(f"RELEVO: este lado toma el panel público -> {url}", flush=True)
                publicando = True
            elif not toca and publicando:
                print("RELEVO: la Mac volvió; este lado deja de publicar el panel.", flush=True)
                publicando = False
        except Exception as exc:  # un fallo de red no puede matar el vigilante
            print(f"Aviso vigilante de relevo: {exc}", file=sys.stderr, flush=True)
        time.sleep(intervalo)


def ejecutar_tunel(*, port: int = 8787) -> int:
    # El panel con PIN es el privado (el mío): solo uno de los dos lados (Mac o S5) puede
    # empujar su URL al Worker fijo o el link salta al azar entre las dos bases de datos.
    # Mientras la Mac esté prendida y visible manda ella; el S5 solo publica cuando la Mac
    # no responde (viaje, apagada). El sitio público del IG (GitHub Pages) no entra aquí:
    # no depende de ninguna de las dos máquinas.
    # El S5 SÍ abre su túnel aunque la Mac esté viva: tenerlo frío y levantarlo cuando la
    # Mac ya está apagada no sirve de nada, porque nadie queda para levantarlo.
    if not panel_server.leer_panel_pin():
        print("BLOQUEADO: falta PANEL_PIN en .env. No se abre el túnel público sin contraseña.", file=sys.stderr)
        return 2

    binario = localizar_cloudflared()
    if not binario:
        print("ERROR: no se encontró el binario `cloudflared` en ~/.local/bin ni en PATH.", file=sys.stderr)
        return 1

    cmd, modo = construir_comando_tunel(binario, port=port)
    print(f"Iniciando túnel Cloudflare ({modo}) hacia http://127.0.0.1:{port} ...", flush=True)

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    def _detener(signum: int, _frame: object) -> None:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, _detener)
    signal.signal(signal.SIGINT, _detener)

    assert proc.stdout is not None
    url_registrada = False
    for linea in proc.stdout:
        sys.stdout.write(linea)
        sys.stdout.flush()
        if modo == "quick" and not url_registrada:
            m = RE_TRYCLOUDFLARE.search(linea)
            if m:
                url = m.group(0)
                cambio = guardar_url_tunel(url)
                url_registrada = True
                proxy_ok = actualizar_proxy_fijo(url) if me_toca_publicar() else False
                threading.Thread(target=vigilar_dueno, args=(url,), daemon=True).start()
                url_publica = (_leer_env("PANEL_PROXY_URL").rstrip("/") or url) + "/monitor.html"
                print(f"PANEL REMOTO ACTIVO: {url_publica}", flush=True)
                if cambio and not proxy_ok and not presencia_mac.corriendo_en_s5():
                    notificar.notificar_fallo(
                        f"Nuevo enlace del panel de El Socio: {url}/monitor.html",
                        titulo="El Socio - Panel remoto",
                    )

    return proc.wait()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Túnel HTTPS de Cloudflare para el panel de El Socio.")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--dry-run", action="store_true", help="Valida binario y configuración sin abrir túnel.")
    parser.add_argument("--url", action="store_true", help="Muestra el enlace HTTPS activo actual.")
    args = parser.parse_args(argv)

    if args.url:
        print(json.dumps(leer_url_guardada(), ensure_ascii=False, indent=2))
        return 0

    binario = localizar_cloudflared()
    tiene_pin = bool(panel_server.leer_panel_pin())
    modo = "named" if _leer_env("CF_TUNNEL_TOKEN") else "quick"

    if args.dry_run:
        print(json.dumps({
            "ok": bool(binario) and tiene_pin,
            "dry_run": True,
            "cloudflared": str(binario) if binario else "",
            "panel_pin_configurado": tiene_pin,
            "modo": modo,
            "target": f"http://127.0.0.1:{args.port}",
        }, ensure_ascii=False))
        return 0

    return ejecutar_tunel(port=args.port)


if __name__ == "__main__":
    raise SystemExit(main())
