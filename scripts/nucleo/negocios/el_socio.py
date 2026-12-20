"""`PluginElSocio`: envuelve (no reescribe) `sales_agent.py` y `socio_cerebro.py` para
que el negocio "El Socio" pueda correr dentro de `MotorLui`. Hoy solo se usa en modo
`--dry-run` vía `scripts/lui_nucleo.py` — nada de esto se activa en producción todavía.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent
_PROJECT_ROOT = _SCRIPTS_DIR.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

import autopilot_dispatcher  # noqa: E402
import database  # noqa: E402
import llm_router  # noqa: E402
import sales_agent  # noqa: E402
import socio_cerebro  # noqa: E402

from scripts.nucleo.plugin import Decision, Frente, Guardas, NegocioPlugin  # noqa: E402


def _contar_leads_pendientes() -> dict:
    """Frente mínimo de solo lectura: cuenta leads en `stage='nuevo_lead'` vía SQL,
    sin tocar IMAP/SMTP ni nada con efecto secundario real. Suficiente para que el
    dry-run tenga un reporte con el que comparar, sin arriesgar nada."""
    with database.conectar() as conn:
        fila = conn.execute(
            "SELECT COUNT(*) FROM leads WHERE stage = 'nuevo_lead'"
        ).fetchone()
    return {"leads_pendientes": int(fila[0]) if fila else 0}


class PluginElSocio(NegocioPlugin):
    clave = "el_socio"
    nombre_humano = "El Socio"

    def ruta_db(self):
        return database.DB_PATH

    def frentes(self) -> list:
        # En dry-run no debe haber efectos secundarios de verdad: un solo frente de
        # solo-lectura por ahora. Se completa en la fase de activación real.
        return [
            Frente(
                clave="leads_pendientes",
                fn=_contar_leads_pendientes,
                nodos=frozenset({"mac", "s5"}),
                critico=False,
            ),
        ]

    def evaluar_despertar(self, reportes: dict, fallos: dict) -> Decision:
        # Reusa la función YA existente en `socio_cerebro.py` (0 tokens). `fallos` aquí
        # es el de ESTE latido únicamente (no el histórico de fallos consecutivos que
        # usa `socio_cerebro.py` en producción) — para el dry-run es suficiente; si se
        # activa de verdad, este adaptador debe leerlo de `database.get_settings()`
        # igual que hace `correr_latido_autonomo()`.
        cfg = autopilot_dispatcher.load_env_file()
        ajustes = database.get_settings()
        fallos_consecutivos = {clave: 1 for clave in fallos}
        resultado = socio_cerebro.evaluar_disparo_lui_cero_tokens(
            cfg, ajustes, fallos_consecutivos=fallos_consecutivos,
        )
        motivo = str(resultado.get("motivo", ""))
        return Decision(
            despertar=bool(resultado.get("despertar")),
            motivo=motivo,
            instruccion=str(resultado.get("instruccion", "")),
            urgencia="alta" if motivo.startswith("evento_") or motivo.startswith("ventana_fija") else "normal",
        )

    def system_prompt(self) -> str:
        # Solo lectura: arma el prompt de texto, no ejecuta nada. Se usa tal cual en
        # producción (`CerebroAutonomoLui`); aquí se reutiliza sin instanciar el agente.
        return sales_agent.construir_system_prompt_lui()

    def contexto_inicial(self) -> str:
        # Placeholder de dry-run: el contexto real de arranque (memoria + estado) lo
        # arma `CerebroAutonomoLui` leyendo archivos por herramienta, no de una vez.
        # Se completa en la fase de activación real.
        return ""

    def herramientas(self) -> list:
        # Lista real (constante del módulo, sin efectos secundarios de importar):
        # en dry-run nunca se invoca ninguna, así que es seguro exponerla tal cual.
        return list(sales_agent.HERRAMIENTAS_LUI)

    def nivel_llm(self) -> str:
        return llm_router.NIVEL_ESTANDAR

    def ejecutar_herramienta(self, nombre: str, args: dict):
        # NUNCA se llama en dry-run. Pendiente de completar en la fase de activación
        # real: ahí debe delegar en una instancia real de `sales_agent.CerebroAutonomoLui`.
        raise NotImplementedError(
            "ejecutar_herramienta() de PluginElSocio está pendiente de la fase de "
            "activación real — no se invoca en modo --dry-run."
        )

    def pulso(self) -> dict:
        return {"clave": self.clave, "nombre_humano": self.nombre_humano}

    def guardas(self) -> Guardas:
        return Guardas(
            max_turnos=7,
            clave_tope_env="SALES_AGENT_MAX_DAILY_USD",
            requiere_editor=frozenset({"enviar_correo"}),
            # Decisión 1 (auditoría 2026-12-19): la ÚNICA herramienta que puede aprobar
            # un borrador para `enviar_correo` es `revisar_borrador` (nombre exacto en
            # `sales_agent.HERRAMIENTAS_LUI`).
            tool_editor="revisar_borrador",
            # Punto 3 (auditoría 2026-12-19): `enviar_correo` y `llamar_emergencia` son
            # irreversibles de verdad (correo real enviado / llamada real activada) —
            # el tope `max_irreversibles_dia` (default 15, heredado de Guardas) aplica
            # a ambas.
            acciones_irreversibles=frozenset({"enviar_correo", "llamar_emergencia"}),
        )
