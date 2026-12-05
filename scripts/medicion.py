#!/usr/bin/env python3
"""Recolector de la medición diaria de El Socio. Solo lee: cero API, cero tokens, cero costo.

Raymond decidió el 2026-12-05 no mover presupuesto hasta ver si los arreglos del 4 y 5-dic
sirven de algo (ver `ESTADO.md`). Para que esa semana dé una lectura de verdad hay que guardar
los números TODOS los días, y eso no puede depender de que alguien se acuerde: el 3-dic el
latido se quedó descargado de `launchd` y se perdieron dos días enteros de datos, y los
`content_metrics` de las piezas viejas se capturaron una sola vez a mano.

Así que esto cuelga del latido (`socio_cerebro`, cada 15 min) y reescribe la fila de HOY cada
vez: idempotente, así que correr de más no ensucia nada y correr de menos solo pierde
precisión de la última hora, no el día.

Una trampa aprendida y codificada: **una fila de `account_metrics` capturada de madrugada es un
día a medias.** El 2-dic se capturó a las 10:01 (alcance 37) y el 5-dic a las 00:56 (alcance 4);
compararlas con las de la tarde da una caída que no existe. Cada fila guarda la hora de captura
y se marca `parcial` cuando no llegó a la tarde, y la lectura final las separa en vez de
promediarlas con las buenas.

Uso:
    python3 scripts/medicion.py                 # fila de hoy (lo que hace el latido)
    python3 scripts/medicion.py --lectura       # la lectura acumulada, para decidir
    python3 scripts/medicion.py --lectura --json
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import database  # noqa: E402

# La captura de `account_metrics` tiene que haber pasado de esta hora para que el día cuente
# como completo. Las buenas del histórico son de 16:18, 18:51, 18:58 y 18:54; las inservibles,
# de 10:01 y 00:56.
HORA_DIA_COMPLETO = 14

# La línea base del 4/5-dic, congelada aquí para que la lectura final no dependa de que alguien
# recuerde contra qué se comparaba (está también en ESTADO.md).
BASE = {
    "fecha": "2026-12-04",
    "contenido_usd": 0.4061,
    "contenido_piezas": 4,
    "contenido_usd_pieza": 0.1015,
    "contenido_llamadas": 8,
    "leads_es": 0,
    "leads_usa": 8,
    "cola_frio": 3,
    "ig_alcance": 4,
    "ig_seguidores": 7,
    "ig_comentarios": 0,
}

_DDL = """
CREATE TABLE IF NOT EXISTS medicion_diaria (
    fecha TEXT PRIMARY KEY,
    contenido_usd REAL, contenido_piezas INTEGER, contenido_llamadas INTEGER,
    contenido_bloqueos INTEGER, contenido_cortes INTEGER,
    leads_es INTEGER, leads_usa INTEGER, leads_co INTEGER,
    cola_frio INTEGER, correos_enviados INTEGER, correos_destinatarios INTEGER,
    correos_duplicados INTEGER, respuestas_reales INTEGER,
    ig_alcance INTEGER, ig_visitas_perfil INTEGER, ig_seguidores INTEGER,
    ig_hora_captura INTEGER, ig_parcial INTEGER,
    ig_publicadas INTEGER,
    ig_likes_acum INTEGER, ig_guardados_acum INTEGER,
    ig_compartidos_acum INTEGER, ig_comentarios_acum INTEGER,
    actualizado TEXT
)
"""


def _uno(conn, sql: str, params: tuple = ()) -> float:
    fila = conn.execute(sql, params).fetchone()
    valor = fila[0] if fila else None
    return 0 if valor is None else valor


def snapshot(fecha: str | None = None) -> dict[str, object]:
    """Guarda (o reescribe) la fila del día. Pura lectura de lo que ya está en la BD."""
    if not database.DB_PATH.exists():
        return {"ok": False, "motivo": "sin_base"}
    dia = fecha or date.today().isoformat()
    with database._conn() as conn:
        conn.execute(_DDL)

        # --- contenido: lo que costó y lo que salió
        usd = _uno(conn, "SELECT ROUND(SUM(costo_usd),6) FROM agent_log "
                         "WHERE herramienta LIKE 'content_brain%' AND date(fecha)=?", (dia,))
        piezas = _uno(conn, "SELECT COUNT(*) FROM agent_log "
                            "WHERE herramienta='content_brain_pieza' AND date(fecha)=?", (dia,))
        llamadas = _uno(conn, "SELECT COUNT(*) FROM agent_log "
                              "WHERE herramienta='content_brain_plan_api' AND date(fecha)=?", (dia,))
        bloqueos = _uno(conn, "SELECT COUNT(*) FROM agent_log "
                              "WHERE herramienta='content_brain_bloqueado' AND date(fecha)=?", (dia,))
        cortes = _uno(conn, "SELECT COUNT(*) FROM agent_log "
                            "WHERE resultado='stop=max_tokens' AND date(fecha)=?", (dia,))

        # --- correo: leads nuevos por mercado, cola, envíos y respuestas de PERSONAS
        def leads(mercado: str) -> int:
            return int(_uno(conn, "SELECT COUNT(*) FROM leads WHERE mercado=? AND date(created_at)=?",
                            (mercado, dia)))

        # Igual que `database.count_sent_emails_today`: la hora REAL de salida, con respaldo a
        # la de encolado para las filas viejas y para una copia de la base sin migrar (`sync_s5`).
        cols_outbox = {r[1] for r in conn.execute("PRAGMA table_info(outbox)").fetchall()}
        salida = ("COALESCE(NULLIF(sent_at,''), scheduled_for)"
                  if "sent_at" in cols_outbox else "scheduled_for")
        enviados = _uno(conn, f"SELECT COUNT(*) FROM outbox "
                              f"WHERE status='sent' AND date({salida})=?", (dia,))
        # Destinatarios DISTINTOS, no filas. La diferencia es el número que hay que vigilar:
        # el 3-dic salieron 25 correos a 16 personas y el 4-dic 14 a 10 — mismo destinatario dos
        # veces el mismo día, horas después y en el mismo orden (09:24:18-30 y luego
        # 13:36:33-42). Eso es un segundo proceso repitiendo la cola (el pipeline del S5 en
        # paralelo, ver `ESTADO.md`), y quema la reputación de Gmail, que es el único activo que
        # tiene el correo frío. Reconciliar los datos a mano no apaga la causa: aquí queda
        # contado todos los días, solo.
        destinatarios = _uno(conn, f"SELECT COUNT(DISTINCT recipient) FROM outbox "
                                   f"WHERE status='sent' AND date({salida})=?", (dia,))
        # Un rebote no es una respuesta: es el servidor del otro lado. Solo cuenta lo que
        # escribió una persona.
        respuestas = _uno(conn, "SELECT COUNT(*) FROM processed_replies "
                                "WHERE date(processed_at)=? AND intent NOT LIKE 'rebote%' "
                                "AND intent NOT LIKE '%automatic%'", (dia,))
        # La cola es una foto del AHORA: no se puede reconstruir hacia atrás. Rellenando un día
        # pasado se deja en NULL, en vez de escribir el número de hoy — que leído dentro de una
        # semana parecería un dato real de ese día.
        cola = None
        if dia == date.today().isoformat():
            try:
                cola = len(database.list_cold_leads_for_agent(limit=200))
            except Exception:
                cola = None

        # --- Instagram: la fila de la cuenta de ese día, con la hora de captura
        ig = conn.execute("SELECT alcance, visitas_perfil, seguidores, capturado_en "
                          "FROM account_metrics WHERE fecha=?", (dia,)).fetchone()
        if ig:
            try:
                hora = int(str(ig["capturado_en"])[11:13])
            except (ValueError, IndexError):
                hora = 0
            alcance, visitas, seguidores = ig["alcance"], ig["visitas_perfil"], ig["seguidores"]
            parcial = 1 if hora < HORA_DIA_COMPLETO else 0
        else:
            alcance = visitas = seguidores = None
            hora, parcial = None, 1

        publicadas = _uno(conn, "SELECT COUNT(*) FROM content_queue "
                                "WHERE date(published_at)=?", (dia,))
        # Acumulados: se diferencian entre días para ver qué ganó de verdad cada pieza nueva,
        # sin pelear con las ventanas de 24 h y 7 d de `content_metrics`.
        acum = conn.execute(
            "SELECT COALESCE(SUM(likes),0) l, COALESCE(SUM(guardados),0) g, "
            "COALESCE(SUM(compartidos),0) c, COALESCE(SUM(comentarios_reales),0) m "
            "FROM content_metrics WHERE date(capturado_en)<=?", (dia,)).fetchone()

        fila = {
            "fecha": dia,
            "contenido_usd": round(float(usd), 6),
            "contenido_piezas": int(piezas),
            "contenido_llamadas": int(llamadas),
            "contenido_bloqueos": int(bloqueos),
            "contenido_cortes": int(cortes),
            "leads_es": leads("ES"), "leads_usa": leads("USA"), "leads_co": leads("CO"),
            "cola_frio": None if cola is None else int(cola),
            "correos_enviados": int(enviados),
            "correos_destinatarios": int(destinatarios),
            "correos_duplicados": int(enviados) - int(destinatarios),
            "respuestas_reales": int(respuestas),
            "ig_alcance": alcance, "ig_visitas_perfil": visitas, "ig_seguidores": seguidores,
            "ig_hora_captura": hora, "ig_parcial": parcial,
            "ig_publicadas": int(publicadas),
            "ig_likes_acum": int(acum["l"]), "ig_guardados_acum": int(acum["g"]),
            "ig_compartidos_acum": int(acum["c"]), "ig_comentarios_acum": int(acum["m"]),
            "actualizado": datetime.now().replace(microsecond=0).isoformat(),
        }
        columnas = ", ".join(fila)
        huecos = ", ".join("?" for _ in fila)
        conn.execute(f"INSERT OR REPLACE INTO medicion_diaria ({columnas}) VALUES ({huecos})",
                     tuple(fila.values()))
    return {"ok": True, "fecha": dia, "piezas": fila["contenido_piezas"],
            "usd": fila["contenido_usd"], "cola_frio": fila["cola_frio"]}


def filas(desde: str = "2026-12-05") -> list[dict]:
    if not database.DB_PATH.exists():
        return []
    with database._conn() as conn:
        conn.execute(_DDL)
        return [dict(r) for r in conn.execute(
            "SELECT * FROM medicion_diaria WHERE fecha>=? ORDER BY fecha", (desde,)).fetchall()]


def lectura(desde: str = "2026-12-05") -> dict[str, object]:
    """La lectura que decide: promedios de los días COMPLETOS contra la línea base."""
    datos = filas(desde)
    if not datos:
        return {"ok": False, "motivo": "todavía no hay días medidos", "base": BASE}

    con_gasto = [d for d in datos if (d["contenido_usd"] or 0) > 0]
    piezas = sum(d["contenido_piezas"] or 0 for d in con_gasto)
    usd = sum(d["contenido_usd"] or 0 for d in con_gasto)
    usd_pieza = round(usd / piezas, 4) if piezas else None

    completos = [d for d in datos if not d["ig_parcial"] and d["ig_alcance"] is not None]
    ultimo = datos[-1]

    veredicto = []
    if usd_pieza is not None:
        delta = round((usd_pieza - BASE["contenido_usd_pieza"]) / BASE["contenido_usd_pieza"] * 100, 1)
        veredicto.append(
            f"contenido: {usd_pieza} USD/pieza en {len(con_gasto)} día(s) con gasto "
            f"({piezas} piezas) contra {BASE['contenido_usd_pieza']} de base → {delta:+}%")
    else:
        veredicto.append("contenido: ningún día con gasto todavía — no se puede leer")

    nuevos_es = sum(d["leads_es"] or 0 for d in datos)
    nuevos_usa = sum(d["leads_usa"] or 0 for d in datos)
    veredicto.append(
        f"correo: +{nuevos_es} leads ES y +{nuevos_usa} USA desde el {desde}; cola en frío "
        f"{ultimo['cola_frio']} (base {BASE['cola_frio']}); {sum(d['correos_enviados'] or 0 for d in datos)} "
        f"enviados y {sum(d['respuestas_reales'] or 0 for d in datos)} respuestas de personas")
    if nuevos_es == 0:
        veredicto.append("  ojo: 0 leads nuevos de ES — el arreglo de búsqueda no está llenando la cola sola")
    dups = sum(d["correos_duplicados"] or 0 for d in datos)
    if dups:
        dias_dup = [d["fecha"] for d in datos if (d["correos_duplicados"] or 0) > 0]
        veredicto.append(
            f"  ALERTA: {dups} correo(s) DUPLICADO(S) al mismo destinatario el mismo día "
            f"({', '.join(dias_dup)}). Hay dos procesos enviando la misma cola: quema la "
            "reputación de Gmail y falsea la medición.")

    if completos:
        seg = completos[-1]["ig_seguidores"]
        veredicto.append(
            f"instagram: {len(completos)} día(s) completo(s); alcance "
            f"{completos[-1]['ig_alcance']} (base {BASE['ig_alcance']}), seguidores {seg} "
            f"(base {BASE['ig_seguidores']})"
            + ("  ← sin seguidores nuevos, el alcance no compone" if seg == BASE["ig_seguidores"] else ""))
    else:
        veredicto.append("instagram: ningún día completo aún (las capturas de madrugada no sirven)")

    return {
        "ok": True, "desde": desde, "dias": len(datos),
        "dias_ig_completos": len(completos),
        "dias_ig_parciales": len(datos) - len(completos),
        "base": BASE,
        "contenido_usd_pieza": usd_pieza,
        "contenido_piezas": piezas,
        "contenido_usd_total": round(usd, 6),
        "veredicto": veredicto,
        "filas": datos,
    }


def _tabla(datos: list[dict]) -> str:
    cab = f"{'fecha':<11}{'USD':>7}{'pz':>4}{'llam':>5}{'blq':>4}{'ES':>4}{'USA':>4}{'cola':>5}{'env':>4}{'dst':>4}{'rsp':>4}{'alc':>5}{'sg':>4}  nota"
    lineas = [cab, "-" * len(cab)]
    for d in datos:
        nota = "parcial" if d["ig_parcial"] else ""
        alc = "-" if d["ig_alcance"] is None else d["ig_alcance"]
        sg = "-" if d["ig_seguidores"] is None else d["ig_seguidores"]
        lineas.append(
            f"{d['fecha']:<11}{d['contenido_usd'] or 0:>7.4f}{d['contenido_piezas'] or 0:>4}"
            f"{d['contenido_llamadas'] or 0:>5}{d['contenido_bloqueos'] or 0:>4}"
            f"{d['leads_es'] or 0:>4}{d['leads_usa'] or 0:>4}"
            f"{'-' if d['cola_frio'] is None else d['cola_frio']:>5}"
            f"{d['correos_enviados'] or 0:>4}{d['correos_destinatarios'] or 0:>4}"
            f"{d['respuestas_reales'] or 0:>4}{alc:>5}{sg:>4}  "
            f"{(nota + ' ') if nota else ''}"
            f"{('DUPLICADOS x' + str(d['correos_duplicados'])) if (d['correos_duplicados'] or 0) > 0 else ''}")
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Medición diaria de El Socio (solo lee, no gasta).")
    ap.add_argument("--lectura", action="store_true", help="La lectura acumulada para decidir.")
    ap.add_argument("--desde", default="2026-12-05", help="Primer día de la medición.")
    ap.add_argument("--fecha", default="", help="Guardar la fila de otro día (YYYY-MM-DD).")
    ap.add_argument("--json", action="store_true", help="Salida JSON en vez de tabla.")
    args = ap.parse_args(argv)

    if args.lectura:
        res = lectura(args.desde)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        if not res["ok"]:
            print(res["motivo"])
            return 0
        print(_tabla(res["filas"]))
        print()
        print(f"Línea base {BASE['fecha']}: {BASE['contenido_usd_pieza']} USD/pieza · "
              f"ES {BASE['leads_es']} · USA {BASE['leads_usa']} · cola {BASE['cola_frio']} · "
              f"alcance {BASE['ig_alcance']} · seguidores {BASE['ig_seguidores']}")
        print(f"Días medidos: {res['dias']} ({res['dias_ig_completos']} completos en IG, "
              f"{res['dias_ig_parciales']} parciales)")
        print()
        for v in res["veredicto"]:
            print(f"- {v}")
        return 0

    res = snapshot(args.fecha or None)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
