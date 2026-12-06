#!/usr/bin/env python3
"""Servidor local en el puerto 8787 para el Panel de Control de El Socio.

Permite ver el preview real (PNG/JPG o `<video>` MP4 con voz humana) desde el Mac
o el celular en el WiFi de casa, cambiar entre Modo Autónomo y Modo Preview con
un toque, y aprobar/publicar/descartar piezas.

Seguridad en código:
  - Cero secretos leídos para pintar HTML (todo pasa por `html.escape()`).
  - `/media/<id>` sirve ÚNICAMENTE archivos registrados en `content_queue` que
    vivan dentro de `redes/` (imposible leer `.env` ni otros archivos por ruta).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import hmac
import html
import json
import mimetypes
import os
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REDES_ROOT = (PROJECT_ROOT / "redes").resolve()
PANEL_ROOT = (PROJECT_ROOT / "panel").resolve()
ENV_FILE = PROJECT_ROOT / ".env"

_COOKIE_AUTH = "elsocio_auth"
# Por donde entra `cloudflared`: solo a estas conexiones se les cree la cabecera
# de IP reenviada. Cualquier otra, la IP es la del socket.
_PROXY_CONFIABLE = frozenset({"127.0.0.1", "::1", "::ffff:127.0.0.1"})

# POST que CAMBIAN algo. Los de solo lectura y /login quedan fuera a propósito.
_POST_MUTADORES = frozenset({"/accion", "/api/accion", "/api/preguntar"})
_SESION_SEGUNDOS = 30 * 24 * 3600  # 30 días en el celular
_VENTANA_INTENTOS_SEG = 900        # 15 min
_MAX_INTENTOS_FALLIDOS = 5
_LOCK_INTENTOS = threading.Lock()
_INTENTOS_FALLIDOS: dict[str, list[float]] = {}

if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import content_manager  # noqa: E402
import database  # noqa: E402
import ig_publisher  # noqa: E402
import panel_api  # noqa: E402
import panel_mensajes  # noqa: E402
import socio_chat  # noqa: E402
import uso_agentes  # noqa: E402


def leer_panel_pin() -> str:
    """Lee PANEL_PIN desde entorno (prioridad) o `.env`. Vacío = sin candado."""
    if "PANEL_PIN" in os.environ:
        return (os.environ.get("PANEL_PIN") or "").strip()
    if not ENV_FILE.is_file():
        return ""
    try:
        for linea in ENV_FILE.read_text(encoding="utf-8").splitlines():
            limpia = linea.strip()
            if limpia.startswith("PANEL_PIN="):
                return limpia.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def _clave_hmac(pin: str) -> bytes:
    return hashlib.sha256(f"elsocio-panel-v1:{pin}".encode("utf-8")).digest()


def crear_cookie_sesion(pin: str, *, ahora: float | None = None) -> str:
    expira = int((ahora if ahora is not None else time.time()) + _SESION_SEGUNDOS)
    payload = f"v1.{expira}"
    firma = hmac.new(_clave_hmac(pin), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{firma}"


def verificar_cookie_sesion(valor: str, pin: str, *, ahora: float | None = None) -> bool:
    if not valor or not pin:
        return False
    partes = valor.split(".")
    if len(partes) != 3 or partes[0] != "v1":
        return False
    try:
        expira = int(partes[1])
    except ValueError:
        return False
    ts = ahora if ahora is not None else time.time()
    if expira <= ts:
        return False
    esperada = hmac.new(_clave_hmac(pin), f"v1.{expira}".encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(partes[2], esperada)


def _sanitizar_next(destino: str) -> str:
    limpio = (destino or "").strip()
    if not limpio.startswith("/") or limpio.startswith("//") or limpio.startswith("/login"):
        return "/monitor.html"
    return limpio


def _ip_bloqueada(ip: str, *, ahora: float | None = None) -> bool:
    ts = ahora if ahora is not None else time.time()
    with _LOCK_INTENTOS:
        recientes = [t for t in _INTENTOS_FALLIDOS.get(ip, []) if ts - t < _VENTANA_INTENTOS_SEG]
        if recientes:
            _INTENTOS_FALLIDOS[ip] = recientes
        else:
            _INTENTOS_FALLIDOS.pop(ip, None)
        return len(recientes) >= _MAX_INTENTOS_FALLIDOS


def _registrar_fallo_login(ip: str, *, ahora: float | None = None) -> None:
    ts = ahora if ahora is not None else time.time()
    with _LOCK_INTENTOS:
        recientes = [t for t in _INTENTOS_FALLIDOS.get(ip, []) if ts - t < _VENTANA_INTENTOS_SEG]
        recientes.append(ts)
        _INTENTOS_FALLIDOS[ip] = recientes


def _limpiar_fallos_login(ip: str) -> None:
    with _LOCK_INTENTOS:
        _INTENTOS_FALLIDOS.pop(ip, None)


def _render_login_html(next_path: str, error: str = "") -> bytes:
    next_safe = html.escape(_sanitizar_next(next_path), quote=True)
    bloque_err = (
        f'<div class="err">{html.escape(error)}</div>' if error else ""
    )
    pagina = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, viewport-fit=cover">
<title>El Socio · Acceso</title>
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="El Socio">
<meta name="theme-color" content="#0a0a0a">
<link rel="apple-touch-icon" href="/assets/icono-180.png">
<link rel="icon" href="/assets/icono-180.png">
<link rel="manifest" href="/assets/manifest.webmanifest">
<style>
  *{{box-sizing:border-box;-webkit-tap-highlight-color:transparent}}
  html,body{{margin:0;min-height:100%;background:#0a0a0a;color:#f8fafc;
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;}}
  body{{display:flex;align-items:center;justify-content:center;padding:24px;}}
  .box{{width:100%;max-width:340px;background:#141416;border:1px solid #2a2a2d;
    border-radius:20px;padding:28px 22px;text-align:center;}}
  .logo{{width:64px;height:64px;border-radius:16px;margin:0 auto 14px;display:block;}}
  h1{{margin:0 0 4px;font-size:20px;font-weight:700;}}
  p{{margin:0 0 20px;font-size:13px;color:#94a3b8;}}
  input{{width:100%;padding:14px 16px;border-radius:14px;border:1px solid #2a2a2d;
    background:#1c1c1e;color:#f8fafc;font-size:16px;text-align:center;letter-spacing:2px;
    outline:none;}}
  input:focus{{border-color:#9c1c2e;}}
  button{{margin-top:12px;width:100%;padding:14px;border:0;border-radius:14px;
    background:#9c1c2e;color:#fff;font-size:15px;font-weight:600;cursor:pointer;}}
  button:active{{opacity:.85;}}
  .err{{margin-bottom:14px;padding:10px 12px;border-radius:12px;font-size:13px;
    background:rgba(192,57,43,.16);border:1px solid rgba(192,57,43,.45);color:#fca5a5;}}
</style>
</head>
<body>
  <form class="box" method="POST" action="/login">
    <img src="/assets/icono-180.png" alt="El Socio" class="logo">
    <h1>El Socio</h1>
    <p>Ingresa tu clave para ver el panel</p>
    {bloque_err}
    <input type="hidden" name="next" value="{next_safe}">
    <input type="password" name="pin" placeholder="Clave de acceso" autocomplete="current-password" required autofocus>
    <button type="submit">Entrar</button>
  </form>
</body>
</html>"""
    return pagina.encode("utf-8")


# ffmpeg/ffprobe en este Mac viven en ~/.local/bin, que no esta en el PATH minimo de launchd.
# `env={"PATH": ...}` REEMPLAZA el entorno entero: una lista escrita a mano deja la herramienta
# invisible y el fallo es mudo (un 404, una duracion 0.0). Se arma incluyendo ~/.local/bin.
def _path_herramientas() -> str:
    import os
    from pathlib import Path as _P
    partes = [str(_P.home() / ".local" / "bin"), "/usr/local/bin", "/opt/homebrew/bin",
              "/usr/bin", "/bin"]
    actual = os.environ.get("PATH", "")
    return ":".join(partes + ([actual] if actual else []))


def _archivo_seguro_de_pieza(content_id: int, lamina: int = 0) -> Path | None:
    """`lamina=0` → el archivo principal. `lamina>0` → esa lámina del carrusel (1-based)."""
    pieza = database.get_content(content_id)
    if not pieza or not pieza.get("archivo"):
        return None
    if lamina > 0:
        if str(pieza.get("tipo") or "").strip().lower() != "carrusel":
            return None
        laminas = content_manager.archivos_carrusel(pieza["archivo"])
        if lamina > len(laminas):
            return None
        ruta = laminas[lamina - 1].resolve()
    else:
        ruta = Path(str(pieza["archivo"])).resolve()
    try:
        ruta.relative_to(REDES_ROOT)
    except ValueError:
        return None
    if not ruta.is_file():
        return None
    if ruta.suffix.lower() not in (".png", ".jpg", ".jpeg", ".mp4"):
        return None
    return ruta


_MIME_ESTATICOS = {".html": "text/html; charset=utf-8", ".png": "image/png", ".jpg": "image/jpeg",
                   ".jpeg": "image/jpeg", ".svg": "image/svg+xml", ".webmanifest": "application/manifest+json"}


def _archivo_estatico_de_panel(ruta_rel: str) -> Path | None:
    """Solo sirve archivos que vivan de verdad dentro de `panel/` (nunca `.env` ni nada fuera)."""
    ruta = (PANEL_ROOT / ruta_rel.lstrip("/")).resolve()
    try:
        ruta.relative_to(PANEL_ROOT)
    except ValueError:
        return None
    if not ruta.is_file() or ruta.suffix.lower() not in _MIME_ESTATICOS:
        return None
    return ruta


def ejecutar_accion_panel(accion: str, form: dict[str, str]) -> str:
    database.init_db()
    if accion == "toggle_modo":
        activo = form.get("activo") == "1"
        ig_publisher.cambiar_modo_autonomo(activo)
        return "Modo Autónomo ACTIVADO: El Socio publicará solo." if activo else "Modo Preview ACTIVADO: esperará tu clic."

    if accion == "guardar_claves":
        cambios: dict[str, str] = {}
        notas: list[str] = []
        ak = (form.get("anthropic_key") or "").strip()
        if ak:
            cambios["anthropic_api_key"] = ak
            notas.append("Cerebro Anthropic conectado")
        ig_tok = (form.get("ig_token") or "").strip()
        if ig_tok:
            cambios["ig_access_token"] = ig_tok
            database.update_settings(cambios)
            cambios = {}
            try:
                desc = ig_publisher.descubrir_cuenta_ig(ig_tok)
                cuenta = f"@{desc['username']}" if desc.get("username") else desc["user_id"]
                notas.append(f"Instagram conectado ({cuenta}) con auto-renovación activa")
            except ig_publisher.ErrorIG as exc:
                notas.append(f"Token IG guardado, pero Meta respondió: {exc}")
        if cambios:
            database.update_settings(cambios)
        return " · ".join(notas) if notas else "No pegaste ninguna clave nueva."

    if accion == "preguntar":
        pregunta = (form.get("pregunta") or "").strip()
        if not pregunta:
            return "Escribe algo en el cuadro antes de preguntar."
        respuesta = socio_chat.responder(pregunta)
        database.update_settings({
            "chat_ultima_pregunta": pregunta,
            "chat_ultima_respuesta": respuesta,
            "chat_ultima_fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
        return "Te respondió El Socio, bajá a 'Pregúntale a El Socio' para verlo."

    try:
        cid = int(form.get("id") or "0")
    except ValueError:
        return "ID de pieza inválido."
    if cid <= 0:
        return "Falta el ID de la pieza."

    if accion == "generar":
        res = content_manager.generar(cid)
        return f"Pieza #{cid} renderizada." if res.get("generado") else f"Error al renderizar #{cid}: {res.get('error')}"
    if accion == "publicar_ig":
        res = ig_publisher.publicar_pieza_ig(cid)
        return f"Pieza #{cid} publicada en Instagram ({res.get('ig_media_id')})." if res.get("publicado") else f"No se publicó #{cid}: {res.get('error')}"
    if accion == "descartar":
        res = content_manager.descartar(cid, nota="descartada desde el panel 8787")
        return f"Pieza #{cid} descartada." if res.get("descartado") else f"No se pudo descartar #{cid}."
    return "Acción desconocida."


class ManejadorPanel(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:  # noqa: ANN002
        return  # Silencioso en segundo plano

    def _servir_poster(self, cid_txt: str) -> None:
        """Miniatura para la cola del celular. Una imagen se sirve tal cual; de un video se
        saca un fotograma con ffmpeg y se cachea al lado, para no re-extraerlo en cada scroll
        (y para no mandar un mp4 entero por datos moviles solo para ver la caratula).
        """
        if not cid_txt.isdigit():
            self.send_error(404)
            return
        archivo = _archivo_seguro_de_pieza(int(cid_txt), 0)
        if not archivo:
            self.send_error(404)
            return
        if archivo.suffix.lower() != ".mp4":
            self._responder_binario(
                archivo.read_bytes(),
                mimetypes.guess_type(archivo.name)[0] or "image/png",
                cache_control="private, max-age=300",
            )
            return

        poster = archivo.with_name(f"{archivo.stem}_poster.jpg")
        if not poster.is_file():
            try:
                subprocess.run(
                    ["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", str(archivo),
                     "-frames:v", "1", "-vf", "scale=360:-2", str(poster)],
                    check=True, capture_output=True, timeout=25,
                    env={"PATH": _path_herramientas()},
                )
            except Exception:
                self.send_error(404)  # sin ffmpeg no hay caratula; el resto del panel sigue vivo
                return
        self._responder_binario(poster.read_bytes(), "image/jpeg", cache_control="private, max-age=300")

    def _responder_binario(self, datos: bytes, mime: str, *, cache_control: str = "no-store") -> None:
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", cache_control)
        self._enviar_headers_seguridad()
        self.end_headers()
        try:
            self.wfile.write(datos)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _servir_media(self, parte_id: str, solo_headers: bool = False) -> None:
        cid_txt, _, lamina_txt = parte_id.partition("_")
        if not cid_txt.isdigit() or (lamina_txt and not lamina_txt.isdigit()):
            self.send_error(404)
            return
        archivo = _archivo_seguro_de_pieza(int(cid_txt), int(lamina_txt or 0))
        if not archivo:
            self.send_error(404)
            return
        total = archivo.stat().st_size
        mime = mimetypes.guess_type(archivo.name)[0] or "application/octet-stream"
        rango = (self.headers.get("Range") or "").strip()
        inicio, fin = 0, max(0, total - 1)
        es_parcial = False
        if rango.startswith("bytes=") and total > 0:
            parte = rango[6:].split(",", 1)[0].strip()
            if "-" in parte:
                izq, _, der = parte.partition("-")
                try:
                    if not izq and der:
                        inicio = max(0, total - int(der))
                    elif izq:
                        inicio = int(izq)
                        fin = int(der) if der else total - 1
                    fin = min(fin, total - 1)
                    if inicio > fin or inicio >= total:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{total}")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    es_parcial = True
                except ValueError:
                    es_parcial = False
        largo = (fin - inicio + 1) if total > 0 else 0
        self.send_response(206 if es_parcial else 200)
        self.send_header("Content-Type", mime)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "private, max-age=300")
        self.send_header("Content-Disposition", f'inline; filename="{archivo.name}"')
        if es_parcial:
            self.send_header("Content-Range", f"bytes {inicio}-{fin}/{total}")
        self.send_header("Content-Length", str(largo))
        self.end_headers()
        if solo_headers or largo <= 0:
            return
        try:
            restante = largo
            with archivo.open("rb") as fh:
                if inicio > 0:
                    fh.seek(inicio)
                while restante > 0:
                    bloque = fh.read(min(65536, restante))
                    if not bloque:
                        break
                    self.wfile.write(bloque)
                    restante -= len(bloque)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _ip_cliente(self) -> str:
        """IP real del cliente, para el bloqueo por intentos fallidos de PIN.

        `CF-Connecting-IP` y `X-Forwarded-For` son cabeceras que cualquiera puede
        escribir. Si se les cree siempre, un atacante en la LAN manda una IP inventada
        distinta en cada intento y el bloqueo de "demasiados intentos" nunca muerde:
        se puede probar el PIN de 4 dígitos sin límite. Solo se les cree cuando la
        conexión entra por loopback, que es por donde llega `cloudflared`; una
        conexión directa por LAN usa la IP del socket, que no se puede falsear."""
        directo = (self.client_address[0] if self.client_address else "") or ""
        if directo in _PROXY_CONFIABLE:
            cf_ip = (self.headers.get("CF-Connecting-IP") or "").strip()
            if cf_ip:
                return cf_ip
            xff = (self.headers.get("X-Forwarded-For") or "").strip()
            if xff:
                return xff.split(",", 1)[0].strip()
        return directo or "local"

    # ---------------------------------------------------------------- CSRF
    # El panel vive detrás de un PIN y de una cookie de sesión. La cookie es
    # `SameSite=Lax`, que NO protege un POST con formulario desde otro sitio en
    # navegadores viejos (y el S5 usa uno viejo). Sin esto, una página cualquiera
    # podía hacer POST a /accion con la cookie de Raymond y pausar leads o disparar
    # acciones del panel. Las llamadas con `Authorization: Bearer <PIN>` quedan
    # exentas: un sitio ajeno no puede poner esa cabecera, y es como llaman los
    # scripts propios.
    def _origen_mismo_sitio(self) -> bool:
        if (self.headers.get("Sec-Fetch-Site") or "").strip().lower() == "same-origin":
            return True
        host = (self.headers.get("Host") or "").strip().lower()
        crudo = (self.headers.get("Origin") or "").strip()
        if not crudo:
            crudo = (self.headers.get("Referer") or "").strip()
        if not crudo or not host:
            # Sin Origin ni Referer no hay forma de saber de dónde viene: se rechaza.
            # Un navegador siempre manda al menos uno en un POST de formulario.
            return False
        if crudo.lower() == "null":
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

    def _es_https(self) -> bool:
        proto = (self.headers.get("X-Forwarded-Proto") or "").strip().lower()
        if proto == "https":
            return True
        visitor = (self.headers.get("CF-Visitor") or "").lower()
        return '"https"' in visitor

    def _esta_autenticado(self) -> bool:
        pin = leer_panel_pin()
        if not pin:
            return True
        auth_hdr = (self.headers.get("Authorization") or "").strip()
        if auth_hdr.lower().startswith("bearer "):
            if hmac.compare_digest(auth_hdr[7:].strip(), pin):
                return True
        raw_cookie = self.headers.get("Cookie") or ""
        if raw_cookie:
            jar = SimpleCookie()
            try:
                jar.load(raw_cookie)
            except Exception:
                return False
            morsel = jar.get(_COOKIE_AUTH)
            if morsel and verificar_cookie_sesion(morsel.value, pin):
                return True
        return False

    def _enviar_headers_seguridad(self) -> None:
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")

    def _rechazar_sin_auth(self, ruta: str, *, es_pagina: bool = False) -> None:
        if es_pagina:
            destino = "/login?" + urllib.parse.urlencode({"next": _sanitizar_next(ruta)})
            self.send_response(302)
            self.send_header("Location", destino)
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self._enviar_headers_seguridad()
            self.end_headers()
            return
        if ruta.startswith("/api/"):
            self._responder_json({"error": "auth_required"}, status=401)
            return
        self.send_response(401)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", "12")
        self.send_header("Cache-Control", "no-store")
        self._enviar_headers_seguridad()
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(b"Unauthorized")
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _servir_login(self, next_path: str, error: str = "", status: int = 200) -> None:
        cuerpo = _render_login_html(next_path, error=error)
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self._enviar_headers_seguridad()
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_HEAD(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        ruta = parsed.path
        if ruta.startswith("/assets/"):
            archivo = _archivo_estatico_de_panel(ruta)
            if not archivo:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", _MIME_ESTATICOS[archivo.suffix.lower()])
            self.send_header("Content-Length", str(archivo.stat().st_size))
            self.end_headers()
            return
        if not self._esta_autenticado():
            self._rechazar_sin_auth(ruta, es_pagina=False)
            return
        if ruta.startswith("/media/"):
            self._servir_media(ruta.removeprefix("/media/").strip("/"), solo_headers=True)
            return
        if ruta in ("/", "/mensajes.html", "/monitor.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        self.send_error(404)

    def _comprimir_si_acepta(self, datos: bytes) -> tuple[bytes, bool]:
        ae = (self.headers.get("Accept-Encoding") or "").lower()
        if "gzip" in ae and len(datos) >= 512:
            return gzip.compress(datos, compresslevel=5), True
        return datos, False

    def _etag_coincide(self, etag: str) -> bool:
        inm = (self.headers.get("If-None-Match") or "").strip()
        if not inm or not etag:
            return False
        objetivo = etag.removeprefix("W/").strip().strip('"')
        for parte in inm.split(","):
            candidato = parte.strip()
            if candidato == "*":
                return True
            if candidato.removeprefix("W/").strip().strip('"') == objetivo:
                return True
        return False

    def _responder_304(self, etag: str) -> None:
        self.send_response(304)
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", "0")
        if not leer_panel_pin():
            self.send_header("Access-Control-Allow-Origin", "*")
        self._enviar_headers_seguridad()
        self.end_headers()

    def _responder_json(self, cuerpo_obj: object, status: int = 200, *, etag: str = "") -> None:
        crudo = json.dumps(cuerpo_obj, ensure_ascii=False, default=str).encode("utf-8")
        cuerpo, comprimido = self._comprimir_si_acepta(crudo)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if comprimido:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(cuerpo)))
        if not leer_panel_pin():
            self.send_header("Access-Control-Allow-Origin", "*")
        if etag:
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "no-store")
        self._enviar_headers_seguridad()
        self.end_headers()
        try:
            self.wfile.write(cuerpo)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _leer_json_post(self) -> dict:
        largo = min(1 << 16, max(0, int(self.headers.get("Content-Length") or "0")))
        crudo = self.rfile.read(largo).decode("utf-8", errors="replace")
        try:
            datos = json.loads(crudo) if crudo.strip() else {}
            return datos if isinstance(datos, dict) else {}
        except json.JSONDecodeError:
            return {}

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        ruta = parsed.path

        if ruta == "/login":
            qs = urllib.parse.parse_qs(parsed.query)
            destino = _sanitizar_next((qs.get("next") or ["/monitor.html"])[0])
            if self._esta_autenticado():
                self.send_response(302)
                self.send_header("Location", destino)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._servir_login(destino)
            return

        if ruta == "/logout":
            self.send_response(302)
            self.send_header("Location", "/login")
            self.send_header("Set-Cookie", f"{_COOKIE_AUTH}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        # Íconos y manifest de PWA son públicos para que iOS/Android instalen la app sin bloquearse
        if ruta.startswith("/assets/"):
            archivo = _archivo_estatico_de_panel(ruta)
            if not archivo:
                self.send_error(404)
                return
            datos = archivo.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", _MIME_ESTATICOS[archivo.suffix.lower()])
            self.send_header("Content-Length", str(len(datos)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            try:
                self.wfile.write(datos)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        if not self._esta_autenticado():
            es_pagina = ruta in ("/", "/mensajes.html", "/monitor.html", "/uso.html")
            self._rechazar_sin_auth(ruta, es_pagina=es_pagina)
            return

        if ruta in ("/", "/mensajes.html"):
            database.init_db()
            qs = urllib.parse.parse_qs(parsed.query)
            aviso = (qs.get("aviso") or [""])[0][:240]
            crudo = panel_mensajes.render(
                database.list_landing_messages(limit=200),
                database.list_content(limit=80),
                estado_motor=panel_mensajes.construir_estado_motor(aviso=aviso),
                interactivo=True,
            ).encode("utf-8")
            cuerpo, comprimido = self._comprimir_si_acepta(crudo)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            if comprimido:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self._enviar_headers_seguridad()
            self.end_headers()
            try:
                self.wfile.write(cuerpo)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        if ruta.startswith("/media/"):
            self._servir_media(ruta.removeprefix("/media/").strip("/"), solo_headers=False)
            return

        if ruta.startswith("/poster/"):
            self._servir_poster(ruta.removeprefix("/poster/").strip("/"))
            return

        if ruta == "/api/estado":
            qs = urllib.parse.parse_qs(parsed.query)
            incluir_detalle = (qs.get("completo") or ["0"])[0] == "1"
            datos, etag = panel_api.construir_estado_monitor_con_etag(incluir_detalle=incluir_detalle)
            if self._etag_coincide(etag):
                self._responder_304(etag)
                return
            self._responder_json(datos, etag=etag)
            return

        if ruta == "/api/uso":
            qs = urllib.parse.parse_qs(parsed.query)
            try:
                dias = max(1, min(60, int((qs.get("dias") or ["7"])[0])))
            except ValueError:
                dias = 7
            self._responder_json(uso_agentes.resumen(dias))
            return

        if ruta == "/api/conversion":
            qs = urllib.parse.parse_qs(parsed.query)
            dia = (qs.get("dia") or ["hoy"])[0]
            self._responder_json(panel_api.construir_conversion_dia(dia))
            return

        if ruta in ("/monitor.html", "/uso.html"):
            archivo = _archivo_estatico_de_panel(ruta)
            if not archivo:
                self.send_error(404)
                return
            st = archivo.stat()
            etag = f'W/"{st.st_mtime_ns:x}-{st.st_size:x}"'
            if self._etag_coincide(etag):
                self._responder_304(etag)
                return
            cuerpo, comprimido = self._comprimir_si_acepta(archivo.read_bytes())
            self.send_response(200)
            self.send_header("Content-Type", _MIME_ESTATICOS[archivo.suffix.lower()])
            if comprimido:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-cache")
            self._enviar_headers_seguridad()
            self.end_headers()
            try:
                self.wfile.write(cuerpo)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        self.send_error(404)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        ruta = parsed.path

        if ruta == "/login":
            largo = min(2048, max(0, int(self.headers.get("Content-Length") or "0")))
            crudo = self.rfile.read(largo).decode("utf-8", errors="replace")
            pares = urllib.parse.parse_qs(crudo)
            pin_ingresado = (pares.get("pin") or [""])[0].strip()
            destino = _sanitizar_next((pares.get("next") or ["/monitor.html"])[0])
            pin_real = leer_panel_pin()
            ip = self._ip_cliente()

            if not pin_real:
                self.send_response(303)
                self.send_header("Location", destino)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

            if _ip_bloqueada(ip):
                self._servir_login(destino, error="Demasiados intentos. Espera 15 minutos.", status=429)
                return

            if not pin_ingresado or not hmac.compare_digest(pin_ingresado, pin_real):
                _registrar_fallo_login(ip)
                self._servir_login(destino, error="Clave incorrecta.", status=401)
                return

            _limpiar_fallos_login(ip)
            token = crear_cookie_sesion(pin_real)
            cookie = f"{_COOKIE_AUTH}={token}; Path=/; Max-Age={_SESION_SEGUNDOS}; HttpOnly; SameSite=Lax"
            if self._es_https():
                cookie += "; Secure"
            self.send_response(303)
            self.send_header("Location", destino)
            self.send_header("Set-Cookie", cookie)
            self.send_header("Content-Length", "0")
            self._enviar_headers_seguridad()
            self.end_headers()
            return

        if not self._esta_autenticado():
            self._rechazar_sin_auth(ruta, es_pagina=False)
            return

        if ruta in _POST_MUTADORES and not self._csrf_ok():
            if ruta.startswith("/api/"):
                self._responder_json({"error": "origen no permitido"}, 403)
            else:
                self.send_error(403, "origen no permitido")
            return

        if ruta == "/api/preguntar":
            datos = self._leer_json_post()
            pregunta = str(datos.get("pregunta") or "").strip()
            if not pregunta:
                self._responder_json({"respuesta": "Escribe algo en el cuadro antes de preguntar."}, 400)
                return
            self._responder_json({"respuesta": panel_api.responder_pregunta(pregunta)})
            return

        if ruta == "/api/accion":
            datos = self._leer_json_post()
            accion = str(datos.get("accion") or "")
            if accion in ("pausar_lead", "reactivar_lead"):
                try:
                    lead_id = int(datos.get("lead_id"))
                except (TypeError, ValueError):
                    self._responder_json({"error": "lead_id inválido"}, 400)
                    return
                resultado = panel_api.accion_pausar_lead(lead_id, pausado=(accion == "pausar_lead"))
                self._responder_json(resultado)
                return
            if accion == "reintentar_ig":
                try:
                    content_id = int(datos.get("content_id"))
                except (TypeError, ValueError):
                    self._responder_json({"ok": False, "error": "content_id inválido"}, 400)
                    return
                self._responder_json(panel_api.accion_reintentar_ig(content_id))
                return
            self._responder_json({"error": "acción desconocida"}, 404)
            return

        if ruta != "/accion":
            self.send_error(404)
            return
        largo = min(4096, max(0, int(self.headers.get("Content-Length") or "0")))
        crudo = self.rfile.read(largo).decode("utf-8", errors="replace")
        pares = urllib.parse.parse_qs(crudo)
        form = {k: (v[0] if v else "") for k, v in pares.items()}
        aviso = ejecutar_accion_panel(form.get("accion", ""), form)
        panel_api.invalidar_cache_monitor()
        destino = "/mensajes.html?" + urllib.parse.urlencode({"aviso": aviso})
        self.send_response(303)
        self.send_header("Location", destino)
        self.send_header("Content-Length", "0")
        self.end_headers()


class ServidorPanel(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address) -> None:  # noqa: ANN001
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, TimeoutError)):
            return  # cierre normal de keep-alive en Safari/Cloudflare
        super().handle_error(request, client_address)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Servidor local del panel de El Socio (puerto 8787).")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--dry-run", action="store_true", help="Valida configuración sin abrir el puerto.")
    args = parser.parse_args(argv)

    if args.dry_run:
        print(f'{{"ok": true, "dry_run": true, "bind": "{args.host}:{args.port}"}}')
        return 0

    database.init_db()
    servidor = ServidorPanel((args.host, args.port), ManejadorPanel)
    print(f"Panel de El Socio activo en http://{args.host}:{args.port}/mensajes.html")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
