#!/usr/bin/env python3
"""Router multimodelo ligero para Lui (El Socio). Solo stdlib (urllib) + SQLite.

Centraliza todas las llamadas a LLMs (correos + Reels) en 3 niveles configurables por `.env`:
  - NIVEL_BARATO   : GPU local (`LOCAL_GPU_BASE_URL`) o OpenRouter (`OPENROUTER_API_KEY`).
                     Fallback automático a **Claude Haiku** (`LLM_MODEL_HAIKU`).
                     Restringido en código SOLO a tareas mecánicas (`TAREAS_BARATAS_PERMITIDAS`).
                     Escala automáticamente a Sonnet ante JSON inválido, respuesta vacía o `confianza="baja"`.
  - NIVEL_ESTANDAR : Anthropic Sonnet (`LLM_MODEL_ESTANDAR` / `SALES_AGENT_MODEL`) con Prompt Caching nativo.
                     Piso mínimo obligatorio para bucle Tool Use, correos, `revisar_borrador`, ganchos y guiones de Reels.
  - NIVEL_OPUS     : Anthropic Opus (`LLM_MODEL_OPUS`), bloqueado salvo motivos autorizados
                     (`cliente_alto_valor`, `estrategia_compleja`, `brief_claude_code`) y degradado
                     automáticamente a Sonnet si gasto >= 50% del tope diario o >= 2 llamadas/día.

Respeta siempre el tope diario global de USD en SQLite antes de cualquier llamada paga.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Callable

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

NIVEL_BARATO = "barato"
NIVEL_HAIKU = "haiku"
NIVEL_ESTANDAR = "estandar"
NIVEL_OPUS = "opus"

# Tareas de diagnóstico/operación (puente Mac-S5, chats cortos de estado) que piden
# explícitamente NIVEL_HAIKU: no son mecánicas (así que no bajan a NIVEL_BARATO) pero
# tampoco necesitan la calidad de Sonnet.
TAREAS_HAIKU_PERMITIDAS = frozenset({
    "diagnostico_puente",
    "chat_operacion",
    "followup_rutina",
    "calificacion_intermedia",
})

MOTIVOS_OPUS_PERMITIDOS = frozenset({
    "cliente_alto_valor",
    "estrategia_compleja",
    "brief_claude_code",
})

# Piso mínimo en código: estas tareas NUNCA pueden bajar a NIVEL_BARATO.
TAREAS_PISO_ESTANDAR = frozenset({
    "bucle_tool_use",
    "redaccion_correo",
    "revisar_borrador",
    "guion_reel",
    "gancho_reel",
})

# Únicas tareas mecánicas autorizadas para correr en NIVEL_BARATO.
TAREAS_BARATAS_PERMITIDAS = frozenset({
    "clasificar_respuesta_imap",
    "resumir_texto_corto",
    "limpieza_texto",
    "metadatos_hashtags",
    "formato_json_tecnico",
})

MODELO_BARATO_DEFECTO = "qwen/qwen-2.5-72b-instruct:free"
MODELO_HAIKU_DEFECTO = "claude-haiku-4-5"
MODELO_ESTANDAR_DEFECTO = "claude-sonnet-5"
MODELO_OPUS_DEFECTO = "claude-opus-5"
MODELO_LOCAL_DEFECTO = "qwen2.5:14b"

DEFAULT_MAX_DAILY_USD = 0.95
DEFAULT_OPUS_MAX_DAILY_CALLS = 2
DEFAULT_OPUS_BUDGET_RATIO = 0.50

MAX_REINTENTOS = 2
PAUSA_REINTENTO = 1.5
TIMEOUT_HTTP = 120
LOCAL_GPU_CONNECT_TIMEOUT = 2  # timeout corto para GPU local apagada -> fallback inmediato

PRECIOS_USD_MTOK = {
    "claude-haiku-4-5": {"entrada": 1.00, "salida": 5.00, "cache_escritura": 1.25, "cache_lectura": 0.10},
    "claude-sonnet-5": {"entrada": 2.00, "salida": 10.00, "cache_escritura": 2.50, "cache_lectura": 0.20},
    "claude-sonnet-5-5": {"entrada": 2.00, "salida": 10.00, "cache_escritura": 2.50, "cache_lectura": 0.20},
    "claude-opus-5": {"entrada": 5.00, "salida": 25.00, "cache_escritura": 6.25, "cache_lectura": 0.50},
}

_RE_CONFIANZA_BAJA = re.compile(r'confianza["\']?\s*[:=]\s*["\']?baja\b', re.IGNORECASE)


class ErrorRouterLLM(Exception):
    """Error unificado del router multimodelo."""


class ErrorTopeUSD(ErrorRouterLLM):
    """Se alcanzó el tope diario de USD en SQLite."""


def vram_disponible() -> bool:
    """False si Blender está renderizando en la HP (ver `vram_lock`). Nunca rompe el router."""
    try:
        import vram_lock  # noqa: PLC0415

        return not vram_lock.activo()
    except Exception:
        return True


def _leer_var(cfg: dict[str, str], clave: str, defecto: str = "") -> str:
    val = (os.environ.get(clave) or cfg.get(clave) or "").strip()
    return val if val else defecto


def _tarifa_anthropic(modelo: str) -> dict[str, float]:
    m = (modelo or "").strip().lower()
    if m in PRECIOS_USD_MTOK:
        return PRECIOS_USD_MTOK[m]
    if "haiku" in m:
        return PRECIOS_USD_MTOK[MODELO_HAIKU_DEFECTO]
    if "opus" in m:
        return PRECIOS_USD_MTOK[MODELO_OPUS_DEFECTO]
    return PRECIOS_USD_MTOK[MODELO_ESTANDAR_DEFECTO]


def calcular_costo_usd(proveedor: str, modelo: str, uso: dict) -> float:
    """Calcula el costo real diferenciando entrada, salida, escritura caché y lectura caché."""
    if proveedor == "local_gpu":
        return 0.0
    if proveedor == "openrouter":
        if ":free" in (modelo or "").lower():
            return 0.0
        return round(
            (int(uso.get("input_tokens", 0)) * 0.20 + int(uso.get("output_tokens", 0)) * 0.60) / 1_000_000,
            8,
        )
    p = _tarifa_anthropic(modelo)
    return round(
        (int(uso.get("input_tokens", 0)) * p["entrada"]
         + int(uso.get("output_tokens", 0)) * p["salida"]
         + int(uso.get("cache_creation_input_tokens", 0)) * p["cache_escritura"]
         + int(uso.get("cache_read_input_tokens", 0)) * p["cache_lectura"]) / 1_000_000,
        8,
    )


def _post_json(url: str, headers: dict[str, str], payload: dict, timeout: int = TIMEOUT_HTTP) -> dict:
    datos = json.dumps(payload).encode("utf-8")
    ultimo = ""
    for intento in range(MAX_REINTENTOS + 1):
        req = urllib.request.Request(url, data=datos, method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            detalle = ""
            try:
                detalle = err.read().decode("utf-8")[:300]
            except Exception:
                pass
            ultimo = f"HTTP {err.code}: {detalle}"
            transitorio = err.code == 429 or 500 <= err.code < 600
            if not transitorio or intento == MAX_REINTENTOS:
                raise ErrorRouterLLM(ultimo) from None
            time.sleep(PAUSA_REINTENTO * (intento + 1))
        except urllib.error.URLError as err:
            ultimo = f"red: {err.reason}"
            if intento == MAX_REINTENTOS:
                raise ErrorRouterLLM(ultimo) from None
            time.sleep(PAUSA_REINTENTO * (intento + 1))
    raise ErrorRouterLLM(ultimo or "sin respuesta")


def _extraer_texto_system(system: object) -> str:
    if isinstance(system, str):
        return system
    if isinstance(system, list):
        return "\n\n".join(str(b.get("text") or "") for b in system if isinstance(b, dict) and b.get("text"))
    return ""


def _aplicar_prompt_caching(
    system: object,
    tools: list[dict] | None,
) -> tuple[object, list[dict] | None]:
    """Activa `cache_control: {"type": "ephemeral"}` sobre system prompt y esquema de tools."""
    sys_out = system
    if isinstance(system, str) and system.strip():
        sys_out = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
    elif isinstance(system, list) and system:
        bloques = [dict(b) if isinstance(b, dict) else b for b in system]
        if isinstance(bloques[-1], dict) and "cache_control" not in bloques[-1]:
            bloques[-1]["cache_control"] = {"type": "ephemeral"}
        sys_out = bloques

    tools_out = tools
    if isinstance(tools, list) and tools:
        clonados = [dict(t) for t in tools]
        if "cache_control" not in clonados[-1]:
            clonados[-1]["cache_control"] = {"type": "ephemeral"}
        tools_out = clonados

    return sys_out, tools_out


def _mensajes_a_openai(system: object, messages: list[dict]) -> list[dict]:
    salida: list[dict] = []
    sys_txt = _extraer_texto_system(system).strip()
    if sys_txt:
        salida.append({"role": "system", "content": sys_txt})
    for m in messages:
        role = m.get("role", "user")
        content = m.get("content", "")
        if isinstance(content, list):
            partes = []
            for b in content:
                if isinstance(b, dict):
                    if b.get("type") == "text" and b.get("text"):
                        partes.append(str(b["text"]))
                    elif b.get("type") == "tool_result":
                        partes.append(str(b.get("content") or ""))
            content = "\n".join(partes)
        salida.append({"role": role, "content": str(content)})
    return salida


def _normalizar_respuesta_openai(raw: dict) -> dict:
    choices = raw.get("choices") or []
    msg = (choices[0].get("message") or {}) if choices else {}
    texto = str(msg.get("content") or "").strip()
    finish = str((choices[0].get("finish_reason") or "stop") if choices else "stop")
    usage_raw = raw.get("usage") or {}
    uso = {
        "input_tokens": int(usage_raw.get("prompt_tokens") or 0),
        "output_tokens": int(usage_raw.get("completion_tokens") or 0),
    }
    return {
        "stop_reason": "end_turn" if finish in ("stop", "end_turn") else finish,
        "content": [{"type": "text", "text": texto}] if texto else [],
        "usage": uso,
    }


def _extraer_texto_respuesta(resp: dict) -> str:
    return "\n".join(
        str(b.get("text") or "") for b in (resp.get("content") or []) if isinstance(b, dict) and b.get("type") == "text"
    ).strip()


def _motivo_escalamiento_barato(resp: dict, *, esperar_json: bool = False) -> str:
    """Detecta salida vacía, JSON inválido o `confianza="baja"` en NIVEL_BARATO."""
    texto = _extraer_texto_respuesta(resp)
    if not texto:
        return "respuesta_vacia"
    if _RE_CONFIANZA_BAJA.search(texto):
        return "confianza_baja"
    if esperar_json:
        limpio = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto, flags=re.IGNORECASE).strip()
        try:
            dato = json.loads(limpio)
        except Exception:
            return "json_invalido"
        if isinstance(dato, dict) and str(dato.get("confianza") or "").strip().lower() == "baja":
            return "confianza_baja"
    return ""


class RouterLLM:
    """Router multimodelo con pisos de calidad, Prompt Caching, escalamiento y tope USD global."""

    def __init__(
        self,
        cfg: dict[str, str],
        *,
        max_usd: float = DEFAULT_MAX_DAILY_USD,
        gasto_hoy_fn: Callable[[], float] | None = None,
        llamadas_opus_hoy_fn: Callable[[], int] | None = None,
        llamador_anthropic: Callable[[str, dict], dict] | None = None,
    ):
        self.cfg = cfg or {}
        self.max_usd = max(0.0, float(max_usd))
        self._gasto_hoy_fn = gasto_hoy_fn
        self._llamadas_opus_hoy_fn = llamadas_opus_hoy_fn
        self._llamador_anthropic = llamador_anthropic
        self._opus_calls_sesion = 0

    def gasto_hoy_usd(self) -> float:
        if self._gasto_hoy_fn is not None:
            return float(self._gasto_hoy_fn())
        try:
            import database  # noqa: PLC0415

            return float(database.agent_cost_today_usd()) if database.DB_PATH.exists() else 0.0
        except Exception:
            return 0.0

    def max_opus_diarias(self) -> int:
        raw = _leer_var(self.cfg, "LLM_OPUS_MAX_DAILY_CALLS", str(DEFAULT_OPUS_MAX_DAILY_CALLS))
        try:
            return max(0, int(raw))
        except ValueError:
            return DEFAULT_OPUS_MAX_DAILY_CALLS

    def llamadas_opus_hoy(self) -> int:
        if self._llamadas_opus_hoy_fn is not None:
            return int(self._llamadas_opus_hoy_fn()) + self._opus_calls_sesion
        try:
            import database  # noqa: PLC0415

            if not database.DB_PATH.exists():
                return self._opus_calls_sesion
            hoy = datetime.now().strftime("%Y-%m-%d")
            with database._conn() as conn:
                row = conn.execute(
                    "SELECT COUNT(*) FROM agent_log WHERE fecha LIKE ? AND LOWER(modelo) LIKE '%opus%'",
                    (f"{hoy}%",),
                ).fetchone()
                return int(row[0] if row else 0) + self._opus_calls_sesion
        except Exception:
            return self._opus_calls_sesion

    def _modelo_haiku(self) -> str:
        return _leer_var(self.cfg, "LLM_MODEL_HAIKU", MODELO_HAIKU_DEFECTO)

    def _modelo_estandar(self) -> str:
        return _leer_var(
            self.cfg, "LLM_MODEL_ESTANDAR", _leer_var(self.cfg, "SALES_AGENT_MODEL", MODELO_ESTANDAR_DEFECTO)
        )

    def resolver_destino(
        self,
        nivel: str,
        *,
        tipo_tarea: str = "",
        motivo_opus: str = "",
        requiere_tools: bool = False,
    ) -> dict[str, object]:
        """Resuelve proveedor y modelo respetando pisos mínimos por tarea, Haiku y candados de Opus."""
        nivel_norm = (nivel or NIVEL_ESTANDAR).strip().lower()
        tarea_norm = (tipo_tarea or "").strip().lower()
        modelo_haiku = self._modelo_haiku()
        modelo_estandar = self._modelo_estandar()
        modelo_opus = _leer_var(self.cfg, "LLM_MODEL_OPUS", MODELO_OPUS_DEFECTO)
        modelo_barato = _leer_var(self.cfg, "LLM_MODEL_BARATO", MODELO_BARATO_DEFECTO)
        local_url = _leer_var(self.cfg, "LOCAL_GPU_BASE_URL", "")
        openrouter_key = _leer_var(self.cfg, "OPENROUTER_API_KEY", "")

        # Piso mínimo en código: bucle Tool Use, correos, revisar_borrador, ganchos/guiones de Reels NUNCA bajan a barato.
        if nivel_norm == NIVEL_BARATO and (
            requiere_tools
            or tarea_norm in TAREAS_PISO_ESTANDAR
            or (tarea_norm and tarea_norm not in TAREAS_BARATAS_PERMITIDAS)
        ):
            return {
                "nivel_efectivo": NIVEL_ESTANDAR,
                "proveedor": "anthropic",
                "modelo": modelo_estandar,
                "fallback": True,
                "motivo_fallback": f"piso_calidad_minimo_estandar:{tarea_norm or 'tool_use'}",
            }

        # NIVEL_OPUS: bloqueado sin motivo autorizado, si gasto >= 50% del tope o >= max llamadas/día
        if nivel_norm == NIVEL_OPUS:
            opus_bloqueado = _leer_var(self.cfg, "LLM_OPUS_BLOQUEADO", "").lower() in ("1", "true", "yes", "si")
            motivo_limpio = (motivo_opus or "").strip().lower()
            if opus_bloqueado or motivo_limpio not in MOTIVOS_OPUS_PERMITIDOS:
                return {
                    "nivel_efectivo": NIVEL_ESTANDAR,
                    "proveedor": "anthropic",
                    "modelo": modelo_estandar,
                    "fallback": True,
                    "motivo_fallback": "opus_bloqueado_sin_motivo_autorizado",
                }
            gasto_actual = self.gasto_hoy_usd()
            if self.max_usd > 0.0 and gasto_actual >= (self.max_usd * DEFAULT_OPUS_BUDGET_RATIO):
                return {
                    "nivel_efectivo": NIVEL_ESTANDAR,
                    "proveedor": "anthropic",
                    "modelo": modelo_estandar,
                    "fallback": True,
                    "motivo_fallback": "opus_degradado_50pct_presupuesto",
                }
            if self.llamadas_opus_hoy() >= self.max_opus_diarias():
                return {
                    "nivel_efectivo": NIVEL_ESTANDAR,
                    "proveedor": "anthropic",
                    "modelo": modelo_estandar,
                    "fallback": True,
                    "motivo_fallback": "opus_degradado_tope_llamadas_dia",
                }
            return {
                "nivel_efectivo": NIVEL_OPUS,
                "proveedor": "anthropic",
                "modelo": modelo_opus,
                "fallback": False,
                "motivo_fallback": "",
            }

        # NIVEL_HAIKU: diagnóstico/operación (puente, follow-ups de rutina, calificación
        # intermedia). No es mecánico (no baja a NIVEL_BARATO) pero no necesita Sonnet.
        if nivel_norm == NIVEL_HAIKU:
            return {
                "nivel_efectivo": NIVEL_HAIKU,
                "proveedor": "anthropic",
                "modelo": modelo_haiku,
                "fallback": False,
                "motivo_fallback": "",
            }

        # NIVEL_BARATO (solo tareas mecánicas permitidas): GPU local -> OpenRouter -> Claude Haiku
        if nivel_norm == NIVEL_BARATO:
            hp_ocupada = local_url and not vram_disponible()
            if local_url and not hp_ocupada:
                return {
                    "nivel_efectivo": NIVEL_BARATO,
                    "proveedor": "local_gpu",
                    "modelo": _leer_var(self.cfg, "LOCAL_GPU_MODEL", MODELO_LOCAL_DEFECTO),
                    "base_url": local_url.rstrip("/"),
                    "fallback": False,
                    "motivo_fallback": "",
                }
            if openrouter_key:
                return {
                    "nivel_efectivo": NIVEL_BARATO,
                    "proveedor": "openrouter",
                    "modelo": modelo_barato,
                    "fallback": hp_ocupada,
                    "motivo_fallback": "hp_vram_ocupada_por_blender" if hp_ocupada else "",
                }
            return {
                "nivel_efectivo": NIVEL_BARATO,
                "proveedor": "anthropic",
                "modelo": modelo_haiku,
                "fallback": True,
                "motivo_fallback": "hp_vram_ocupada_por_blender" if hp_ocupada else "sin_openrouter_fallback_haiku",
            }

        return {
            "nivel_efectivo": NIVEL_ESTANDAR,
            "proveedor": "anthropic",
            "modelo": modelo_estandar,
            "fallback": False,
            "motivo_fallback": "",
        }

    def _verificar_tope_usd(self, proveedor: str, modelo: str) -> None:
        if proveedor == "local_gpu" or (proveedor == "openrouter" and ":free" in modelo.lower()):
            return
        gastado = self.gasto_hoy_usd()
        if self.max_usd > 0.0 and gastado >= self.max_usd:
            raise ErrorTopeUSD(
                f"Tope diario de gasto USD alcanzado ({gastado:.4f}/{self.max_usd:.2f} USD)."
            )

    def _invocar_anthropic(self, cuerpo: dict) -> dict:
        api_key = _leer_var(self.cfg, "ANTHROPIC_API_KEY", "")
        if not api_key:
            raise ErrorRouterLLM("Falta ANTHROPIC_API_KEY en .env.")
        if self._llamador_anthropic is not None:
            return self._llamador_anthropic(api_key, cuerpo)
        return _post_json(
            ANTHROPIC_API_URL,
            headers={
                "content-type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": ANTHROPIC_VERSION,
            },
            payload=cuerpo,
        )

    def _invocar_openai_compatible(self, url: str, api_key: str, modelo: str, *,
                                   system: object, messages: list[dict], max_tokens: int,
                                   timeout: int = TIMEOUT_HTTP, sin_reintentos: bool = False) -> dict:
        headers = {"content-type": "application/json"}
        if api_key:
            headers["authorization"] = f"Bearer {api_key}"
        if "openrouter.ai" in url:
            headers["HTTP-Referer"] = "https://reyvonblon.github.io"
            headers["X-Title"] = "El Socio - Lui Router"
        payload = {
            "model": modelo,
            "max_tokens": max_tokens,
            "messages": _mensajes_a_openai(system, messages),
        }
        if sin_reintentos:
            import socket as _sock  # noqa: PLC0415
            import urllib.parse as _uparse  # noqa: PLC0415

            parsed = _uparse.urlparse(url)
            host = parsed.hostname or ""
            port = parsed.port or (443 if parsed.scheme == "https" else 80)
            try:
                with _sock.create_connection((host, port), timeout=timeout):
                    pass
            except Exception as err:
                raise ErrorRouterLLM(f"local_gpu_unreachable_2s: {err}") from None
            datos = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=datos, method="POST", headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    raw = json.loads(resp.read().decode("utf-8"))
            except Exception as err:
                raise ErrorRouterLLM(f"local_gpu_read_error: {err}") from None
        else:
            raw = _post_json(url, headers=headers, payload=payload, timeout=timeout)
        return _normalizar_respuesta_openai(raw)

    def _registrar_escalamiento(self, modulo: str, tipo_tarea: str, motivo: str, modelo_destino: str) -> None:
        try:
            import database  # noqa: PLC0415

            if database.DB_PATH.exists():
                prefijo = f"{modulo}:" if modulo else "router:"
                database.log_agent_action(
                    lead_id=None,
                    turno=0,
                    modelo=modelo_destino,
                    herramienta=f"{prefijo}escalamiento_a_estandar",
                    argumentos=tipo_tarea[:200],
                    resultado=motivo[:300],
                    costo_usd=0.0,
                    nivel_router=NIVEL_ESTANDAR,
                )
        except Exception:
            pass

    def _ejecutar_anthropic(
        self,
        *,
        modelo: str,
        nivel_efectivo: str,
        messages: list[dict],
        system: object,
        max_tokens: int,
        tools: list[dict] | None,
        output_config: dict | None,
        activar_cache: bool,
    ) -> tuple[dict, float]:
        self._verificar_tope_usd("anthropic", modelo)
        sys_final, tools_final = (
            _aplicar_prompt_caching(system, tools) if activar_cache else (system, tools)
        )
        cuerpo: dict[str, object] = {
            "model": modelo,
            "max_tokens": max_tokens,
            "messages": messages,
        }
        if sys_final:
            cuerpo["system"] = sys_final
        if tools_final:
            cuerpo["tools"] = tools_final
        if output_config and "haiku" not in modelo.lower():
            cuerpo["output_config"] = output_config

        resp = self._invocar_anthropic(cuerpo)
        if nivel_efectivo == NIVEL_OPUS and "opus" in modelo.lower():
            self._opus_calls_sesion += 1
        uso = resp.get("usage") or {}
        costo = calcular_costo_usd("anthropic", modelo, uso)
        return resp, costo

    def completar(
        self,
        *,
        nivel: str = NIVEL_ESTANDAR,
        messages: list[dict],
        system: object = "",
        max_tokens: int = 1024,
        tools: list[dict] | None = None,
        output_config: dict | None = None,
        motivo_opus: str = "",
        tipo_tarea: str = "",
        modulo: str = "",
        activar_cache: bool = True,
        esperar_json: bool = False,
    ) -> dict:
        """Ejecuta una llamada LLM con pisos de calidad, Prompt Caching y escalamiento automático."""
        destino = self.resolver_destino(
            nivel, tipo_tarea=tipo_tarea, motivo_opus=motivo_opus, requiere_tools=bool(tools),
        )
        proveedor = str(destino["proveedor"])
        modelo = str(destino["modelo"])
        nivel_efectivo = str(destino["nivel_efectivo"])
        fallback = bool(destino["fallback"])
        motivo_fb = str(destino.get("motivo_fallback") or "")

        self._verificar_tope_usd(proveedor, modelo)

        costo_previo = 0.0
        resp: dict | None = None

        if proveedor == "local_gpu":
            try:
                base_local = str(destino["base_url"]).rstrip("/")
                url = f"{base_local}/chat/completions" if base_local.endswith("/v1") else f"{base_local}/v1/chat/completions"
                resp = self._invocar_openai_compatible(
                    url, _leer_var(self.cfg, "LOCAL_GPU_API_KEY", ""), modelo,
                    system=system, messages=messages, max_tokens=max_tokens,
                    timeout=LOCAL_GPU_CONNECT_TIMEOUT, sin_reintentos=True,
                )
                costo_previo = 0.0
            except ErrorRouterLLM as err:
                # GPU local apagada/inaccesible -> fallback inmediato a OpenRouter o Haiku
                openrouter_key = _leer_var(self.cfg, "OPENROUTER_API_KEY", "")
                fallback = True
                if openrouter_key:
                    proveedor = "openrouter"
                    modelo = _leer_var(self.cfg, "LLM_MODEL_BARATO", MODELO_BARATO_DEFECTO)
                    motivo_fb = f"fallback_openrouter_desde_local_gpu:{str(err)[:100]}"
                else:
                    proveedor = "anthropic"
                    modelo = self._modelo_haiku()
                    nivel_efectivo = NIVEL_BARATO
                    motivo_fb = f"fallback_haiku_desde_local_gpu:{str(err)[:100]}"
                resp = None

        if resp is None and proveedor == "openrouter":
            try:
                resp = self._invocar_openai_compatible(
                    OPENROUTER_API_URL, _leer_var(self.cfg, "OPENROUTER_API_KEY", ""), modelo,
                    system=system, messages=messages, max_tokens=max_tokens,
                )
                costo_previo = calcular_costo_usd(proveedor, modelo, resp.get("usage") or {})
            except ErrorRouterLLM as err:
                proveedor = "anthropic"
                modelo = self._modelo_haiku()
                nivel_efectivo = NIVEL_BARATO
                fallback = True
                motivo_fb = f"fallback_haiku_desde_openrouter:{str(err)[:120]}"
                resp = None

        if resp is None:
            resp, costo_previo = self._ejecutar_anthropic(
                modelo=modelo,
                nivel_efectivo=nivel_efectivo,
                messages=messages,
                system=system,
                max_tokens=max_tokens,
                tools=tools,
                output_config=output_config,
                activar_cache=activar_cache,
            )

        # Escalamiento automático: si NIVEL_BARATO devolvió vacío, JSON inválido o confianza="baja" -> Sonnet
        escalado = False
        motivo_esc = ""
        if nivel_efectivo == NIVEL_BARATO:
            motivo_esc = _motivo_escalamiento_barato(resp, esperar_json=esperar_json)
            if motivo_esc:
                modelo_sonnet = self._modelo_estandar()
                self._registrar_escalamiento(modulo, tipo_tarea, motivo_esc, modelo_sonnet)
                resp, costo_sonnet = self._ejecutar_anthropic(
                    modelo=modelo_sonnet,
                    nivel_efectivo=NIVEL_ESTANDAR,
                    messages=messages,
                    system=system,
                    max_tokens=max_tokens,
                    tools=tools,
                    output_config=output_config,
                    activar_cache=activar_cache,
                )
                costo_previo = round(costo_previo + costo_sonnet, 8)
                proveedor = "anthropic"
                modelo = modelo_sonnet
                nivel_efectivo = NIVEL_ESTANDAR
                escalado = True

        uso = resp.get("usage") or {}
        resp["_router"] = {
            "nivel": nivel_efectivo,
            "proveedor": proveedor,
            "modelo": modelo,
            "modulo": modulo,
            "tipo_tarea": tipo_tarea,
            "fallback": fallback,
            "motivo_fallback": motivo_fb,
            "escalado_a_estandar": escalado,
            "motivo_escalamiento": motivo_esc,
            "costo_usd": costo_previo,
            "cache_creation_input_tokens": int(uso.get("cache_creation_input_tokens") or 0),
            "cache_read_input_tokens": int(uso.get("cache_read_input_tokens") or 0),
        }
        return resp

    def clasificar_respuesta_imap(self, texto_correo: str) -> dict:
        """Clasifica una respuesta IMAP usando NIVEL_BARATO (escala a Sonnet si falla o confianza baja)."""
        return self.completar(
            nivel=NIVEL_BARATO,
            tipo_tarea="clasificar_respuesta_imap",
            modulo="sales_agent",
            esperar_json=True,
            system=(
                "Clasifica la respuesta de un prospecto y devuelve ÚNICAMENTE un JSON válido: "
                '{"etiqueta":"COMPRA_INMEDIATA|INTERESADO|OBJECION|NO_INTERESADO|BAJA|OTRO",'
                '"confianza":"alta|media|baja","razon":"máx 12 palabras"}.'
            ),
            messages=[{"role": "user", "content": (texto_correo or "")[:1000]}],
            max_tokens=160,
        )

    def resumir_texto_corto(self, texto: str, *, modulo: str = "sales_agent") -> dict:
        """Resume un texto o hilo usando NIVEL_BARATO (escala a Sonnet si sale vacío)."""
        return self.completar(
            nivel=NIVEL_BARATO,
            tipo_tarea="resumir_texto_corto",
            modulo=modulo,
            system="Resume en máximo 2 frases directas y sin relleno el contenido clave.",
            messages=[{"role": "user", "content": (texto or "")[:2000]}],
            max_tokens=160,
        )


# ===========================================================================
# Cascada de costo $0: generar() — SOLO para texto plano, SIN tool_use.
#
# Independiente de RouterLLM (que ya gestiona el piso de calidad y el tool_use
# de correos/casos/Reels). `generar()` es para llamadas de texto suelto que
# hoy pegan directo a la API paga de Anthropic sin pasar por el router.
#
# Orden por perfil (de barato/rápido a pagado, timeouts cortos para no
# colgar el ciclo si un motor está apagado):
#   PERFIL_RAPIDO   : Qwen en la HP -> `claude -p` (suscripción) -> `agy -p` -> API paga.
#   PERFIL_CREATIVO : `claude -p` (suscripción) -> `agy -p` -> Qwen en la HP -> API paga.
#
# `claude -p` SIEMPRE se invoca con ANTHROPIC_API_KEY borrada del entorno del
# subproceso: así usa la sesión de suscripción logueada y nunca cobra saldo
# de API por accidente.
# ===========================================================================

PERFIL_RAPIDO = "rapido"
PERFIL_CREATIVO = "creativo"

HP_QWEN_URL_DEFECTO = "http://100.89.31.92:11434"
HP_QWEN_MODELO_DEFECTO = "qwen2.5:3b"
HP_QWEN_TIMEOUT_SEG = 20
CLI_TIMEOUT_SEG = 90

LOG_CASCADA_PATH = PROJECT_ROOT / "data" / "llm_router_cascada.log"


class ErrorMotorCascada(Exception):
    """Un motor de la cascada de `generar()` falló: el llamador pasa al siguiente."""


def _log_cascada(linea: str) -> None:
    """Nunca lanza: un log roto no puede tumbar la cascada."""
    try:
        LOG_CASCADA_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_CASCADA_PATH.open("a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now().isoformat(timespec='seconds')} {linea}\n")
    except Exception:
        pass


def _alertar_api_paga(perfil: str, motivo: str) -> None:
    """Deja constancia fuerte de que se tuvo que pagar, y lo reporta al puente si está arriba."""
    linea = f"[ALERTA_API_PAGA] perfil={perfil} motivo={motivo}"
    _log_cascada(linea)
    try:
        import mcp_puente_client  # noqa: PLC0415

        mcp_puente_client.llamar(
            "guardar_relevo",
            resumen=f"{linea} — llm_router.generar() agotó todos los motores gratis.",
            archivos=[],
        )
    except Exception:
        pass


def _motor_qwen_hp(prompt: str, system: str, max_tokens: int, *,
                    base_url: str = HP_QWEN_URL_DEFECTO, modelo: str = HP_QWEN_MODELO_DEFECTO,
                    timeout: int = HP_QWEN_TIMEOUT_SEG) -> str:
    mensajes = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": prompt}
    ]
    payload = {"model": modelo, "messages": mensajes, "stream": False, "options": {"num_predict": max_tokens}}
    datos = json.dumps(payload).encode("utf-8")
    url = f"{base_url.rstrip('/')}/api/chat"
    req = urllib.request.Request(url, data=datos, method="POST", headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    except Exception as err:
        raise ErrorMotorCascada(f"qwen_hp_inaccesible: {err}") from None
    texto = str((raw.get("message") or {}).get("content") or "").strip()
    if not texto:
        raise ErrorMotorCascada("qwen_hp_respuesta_vacia")
    return texto


def _motor_cli(binario: str, prompt: str, system: str, *, timeout: int = CLI_TIMEOUT_SEG) -> str:
    """Invoca `claude -p` o `agy -p` como subproceso, usando la sesión logueada (no la API key)."""
    if not shutil.which(binario):
        raise ErrorMotorCascada(f"{binario}_no_instalado")

    env = os.environ.copy()
    env.pop("ANTHROPIC_API_KEY", None)  # regla crítica: nunca cobrar saldo de API aquí

    if binario == "claude":
        cmd = ["claude", "-p"]
        if system:
            cmd += ["--append-system-prompt", system]
        cmd.append(prompt)
    else:  # agy: sin flag de system prompt separado, se antepone al texto
        cmd = ["agy", "-p", f"{system}\n\n{prompt}" if system else prompt]

    try:
        resultado = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ErrorMotorCascada(f"{binario}_timeout_{timeout}s") from None
    except Exception as err:
        raise ErrorMotorCascada(f"{binario}_error_subproceso: {err}") from None

    if resultado.returncode != 0:
        raise ErrorMotorCascada(f"{binario}_salida_{resultado.returncode}: {(resultado.stderr or '').strip()[:200]}")
    texto = (resultado.stdout or "").strip()
    if not texto:
        raise ErrorMotorCascada(f"{binario}_respuesta_vacia")
    return texto


def _motor_api_paga(prompt: str, system: str, max_tokens: int) -> str:
    """Último recurso: Anthropic de pago. Si no hay API key, falla limpio (no hay más a qué caer)."""
    try:
        import autopilot_dispatcher  # noqa: PLC0415

        cfg = autopilot_dispatcher.load_env_file()
    except Exception:
        cfg = {}
    api_key = (os.environ.get("ANTHROPIC_API_KEY") or cfg.get("ANTHROPIC_API_KEY") or "").strip()
    if not api_key:
        raise ErrorMotorCascada("api_paga_sin_ANTHROPIC_API_KEY")

    cuerpo: dict[str, object] = {
        "model": MODELO_ESTANDAR_DEFECTO,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        cuerpo["system"] = system
    resp = _post_json(
        ANTHROPIC_API_URL,
        headers={"content-type": "application/json", "x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION},
        payload=cuerpo,
    )
    texto = _extraer_texto_respuesta(resp)
    if not texto:
        raise ErrorMotorCascada("api_paga_respuesta_vacia")
    return texto


def _cascada_por_perfil(perfil: str) -> list[str]:
    if perfil == PERFIL_CREATIVO:
        return ["claude", "agy", "qwen_hp", "api_paga"]
    return ["qwen_hp", "claude", "agy", "api_paga"]  # PERFIL_RAPIDO y cualquier otro valor


def generar(prompt: str, system: str = "", perfil: str = PERFIL_RAPIDO, max_tokens: int = 1024) -> str:
    """Genera texto encadenando motores gratis antes de la API paga de Anthropic.

    `perfil="rapido"` (prospección, filtros, clasificación, resúmenes): Qwen HP -> claude -p
    -> agy -p -> API paga.
    `perfil="creativo"` (correos de venta, guiones de Reels en texto plano, sin tool_use):
    claude -p -> agy -p -> Qwen HP -> API paga.

    Nunca lanza mientras quede un motor por probar; solo lanza `ErrorMotorCascada` si los
    cuatro fallaron. Registra en `data/llm_router_cascada.log` qué motor respondió, y si cayó
    en la API paga deja `[ALERTA_API_PAGA]` ahí y en el relevo de MCP Puente (si está arriba).
    """
    orden = _cascada_por_perfil(perfil)
    errores: list[str] = []

    for motor in orden:
        try:
            if motor == "qwen_hp":
                texto = _motor_qwen_hp(prompt, system, max_tokens)
            elif motor in ("claude", "agy"):
                texto = _motor_cli(motor, prompt, system)
            else:  # api_paga
                texto = _motor_api_paga(prompt, system, max_tokens)
        except ErrorMotorCascada as err:
            errores.append(str(err))
            _log_cascada(f"perfil={perfil} motor={motor} FALLO motivo={err}")
            continue

        _log_cascada(f"perfil={perfil} motor={motor} OK")
        if motor == "api_paga":
            _alertar_api_paga(perfil, " | ".join(errores) or "cascada_agotada")
        return texto

    raise ErrorMotorCascada(f"todos_los_motores_fallaron: {' | '.join(errores)}")
