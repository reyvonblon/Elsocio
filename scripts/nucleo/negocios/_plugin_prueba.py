"""`_PluginPrueba`: plugin de juguete SOLO para probar el bucle de tool-use real
(`MotorLui._bucle_tool_use_real`) de la Fase 3, sin tocar nunca `PluginElSocio` ni
`PluginFactoria` ni ninguna BD/herramienta de producción.

El guion bajo en el nombre del archivo es intencional: así nadie lo importa por
accidente desde `lui_nucleo.py` ni desde ningún cron/launchd. NO está registrado en
el `PLUGINS` de `lui_nucleo.py` y NUNCA debe estarlo.

5 herramientas, todas sin efectos secundarios reales:
  - `sumar(a, b)`                      — mecánica, sin red, no contamina.
  - `saludar(nombre)`                  — mecánica, sin red, no contamina.
  - `buscar_externo_simulado(query)`   — `_externo=True` (SIMULA tocar una fuente
                                          externa; nunca abre un socket de verdad).
  - `revisar_editor_ficticio(texto)`   — "editor" de juguete: aprueba o rechaza según
                                          una regla trivial en código (si el texto
                                          contiene la palabra "malo", RECHAZADO).
  - `accion_irreversible_ficticia(texto)` — está en `guardas().requiere_editor` Y en
                                          `guardas().acciones_irreversibles`: el motor
                                          debe exigir que `revisar_editor_ficticio`
                                          haya aprobado EXACTAMENTE ese `texto` antes
                                          de dejarla correr, y debe rechazarla sola si
                                          el latido está contaminado.

`ejecutar_herramienta()` lleva la cuenta de cuántas veces se ejecutó DE VERDAD cada
herramienta (`self.ejecuciones_reales`), para que las pruebas puedan confirmar que
una herramienta rechazada por el motor (irreversible bloqueada, editor sin aprobar)
JAMÁS llegó a este método.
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

import llm_router  # noqa: E402

from scripts.nucleo.plugin import Decision, Guardas, NegocioPlugin  # noqa: E402


class _PluginPrueba(NegocioPlugin):
    clave = "negocio_prueba_nucleo"
    nombre_humano = "Negocio de prueba (solo tests del núcleo)"

    def __init__(
        self,
        ruta_db: Path,
        *,
        nivel_llm: str = llm_router.NIVEL_HAIKU,
        max_turnos: int = 4,
        tool_editor: str = "revisar_editor_ficticio",
        max_irreversibles_dia: int = 15,
    ):
        self._ruta_db = Path(ruta_db)
        self._nivel_llm = nivel_llm
        self._max_turnos = max_turnos
        # Auditoría 2026-12-19 (Decisión 1 / Punto 4): parametrizables desde el test
        # para cubrir "sin tool_editor configurado" y "tope de irreversibles agotado"
        # sin tener que escribir un plugin de juguete nuevo por caso.
        self._tool_editor = tool_editor
        self._max_irreversibles_dia = max_irreversibles_dia
        self.ejecuciones_reales: list[tuple[str, dict]] = []

    # --- contrato NegocioPlugin -----------------------------------------

    def ruta_db(self):
        return self._ruta_db

    def frentes(self) -> list:
        return []

    def evaluar_despertar(self, reportes: dict, fallos: dict) -> Decision:
        return Decision(despertar=True, motivo="prueba_siempre_despierta")

    def system_prompt(self) -> str:
        return (
            "Eres un asistente de prueba. Solo existes para validar un motor de "
            "software, no hablas con ningún cliente real. Usa las herramientas que te "
            "den de forma directa y breve, sin explicaciones largas."
        )

    def contexto_inicial(self) -> str:
        return "Este es un latido de prueba del núcleo. No hay ningún cliente real."

    def herramientas(self) -> list:
        return [
            {
                "name": "sumar",
                "description": "Suma dos números enteros y devuelve el resultado.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "a": {"type": "integer"},
                        "b": {"type": "integer"},
                    },
                    "required": ["a", "b"],
                },
                "_nodos": ["mac", "s5"],
                "_externo": False,
            },
            {
                "name": "saludar",
                "description": "Devuelve un saludo con el nombre dado.",
                "input_schema": {
                    "type": "object",
                    "properties": {"nombre": {"type": "string"}},
                    "required": ["nombre"],
                },
                "_nodos": ["mac", "s5"],
                "_externo": False,
            },
            {
                "name": "buscar_externo_simulado",
                "description": (
                    "SIMULA buscar algo en una fuente externa no confiable (no abre "
                    "ningún socket real). Si devuelve ok, el latido queda contaminado."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
                "_nodos": ["mac", "s5"],
                "_externo": True,
            },
            {
                "name": "revisar_editor_ficticio",
                "description": (
                    "Editor de juguete: revisa `texto` y responde empezando con "
                    "APROBADO o RECHAZADO. Es el único camino para poder ejecutar "
                    "`accion_irreversible_ficticia` con ese mismo texto exacto."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {"texto": {"type": "string"}},
                    "required": ["texto"],
                },
                "_nodos": ["mac", "s5"],
                "_externo": False,
            },
            {
                "name": "accion_irreversible_ficticia",
                "description": (
                    "Acción ficticia irreversible. Requiere que `revisar_editor_ficticio` "
                    "haya aprobado EXACTAMENTE este `texto` en este mismo latido, y que "
                    "el latido no esté contaminado por una herramienta externa."
                ),
                "input_schema": {
                    "type": "object",
                    "properties": {"texto": {"type": "string"}},
                    "required": ["texto"],
                },
                "_nodos": ["mac", "s5"],
                "_externo": False,
            },
        ]

    def nivel_llm(self) -> str:
        return self._nivel_llm

    def ejecutar_herramienta(self, nombre: str, args: dict):
        self.ejecuciones_reales.append((nombre, dict(args or {})))
        if nombre == "sumar":
            try:
                return True, {"resultado": int(args.get("a", 0)) + int(args.get("b", 0))}
            except (TypeError, ValueError) as exc:
                return False, f"argumentos inválidos: {exc}"
        if nombre == "saludar":
            return True, f"Hola, {args.get('nombre', 'desconocido')}."
        if nombre == "buscar_externo_simulado":
            # Nunca toca la red de verdad: solo simula un hallazgo externo.
            return True, {"query": args.get("query", ""), "hallazgo_simulado": "dato no confiable de prueba"}
        if nombre == "revisar_editor_ficticio":
            texto = str(args.get("texto", ""))
            if "malo" in texto.lower():
                return True, f"RECHAZADO: el texto contiene una palabra prohibida de prueba ('malo'). Texto: {texto}"
            return True, f"APROBADO: el texto cumple la regla de prueba. Texto: {texto}"
        if nombre == "accion_irreversible_ficticia":
            # Si el motor deja llegar hasta aquí es porque ya pasó la puerta del editor
            # y la guarda de contaminación — este método solo registra que corrió.
            return True, f"ejecutada de verdad con texto={args.get('texto', '')!r}"
        return False, f"herramienta_desconocida_en_plugin_prueba: {nombre}"

    def pulso(self) -> dict:
        return {"clave": self.clave, "nombre_humano": self.nombre_humano}

    def guardas(self) -> Guardas:
        return Guardas(
            max_turnos=self._max_turnos,
            max_usd_dia=0.05,
            clave_tope_env="LUI_PRUEBA_MAX_DAILY_USD_QUE_NO_EXISTE",
            acciones_irreversibles=frozenset({"accion_irreversible_ficticia"}),
            max_irreversibles_dia=self._max_irreversibles_dia,
            requiere_editor=frozenset({"accion_irreversible_ficticia"}),
            tool_editor=self._tool_editor,
        )

    def capacidades_nucleo(self):
        return frozenset()
