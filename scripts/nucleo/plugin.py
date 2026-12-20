"""Contrato genérico de la Fase 2: cualquier negocio que `MotorLui` pueda correr debe
implementar `NegocioPlugin`. Diseño ya aprobado — se copia tal cual, es el corazón del
sistema multi-negocio/multi-nodo.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Decision:
    despertar: bool
    motivo: str
    instruccion: str = ""
    urgencia: str = "normal"


@dataclass(frozen=True)
class Frente:
    clave: str
    fn: object
    nodos: frozenset
    critico: bool = False


@dataclass(frozen=True)
class Guardas:
    max_turnos: int = 7
    max_usd_dia: float = 0.50
    clave_tope_env: str = ""
    acciones_irreversibles: frozenset = field(default_factory=frozenset)
    max_irreversibles_dia: int = 15
    requiere_editor: frozenset = field(default_factory=frozenset)
    # Decisión 1 (auditoría 2026-12-19): nombre de la ÚNICA herramienta cuyo resultado
    # puede marcar una aprobación para las acciones en `requiere_editor`. Vacío = nadie
    # puede aprobar nada en este plugin — bloqueo TOTAL y permanente de esas acciones,
    # sin excepción ni "pasa igual".
    tool_editor: str = ""


class NegocioPlugin(ABC):
    clave: str
    nombre_humano: str

    @abstractmethod
    def frentes(self) -> list: ...
    @abstractmethod
    def evaluar_despertar(self, reportes: dict, fallos: dict) -> Decision: ...
    @abstractmethod
    def system_prompt(self) -> str: ...
    @abstractmethod
    def contexto_inicial(self) -> str: ...
    @abstractmethod
    def herramientas(self) -> list: ...
    @abstractmethod
    def nivel_llm(self) -> str: ...
    @abstractmethod
    def ejecutar_herramienta(self, nombre: str, args: dict): ...
    @abstractmethod
    def pulso(self) -> dict: ...
    @abstractmethod
    def guardas(self) -> Guardas: ...
    @abstractmethod
    def ruta_db(self): ...

    def intervalo_seg(self) -> int:
        return 900

    def capacidades_nucleo(self):
        """Fase 2 (investigación/procedimientos): qué capacidades del núcleo (p. ej.
        herramientas de investigación en `herramientas_nucleo.py`) puede usar este
        plugin. Default vacío — método NO abstracto para no romper plugins existentes
        que todavía no lo implementan."""
        return frozenset()
