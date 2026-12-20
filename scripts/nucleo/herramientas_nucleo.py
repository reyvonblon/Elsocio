"""Catálogo de herramientas del núcleo (Fase 2) que cualquier `NegocioPlugin` puede pedir
vía `capacidades_nucleo()`. Trae las 4 herramientas de investigación externa (pasos 4-5):
`investigar_externo`, `leer_informe`, `anotar_inferencia`, `listar_informes`.

Convención de metadatos internos en cada dict de herramienta (los quita
`motor.depurar_para_api()` antes de mandar el schema al LLM):
  - `_nodos`    : list[str] — en qué nodos puede correr esta herramienta. Default
                  ["mac", "s5"].
  - `_externo`  : bool — True si esta herramienta toca una fuente externa no confiable
                  (red). Si devuelve OK, el llamador (el bucle de tool-use del motor,
                  todavía NO implementado — sigue en --dry-run) debe llamar
                  `MotorLui.marcar_contaminado()`: mientras el latido esté contaminado,
                  ninguna acción irreversible puede ejecutarse hasta el siguiente latido.
                  Default False.
  - `_costo`    : str — "bajo" | "red", nota informativa de costo/latencia. Default
                  "bajo".

`esquema()`/`ejecutar()` son el punto de entrada que usará el bucle de tool-use real
cuando se active (Fase 3): hoy nada en el repo los llama todavía desde producción, pero
ya están completos y probados.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import time
import urllib.parse
from dataclasses import replace as _replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_PROJECT_ROOT = _SCRIPTS_DIR.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from scripts.nucleo import investigacion  # noqa: E402
from scripts.nucleo import investigacion_db  # noqa: E402
from scripts.nucleo import procedimientos  # noqa: E402
from scripts.nucleo import procedimientos_db  # noqa: E402
from scripts.nucleo import sanitizar  # noqa: E402

_INVESTIGACION_DIR = _PROJECT_ROOT / "data" / "investigacion"
_PROCEDIMIENTOS_DIR = _PROJECT_ROOT / "data" / "procedimientos"

MAX_SEGUNDOS_PARED = 75
MAX_BYTES_RED = 6_000_000

_LIMITES_POR_MODO = {
    "nicho": {"busquedas": 3, "descargas": 12, "imagenes": 6},
    "marca": {"busquedas": 2, "descargas": 6, "imagenes": 4},
}


def _slug(texto: str) -> str:
    texto = (texto or "").strip().lower()
    out = []
    anterior_guion = False
    for ch in texto:
        if ch.isalnum():
            out.append(ch)
            anterior_guion = False
        elif not anterior_guion:
            out.append("-")
            anterior_guion = True
    slug = "".join(out).strip("-")
    return slug or "objetivo"


def _ruta_negocio_modo(negocio: str, modo: str) -> Path:
    return _INVESTIGACION_DIR / negocio / modo


def _informes_existentes(negocio: str, *, modo: str | None = None, clave_objetivo: str | None = None) -> list:
    base = _INVESTIGACION_DIR / negocio
    if not base.exists():
        return []
    modos = [modo] if modo else [p.name for p in base.iterdir() if p.is_dir()]
    archivos = []
    for m in modos:
        carpeta = base / m
        if not carpeta.exists():
            continue
        for ruta_json in sorted(carpeta.glob("*.json"), reverse=True):
            if clave_objetivo and not ruta_json.name.startswith(f"{clave_objetivo}-"):
                continue
            archivos.append(ruta_json)
    return archivos


def _cargar_informe(ruta_json: Path) -> dict:
    return json.loads(ruta_json.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------
# investigar_externo
# ---------------------------------------------------------------------------------

def _investigar_externo(modo: str, objetivo: str, preguntas: list, dominios: list, *, plugin) -> tuple:
    if modo not in ("nicho", "marca"):
        return False, f"modo inválido: {modo!r} (debe ser 'nicho' o 'marca')"

    negocio = plugin.clave
    clave = _slug(objetivo)
    conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
    try:
        investigacion_db.asegurar_tabla(conn)
        ok, motivo = investigacion_db.puede_investigar(
            conn, negocio=negocio, modo=modo, clave_objetivo=clave, forzar=False, origen="lui",
        )
        if not ok:
            cacheados = _informes_existentes(negocio, modo=modo, clave_objetivo=clave)
            if cacheados:
                return True, {
                    "cacheado": True,
                    "motivo_cache": motivo,
                    "informe": _cargar_informe(cacheados[0]),
                }
            return False, motivo

        inicio = time.monotonic()
        limites = _LIMITES_POR_MODO[modo]
        bytes_acumulados = 0

        queries = [q for q in (preguntas or []) if q] or [objetivo]
        queries = queries[: limites["busquedas"]]

        urls_vistas: list[str] = []
        for q in queries:
            if time.monotonic() - inicio > MAX_SEGUNDOS_PARED or bytes_acumulados > MAX_BYTES_RED:
                break
            resultados = investigacion.buscar_urls(
                q, max_resultados=8, dominios_permitidos=tuple(dominios or ()),
            )
            for r in resultados:
                if r["url"] not in urls_vistas:
                    urls_vistas.append(r["url"])

        hallazgos: list[dict] = []
        paginas_envueltas: list[dict] = []
        imagenes_bajadas = 0
        tmp_dir = _PROJECT_ROOT / "data" / "tmp_investigacion"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        for i, url in enumerate(urls_vistas[: limites["descargas"]]):
            if time.monotonic() - inicio > MAX_SEGUNDOS_PARED or bytes_acumulados > MAX_BYTES_RED:
                break
            pagina = investigacion.descargar_pagina(url)
            bytes_acumulados += len(pagina.get("html", "").encode("utf-8", errors="ignore"))
            if pagina.get("status") != 200:
                continue

            hallazgos.extend(investigacion.meta_de_marca(pagina))
            paginas_envueltas.append({
                "url": url,
                "texto_envuelto": sanitizar.envolver_externo(pagina.get("texto", ""), origen=url),
            })

            favicon_o_og = pagina.get("meta", {}).get("og:image") or pagina.get("meta", {}).get("icon")
            if favicon_o_og and imagenes_bajadas < limites["imagenes"]:
                img_url = urllib.parse.urljoin(url, favicon_o_og)
                destino = tmp_dir / f"{clave}-{i}.img"
                ruta_img = investigacion.descargar_imagen(img_url, destino)
                if ruta_img is not None:
                    bytes_acumulados += ruta_img.stat().st_size
                    try:
                        hallazgos.extend(investigacion.paleta_de_imagen(ruta_img, n=5))
                    except Exception:
                        pass
                    finally:
                        try:
                            ruta_img.unlink()
                        except OSError:
                            pass
                    imagenes_bajadas += 1

        fecha = datetime.now(timezone.utc).strftime("%Y%m%d")
        ruta_base = _ruta_negocio_modo(negocio, modo) / f"{clave}-{fecha}"

        informe = {
            "negocio": negocio,
            "modo": modo,
            "clave_objetivo": clave,
            "objetivo_humano": objetivo,
            "creada_en": datetime.now(timezone.utc).isoformat(),
            "hallazgos": hallazgos,
            "paginas": paginas_envueltas,
        }

        estado = "ok" if hallazgos else "parcial"
        ruta_json, ruta_md = investigacion.escribir_informe(informe, ruta_base)

        investigacion_db.registrar(
            conn, negocio=negocio, modo=modo, clave_objetivo=clave,
            objetivo_humano=objetivo, estado=estado, origen="lui", backend="urllib",
            n_busquedas=len(queries), n_descargas=len(paginas_envueltas),
            bytes_red=bytes_acumulados,
            n_verificados=len([h for h in hallazgos if h.get("verificado")]),
            n_inferidos=len([h for h in hallazgos if not h.get("verificado")]),
            ruta_informe=str(ruta_json),
        )

        return True, {
            "cacheado": False,
            "ruta_informe_json": str(ruta_json),
            "ruta_informe_md": str(ruta_md),
            "n_hallazgos": len(hallazgos),
            "estado": estado,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------------
# leer_informe
# ---------------------------------------------------------------------------------

def _leer_informe(clave_objetivo: str, *, plugin) -> tuple:
    negocio = plugin.clave
    clave = _slug(clave_objetivo)
    candidatos = _informes_existentes(negocio, clave_objetivo=clave)
    if not candidatos:
        return False, f"no hay informe para '{clave}' en el negocio '{negocio}'"
    return True, _cargar_informe(candidatos[0])


# ---------------------------------------------------------------------------------
# anotar_inferencia
# ---------------------------------------------------------------------------------

def _anotar_inferencia(clave_objetivo: str, campo: str, valor, razon: str, *, plugin) -> tuple:
    negocio = plugin.clave
    clave = _slug(clave_objetivo)
    candidatos = _informes_existentes(negocio, clave_objetivo=clave)
    if not candidatos:
        return False, f"no hay informe para '{clave}' en el negocio '{negocio}' — anota después de investigar"

    ruta_json = candidatos[0]
    informe = _cargar_informe(ruta_json)

    # Único camino para que el LLM añada un hallazgo: el código FUERZA estos campos sin
    # importar qué pida el llamador.
    nuevo = {
        "campo": campo,
        "valor": valor,
        "fuente": f"llm:{plugin.nivel_llm()}",
        "verificado": False,
        "metodo": "inferencia_llm",
        "detalle": {"razon": razon},
        "capturado_en": datetime.now(timezone.utc).isoformat(),
    }
    informe.setdefault("hallazgos", []).append(nuevo)

    ruta_base = ruta_json.with_suffix("")
    ruta_json2, ruta_md2 = investigacion.escribir_informe(informe, ruta_base)
    return True, {"ruta_informe_json": str(ruta_json2), "ruta_informe_md": str(ruta_md2)}


# ---------------------------------------------------------------------------------
# listar_informes
# ---------------------------------------------------------------------------------

def _listar_informes(modo: str | None, *, plugin) -> tuple:
    negocio = plugin.clave
    archivos = _informes_existentes(negocio, modo=modo)
    resumen = []
    for ruta_json in archivos:
        try:
            informe = _cargar_informe(ruta_json)
        except Exception:
            continue
        resumen.append({
            "clave_objetivo": informe.get("clave_objetivo", ""),
            "modo": informe.get("modo", ""),
            "objetivo_humano": informe.get("objetivo_humano", ""),
            "creada_en": informe.get("creada_en", ""),
            "ruta": str(ruta_json),
        })
    return True, resumen


# ---------------------------------------------------------------------------------
# Procedimientos (Fase 2 — memoria de procedimientos): 7 herramientas.
# ---------------------------------------------------------------------------------

def _carpeta_procedimientos(negocio: str) -> Path:
    return _PROCEDIMIENTOS_DIR / negocio


def _ruta_procedimiento(negocio: str, slug: str) -> Path:
    return _carpeta_procedimientos(negocio) / f"{_slug(slug)}.md"


def _texto_sin_historial(contenido: str) -> str:
    idx = contenido.find("## Historial de revisiones")
    if idx == -1:
        return contenido.rstrip("\n")
    # recorta también el '---' que precede al encabezado del historial.
    recorte = contenido[:idx].rstrip("\n")
    if recorte.endswith("---"):
        recorte = recorte[: -len("---")].rstrip("\n")
    return recorte


def _listar_procedimientos(negocio: str, estado: str, *, plugin) -> tuple:
    carpeta = _carpeta_procedimientos(negocio)
    conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
    try:
        procedimientos_db.asegurar_tabla(conn)
        procedimientos_db.sincronizar_indice(conn, negocio, carpeta)
        if estado:
            filas = conn.execute(
                "SELECT slug, titulo, estado, origen, version, n_pasos FROM procedimientos "
                "WHERE negocio = ? AND estado = ? ORDER BY slug",
                (negocio, estado),
            ).fetchall()
        else:
            filas = conn.execute(
                "SELECT slug, titulo, estado, origen, version, n_pasos FROM procedimientos "
                "WHERE negocio = ? ORDER BY slug",
                (negocio,),
            ).fetchall()
        campos = ("slug", "titulo", "estado", "origen", "version", "n_pasos")
        return True, [dict(zip(campos, f)) for f in filas]
    finally:
        conn.close()


def _leer_procedimiento(negocio: str, slug: str, con_historial: bool, *, plugin) -> tuple:
    ruta = _ruta_procedimiento(negocio, slug)
    if not ruta.exists():
        return False, f"no existe procedimiento '{slug}' para el negocio '{negocio}'"

    proc = procedimientos.parsear(ruta)
    contenido = ruta.read_text(encoding="utf-8")
    texto = contenido if con_historial else _texto_sin_historial(contenido)

    return True, {
        "slug": proc.slug,
        "titulo": proc.titulo,
        "estado": proc.estado,
        "origen": proc.origen,
        "version": proc.version,
        "objetivo": proc.objetivo,
        "cuando_se_usa": proc.cuando_se_usa,
        "que_hace_falta": proc.que_hace_falta,
        "pasos": [
            {
                "id": p.id, "orden": p.orden, "titulo": p.titulo, "texto": p.texto,
                "herramienta": p.herramienta, "critico": p.critico, "version": p.version,
            }
            for p in proc.pasos
        ],
        "texto": texto,
    }


def _guardar_procedimiento(
    negocio: str, slug: str, titulo: str, objetivo: str, cuando_se_usa: str,
    que_hace_falta: str, pasos: list, origen: str, *, plugin,
) -> tuple:
    if origen not in ("raymond", "claude_code", "lui_propuesta"):
        return False, f"origen inválido: {origen!r}"

    ruta = _ruta_procedimiento(negocio, slug)
    if ruta.exists():
        return False, f"ya existe un procedimiento con slug '{slug}' para '{negocio}' — usa revisar_procedimiento para cambiarlo"

    estado_inicial = "vigente" if origen in ("raymond", "claude_code") else "borrador"

    pasos_dc = []
    for i, p in enumerate(pasos or []):
        pasos_dc.append(procedimientos.Paso(
            id=f"p{i + 1}",
            orden=(i + 1) * 10,
            titulo=p.get("titulo", ""),
            texto=p.get("texto", ""),
            herramienta=p.get("herramienta") or "ninguna",
            critico=bool(p.get("critico", False)),
            version=1,
        ))

    proc = procedimientos.Procedimiento(
        slug=_slug(slug), negocio=negocio, titulo=titulo, estado=estado_inicial,
        origen=origen, version=1, objetivo=objetivo, cuando_se_usa=cuando_se_usa,
        que_hace_falta=que_hace_falta, pasos=pasos_dc, ruta=ruta,
    )
    procedimientos.escribir(proc)

    conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
    try:
        procedimientos_db.asegurar_tabla(conn)
        procedimientos_db.sincronizar_indice(conn, negocio, _carpeta_procedimientos(negocio))
    finally:
        conn.close()

    return True, {"slug": proc.slug, "estado": estado_inicial, "ruta": str(ruta)}


def _abrir_ejecucion_proc(negocio: str, slug: str, contexto: dict, *, plugin, nodo: str) -> tuple:
    ruta = _ruta_procedimiento(negocio, slug)
    if not ruta.exists():
        return False, f"no existe procedimiento '{slug}' para el negocio '{negocio}'"

    proc = procedimientos.parsear(ruta)
    if proc.estado == "borrador":
        return False, "borrador sin aprobar, pídele a Raymond que lo apruebe primero"

    disponibles = {h["name"] for h in (plugin.herramientas() or [])}
    disponibles |= {h["name"] for h in esquema(plugin, nodo)}
    faltantes = sorted({
        p.herramienta for p in proc.pasos
        if p.herramienta and p.herramienta != "ninguna" and p.herramienta not in disponibles
    })
    if faltantes:
        return False, {"motivo": "faltan herramientas para ejecutar este procedimiento", "faltantes": faltantes}

    conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
    try:
        procedimientos_db.asegurar_tabla(conn)
        procedimientos_db.sincronizar_indice(conn, negocio, _carpeta_procedimientos(negocio))
        ejecucion_id = procedimientos_db.abrir_ejecucion(conn, proc.slug, contexto or {})
    finally:
        conn.close()

    texto = _texto_sin_historial(ruta.read_text(encoding="utf-8"))
    return True, {"ejecucion_id": ejecucion_id, "texto": texto}


def _registrar_paso_proc(ejecucion_id: int, paso_id: str, estado: str, nota: str, *, plugin) -> tuple:
    if estado not in ("ok", "fallido", "saltado", "manual_pendiente"):
        return False, f"estado inválido: {estado!r}"

    conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
    try:
        procedimientos_db.asegurar_tabla(conn)
        fila = conn.execute(
            "SELECT slug FROM procedimiento_ejecuciones WHERE id = ?", (ejecucion_id,)
        ).fetchone()
        if fila is None:
            return False, f"no existe la ejecución {ejecucion_id}"
        slug = fila[0]

        procedimientos_db.registrar_paso(conn, ejecucion_id, paso_id, estado, nota or "")

        if estado == "manual_pendiente":
            instruccion = ""
            ruta = _ruta_procedimiento(plugin.clave, slug)
            if ruta.exists():
                proc = procedimientos.parsear(ruta)
                paso = next((p for p in proc.pasos if p.id == paso_id), None)
                if paso is not None:
                    instruccion = paso.texto

            from scripts.nucleo import acciones  # noqa: E402 — import local, capa aditiva

            acciones.asegurar_tabla(conn)
            caduca_en = (datetime.now(timezone.utc) + timedelta(hours=72)).isoformat()
            acciones.encolar(
                conn, "mac", "procedimiento_paso_manual",
                {"slug": slug, "paso_id": paso_id, "ejecucion_id": ejecucion_id, "instruccion": instruccion},
                caduca_en,
            )

            try:
                from scripts import notificar  # noqa: E402 — import perezoso, puede hacer red
                notificar.avisar_al_celular(
                    f"Procedimiento '{slug}', paso '{paso_id}': hace falta que lo hagas tú.\n{instruccion}",
                    titulo="El Socio — paso manual pendiente", es_fallo=False,
                )
            except Exception:
                pass

        return True, {"registrado": True}
    finally:
        conn.close()


def _cerrar_ejecucion_proc(ejecucion_id: int, exito: bool, resultado: str, *, plugin) -> tuple:
    conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
    try:
        procedimientos_db.asegurar_tabla(conn)
        fila = conn.execute(
            "SELECT id FROM procedimiento_ejecuciones WHERE id = ?", (ejecucion_id,)
        ).fetchone()
        if fila is None:
            return False, f"no existe la ejecución {ejecucion_id}"
        procedimientos_db.cerrar_ejecucion(conn, ejecucion_id, exito, resultado or "")
        return True, {"cerrada": True, "estado": "ok" if exito else "fallida"}
    finally:
        conn.close()


def _revisar_procedimiento(
    negocio: str, slug: str, paso_id: str, que_paso: str, por_que: str,
    texto_nuevo, ejecucion_id, *, plugin,
) -> tuple:
    ruta = _ruta_procedimiento(negocio, slug)
    if not ruta.exists():
        return False, f"no existe procedimiento '{slug}' para el negocio '{negocio}'"

    proc = procedimientos.parsear(ruta)
    paso = next((p for p in proc.pasos if p.id == paso_id), None)
    if paso is None:
        return False, f"el procedimiento '{slug}' no tiene paso '{paso_id}'"

    if paso.critico:
        que_paso_marcado = f"{que_paso} (estado: propuesta, no aplicada)"
        procedimientos.agregar_revision(
            ruta, paso_id=paso_id, de_version=paso.version, a_version=paso.version,
            ejecucion_id=ejecucion_id, por="lui", que_paso=que_paso_marcado,
            texto_anterior=paso.texto, por_que=por_que,
        )
        try:
            from scripts import notificar  # noqa: E402
            notificar.avisar_al_celular(
                f"Procedimiento '{slug}', paso crítico '{paso_id}': propuesta de cambio "
                f"pendiente de tu aprobación.\n{que_paso}",
                titulo="El Socio — revisión crítica pendiente", es_fallo=True,
            )
        except Exception:
            pass
        return True, {
            "aplicada": False,
            "motivo": "paso crítico: la propuesta quedó en el historial, pendiente de aprobación humana",
        }

    if texto_nuevo is None:
        procedimientos.agregar_revision(
            ruta, paso_id=paso_id, de_version=paso.version, a_version=paso.version,
            ejecucion_id=ejecucion_id, por="lui", que_paso=que_paso,
            texto_anterior=paso.texto, por_que=por_que,
        )
        return True, {"aplicada": False, "motivo": "nota guardada en el historial, el paso no se modificó"}

    nueva_version_paso = paso.version + 1
    paso_nuevo = _replace(paso, texto=texto_nuevo, version=nueva_version_paso)
    nuevos_pasos = [paso_nuevo if p.id == paso_id else p for p in proc.pasos]
    proc_nuevo = _replace(proc, version=proc.version + 1, pasos=nuevos_pasos)
    procedimientos.escribir(proc_nuevo)
    procedimientos.agregar_revision(
        ruta, paso_id=paso_id, de_version=paso.version, a_version=nueva_version_paso,
        ejecucion_id=ejecucion_id, por="lui", que_paso=que_paso,
        texto_anterior=paso.texto, por_que=por_que,
    )

    conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
    try:
        procedimientos_db.asegurar_tabla(conn)
        procedimientos_db.sincronizar_indice(conn, negocio, _carpeta_procedimientos(negocio))
        if ejecucion_id:
            procedimientos_db.marcar_revisada(conn, ejecucion_id)
    finally:
        conn.close()

    return True, {
        "aplicada": True,
        "version_paso_nueva": nueva_version_paso,
        "version_procedimiento_nueva": proc_nuevo.version,
    }


def deuda_procedimientos_pendiente(conn: sqlite3.Connection, negocio: str) -> str:
    """Texto listo para inyectar en `contexto_inicial()`: una línea por ejecución fallida
    sin revisar, pidiendo que se llame `revisar_procedimiento` antes de otra cosa.

    CONEXIÓN FUTURA (fase posterior, no activada todavía): cada `NegocioPlugin` debe
    llamar a esta función desde su propio `contexto_inicial()` y anexar el resultado
    (si no está vacío) al principio del texto que le devuelve al LLM."""
    procedimientos_db.asegurar_tabla(conn)
    fallidas = procedimientos_db.ejecuciones_fallidas_sin_revisar(conn, negocio)
    if not fallidas:
        return ""

    lineas = []
    for f in fallidas:
        fila_paso = conn.execute(
            "SELECT paso_id FROM procedimiento_pasos_log WHERE ejecucion_id = ? AND estado = 'fallido' "
            "ORDER BY id DESC LIMIT 1",
            (f["id"],),
        ).fetchone()
        paso_id = fila_paso[0] if fila_paso else "?"
        fecha = f["cerrada_en"] or f["abierta_en"]
        lineas.append(
            f"- El procedimiento `{f['slug']}` falló en el paso `{paso_id}` el {fecha} y "
            "todavía no se revisó qué cambiar. Antes de otra cosa, llama a "
            "`revisar_procedimiento` con lo que aprendiste."
        )
    return "\n".join(lineas)


# ---------------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------------

_CATALOGO = {
    "investigar_externo": {
        "name": "investigar_externo",
        "description": (
            "Investiga un nicho o una marca en la web pública: busca, descarga páginas e "
            "imágenes, y arma un informe con hallazgos VERIFICADOS (medidos por código, "
            "nunca por el LLM) e INFERIDOS (estimación, marcados como tal). Respeta un "
            "cooldown por objetivo y un tope diario de invocaciones por negocio — si está "
            "en cooldown, devuelve el informe cacheado más reciente en vez de investigar "
            "de nuevo."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "modo": {"type": "string", "enum": ["nicho", "marca"]},
                "objetivo": {"type": "string", "description": "Nicho o marca a investigar"},
                "preguntas": {"type": "array", "items": {"type": "string"}, "default": []},
                "dominios": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["modo", "objetivo"],
        },
        "_nodos": ["mac"],
        "_externo": True,
        "_costo": "red",
    },
    "leer_informe": {
        "name": "leer_informe",
        "description": "Lee el informe de investigación más reciente que coincida con `clave_objetivo`. Sin red, no contamina el latido.",
        "input_schema": {
            "type": "object",
            "properties": {"clave_objetivo": {"type": "string"}},
            "required": ["clave_objetivo"],
        },
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    "anotar_inferencia": {
        "name": "anotar_inferencia",
        "description": (
            "Único camino para que el LLM añada un hallazgo a un informe existente. El "
            "código fuerza verificado=False, fuente='llm:<nivel>' y metodo='inferencia_llm' "
            "sin importar qué pida el llamador."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "clave_objetivo": {"type": "string"},
                "campo": {"type": "string"},
                "valor": {},
                "razon": {"type": "string"},
            },
            "required": ["clave_objetivo", "campo", "valor", "razon"],
        },
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    "listar_informes": {
        "name": "listar_informes",
        "description": "Lista los informes de investigación guardados, opcionalmente filtrados por modo ('nicho'|'marca').",
        "input_schema": {
            "type": "object",
            "properties": {"modo": {"type": "string", "enum": ["nicho", "marca"]}},
            "required": [],
        },
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    "listar_procedimientos": {
        "name": "listar_procedimientos",
        "description": "Lista los procedimientos guardados de este negocio, opcionalmente filtrados por estado ('borrador'|'vigente'|'retirado').",
        "input_schema": {
            "type": "object",
            "properties": {"estado": {"type": "string", "enum": ["borrador", "vigente", "retirado"], "default": "vigente"}},
            "required": [],
        },
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    "leer_procedimiento": {
        "name": "leer_procedimiento",
        "description": "Lee un procedimiento por slug: pasos vigentes, y opcionalmente el historial de revisiones.",
        "input_schema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "con_historial": {"type": "boolean", "default": False},
            },
            "required": ["slug"],
        },
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    "guardar_procedimiento": {
        "name": "guardar_procedimiento",
        "description": (
            "Crea un procedimiento nuevo (.md) con sus pasos. Si `origen` es 'raymond' o "
            "'claude_code' queda 'vigente' de entrada; si es 'lui_propuesta' queda "
            "'borrador' hasta que alguien lo apruebe."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "titulo": {"type": "string"},
                "objetivo": {"type": "string"},
                "cuando_se_usa": {"type": "string"},
                "que_hace_falta": {"type": "string"},
                "pasos": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "titulo": {"type": "string"},
                            "texto": {"type": "string"},
                            "herramienta": {"type": "string"},
                            "critico": {"type": "boolean"},
                        },
                    },
                },
                "origen": {"type": "string", "enum": ["raymond", "claude_code", "lui_propuesta"]},
            },
            "required": ["slug", "titulo", "objetivo", "cuando_se_usa", "que_hace_falta", "pasos", "origen"],
        },
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    "abrir_ejecucion": {
        "name": "abrir_ejecucion",
        "description": (
            "Abre una ejecución de un procedimiento vigente (rechaza borradores sin "
            "aprobar, y rechaza si al procedimiento le faltan herramientas disponibles "
            "en este nodo). Devuelve el ejecucion_id y el texto vigente del procedimiento."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "contexto": {"type": "object", "default": {}},
            },
            "required": ["slug"],
        },
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    "registrar_paso": {
        "name": "registrar_paso",
        "description": (
            "Registra el resultado de un paso dentro de una ejecución abierta. "
            "'manual_pendiente' además encola una acción para Raymond y lo notifica al celular."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ejecucion_id": {"type": "integer"},
                "paso_id": {"type": "string"},
                "estado": {"type": "string", "enum": ["ok", "fallido", "saltado", "manual_pendiente"]},
                "nota": {"type": "string", "default": ""},
            },
            "required": ["ejecucion_id", "paso_id", "estado"],
        },
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    "cerrar_ejecucion": {
        "name": "cerrar_ejecucion",
        "description": "Cierra una ejecución abierta como exitosa o fallida.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ejecucion_id": {"type": "integer"},
                "exito": {"type": "boolean"},
                "resultado": {"type": "string", "default": ""},
            },
            "required": ["ejecucion_id", "exito"],
        },
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
    "revisar_procedimiento": {
        "name": "revisar_procedimiento",
        "description": (
            "Deja constancia de lo aprendido sobre un paso en el historial. Si el paso es "
            "crítico NUNCA aplica el cambio solo (deja una propuesta pendiente de "
            "aprobación humana); si no es crítico y viene `texto_nuevo`, sube de versión "
            "el paso y el procedimiento, y marca revisada la ejecución si se indicó una."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "paso_id": {"type": "string"},
                "que_paso": {"type": "string"},
                "por_que": {"type": "string"},
                "texto_nuevo": {"type": "string"},
                "ejecucion_id": {"type": "integer"},
            },
            "required": ["slug", "paso_id", "que_paso", "por_que"],
        },
        "_nodos": ["mac", "s5"],
        "_externo": False,
        "_costo": "bajo",
    },
}

NOMBRES: frozenset = frozenset(_CATALOGO.keys())


def esquema(plugin, nodo: str) -> list:
    """Devuelve la lista de dicts de herramienta del núcleo que `plugin` puede usar en
    `nodo` (filtrando por `_nodos`), según lo que declare `plugin.capacidades_nucleo()`."""
    capacidades = set(plugin.capacidades_nucleo()) if plugin is not None else set()
    disponibles = []
    for nombre in NOMBRES:
        if nombre not in capacidades:
            continue
        herramienta = _CATALOGO.get(nombre)
        if herramienta is None:
            continue
        nodos_permitidos = herramienta.get("_nodos", ["mac", "s5"])
        if nodo not in nodos_permitidos:
            continue
        disponibles.append(herramienta)
    return disponibles


def ejecutar(nombre: str, args: dict, *, plugin, nodo: str) -> tuple:
    """Ejecuta la herramienta del núcleo `nombre`. El llamador (futuro bucle de
    tool-use real, Fase 3) es responsable de llamar `MotorLui.marcar_contaminado()`
    cuando la herramienta ejecutada tiene `_externo=True` en el catálogo y esta función
    devuelve ok=True."""
    if nombre not in NOMBRES:
        return False, f"herramienta_nucleo_desconocida: {nombre}"

    herramienta = _CATALOGO[nombre]
    if nodo not in herramienta.get("_nodos", ["mac", "s5"]):
        return False, f"'{nombre}' no está permitida en el nodo '{nodo}'"

    args = args or {}
    try:
        if nombre == "investigar_externo":
            return _investigar_externo(
                args.get("modo", ""), args.get("objetivo", ""),
                args.get("preguntas", []), args.get("dominios", []),
                plugin=plugin,
            )
        if nombre == "leer_informe":
            return _leer_informe(args.get("clave_objetivo", ""), plugin=plugin)
        if nombre == "anotar_inferencia":
            return _anotar_inferencia(
                args.get("clave_objetivo", ""), args.get("campo", ""),
                args.get("valor"), args.get("razon", ""), plugin=plugin,
            )
        if nombre == "listar_informes":
            return _listar_informes(args.get("modo"), plugin=plugin)
        if nombre == "listar_procedimientos":
            return _listar_procedimientos(plugin.clave, args.get("estado", "vigente"), plugin=plugin)
        if nombre == "leer_procedimiento":
            return _leer_procedimiento(
                plugin.clave, args.get("slug", ""), bool(args.get("con_historial", False)), plugin=plugin,
            )
        if nombre == "guardar_procedimiento":
            return _guardar_procedimiento(
                plugin.clave, args.get("slug", ""), args.get("titulo", ""),
                args.get("objetivo", ""), args.get("cuando_se_usa", ""),
                args.get("que_hace_falta", ""), args.get("pasos", []),
                args.get("origen", ""), plugin=plugin,
            )
        if nombre == "abrir_ejecucion":
            return _abrir_ejecucion_proc(
                plugin.clave, args.get("slug", ""), args.get("contexto", {}),
                plugin=plugin, nodo=nodo,
            )
        if nombre == "registrar_paso":
            return _registrar_paso_proc(
                args.get("ejecucion_id"), args.get("paso_id", ""),
                args.get("estado", ""), args.get("nota", ""), plugin=plugin,
            )
        if nombre == "cerrar_ejecucion":
            return _cerrar_ejecucion_proc(
                args.get("ejecucion_id"), bool(args.get("exito", False)),
                args.get("resultado", ""), plugin=plugin,
            )
        if nombre == "revisar_procedimiento":
            return _revisar_procedimiento(
                plugin.clave, args.get("slug", ""), args.get("paso_id", ""),
                args.get("que_paso", ""), args.get("por_que", ""),
                args.get("texto_nuevo"), args.get("ejecucion_id"), plugin=plugin,
            )
    except Exception as exc:
        return False, f"error ejecutando '{nombre}': {exc}"

    return False, f"herramienta_nucleo_no_implementada: {nombre}"


if __name__ == "__main__":
    import tempfile

    class _PluginFalso:
        clave = "negocio_prueba_herramientas"

        def capacidades_nucleo(self):
            return frozenset(NOMBRES)

        def ruta_db(self):
            return self._ruta_db

        def nivel_llm(self):
            return "estandar"

        def herramientas(self):
            return [{"name": "herramienta_propia_del_plugin"}]

    with tempfile.TemporaryDirectory() as tmpdir:
        p = _PluginFalso()
        p._ruta_db = Path(tmpdir) / "prueba.db"

        # --- las 4 herramientas de investigación, ya existentes: siguen funcionando igual. ---
        tools = esquema(p, "mac")
        assert {"investigar_externo", "leer_informe", "anotar_inferencia", "listar_informes"}.issubset(
            {t["name"] for t in tools}
        )
        print("OK: esquema() incluye las 4 herramientas de investigación para el nodo 'mac'")

        tools_s5 = esquema(p, "s5")
        nombres_s5 = {t["name"] for t in tools_s5}
        assert {"leer_informe", "anotar_inferencia", "listar_informes"}.issubset(nombres_s5)
        assert "investigar_externo" not in nombres_s5
        print("OK: esquema() filtra 'investigar_externo' fuera de 's5' (_nodos=['mac'])")

        ok, motivo = ejecutar("leer_informe", {"clave_objetivo": "algo-que-no-existe"}, plugin=p, nodo="mac")
        assert ok is False
        print("OK: leer_informe sin informe previo devuelve (False, motivo)")

        ok, motivo = ejecutar("listar_informes", {}, plugin=p, nodo="mac")
        assert ok is True and motivo == []
        print("OK: listar_informes sin informes devuelve lista vacía")

        ok, motivo = ejecutar("investigar_externo", {"modo": "algo_invalido", "objetivo": "x"}, plugin=p, nodo="mac")
        assert ok is False
        print("OK: investigar_externo rechaza modo inválido sin tocar la red")

        ok, motivo = ejecutar("investigar_externo", {"modo": "nicho", "objetivo": "x"}, plugin=p, nodo="s5")
        assert ok is False and "no está permitida" in motivo
        print("OK: investigar_externo rechazado en nodo 's5' (solo _nodos=['mac'])")

        # --- las 7 herramientas de procedimientos. ---
        import shutil

        _PROCEDIMIENTOS_DIR_ORIG = _PROCEDIMIENTOS_DIR
        globals()["_PROCEDIMIENTOS_DIR"] = Path(tmpdir) / "procedimientos"
        try:
            # (a) guardar con origen='lui_propuesta' -> queda 'borrador'; abrir_ejecucion lo rechaza.
            ok, salida = ejecutar(
                "guardar_procedimiento",
                {
                    "slug": "proc-propuesto", "titulo": "Propuesto por Lui",
                    "objetivo": "x", "cuando_se_usa": "y", "que_hace_falta": "z",
                    "pasos": [{"titulo": "Único", "texto": "hacer algo", "herramienta": "ninguna", "critico": False}],
                    "origen": "lui_propuesta",
                },
                plugin=p, nodo="mac",
            )
            assert ok is True and salida["estado"] == "borrador", salida
            print("(a) OK: guardar_procedimiento con origen='lui_propuesta' queda 'borrador'")

            ok, motivo = ejecutar("abrir_ejecucion", {"slug": "proc-propuesto"}, plugin=p, nodo="mac")
            assert ok is False and "borrador" in motivo
            print("(a) OK: abrir_ejecucion rechaza un procedimiento en borrador")

            # (b) guardar con origen='raymond' -> 'vigente'; un paso pide una herramienta que
            #     no existe en ningún lado -> abrir_ejecucion rechaza con la lista de faltantes.
            ok, salida = ejecutar(
                "guardar_procedimiento",
                {
                    "slug": "proc-real", "titulo": "Procedimiento real",
                    "objetivo": "x", "cuando_se_usa": "y", "que_hace_falta": "z",
                    "pasos": [
                        {"titulo": "Paso manual", "texto": "hacer algo a mano", "herramienta": "ninguna", "critico": True},
                        {"titulo": "Paso con herramienta inexistente", "texto": "usar algo que no existe", "herramienta": "herramienta_que_no_existe", "critico": False},
                    ],
                    "origen": "raymond",
                },
                plugin=p, nodo="mac",
            )
            assert ok is True and salida["estado"] == "vigente", salida
            print("(b) OK: guardar_procedimiento con origen='raymond' queda 'vigente'")

            ok, motivo = ejecutar("abrir_ejecucion", {"slug": "proc-real"}, plugin=p, nodo="mac")
            assert ok is False and "herramienta_que_no_existe" in motivo["faltantes"], motivo
            print("(b) OK: abrir_ejecucion rechaza listando las herramientas faltantes")

            # (c) procedimiento con solo pasos manuales/disponibles: sí abre, registra pasos, cierra con éxito.
            ok, salida = ejecutar(
                "guardar_procedimiento",
                {
                    "slug": "proc-simple", "titulo": "Procedimiento simple",
                    "objetivo": "x", "cuando_se_usa": "y", "que_hace_falta": "z",
                    "pasos": [
                        {"titulo": "Paso manual 1", "texto": "hacer esto a mano", "herramienta": "ninguna", "critico": False},
                        {"titulo": "Paso manual crítico", "texto": "hacer esto con cuidado", "herramienta": "ninguna", "critico": True},
                    ],
                    "origen": "raymond",
                },
                plugin=p, nodo="mac",
            )
            assert ok is True, salida

            ok, salida = ejecutar("abrir_ejecucion", {"slug": "proc-simple", "contexto": {"motivo": "prueba"}}, plugin=p, nodo="mac")
            assert ok is True and "ejecucion_id" in salida, salida
            ejecucion_id = salida["ejecucion_id"]
            print("(c) OK: abrir_ejecucion de un procedimiento válido devuelve ejecucion_id y texto")

            ok, _ = ejecutar("registrar_paso", {"ejecucion_id": ejecucion_id, "paso_id": "p1", "estado": "ok"}, plugin=p, nodo="mac")
            assert ok is True
            ok, _ = ejecutar("registrar_paso", {"ejecucion_id": ejecucion_id, "paso_id": "p2", "estado": "ok"}, plugin=p, nodo="mac")
            assert ok is True
            ok, _ = ejecutar("cerrar_ejecucion", {"ejecucion_id": ejecucion_id, "exito": True, "resultado": "todo salió bien"}, plugin=p, nodo="mac")
            assert ok is True
            print("(c) OK: pasos registrados, ejecución cerrada con éxito")

            # (d) una ejecución que falla queda como deuda hasta revisar_procedimiento.
            ok, salida = ejecutar("abrir_ejecucion", {"slug": "proc-simple"}, plugin=p, nodo="mac")
            ejecucion_id_2 = salida["ejecucion_id"]
            ok, _ = ejecutar("registrar_paso", {"ejecucion_id": ejecucion_id_2, "paso_id": "p1", "estado": "fallido", "nota": "se cayó"}, plugin=p, nodo="mac")
            ok, _ = ejecutar("cerrar_ejecucion", {"ejecucion_id": ejecucion_id_2, "exito": False, "resultado": "falló p1"}, plugin=p, nodo="mac")
            assert ok is True

            conn_prueba = sqlite3.connect(str(p.ruta_db()))
            try:
                deuda = deuda_procedimientos_pendiente(conn_prueba, p.clave)
            finally:
                conn_prueba.close()
            assert "proc-simple" in deuda and "p1" in deuda, deuda
            print("(d) OK: deuda_procedimientos_pendiente reporta la ejecución fallida sin revisar")

            # (e) revisar_procedimiento sobre paso NO crítico con texto_nuevo: sube de versión,
            #     marca la ejecución como revisada, la deuda desaparece.
            ok, salida = ejecutar(
                "revisar_procedimiento",
                {
                    "slug": "proc-simple", "paso_id": "p1", "que_paso": "el paso fallaba por X",
                    "por_que": "faltaba un dato", "texto_nuevo": "hacer esto a mano, ahora con el dato correcto",
                    "ejecucion_id": ejecucion_id_2,
                },
                plugin=p, nodo="mac",
            )
            assert ok is True and salida["aplicada"] is True and salida["version_paso_nueva"] == 2, salida

            conn_prueba = sqlite3.connect(str(p.ruta_db()))
            try:
                deuda_despues = deuda_procedimientos_pendiente(conn_prueba, p.clave)
            finally:
                conn_prueba.close()
            assert deuda_despues == "", deuda_despues
            print("(e) OK: revisar_procedimiento no-crítico sube de versión y limpia la deuda")

            # (f) revisar_procedimiento sobre paso CRÍTICO: el paso vigente NO cambia, pero
            #     la propuesta queda en el historial.
            ok, salida = ejecutar(
                "revisar_procedimiento",
                {
                    "slug": "proc-simple", "paso_id": "p2", "que_paso": "se podría acelerar",
                    "por_que": "idea de Lui", "texto_nuevo": "hacer esto con cuidado, pero más rápido",
                },
                plugin=p, nodo="mac",
            )
            assert ok is True and salida["aplicada"] is False, salida

            ok, leido = ejecutar("leer_procedimiento", {"slug": "proc-simple", "con_historial": True}, plugin=p, nodo="mac")
            assert ok is True
            paso_critico_vigente = next(pp for pp in leido["pasos"] if pp["id"] == "p2")
            assert paso_critico_vigente["texto"] == "hacer esto con cuidado"  # no cambió
            assert "propuesta, no aplicada" in leido["texto"]  # pero sí quedó la propuesta
            print("(f) OK: paso crítico no se modifica solo; la propuesta queda en el historial")

            ok, lista = ejecutar("listar_procedimientos", {"estado": "vigente"}, plugin=p, nodo="mac")
            assert ok is True and "proc-simple" in {row["slug"] for row in lista}
            print("OK: listar_procedimientos lista los vigentes")
        finally:
            globals()["_PROCEDIMIENTOS_DIR"] = _PROCEDIMIENTOS_DIR_ORIG

    print("TODOS LOS TESTS DE herramientas_nucleo.py PASARON")
