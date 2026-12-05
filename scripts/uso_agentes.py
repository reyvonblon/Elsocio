#!/usr/bin/env python3
"""Consumo real de los tres bolsillos de El Socio, para el panel y la consola.

Tres bolsillos distintos, y confundirlos es lo que hace perder plata:

  1. `api_propia`  → LUI: la IA de El Socio trabajando sola contra la API de
     Anthropic (sales_agent.py, content_brain.py). Esto SÍ cuesta dólares.
     Sale de la tabla `agent_log`.
  2. `claude_code` → CLAUDE: esta sesión, Raymond hablando con Claude Code. Va por
     suscripción, así que el USD es EQUIVALENTE, no un cobro. Sale de los
     transcripts JSONL (lectura, nunca escritura).
  3. `antigravity` → plan de Antigravity vía el CLI `agy`. No toca el saldo de API.
     Sale de la tabla `agente_uso` que llena `socio_router.py`.

Cero datos inventados: si un bolsillo no tiene registros, se reporta en cero y se
dice que está vacío. Los precios viven en `contexto/precios_modelos.json` y están
marcados como estimación.
"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "el_socio.db"
PRECIOS_PATH = PROJECT_ROOT / "contexto" / "precios_modelos.json"
PRESUPUESTO_PATH = PROJECT_ROOT / "contexto" / "presupuesto_agentes.json"
# Lo que Raymond LEE en pantalla (app de Claude / Settings de Antigravity). Antigravity
# no deja consultar su cuota por fuera y casi todo su gasto ocurre dentro del IDE, así
# que para ese plan el número declarado manda y el panel dice de cuándo es.
DECLARADO_PATH = PROJECT_ROOT / "data" / "cupo_declarado.json"
# Cada vez que Raymond mira la app y dice el %, se guarda aquí junto con los tokens
# medidos en esa ventana. Con dos lecturas o más se despeja cuánto pesa Opus frente
# a Sonnet y cuál es el techo real: el panel se afina solo en vez de errar siempre
# igual. Antes sumaba Opus y Sonnet por igual y se desfasaba 8 puntos en media hora.
LECTURAS_PATH = PROJECT_ROOT / "data" / "lecturas_cupo.json"
# Claude Code guarda un JSONL por sesión, con el `usage` real de cada respuesta.
SESIONES_DIR = (Path.home() / ".claude" / "projects"
                / "-Users-raymondvonblon-Desktop-Proyectos-IA-El-Socio")
# El límite de 5 h es de la CUENTA, no del proyecto: cuenta lo que se gaste en
# cualquier carpeta. Por eso la ventana rodante mira todos los proyectos.
PROYECTOS_DIR = Path.home() / ".claude" / "projects"


def _precios() -> dict:
    try:
        return {k: v for k, v in json.loads(PRECIOS_PATH.read_text()).items()
                if not k.startswith("_")}
    except (OSError, json.JSONDecodeError):
        return {}


_CACHE: dict[str, tuple[float, object]] = {}
CACHE_PATH = PROJECT_ROOT / "data" / "uso_cache.json"


def _cache_disco() -> dict:
    try:
        return json.loads(CACHE_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _guardar_disco(clave: str, valor) -> None:
    """El hook del router corre en cada mensaje y no puede barrer 48 s de transcripts.
    Por eso el panel deja aquí lo ya calculado, y el hook solo lee."""
    try:
        datos = _cache_disco()
        datos[clave] = {"t": time.time(), "v": valor}
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = CACHE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(datos, ensure_ascii=False))
        tmp.replace(CACHE_PATH)
    except (OSError, TypeError, ValueError):
        pass


def leer_cache(clave: str, max_segundos: int = 300):
    """Lo último calculado, si no está rancio. Devuelve None si no sirve."""
    fila = _cache_disco().get(clave)
    if not fila or time.time() - float(fila.get("t") or 0) > max_segundos:
        return None
    return fila.get("v")


def _cacheado(clave: str, segundos: int, calcular, *, en_disco: bool = False):
    """Evita rehacer barridos caros en cada refresco del panel."""
    ahora = time.time()
    guardado = _CACHE.get(clave)
    if guardado and ahora - guardado[0] < segundos:
        return guardado[1]
    if en_disco:
        previo = leer_cache(clave, segundos)
        if previo is not None:
            _CACHE[clave] = (ahora, previo)
            return previo
    valor = calcular()
    _CACHE[clave] = (ahora, valor)
    if en_disco:
        _guardar_disco(clave, valor)
    return valor


def peso_de_modelo(modelo: str, pesos: dict) -> float:
    """'Gemini 4 Carbon (Medium)' → peso de Carbon. Lo que no se reconoce usa _default."""
    for clave, peso in pesos.items():
        if clave != "_default" and clave.lower() in (modelo or "").lower():
            return float(peso)
    return float(pesos.get("_default", 1.0))


def consumo_plan_antigravity(horas: int = 5) -> dict:
    """Consumo del plan en una ventana rodante, pesando cada modelo.

    Antigravity no expone la cuota por API, así que esto es una APROXIMACIÓN con
    los pesos de `presupuesto_agentes.json`. El número oficial vive en Settings
    de Antigravity; este sirve para no acercarse al corte a ciegas.
    """
    cfg = _presupuestos().get("antigravity") or {}
    pesos = cfg.get("pesos") or {"_default": 1.0}
    desde = (datetime.now() - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M:%S")
    filas = _filas(
        "SELECT modelo, SUM(tokens_total) tot FROM agente_uso WHERE fecha >= ? GROUP BY modelo",
        (desde,),
    )
    total = 0.0
    detalle = []
    for f in filas:
        peso = peso_de_modelo(f["modelo"], pesos)
        unidades = float(f["tot"] or 0) * peso
        total += unidades
        detalle.append({"modelo": f["modelo"], "tokens": int(f["tot"] or 0),
                        "peso": peso, "unidades": round(unidades)})
    return {"total": round(total), "horas": horas, "detalle": detalle}


def ventana_rodante(horas: int = 5) -> dict:
    """Tokens de Claude Code en las últimas `horas`, en TODOS los proyectos.

    Solo abre archivos tocados dentro de la ventana (mtime), para que el panel
    pueda refrescar cada minuto sin releer gigas de transcripts.
    """
    if not PROYECTOS_DIR.is_dir():
        return {"total": 0, "por_modelo": {}, "horas": horas}
    corte = datetime.now().astimezone() - timedelta(hours=horas)
    limite_mtime = corte.timestamp() - 60
    total = 0
    por_modelo: dict[str, int] = {}
    serie: list[tuple[float, int]] = []  # (epoch, tokens) para proyectar la recuperación
    for archivo in PROYECTOS_DIR.glob("*/*.jsonl"):
        try:
            if archivo.stat().st_mtime < limite_mtime:
                continue
            lineas = archivo.read_text(errors="ignore").splitlines()
        except OSError:
            continue
        for linea in lineas:
            if '"usage"' not in linea:
                continue
            try:
                d = json.loads(linea)
            except json.JSONDecodeError:
                continue
            ts = _fecha(d.get("timestamp"))
            if not ts or ts < corte:
                continue
            msg = d.get("message") or {}
            uso = msg.get("usage") if isinstance(msg, dict) else None
            if not isinstance(uso, dict):
                continue
            modelo = str(msg.get("model") or "")
            if modelo.startswith("<"):
                continue
            tok = (int(uso.get("input_tokens") or 0)
                   + int(uso.get("cache_creation_input_tokens") or 0)
                   + int(uso.get("output_tokens") or 0))
            total += tok
            por_modelo[modelo] = por_modelo.get(modelo, 0) + tok
            serie.append((ts.timestamp(), tok))
    serie.sort()
    return {"total": total, "por_modelo": por_modelo, "horas": horas, "serie": serie}


def cortes_de_cupo(limite: int = 6) -> list[dict]:
    """Las veces REALES que Claude Code se quedó sin cupo (429 en el transcript)."""
    if not PROYECTOS_DIR.is_dir():
        return []
    vistos: dict[str, dict] = {}
    for archivo in PROYECTOS_DIR.glob("*/*.jsonl"):
        try:
            lineas = archivo.read_text(errors="ignore").splitlines()
        except OSError:
            continue
        for linea in lineas:
            if '"quotaLimits"' not in linea:
                continue
            try:
                d = json.loads(linea)
            except json.JSONDecodeError:
                continue
            q = d.get("quotaLimits") or {}
            if not isinstance(q, dict) or q.get("status") != "rejected":
                continue
            ts = _fecha(d.get("timestamp"))
            if not ts:
                continue
            clave = ts.strftime("%Y-%m-%d %H:%M")
            vistos[clave] = {"cuando": clave, "tipo": q.get("rateLimitType") or ""}
    return sorted(vistos.values(), key=lambda r: r["cuando"], reverse=True)[:limite]


AGY_BIN = Path.home() / ".local" / "bin" / "agy"


def cupo_antigravity() -> dict:
    """Cuota REAL de Antigravity, preguntándosela al CLI (`agy usage --json`).

    Nada declarado a mano: el CLI devuelve `remaining_fraction` y la hora exacta de
    reinicio de cada cubeta. Son cuatro: semanal y 5 h, para el grupo Gemini y para
    el grupo Claude/GPT. **El que suele morder es el semanal.**
    """
    if not AGY_BIN.is_file():
        return {"ok": False, "motivo": "falta el CLI agy", "cubetas": []}
    try:
        proc = subprocess.run([str(AGY_BIN), "usage", "--json"], capture_output=True,
                              text=True, timeout=45)
        datos = json.loads((proc.stdout or "").strip() or "{}")
    except (subprocess.SubprocessError, OSError, json.JSONDecodeError):
        return {"ok": False, "motivo": "agy usage no respondió", "cubetas": []}

    cubetas = []
    for grupo in ((datos.get("command") or {}).get("data") or {}).get("groups") or []:
        for b in grupo.get("buckets") or []:
            cubetas.append({
                "id": b.get("id", ""), "grupo": grupo.get("name", ""),
                "ventana": b.get("window", ""),
                "queda": round(float(b.get("remaining_fraction") or 0) * 100, 1),
                "desactivada": bool(b.get("disabled")),
                "reset": b.get("reset_time", ""),
                "texto": b.get("description", ""),
            })
    return {"ok": bool(cubetas), "motivo": "", "cubetas": cubetas,
            "leido": datetime.now().strftime("%H:%M")}


def _reset_legible(iso: str) -> str:
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone()
    except ValueError:
        return ""
    faltan = t - datetime.now().astimezone()
    horas = int(faltan.total_seconds() // 3600)
    if horas >= 24:
        return f"en {horas // 24}d {horas % 24}h"
    if horas >= 1:
        return f"en {horas}h"
    return "en menos de 1 h"


def lecturas() -> list[dict]:
    try:
        return json.loads(LECTURAS_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return []


def ancla(ventana_horas: int) -> dict | None:
    """La última vez que Raymond MIRÓ la app, con los tokens medidos en ese momento.

    Por qué un ancla y no un cálculo: se intentó despejar el techo y el peso de Opus
    por mínimos cuadrados y el sistema salió imposible. Entre las 01:46 y las 02:04
    Sonnet no se movió y Opus subió 118k tokens, pero la app saltó de 53% a 62%. Esos
    9 puntos no están en el disco: el límite de 5 h es de la CUENTA y cuenta también
    lo que se gasta fuera de Claude Code (la app, la web), que no deja transcript aquí.

    Así que el panel no adivina el porcentaje: parte del último número real y le suma
    solo lo que sí puede ver, diciendo de cuándo es el ancla.
    """
    datos = [l for l in lecturas() if l.get("ventana") == ventana_horas]
    if not datos:
        return None
    ultima = datos[-1]
    return {"pct": float(ultima["pct"]),
            "medido": float(ultima.get("opus", 0)) + float(ultima.get("resto", 0)),
            "cuando": ultima.get("cuando", "")}


def total_ponderado(por_modelo: dict, peso_opus: float) -> float:
    """Opus cuesta más cupo que Sonnet; sumarlos por igual es lo que desfasaba el panel."""
    opus = sum(v for k, v in por_modelo.items() if "opus" in k.lower())
    resto = sum(v for k, v in por_modelo.items() if "opus" not in k.lower())
    return opus * peso_opus + resto


def declarado() -> dict:
    try:
        return json.loads(DECLARADO_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def anillo_antigravity(cupo: dict | None = None, *, cubeta: str = "gemini-weekly",
                       bolsillo: str = "antigravity", corto: str = "Antigravity semana",
                       horas: int = 168) -> dict:
    """Un medidor de Antigravity, en vivo desde `agy usage`. El que suele morder es
    el semanal de Gemini; el de 5 h se vacía y se recupera varias veces al día."""
    cupo = cupo if cupo is not None else cupo_antigravity()
    b = next((c for c in cupo["cubetas"] if c["id"] == cubeta), None)
    queda = float(b["queda"]) if b else 0.0
    return {"bolsillo": bolsillo, "corto": corto,
            "etiqueta": f"Antigravity · {'semana' if horas > 24 else '5 h'} (Gemini)",
            "unidad": "pct", "usado": round(100 - queda, 1), "tope": 100,
            "porcentaje": round(100 - queda, 1), "queda": round(queda, 1),
            "porcentaje_dibujo": round(queda, 1), "restante": queda, "horas": horas,
            "reset": _reset_legible(b["reset"]) if b else "",
            "sin_tope": not b, "pasado": False, "cobra": False, "en_vivo": bool(b),
            "anclado": False}


def _presupuestos() -> dict:
    """Cupo DIARIO que fijó Raymond. Nadie publica el límite real en el Mac, así
    que los anillos se llenan contra esto y el panel lo dice con todas las letras."""
    try:
        return {k: v for k, v in json.loads(PRESUPUESTO_PATH.read_text()).items()
                if not k.startswith("_")}
    except (OSError, json.JSONDecodeError):
        return {}


def _aplicar_ancla(anillo: dict, ventana_horas: int, medido_ahora: float) -> dict:
    """Convierte un anillo medido en uno anclado a la última lectura real."""
    a = ancla(ventana_horas)
    if not a or anillo["tope"] <= 0:
        anillo["anclado"] = False
        return anillo
    gastado_desde = max(0.0, medido_ahora - a["medido"])
    pct = min(100.0, a["pct"] + gastado_desde / anillo["tope"] * 100)
    anillo.update({
        "porcentaje": round(pct, 1),
        "queda": round(max(0.0, 100 - pct), 1),
        "porcentaje_dibujo": round(max(0.0, 100 - pct), 1),
        "anclado": True,
        "leido": a["cuando"],
        "pct_leido": a["pct"],
        "sumado": round(gastado_desde / anillo["tope"] * 100, 1),
    })
    return anillo


def _anillos(bolsillos: list[dict], ventana: dict | None = None) -> list[dict]:
    """Un anillo por bolsillo, estilo anillos de actividad: cuánto del cupo va gastado."""
    presu = _presupuestos()
    salida = []
    for b in bolsillos:
        cfg = presu.get(b["bolsillo"]) or {}
        unidad = cfg.get("unidad", "tokens")
        horas = int(cfg.get("ventana_horas") or 24)
        tope = float(cfg.get("techo") or 0)
        if b["bolsillo"] == "claude_code" and ventana is not None:
            usado = float(ventana["total"])
        elif unidad == "plan":
            usado = float(consumo_plan_antigravity(horas)["total"])
        elif unidad == "usd":
            usado = float(b.get("costo_hoy_usd", 0))
        else:
            usado = float(b["total_hoy"])
        pct = round(usado / tope * 100, 1) if tope > 0 else 0.0
        queda = round(max(0.0, 100.0 - pct), 1)
        salida.append({
            "bolsillo": b["bolsillo"],
            "etiqueta": b["etiqueta"],
            "corto": b.get("corto", b["etiqueta"]),
            "unidad": unidad,
            "usado": usado,
            "tope": tope,
            "porcentaje": pct,          # gastado
            "queda": queda,             # lo que el anillo dibuja
            "horas": horas,
            "porcentaje_dibujo": queda,
            "restante": max(0.0, tope - usado),
            "pasado": pct > 100,
            "sin_tope": tope <= 0,
            "cobra": b["cobra"],
        })
    return salida


def _tarifa(modelo: str, precios: dict) -> dict:
    """Empareja 'claude-opus-5-20261101' con la entrada 'claude-opus-5'."""
    modelo = (modelo or "").strip().lower()
    mejor = {}
    for clave, tarifa in precios.items():
        if modelo.startswith(clave) and len(clave) > len(mejor.get("_clave", "")):
            mejor = {**tarifa, "_clave": clave}
    return mejor


def _costo(modelo: str, entrada: int, salida: int, cache_lectura: int,
           precios: dict) -> float:
    t = _tarifa(modelo, precios)
    if not t:
        return 0.0
    return round(
        entrada / 1e6 * t.get("entrada", 0.0)
        + salida / 1e6 * t.get("salida", 0.0)
        + cache_lectura / 1e6 * t.get("cache_lectura", 0.0),
        4,
    )


def uso_claude_code(dias: int = 7) -> dict:
    """Lee los transcripts de Claude Code. Solo lectura, tolerante a líneas rotas."""
    precios = _precios()
    desde = datetime.now().astimezone() - timedelta(days=dias)
    hoy = datetime.now().astimezone().date()
    por_modelo: dict[str, dict] = {}
    sesion_actual: dict = {}
    archivos = sorted(SESIONES_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime,
                      reverse=True) if SESIONES_DIR.is_dir() else []
    ultima = archivos[0].stem if archivos else ""

    for archivo in archivos:
        try:
            lineas = archivo.read_text(errors="ignore").splitlines()
        except OSError:
            continue
        for linea in lineas:
            if '"usage"' not in linea:
                continue
            try:
                d = json.loads(linea)
            except json.JSONDecodeError:
                continue
            msg = d.get("message") or {}
            uso = msg.get("usage") if isinstance(msg, dict) else None
            if not isinstance(uso, dict):
                continue
            ts = _fecha(d.get("timestamp"))
            if ts and ts < desde:
                continue
            modelo = (msg.get("model") or "desconocido").strip()
            # "<synthetic>" son respuestas que el propio Claude Code fabrica
            # (avisos, reintentos): no consumen modelo y ensucian el panel.
            if modelo.startswith("<"):
                continue
            ent = int(uso.get("input_tokens") or 0)
            sal = int(uso.get("output_tokens") or 0)
            cre = int(uso.get("cache_creation_input_tokens") or 0)
            lec = int(uso.get("cache_read_input_tokens") or 0)
            # La creación de caché se cobra como entrada; la lectura va aparte.
            costo = _costo(modelo, ent + cre, sal, lec, precios)
            fila = por_modelo.setdefault(modelo, {
                "modelo": modelo, "llamadas": 0, "entrada": 0, "salida": 0,
                "cache": 0, "total": 0, "costo_equiv_usd": 0.0, "hoy_total": 0})
            fila["llamadas"] += 1
            fila["entrada"] += ent + cre
            fila["salida"] += sal
            fila["cache"] += lec
            fila["total"] += ent + cre + sal
            fila["costo_equiv_usd"] = round(fila["costo_equiv_usd"] + costo, 4)
            if ts and ts.date() == hoy:
                fila["hoy_total"] += ent + cre + sal
            if archivo.stem == ultima:
                s = sesion_actual.setdefault(
                    "sesion", {"id": ultima, "llamadas": 0, "total": 0,
                               "salida": 0, "costo_equiv_usd": 0.0})
                s["llamadas"] += 1
                s["total"] += ent + cre + sal
                s["salida"] += sal
                s["costo_equiv_usd"] = round(s["costo_equiv_usd"] + costo, 4)

    modelos = sorted(por_modelo.values(), key=lambda f: f["total"], reverse=True)
    return {
        "bolsillo": "claude_code",
        "etiqueta": "Claude (esta sesión)",
        "corto": "Claude",
        "cobra": False,
        "nota": "Tu sesión conmigo. Va por suscripción: el USD es equivalente, no un cobro.",
        "modelos": modelos,
        "total_tokens": sum(f["total"] for f in modelos),
        "total_hoy": sum(f["hoy_total"] for f in modelos),
        "costo_equiv_usd": round(sum(f["costo_equiv_usd"] for f in modelos), 2),
        "costo_hoy_usd": 0.0,
        "conversacion_actual": sesion_actual.get("sesion") or {},
        "vacio": not modelos,
    }


def _fecha(valor) -> datetime | None:
    if not valor:
        return None
    try:
        return datetime.fromisoformat(str(valor).replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None


def _filas(sql: str, params: tuple) -> list[dict]:
    if not DB_PATH.is_file():
        return []
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, params).fetchall()]
    except sqlite3.Error:
        return []
    finally:
        con.close()


def uso_antigravity(dias: int = 7) -> dict:
    desde = (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d 00:00:00")
    hoy = datetime.now().strftime("%Y-%m-%d")
    filas = _filas(
        """SELECT modelo, COUNT(*) llamadas, SUM(tokens_entrada) entrada,
                  SUM(tokens_salida) salida, SUM(tokens_cache) cache,
                  SUM(tokens_total) total, SUM(segundos) segundos,
                  SUM(CASE WHEN estado<>'SUCCESS' THEN 1 ELSE 0 END) fallos,
                  SUM(CASE WHEN substr(fecha,1,10)=? THEN tokens_total ELSE 0 END) hoy_total
           FROM agente_uso WHERE fecha >= ?
           GROUP BY modelo ORDER BY total DESC""",
        (hoy, desde),
    )
    for f in filas:
        f["costo_equiv_usd"] = 0.0
    return {
        "bolsillo": "antigravity",
        "etiqueta": "Antigravity (agy)",
        "corto": "Antigravity",
        "cobra": False,
        "nota": "Sale del plan de Antigravity. No toca el saldo de API.",
        "modelos": filas,
        "total_tokens": sum(int(f["total"] or 0) for f in filas),
        "total_hoy": sum(int(f["hoy_total"] or 0) for f in filas),
        "costo_equiv_usd": 0.0,
        "costo_hoy_usd": 0.0,
        "fallos": sum(int(f["fallos"] or 0) for f in filas),
        "vacio": not filas,
    }


def uso_api_propia(dias: int = 7) -> dict:
    """El único bolsillo que gasta dinero real: `agent_log`."""
    desde = (datetime.now() - timedelta(days=dias)).strftime("%Y-%m-%d 00:00:00")
    hoy = datetime.now().strftime("%Y-%m-%d")
    filas = _filas(
        """SELECT modelo, COUNT(*) llamadas,
                  SUM(COALESCE(tokens_entrada,0)+COALESCE(tokens_cache_creacion,0)) entrada,
                  SUM(COALESCE(tokens_salida,0)) salida,
                  SUM(COALESCE(tokens_cache_lectura,0)) cache,
                  SUM(COALESCE(tokens_entrada,0)+COALESCE(tokens_cache_creacion,0)
                      +COALESCE(tokens_salida,0)) total,
                  SUM(COALESCE(costo_usd,0)) costo,
                  SUM(CASE WHEN substr(fecha,1,10)=? THEN COALESCE(costo_usd,0) ELSE 0 END) costo_hoy,
                  SUM(CASE WHEN substr(fecha,1,10)=?
                           THEN COALESCE(tokens_entrada,0)+COALESCE(tokens_salida,0)
                           ELSE 0 END) hoy_total
           FROM agent_log
           WHERE fecha >= ? AND modelo LIKE 'claude%'
           GROUP BY modelo ORDER BY costo DESC""",
        (hoy, hoy, desde),
    )
    precios = _precios()
    for f in filas:
        # Si una fila vieja quedó sin costo guardado, se recalcula con la tarifa.
        if not f.get("costo"):
            f["costo"] = _costo(f["modelo"], int(f["entrada"] or 0),
                                int(f["salida"] or 0), int(f["cache"] or 0), precios)
        f["costo_equiv_usd"] = round(float(f["costo"] or 0), 4)
    return {
        "bolsillo": "api_propia",
        "etiqueta": "Lui (API de Anthropic)",
        "corto": "Lui",
        "cobra": True,
        "nota": "Lui trabajando solo. Esto sí descuenta dólares del saldo.",
        "modelos": filas,
        "total_tokens": sum(int(f["total"] or 0) for f in filas),
        "total_hoy": sum(int(f["hoy_total"] or 0) for f in filas),
        "costo_equiv_usd": round(sum(float(f["costo_equiv_usd"]) for f in filas), 4),
        "costo_hoy_usd": round(sum(float(f.get("costo_hoy") or 0) for f in filas), 4),
        "vacio": not filas,
    }


def _hhmm(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).strftime("%I:%M %p").lstrip("0").lower()


def anillo_semana() -> dict:
    """El segundo medidor de Claude: el tope SEMANAL, que es otro contador aparte
    de la ventana de 5 h. Son dos límites distintos y confundirlos despista."""
    cfg = _presupuestos().get("claude_semana") or {}
    techo = float(cfg.get("techo") or 0)
    v = _cacheado("ventana168h", 900, lambda: ventana_rodante(168), en_disco=True)
    usado = float(v["total"])
    pct = round(usado / techo * 100, 1) if techo > 0 else 0.0
    base = {"bolsillo": "claude_semana", "etiqueta": "Claude · semana", "corto": "Claude semana",
            "unidad": "tokens", "usado": usado, "tope": techo,
            "porcentaje": pct, "queda": round(max(0.0, 100.0 - pct), 1),
            "porcentaje_dibujo": round(max(0.0, 100.0 - pct), 1),
            "restante": max(0.0, techo - usado), "horas": 168,
            "sin_tope": techo <= 0, "pasado": pct > 100, "cobra": False}
    return _aplicar_ancla(base, 168, usado)


def proyeccion(ventana: dict) -> dict:
    """¿Hasta cuándo alcanza y cuándo vuelve el cupo? En horas de reloj, no en %.

    El cupo de 5 h no se 'resetea' a una hora fija: es una ventana que corre. Lo
    que gastaste hace 5 h se te devuelve solo. Con la línea de tiempo real se
    puede decir a qué hora vuelves a tener la mitad y a qué hora está lleno.
    """
    cfg = _presupuestos().get("claude_code") or {}
    techo = float(cfg.get("techo") or 0)
    horas = int(cfg.get("ventana_horas") or 5)
    serie = ventana.get("serie") or []
    ahora = time.time()
    gastado = float(ventana["total"])
    restante = max(0.0, techo - gastado)
    ritmo_h = _cacheado("ventana1h", 90, lambda: ventana_rodante(1))["total"]

    def gasto_en(futuro: float) -> float:
        """Cuánto seguiría contando la ventana en ese momento si no gastas más."""
        desde = futuro - horas * 3600
        return sum(tok for t, tok in serie if t >= desde)

    mitad_a = lleno_a = None
    for minutos in range(0, horas * 60 + 10, 10):
        f = ahora + minutos * 60
        g = gasto_en(f)
        if mitad_a is None and g <= techo * 0.5:
            mitad_a = f
        if g <= techo * 0.05:
            lleno_a = f
            break
    if lleno_a is None and serie:
        lleno_a = serie[-1][0] + horas * 3600

    agota_a = ahora + (restante / ritmo_h * 3600) if ritmo_h > 0 and restante > 0 else None
    # La app dice la hora EXACTA de reinicio (ej. 4:30 a.m.) y manda sobre cualquier
    # cálculo de ventana rodante: el límite de 5 h se restablece a hora fija.
    fijo = str(cfg.get("reinicio") or "").strip()
    if fijo and ":" in fijo:
        try:
            hh, mm = (int(x) for x in fijo.split(":")[:2])
            hoy = datetime.now().replace(hour=hh, minute=mm, second=0, microsecond=0)
            if hoy.timestamp() <= ahora:
                hoy = hoy + timedelta(days=1)
            lleno_a = hoy.timestamp()
        except ValueError:
            pass
    return {
        "gastado": int(gastado), "techo": int(techo), "restante": int(restante),
        "ritmo_hora": int(ritmo_h),
        "agota_a": _hhmm(agota_a) if agota_a else None,
        "minutos_restantes": int(restante / ritmo_h * 60) if ritmo_h > 0 else None,
        "mitad_a": _hhmm(mitad_a) if mitad_a else None,
        "reinicio_fijo": bool(fijo),
        "lleno_a": _hhmm(lleno_a) if lleno_a else None,
        "parado": ritmo_h <= 0,
    }


def consejos(ventana: dict, proy: dict, bolsillos: list[dict], anillos: list[dict]) -> list[str]:
    """Sugerencias con NÚMEROS de Raymond, no consejos genéricos de manual."""
    out: list[str] = []
    por_modelo = ventana.get("por_modelo") or {}
    total = sum(por_modelo.values()) or 1
    opus = sum(v for k, v in por_modelo.items() if "opus" in k)
    pct_opus = round(opus / total * 100)
    claude_a = next((a for a in anillos if a["bolsillo"] == "claude_code"), None)
    agy_a = next((a for a in anillos if a["bolsillo"] == "antigravity"), None)
    api_a = next((b for b in bolsillos if b["bolsillo"] == "api_propia"), None)

    if claude_a and claude_a["queda"] <= 25:
        out.append(f"Te queda poco cupo ({claude_a['queda']:.0f}%). Si no es urgente, "
                   f"para un rato: a las {proy['lleno_a']} lo tienes completo otra vez.")
    if pct_opus >= 55 and opus > 0:
        ahorro = round(opus * 0.6 / 1e6, 1)
        out.append(f"El {pct_opus}% del cupo se fue en Opus. Si las lecturas y búsquedas "
                   f"las hiciera Sonnet o Antigravity, recuperarías como {ahorro}M de tokens.")
    cupo_agy = _cacheado("cupo_agy", 120, cupo_antigravity, en_disco=True)
    tercero = next((c for c in cupo_agy["cubetas"] if c["id"] == "3p-weekly"), None)
    agy_claude = tercero["queda"] if tercero else None
    if agy_a and not agy_a.get("sin_tope"):
        if agy_a["queda"] <= 15:
            out.append(f"A Antigravity le queda {agy_a['queda']:.0f}% de la SEMANA "
                       f"({agy_a.get('reset') or 'sin fecha de reinicio'}). No es la salida "
                       f"fácil: guárdalo para una tarea grande, no para preguntas sueltas.")
        elif claude_a and claude_a["queda"] <= 40:
            out.append(f"Antigravity tiene {agy_a['queda']:.0f}% de su semana libre y a mí me "
                       f"queda {claude_a['queda']:.0f}%. Mándale las lecturas y los resúmenes: "
                       f"python3 scripts/socio_router.py \"la tarea\" --delegar")
    if agy_claude is not None and agy_claude <= 0:
        out.append("Los modelos Claude dentro de Antigravity están en 0% esta semana: "
                   "por ahí no hay nada que rascar hasta que reinicien.")
    if proy.get("minutos_restantes") is not None and proy["minutos_restantes"] < 45 \
            and not proy["parado"]:
        out.append(f"Al ritmo de ahora el cupo se acaba cerca de las {proy['agota_a']}. "
                   f"Lo que no sea urgente, déjalo para después de las {proy['mitad_a']}.")
    if proy.get("parado"):
        out.append("Ahora mismo no se está gastando nada: el cupo se está recuperando solo.")
    if not out:
        out.append("Vas bien de cupo. Nada que optimizar ahora mismo.")
    return out


def _ritmo(ventana: dict, claude: dict) -> dict:
    """A este ritmo, ¿cuánto falta para el corte? Mide la ÚLTIMA hora, no la media
    de las cinco: lo que importa es el ritmo al que se va ahora mismo."""
    cfg = _presupuestos().get("claude_code") or {}
    techo = float(cfg.get("techo") or 0)
    ultima_hora = _cacheado("ventana1h", 90, lambda: ventana_rodante(1))["total"]
    restante = max(0.0, techo - float(ventana["total"]))
    if ultima_hora <= 0 or techo <= 0:
        return {"tokens_hora": int(ultima_hora), "restante": int(restante),
                "minutos": None, "nota": "sin ritmo medible en la última hora"}
    minutos = int(restante / ultima_hora * 60)
    return {"tokens_hora": int(ultima_hora), "restante": int(restante),
            "minutos": minutos,
            "nota": f"a {int(ultima_hora):,} tok/h quedan ~{minutos} min de cupo".replace(",", ".")}


def resumen(dias: int = 7) -> dict:
    bolsillos = [_cacheado(f"cc{dias}", 90, lambda: uso_claude_code(dias)),
                 uso_antigravity(dias), uso_api_propia(dias)]
    ventana = _cacheado("ventana5h", 90, lambda: ventana_rodante(5))
    cortes = _cacheado("cortes", 1800, cortes_de_cupo)
    anil = _anillos(bolsillos, ventana)
    for a in anil:
        if a["bolsillo"] == "claude_code":
            _aplicar_ancla(a, 5, float(ventana["total"]))
    anil.insert(1, anillo_semana())
    cupo_agy = _cacheado("cupo_agy", 120, cupo_antigravity, en_disco=True)
    anil = [a for a in anil if a["bolsillo"] in ("claude_code", "claude_semana")]
    anil.append(anillo_antigravity(cupo_agy, cubeta="gemini-5h",
                                   bolsillo="antigravity_5h",
                                   corto="Antigravity 5 h", horas=5))
    anil.append(anillo_antigravity(cupo_agy))
    proy = proyeccion(ventana)
    total = sum(b["total_tokens"] for b in bolsillos) or 1
    for b in bolsillos:
        b["porcentaje"] = round(b["total_tokens"] / total * 100, 1)
    ultimas = _filas(
        """SELECT fecha, modelo, categoria, tokens_total, round(segundos,1) segundos,
                  estado, substr(tarea,1,90) tarea
           FROM agente_uso ORDER BY id DESC LIMIT 12""", ()
    )
    return {
        "generado": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "dias": dias,
        "bolsillos": bolsillos,
        "anillos": anil,
        "plan_antigravity": consumo_plan_antigravity(5),
        "cupo_antigravity": cupo_agy,
        "ritmo": _ritmo(ventana, bolsillos[0]),
        "proyeccion": proy,
        "consejos": consejos(ventana, proy, bolsillos, anil),
        "cache_escrito": _guardar_disco("resumen_hook",
                                        {"anillos": anil, "proyeccion": proy}) or True,
        "ventana_5h": {k: v for k, v in ventana.items() if k != "serie"},
        "cortes": cortes,
        "presupuesto_es_tuyo": True,
        "gasto_real_usd": next(b["costo_equiv_usd"] for b in bolsillos
                               if b["bolsillo"] == "api_propia"),
        "ultimas_delegaciones": ultimas,
        "precios_son_estimacion": True,
    }


def main() -> int:
    dias = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 7
    if "--json" in sys.argv:
        print(json.dumps(resumen(dias), ensure_ascii=False, indent=1))
        return 0
    r = resumen(dias)
    print(f"\nUso de agentes · últimos {dias} días · {r['generado']}\n")
    for b in r["bolsillos"]:
        marca = "💵" if b["cobra"] else "  "
        print(f"{marca} {b['etiqueta']:<26} {b['total_tokens']:>12,} tok "
              f"({b['porcentaje']:>5}%)  USD {b['costo_equiv_usd']:>8.4f}"
              f"{'' if b['cobra'] else ' equiv.'}")
        for m in b["modelos"][:4]:
            print(f"     · {(m['modelo'] or '-')[:34]:<34}{int(m['total'] or 0):>12,} tok")
        if b["vacio"]:
            print("     · sin registros todavía")
    print(f"\n  Gasto REAL de saldo (API propia): USD {r['gasto_real_usd']:.4f}")
    print("  Precios: estimación de data/precios_modelos.json\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
