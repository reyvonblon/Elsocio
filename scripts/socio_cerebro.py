#!/usr/bin/env python3
"""**Lui** — el orquestador de El Socio (`socio_cerebro.py`).

Lui es el nombre del motor, no de la marca: **nunca aparece delante de un cliente**. El cliente
compra El Socio y habla con El Socio; Lui es quien hace el trabajo por dentro. El nombre sirve
para los avisos al celular, el panel y estas notas, donde "el orquestador" no decía nada.

Un solo latido que ejecuta TODO el trabajo comercial y creativo sin intervención
humana, respetando prioridades, ventana horaria y todos los topes duros en código:

  1. Respuestas IMAP (`sync_imap_replies`): bajas gratis primero; responde y califica
     leads interesados con `sales_agent` y pide precio a Raymond cuando califican.
  2. Landing Web3Forms (`sync_landing_messages`): recoge WhatsApp + correo + problema.
  3. Prospección verificada (`ensure_daily_pipeline`): descubre negocios con MX real.
  4. Ciclo comercial del agente (`run_sales_agent_cycle`): seguimientos + frío.
  5. Despacho SMTP (`dispatch_due_jobs`): envía respetando ventana, pausas y rebotes.
  6. Cerebro de contenido (`CerebroContenido`): SOLO si sobra presupuesto del tope
     compartido de 0.50 USD/día (vender siempre va primero), piensa la pieza, valida
     cero cifras y renderiza post o Reel con voz humana neuronal.
  7. Publicación oficial en Instagram (`ig_publisher`): si `ig_auto_publish=1` y hay
     credenciales de Meta Graph API, publica solo respetando el tope diario.
  5 bis. Casos nuevos (`casos_scout`): una vez al día mira el trabajo real de Raymond en el
     disco y escribe la ficha del caso que falte en `casos/`. Exige prueba en disco: un README
     sin entregables es un proyecto planeado, no un caso.
  8. Memoria real de mercado + Panel (`RESULTADOS_MERCADO.md` + `panel/mensajes.html`) y el
     paquete `redes/paquete_hoy/` (todo lo `generado` sin publicar, listo para subir a mano
     mientras no haya claves de Instagram).

`--dry-run` inspecciona los frentes en seco: 0 tokens, 0 red de envío, 0 BD tocada.
"""

from __future__ import annotations

import argparse
import fcntl
import imaplib
import json
import os
import sys
import tempfile
import time
from datetime import date, datetime
from email.utils import parseaddr
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOCK_PATH = PROJECT_ROOT / "data" / "cerebro_autonomo.lock"
LATIDO_PATH = PROJECT_ROOT / "data" / "lui_latido.json"

if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import autopilot_dispatcher  # noqa: E402
import casos_scout  # noqa: E402
import content_brain  # noqa: E402
import content_manager  # noqa: E402
import database  # noqa: E402
import ig_publisher  # noqa: E402
import insights_collector  # noqa: E402
import medicion  # noqa: E402
import notificar  # noqa: E402
import panel_mensajes  # noqa: E402
import presencia_mac  # noqa: E402
import renovar_token_ig  # noqa: E402
import sync_s5  # noqa: E402
import log_socio  # noqa: E402
import voice_engine  # noqa: E402


# Un id por ejecución: todas las líneas de este latido quedan hiladas en el log, así
# que se puede ver la historia completa de UN latido con `grep <id>`. Antes los errores
# se tragaban (`except Exception: pass`) y no quedaba ni el nombre del paso que falló.
LATIDO_ID = log_socio.nuevo_latido_id()
log = log_socio.obtener_logger("socio_cerebro", latido_id=LATIDO_ID)


def _escribir_latido(datos: dict) -> None:
    """Guarda el estado vivo del latido en `data/lui_latido.json` sin inflar `agent_log`."""
    datos = {**datos, "latido_id": LATIDO_ID}
    tmp = None
    try:
        LATIDO_PATH.parent.mkdir(parents=True, exist_ok=True)
        contenido = json.dumps(datos, ensure_ascii=False, indent=2)
        fd, tmp = tempfile.mkstemp(prefix=".lui_latido_", suffix=".tmp", dir=str(LATIDO_PATH.parent))
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(contenido)
        os.replace(tmp, LATIDO_PATH)
    except Exception:
        # Sigue sin tumbar el latido (escribir el estado no es el trabajo), pero ahora
        # el disco lleno o el permiso malo dejan rastro en vez de desaparecer.
        log.exception("no se pudo escribir lui_latido.json")
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _ejecutar_seguro(fn, *args, **kwargs) -> dict[str, object]:
    """Aísla cada frente: que falle el render no debe impedir que salgan los correos.
    Pero el stack trace se guarda: sin él, "error: list index out of range" en el panel
    no alcanza para arreglar nada."""
    nombre = getattr(fn, "__name__", str(fn))
    try:
        res = fn(*args, **kwargs)
        return res if isinstance(res, dict) else {"resultado": res}
    except Exception as exc:
        log.exception("falló %s", nombre)
        return {"error": str(exc)[:300], "paso": nombre, "latido_id": LATIDO_ID}



# ------------------------------------------------------------------ el cfg de Instagram
#
# `load_env_file()` devuelve SOLO lo que hay en `.env`. Para todo lo demás vale, pero para
# Instagram no: el token vive en la BD (`settings.ig_access_token`) en cuanto se instala o se
# renueva uno, y `ig_publisher.cargar_config_ig()` es quien resuelve "la BD manda sobre .env".
#
# Pasarle el cfg crudo de `.env` a `ig_publisher` saltaba esa resolución y publicaba con el
# token VIEJO. El 2026-11-29 costó la tanda entera: a las 16:14 se instaló el token de usuario
# del sistema (SUAT) —y `renovar_token_ig.py --estado`, que sí usa `cargar_config_ig()`, decía
# "válido, no vence"— mientras el orquestador seguía intentándolo cada 15 minutos con el token
# de página muerto y recibiendo 190/460. El diagnóstico se fue a "el token volvió a morir"
# cuando el token estaba perfecto y lo que fallaba era de dónde lo sacaba este archivo.
#
# Regla: a `ig_publisher` nunca se le pasa el cfg de `.env`. O se le deja cargar el suyo, o se
# le pasa el de `cargar_config_ig()`.
def _cfg_ig() -> dict:
    return ig_publisher.cargar_config_ig()

def diagnostico_en_seco() -> dict[str, object]:
    """Inspección integral 100% libre de efectos secundarios."""
    cfg = autopilot_dispatcher.load_env_file()
    base = autopilot_dispatcher.resumen_en_seco()
    cerebro = content_brain.CerebroContenido(cfg, dry_run=True)
    return {
        "dry_run": True,
        "motor_ventas": base,
        "cerebro_contenido": cerebro.planear_y_crear_lote_diario(renderizar=False),
        "instagram_oficial": ig_publisher.estado_ig(_cfg_ig()),
        # Solo lectura: dice que token hay y cuando vence, sin tocar nada.
        # Sin `cfg`: lo carga con `cargar_config_ig()`, que resuelve BD sobre `.env`.
        "token_ig": renovar_token_ig.estado_token(),
        "motor_voz": {
            "proveedor_activo": voice_engine.elegir_proveedor(voice_engine.cargar_config_voz()),
            "voz_defecto": voice_engine.VOZ_EDGE_DEFECTO,
        },
    }


def buscar_casos_nuevos(cfg: dict, ajustes: dict) -> dict[str, object]:
    """Un escaneo al día del trabajo real de Raymond, y como máximo un caso nuevo por día.

    El tope de uno no es por el dinero (una llamada vale centavos): es porque un caso trae cinco
    ángulos nuevos al banco y meter cuatro casos de golpe inundaría el feed de "mira lo que hice"
    durante dos semanas. El techo de concentración de `ciclo-insights.md` §5 manda.
    """
    hoy = date.today().isoformat()
    if (ajustes or {}).get("casos_scout_ultimo") == hoy:
        return {"ran": False, "reason": "ya_corrio_hoy"}
    # La fecha se marca ANTES de llamar al modelo: si la redacción falla, no se reintenta en el
    # siguiente latido (son quince minutos) sino mañana. `casos_scout` ya guarda su cuarentena.
    database.update_settings({"casos_scout_ultimo": hoy})
    res = casos_scout.incorporar(cfg=cfg)
    if res.get("nuevos"):
        notificar.notificar_fallo(
            f"Caso nuevo en el banco: {res['slug']} ({res['angulos']} angulos). "
            "Revisa casos/ y corrige lo que no sea exacto.",
            titulo="Lui encontro un caso nuevo")
    return res


def _resumir_latido(reporte: dict[str, object]) -> dict[str, object]:
    errores: list[str] = []
    for paso, val in reporte.items():
        if isinstance(val, dict) and val.get("error"):
            errores.append(f"{paso}: {str(val['error'])[:120]}")

    smtp_cfg = (reporte.get("despacho_smtp") or {}).get("config_status") if isinstance(reporte.get("despacho_smtp"), dict) else {}
    correos_hoy = int(smtp_cfg.get("sent_today") or 0) if isinstance(smtp_cfg, dict) else 0
    correos_tope = int(smtp_cfg.get("max_daily_emails") or 0) if isinstance(smtp_cfg, dict) else 0

    ig_est = (reporte.get("instagram") or {}).get("estado") if isinstance(reporte.get("instagram"), dict) else {}
    ig_hoy = int(ig_est.get("publicados_hoy") or 0) if isinstance(ig_est, dict) else 0
    ig_tope = int(ig_est.get("max_daily_posts") or 0) if isinstance(ig_est, dict) else 0

    return {
        "correos_hoy": correos_hoy,
        "correos_tope": correos_tope,
        "ig_hoy": ig_hoy,
        "ig_tope": ig_tope,
        "cuotas_llenas": bool(
            (correos_tope > 0 and correos_hoy >= correos_tope)
            and (ig_tope > 0 and ig_hoy >= ig_tope)
        ),
        "errores": errores,
    }


# ------------------------------------------------------------------ vigilante de 0 tokens (Lui v2)

VENTANAS_VENTAS_CO = ("09:00", "13:30", "17:00")
try:
    TZ_COLOMBIA = ZoneInfo("America/Bogota")
except Exception:
    from datetime import timedelta, timezone  # noqa: PLC0415

    TZ_COLOMBIA = timezone(timedelta(hours=-5))
MODULOS_CRITICOS_FALLOS = ("respuestas_imap", "despacho_smtp", "prospeccion", "token_ig", "agente_ventas")


def ventana_activa_colombia(ahora_co: datetime, ultima_ventana: str = "") -> str:
    """Devuelve 'YYYY-MM-DD HH:MM' si toca disparar una ventana fija que aún no corrió hoy."""
    hhmm = ahora_co.strftime("%H:%M")
    alcanzadas = [v for v in VENTANAS_VENTAS_CO if hhmm >= v]
    if not alcanzadas:
        return ""
    clave = f"{ahora_co.strftime('%Y-%m-%d')} {alcanzadas[-1]}"
    return "" if (ultima_ventana or "").strip() == clave else clave


def hay_correo_no_leido_de_lead(cfg: dict) -> tuple[bool, list[str]]:
    """Revisión ligera de 0 tokens (solo lectura PEEK) sobre correos UNSEEN de leads en SQLite."""
    import email as _email_mod  # noqa: PLC0415

    user = (cfg.get("SMTP_USER") or "").strip()
    password = (cfg.get("SMTP_PASS") or "").strip()
    imap_host = (cfg.get("IMAP_HOST") or "").strip() or (
        "imap.gmail.com" if "gmail" in (cfg.get("SMTP_HOST") or "").lower() else ""
    )
    if not (user and password and imap_host) or not database.DB_PATH.exists():
        return False, []
    hallados: list[str] = []
    try:
        with imaplib.IMAP4_SSL(imap_host, 993, timeout=12) as imap:
            imap.login(user, password)
            imap.select("INBOX", readonly=True)
            st, data = imap.search(None, "UNSEEN")
            if st != "OK" or not data or not data[0]:
                return False, []
            for num in reversed(data[0].split()[-20:]):
                fst, fdata = imap.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM MESSAGE-ID)])")
                if fst != "OK" or not fdata or not isinstance(fdata[0], tuple):
                    continue
                msg = _email_mod.message_from_bytes(fdata[0][1])
                msg_id = (msg.get("Message-ID") or "").strip() or f"imap-{num.decode(errors='ignore')}"
                if database.is_imap_processed(msg_id):
                    continue
                _, remitente = parseaddr(msg.get("From") or "")
                remitente = remitente.strip().lower()
                if remitente and remitente != user.lower() and database.get_lead_by_email(remitente):
                    hallados.append(remitente)
    except Exception:
        return False, []
    return bool(hallados), hallados


def _leer_fallos_consecutivos(ajustes: dict) -> dict[str, int]:
    crudo = (ajustes or {}).get("lui_fallos_consecutivos") or ""
    if not crudo:
        return {}
    try:
        dato = json.loads(crudo)
        if isinstance(dato, dict):
            return {str(k): int(v) for k, v in dato.items()}
    except Exception:
        pass
    return {}


def actualizar_fallos_consecutivos(reporte: dict[str, object], ajustes: dict) -> dict[str, int]:
    """Actualiza el contador de fallos consecutivos por módulo crítico en SQLite."""
    conteo = _leer_fallos_consecutivos(ajustes)
    for mod in MODULOS_CRITICOS_FALLOS:
        if mod not in reporte:
            continue
        val = reporte.get(mod)
        if isinstance(val, dict) and val.get("error"):
            conteo[mod] = int(conteo.get(mod, 0)) + 1
        else:
            conteo[mod] = 0
    try:
        database.update_settings({"lui_fallos_consecutivos": json.dumps(conteo, ensure_ascii=False)})
    except Exception:
        pass
    return conteo


def evaluar_disparo_lui_cero_tokens(
    cfg: dict,
    ajustes: dict,
    *,
    reporte_imap: dict | None = None,
    fallos_consecutivos: dict[str, int] | None = None,
    ahora_co: datetime | None = None,
) -> dict[str, object]:
    """Vigilante 100% Python (0 tokens): decide si despertar a Lui o seguir en guardia."""
    ahora = ahora_co or datetime.now(TZ_COLOMBIA)
    ventana = ventana_activa_colombia(ahora, str((ajustes or {}).get("lui_ultima_ventana") or ""))
    if ventana:
        return {
            "despertar": True,
            "motivo": f"ventana_fija:{ventana}",
            "ventana": ventana,
            "instruccion": f"Ventana fija de ventas ({ventana} hora Colombia). Prioriza la acción comercial de mayor impacto.",
        }

    # Despertar por evento (a): correo nuevo de un lead registrado
    matched_imap = int((reporte_imap or {}).get("matched") or 0) if isinstance(reporte_imap, dict) else 0
    hay_unseen, remitentes = hay_correo_no_leido_de_lead(cfg)
    if matched_imap > 0 or hay_unseen:
        detalle = ", ".join(remitentes[:3]) if remitentes else f"{matched_imap} respuesta(s) IMAP"
        return {
            "despertar": True,
            "motivo": f"evento_correo_lead:{detalle}",
            "ventana": "",
            "instruccion": (
                f"EVENTO URGENTE: llegó correo nuevo de un lead ({detalle}). "
                "Prioriza llamar `leer_respuestas_recientes()` antes que prospectar en frío."
            ),
        }

    # Despertar por evento (b): > 2 fallos consecutivos en un módulo crítico
    fallos = fallos_consecutivos if fallos_consecutivos is not None else _leer_fallos_consecutivos(ajustes)
    criticos = {m: n for m, n in fallos.items() if int(n) > 2}
    if criticos:
        detalle = ", ".join(f"{m}={n}" for m, n in criticos.items())
        return {
            "despertar": True,
            "motivo": f"evento_fallos_criticos:{detalle}",
            "ventana": "",
            "instruccion": (
                f"EVENTO TÉCNICO: más de 2 fallos consecutivos detectados ({detalle}). "
                "Evalúa si corresponde `llamar_emergencia` y registra en `ESTADO_LUI.md`."
            ),
        }

    return {
        "despertar": False,
        "motivo": "Sin novedades (0 tokens)",
        "ventana": "",
        "instruccion": "",
    }


def correr_latido_autonomo(*, dry_run: bool = False, sin_contenido: bool = False) -> dict[str, object]:
    if dry_run:
        return diagnostico_en_seco()

    if presencia_mac.corriendo_en_s5() and presencia_mac.mac_esta_activa():
        return {"ok": True, "omitido": "mac_activa_en_espera"}

    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOCK_PATH.open("w", encoding="utf-8") as lock_fh:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"ok": True, "omitido": "otro_ciclo_en_ejecucion"}

        t0 = time.monotonic()
        inicio_iso = datetime.now().replace(microsecond=0).isoformat()

        def _marcar_paso(paso: str) -> None:
            _escribir_latido({
                "en_curso": True,
                "pid": os.getpid(),
                "paso": paso,
                "inicio": inicio_iso,
                "actualizado": datetime.now().replace(microsecond=0).isoformat(),
            })

        if not presencia_mac.corriendo_en_s5():
            # Si el S5 estuvo solo (viaje, Mac apagada) y avanzó más, traer su base ANTES
            # de tocar nada: si no, la Mac repetiría correos/posts que el S5 ya hizo.
            reporte_adopcion = _ejecutar_seguro(sync_s5.adoptar_lo_mas_reciente, database.DB_PATH)
            # La batería/disco del S5 se trae APARTE, como una clave de `settings`.
            # Antes venía de regalo al adoptar la base completa del S5, y por eso la
            # Mac adoptaba casi en cada latido y se borraba su propio trabajo.
            reporte_salud_s5 = _ejecutar_seguro(sync_s5.traer_salud_s5, database.DB_PATH)
        else:
            reporte_adopcion = {"ran": False, "reason": "en_s5"}
            reporte_salud_s5 = {"ran": False, "reason": "en_s5"}

        database.init_db()
        cfg = autopilot_dispatcher.load_env_file()
        ajustes = database.get_settings()
        en_ventana = autopilot_dispatcher._is_within_sending_window(ajustes)

        reporte: dict[str, object] = {"ok": True, "en_ventana_horaria": en_ventana, "sync_s5": reporte_adopcion,
                                   "salud_s5": reporte_salud_s5}
        _marcar_paso("Revisando respuestas IMAP y landing")

        try:
            # 1 y 2: Entrantes SIEMPRE se atienden (las bajas y leads calientes no esperan).
            reporte["respuestas_imap"] = _ejecutar_seguro(autopilot_dispatcher.sync_imap_replies)
            reporte["landing"] = _ejecutar_seguro(autopilot_dispatcher.sync_landing_messages)

            # 3, 4 y 5: Prospección + Vigilante de 0 tokens para Lui v2 + envío SMTP.
            _marcar_paso("Evaluando vigilante 0 tokens y agente comercial")
            reporte["prospeccion"] = _ejecutar_seguro(autopilot_dispatcher.ensure_daily_pipeline)
            fallos_actuales = actualizar_fallos_consecutivos(reporte, ajustes)

            decision_lui = evaluar_disparo_lui_cero_tokens(
                cfg,
                ajustes,
                reporte_imap=reporte.get("respuestas_imap") if isinstance(reporte.get("respuestas_imap"), dict) else None,
                fallos_consecutivos=fallos_actuales,
            )
            if not decision_lui["despertar"]:
                log.info("Sin novedades (0 tokens)")
                reporte["agente_ventas"] = {"ran": False, "motivo": "Sin novedades (0 tokens)"}
            elif autopilot_dispatcher._tiene_anthropic_key(cfg):
                import sales_agent  # noqa: PLC0415

                cerebro_lui = sales_agent.CerebroAutonomoLui(cfg, verbose=False)
                reporte["agente_ventas"] = _ejecutar_seguro(
                    cerebro_lui.correr_ciclo,
                    instruccion_extra=str(decision_lui["instruccion"]),
                )
                if decision_lui["ventana"]:
                    database.update_settings({"lui_ultima_ventana": str(decision_lui["ventana"])})
            else:
                reporte["agente_ventas"] = {"ran": False, "reason": "sin_api_key"}

            reporte["despacho_smtp"] = _ejecutar_seguro(
                autopilot_dispatcher.dispatch_due_jobs,
                respect_pacing=True, respect_window=True,
            )

            # El token de Instagram se ha muerto en silencio varias veces y se descubria tarde,
            # con el motor horas sin publicar. Se revisa en CADA latido: si murio suena el celular,
            # y si es un token de usuario al que le queda poco se cambia solo por uno de pagina
            # (que no vence). Nunca mas enterarse por casualidad.
            reporte["token_ig"] = _ejecutar_seguro(renovar_token_ig.vigilar_token)

            # 5 bis: una vez al día, Lui mira si Raymond terminó un trabajo nuevo y le escribe su
            # ficha de caso (`casos/`). Va ANTES de planear el contenido para que el caso nuevo
            # pueda salir el mismo día. Una vez al día y no cada latido: cuesta una llamada al
            # modelo y los proyectos no aparecen cada quince minutos.
            reporte["casos_nuevos"] = _ejecutar_seguro(buscar_casos_nuevos, cfg, ajustes)

            # 6 y 7: Contenido + Instagram (SOLO dentro de ventana 8:00-21:00 y tras atender ventas).
            if not sin_contenido and en_ventana:
                _marcar_paso("Revisando contenido y cola de Instagram")
                cerebro_c = content_brain.CerebroContenido(cfg)
                reporte["cerebro_contenido"] = _ejecutar_seguro(
                    cerebro_c.planear_y_crear_lote_diario, max_renders_video=1,
                )
                reporte["instagram"] = _ejecutar_seguro(
                    ig_publisher.ciclo_publicacion_autonoma, cfg=_cfg_ig(),
                )
            else:
                reporte["cerebro_contenido"] = {
                    "omitido": "sin_contenido_flag" if sin_contenido else "fuera_de_ventana_horaria"
                }

            # Guarda contra piezas atascadas en silencio (>48 h en 'generado'): solo avisa en el log.
            reporte["cola_estancada"] = _ejecutar_seguro(
                ig_publisher.vigilar_cola_estancada, latido_id=LATIDO_ID,
            )

            # 8: Resultados reales de mercado (silencios vencidos + comentarios reales IG) + panel.
            _marcar_paso("Sincronizando métricas y panel")
            reporte["silencios_correo"] = _ejecutar_seguro(
                autopilot_dispatcher.registrar_silencios_vencidos
            )
            reporte["metricas_ig"] = _ejecutar_seguro(ig_publisher.sincronizar_resultados_ig, cfg=_cfg_ig())
            # El colector de insights (alcance, vistas, retención) no lo llamaba NADIE: ni el
            # cerebro ni launchd. Corrió una sola vez a mano el 2026-11-29 y por eso había 4
            # reels medidos de 12 — con el motor de aprendizaje cableado encima de esos cuatro
            # y la pregunta "por qué no pasamos de 200 vistas" imposible de responder. Es la
            # única fuente de verdad sobre si el contenido funciona: va en el latido.
            reporte["insights"] = _ejecutar_seguro(insights_collector.capturar)
            # La fila del día de la medición. Va DESPUÉS de insights para que lea el alcance
            # recién capturado, solo lee (cero API, cero costo) y reescribe la fila de hoy en
            # cada latido, así que es idempotente. Sin esto, la semana de medición dependería de
            # que alguien se acuerde de correr consultas a mano — y el 3-dic el latido se quedó
            # descargado de `launchd` y se perdieron dos días enteros de datos.
            reporte["medicion"] = _ejecutar_seguro(medicion.snapshot)
            _ejecutar_seguro(panel_mensajes.regenerate)
            reporte["paquete_manual"] = _ejecutar_seguro(content_manager.armar_paquete_pendiente)
            if not presencia_mac.corriendo_en_s5():
                # Deja al S5 con copia fresca (<=15 min vieja): si la Mac se apaga de
                # repente, el S5 toma el control sin perder lo que pasó en este latido.
                reporte["sync_s5_push"] = _ejecutar_seguro(sync_s5.empujar_a_s5, database.DB_PATH)
            actualizar_fallos_consecutivos(reporte, database.get_settings())
            return reporte
        finally:
            resumen = _resumir_latido(reporte)
            _escribir_latido({
                "en_curso": False,
                "pid": os.getpid(),
                "paso": "En guardia",
                "en_ventana_horaria": en_ventana,
                "inicio": inicio_iso,
                "actualizado": datetime.now().replace(microsecond=0).isoformat(),
                "duracion_s": round(time.monotonic() - t0, 2),
                **resumen,
            })


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cerebro Autónomo Maestro de El Socio.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Diagnóstico completo sin escribir en BD ni llamar APIs.")
    parser.add_argument("--sin-contenido", action="store_true",
                        help="Ejecuta solo ventas/correo sin correr contenido ni Instagram.")
    args = parser.parse_args(argv)

    res = correr_latido_autonomo(dry_run=args.dry_run, sin_contenido=args.sin_contenido)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
