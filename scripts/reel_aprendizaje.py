#!/usr/bin/env python3
"""Cruza lo que se publicó con lo que midió Meta, y dice qué eje está funcionando.

    python3 scripts/reel_aprendizaje.py            # el informe
    python3 scripts/reel_aprendizaje.py --json     # lo mismo para otro programa

Esto es el §3 y el §5 de `contexto/ciclo-insights.md` puestos en código, y el puente que
faltaba: `reels_log.md` sabe con qué PLAN se hizo cada reel, `content_metrics` sabe cómo le
fue, y hasta ahora nada los juntaba. La columna `Pieza` del registro es la llave.

LO IMPORTANTE, Y VA PRIMERO: esto **no mueve nada todavía**, a propósito.

Con el alcance actual (3 personas por pieza) cualquier porcentaje es 0/3 o 1/3. Un motor que
"aprenda" de eso no aprende: fija ruido, y lo fija con confianza. Y hay un peligro peor y menos
obvio: optimizar PELEA con la regla anti-repetición. Si el motor descubre que datos+pausado
convierte mejor, va a querer hacer eso siempre — que es exactamente el "todos los reels salen
iguales" volviendo por la puerta de delante. Por eso:

  - La cuota de `reel_plan.py` es una regla DURA. El aprendizaje nunca la pisa: como mucho
    desempata entre los planes que la cuota ya permitía.
  - Una dimensión no mueve su peso hasta tener MUESTRA_MINIMA reels medidos a 7 días con
    ALCANCE_MINIMO cada uno. Por debajo de eso, este archivo informa y se calla.
  - La cuota de exploración del §5 (una de cada cuatro piezas va a propósito a lo que NO es el
    ganador actual) no se quita nunca, ni cuando haya muestra de sobra.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import database
import reel_plan

# Las tres guardas del §5, en números.
MUESTRA_MINIMA = 5        # reels medidos a 7 días por valor de eje
ALCANCE_MINIMO = 150      # por debajo de esto una ratio no significa nada
EXPLORACION = 0.25        # una de cada cuatro va a propósito a lo que no gana

# Qué corrige cada señal (§3). Separadas, porque un puntaje global no dice qué arreglar.
SENALES = {
    # Cuánto aguantan viendo: corrige todo lo que decide si se quedan en los primeros segundos.
    "retencion": ("el GANCHO, el RITMO y lo que se VE",
                  ("gancho", "ritmo", "visual", "estructura", "narrador")),
    # Guardar y compartir es intención, no entretenimiento: corrige de qué se está hablando.
    "intencion": ("el TEMA", ("formato", "publico")),
    # Visitas al perfil: el único indicio de intención de compra, y el único que corrige el
    # cierre. Meta NO lo da por pieza (es métrica de cuenta y por día), así que hoy vale None
    # y el eje `cierre` no tiene con qué aprender. Se deja escrito para no fingir que sí.
    "visitas_perfil": ("el CIERRE", ("cierre",)),
}


def _metrica_util(pieza_id: int) -> dict | None:
    """La ventana de 7 días si existe; si no, la de 24 h marcada como temprana."""
    todas = database.metricas_de(int(pieza_id)) or []
    por_ventana = {m["ventana"]: m for m in todas if isinstance(m, dict)}
    if "7d" in por_ventana:
        return {**por_ventana["7d"], "definitiva": True}
    if "24h" in por_ventana:
        return {**por_ventana["24h"], "definitiva": False}
    return None


def reunir() -> list[dict]:
    """Un registro por reel que tenga plan Y métricas. Lo que falte, no se inventa."""
    salida: list[dict] = []
    for fila in reel_plan.leer_log():
        pieza = fila.get("pieza", "—")
        if not pieza.isdigit():
            continue
        m = _metrica_util(int(pieza))
        if not m:
            continue
        alcance = int(m.get("alcance") or 0)
        guardados = int(m.get("guardados") or 0)
        compartidos = int(m.get("compartidos") or 0)
        salida.append({
            "n": fila["n"],
            "pieza": int(pieza),
            "plan": {c: fila[c] for c in reel_plan.CAMPOS},
            "nicho": fila.get("nicho", ""),
            "definitiva": m["definitiva"],
            "alcance": alcance,
            # §3: tres señales, tres cosas distintas que corregir.
            "retencion": (m.get("retencion_pct") if m.get("retencion_pct") is not None else None),
            "intencion": ((guardados + compartidos) / alcance) if alcance else None,
            # Las visitas al perfil son métrica de CUENTA y por día: Meta no las da por pieza.
            # Atribuirlas a un reel cuando ese día salieron varios sería inventar. Queda en None.
            "visitas_perfil": None,
        })
    return salida


def _normalizar(valores: list[float]) -> dict[int, float]:
    """Contra la mediana del propio ciclo, no contra números absolutos (§3).

    Una cuenta que crece hace ver mal a lo viejo sin que lo viejo fuera peor.
    """
    limpios = [v for v in valores if v is not None]
    if not limpios:
        return {}
    med = statistics.median(limpios)
    if med <= 0:
        return {}
    return {i: (v / med) for i, v in enumerate(valores) if v is not None}


def analizar(registros: list[dict] | None = None) -> dict:
    """Qué sabemos y qué todavía no. Nunca devuelve una preferencia sin muestra."""
    registros = reunir() if registros is None else registros
    medidos = [r for r in registros if r["definitiva"] and r["alcance"] >= ALCANCE_MINIMO]

    informe: dict = {
        "reels_con_plan_y_metricas": len(registros),
        "reels_que_cuentan": len(medidos),
        "muestra_minima": MUESTRA_MINIMA,
        "alcance_minimo": ALCANCE_MINIMO,
        "puede_decidir": False,
        "ejes": {},
        "faltan": [],
    }
    if not registros:
        informe["faltan"].append(
            "ningún reel tiene plan Y métricas todavía: hace falta publicar con el motor `socio` "
            "(la columna Pieza de reels_log.md es la llave) y dejar pasar 7 días sin archivar")
        return informe

    for senal, (_, ejes) in SENALES.items():
        norm = _normalizar([r[senal] for r in medidos])
        for eje in ejes:
            por_valor: dict[str, list[float]] = {}
            for i, r in enumerate(medidos):
                if i in norm:
                    por_valor.setdefault(r["plan"][eje], []).append(norm[i])
            for valor, puntos in por_valor.items():
                clave = f"{eje}={valor}"
                entrada = informe["ejes"].setdefault(clave, {"muestra": 0, "senales": {}})
                entrada["muestra"] = max(entrada["muestra"], len(puntos))
                entrada["senales"][senal] = round(statistics.mean(puntos), 3)
                entrada["con_muestra"] = len(puntos) >= MUESTRA_MINIMA

    con_muestra = [k for k, v in informe["ejes"].items() if v.get("con_muestra")]
    informe["puede_decidir"] = bool(con_muestra)
    if not con_muestra:
        faltan_reels = max(0, MUESTRA_MINIMA - len(medidos))
        informe["faltan"].append(
            f"ningún valor de ningún eje llega a {MUESTRA_MINIMA} reels medidos a 7 días con "
            f"alcance >= {ALCANCE_MINIMO}. Hoy cuentan {len(medidos)}. "
            f"Faltan al menos {faltan_reels} reels más, y sobre todo FALTA ALCANCE: "
            "con 3 personas por pieza ninguna de estas ratios significa nada todavía")
    return informe


def preferencias() -> dict[str, float]:
    """Desempate para `reel_plan`, SOLO si hay muestra. Vacío = el planificador decide solo.

    Devuelve `{"eje=valor": puntaje}` y nada más. No elimina valores ni toca la cuota: lo
    máximo que puede hacer es inclinar la elección entre planes que ya eran válidos, y solo
    en tres de cada cuatro reels (el otro es exploración, §5).
    """
    informe = analizar()
    if not informe["puede_decidir"]:
        return {}
    salida: dict[str, float] = {}
    for clave, datos in informe["ejes"].items():
        if not datos.get("con_muestra") or not datos["senales"]:
            continue
        salida[clave] = round(statistics.mean(datos["senales"].values()), 3)
    return salida


def informe_texto() -> str:
    inf = analizar()
    lineas = [
        "APRENDIZAJE DEL MOTOR DE REELS",
        "=" * 52,
        f"Reels con plan Y métricas: {inf['reels_con_plan_y_metricas']}",
        f"De esos, medidos a 7 días y con alcance >= {ALCANCE_MINIMO}: {inf['reels_que_cuentan']}",
        "",
    ]
    if inf["ejes"]:
        lineas.append("Señal por eje (1,00 = la mediana del propio ciclo):")
        for clave, d in sorted(inf["ejes"].items(), key=lambda kv: -max(kv[1]["senales"].values() or [0])):
            marca = "✓" if d.get("con_muestra") else f"sin muestra ({d['muestra']}/{MUESTRA_MINIMA})"
            senales = " · ".join(f"{k}={v:.2f}" for k, v in d["senales"].items())
            lineas.append(f"  {clave:34} {senales:30} [{marca}]")
        lineas.append("")
    for f in inf["faltan"]:
        lineas.append(f"PENDIENTE: {f}")
    lineas += [
        "",
        f"Decide algo hoy: {'SÍ' if inf['puede_decidir'] else 'NO'}.",
        "Aunque algún día diga SÍ, el aprendizaje solo DESEMPATA entre planes que la cuota de",
        f"reel_plan.py ya permitía, y {int(EXPLORACION * 100)}% de los reels van a propósito a lo que no gana.",
        "Optimizar sin esas dos reglas devuelve el problema original: todos los reels iguales.",
    ]
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Qué está aprendiendo el motor de reels de El Socio.")
    ap.add_argument("--json", action="store_true", help="Saca el informe como JSON.")
    args = ap.parse_args(argv)
    if args.json:
        print(json.dumps(analizar(), ensure_ascii=False, indent=2))
    else:
        print(informe_texto())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
