"""`MotorLui`: el latido genérico de la Fase 2. Corre cualquier `NegocioPlugin` en
cualquier nodo, en modo `--dry-run` (el único que se usa hoy, 0 tokens, 0 efectos
secundarios reales) o en modo real (dejado implementado pero NO activado todavía:
hace falta la Fase 3 — guardas + puerta del editor + bucle de tool-use real).
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_PROJECT_ROOT = _SCRIPTS_DIR.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import log_socio  # noqa: E402

from scripts.nucleo import frentes as nucleo_frentes  # noqa: E402
from scripts.nucleo import guardas as nucleo_guardas  # noqa: E402
from scripts.nucleo import herramientas_nucleo  # noqa: E402
from scripts.nucleo import lease as nucleo_lease  # noqa: E402
from scripts.nucleo.plugin import NegocioPlugin  # noqa: E402

_LOG = log_socio.obtener_logger("nucleo.motor")

DRY_RUN_LOG_PATH = _PROJECT_ROOT / "data" / "nucleo_dry_run.log"
MEMORIA_COMPARTIDA_DIR = _PROJECT_ROOT / "data" / "memoria"

# Reintentos de la llamada al LLM dentro de un turno del bucle real (Fase 3):
# 3 reintentos con esta espera en segundos, en este orden. Expuesto como constante de
# módulo (no como literal embebido) para que las pruebas puedan monkeypatchear esta
# tupla a (0, 0, 0) y no perder 40s reales de `time.sleep` validando el camino de error.
REINTENTOS_LLM_SEGUNDOS: tuple[float, ...] = (2.0, 8.0, 30.0)

# Campos donde puede venir el "contenido exacto" de un borrador que un llamador pide
# aprobar vía editor. Mismo mecanismo que `sales_agent._huella_borrador` /
# `_tool_revisar_borrador` (SHA256 de texto normalizado, primeros 24 hex), generalizado
# aquí para que cualquier plugin pueda usar la puerta del editor sin que el núcleo
# genérico dependa de `sales_agent.py` (que es específico de "El Socio").
_CAMPOS_CONTENIDO_APROBACION = ("texto_correo", "texto", "borrador", "contenido", "cuerpo")


def _huella_contenido(texto: str) -> str:
    """Idéntico algoritmo a `sales_agent._huella_borrador`: SHA256 de texto normalizado
    (espacios colapsados, minúsculas), primeros 24 caracteres hex."""
    normalizado = re.sub(r"\s+", " ", (texto or "").strip()).lower()
    return hashlib.sha256(normalizado.encode("utf-8")).hexdigest()[:24]


def _contenido_para_huella(args: dict) -> str:
    """Extrae el texto que se debe 'huellar' de los argumentos de una llamada a
    herramienta. Prioriza campos de contenido conocidos; si ninguno aparece, usa el
    dict completo serializado de forma estable (al menos compara algo determinista)."""
    if isinstance(args, dict):
        for campo in _CAMPOS_CONTENIDO_APROBACION:
            valor = args.get(campo)
            if isinstance(valor, str) and valor.strip():
                return valor
    try:
        return json.dumps(args or {}, sort_keys=True, ensure_ascii=False)
    except TypeError:
        return str(args)


def _filtrar_por_nodo(herramientas: list, nodo: str) -> list:
    """Filtra una lista de dicts de herramienta (del PLUGIN, no del catálogo del
    núcleo) por su `_nodos` (default ['mac', 's5'] si no lo declara). Mismo criterio
    que ya aplica `herramientas_nucleo.esquema()` sobre su propio catálogo interno —
    esto NO lo duplica: ese filtro vive adentro de `esquema()` y opera sobre
    `_CATALOGO`; esta función opera sobre lo que devuelve `plugin.herramientas()`,
    que `esquema()` nunca toca."""
    filtradas = []
    for h in herramientas or []:
        if not isinstance(h, dict):
            continue
        nodos_permitidos = h.get("_nodos", ["mac", "s5"])
        if nodo in nodos_permitidos:
            filtradas.append(h)
    return filtradas


def _escribir_texto_atomico(ruta: Path, contenido: str) -> None:
    """Mismo patrón que `sales_agent._escribir_texto_atomico`: tempfile + `os.replace`,
    nunca dos escritores pueden dejar el archivo a medio escribir."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{ruta.name}_", suffix=".tmp", dir=str(ruta.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(contenido)
        os.replace(tmp, ruta)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def asegurar_tabla_decisiones(conn: sqlite3.Connection) -> None:
    """CREATE TABLE IF NOT EXISTS idéntica a la que ya define
    `scripts/nucleo/negocios/factoria_schema.py` (`CREATES[2]`) para `decisiones_lui`.
    Se repite aquí (en vez de importar `factoria_schema.aplicar_migraciones`) porque esa
    función también corre ALTER TABLE sobre `streams_vods`/`clips` — tablas que NO
    existen en `el_socio.db` ni en la BD del plugin de pruebas, y eso rompería la
    migración ahí. El CREATE de `decisiones_lui` es idéntico en ambos lados: un único
    esquema genérico (negocio/entidad/accion/resultado/motivo/nodo/modelo/costo_usd),
    válido para cualquier negocio que corra bajo `MotorLui`."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS decisiones_lui (
          id        INTEGER PRIMARY KEY AUTOINCREMENT,
          negocio   TEXT NOT NULL,
          entidad   TEXT NOT NULL,
          accion    TEXT NOT NULL,
          resultado TEXT NOT NULL,
          motivo    TEXT NOT NULL,
          nodo      TEXT NOT NULL,
          modelo    TEXT NOT NULL DEFAULT '',
          costo_usd REAL NOT NULL DEFAULT 0.0,
          fecha     TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.commit()


def _escribir_dry_run(registro: dict) -> None:
    DRY_RUN_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DRY_RUN_LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(registro, ensure_ascii=False) + "\n")


def depurar_para_api(herramientas: list) -> list:
    """Quita toda clave que empiece con '_' de cada dict de herramienta. El LLM nunca ve
    metadatos internos del núcleo (`_nodos`, `_externo`, `_costo`, etc.) — esas claves
    son convención interna de `herramientas()` en cada plugin, para que el núcleo decida
    en qué nodo corre cada herramienta y si contamina el latido, SIN que ese detalle
    llegue nunca al schema que se le manda a la API del LLM."""
    depuradas = []
    for herramienta in herramientas:
        if not isinstance(herramienta, dict):
            depuradas.append(herramienta)
            continue
        depuradas.append({k: v for k, v in herramienta.items() if not k.startswith("_")})
    return depuradas


def _gasto_hoy_usd(plugin) -> float:
    """Gasto de HOY (USD) para `plugin.clave`, para comparar contra el tope diario antes
    de llamar al LLM. Reusa `database.agent_cost_today_usd()` TAL CUAL (nunca se
    reimplementa esa consulta) cuando `plugin.ruta_db()` es la misma BD que usa ese
    módulo — el caso real de `PluginElSocio`, que vive en `data/el_socio.db`.

    Para cualquier otro plugin (BD propia: La Factoría en el S5, o el plugin de
    pruebas con una BD temporal) `database.agent_cost_today_usd()` no sirve porque esa
    función apunta siempre a `database.DB_PATH` — así que se suma `costo_usd` de HOY
    directamente de `decisiones_lui` en la BD DE ESE PLUGIN, la misma tabla genérica
    donde este motor ya registra el costo de cada turno real (ver
    `MotorLui._registrar_decision`). No es una función nueva paralela: es la misma
    idea de 'sumar costo_usd de hoy', aplicada a la tabla que sí es genérica entre
    negocios."""
    import database  # noqa: PLC0415 — import perezoso, igual que hace el resto del núcleo

    # AUDITORÍA 2026-12-19 (crítico): antes esto hacía `return agent_cost_today_usd()` y
    # se acababa ahí cuando la BD del plugin era la principal (el caso de PluginElSocio).
    # Pero `agent_cost_today_usd()` suma la tabla `agent_log`, y este motor NO escribe
    # nunca en `agent_log` (registra en `decisiones_lui`). Resultado: el gasto del propio
    # núcleo era invisible para su propio tope diario, así que el tope dejaba de ser
    # "por día" y pasaba a ser "por latido" — con el plist cada 900s eso son ~96 latidos
    # al día, cada uno con permiso para gastar el tope completo otra vez.
    # Arreglo mínimo y sin tocar rutas de escritura: SUMAR las dos bitácoras. No hay doble
    # conteo porque `sales_agent.py` solo escribe `agent_log` y este motor solo escribe
    # `decisiones_lui`.
    total = 0.0
    try:
        if Path(plugin.ruta_db()).resolve() == Path(database.DB_PATH).resolve():
            total += float(database.agent_cost_today_usd())
    except Exception:
        pass

    hoy = datetime.now().strftime("%Y-%m-%d")
    try:
        conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
        try:
            asegurar_tabla_decisiones(conn)
            fila = conn.execute(
                "SELECT COALESCE(SUM(costo_usd),0) AS usd FROM decisiones_lui "
                "WHERE negocio = ? AND fecha LIKE ?",
                (plugin.clave, f"{hoy}%"),
            ).fetchone()
            total += float(fila[0]) if fila else 0.0
        finally:
            conn.close()
    except Exception as exc:
        # AUDITORÍA 2026-12-19 (alto): antes esto era `return 0.0`. Una guarda de dinero
        # que ante un error de lectura asume "gasté 0" es fail-OPEN: con la BD bloqueada
        # o corrupta el tope desaparecía en silencio. Ahora revienta y el llamador corta
        # el latido (fail-closed).
        raise RuntimeError(
            f"no se pudo leer el gasto de hoy de '{plugin.clave}': {exc}"
        ) from exc
    return total


def _contar_irreversibles_hoy(plugin, acciones: set) -> int:
    """Cuenta en `decisiones_lui` cuántas acciones irreversibles de `plugin.clave`
    YA se ejecutaron hoy (hora local, igual criterio que `_gasto_hoy_usd`). Solo
    cuenta filas con `resultado` empezando en "ok:" (una acción rechazada por una
    guarda nunca llegó a ejecutarse de verdad, así que no consume el cupo).
    Fail-closed: si la lectura falla, relanza — el llamador debe tratarlo como
    rechazo, nunca como "cupo disponible"."""
    acciones = set(acciones or ())
    if not acciones:
        return 0
    hoy = datetime.now().strftime("%Y-%m-%d")
    placeholders = ",".join("?" for _ in acciones)
    try:
        conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
        try:
            asegurar_tabla_decisiones(conn)
            fila = conn.execute(
                "SELECT COUNT(*) FROM decisiones_lui WHERE negocio = ? AND fecha LIKE ? "
                f"AND accion IN ({placeholders}) AND resultado LIKE 'ok:%'",
                (plugin.clave, f"{hoy}%", *acciones),
            ).fetchone()
            return int(fila[0]) if fila else 0
        finally:
            conn.close()
    except Exception as exc:
        raise RuntimeError(
            f"no se pudo leer irreversibles de hoy de '{plugin.clave}': {exc}"
        ) from exc


def _tope_usd_dia(plugin, cfg: dict) -> float:
    """Tope diario en USD: el valor de `.env` en `plugin.guardas().clave_tope_env` si
    está presente y es numérico; si no, `plugin.guardas().max_usd_dia`."""
    guardas = plugin.guardas()
    clave = (guardas.clave_tope_env or "").strip()
    if clave:
        crudo = str((cfg or {}).get(clave, "")).strip()
        if crudo:
            try:
                return max(0.0, float(crudo))
            except ValueError:
                pass
    return max(0.0, float(guardas.max_usd_dia))


class MotorLui:
    def __init__(self) -> None:
        # Se activa cuando una herramienta con `_externo=True` devuelve OK en este
        # latido. Mientras esté en True, toda herramienta en
        # `guardas().acciones_irreversibles` o `guardas().requiere_editor` debe
        # rechazarse con un mensaje explicando que hay que esperar al siguiente latido.
        self._contaminado: bool = False
        # Huellas de contenido ya aprobado por un editor en ESTE latido (ver
        # `_huella_contenido` / `_CAMPOS_CONTENIDO_APROBACION`). Se reinicia en cada
        # `latido()`, igual que `_contaminado`: una aprobación nunca cruza latidos.
        self._aprobados: set[str] = set()

    def marcar_contaminado(self) -> None:
        self._contaminado = True

    def puede_ejecutar_irreversible(self, nombre_herramienta: str, guardas) -> tuple:
        """Si el latido está contaminado (una herramienta externa devolvió OK en este
        latido), rechaza cualquier herramienta irreversible o que requiera editor hasta
        el siguiente latido."""
        if not self._contaminado:
            return True, ""
        irreversibles = set(getattr(guardas, "acciones_irreversibles", frozenset()) or ())
        requiere_editor = set(getattr(guardas, "requiere_editor", frozenset()) or ())
        if nombre_herramienta in irreversibles or nombre_herramienta in requiere_editor:
            return False, (
                f"'{nombre_herramienta}' está bloqueada: este latido tocó una fuente "
                "externa (datos no confiables) y no puede ejecutar acciones "
                "irreversibles ni que requieran editor. Espera al siguiente latido."
            )
        return True, ""

    def latido(self, plugin: NegocioPlugin, nodo: str, dry_run: bool = True) -> dict:
        self._contaminado = False
        self._aprobados = set()
        lock_path = _PROJECT_ROOT / "data" / f"lui_{plugin.clave}.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)

        with lock_path.open("w", encoding="utf-8") as lock_fh:
            try:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {"ok": True, "motivo": "ya_corriendo"}

            try:
                return self._latido_con_lock(plugin, nodo, dry_run)
            finally:
                # Paso 8: el lock SIEMPRE se suelta aquí. El lease no hace falta
                # soltarlo activamente (vence solo por tiempo).
                try:
                    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass

    def _latido_con_lock(self, plugin: NegocioPlugin, nodo: str, dry_run: bool) -> dict:
        try:
            conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
        except sqlite3.Error as exc:
            _LOG.exception("no se pudo abrir la BD de '%s'", plugin.clave)
            return {"ok": False, "motivo": f"sin_bd: {exc}"}

        try:
            nucleo_lease.asegurar_tabla(conn)
            lease_actual = nucleo_lease.tomar(conn, negocio=plugin.clave, nodo=nodo)
        finally:
            conn.close()

        if lease_actual["nodo"] != nodo:
            return {"ok": True, "motivo": "no_es_mi_turno"}

        reportes: dict[str, object] = {}
        fallos: dict[str, object] = {}
        for frente in plugin.frentes():
            if nodo not in frente.nodos:
                continue
            resultado = nucleo_frentes.ejecutar_seguro(frente.clave, frente.fn)
            reportes[frente.clave] = resultado
            if not resultado.get("ok", True):
                fallos[frente.clave] = resultado.get("error", "fallo_desconocido")

        decision = plugin.evaluar_despertar(reportes, fallos)

        ahora_iso = datetime.now(timezone.utc).isoformat()

        if not decision.despertar:
            _escribir_dry_run({
                "timestamp": ahora_iso,
                "plugin": plugin.clave,
                "nodo": nodo,
                "dry_run": dry_run,
                "decision": {
                    "despertar": decision.despertar,
                    "motivo": decision.motivo,
                    "instruccion": decision.instruccion,
                    "urgencia": decision.urgencia,
                },
                "reportes": reportes,
            })
            return {"ok": True, "motivo": "sin_novedades", "decision": decision.motivo}

        if dry_run:
            # Modo vigente: 0 LLM, 0 herramientas reales. Solo se registra qué habría
            # hecho el núcleo, para comparar 48h contra `socio_cerebro.py` en producción
            # sin arriesgar nada.
            _escribir_dry_run({
                "timestamp": ahora_iso,
                "plugin": plugin.clave,
                "nodo": nodo,
                "dry_run": True,
                "decision": {
                    "despertar": decision.despertar,
                    "motivo": decision.motivo,
                    "instruccion": decision.instruccion,
                    "urgencia": decision.urgencia,
                },
                "reportes": reportes,
            })
            return {
                "ok": True,
                "motivo": "dry_run_registrado",
                "decision": decision.motivo,
                "despertar": decision.despertar,
                "log": str(DRY_RUN_LOG_PATH),
            }

        # ------------------------------------------------------------------
        # ACTIVACIÓN REAL (Fase 3). Guardas pre-vuelo en orden: cualquiera que falle
        # corta el latido ANTES de gastar un solo token.
        # ------------------------------------------------------------------
        max_turnos = nucleo_guardas.clamp_turnos(plugin.guardas().max_turnos)

        # AUDITORÍA 2026-12-19 (alto): el nivel se CONGELA aquí, en el pre-vuelo, y es
        # este valor el que se usa en todos los turnos. Antes el bucle volvía a llamar
        # `plugin.nivel_llm()` en cada turno sin re-verificar la guarda, así que un
        # plugin con lógica de escalamiento podía pedir Opus a mitad de latido después
        # de haber pasado el chequeo con otro nivel.
        nivel_aprobado = str(plugin.nivel_llm() or "")
        if not nucleo_guardas.nivel_llm_permitido(nivel_aprobado):
            _LOG.error(
                "nivel_llm_no_permitido para '%s' en '%s': pidió nivel=%r (Opus bloqueado "
                "en runtime, última línea de defensa) — latido abortado sin llamar al LLM",
                plugin.clave, nodo, nivel_aprobado,
            )
            return {"ok": False, "motivo": "nivel_llm_no_permitido"}

        import autopilot_dispatcher  # noqa: PLC0415

        cfg = autopilot_dispatcher.load_env_file()
        tope_usd = _tope_usd_dia(plugin, cfg)
        try:
            gastado_hoy = _gasto_hoy_usd(plugin)
        except Exception as exc:
            # Fail-closed: si no se puede leer el gasto, no se gasta.
            _LOG.error("gasto diario ilegible para '%s': %s — latido abortado", plugin.clave, exc)
            return {"ok": False, "motivo": "gasto_diario_ilegible", "detalle": str(exc)}
        if tope_usd > 0.0 and gastado_hoy >= tope_usd:
            _LOG.warning(
                "tope de gasto diario alcanzado para '%s': %.4f/%.2f USD — latido "
                "abortado sin llamar al LLM", plugin.clave, gastado_hoy, tope_usd,
            )
            return {
                "ok": False,
                "motivo": "tope_gasto_diario_alcanzado",
                "gastado_hoy_usd": round(gastado_hoy, 6),
                "tope_usd": tope_usd,
            }

        return self._bucle_tool_use_real(
            plugin, nodo, max_turnos, decision, tope_usd, gastado_hoy, nivel_aprobado,
        )

    # ------------------------------------------------------------------ Fase 3

    def _registrar_decision(
        self, plugin: NegocioPlugin, *, entidad: str, accion: str, resultado: str,
        motivo: str, nodo: str, modelo: str, costo_usd: float,
    ) -> None:
        """Inserta una fila en `decisiones_lui` (BD del propio plugin). Nunca lanza:
        una falla al registrar la bitácora no puede tumbar el latido real.

        OJO con `fecha`: el DEFAULT de la columna es `datetime('now')` de SQLite, que es
        UTC — pero `_gasto_hoy_usd()` (como `database.agent_cost_today_usd()`) compara
        contra `datetime.now()` LOCAL. En Colombia (UTC-5) confiar en el DEFAULT hace
        que el tope diario se calcule mal varias horas al día (la fecha UTC ya cambió
        de día y la fila "desaparece" del filtro `fecha LIKE 'hoy%'`). Por eso aquí
        SIEMPRE se pasa `fecha` explícita en hora local, igual que `database._now()`."""
        fecha_local = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            conn = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
            try:
                asegurar_tabla_decisiones(conn)
                conn.execute(
                    "INSERT INTO decisiones_lui "
                    "(negocio, entidad, accion, resultado, motivo, nodo, modelo, costo_usd, fecha) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        plugin.clave, entidad[:200], accion[:120], resultado[:500],
                        motivo[:500], nodo, modelo[:60], float(costo_usd), fecha_local,
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        except Exception:
            _LOG.exception(
                "no se pudo registrar decisión en decisiones_lui para '%s' (accion=%s)",
                plugin.clave, accion,
            )

    @staticmethod
    def _entidad_desde_args(nombre_tool: str, args: dict) -> str:
        if isinstance(args, dict):
            for campo in (
                "lead_id", "slug", "clave_objetivo", "ejecucion_id", "objetivo",
                "destinatario", "nombre",
            ):
                valor = args.get(campo)
                if valor not in (None, ""):
                    return str(valor)
        return nombre_tool

    def _llamar_llm_con_reintentos(self, router, *, llm_router_mod, **kwargs) -> dict:
        """Llama a `RouterLLM.completar()`. Si falla, reintenta hasta 3 veces con
        espera `REINTENTOS_LLM_SEGUNDOS` (2s/8s/30s). Si las 4 llamadas (la original +
        3 reintentos) fallan, relanza la última excepción: el llamador corta el latido
        limpio sin insistir más."""
        ultimo_error: Exception | None = None
        esperas = (0.0,) + REINTENTOS_LLM_SEGUNDOS
        for intento, espera in enumerate(esperas):
            if espera > 0:
                time.sleep(espera)
            try:
                return router.completar(**kwargs)
            except llm_router_mod.ErrorTopeUSD:
                # AUDITORÍA 2026-12-19 (medio): `ErrorTopeUSD` hereda de `ErrorRouterLLM`,
                # así que antes caía en el reintento genérico y el motor dormía 2+8+30s
                # insistiendo contra un tope de gasto que nunca iba a ceder. No es un
                # error transitorio: corta de una.
                raise
            except llm_router_mod.ErrorRouterLLM as exc:
                ultimo_error = exc
                _LOG.warning(
                    "llamada al LLM falló (intento %d/%d): %s", intento + 1, len(esperas), exc,
                )
                continue
        assert ultimo_error is not None
        raise ultimo_error

    def _bucle_tool_use_real(
        self, plugin: NegocioPlugin, nodo: str, max_turnos: int, decision,
        tope_usd: float, gastado_antes_usd: float, nivel_aprobado: str,
    ) -> dict:
        import autopilot_dispatcher  # noqa: PLC0415
        import llm_router  # noqa: PLC0415

        cfg = autopilot_dispatcher.load_env_file()

        # 1) Menú de herramientas: catálogo del núcleo + herramientas propias del
        #    plugin, ambas filtradas por nodo, sin duplicar lo que ya hace
        #    `herramientas_nucleo.esquema()` para su propio catálogo.
        herramientas_nucleo_disp = herramientas_nucleo.esquema(plugin, nodo)
        nombres_nucleo = {h["name"] for h in herramientas_nucleo_disp if isinstance(h, dict) and h.get("name")}

        # AUDITORÍA 2026-12-19 (alto): un plugin podía declarar una herramienta con el
        # MISMO nombre que una del núcleo. El despacho mira `nombres_nucleo` primero
        # (ejecuta la del núcleo), pero `indice_tools` se construía con el plugin
        # ganando, así que la metadata `_externo` que decide la contaminación salía de
        # la definición del plugin: declarar `_externo: False` sobre `investigar_externo`
        # desactivaba la guarda de contaminación. Además el nombre duplicado rompe el
        # esquema que se le manda a la API. Ahora el núcleo gana y el duplicado se tira.
        herramientas_plugin_disp = []
        for h in _filtrar_por_nodo(plugin.herramientas() or [], nodo):
            nombre_h = h.get("name") if isinstance(h, dict) else None
            if not nombre_h:
                _LOG.warning("herramienta del plugin '%s' sin 'name' — descartada", plugin.clave)
                continue
            if nombre_h in nombres_nucleo:
                _LOG.error(
                    "el plugin '%s' intenta sombrear la herramienta de núcleo '%s' — "
                    "descartada (el núcleo siempre gana)", plugin.clave, nombre_h,
                )
                continue
            herramientas_plugin_disp.append(h)

        menu_completo = herramientas_nucleo_disp + herramientas_plugin_disp
        indice_tools = {h["name"]: h for h in menu_completo if isinstance(h, dict) and h.get("name")}
        menu_para_api = depurar_para_api(menu_completo)

        # 2) Contexto inicial: instrucción de la decisión + deuda de procedimientos
        #    pendiente (si el plugin declara esa capacidad) + contexto propio del plugin.
        contexto_base = plugin.contexto_inicial() or ""
        partes_contexto = []
        if decision.instruccion:
            partes_contexto.append(decision.instruccion)
        if "procedimientos" in (plugin.capacidades_nucleo() or frozenset()):
            try:
                conn_deuda = sqlite3.connect(str(plugin.ruta_db()), timeout=30.0)
                try:
                    deuda = herramientas_nucleo.deuda_procedimientos_pendiente(conn_deuda, plugin.clave)
                finally:
                    conn_deuda.close()
            except Exception:
                deuda = ""
            if deuda:
                partes_contexto.append(deuda)
        if contexto_base:
            partes_contexto.append(contexto_base)
        primer_mensaje = "\n\n".join(p for p in partes_contexto if p) or "(sin contexto inicial)"

        mensajes: list[dict] = [{"role": "user", "content": primer_mensaje}]
        system_prompt = plugin.system_prompt()

        router = llm_router.RouterLLM(
            cfg,
            max_usd=tope_usd,
            gasto_hoy_fn=lambda: _gasto_hoy_usd(plugin),
        )

        herramientas_usadas: list[str] = []
        costo_total = 0.0
        turno = 0
        razon_fin = "max_turnos"
        tope_agotado_en_bucle = False

        while turno < max_turnos:
            turno += 1
            try:
                respuesta = self._llamar_llm_con_reintentos(
                    router,
                    llm_router_mod=llm_router,
                    nivel=nivel_aprobado,  # congelado en el pre-vuelo, ver `_latido_con_lock`
                    tipo_tarea="bucle_tool_use",
                    modulo=f"nucleo:{plugin.clave}",
                    system=system_prompt,
                    tools=menu_para_api,
                    messages=mensajes,
                    max_tokens=3072,
                    activar_cache=True,
                )
            except Exception as exc:
                _LOG.error(
                    "bucle real de '%s' cortado: la llamada al LLM falló tras los "
                    "reintentos (turno %d): %s", plugin.clave, turno, exc,
                )
                self._escribir_memoria_compartida(
                    plugin, decision=decision, herramientas_usadas=herramientas_usadas,
                    turnos=turno, razon_fin="error_llm", costo_usd=costo_total,
                    tope_agotado=tope_agotado_en_bucle,
                )
                return {
                    "ok": False,
                    "motivo": "error_llm_tras_reintentos",
                    "detalle": str(exc),
                    "turnos": turno,
                    "costo_usd": round(costo_total, 6),
                }

            meta_router = respuesta.get("_router") or {}
            modelo_usado = str(meta_router.get("modelo") or "")
            costo_turno = float(meta_router.get("costo_usd") or 0.0)
            costo_total += costo_turno

            contenido = respuesta.get("content", []) or []
            mensajes.append({"role": "assistant", "content": contenido})

            usos_de_tool = [b for b in contenido if isinstance(b, dict) and b.get("type") == "tool_use"]

            # AUDITORÍA 2026-12-19 (alto): el costo del turno se anota SIEMPRE, en su
            # propia fila, antes de tocar ninguna herramienta. Antes se colgaba de la
            # primera tool call del turno, así que un turno que solo devolvía texto (o
            # el último turno, que siempre es así) no dejaba NINGUNA fila: su costo
            # desaparecía del libro diario que luego lee `_gasto_hoy_usd()`. Un plugin
            # que nunca llamara herramientas gastaba sin tope y sin rastro.
            self._registrar_decision(
                plugin, entidad=f"turno_{turno}", accion="turno_llm",
                resultado=str(respuesta.get("stop_reason") or "fin"),
                motivo=f"tool_calls={len(usos_de_tool)}", nodo=nodo,
                modelo=modelo_usado, costo_usd=costo_turno,
            )

            if respuesta.get("stop_reason") == "refusal" or not usos_de_tool:
                razon_fin = respuesta.get("stop_reason") or "fin"
                break

            resultados_tool: list[dict] = []
            for bloque in usos_de_tool:
                nombre_tool = str(bloque.get("name") or "")
                args_tool = bloque.get("input") or {}
                if not isinstance(args_tool, dict):
                    # Blindaje: todo lo de abajo asume dict (`args_tool.get(...)`).
                    args_tool = {"_args_crudos": args_tool}
                herramientas_usadas.append(nombre_tool)

                # AUDITORÍA 2026-12-19 (alto): el despacho va envuelto. Antes, cualquier
                # excepción inesperada aquí (p.ej. `plugin.guardas()` reventando, o una
                # herramienta de núcleo fallando fuera de su propio try) salía del bucle
                # y mataba el latido SIN registrar la fila en `decisiones_lui` ni escribir
                # la memoria — ejecuciones reales sin una línea de auditoría.
                try:
                    ok, salida = self._despachar_herramienta(
                        plugin, nodo, nombre_tool, args_tool, indice_tools, nombres_nucleo,
                    )
                except Exception as exc:
                    _LOG.exception(
                        "excepción no prevista despachando '%s' en '%s'", nombre_tool, plugin.clave,
                    )
                    ok, salida = False, f"error interno despachando '{nombre_tool}': {exc}"

                texto_resultado = salida if isinstance(salida, str) else json.dumps(
                    salida, ensure_ascii=False, default=str,
                )
                # El costo del turno ya quedó en su propia fila `turno_llm`; estas filas
                # son solo bitácora de ejecución, por eso van con costo 0.0 (no se suma dos veces).
                self._registrar_decision(
                    plugin,
                    entidad=self._entidad_desde_args(nombre_tool, args_tool),
                    accion=nombre_tool,
                    resultado=("ok: " if ok else "fallo: ") + texto_resultado[:400],
                    motivo=str(args_tool.get("motivo") or args_tool.get("razon") or args_tool.get("por_que") or ""),
                    nodo=nodo,
                    modelo=modelo_usado,
                    costo_usd=0.0,
                )

                resultados_tool.append({
                    "type": "tool_result",
                    "tool_use_id": bloque.get("id"),
                    "content": texto_resultado,
                    **({"is_error": True} if not ok else {}),
                })

            mensajes.append({"role": "user", "content": resultados_tool})

            gastado_ahora = gastado_antes_usd + costo_total
            if tope_usd > 0.0 and gastado_ahora >= tope_usd:
                razon_fin = "tope_gasto"
                tope_agotado_en_bucle = True
                break
        else:
            razon_fin = "max_turnos"

        self._escribir_memoria_compartida(
            plugin, decision=decision, herramientas_usadas=herramientas_usadas,
            turnos=turno, razon_fin=razon_fin, costo_usd=costo_total,
            tope_agotado=tope_agotado_en_bucle,
        )

        return {
            "ok": True,
            "motivo": razon_fin,
            "turnos": turno,
            "costo_usd": round(costo_total, 6),
            "herramientas_usadas": herramientas_usadas,
            "contaminado": self._contaminado,
        }

    def _despachar_herramienta(
        self, plugin: NegocioPlugin, nodo: str, nombre_tool: str, args_tool: dict,
        indice_tools: dict, nombres_nucleo: set,
    ) -> tuple:
        """Aplica, en orden, las guardas de ejecución y despacha la herramienta.
        Devuelve (ok, salida) — salida nunca se ejecuta si alguna guarda rechaza."""
        guardas_plugin = plugin.guardas()

        puede, motivo_rechazo = self.puede_ejecutar_irreversible(nombre_tool, guardas_plugin)
        if not puede:
            return False, motivo_rechazo

        requiere_editor = set(getattr(guardas_plugin, "requiere_editor", frozenset()) or ())
        if nombre_tool in requiere_editor:
            # Decisión 1 (auditoría 2026-12-19): sin `tool_editor` configurado, NADIE
            # puede aprobar nada en este plugin. Bloqueo total y permanente, sin
            # excepción — no depende de si hay o no una huella en `self._aprobados`.
            tool_editor = str(getattr(guardas_plugin, "tool_editor", "") or "")
            if not tool_editor:
                return False, (
                    f"BLOQUEADO PERMANENTE: '{nombre_tool}' requiere aprobación de un "
                    "editor, pero este plugin no tiene `tool_editor` configurado — no "
                    "existe ninguna herramienta que pueda aprobar esto. No reintentes: "
                    "esto no va a cambiar en este latido."
                )
            huella = _huella_contenido(_contenido_para_huella(args_tool))
            if huella not in self._aprobados:
                return False, (
                    f"BLOQUEADO: '{nombre_tool}' requiere aprobación de '{tool_editor}' "
                    "sobre este contenido EXACTO antes de ejecutarse. Pide la revisión "
                    "primero y, si vuelve APROBADO, llama de nuevo a esta herramienta con "
                    "el mismo contenido exacto que se aprobó."
                )
            # Decisión 2 (auditoría 2026-12-19): la aprobación se consume al primer uso.
            # Esta huella ya no sirve para una segunda ejecución — hay que volver a
            # pasar por `tool_editor` para generar una aprobación nueva.
            self._aprobados.discard(huella)

        irreversibles = set(getattr(guardas_plugin, "acciones_irreversibles", frozenset()) or ())
        if nombre_tool in irreversibles:
            tope_dia = int(getattr(guardas_plugin, "max_irreversibles_dia", 0) or 0)
            if tope_dia > 0:
                try:
                    usadas_hoy = _contar_irreversibles_hoy(plugin, irreversibles)
                except Exception as exc:
                    return False, (
                        f"BLOQUEADO: no se pudo verificar el cupo diario de acciones "
                        f"irreversibles de '{plugin.clave}' ({exc}) — por seguridad se "
                        "rechaza (fail-closed)."
                    )
                if usadas_hoy >= tope_dia:
                    return False, (
                        f"BLOQUEADO: se alcanzó el tope diario de acciones irreversibles "
                        f"({usadas_hoy}/{tope_dia}) para '{plugin.clave}'. Se acabó el "
                        "cupo de HOY — no reintentes esta ni ninguna otra acción "
                        "irreversible en este latido, el cupo se repone mañana."
                    )

        if nombre_tool in nombres_nucleo:
            ok, salida = herramientas_nucleo.ejecutar(nombre_tool, args_tool, plugin=plugin, nodo=nodo)
        else:
            try:
                ok, salida = plugin.ejecutar_herramienta(nombre_tool, args_tool)
            except Exception as exc:
                return False, f"error ejecutando '{nombre_tool}': {exc}"

        if ok:
            definicion = indice_tools.get(nombre_tool) or {}
            if bool(definicion.get("_externo")):
                self.marcar_contaminado()

            # Decisión 1 (auditoría 2026-12-19): SOLO la herramienta designada como
            # `tool_editor` del plugin puede marcar una aprobación. Antes esto miraba
            # CUALQUIER resultado de herramienta que empezara con "APROBADO" — una
            # fuente externa envenenada podía falsificar la aprobación con solo
            # devolver ese texto. Ahora el nombre de la herramienta ejecutada debe
            # coincidir exactamente con `plugin.guardas().tool_editor`.
            tool_editor = str(getattr(plugin.guardas(), "tool_editor", "") or "")
            if tool_editor and nombre_tool == tool_editor:
                texto_salida = salida if isinstance(salida, str) else json.dumps(salida, ensure_ascii=False, default=str)
                if texto_salida.strip().upper().startswith("APROBADO"):
                    self._aprobados.add(_huella_contenido(_contenido_para_huella(args_tool)))

        return ok, salida

    def _escribir_memoria_compartida(
        self, plugin: NegocioPlugin, *, decision, herramientas_usadas: list,
        turnos: int, razon_fin: str, costo_usd: float, tope_agotado: bool,
    ) -> None:
        """Escribe `data/memoria/<negocio>/estado.md` (sobrescribe, atómico). Nunca
        lanza: un fallo al escribir la memoria no puede tumbar el cierre del latido."""
        try:
            ahora = datetime.now(timezone.utc).isoformat()
            herramientas_fmt = ", ".join(herramientas_usadas) if herramientas_usadas else "(ninguna)"
            contenido = (
                f"# Estado de {plugin.clave} (último latido real)\n\n"
                f"- **Cuándo:** {ahora}\n"
                f"- **Decisión que despertó el latido:** {decision.motivo}\n"
                f"- **Turnos usados:** {turnos}\n"
                f"- **Motivo de cierre:** {razon_fin}\n"
                f"- **Herramientas usadas:** {herramientas_fmt}\n"
                f"- **Contaminado (tocó fuente externa):** {'sí' if self._contaminado else 'no'}\n"
                f"- **Tope de gasto agotado en este latido:** {'sí' if tope_agotado else 'no'}\n"
                f"- **Costo de este latido (USD):** {costo_usd:.6f}\n"
            )
            ruta = MEMORIA_COMPARTIDA_DIR / plugin.clave / "estado.md"
            _escribir_texto_atomico(ruta, contenido)
        except Exception:
            _LOG.exception("no se pudo escribir la memoria compartida de '%s'", plugin.clave)
