#!/usr/bin/env python3
"""Hook ligero de Claude Code para reportar actividad en vivo de Lui al panel móvil.

Escribe de forma atómica en `data/lui_claude_pulso.json` (ignorado por Git).
Nunca toca `data/el_socio.db`, nunca guarda secretos y siempre termina con código 0
para no frenar ni interferir con ninguna sesión o prueba en Claude Code.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PULSO_PATH = PROJECT_ROOT / "data" / "lui_claude_pulso.json"
MAX_HISTORIAL = 12

_RE_SECRETOS = re.compile(
    r"(?:"
    r"sk-[A-Za-z0-9_\-]{10,}"
    r"|IGAA[A-Za-z0-9_\-]{10,}"
    r"|EAAG[A-Za-z0-9_\-]{10,}"
    r"|Bearer\s+\S+"
    r"|(?:API_KEY|ACCESS_TOKEN|SECRET|PASSWORD|PANEL_PIN|ANTHROPIC_API_KEY|SMTP_PASS)\s*[:=]\s*\S+"
    r")",
    re.IGNORECASE,
)

_VERBOS_EN_CURSO = {
    "Bash": "Ejecutando",
    "Edit": "Editando",
    "MultiEdit": "Editando",
    "Write": "Escribiendo",
    "Read": "Leyendo",
    "Grep": "Buscando en código",
    "Glob": "Buscando archivos",
    "Agent": "Corriendo subagente",
    "Task": "Corriendo subagente",
    "WebSearch": "Buscando en web",
    "WebFetch": "Consultando web",
}

_VERBOS_HECHO = {
    "Bash": "Ejecutó",
    "Edit": "Editó",
    "MultiEdit": "Editó",
    "Write": "Escribió",
    "Read": "Leyó",
    "Grep": "Buscó en código",
    "Glob": "Buscó archivos",
    "Agent": "Subagente terminó",
    "Task": "Subagente terminó",
    "WebSearch": "Buscó en web",
    "WebFetch": "Consultó web",
}


def sanitizar(texto: str, limite: int = 110) -> str:
    limpio = " ".join(str(texto or "").split())
    limpio = _RE_SECRETOS.sub("[oculto]", limpio)
    if len(limpio) > limite:
        return limpio[: limite - 1].rstrip() + "…"
    return limpio


def _nombre_corto_ruta(ruta: str) -> str:
    texto = str(ruta or "").strip()
    if not texto:
        return ""
    try:
        p = Path(texto)
        rel = p.resolve().relative_to(PROJECT_ROOT.resolve())
        return str(rel)
    except Exception:
        return Path(texto).name or texto


def _resumir_herramienta(tool_name: str, tool_input: dict, en_curso: bool) -> str:
    nombre = str(tool_name or "").strip()
    if not isinstance(tool_input, dict):
        tool_input = {}
    verbo = (_VERBOS_EN_CURSO if en_curso else _VERBOS_HECHO).get(
        nombre, f"{'Usando' if en_curso else 'Usó'} {nombre or 'herramienta'}"
    )

    if nombre == "Bash":
        desc = sanitizar(tool_input.get("description") or "", 80)
        cmd = sanitizar(tool_input.get("command") or "", 85)
        detalle = desc or cmd
        return f"{verbo}: {detalle}" if detalle else f"{verbo} comando"

    if nombre in ("Edit", "MultiEdit", "Write", "Read"):
        archivo = _nombre_corto_ruta(
            tool_input.get("file_path") or tool_input.get("path") or ""
        )
        return f"{verbo} {archivo}" if archivo else verbo

    if nombre in ("Grep", "Glob"):
        patron = sanitizar(tool_input.get("pattern") or "", 60)
        return f"{verbo}: {patron}" if patron else verbo

    if nombre in ("Agent", "Task"):
        desc = sanitizar(tool_input.get("description") or tool_input.get("prompt") or "", 75)
        return f"{verbo}: {desc}" if desc else verbo

    if nombre.startswith("mcp__"):
        partes = [p for p in nombre.split("__") if p]
        corto = partes[-1] if partes else nombre
        return f"{'Usando' if en_curso else 'Usó'} {corto}"

    return verbo


def _leer_pulso_actual(ruta: Path) -> dict:
    if not ruta.is_file():
        return {}
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        return datos if isinstance(datos, dict) else {}
    except Exception:
        return {}


def _escribir_atomico(ruta: Path, datos: dict) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    contenido = json.dumps(datos, ensure_ascii=False, indent=2)
    fd, tmp_name = tempfile.mkstemp(prefix=".lui_pulso_", suffix=".tmp", dir=str(ruta.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(contenido)
        os.replace(tmp_name, ruta)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def procesar_evento(payload: dict, *, ruta: Path = PULSO_PATH, ahora: datetime | None = None) -> dict:
    ahora_iso = (ahora or datetime.now()).replace(microsecond=0).isoformat()
    evento = str(payload.get("hook_event_name") or payload.get("event") or "").strip()
    tool_name = str(payload.get("tool_name") or "").strip()
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    session_id = str(payload.get("session_id") or "").strip()[:64]

    previo = _leer_pulso_actual(ruta)
    historial = previo.get("historial") if isinstance(previo.get("historial"), list) else []
    historial = [h for h in historial if isinstance(h, dict)][:MAX_HISTORIAL]

    activo = True
    esperando_usuario = False
    estado_item = "ok"

    if evento == "UserPromptSubmit":
        prompt = sanitizar(payload.get("prompt") or "", 80)
        accion = f"Atendiendo en Claude: {prompt}" if prompt else "Atendiendo instrucción en Claude"
        herramienta = "prompt"
        estado_item = "en_curso"
    elif evento == "PreToolUse":
        accion = _resumir_herramienta(tool_name, tool_input, en_curso=True)
        herramienta = tool_name or "herramienta"
        estado_item = "en_curso"
    elif evento == "PostToolUse":
        accion = _resumir_herramienta(tool_name, tool_input, en_curso=False)
        herramienta = tool_name or "herramienta"
        estado_item = "ok"
    elif evento == "Stop":
        activo = False
        esperando_usuario = True
        accion = "Turno terminado en Claude (esperando siguiente orden)"
        herramienta = "stop"
        estado_item = "ok"
    elif evento == "Notification":
        activo = False
        esperando_usuario = True
        msg = sanitizar(payload.get("message") or "", 85)
        accion = f"Claude espera tu respuesta: {msg}" if msg else "Claude espera tu respuesta"
        herramienta = "aviso"
        estado_item = "alerta"
    else:
        accion = sanitizar(payload.get("accion") or "Actividad en Claude con Lui", 100)
        herramienta = tool_name or evento or "claude"
        activo = bool(payload.get("activo", True))

    entrada = {
        "hora": ahora_iso,
        "herramienta": herramienta,
        "accion": accion,
        "estado": estado_item,
    }

    # Si PostToolUse cierra el PreToolUse inmediatamente anterior de la misma herramienta,
    # reemplaza la entrada superior para no duplicar cada paso en el historial.
    if (
        evento == "PostToolUse"
        and historial
        and historial[0].get("herramienta") == herramienta
        and historial[0].get("estado") == "en_curso"
    ):
        historial[0] = entrada
    else:
        historial.insert(0, entrada)

    pulso = {
        "activo": activo,
        "esperando_usuario": esperando_usuario,
        "evento": evento or "ping",
        "herramienta": herramienta,
        "accion": accion,
        "session_id": session_id or previo.get("session_id", ""),
        "actualizado": ahora_iso,
        "historial": historial[:MAX_HISTORIAL],
    }
    _escribir_atomico(ruta, pulso)
    return pulso


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Registra pulso en vivo de Claude Code para el panel.")
    parser.add_argument("--ping", default="", help="Registra una acción manual sin leer stdin.")
    parser.add_argument("--fin", action="store_true", help="Marca la acción manual como terminada.")
    args = parser.parse_args(argv)

    try:
        if args.ping:
            procesar_evento({
                "hook_event_name": "Stop" if args.fin else "ping",
                "accion": args.ping,
                "activo": not args.fin,
            })
            return 0

        crudo = ""
        if not sys.stdin.isatty():
            crudo = sys.stdin.read()
        datos = json.loads(crudo) if crudo.strip() else {}
        if not isinstance(datos, dict):
            datos = {}
        procesar_evento(datos)
    except Exception:
        # Jamás romper ni bloquear un turno de Claude Code.
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
