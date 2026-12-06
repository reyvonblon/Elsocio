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

# Formas de secreto que se reconocen a simple vista: (nombre, regex, revisar_en_historial).
# No se imprime NUNCA el valor.
PATRONES = (
    ("clave de Anthropic", r"sk-ant-[A-Za-z0-9_-]{20,}", True),
    # Un token de Meta de verdad pasa de 150 caracteres. Con 40 bastaba para que saltara
    # dentro de un hash `integrity: sha512-...` de package-lock.json: una alarma falsa el
    # 2026-12-01 que costó diez minutos de susto. Un auditor que grita en falso se ignora.
    ("token de Meta/Instagram", r"\bEA[A-Z][A-Za-z0-9]{150,}", True),
    ("clave de OpenAI", r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}", True),
    ("token de GitHub", r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})", True),
    ("clave de AWS", r"\bAKIA[0-9A-Z]{16}\b", True),
    ("llave privada", r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----", True),
    (
        "contraseña o secreto en texto",
        r"(?i)(password|contrasena|smtp_pass|ig_app_secret|panel_proxy_key|cf_tunnel_token)[\"']?\s*[:=]\s*[\"']?[^\s\"']{8,}",
        False,
    ),
)

# Donde un churro largo en base64 es NORMAL y no es un secreto.
RUIDO = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "/node_modules/")
MARCAS_PRUEBA = ("PRUEBA", "no-es-real", "ejemplo")

# Archivos que DEBEN estar fuera de Git y solo legibles por el dueño.
PRIVADOS = (".env", "data/el_socio.db")


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=RAIZ, capture_output=True,
                              text=True, timeout=60).stdout
    except Exception:
        return ""


def _es_ruido(ruta: str) -> bool:
    return any(r in ruta for r in RUIDO)


def _es_linea_real(linea: str, ruta: str = "") -> bool:
    """Descarta rutas ruidosas (lockfiles) y cadenas ficticias usadas en tests."""
    if not linea.strip() or _es_ruido(ruta):
        return False
    baja = linea.lower()
    return not any(m.lower() in baja for m in MARCAS_PRUEBA)


def _es_archivo_prohibido(ruta: str) -> bool:
    """Devuelve True si la ruta nunca debería entrar a un commit público."""
    nombre = Path(ruta).name
    if nombre == ".env" or (nombre.startswith(".env.") and nombre != ".env.example"):
        return True
    if ruta.endswith((".db", ".pem", ".key")):
        return True
    return ruta.startswith(("clientes/", ".wrangler/")) or "/.wrangler/" in ruta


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

    # 1b. Nada privado ni secreto en el área de staging (`git add`).
    staged_files = [
        f for f in _git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines()
        if f.strip()
    ]
    for rel in staged_files:
        if _es_archivo_prohibido(rel):
            fallos.append(f"{rel} está preparado en staging y NO debe subirse — `git reset HEAD -- {rel}`")
    if staged_files:
        diff_staged = _git("diff", "--cached", "-U0", "--no-color")
        archivo_actual = ""
        for linea in diff_staged.splitlines():
            if linea.startswith("+++ b/"):
                archivo_actual = linea[6:]
                continue
            if not linea.startswith("+") or linea.startswith("+++"):
                continue
            contenido = linea[1:]
            if not _es_linea_real(contenido, archivo_actual):
                continue
            for nombre, patron, _ in PATRONES:
                if re.search(patron, contenido):
                    fallos.append(f"{nombre} en staging ({archivo_actual}) — retíralo antes de hacer commit")

    # 2. Ningún secreto dentro de lo que Git sí rastrea.
    for nombre, patron, _ in PATRONES:
        salida = _git("grep", "-nI", "-E", patron)
        reales = []
        for linea in salida.splitlines():
            if not linea.strip():
                continue
            ruta = linea.split(":", 1)[0]
            if _es_linea_real(linea, ruta):
                reales.append(ruta)
        if reales:
            fallos.append(f"{nombre} dentro de un archivo rastreado: "
                          + ", ".join(dict.fromkeys(reales[:4])))

    # 3. Ni en el historial, que un `git rm` no borra. Se busca el PATRÓN completo (`-G`) y
    # no un trozo suelto (`-S "EAG"`), que casaba con cualquier palabra que llevara esas tres
    # letras y daba un falso positivo por commit.
    for nombre, patron, en_historial in PATRONES:
        if not en_historial:
            continue
        commits = [c for c in _git("log", "--all", "--oneline", "-G", patron).split("\n") if c.strip()]
        if not commits:
            continue
        de_verdad = []
        for c in commits:
            sha = c.split()[0]
            archivos = [
                f for f in _git("show", "--name-only", "--format=", sha).splitlines()
                if f.strip() and not _es_ruido(f)
            ]
            encontrado = False
            for f in archivos:
                contenido_f = _git("show", f"{sha}:{f}")
                if any(re.search(patron, ln) and _es_linea_real(ln, f) for ln in contenido_f.splitlines()):
                    encontrado = True
                    break
            if encontrado:
                de_verdad.append(sha)
        if de_verdad:
            fallos.append(f"{nombre} en el historial ({len(de_verdad)} commit/s: "
                          f"{', '.join(de_verdad[:3])}) — ROTAR esa "
                          "credencial: borrarla del archivo NO la borra del historial")

    # 4. El panel es público: que no sirva secretos.
    try:
        sys.path.insert(0, str(RAIZ / "scripts"))
        import database  # noqa: PLC0415
        import panel_api  # noqa: PLC0415
        payload, _ = panel_api.construir_estado_monitor_con_etag(incluir_detalle=True)
        import json  # noqa: PLC0415
        texto = json.dumps(payload, ensure_ascii=False, default=str)
        # Claves de `settings` que el panel SÍ debe mostrar a propósito (no son secretos):
        # el link del túnel y la salud del S5 (batería/temp/disco) son justo lo que se
        # quiere ver ahí. Todo lo demás que se repita se trata como fuga real.
        claves_publicas_ok = {"panel_tunel_url", "salud_s5_json"}
        for clave, valor in database.get_settings().items():
            if clave in claves_publicas_ok:
                continue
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
