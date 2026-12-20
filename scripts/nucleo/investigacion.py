"""Investigación externa (Fase 2): busca, descarga y mide datos reales de nichos/marcas
en la web pública. Todo lo que se marca `verificado=True` viene de código determinista
(regex sobre meta tags, cuantización de color, conteo), nunca de un LLM — el único camino
para que el LLM añada algo es `anotar_inferencia()`, que fuerza `verificado=False`.

No duplica la lógica de red de `prospect_hunter.py`: reusa sus primitivas privadas
(`_fetch_url`, `LINK_RE`, `_decode_bing_u`, `_domain_of`).
"""

from __future__ import annotations

import html
import json
import os
import random
import re
import sys
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_PROJECT_ROOT = _SCRIPTS_DIR.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

# TODO: promover a API pública de prospect_hunter (hoy son privadas de ese módulo;
# aceptable importarlas así por ahora para no duplicar la lógica de red).
from scripts.prospect_hunter import (  # noqa: E402
    LINK_RE,
    _decode_bing_u,
    _domain_of,
    _fetch_url,
)


@dataclass(frozen=True)
class Hallazgo:
    campo: str
    valor: object
    fuente: str
    verificado: bool
    metodo: str
    detalle: dict = field(default_factory=dict)
    capturado_en: str = ""

    def to_dict(self) -> dict:
        return {
            "campo": self.campo,
            "valor": self.valor,
            "fuente": self.fuente,
            "verificado": self.verificado,
            "metodo": self.metodo,
            "detalle": self.detalle,
            "capturado_en": self.capturado_en or datetime.now(timezone.utc).isoformat(),
        }


METODOS_VERIFICADOS = frozenset({
    "regex_meta_theme_color", "regex_og_tag", "pil_mediancut",
    "conteo_urls", "oembed_json", "regex_viewcount_html",
})


def validar_informe(informe: dict) -> tuple:
    """Recorre informe['hallazgos'] (lista de dicts con las mismas claves de Hallazgo).
    Si algún hallazgo tiene verificado=True pero metodo no está en METODOS_VERIFICADOS,
    o fuente no empieza por 'http', devuelve (False, "<motivo específico>"). Si todo
    pasa, (True, "")."""
    hallazgos = informe.get("hallazgos", [])
    for i, h in enumerate(hallazgos):
        if not h.get("verificado"):
            continue
        metodo = h.get("metodo", "")
        fuente = h.get("fuente", "") or ""
        if metodo not in METODOS_VERIFICADOS:
            return False, (
                f"hallazgo #{i} (campo='{h.get('campo')}') dice verificado=True pero "
                f"metodo='{metodo}' no está en METODOS_VERIFICADOS"
            )
        if not fuente.startswith("http"):
            return False, (
                f"hallazgo #{i} (campo='{h.get('campo')}') dice verificado=True pero "
                f"fuente='{fuente}' no empieza por 'http'"
            )
    return True, ""


def _extraer_urls_completas(raw_targets: list, *, dominios_permitidos: tuple) -> list:
    out = []
    vistos = set()
    for target in raw_targets:
        if not target.startswith(("http://", "https://")):
            continue
        dom = _domain_of(target)
        if not dom or "." not in dom:
            continue
        if dominios_permitidos and dom not in dominios_permitidos:
            continue
        if target in vistos:
            continue
        vistos.add(target)
        out.append(target)
    return out


def buscar_urls(query: str, *, max_resultados: int = 10, dominios_permitidos: tuple = ()) -> list:
    """Busca `query` en DuckDuckGo HTML, con fallback a Bing si falla. A diferencia de
    `prospect_hunter.search_duckduckgo_urls`, devuelve URLs COMPLETAS (no solo la raíz
    del dominio) y permite varios resultados del mismo dominio. Si `dominios_permitidos`
    no está vacío, filtra solo URLs cuyo dominio esté en esa tupla. Entre peticiones de
    red duerme `1.2 + random.random()` segundos."""
    resultados: list[dict] = []
    vistas: set[str] = set()

    def _agregar(urls_titulos: list) -> None:
        for url, titulo in urls_titulos:
            if url in vistas:
                continue
            vistas.add(url)
            resultados.append({"url": url, "titulo": titulo})

    # 1) DuckDuckGo HTML (POST).
    try:
        form_data = urllib.parse.urlencode({"q": query, "kl": "es-es"}).encode("utf-8")
        status, body = _fetch_url(
            "https://html.duckduckgo.com/html/",
            timeout=9,
            max_bytes=350_000,
            data=form_data,
            extra_headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": "https://html.duckduckgo.com",
                "Referer": "https://html.duckduckgo.com/",
            },
        )
        if status == 200 and body:
            raw_targets = []
            for href in LINK_RE.findall(body):
                target = html.unescape(href)
                if "uddg=" in target:
                    qs = urllib.parse.parse_qs(urllib.parse.urlparse(target).query)
                    if qs.get("uddg"):
                        target = urllib.parse.unquote(qs["uddg"][0])
                raw_targets.append(target)
            completas = _extraer_urls_completas(
                raw_targets, dominios_permitidos=dominios_permitidos
            )
            # Sin título fiable en este parseo simple: se usa el dominio como título
            # provisional (mejor que nada, y no bloquea el flujo).
            _agregar([(u, _domain_of(u)) for u in completas])
    except Exception:
        pass

    if len(resultados) >= max_resultados:
        return resultados[:max_resultados]

    time.sleep(1.2 + random.random())

    # 2) Respaldo: Bing HTML.
    try:
        bq = urllib.parse.urlencode({"q": query, "setlang": "es"})
        status, body = _fetch_url(f"https://www.bing.com/search?{bq}", timeout=9, max_bytes=420_000)
        if status == 200 and body:
            raw_targets = []
            for href in LINK_RE.findall(body):
                target = html.unescape(href)
                if "bing.com/ck/a" in target:
                    qs = urllib.parse.parse_qs(urllib.parse.urlparse(target).query)
                    if qs.get("u"):
                        decoded = _decode_bing_u(qs["u"][0])
                        if decoded:
                            target = decoded
                raw_targets.append(target)
            completas = _extraer_urls_completas(
                raw_targets, dominios_permitidos=dominios_permitidos
            )
            _agregar([(u, _domain_of(u)) for u in completas])
    except Exception:
        pass

    return resultados[:max_resultados]


_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", flags=re.IGNORECASE | re.DOTALL)
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", flags=re.IGNORECASE | re.DOTALL)
_META_RE = re.compile(
    r'<meta\s+[^>]*?(?:name|property)=["\']([^"\']+)["\'][^>]*?content=["\']([^"\']*)["\'][^>]*>',
    flags=re.IGNORECASE,
)
_META_REV_RE = re.compile(
    r'<meta\s+[^>]*?content=["\']([^"\']*)["\'][^>]*?(?:name|property)=["\']([^"\']+)["\'][^>]*>',
    flags=re.IGNORECASE,
)
_LINK_ICON_RE = re.compile(
    r'<link\s+[^>]*?rel=["\'](?:shortcut )?icon["\'][^>]*?href=["\']([^"\']+)["\']',
    flags=re.IGNORECASE,
)


def descargar_pagina(url: str, *, max_bytes: int = 400_000) -> dict:
    """Descarga `url` con `_fetch_url`. 'texto' (HTML limpio, sin script/style/tags,
    entidades resueltas, <= 8000 chars) es lo único que debe envolverse con
    `sanitizar.envolver_externo()` antes de pasarlo a un LLM en cualquier otro lado del
    código — NUNCA 'html' crudo, aunque viaje en el dict devuelto (se deja para que
    `meta_de_marca()` lo procese con regex determinista, no para mandarlo a un LLM)."""
    try:
        status, cuerpo = _fetch_url(url, timeout=9, max_bytes=max_bytes)
    except Exception as exc:
        return {
            "url": url, "status": 0, "html": "", "texto": "", "titulo": "",
            "meta": {}, "error": str(exc),
        }

    meta: dict[str, str] = {}
    for patron in (_META_RE, _META_REV_RE):
        for nombre, contenido in patron.findall(cuerpo or ""):
            meta.setdefault(nombre.strip().lower(), html.unescape(contenido.strip()))

    icono_match = _LINK_ICON_RE.search(cuerpo or "")
    if icono_match:
        meta.setdefault("icon", html.unescape(icono_match.group(1).strip()))

    titulo_match = _TITLE_RE.search(cuerpo or "")
    titulo = html.unescape(re.sub(r"\s+", " ", titulo_match.group(1)).strip()) if titulo_match else ""

    sin_script = _SCRIPT_STYLE_RE.sub(" ", cuerpo or "")
    sin_tags = _TAG_RE.sub(" ", sin_script)
    texto = html.unescape(re.sub(r"\s+", " ", sin_tags)).strip()[:8000]

    return {
        "url": url,
        "status": status,
        "html": cuerpo or "",
        "texto": texto,
        "titulo": titulo,
        "meta": meta,
    }


_MAGIC_BYTES = {
    "png": (b"\x89PNG",),
    "jpeg": (b"\xff\xd8\xff",),
    "gif": (b"GIF8",),
    # WEBP: RIFF....WEBP — se valida por separado abajo.
}


def _tipo_imagen_real(datos: bytes) -> str:
    if datos.startswith(b"\x89PNG"):
        return "png"
    if datos.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if datos.startswith(b"GIF8"):
        return "gif"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "webp"
    return ""


def descargar_imagen(url: str, destino, *, max_bytes: int = 2_000_000):
    """Descarga `url` como binario real (NO usa `_fetch_url`, que decodifica a texto
    con errors="replace" y corrompería los bytes de una imagen). Antes de escribir a
    disco valida magic bytes reales (PNG/JPEG/WEBP/GIF) — NO confía en Content-Type ni
    en la extensión de la URL. Si no coincide con ninguno, descarta y devuelve None. Si
    coincide, escribe a `destino` (Path) y devuelve `destino`."""
    datos = _descargar_binario(url, max_bytes=max_bytes)
    if datos is None:
        return None

    tipo = _tipo_imagen_real(datos)
    if not tipo:
        return None

    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(destino.suffix + ".tmp")
    tmp.write_bytes(datos)
    os.replace(tmp, destino)
    return destino


def _descargar_binario(url: str, *, max_bytes: int) -> bytes | None:
    """Descarga binaria real (sin pasar por la decodificación a texto de
    `_fetch_url`), para imágenes. Usa las mismas cabeceras/SSL que `prospect_hunter`
    importando urllib directamente — evita corromper bytes no-UTF8."""
    import urllib.request

    from scripts.prospect_hunter import USER_AGENT, _ssl_context  # noqa: E402

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=12, context=_ssl_context(verify=True)) as resp:
            return resp.read(max_bytes)
    except Exception:
        return None


def meta_de_marca(pagina: dict) -> list:
    """A partir del dict que devuelve `descargar_pagina()`, arma Hallazgo con
    verificado=True para theme-color, og:*, favicon."""
    hallazgos: list[Hallazgo] = []
    url = pagina.get("url", "")
    meta = pagina.get("meta", {})

    theme_color = meta.get("theme-color")
    if theme_color:
        hallazgos.append(Hallazgo(
            campo="theme_color", valor=theme_color, fuente=url,
            verificado=True, metodo="regex_meta_theme_color",
        ))

    for clave_og in ("og:image", "og:site_name", "og:description"):
        valor = meta.get(clave_og)
        if valor:
            hallazgos.append(Hallazgo(
                campo=clave_og.replace(":", "_"), valor=valor, fuente=url,
                verificado=True, metodo="regex_og_tag",
            ))

    favicon = meta.get("icon")
    if favicon:
        favicon_abs = urllib.parse.urljoin(url, favicon) if url else favicon
        hallazgos.append(Hallazgo(
            campo="favicon", valor=favicon_abs, fuente=url,
            verificado=True, metodo="regex_og_tag",
        ))

    titulo = pagina.get("titulo")
    if titulo:
        hallazgos.append(Hallazgo(
            campo="titulo_pagina", valor=titulo, fuente=url,
            verificado=True, metodo="regex_og_tag",
        ))

    return [h.to_dict() for h in hallazgos]


def paleta_de_imagen(ruta, *, n: int = 5) -> list:
    """Paleta de color dominante vía cuantización MEDIANCUT (PIL). Descarta colores con
    <2% de los píxeles; descarta casi-blanco (RGB todos >=246) y casi-negro (<=9) SOLO SI
    tras descartarlos siguen quedando >= n colores distintos (así una marca blanco y
    negro no pierde su paleta real). Ordena por frecuencia descendente."""
    from PIL import Image

    ruta_str = str(ruta)
    im = Image.open(ruta_str).convert("RGB")
    im.thumbnail((320, 320))
    q = im.quantize(colors=n * 3, method=Image.Quantize.MEDIANCUT)
    paleta_plana = q.getpalette()
    histograma = q.getdata()

    total = len(histograma)
    conteos: dict[int, int] = {}
    for idx in histograma:
        conteos[idx] = conteos.get(idx, 0) + 1

    candidatos = []
    for idx, cuenta in conteos.items():
        pct = cuenta / total if total else 0.0
        if pct < 0.02:
            continue
        r = paleta_plana[idx * 3]
        g = paleta_plana[idx * 3 + 1]
        b = paleta_plana[idx * 3 + 2]
        candidatos.append((idx, r, g, b, pct))

    candidatos.sort(key=lambda t: t[4], reverse=True)

    def _es_extremo(r: int, g: int, b: int) -> bool:
        return (r >= 246 and g >= 246 and b >= 246) or (r <= 9 and g <= 9 and b <= 9)

    sin_extremos = [c for c in candidatos if not _es_extremo(c[1], c[2], c[3])]
    usados = sin_extremos if len(sin_extremos) >= n else candidatos

    seleccion = usados[:n]
    fuente = str(ruta)
    hallazgos = []
    for _idx, r, g, b, pct in seleccion:
        hex_color = f"#{r:02X}{g:02X}{b:02X}"
        hallazgos.append(Hallazgo(
            campo="paleta", valor=hex_color, fuente=fuente,
            verificado=True, metodo="pil_mediancut", detalle={"pct": round(pct, 4)},
        ).to_dict())
    return hallazgos


def escribir_informe(informe: dict, ruta_base) -> tuple:
    """Valida con `validar_informe()` primero (lanza ValueError si no pasa). Escribe
    `ruta_base.json` y `ruta_base.md` (Verificado / Inferido). Escritura atómica
    (.tmp + os.replace). Crea el directorio padre si no existe. Devuelve
    (ruta_json, ruta_md)."""
    ok, motivo = validar_informe(informe)
    if not ok:
        raise ValueError(f"informe inválido, no se escribe: {motivo}")

    ruta_base = Path(ruta_base)
    ruta_base.parent.mkdir(parents=True, exist_ok=True)
    ruta_json = ruta_base.with_suffix(".json")
    ruta_md = ruta_base.with_suffix(".md")

    tmp_json = ruta_json.with_suffix(ruta_json.suffix + ".tmp")
    tmp_json.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_json, ruta_json)

    hallazgos = informe.get("hallazgos", [])
    verificados = [h for h in hallazgos if h.get("verificado")]
    inferidos = [h for h in hallazgos if not h.get("verificado")]

    lineas = [f"# Informe: {informe.get('objetivo_humano', informe.get('clave_objetivo', ''))}", ""]
    lineas.append("## Verificado (medido)")
    if verificados:
        for h in verificados:
            lineas.append(f"- **{h.get('campo')}**: {h.get('valor')} (fuente: {h.get('fuente')}, metodo: {h.get('metodo')})")
    else:
        lineas.append("- (sin hallazgos verificados)")
    lineas.append("")
    lineas.append("## Inferido (estimación, no es dato)")
    if inferidos:
        for h in inferidos:
            lineas.append(f"- **{h.get('campo')}**: {h.get('valor')} (fuente: {h.get('fuente')}, razon: {h.get('detalle', {}).get('razon', '')})")
    else:
        lineas.append("- (sin inferencias)")

    tmp_md = ruta_md.with_suffix(ruta_md.suffix + ".tmp")
    tmp_md.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    os.replace(tmp_md, ruta_md)

    return ruta_json, ruta_md


if __name__ == "__main__":
    import tempfile

    # --- paleta_de_imagen: PNG de prueba con 3 franjas (rojo, verde, azul) en
    # proporciones distintas (rojo 50%, verde 30%, azul 20%). ---
    from PIL import Image as _Image

    ancho, alto = 100, 100
    img = _Image.new("RGB", (ancho, alto))
    pix = img.load()
    for x in range(ancho):
        for y in range(alto):
            if x < 50:
                pix[x, y] = (255, 0, 0)
            elif x < 80:
                pix[x, y] = (0, 255, 0)
            else:
                pix[x, y] = (0, 0, 255)

    fd, ruta_png = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    img.save(ruta_png)
    try:
        hallazgos_paleta = paleta_de_imagen(ruta_png, n=3)
        assert len(hallazgos_paleta) >= 1
        valores = [h["valor"] for h in hallazgos_paleta]
        pcts = [h["detalle"]["pct"] for h in hallazgos_paleta]
        assert pcts == sorted(pcts, reverse=True), pcts
        assert "#FF0000" in valores or any(v.startswith("#F") for v in valores), valores
        print("(paleta) OK: colores detectados y ordenados por frecuencia descendente:", valores)
    finally:
        os.remove(ruta_png)

    # --- validar_informe ---
    informe_malo = {"hallazgos": [{
        "campo": "x", "valor": "y", "fuente": "https://ej.com",
        "verificado": True, "metodo": "inferencia_llm",
    }]}
    ok, motivo = validar_informe(informe_malo)
    assert ok is False
    print("(validar 1) OK: rechaza metodo='inferencia_llm' marcado verificado:", motivo[:50])

    informe_bueno = {"hallazgos": [{
        "campo": "paleta", "valor": "#FF0000", "fuente": "https://ej.com/img.png",
        "verificado": True, "metodo": "pil_mediancut",
    }]}
    ok, motivo = validar_informe(informe_bueno)
    assert ok is True, motivo
    print("(validar 2) OK: pasa con metodo válido y fuente http")

    informe_inferido = {"hallazgos": [{
        "campo": "estimado", "valor": "algo", "fuente": "llm:estandar",
        "verificado": False, "metodo": "inferencia_llm",
    }]}
    ok, motivo = validar_informe(informe_inferido)
    assert ok is True, motivo
    print("(validar 3) OK: verificado=False pasa sin importar el método")

    # --- descargar_imagen: bytes PNG reales vs texto disfrazado de .png ---
    fd, ruta_real = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    img.save(ruta_real)
    bytes_png_reales = Path(ruta_real).read_bytes()
    os.remove(ruta_real)
    assert _tipo_imagen_real(bytes_png_reales) == "png"
    print("(imagen 1) OK: magic bytes de PNG real detectados")

    bytes_falsos = b"esto no es una imagen, solo texto plano con extension .png en la url"
    assert _tipo_imagen_real(bytes_falsos) == ""
    print("(imagen 2) OK: texto plano disfrazado de .png rechazado por magic bytes")

    # --- escribir_informe: escritura atómica real ---
    with tempfile.TemporaryDirectory() as tmpdir:
        ruta_base = Path(tmpdir) / "subdir" / "informe-prueba"
        informe = {
            "clave_objetivo": "prueba", "objetivo_humano": "Objetivo de prueba",
            "hallazgos": [
                {"campo": "theme_color", "valor": "#112233", "fuente": "https://ej.com",
                 "verificado": True, "metodo": "regex_meta_theme_color", "detalle": {}},
                {"campo": "estimado", "valor": "a ojo", "fuente": "llm:estandar",
                 "verificado": False, "metodo": "inferencia_llm", "detalle": {"razon": "sin dato duro"}},
            ],
        }
        ruta_json, ruta_md = escribir_informe(informe, ruta_base)
        assert ruta_json.exists() and ruta_md.exists()
        contenido_md = ruta_md.read_text(encoding="utf-8")
        assert "## Verificado (medido)" in contenido_md
        assert "## Inferido (estimación, no es dato)" in contenido_md
        assert "theme_color" in contenido_md
        assert "estimado" in contenido_md
        print("(informe) OK: escribe .json y .md atómicamente con secciones separadas")

        try:
            escribir_informe(
                {"hallazgos": [{"campo": "x", "valor": "y", "fuente": "https://ej.com",
                                "verificado": True, "metodo": "inferencia_llm"}]},
                ruta_base,
            )
            raise AssertionError("debió lanzar ValueError")
        except ValueError:
            print("(informe) OK: rechaza escribir un informe inválido (lanza ValueError)")

    print("TODOS LOS TESTS DE investigacion.py PASARON")
