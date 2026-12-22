#!/usr/bin/env python3
"""Publicador autónomo en Instagram vía API OFICIAL de Meta (Instagram Graph API).

PROHIBIDO usar bots, scrapers o clientes privados (riesgo de baneo permanente).
Este módulo usa exclusivamente los endpoints oficiales de Meta (`graph.instagram.com`
o `graph.facebook.com`) con `urllib.request` de Python stdlib (0 USD, 0 SDKs):

  1. Si la pieza es imagen `.png`, la convierte a `.jpg` con Pillow (puro Python, corre
     igual en Mac y en Termux/Android; Meta rechaza PNG con subcódigo 2207005, solo acepta JPEG).
  2. Obtiene una URL HTTPS pública temporal de auto-borrado en 1h (o usa
     `IG_MEDIA_BASE_URL` si se configuró dominio propio).
  3. Crea el contenedor oficial (`IMAGE`, `REELS`, `STORIES` o `CAROUSEL` con sus láminas hijas), espera a `status_code=FINISHED`
     y publica con `/{IG_USER_ID}/media_publish`.
  4. Guardas duras en código:
     - Revisa `revisar_guarda_precios()` sobre gancho + caption antes de publicar.
     - Tope diario duro (`IG_MAX_DAILY_POSTS`, por defecto 1).
     - Interruptor `ig_auto_publish` (BD `settings` manda sobre `.env`):
       `0` = deja la pieza lista en `generado` esperando aprobación en el panel 8787;
       `1` = publica solo sin intervención humana.
     - Rollback limpio: si Meta falla en cualquier paso, la pieza permanece en
       `generado`, guarda `error_ig` y NO ensucia `RESULTADOS_MERCADO.md`.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import autopilot_dispatcher  # noqa: E402
import content_manager  # noqa: E402
import reel_plan  # noqa: E402
import database  # noqa: E402
import log_socio  # noqa: E402
import sales_agent  # noqa: E402

GRAPH_VERSION = "v21.0"
LITTERBOX_API = "https://litterbox.catbox.moe/resources/internals/api.php"
MAX_POLLS_META = 24
PAUSA_POLL_SEG = 5.0
TIMEOUT_HTTP_IG = 60
MAX_JPEG_BYTES = 8 * 1024 * 1024  # Límite oficial de Meta para JPEG: 8 MB
HORAS_COLA_ESTANCADA = 48.0


class ErrorIG(Exception):
    """Error controlado en la publicación o consulta de Instagram Graph API."""


DIAS_RENOVACION_TOKEN = 25


_CLAVES_IG_AJUSTABLES = (
    "IG_MAX_DAILY_POSTS",
    "IG_DAILY_VIDEOS",
    "IG_DAILY_POSTS",
    "IG_DAILY_STORIES",
    "IG_DAILY_CAROUSELS",
    "IG_MIN_INTERVAL_MINUTES",
)


def cargar_config_ig() -> dict[str, str]:
    """Lee configuración desde `.env` + `settings` local sin exponer jamás el token."""
    cfg = autopilot_dispatcher.load_env_file()
    if database.DB_PATH.exists():
        try:
            ajustes = database.get_settings()
            # Si ya hubo renovación automática, el token renovado en BD es más nuevo que `.env`.
            tok_bd = (ajustes.get("ig_access_token") or "").strip()
            if tok_bd and (ajustes.get("ig_token_refreshed_at") or not (cfg.get("IG_ACCESS_TOKEN") or "").strip()):
                cfg["IG_ACCESS_TOKEN"] = tok_bd
            # El id de la BD es el que el propio token autodescubrió y confirmó contra Meta:
            # si `.env` quedó con el id de una cuenta vieja, publicar contra ella falla ("User
            # access is restricted"). Por eso la BD manda sobre `.env` cuando los dos difieren.
            uid_bd = (ajustes.get("ig_user_id") or "").strip()
            if uid_bd and uid_bd != (cfg.get("IG_USER_ID") or "").strip():
                cfg["IG_USER_ID"] = uid_bd
            if ajustes.get("ig_username"):
                cfg["IG_USERNAME"] = ajustes["ig_username"]
            for clave in _CLAVES_IG_AJUSTABLES:
                k_bd = clave.lower()
                if ajustes.get(k_bd) and not cfg.get(clave):
                    cfg[clave] = str(ajustes[k_bd])
        except Exception:
            pass

    for clave in (
        "IG_USER_ID", "IG_ACCESS_TOKEN", "IG_GRAPH_HOST",
        "IG_AUTO_PUBLISH", "REELS_REQUIERE_APROBACION", "IG_MEDIA_BASE_URL",
        *_CLAVES_IG_AJUSTABLES,
    ):
        if os.environ.get(clave):
            cfg[clave] = os.environ[clave]
    return cfg


def excepcion_de_mix() -> dict | None:
    """Un mix distinto para unos días concretos, guardado en `settings.ig_mix_excepcion`.

    Existe porque una tanda de reels hecha a mano no cabe en el mix orgánico: Raymond pidió
    3 Reels + 1 Historia dos días seguidos para sacar las seis muestras. **Caduca sola** por
    fecha — nadie tiene que acordarse de devolver el mix a la normalidad, que es justo el
    tipo de trabajo manual que no queremos dejarle.
    """
    if not database.DB_PATH.exists():
        return None
    try:
        crudo = (database.get_settings().get("ig_mix_excepcion") or "").strip()
    except Exception:  # noqa: BLE001 — sin BD se usa el mix de siempre
        return None
    if not crudo:
        return None
    try:
        datos = json.loads(crudo)
    except ValueError:
        return None
    if str(datos.get("hasta", "")) < date.today().isoformat():
        return None
    return datos


def publicar_desde() -> str:
    """Fecha a partir de la cual se puede publicar ('' = ya). Caduca sola."""
    if not database.DB_PATH.exists():
        return ""
    try:
        desde = (database.get_settings().get("ig_publicar_desde") or "").strip()
    except Exception:  # noqa: BLE001
        return ""
    return desde if desde > date.today().isoformat() else ""


def limites_diarios_ig(cfg: dict[str, str]) -> dict[str, object]:
    """Topes diarios de publicación (por defecto: 2 Reels + 1 Post + 2 Historias = 5/día)."""
    exc = excepcion_de_mix()
    if exc:
        por_tipo = {t: int(exc.get(t, 0)) for t in ("video", "post", "historia", "carrusel")}
        return {
            "total": sum(por_tipo.values()),
            "usa_por_tipo": True,
            "por_tipo": por_tipo,
            "min_interval_min": int(exc.get("min_interval_min",
                                            sales_agent._entero(cfg, "IG_MIN_INTERVAL_MINUTES", 75))),
            "excepcion_hasta": exc.get("hasta", ""),
        }
    max_videos = sales_agent._entero(cfg, "IG_DAILY_VIDEOS", 2)
    max_posts = sales_agent._entero(cfg, "IG_DAILY_POSTS", 1)
    max_historias = sales_agent._entero(cfg, "IG_DAILY_STORIES", 2)
    max_carruseles = sales_agent._entero(cfg, "IG_DAILY_CAROUSELS", 1)
    suma_mix = max_videos + max_posts + max_historias + max_carruseles

    tiene_total_explicito = bool(str(cfg.get("IG_MAX_DAILY_POSTS") or "").strip())
    max_total = (
        sales_agent._entero(cfg, "IG_MAX_DAILY_POSTS", suma_mix)
        if tiene_total_explicito else suma_mix
    )
    usa_por_tipo = (not tiene_total_explicito) or any(
        bool(str(cfg.get(k) or "").strip())
        for k in ("IG_DAILY_VIDEOS", "IG_DAILY_POSTS", "IG_DAILY_STORIES", "IG_DAILY_CAROUSELS")
    )
    return {
        "total": max_total,
        "usa_por_tipo": usa_por_tipo,
        "por_tipo": {"video": max_videos, "post": max_posts, "historia": max_historias,
                     "carrusel": max_carruseles},
        "min_interval_min": sales_agent._entero(cfg, "IG_MIN_INTERVAL_MINUTES", 75),
    }


def modo_autonomo_activo(cfg: dict[str, str] | None = None) -> bool:
    """El candado `REELS_REQUIERE_APROBACION=true` manda sobre todo; si no, `settings.ig_auto_publish` manda sobre `.env`."""
    cfg = cargar_config_ig() if cfg is None else cfg
    candado = str(cfg.get("REELS_REQUIERE_APROBACION", "")).strip().lower()
    if candado in ("1", "true", "yes", "si", "sí", "on"):
        return False
    if database.DB_PATH.exists():
        guardado = database.get_settings().get("ig_auto_publish")
        if guardado in ("0", "1"):
            return guardado == "1"
    crudo = str(cfg.get("IG_AUTO_PUBLISH", "")).strip().lower()
    if crudo in ("0", "false", "no", "off"):
        return False
    if crudo in ("1", "true", "si", "sí", "on"):
        return True
    return True


def cambiar_modo_autonomo(activo: bool) -> bool:
    database.init_db()
    database.update_settings({"ig_auto_publish": "1" if activo else "0"})
    return activo


def verificar_acceso_ig(cfg: dict[str, str] | None = None) -> dict[str, object]:
    """Comprueba CONTRA META que el token pueda publicar en la cuenta de `IG_USER_ID`.

    Antes `estado_ig` decía "credenciales listas" con solo mirar que el .env tuviera texto, y
    por eso reportaba verde mientras Meta respondía "API access blocked" (pasó el 2026-11-26:
    el token traía permiso para otra cuenta IG, no para la de El Socio). Aquí se lee el
    `debug_token` oficial y se compara el `IG_USER_ID` con los `target_ids` a los que el
    usuario realmente le concedió `instagram_content_publish`.
    """
    cfg = cargar_config_ig() if cfg is None else cfg
    token = (cfg.get("IG_ACCESS_TOKEN") or "").strip()
    user_id = (cfg.get("IG_USER_ID") or "").strip()
    if not token:
        return {"puede_publicar": False, "motivo": "falta_token",
                "arreglo": "No hay IG_ACCESS_TOKEN en .env."}
    base = _url_base_graph(cfg)
    # `debug_token` se consulta con el token de APP cuando hay credenciales. Un token de usuario
    # del sistema NO puede inspeccionarse a sí mismo: Meta responde "(#100) You must provide an
    # app access token, or a user access token that is an owner or developer of the app".
    # Pasó en vivo el 2026-11-29 al instalar el primer SUAT. Sin credenciales de app se cae al
    # propio token, que es lo que funcionaba con los tokens de usuario.
    app_id = (cfg.get("IG_APP_ID") or "").strip()
    app_secret = (cfg.get("IG_APP_SECRET") or "").strip()
    inspector = f"{app_id}|{app_secret}" if app_id and app_secret else token
    try:
        d = _graph_get(f"{base}/debug_token", {"input_token": token}, inspector).get("data", {})
    except ErrorIG as exc:
        detalle = str(exc)
        # Caso real del 2026-11-26: la app está en modo Desarrollo y el dueño del token no tiene
        # rol ACEPTADO en ella. Invitar a alguien como administrador no basta: mientras no acepte
        # la invitación desde su propia cuenta, Meta lo trata como si no tuviera rol.
        if "on behalf of user" in detalle:
            m = re.search(r"on behalf of user\s+(\d+)", detalle)
            usuario = m.group(1) if m else ""
            return {"puede_publicar": False, "motivo": "usuario_sin_rol_en_la_app",
                    "usuario_rechazado": usuario, "detalle": detalle,
                    "arreglo": ("La app está en modo Desarrollo y esta cuenta de Facebook no tiene rol ACEPTADO "
                                "en ella. Invitarla no basta: hay que aceptar la invitación desde esa cuenta "
                                "(developers.facebook.com → Solicitudes), o pasar la app a modo Live.")}
        return {"puede_publicar": False, "motivo": "token_no_verificable", "detalle": detalle,
                "arreglo": "Meta no acepta el token ni para inspeccionarlo: hay que generarlo de nuevo."}
    if not d.get("is_valid"):
        return {"puede_publicar": False, "motivo": "token_invalido",
                "arreglo": "El token caducó o fue revocado: hay que generarlo de nuevo."}
    autorizadas: list[str] = []
    for g in d.get("granular_scopes") or []:
        if g.get("scope") == "instagram_content_publish":
            autorizadas = [str(x) for x in (g.get("target_ids") or [])]
    if "instagram_content_publish" not in (d.get("scopes") or []):
        return {"puede_publicar": False, "motivo": "sin_permiso_de_publicacion", "cuentas_autorizadas": autorizadas,
                "arreglo": "El token no trae el permiso instagram_content_publish."}
    if autorizadas and user_id and user_id not in autorizadas:
        return {"puede_publicar": False, "motivo": "cuenta_no_autorizada",
                "cuenta_configurada": user_id, "cuentas_autorizadas": autorizadas,
                "arreglo": ("El token publica en otra cuenta de Instagram, no en la de El Socio. "
                            "Hay que volver a generar el token marcando la cuenta correcta en el "
                            "diálogo de Meta, o corregir IG_USER_ID si la cuenta buena es otra.")}
    return {"puede_publicar": True, "cuenta_configurada": user_id, "cuentas_autorizadas": autorizadas}


def estado_ig(cfg: dict[str, str] | None = None) -> dict[str, object]:
    """Resumen seguro para el panel y `--dry-run` (cero secretos expuestos)."""
    cfg = cargar_config_ig() if cfg is None else cfg
    user_id = (cfg.get("IG_USER_ID") or "").strip()
    token = (cfg.get("IG_ACCESS_TOKEN") or "").strip()
    lims = limites_diarios_ig(cfg)
    publicados_hoy = database.ig_published_today() if database.DB_PATH.exists() else 0
    por_tipo_hoy = (
        database.ig_published_today_by_tipo()
        if database.DB_PATH.exists()
        else {"video": 0, "post": 0, "historia": 0, "carrusel": 0}
    )
    return {
        # Con el token basta: si falta IG_USER_ID, se autodescubre solo vía API oficial.
        "credenciales_listas": bool(token),
        "user_id_resuelto": bool(user_id),
        "username": (cfg.get("IG_USERNAME") or "").strip(),
        "auto_publish": modo_autonomo_activo(cfg),
        "max_daily_posts": int(lims["total"]),
        "cuota_por_tipo": lims["por_tipo"],
        "publicados_hoy": publicados_hoy,
        "publicados_por_tipo": por_tipo_hoy,
        "graph_base": _url_base_graph(cfg),
        # Verificación real contra Meta: sin esto el panel daba verde con la cuenta rota.
        "acceso_verificado": verificar_acceso_ig(cfg),
    }


def _url_base_graph(cfg: dict[str, str]) -> str:
    """Elige automáticamente `graph.instagram.com` (tokens IGAA...) o `graph.facebook.com`."""
    forzado = (cfg.get("IG_GRAPH_HOST") or "").strip().rstrip("/")
    if forzado:
        return forzado if "/v" in forzado else f"{forzado}/{GRAPH_VERSION}"
    token = (cfg.get("IG_ACCESS_TOKEN") or "").strip()
    host = "https://graph.instagram.com" if token.startswith("IGA") else "https://graph.facebook.com"
    return f"{host}/{GRAPH_VERSION}"


# ----------------------------------------- conversión JPEG + subida HTTPS efímera

def preparar_archivo_para_meta(ruta: Path) -> Path:
    """Asegura que el archivo cumpla los formatos oficiales de Meta Graph API.

    - Video Reel: `.mp4` H.264.
    - Imagen Post: Meta rechaza `.png` (error 2207005); convierte a `.jpg` con Pillow.
    """
    if not ruta.exists():
        raise ErrorIG(f"No existe el archivo renderizado: {ruta.name}")
    sufijo = ruta.suffix.lower()
    if sufijo == ".mp4":
        return ruta
    if sufijo in (".jpg", ".jpeg"):
        if ruta.stat().st_size > MAX_JPEG_BYTES:
            raise ErrorIG("El JPEG supera el límite de 8 MB de Instagram Graph API.")
        return ruta
    if sufijo == ".png":
        destino_jpg = ruta.with_suffix(".jpg")
        try:
            from PIL import Image
            with Image.open(ruta) as img:
                img.convert("RGB").save(destino_jpg, "JPEG", quality=92)
        except Exception as exc:
            raise ErrorIG(f"No se pudo convertir PNG a JPEG con Pillow: {exc}")
        if not destino_jpg.exists():
            raise ErrorIG("La conversión con Pillow no generó el archivo JPEG esperado.")
        if destino_jpg.stat().st_size > MAX_JPEG_BYTES:
            raise ErrorIG("El JPEG convertido supera los 8 MB permitidos por Meta.")
        return destino_jpg
    raise ErrorIG(f"Formato no soportado por Instagram Graph API: {sufijo}")


GH_PAGES_DOCS_DIR = PROJECT_ROOT / "docs" / "ig-media"
GH_PAGES_BASE_URL = "https://reyvonblon.github.io/Elsocio/ig-media"
GH_PAGES_MAX_ARCHIVOS = 15  # conserva solo los últimos N; poda los viejos en cada subida
GH_PAGES_TIMEOUT_DEPLOY_SEG = 90


def _ejecutar_git(args: list[str], *, timeout: int = 30,
                  env: dict[str, str] | None = None) -> str:
    resultado = subprocess.run(
        ["git", *args], cwd=str(PROJECT_ROOT), check=True, timeout=timeout,
        capture_output=True, text=True,
        env={**(env if env is not None else os.environ), "GIT_TERMINAL_PROMPT": "0"},
    )
    return resultado.stdout


def _nombres_de_media_en_remoto(base: str) -> list[str]:
    """Qué archivos tiene hoy `docs/ig-media/` en el commit remoto `base`."""
    try:
        salida = _ejecutar_git(["ls-tree", "--name-only", f"{base}:docs/ig-media"])
    except subprocess.CalledProcessError:
        return []  # la carpeta todavía no existe en el remoto
    return [n.strip().rstrip("/") for n in salida.splitlines() if n.strip()]


def _podar_media_vieja_github_pages() -> list[str]:
    """Mantiene el repo liviano: solo conserva las últimas `GH_PAGES_MAX_ARCHIVOS` piezas."""
    if not GH_PAGES_DOCS_DIR.is_dir():
        return []
    archivos = sorted(GH_PAGES_DOCS_DIR.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True)
    borrados = []
    for p in archivos[GH_PAGES_MAX_ARCHIVOS:]:
        p.unlink(missing_ok=True)
        borrados.append(str(p.relative_to(PROJECT_ROOT)))
    return borrados


def subir_a_github_pages(ruta: Path) -> str:
    """Alternativa propia y confiable a servicios gratis de terceros: publica el archivo en
    `docs/ig-media/` (el mismo GitHub Pages que ya sirve la landing) y espera a que el deploy
    esté en vivo antes de devolver la URL (Meta tiene que poder bajarla ya mismo).

    El commit se construye con plumbing SOBRE `origin/main` y se empuja por su sha:
    `commit-tree` + `push <sha>:main`. Así no toca la rama en la que esté el repo, ni el índice,
    ni el working tree. Antes hacía `git add` + `commit` + `push HEAD:main`, y eso rompía de dos
    formas que pasaron en vivo el 2026-11-29: trabajando en una rama (`reels-coherencia`) el push
    salía rechazado por *non-fast-forward* y NADA se publicaba, y de paso los commits de media
    caían dentro de la rama de trabajo.
    """
    GH_PAGES_DOCS_DIR.mkdir(parents=True, exist_ok=True)
    destino = GH_PAGES_DOCS_DIR / ruta.name
    if destino.resolve() != ruta.resolve():
        shutil.copy2(ruta, destino)
    _podar_media_vieja_github_pages()
    conservar = {p.name for p in GH_PAGES_DOCS_DIR.glob("*") if p.is_file()}

    ultimo_error = ""
    for intento in range(2):  # si otra sesión empuja entre el fetch y el push, se reintenta
        try:
            _ejecutar_git(["fetch", "origin", "main"], timeout=120)
            base = _ejecutar_git(["rev-parse", "origin/main"]).strip()
            indice = PROJECT_ROOT / ".git" / f"index-ig-media-{os.getpid()}"
            indice.unlink(missing_ok=True)
            entorno = {**os.environ, "GIT_INDEX_FILE": str(indice)}
            try:
                _ejecutar_git(["read-tree", base], env=entorno)
                blob = _ejecutar_git(["hash-object", "-w", "--", str(destino)],
                                     timeout=120).strip()
                _ejecutar_git(["update-index", "--add", "--cacheinfo",
                               f"100644,{blob},docs/ig-media/{ruta.name}"], env=entorno)
                for nombre in _nombres_de_media_en_remoto(base):
                    if nombre != ruta.name and nombre not in conservar:
                        _ejecutar_git(["update-index", "--force-remove",
                                       f"docs/ig-media/{nombre}"], env=entorno)
                arbol = _ejecutar_git(["write-tree"], env=entorno, timeout=120).strip()
            finally:
                indice.unlink(missing_ok=True)

            arbol_base = _ejecutar_git(["rev-parse", f"{base}^{{tree}}"]).strip()
            if arbol != arbol_base:
                commit = _ejecutar_git(
                    ["commit-tree", arbol, "-p", base, "-m", f"Media IG: {ruta.name}"]
                ).strip()
                # `-c http.version=HTTP/1.1 -c http.postBuffer=524288000`: sin esto, el push de
                # binarios (video/imagen) corta la conexión a mitad con "unexpected disconnect
                # while reading sideband packet" en esta red — probado y confirmado en vivo.
                _ejecutar_git([
                    "-c", "http.version=HTTP/1.1", "-c", "http.postBuffer=524288000",
                    "push", "origin", f"{commit}:main",
                ], timeout=600)
                _ejecutar_git(["fetch", "origin", "main"], timeout=120)
            break
        except subprocess.CalledProcessError as exc:
            ultimo_error = ((exc.stderr or "") + (exc.stdout or ""))[:300]
            if intento == 1:
                if "could not read Username" in ultimo_error or "Authentication failed" in ultimo_error:
                    ultimo_error = ("SIN CREDENCIALES de GitHub para push (el llavero de macOS no "
                                    "tiene token de github.com): requiere acción humana. " + ultimo_error)
                raise ErrorIG(f"git falló publicando en GitHub Pages: {ultimo_error}") from None
        except subprocess.TimeoutExpired:
            raise ErrorIG("git tardó demasiado publicando en GitHub Pages.") from None

    url = f"{GH_PAGES_BASE_URL}/{urllib.parse.quote(ruta.name)}"
    desde = time.time()
    while time.time() - desde < GH_PAGES_TIMEOUT_DEPLOY_SEG:
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                if resp.status == 200:
                    return url
        except urllib.error.URLError:
            pass
        time.sleep(5)
    raise ErrorIG(f"GitHub Pages no sirvió '{ruta.name}' a tiempo (>{GH_PAGES_TIMEOUT_DEPLOY_SEG}s).")


def _subir_litterbox(ruta: Path) -> str:
    """Último recurso: servicio gratis de terceros, efímero (se autodestruye en 1h) y sin
    garantía de disponibilidad — úsalo solo si GitHub Pages falló."""
    limite = "----ElSocioBoundary" + secrets.token_hex(12)
    mime = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
    contenido = ruta.read_bytes()

    partes: list[bytes] = []
    for campo, valor in (("reqtype", "fileupload"), ("time", "1h")):
        partes.append(
            f"--{limite}\r\n"
            f'Content-Disposition: form-data; name="{campo}"\r\n\r\n'
            f"{valor}\r\n".encode("utf-8")
        )
    partes.append(
        f"--{limite}\r\n"
        f'Content-Disposition: form-data; name="fileToUpload"; filename="{ruta.name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n".encode("utf-8")
    )
    partes.append(contenido)
    partes.append(f"\r\n--{limite}--\r\n".encode("utf-8"))
    cuerpo = b"".join(partes)

    req = urllib.request.Request(
        LITTERBOX_API,
        data=cuerpo,
        method="POST",
        headers={
            "Content-Type": f"multipart/form-data; boundary={limite}",
            "User-Agent": "ElSocioPublisher/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            url = resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.URLError as exc:
        raise ErrorIG(f"Fallo al subir archivo temporal HTTPS: {exc}") from None

    if not url.startswith("https://"):
        raise ErrorIG(f"El servidor temporal no devolvió una URL HTTPS válida: {url[:120]}")
    return url


def obtener_url_publica_https(ruta: Path, cfg: dict[str, str]) -> str:
    """Devuelve una URL `https://` accesible por los servidores de Meta.

    Orden: 1) `IG_MEDIA_BASE_URL` si la configuraste a mano, 2) GitHub Pages de este mismo
    repo (confiable, bajo tu control), 3) un servicio gratis de terceros como último recurso
    (efímero y sin garantía — puede estar caído sin que sea culpa tuya).
    """
    base_propia = (cfg.get("IG_MEDIA_BASE_URL") or "").strip().rstrip("/")
    if base_propia:
        if not base_propia.startswith("https://"):
            raise ErrorIG("IG_MEDIA_BASE_URL debe empezar por https://")
        return f"{base_propia}/{urllib.parse.quote(ruta.name)}"

    try:
        return subir_a_github_pages(ruta)
    except ErrorIG as error_github:
        try:
            return _subir_litterbox(ruta)
        except ErrorIG as error_litterbox:
            raise ErrorIG(
                f"GitHub Pages: {error_github}. Litterbox (respaldo): {error_litterbox}"
            ) from None


# ------------------------------------------------ llamadas a Meta Graph API

def _sanitizar_error_meta(texto: str, token: str) -> str:
    if token:
        texto = texto.replace(token, "[REDACTED]")
    return texto[:350]


def _graph_post(url: str, params: dict[str, str], token: str) -> dict:
    datos = urllib.parse.urlencode({**params, "access_token": token}).encode("utf-8")
    req = urllib.request.Request(
        url, data=datos, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_HTTP_IG) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detalle = ""
        try:
            detalle = err.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        raise ErrorIG(f"Meta HTTP {err.code}: {_sanitizar_error_meta(detalle, token)}") from None
    except urllib.error.URLError as exc:
        raise ErrorIG(f"Meta red: {_sanitizar_error_meta(str(exc.reason), token)}") from None


def _graph_get(url: str, params: dict[str, str], token: str) -> dict:
    qs = urllib.parse.urlencode({**params, "access_token": token})
    req = urllib.request.Request(f"{url}?{qs}", method="GET")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_HTTP_IG) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detalle = ""
        try:
            detalle = err.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        raise ErrorIG(f"Meta HTTP {err.code}: {_sanitizar_error_meta(detalle, token)}") from None
    except urllib.error.URLError as exc:
        raise ErrorIG(f"Meta red: {_sanitizar_error_meta(str(exc.reason), token)}") from None


def _esperar_contenedor_listo(base_graph: str, creation_id: str, token: str) -> None:
    """Espera a que Meta termine de procesar el contenedor (`status_code == FINISHED`)."""
    for intento in range(MAX_POLLS_META):
        estado = _graph_get(
            f"{base_graph}/{creation_id}",
            {"fields": "status_code,status"},
            token,
        )
        codigo = str(estado.get("status_code") or "").upper()
        if codigo == "FINISHED":
            return
        if codigo in ("ERROR", "EXPIRED"):
            detalle = str(estado.get("status") or codigo)
            raise ErrorIG(f"Meta rechazó procesar el archivo ({codigo}): {detalle[:220]}")
        # Si es imagen simple a veces no devuelve status_code y ya está lista.
        if not codigo and intento >= 1:
            return
        time.sleep(PAUSA_POLL_SEG)
    raise ErrorIG("Tiempo agotado esperando a que Meta termine de procesar el video (IN_PROGRESS).")


def descubrir_cuenta_ig(token: str, cfg: dict[str, str] | None = None) -> dict[str, str]:
    """Descubre automáticamente `IG_USER_ID` y `@username` con solo pegar `IG_ACCESS_TOKEN`.

    - Tokens `IGA...` (Instagram Login): consulta `/me?fields=user_id,id,username`.
    - Tokens `EAA...` (Facebook Login): consulta `/me/accounts?fields=instagram_business_account{id,username}`.
    Guarda el ID en `settings` para no volver a pedirlo nunca.
    """
    tok = (token or "").strip()
    if not tok:
        raise ErrorIG("Falta IG_ACCESS_TOKEN.")
    cfg_uso = dict(cfg or {})
    cfg_uso["IG_ACCESS_TOKEN"] = tok
    base = _url_base_graph(cfg_uso)

    uid = ""
    uname = ""
    if tok.startswith("IGA"):
        datos = _graph_get(f"{base}/me", {"fields": "user_id,id,username"}, tok)
        uid = str(datos.get("user_id") or datos.get("id") or "").strip()
        uname = str(datos.get("username") or "").strip()
    else:
        datos = _graph_get(
            f"{base}/me/accounts",
            {"fields": "instagram_business_account{id,username}"},
            tok,
        )
        for pagina in (datos.get("data") or []):
            ig_acc = pagina.get("instagram_business_account") or {}
            if ig_acc.get("id"):
                uid = str(ig_acc["id"]).strip()
                uname = str(ig_acc.get("username") or "").strip()
                break

    if not uid:
        raise ErrorIG("No se encontró una cuenta profesional de Instagram vinculada a ese token.")

    database.init_db()
    guardar = {"ig_user_id": uid}
    if uname:
        guardar["ig_username"] = uname
    if not database.get_settings().get("ig_token_refreshed_at"):
        guardar["ig_token_refreshed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    database.update_settings(guardar)
    return {"user_id": uid, "username": uname}


def renovar_token_ig_si_toca(
    cfg: dict[str, str] | None = None, *, dry_run: bool = False,
) -> dict[str, object]:
    """Renueva sola la llave de 60 días de Meta cada 25 días para que nunca venza."""
    cfg = cargar_config_ig() if cfg is None else cfg
    token = (cfg.get("IG_ACCESS_TOKEN") or "").strip()
    if not token or not token.startswith("IGA") or not database.DB_PATH.exists():
        return {"renovado": False, "razon": "no_aplica"}

    ajustes = database.get_settings()
    marca = (ajustes.get("ig_token_refreshed_at") or "").strip()
    ahora = datetime.now()
    if not marca:
        if not dry_run:
            database.update_settings({"ig_token_refreshed_at": ahora.strftime("%Y-%m-%d %H:%M:%S")})
        return {"renovado": False, "razon": "sello_inicial_creado"}

    try:
        dt_prev = datetime.strptime(marca, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        dt_prev = ahora - timedelta(days=DIAS_RENOVACION_TOKEN + 1)

    if (ahora - dt_prev).days < DIAS_RENOVACION_TOKEN:
        return {"renovado": False, "razon": "vigente"}
    if dry_run:
        return {"renovado": False, "dry_run": True, "razon": "listo_para_renovar"}

    datos = _graph_get(
        "https://graph.instagram.com/refresh_access_token",
        {"grant_type": "ig_refresh_token"},
        token,
    )
    nuevo = str(datos.get("access_token") or "").strip()
    if not nuevo:
        raise ErrorIG("Meta no devolvió `access_token` al renovar.")
    database.update_settings({
        "ig_access_token": nuevo,
        "ig_token_refreshed_at": ahora.strftime("%Y-%m-%d %H:%M:%S"),
    })
    return {"renovado": True}


# ------------------------------------------------ aprendizaje real: horario y hashtags

# Semilla inicial manual (NO es "tendencia" verificada, es punto de partida honesto mientras
# se junta desempeño real de la cuenta). Se reemplaza sola por los hashtags con mejor
# like+comentarios reales en cuanto hay >=5 publicaciones con datos.
_HASHTAGS_SEMILLA = [
    "marketingdigital", "pymes", "emprendedores", "negociosonline",
    "automatizacion", "redessociales", "marcapersonal", "contenidodigital",
]


def obtener_mejores_horas_ig(cfg: dict[str, str] | None = None, *, forzar: bool = False) -> dict[str, object]:
    """Aprende de Meta (`online_followers`, dato oficial real) a qué hora UTC hay más
    seguidores conectados, y lo guarda para que `ciclo_publicacion_autonoma` lo use.
    Se cachea ~20h porque Meta solo actualiza esta métrica una vez al día.
    """
    cfg = cargar_config_ig() if cfg is None else cfg
    database.init_db()
    ajustes = database.get_settings()
    if not forzar:
        marca = (ajustes.get("ig_mejores_horas_actualizado") or "").strip()
        if marca:
            try:
                if (datetime.now() - datetime.strptime(marca, "%Y-%m-%d %H:%M:%S")) < timedelta(hours=20):
                    return {"ok": True, "desde_cache": True}
            except ValueError:
                pass

    user_id = (cfg.get("IG_USER_ID") or "").strip()
    token = (cfg.get("IG_ACCESS_TOKEN") or "").strip()
    if not user_id or not token:
        return {"ok": False, "error": "Falta IG_USER_ID o IG_ACCESS_TOKEN."}

    base = _url_base_graph(cfg)
    try:
        datos = _graph_get(
            f"{base}/{user_id}/insights", {"metric": "online_followers", "period": "lifetime"}, token,
        )
    except ErrorIG as exc:
        return {"ok": False, "error": str(exc)}

    valores = (((datos.get("data") or [{}])[0]).get("values") or [])
    por_hora = (valores[-1].get("value") if valores else None) or {}
    if not por_hora:
        return {"ok": False, "error": "Meta aún no tiene datos de 'online_followers' (cuenta nueva o pocos seguidores)."}

    ranking = sorted(((int(h), int(v)) for h, v in por_hora.items()), key=lambda hv: -hv[1])
    mejores_utc = [h for h, _ in ranking[:6]]
    database.update_settings({
        "ig_mejores_horas_utc": json.dumps(mejores_utc),
        "ig_mejores_horas_actualizado": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    })
    return {"ok": True, "mejores_horas_utc": mejores_utc, "por_hora": por_hora}


# ------------------------------------------------ las franjas fijas del reel
#
# Raymond, 30-nov, viendo que los tres reels del día habían salido a las 10:49, 12:11 y 14:47:
# *"las horas están raras, siento que los 2 reels fuertes siempre deberían ser 1pm y 6pm"*, y
# *"si hay otro que va a salir extra por cualquier motivo, que salga a las 8pm"*.
#
# Tenía razón y la causa no era la que parecía. La hora la decidía `_mejor_momento_para_publicar`
# con `ig_mejores_horas_utc` —las seis horas con más seguidores conectados según Meta— pero esa
# métrica NUNCA LLEGÓ: `online_followers` no se sirve para cuentas con pocos seguidores, así que
# el ajuste estaba vacío y la función devolvía «sin_datos_de_horario_aun» = publica ya. Lo único
# que separaba las piezas era la pausa orgánica de 75 min, y por eso el día entero salía en
# bloque por la mañana: en cuanto había piezas listas, fuera.
#
# Las franjas fijas MANDAN sobre el aprendizaje de Meta. Si algún día esa métrica empieza a
# llegar, no puede mover la publicación de la 1pm: un horario que el dueño eligió no se negocia
# con un promedio, y además lo que Meta mide es cuándo hay gente conectada, no cuándo esa gente
# se para a ver un reel de venta.
FRANJAS_REEL = (13, 18, 20)   # hora LOCAL: los dos fuertes y el extra

# Cuánto sigue abierta una franja después de su hora.
#
# No es un margen de cortesía: el cerebro late cada 15 min y el Mac puede estar dormido, en
# render o sin internet justo a la hora en punto. Con una ventana de dos horas una franja
# perdida se recupera sola; sin ella, un portátil cerrado a la 1pm se come el reel del día.
# No llega a pisar la franja siguiente porque la de las 18:00 cierra a las 20:00, que es
# justo cuando abre la del extra.
MINUTOS_FRANJA = 120

# Antesala: cuánto antes de una franja se le deja de dar sitio a las piezas menores.
#
# No basta con que la franja gane a la pausa. El 2026-12-01 una historia salió 12:40, y aunque
# el reel de la 1pm ya no se desplaza, publicar una pieza menor veinte minutos antes del ancla
# del día gasta el alcance justo donde hacía falta. La antesala es de la pausa orgánica (75
# min) para que la pieza menor salga ANTES de ella o después del reel, nunca en medio.
MINUTOS_ANTESALA_FRANJA = 75


def _en_antesala_de_franja(ahora: datetime | None = None) -> int | None:
    """La franja de reel que empieza dentro de la antesala, o None."""
    ahora = ahora or datetime.now()
    for hora in sorted(FRANJAS_REEL):
        inicio = ahora.replace(hour=hora, minute=0, second=0, microsecond=0)
        if inicio - timedelta(minutes=MINUTOS_ANTESALA_FRANJA) <= ahora < inicio:
            return hora
    return None


def _franja_de_reel(ahora: datetime | None = None) -> int | None:
    """La franja abierta en este momento, o None si no toca reel."""
    ahora = ahora or datetime.now()
    for hora in sorted(FRANJAS_REEL, reverse=True):
        inicio = ahora.replace(hour=hora, minute=0, second=0, microsecond=0)
        if inicio <= ahora < inicio + timedelta(minutes=MINUTOS_FRANJA):
            return hora
    return None


def _reel_ya_salio_en_franja(franja: int, ahora: datetime | None = None) -> bool:
    """¿Ya se publicó un reel en esta franja de hoy?

    Se cuenta por la hora REAL de publicación y no con un contador aparte: así el sistema no
    puede desincronizarse con la realidad, y si una franja se perdió del todo no se "debe"
    nada — cada franja da un reel o ninguno, nunca dos seguidos para ponerse al día.
    """
    ahora = ahora or datetime.now()
    inicio = ahora.replace(hour=franja, minute=0, second=0, microsecond=0)
    fin = inicio + timedelta(minutes=MINUTOS_FRANJA)
    try:
        publicados = database.list_content(estado="publicado", limit=40)
    except Exception:  # noqa: BLE001 — sin BD legible, que no bloquee la publicación
        return False
    for pieza in publicados:
        if str(pieza.get("tipo") or "").strip().lower() != "video":
            continue
        marca = str(pieza.get("published_at") or "").strip()
        if not marca:
            continue
        try:
            cuando = datetime.strptime(marca[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        if inicio <= cuando < fin:
            return True
    return False


def _mejor_momento_para_publicar(cfg: dict[str, str]) -> tuple[bool, str]:
    """True si ahora es buena hora (o no hay dato aún). False = esperar una hora mejor hoy."""
    if not database.DB_PATH.exists():
        return True, "sin_bd"
    crudo = (database.get_settings().get("ig_mejores_horas_utc") or "").strip()
    if not crudo:
        return True, "sin_datos_de_horario_aun"
    try:
        mejores = {int(h) for h in json.loads(crudo)}
    except (ValueError, TypeError):
        return True, "datos_de_horario_invalidos"
    if not mejores:
        return True, "sin_datos_de_horario_aun"
    hora_utc = datetime.utcnow().hour
    if hora_utc in mejores:
        return True, "hora_optima_segun_seguidores_reales"
    if any(h > hora_utc for h in mejores):
        return False, "esperando_mejor_hora_hoy_segun_seguidores_reales"
    return True, "no_quedan_horas_optimas_hoy"


def _extraer_hashtags(texto: str) -> list[str]:
    return [m.lower() for m in re.findall(r"#(\w+)", texto or "")]


def obtener_mejores_hashtags_ig(top_n: int = 6) -> list[str]:
    """Hashtags propios con mejor like+comentarios reales hasta ahora. Si aún no hay
    suficiente historial propio, usa la semilla manual (declarada como estimación, no dato real)."""
    crudo = (database.get_settings().get("ig_hashtags_rendimiento") or "").strip() if database.DB_PATH.exists() else ""
    puntajes: dict[str, float] = {}
    if crudo:
        try:
            puntajes = {str(k): float(v) for k, v in json.loads(crudo).items()}
        except (ValueError, TypeError):
            puntajes = {}
    if len(puntajes) < 5:
        return list(_HASHTAGS_SEMILLA[:top_n])
    return [tag for tag, _ in sorted(puntajes.items(), key=lambda kv: -kv[1])[:top_n]]


def registrar_rendimiento_hashtags(hashtags: list[str], *, likes: int, comentarios: int) -> None:
    if not hashtags:
        return
    database.init_db()
    crudo = (database.get_settings().get("ig_hashtags_rendimiento") or "").strip()
    try:
        puntajes: dict[str, float] = json.loads(crudo) if crudo else {}
    except (ValueError, TypeError):
        puntajes = {}
    puntaje_pieza = float(likes) + float(comentarios) * 3.0
    for tag in hashtags:
        puntajes[tag] = puntajes.get(tag, 0.0) + puntaje_pieza
    database.update_settings({"ig_hashtags_rendimiento": json.dumps(puntajes, ensure_ascii=False)})


# ------------------------------------------------ publicación con guardas duras

def armar_caption_ig(pieza: dict) -> tuple[str, list[str]]:
    """Devuelve (caption_final, hashtags_usados). Los hashtags van en bloque aparte al
    final (nunca mezclados en el gancho/guion) para no romper la regla de 'sin hashtags
    basura' del texto en pantalla ni la voz humana del copy."""
    caption = str(pieza.get("caption") or "").strip()
    gancho = str(pieza.get("gancho") or "").strip()
    base = f"{gancho}\n\n{caption}".strip() if (caption and gancho.lower() not in caption.lower()) else (caption or gancho)
    if str(pieza.get("tipo") or "").strip().lower() == "historia":
        return base, []  # las historias no llevan hashtags visibles
    hashtags = obtener_mejores_hashtags_ig()
    if not hashtags:
        return base, []
    bloque = " ".join(f"#{h}" for h in hashtags)
    return f"{base}\n\n.\n.\n{bloque}".strip(), hashtags


def publicar_pieza_ig(
    content_id: int, *, cfg: dict[str, str] | None = None, dry_run: bool = False,
) -> dict[str, object]:
    """Publica una pieza `generado` en Instagram por la API oficial de Meta."""
    cfg = cargar_config_ig() if cfg is None else cfg
    pieza = database.get_content(content_id)
    if not pieza:
        return {"publicado": False, "error": f"No existe la pieza #{content_id}."}
    if pieza["estado"] == "publicado":
        return {"publicado": False, "error": f"La pieza #{content_id} ya fue publicada."}
    if pieza["estado"] == "descartado":
        return {"publicado": False, "error": f"La pieza #{content_id} está descartada."}
    if pieza["estado"] != "generado" or not (pieza.get("archivo") or "").strip():
        return {"publicado": False, "error": f"La pieza #{content_id} aún no está renderizada ('{pieza['estado']}')."}

    caption_final, hashtags_usados = armar_caption_ig(pieza)
    _, etiquetas_nota = content_manager.leer_reel(pieza.get("nota"))
    motivos = sales_agent.revisar_guarda_precios(
        pieza["gancho"], pieza.get("guion") or "", caption_final, *etiquetas_nota
    )
    if motivos:
        detalle = "; ".join(motivos[:5])
        if not dry_run:
            database.update_content(content_id, error_ig=f"BLOQUEADO por guarda: {detalle}")
        return {"publicado": False, "bloqueado_por_guarda": True, "error": detalle}

    lims = limites_diarios_ig(cfg)
    max_posts = int(lims["total"])
    publicados_hoy = database.ig_published_today()
    if publicados_hoy >= max_posts:
        return {
            "publicado": False,
            "error": f"Tope diario de publicaciones en Instagram alcanzado ({publicados_hoy}/{max_posts}).",
        }

    tipo_pieza = str(pieza.get("tipo") or "post").strip().lower()
    if bool(lims["usa_por_tipo"]):
        por_tipo_hoy = database.ig_published_today_by_tipo()
        tope_tipo = int((lims["por_tipo"] or {}).get(tipo_pieza, max_posts))
        if int(por_tipo_hoy.get(tipo_pieza, 0)) >= tope_tipo:
            return {
                "publicado": False,
                "error": (
                    f"Tope diario de '{tipo_pieza}' en Instagram alcanzado "
                    f"({por_tipo_hoy.get(tipo_pieza, 0)}/{tope_tipo})."
                ),
            }

    ruta_local = Path(str(pieza["archivo"]))
    user_id = (cfg.get("IG_USER_ID") or "").strip()
    token = (cfg.get("IG_ACCESS_TOKEN") or "").strip()
    base_graph = _url_base_graph(cfg)

    if dry_run:
        media_type_dry = {
            "video": "REELS", "historia": "STORIES", "carrusel": "CAROUSEL",
        }.get(tipo_pieza, "IMAGE")
        return {
            "publicado": False,
            "dry_run": True,
            "id": content_id,
            "tipo": tipo_pieza,
            "media_type": media_type_dry,
            "archivo": str(ruta_local),
            "credenciales_listas": bool(token),
            "graph_endpoint": f"{base_graph}/{user_id or '<AUTO_IG_USER_ID>'}/media",
            "caption_preview": "" if tipo_pieza == "historia" else caption_final[:160],
        }

    # Autocuración: pieza `generado` cuyo render ya no está en disco (p. ej. creada en la S5 y
    # nunca sincronizada). Se devuelve a `aprobado` para que el ciclo la vuelva a renderizar,
    # en vez de fallar en cada pasada con "No existe el archivo renderizado".
    if tipo_pieza != "carrusel" and not ruta_local.exists():
        database.update_content(
            content_id, estado="aprobado",
            error_ig=f"Render ausente ({ruta_local.name}); devuelta a 'aprobado' para regenerar.",
        )
        return {
            "publicado": False, "regenerar": True,
            "error": f"No existe el archivo renderizado: {ruta_local.name} (pieza devuelta a 'aprobado').",
        }

    if not token:
        return {
            "publicado": False,
            "error": "Falta IG_ACCESS_TOKEN (pégalo en el panel 8787 o en .env) para publicar en Instagram.",
        }

    try:
        try:
            renovar_token_ig_si_toca(cfg)
            cfg = cargar_config_ig() if cfg is None else cfg
        except ErrorIG:
            pass
        if not user_id:
            desc = descubrir_cuenta_ig(token, cfg)
            user_id = desc["user_id"]
        if tipo_pieza == "carrusel":
            laminas = content_manager.archivos_carrusel(ruta_local)
            if len(laminas) < 2:
                raise ErrorIG("El carrusel necesita al menos 2 láminas renderizadas.")
            hijos: list[str] = []
            for lamina in laminas[:10]:  # Meta admite máximo 10 elementos por carrusel
                url_lamina = obtener_url_publica_https(preparar_archivo_para_meta(lamina), cfg)
                hijo = _graph_post(
                    f"{base_graph}/{user_id}/media",
                    {"image_url": url_lamina, "is_carousel_item": "true"},
                    token,
                )
                hijo_id = str(hijo.get("id") or "").strip()
                if not hijo_id:
                    raise ErrorIG("Meta no devolvió `id` para una lámina del carrusel.")
                _esperar_contenedor_listo(base_graph, hijo_id, token)
                hijos.append(hijo_id)
            archivo_meta = ruta_local
            url_publica = ""
        else:
            archivo_meta = preparar_archivo_para_meta(ruta_local)
            url_publica = obtener_url_publica_https(archivo_meta, cfg)

        if tipo_pieza == "carrusel":
            params_contenedor = {
                "media_type": "CAROUSEL",
                "children": ",".join(hijos),
                "caption": caption_final,
            }
        elif tipo_pieza == "video":
            params_contenedor = {
                "media_type": "REELS",
                "video_url": url_publica,
                "caption": caption_final,
                "share_to_feed": "true",
            }
            # Portada dedicada 9:16 desde Frame 0 (preferida sobre thumb_offset si existe al lado del MP4).
            candidatos_cover = (
                ruta_local.with_name(f"{ruta_local.stem}_cover.jpg"),
                ruta_local.with_name("cover.jpg"),
            )
            cover_local = next((c for c in candidatos_cover if c.is_file()), None)
            if cover_local is not None:
                params_contenedor["cover_url"] = obtener_url_publica_https(
                    preparar_archivo_para_meta(cover_local), cfg
                )
            else:
                params_contenedor["thumb_offset"] = "1200"
        elif tipo_pieza == "historia":
            # Meta Graph API oficial: STORIES no admite `caption` ni `share_to_feed`.
            if archivo_meta.suffix.lower() == ".mp4":
                params_contenedor = {
                    "media_type": "STORIES",
                    "video_url": url_publica,
                }
            else:
                params_contenedor = {
                    "media_type": "STORIES",
                    "image_url": url_publica,
                }
        else:
            params_contenedor = {
                "image_url": url_publica,
                "caption": caption_final,
            }

        creado = _graph_post(f"{base_graph}/{user_id}/media", params_contenedor, token)
        creation_id = str(creado.get("id") or "").strip()
        if not creation_id:
            raise ErrorIG("Meta no devolvió `creation_id` al crear el contenedor.")

        _esperar_contenedor_listo(base_graph, creation_id, token)

        publicado = _graph_post(
            f"{base_graph}/{user_id}/media_publish",
            {"creation_id": creation_id},
            token,
        )
        ig_media_id = str(publicado.get("id") or "").strip()
        if not ig_media_id:
            raise ErrorIG("Meta no devolvió `id` al confirmar `media_publish`.")
    except ErrorIG as exc:
        # Rollback limpio: se queda en `generado`, guarda el error y NO toca RESULTADOS_MERCADO.md.
        database.update_content(content_id, error_ig=str(exc))
        database.log_agent_action(
            lead_id=None, turno=0, modelo="meta-graph-api",
            herramienta="ig_publish_error",
            argumentos=json.dumps({"content_id": content_id}, ensure_ascii=False),
            resultado=str(exc)[:400], costo_usd=0.0,
        )
        return {"publicado": False, "error": str(exc)}

    database.update_content(
        content_id, estado="publicado", ig_media_id=ig_media_id, error_ig="",
        hashtags_ig=",".join(hashtags_usados),
    )
    database.log_agent_action(
        lead_id=None, turno=0, modelo="meta-graph-api",
        herramienta="ig_publish",
        argumentos=json.dumps({"content_id": content_id, "tipo": tipo_pieza}, ensure_ascii=False),
        resultado=f"publicado ig_media_id={ig_media_id}", costo_usd=0.0,
    )
    return {"publicado": True, "id": content_id, "tipo": tipo_pieza, "ig_media_id": ig_media_id}


def _reels_publicados(limite: int = 3) -> list[dict]:
    """Los últimos reels que ya salieron, con su plan leído de la nota."""
    if not database.DB_PATH.exists():
        return []
    salida = []
    for fila in database.list_content(estado="publicado", limit=25):
        if str(fila.get("tipo")) != "video":
            continue
        plan = (content_manager.leer_socio(fila.get("nota")) or {}).get("plan") or {}
        salida.append({"id": fila.get("id"), "plan": plan,
                       "nicho": str(fila.get("nicho") or "").strip().lower(),
                       "gancho": str(fila.get("gancho") or "")})
        if len(salida) >= limite:
            break
    return salida


def _por_que_se_parece(pieza: dict, publicados: list[dict]) -> str:
    """'' si este reel puede salir; si no, a cuál se parece y en qué.

    LA ÚLTIMA RED, y existe por una pregunta de Raymond que no tenía buena respuesta: *"¿qué
    tal suba 2-3 reels exactamente iguales si estoy ocupado y no puedo auditar en 3-4 días?"*.

    Todas las defensas anteriores —el plan de seis ejes, las cuotas, el nicho, el banco de
    ángulos, la guarda de ganchos— corren cuando la pieza se ESCRIBE. Si alguna falla o se
    salta (una pieza vieja que estaba en cola, un guion metido a mano, un arreglo a medias),
    nadie vuelve a mirar antes de que Instagram lo reciba. Esto mira justo ahí, en la puerta,
    que es el único sitio donde da igual cómo llegó la pieza hasta aquí.

    No borra nada: la pieza se queda en la cola esperando y suena el celular.
    """
    if str(pieza.get("tipo")) != "video" or not publicados:
        return ""
    plan = (content_manager.leer_socio(pieza.get("nota")) or {}).get("plan") or {}
    nicho = str(pieza.get("nicho") or "").strip().lower()
    gancho = str(pieza.get("gancho") or "")
    for previo in publicados:
        if plan and previo["plan"]:
            iguales = [c for c in reel_plan.CAMPOS
                       if str(plan.get(c, "")) == str(previo["plan"].get(c, ""))]
            if len(iguales) > reel_plan.MAX_COINCIDENCIAS:
                return (f"coincide en {len(iguales)} de {len(reel_plan.CAMPOS)} campos del plan "
                        f"con el reel #{previo['id']} ({', '.join(iguales)})")
        if nicho and nicho == previo["nicho"]:
            return f"mismo nicho '{nicho}' que el reel #{previo['id']}, que es el anterior publicado"
        motivo = reel_plan.parecido_a_alguno(gancho, [previo["gancho"]])
        if motivo:
            return f"el gancho {motivo}"
    return ""


def _intentar_pieza_de_emergencia(cfg: dict[str, str]) -> dict:
    """Escribe y renderiza una pieza nueva cuando el portero dejó la cola vacía.

    Es el "o que genere otro" de la regla. Respeta todas las guardas del cerebro —incluido el
    presupuesto—, así que si no hay saldo simplemente devuelve el motivo y el ciclo se queda
    sin publicar ese turno, que es el último recurso y no el primero.
    """
    try:
        import content_brain  # noqa: PLC0415 — import perezoso: solo en el caso raro
        cerebro = content_brain.CerebroContenido(cfg)
        res = cerebro.crear_pieza_del_dia(tipo_forzado="video", renderizar=True)
        return {"creada": bool(res.get("creada")), "motivo": str(res.get("motivo") or "")}
    except Exception as exc:  # noqa: BLE001 — nunca puede tumbar el ciclo de publicación
        return {"creada": False, "motivo": str(exc)[:160]}


def _avisar_reel_frenado(pieza: dict, motivo: str) -> None:
    """Suena el celular: es el caso en el que Raymond NO está mirando el perfil."""
    try:
        autopilot_dispatcher.notify_mac_desktop(
            "Lui frenó un reel por repetido",
            f"#{pieza.get('id')}: {motivo[:150]}. Queda en REVISION: decides tú si va o se borra.",
        )
    except Exception:  # noqa: BLE001 — un aviso que falla no puede tumbar la publicación
        pass


def _elegir_pieza_para_publicar(listas: list[dict], cfg: dict[str, str]) -> dict | None:
    """Elige la pieza más antigua cuyo formato aún tenga cupo hoy, alternando respecto a la última."""
    if not listas:
        return None
    lims = limites_diarios_ig(cfg)
    usa_por_tipo = bool(lims["usa_por_tipo"])
    por_tipo_hoy = database.ig_published_today_by_tipo() if database.DB_PATH.exists() else {}
    topes_tipo = dict(lims["por_tipo"] or {})

    # Orden FIFO real (más antigua primero)
    candidatas_fifo = list(reversed(listas))
    elegibles = []
    for p in candidatas_fifo:
        t = str(p.get("tipo") or "post").strip().lower()
        if usa_por_tipo and int(por_tipo_hoy.get(t, 0)) >= int(topes_tipo.get(t, 0)):
            continue
        elegibles.append(p)

    if not elegibles:
        return None

    publicadas_recientes = database.list_content(estado="publicado", limit=1) if database.DB_PATH.exists() else []
    ultimo_tipo = str(publicadas_recientes[0].get("tipo") or "") if publicadas_recientes else ""
    if ultimo_tipo:
        for p in elegibles:
            if str(p.get("tipo") or "") != ultimo_tipo:
                return p
    return elegibles[0]


def vigilar_cola_estancada(
    umbral_horas: float = HORAS_COLA_ESTANCADA,
    *,
    ahora: datetime | None = None,
    latido_id: str = "",
) -> list[dict[str, object]]:
    """Registra como anomalía en `el_socio_eventos.log` toda pieza con >48h en `'generado'`.

    Solo avisa: nunca borra ni cambia el estado de ninguna pieza en `content_queue`.
    """
    if not database.DB_PATH.exists():
        return []
    ref = datetime.now() if ahora is None else ahora
    log = log_socio.obtener_logger("ig_publisher", latido_id=latido_id)
    estancadas: list[dict[str, object]] = []
    for pieza in database.list_content(estado="generado", limit=200):
        marca = str(pieza.get("updated_at") or pieza.get("created_at") or "").strip()
        if not marca:
            continue
        try:
            desde = datetime.fromisoformat(marca)
        except ValueError:
            continue
        horas = (ref - desde).total_seconds() / 3600.0
        if horas <= umbral_horas:
            continue
        item: dict[str, object] = {
            "id": int(pieza["id"]),
            "tipo": str(pieza.get("tipo") or ""),
            "horas_en_generado": round(horas, 1),
            "desde": marca,
        }
        estancadas.append(item)
        log.warning(
            "ANOMALIA cola_estancada: pieza id=%s tipo=%s lleva %.1fh en 'generado' (>%.0fh) sin publicarse",
            item["id"], item["tipo"], horas, umbral_horas,
        )
    return estancadas


def ciclo_publicacion_autonoma(*, cfg: dict[str, str] | None = None, dry_run: bool = False) -> dict:
    """Publica respetando el tope diario total/por tipo, pausa orgánica e interruptor."""
    cfg = cargar_config_ig() if cfg is None else cfg
    if dry_run and not database.DB_PATH.exists():
        return {"ejecutado": False, "dry_run": True, "razon": "dry_run_sin_bd"}

    est = estado_ig(cfg)
    if not est["auto_publish"]:
        return {"ejecutado": False, "dry_run": dry_run, "razon": "modo_preview_esperando_aprobacion", "estado": est}
    # Encender la publicación hoy para que empiece MAÑANA: sin esto, dejar la tanda lista una
    # noche hacía que saliera esa misma noche. La fecha se deja de mirar sola cuando pasa.
    desde = publicar_desde()
    if desde:
        return {"ejecutado": False, "dry_run": dry_run,
                "razon": f"publicacion_programada_para_{desde}", "estado": est}
    if not est["credenciales_listas"] and not dry_run:
        return {"ejecutado": False, "dry_run": dry_run, "razon": "sin_credenciales_ig", "estado": est}
    if int(est["publicados_hoy"]) >= int(est["max_daily_posts"]):
        return {"ejecutado": False, "dry_run": dry_run, "razon": "tope_diario_ig_alcanzado", "estado": est}

    if not dry_run and est["credenciales_listas"]:
        try:
            obtener_mejores_horas_ig(cfg)
        except Exception:
            pass  # el aprendizaje de horario nunca debe bloquear la publicación

    # LAS FRANJAS FIJAS MANDAN. Si estamos dentro de una, no se le pregunta a Meta: un horario
    # que el dueño eligió no se negocia con un promedio de seguidores conectados.
    franja = _franja_de_reel()
    if franja is None:
        # La antesala es regla de HORARIO, así que se decide aquí y no después de la pausa:
        # puesta más abajo, la pausa la tapaba y el motivo que salía era el equivocado.
        antesala = _en_antesala_de_franja()
        if antesala is not None:
            return {
                "ejecutado": False,
                "dry_run": dry_run,
                "razon": f"antesala_del_reel_de_las_{antesala}",
                "franjas": list(FRANJAS_REEL),
                "estado": est,
            }
        es_buen_momento, razon_horario = _mejor_momento_para_publicar(cfg)
        if not es_buen_momento:
            return {"ejecutado": False, "dry_run": dry_run, "razon": razon_horario, "estado": est}

    # Pausa orgánica entre publicaciones del mismo día para no saturar en un solo minuto.
    #
    # PERO la franja de reel le gana. Arriba dice "las franjas fijas MANDAN" y aquí se las
    # pisaba: el 2026-12-01 una historia salió 12:40 y con 75 min de pausa el reel de la 1pm
    # se iba a las 13:55 — la franja que eligió el dueño, perdida por una pieza menor. La
    # pausa existe para no saturar, no para desplazar el ancla del día. Solo cede si ese reel
    # todavía no salió: ya publicado uno en la franja, la pausa vuelve a mandar.
    lims = limites_diarios_ig(cfg)
    min_pausa = int(lims["min_interval_min"])
    franja_manda = franja is not None and not _reel_ya_salio_en_franja(franja)
    if franja_manda:
        min_pausa = 0
    if min_pausa > 0 and int(est["publicados_hoy"]) > 0 and database.DB_PATH.exists():
        ultima_dt = database.last_ig_published_datetime()
        if ultima_dt and (datetime.now() - ultima_dt) < timedelta(minutes=min_pausa):
            return {
                "ejecutado": False,
                "dry_run": dry_run,
                "razon": "pausa_organica_entre_publicaciones",
                "estado": est,
            }

    # Primero genera cualquier pieza aprobada que aún no tenga archivo renderizado.
    if not dry_run:
        aprobadas = list(reversed(database.list_content(estado="aprobado", limit=8)))
        videos_hechos = 0
        for p in aprobadas:
            es_video = p.get("tipo") == "video"
            if es_video and videos_hechos >= 1:
                continue
            content_manager.generar(int(p["id"]))
            if es_video:
                videos_hechos += 1

    listas = database.list_content(estado="generado", limit=25)
    if not listas:
        return {"ejecutado": False, "dry_run": dry_run, "razon": "sin_piezas_generadas", "estado": est}

    # El filtro de franja se aplica a la LISTA DE CANDIDATAS y no a la pieza ya elegida: si el
    # reel no puede salir ahora pero hay una historia lista, la historia sale. Al revés —elegir
    # primero y bloquear después— un reel fuera de hora dejaría el día sin publicar nada aunque
    # hubiera otra cosa que sí podía salir.
    #
    # Y las franjas son SOLO para el reel. Una historia dura 24 h, no compite por el sitio del
    # feed ni por la misma atención, así que se queda como estaba: puede salir cuando toque.
    if franja is None or _reel_ya_salio_en_franja(franja):
        sin_reels = [p for p in listas if str(p.get("tipo") or "").strip().lower() != "video"]
        if not sin_reels:
            proxima = next((h for h in sorted(FRANJAS_REEL) if h > datetime.now().hour), FRANJAS_REEL[0])
            return {
                "ejecutado": False,
                "dry_run": dry_run,
                "razon": (f"reel_ya_publicado_en_la_franja_de_las_{franja}"
                          if franja is not None else f"esperando_franja_de_reel_{proxima}"),
                "franjas": list(FRANJAS_REEL),
                "estado": est,
            }
        listas = sin_reels

    # EL PORTERO DE LA PUERTA, y la regla de Raymond que manda sobre él:
    #
    #   "que sí publique, pero los que ya están en cola y que pasen el portero, o que genere
    #    otro, y que el copiado quede pendiente de revisión... porque en una cuenta con gran
    #    flujo un día sin publicar es más peligroso que 20 días sin publicar en una chica."
    #
    # Así que esto NO es un freno de publicación: es un desvío. El reel parecido se aparta a
    # `revision` —ni se publica ni se borra, decide Raymond— y el ciclo sigue con la siguiente
    # pieza de la cola que sí pase. Quedarse sin publicar es el último recurso, no el primero.
    publicados = _reels_publicados()
    frenados: list[dict] = []
    for pieza in list(listas):
        motivo = _por_que_se_parece(pieza, publicados)
        if not motivo:
            continue
        frenados.append({"id": pieza.get("id"), "motivo": motivo})
        listas = [x for x in listas if x is not pieza]
        if not dry_run:
            # A `revision`: fuera del ciclo (o se reintentaría cada quince minutos y llenaría
            # el celular de avisos) pero sin tirarla, que la pieza está buena y pagada.
            try:
                database.update_content(
                    int(pieza["id"]), estado="revision",
                    nota=f"{pieza.get('nota') or ''}\n[frenado] {motivo}".strip())
            except Exception:  # noqa: BLE001 — si no se puede aparcar, al menos no se publica
                pass
            _avisar_reel_frenado(pieza, motivo)

    if not listas:
        # Nada que publicar después del desvío. ANTES de rendirse se intenta escribir una
        # pieza nueva: un día sin publicar es justo lo que esta regla no quiere pagar. Si no
        # hay saldo o el cerebro no puede, ahí sí se avisa y se espera.
        nueva = _intentar_pieza_de_emergencia(cfg) if not dry_run else {}
        if nueva.get("creada"):
            listas = database.list_content(estado="generado", limit=25)
            listas = [p for p in listas if not _por_que_se_parece(p, publicados)]
        if not listas:
            return {"ejecutado": False, "dry_run": dry_run,
                    "razon": "reels_frenados_y_sin_repuesto",
                    "frenados": frenados, "repuesto": nueva, "estado": est}

    elegida = _elegir_pieza_para_publicar(listas, cfg)
    if not elegida:
        return {"ejecutado": False, "dry_run": dry_run, "razon": "tope_por_tipo_ig_alcanzado",
                "frenados": frenados, "estado": est}

    res = publicar_pieza_ig(int(elegida["id"]), cfg=cfg, dry_run=dry_run)
    if not dry_run:
        if res.get("publicado"):
            database.update_settings({"ig_fallo_desde": "", "ig_fallo_ultimo_aviso": ""})
        elif res.get("error") and not res.get("bloqueado_por_guarda"):
            _avisar_si_fallo_persistente(str(res["error"]))
    return {"ejecutado": True, "dry_run": dry_run, "pieza_id": int(elegida["id"]), "resultado": res}


def _avisar_si_fallo_persistente(error_txt: str) -> None:
    """Si Instagram lleva >1h fallando seguido, un solo aviso en el Mac cada 3h (no spamea)."""
    database.init_db()
    ajustes = database.get_settings()
    ahora = datetime.now()
    desde_txt = (ajustes.get("ig_fallo_desde") or "").strip()
    if not desde_txt:
        database.update_settings({"ig_fallo_desde": ahora.strftime("%Y-%m-%d %H:%M:%S")})
        return
    try:
        desde = datetime.strptime(desde_txt, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        database.update_settings({"ig_fallo_desde": ahora.strftime("%Y-%m-%d %H:%M:%S")})
        return
    if (ahora - desde) < timedelta(hours=1):
        return
    ultimo_aviso_txt = (ajustes.get("ig_fallo_ultimo_aviso") or "").strip()
    if ultimo_aviso_txt:
        try:
            if (ahora - datetime.strptime(ultimo_aviso_txt, "%Y-%m-%d %H:%M:%S")) < timedelta(hours=3):
                return
        except ValueError:
            pass
    if autopilot_dispatcher.notify_mac_desktop(
        "Instagram no está publicando",
        f"Lleva más de 1h fallando: {error_txt[:140]}",
    ):
        database.update_settings({"ig_fallo_ultimo_aviso": ahora.strftime("%Y-%m-%d %H:%M:%S")})


def sincronizar_resultados_ig(
    *, dias_silencio: int = 7, cfg: dict[str, str] | None = None,
    ruta_resultados: Path | None = None, dry_run: bool = False,
) -> dict[str, object]:
    """Consulta `comments_count` real en Meta Graph API para piezas publicadas y registra
    resultados honestos en `RESULTADOS_MERCADO.md` (con plazo cumplido, cero inventos).
    """
    cfg = cargar_config_ig() if cfg is None else cfg
    ruta = autopilot_dispatcher.RESULTADOS_FILE if ruta_resultados is None else ruta_resultados
    if not database.DB_PATH.exists():
        return {"registradas": 0, "razon": "sin_bd"}

    token = (cfg.get("IG_ACCESS_TOKEN") or "").strip()
    if not token:
        return {"registradas": 0, "razon": "sin_token_ig"}

    base_graph = _url_base_graph(cfg)
    texto_actual = ruta.read_text(encoding="utf-8") if ruta.exists() else ""
    ya_registradas = set(re.findall(r"\[(ig #[0-9]+)\]", texto_actual))

    corte = datetime.now() - timedelta(days=max(1, dias_silencio))
    publicadas = database.list_content(estado="publicado", limit=50)
    registradas = 0
    for p in publicadas:
        # Las historias caducan en 24h y no tienen hilo público de comentarios en Graph API.
        if str(p.get("tipo") or "").strip().lower() == "historia":
            continue
        marca = f"ig #{p['id']}"
        if marca in ya_registradas or not (p.get("ig_media_id") or "").strip():
            continue
        pub_at = str(p.get("published_at") or "")
        try:
            dt_pub = datetime.strptime(pub_at, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        try:
            datos = _graph_get(
                f"{base_graph}/{p['ig_media_id']}",
                {"fields": "comments_count,like_count"},
                token,
            )
        except ErrorIG:
            continue

        comentarios = int(datos.get("comments_count") or 0)
        likes = int(datos.get("like_count") or 0)
        if not dry_run:
            database.actualizar_engagement_ig(p["id"], likes=likes, comentarios=comentarios)

        hashtags_pieza = [h for h in (p.get("hashtags_ig") or "").split(",") if h]
        if hashtags_pieza:
            contados_crudo = (database.get_settings().get("ig_hashtags_ya_contados") or "").strip()
            try:
                contados = set(json.loads(contados_crudo)) if contados_crudo else set()
            except (ValueError, TypeError):
                contados = set()
            if marca not in contados:
                registrar_rendimiento_hashtags(hashtags_pieza, likes=likes, comentarios=comentarios)
                contados.add(marca)
                database.update_settings({"ig_hashtags_ya_contados": json.dumps(sorted(contados))})

        if comentarios > 0:
            res = autopilot_dispatcher.registrar_resultado_mercado(
                p.get("nicho") or "(general)", p["gancho"], "instagram",
                comentarios, "respondió",
                f"[{marca}] {comentarios} comentario(s) reales y {likes} like(s) en IG.",
                ruta=ruta, dry_run=dry_run,
            )
            if res.get("escrito") or res.get("dry_run"):
                registradas += 1
                ya_registradas.add(marca)
        elif dt_pub <= corte:
            res = autopilot_dispatcher.registrar_resultado_mercado(
                p.get("nicho") or "(general)", p["gancho"], "instagram",
                1, "silencio",
                f"[{marca}] Sin comentarios tras {dias_silencio} días ({likes} like(s)).",
                ruta=ruta, dry_run=dry_run,
            )
            if res.get("escrito") or res.get("dry_run"):
                registradas += 1
                ya_registradas.add(marca)
    return {"registradas": registradas, "dry_run": dry_run}


def archivar_piezas_atascadas(ids: list[int], *, dry_run: bool = False) -> dict[str, object]:
    """Archiva (`estado='descartado'`) piezas viejas o atascadas por ID sin tocar el resto de `content_queue`."""
    ids_limpios = sorted({int(x) for x in ids if int(x) > 0})
    if not ids_limpios:
        return {"ok": False, "archivadas": [], "motivo": "sin_ids_validos", "dry_run": dry_run}
    if not dry_run:
        database.init_db()
    archivadas: list[dict[str, object]] = []
    no_encontradas: list[int] = []
    for cid in ids_limpios:
        fila = database.get_content(cid) if database.DB_PATH.exists() else None
        if not fila:
            no_encontradas.append(cid)
            continue
        estado_prev = str(fila.get("estado") or "")
        if not dry_run:
            nota_prev = str(fila.get("nota") or "").strip()
            nota_nueva = f"{nota_prev}\n[archivada_manual] limpiada de cola atascada".strip()
            database.update_content(cid, estado="descartado", nota=nota_nueva)
        archivadas.append({"id": cid, "estado_anterior": estado_prev, "estado_nuevo": "descartado"})
    return {
        "ok": True,
        "dry_run": dry_run,
        "archivadas": archivadas,
        "no_encontradas": no_encontradas,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publicador oficial Instagram Graph API de El Socio.")
    parser.add_argument("--status", action="store_true", help="Muestra estado seguro sin secretos.")
    parser.add_argument("--publicar-id", type=int, default=0, help="Publica una pieza generada por ID.")
    parser.add_argument("--ciclo", action="store_true", help="Corre ciclo autónomo de publicación.")
    parser.add_argument("--modo", choices=["", "autonomo", "preview"], default="",
                        help="Cambia el interruptor global de publicación.")
    parser.add_argument("--archivar-atascadas", default="",
                        help="IDs separados por coma para archivar como 'descartado' (ej. 38,40,47).")
    parser.add_argument("--dry-run", action="store_true", help="Valida sin llamar a Meta ni tocar BD.")
    args = parser.parse_args(argv)

    if args.archivar_atascadas:
        ids_req = [int(x.strip()) for x in args.archivar_atascadas.split(",") if x.strip().isdigit()]
        res = archivar_piezas_atascadas(ids_req, dry_run=args.dry_run)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    if args.modo:
        if args.dry_run:
            print(json.dumps({"dry_run": True, "modo": args.modo}, ensure_ascii=False, indent=2))
            return 0
        activo = cambiar_modo_autonomo(args.modo == "autonomo")
        print(json.dumps({"auto_publish": activo}, ensure_ascii=False, indent=2))
        return 0

    if args.status:
        print(json.dumps(estado_ig(), ensure_ascii=False, indent=2))
        return 0

    if not args.dry_run:
        database.init_db()

    if args.publicar_id > 0:
        res = publicar_pieza_ig(args.publicar_id, dry_run=args.dry_run)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if (res.get("publicado") or res.get("dry_run")) else 1

    res = ciclo_publicacion_autonoma(dry_run=args.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
