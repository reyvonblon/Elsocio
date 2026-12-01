#!/usr/bin/env python3
"""Auditoría de secretos de El Socio. No arregla nada: dice qué está abierto.

Se escribió el 2026-12-01 después de imprimir por accidente la clave de Anthropic y el
token de Instagram en una sesión de trabajo. Git estaba limpio, pero nadie lo sabía con
certeza hasta mirarlo: esto hace que mirarlo cueste un comando.

    python3 scripts/revisar_secretos.py

Sale con código 1 si encuentra algo que arreglar, para poder colgarlo de un hook.
"""
from __future__ import annotations

import os
import re
import stat
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# Formas de secreto que se reconocen a simple vista. No se imprime NUNCA el valor.
PATRONES = (
    ("clave de Anthropic", r"sk-ant-[A-Za-z0-9_-]{20,}"),
    # Un token de Meta de verdad pasa de 150 caracteres. Con 40 bastaba para que saltara
    # dentro de un hash `integrity: sha512-...` de package-lock.json: una alarma falsa el
    # 2026-12-01 que costó diez minutos de susto. Un auditor que grita en falso se ignora.
    ("token de Meta/Instagram", r"\bEA[A-Z][A-Za-z0-9]{150,}"),
    ("clave de OpenAI", r"\bsk-[A-Za-z0-9]{32,}"),
    ("contraseña en texto", r"(?i)(password|contrasena)[\"']?\s*[:=]\s*[\"']?\S{8,}"),
)

# Donde un churro largo en base64 —o el patrón escrito como texto— es NORMAL y no es un
# secreto: los locks de npm, las pruebas con valores falsos, y este mismo archivo, que lleva
# los patrones escritos dentro y se detectaba a sí mismo.
RUIDO = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "/node_modules/",
         "revisar_secretos.py", "scripts/test_", ".env.example")

# Archivos que DEBEN estar fuera de Git y solo legibles por el dueño.
PRIVADOS = (".env", "data/el_socio.db")


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=RAIZ, capture_output=True,
                              text=True, timeout=60).stdout
    except Exception:
        return ""


def main() -> int:
    fallos: list[str] = []
    avisos: list[str] = []

    # 1. Lo privado, fuera de Git.
    rastreados = set(_git("ls-files").split("\n"))
    for rel in PRIVADOS:
        if rel in rastreados:
            fallos.append(f"{rel} ESTÁ RASTREADO POR GIT — sácalo con `git rm --cached {rel}`")
        ruta = RAIZ / rel
        if not ruta.exists():
            continue
        modo = stat.S_IMODE(ruta.stat().st_mode)
        if modo & 0o077:
            fallos.append(f"{rel} es legible por otros usuarios ({modo:o}) — `chmod 600 {rel}`")

    # 2. Ningún secreto dentro de lo que Git sí rastrea.
    for nombre, patron in PATRONES:
        salida = _git("grep", "-nI", "-E", patron)
        reales = [l for l in salida.split("\n")
                  if l.strip() and "PRUEBA" not in l and "ejemplo" not in l.lower()
                  and not any(r in l for r in RUIDO)]
        if reales:
            fallos.append(f"{nombre} dentro de un archivo rastreado: "
                          + ", ".join(l.split(":")[0] for l in reales[:4]))

    # 3. Ni en el historial, que un `git rm` no borra. Se busca el PATRÓN completo (`-G`) y
    # no un trozo suelto (`-S "EAG"`), que casaba con cualquier palabra que llevara esas tres
    # letras y daba un falso positivo por commit.
    for nombre, patron in PATRONES[:3]:
        commits = [c for c in _git("log", "--all", "--oneline", "-G", patron).split("\n") if c.strip()]
        if not commits:
            continue
        # Un acierto dentro de un lock de npm es base64, no una credencial.
        de_verdad = [c for c in commits
                     if not all(any(r in f for r in RUIDO)
                                for f in _git("show", "--name-only", "--format=", c.split()[0]).split("\n")
                                if f.strip() and re.search(patron, _git("show", f"{c.split()[0]}:{f}")))]
        if de_verdad:
            fallos.append(f"{nombre} en el historial ({len(de_verdad)} commit/s: "
                          f"{', '.join(c.split()[0] for c in de_verdad[:3])}) — ROTAR esa "
                          "credencial: borrarla del archivo NO la borra del historial")

    # 4. El panel es público: que no sirva secretos.
    try:
        sys.path.insert(0, str(RAIZ / "scripts"))
        import database  # noqa: PLC0415
        import panel_api  # noqa: PLC0415
        payload, _ = panel_api.construir_estado_monitor_con_etag(incluir_detalle=True)
        import json  # noqa: PLC0415
        texto = json.dumps(payload, ensure_ascii=False, default=str)
        for clave, valor in database.get_settings().items():
            if len(str(valor)) >= 20 and str(valor) in texto:
                fallos.append(f"el panel está sirviendo el valor de `{clave}`")
    except Exception as exc:  # noqa: BLE001
        avisos.append(f"no se pudo revisar el panel ({type(exc).__name__}); revísalo a mano")

    # 5. Lo que solo puede rotar Raymond.
    avisos.append("La clave de Anthropic y el token de Instagram viven en claro en `settings` "
                  "de la BD y en `.env`. Eso es normal aquí (la BD es 600 y no entra a Git), "
                  "pero si alguna se imprimió en pantalla o se pegó en un chat, ROTARLA es lo "
                  "único que sirve: en console.anthropic.com y en Meta Business.")

    for a in avisos:
        print(f"  aviso · {a}")
    if not fallos:
        print("\nOK — nada abierto que arreglar.")
        return 0
    print("")
    for f in fallos:
        print(f"  FALLO · {f}")
    print(f"\n{len(fallos)} cosa(s) que arreglar.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
