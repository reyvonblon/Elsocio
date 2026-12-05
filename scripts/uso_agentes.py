#!/usr/bin/env python3
"""Consumo real de los tres bolsillos de El Socio, para el panel y la consola.

Tres bolsillos distintos, y confundirlos es lo que hace perder plata:

  1. `api_propia`  → saldo de API de Raymond. Esto SÍ cuesta dólares de verdad.
     Sale de la tabla `agent_log` (sales_agent.py, content_brain.py).
  2. `claude_code` → la sesión de Lui. Va por suscripción: los tokens se cuentan
     para saber en qué se gastan, y el USD es EQUIVALENTE, no un cobro.
     Sale de los transcripts JSONL de Claude Code (lectura, nunca escritura).
  3. `antigravity` → plan de Antigravity vía el CLI `agy`. No toca el saldo de API.
     Sale de la tabla `agente_uso` que llena `socio_router.py`.

Cero datos inventados: si un bolsillo no tiene registros, se reporta en cero y se
dice que está vacío. Los precios viven en `contexto/precios_modelos.json` y están
marcados como estimación.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "el_socio.db"
PRECIOS_PATH = PROJECT_ROOT / "contexto" / "precios_modelos.json"
# Claude Code guarda un JSONL por sesión, con el `usage` real de cada respuesta.
SESIONES_DIR = (Path.home() / ".claude" / "projects"
                / "-Users-raymondvonblon-Desktop-Proyectos-IA-El-Socio")


def _precios() -> dict:
    try:
        return {k: v for k, v in json.loads(PRECIOS_PATH.read_text()).items()
                if not k.startswith("_")}
    except (OSError, json.JSONDecodeError):
        return {}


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
        "etiqueta": "Lui (Claude Code)",
        "cobra": False,
        "nota": "Va por suscripción: el USD es equivalente, no un cobro.",
        "modelos": modelos,
        "total_tokens": sum(f["total"] for f in modelos),
        "total_hoy": sum(f["hoy_total"] for f in modelos),
        "costo_equiv_usd": round(sum(f["costo_equiv_usd"] for f in modelos), 2),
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
        "cobra": False,
        "nota": "Sale del plan de Antigravity. No toca el saldo de API.",
        "modelos": filas,
        "total_tokens": sum(int(f["total"] or 0) for f in filas),
        "total_hoy": sum(int(f["hoy_total"] or 0) for f in filas),
        "costo_equiv_usd": 0.0,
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
        "etiqueta": "API propia (saldo real)",
        "cobra": True,
        "nota": "Esto sí descuenta dólares del saldo de Raymond.",
        "modelos": filas,
        "total_tokens": sum(int(f["total"] or 0) for f in filas),
        "total_hoy": sum(int(f["hoy_total"] or 0) for f in filas),
        "costo_equiv_usd": round(sum(float(f["costo_equiv_usd"]) for f in filas), 4),
        "costo_hoy_usd": round(sum(float(f.get("costo_hoy") or 0) for f in filas), 4),
        "vacio": not filas,
    }


def resumen(dias: int = 7) -> dict:
    bolsillos = [uso_claude_code(dias), uso_antigravity(dias), uso_api_propia(dias)]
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
