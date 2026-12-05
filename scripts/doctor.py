#!/usr/bin/env python3
"""Un comando que responde "¿está esta máquina en condiciones de correr El Socio?".

Existe porque antes había que acordarse de siete comprobaciones distintas (y de cómo
se hacía cada una) para saber si la Mac o el S5 estaban listos. Antes de un viaje sin
internet eso no sirve: hay que poder verlo de un tirón y arreglar lo que salga rojo.

No arregla nada ni toca la BD: solo mira y reporta. Código de salida 1 si hay algún
FALLO (lo que impide trabajar), 0 si solo hay AVISOS (lo que se puede vivir sin).

    python3 scripts/doctor.py
    python3 scripts/doctor.py --con-s5     # añade SSH + salud del Galaxy S5
    python3 scripts/doctor.py --json       # para el panel o un cron
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "el_socio.db"
ENV_PATH = PROJECT_ROOT / ".env"
PYPROJECT = PROJECT_ROOT / "pyproject.toml"

OK, AVISO, FALLO = "OK", "AVISO", "FALLO"


class Reporte:
    def __init__(self) -> None:
        self.filas: list[dict] = []

    def add(self, estado: str, que: str, detalle: str = "", arreglo: str = "") -> None:
        self.filas.append({"estado": estado, "que": que, "detalle": detalle,
                           "arreglo": arreglo})

    @property
    def fallos(self) -> int:
        return sum(1 for f in self.filas if f["estado"] == FALLO)

    @property
    def avisos(self) -> int:
        return sum(1 for f in self.filas if f["estado"] == AVISO)


# ------------------------------------------------------------------- pyproject
def _requisitos() -> dict:
    """Lee pyproject con un parser mínimo: Python 3.9 (la Mac) no trae `tomllib`, y
    meter una dependencia solo para leer el archivo de dependencias sería absurdo."""
    datos = {"requires_python": ">=3.9", "pip": [], "bin_req": [], "bin_opt": []}
    if not PYPROJECT.is_file():
        return datos
    seccion = ""
    for linea in PYPROJECT.read_text(encoding="utf-8").splitlines():
        s = linea.strip()
        if s.startswith("[") and s.endswith("]"):
            seccion = s
            continue
        if s.startswith("#") or not s:
            continue
        if seccion == "[project]" and s.startswith("requires-python"):
            datos["requires_python"] = s.split("=", 1)[1].strip().strip('"')
        elif '"' in s:
            valor = s.split('"')[1]
            if seccion == "[project]" and ">=" in valor and "." in valor:
                datos["pip"].append(valor)
            elif seccion == "[tool.elsocio.binarios]":
                destino = "bin_req" if s.startswith("requeridos") else "bin_opt"
                datos[destino] = [p.strip().strip('"') for p in
                                  s.split("[", 1)[-1].rstrip("]").split(",") if p.strip()]
    return datos


# ------------------------------------------------------------------- chequeos
def ver_python(rep: Reporte, req: dict) -> None:
    v = sys.version_info
    minimo = req["requires_python"].lstrip(">=").split(".")
    try:
        min_t = (int(minimo[0]), int(minimo[1]) if len(minimo) > 1 else 0)
    except ValueError:
        min_t = (3, 9)
    actual = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) >= min_t:
        rep.add(OK, "Python", f"{actual} (mínimo {'.'.join(map(str, min_t))})")
    else:
        rep.add(FALLO, "Python", f"{actual} < {'.'.join(map(str, min_t))}",
                "actualizar Python o bajar requires-python en pyproject.toml")


def ver_sqlite(rep: Reporte) -> None:
    rep.add(OK, "SQLite (librería)", sqlite3.sqlite_version)
    if not DB_PATH.is_file():
        rep.add(AVISO, "Base de datos", f"no existe aún: {DB_PATH.name}",
                "python3 -c \"import sys;sys.path.insert(0,'scripts');"
                "import database;database.init_db()\"")
        return
    try:
        conn = sqlite3.connect(str(DB_PATH), timeout=10.0)
    except sqlite3.Error as e:
        rep.add(FALLO, "Base de datos", f"no abre: {e}")
        return
    try:
        modo = (conn.execute("PRAGMA journal_mode").fetchone() or [""])[0]
        espera = (conn.execute("PRAGMA busy_timeout").fetchone() or [0])[0]
        estado = (conn.execute("PRAGMA quick_check").fetchone() or [""])[0]
        leads = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
    except sqlite3.Error as e:
        rep.add(FALLO, "Base de datos", f"ilegible: {e}")
        return
    finally:
        conn.close()

    # WAL es persistente en el archivo: si dice otra cosa, alguien restauró con `mv`.
    if str(modo).lower() == "wal":
        rep.add(OK, "SQLite WAL", f"journal_mode=wal, {leads} leads")
    else:
        rep.add(FALLO, "SQLite WAL", f"journal_mode={modo} (debería ser wal)",
                "abrir con database.conectar() una vez; si persiste, la base fue "
                "reemplazada con mv/replace en vez de backup()")
    if str(estado).lower() != "ok":
        rep.add(FALLO, "Integridad BD", str(estado)[:120],
                "restaurar desde el S5: adoptar_lo_mas_reciente()")
    if int(espera or 0) <= 0:
        rep.add(AVISO, "busy_timeout", "en 0: una lectura larga del panel puede "
                                       "tumbar el latido")


def ver_librerias(rep: Reporte, req: dict) -> None:
    modulos = {"Pillow": "PIL", "edge-tts": "edge_tts"}
    for spec in req["pip"]:
        nombre = spec.split(">=")[0]
        mod = modulos.get(nombre, nombre.replace("-", "_").lower())
        try:
            __import__(mod)
            rep.add(OK, f"lib {nombre}", "instalada")
        except ImportError:
            rep.add(AVISO, f"lib {nombre}", "no instalada",
                    f"pip3 install '{spec}' (solo hace falta para producir medios)")


def ver_binarios(rep: Reporte, req: dict) -> None:
    for b in req["bin_req"]:
        ruta = shutil.which(b)
        rep.add(OK if ruta else FALLO, f"bin {b}", ruta or "no está en el PATH",
                "" if ruta else "brew install ffmpeg")
    for b in req["bin_opt"]:
        ruta = shutil.which(b)
        rep.add(OK if ruta else AVISO, f"bin {b}", ruta or "no está (opcional)")
    agy = Path.home() / ".local" / "bin" / "agy"
    rep.add(OK if agy.is_file() else AVISO, "CLI agy (Antigravity)",
            str(agy) if agy.is_file() else "no está: el router no podrá delegar")


def ver_permisos(rep: Reporte) -> None:
    """`.env` tiene la clave SMTP y el token de Instagram; la BD tiene los correos de
    338 leads. Si otro usuario del equipo puede leerlos, no es un detalle."""
    for ruta in (ENV_PATH, DB_PATH):
        if not ruta.is_file():
            rep.add(AVISO, f"permisos {ruta.name}", "no existe")
            continue
        modo = stat.S_IMODE(ruta.stat().st_mode)
        if modo & 0o077:
            rep.add(FALLO, f"permisos {ruta.name}", f"{oct(modo)[2:]} (otros pueden leer)",
                    f"chmod 600 {ruta.relative_to(PROJECT_ROOT)}")
        else:
            rep.add(OK, f"permisos {ruta.name}", oct(modo)[2:])


def ver_token_ig(rep: Reporte) -> None:
    """`estado_token()` ya sabe leer el vencimiento y no expone el token. Aquí solo se
    traduce a semáforo, sin red si no hace falta (si no hay token, ni se intenta)."""
    try:
        import renovar_token_ig
        est = renovar_token_ig.estado_token()
    except Exception as e:
        rep.add(AVISO, "Token Instagram", f"no se pudo revisar: {str(e)[:70]}")
        return
    if not est.get("hay_token"):
        rep.add(FALLO, "Token Instagram", "no hay IG_ACCESS_TOKEN",
                "python3 scripts/poner_token_ig.py")
        return
    dias = est.get("dias")
    if not est.get("valido"):
        rep.add(FALLO, "Token Instagram", str(est.get("motivo") or "no sirve")[:110],
                "python3 scripts/renovar_token_ig.py")
    elif isinstance(dias, (int, float)) and dias < 7:
        rep.add(AVISO, "Token Instagram", f"válido, caduca en {dias:.0f} días",
                "renovarlo ANTES del viaje: python3 scripts/renovar_token_ig.py")
    else:
        extra = f", {dias:.0f} días" if isinstance(dias, (int, float)) else ""
        rep.add(OK, "Token Instagram", f"válido{extra}")


def ver_s5(rep: Reporte) -> None:
    try:
        import sync_s5
    except ImportError as e:
        rep.add(FALLO, "S5", f"no se pudo importar sync_s5: {e}")
        return
    if not sync_s5.SSH_KEY.is_file():
        rep.add(FALLO, "S5 llave SSH", f"falta {sync_s5.SSH_KEY}")
        return
    rep.add(OK, "S5 llave SSH", str(sync_s5.SSH_KEY.name))
    try:
        r = subprocess.run(sync_s5._ssh_cmd("echo vivo"), capture_output=True,
                           text=True, timeout=10)
    except (OSError, subprocess.SubprocessError) as e:
        rep.add(FALLO, "S5 conectividad", f"{type(e).__name__}",
                "¿está el S5 en la red de casa y Termux con sshd arriba?")
        return
    if r.returncode != 0 or "vivo" not in (r.stdout or ""):
        rep.add(FALLO, "S5 conectividad", (r.stderr or "sin respuesta").strip()[:120],
                "en el S5: sshd")
        return
    rep.add(OK, "S5 conectividad", f"ssh a {sync_s5.S5_IP}:{sync_s5.S5_SSH_PORT}")
    fecha = sync_s5._max_fecha_remota()
    rep.add(OK if fecha else AVISO, "S5 base de datos",
            f"última actividad {fecha}" if fecha else "sin datos / no respondió")
    try:
        import database
        salud = json.loads(database.get_settings().get("salud_s5_json") or "{}")
    except Exception:
        salud = {}
    if salud:
        rep.add(OK, "S5 salud", f"batería {salud.get('bateria_pct')}%, "
                                f"{salud.get('mb_libres')} MB libres, "
                                f"visto {salud.get('actualizado')}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Revisión de salud de El Socio")
    ap.add_argument("--con-s5", action="store_true", help="revisar también el Galaxy S5")
    ap.add_argument("--json", action="store_true", help="salida en JSON")
    args = ap.parse_args()

    req = _requisitos()
    rep = Reporte()
    ver_python(rep, req)
    ver_sqlite(rep)
    ver_librerias(rep, req)
    ver_binarios(rep, req)
    ver_permisos(rep)
    ver_token_ig(rep)
    if args.con_s5:
        ver_s5(rep)

    if args.json:
        print(json.dumps({"fallos": rep.fallos, "avisos": rep.avisos,
                          "filas": rep.filas}, ensure_ascii=False, indent=2))
        return 1 if rep.fallos else 0

    iconos = {OK: "✅", AVISO: "⚠️ ", FALLO: "⛔"}
    print(f"Doctor de El Socio — {PROJECT_ROOT.name}")
    print(f"{'host':<10}{os.uname().nodename}\n")
    for f in rep.filas:
        print(f"{iconos[f['estado']]} {f['que']:<24} {f['detalle']}")
        if f["arreglo"]:
            print(f"   └─ arreglo: {f['arreglo']}")
    print(f"\n{rep.fallos} fallo(s), {rep.avisos} aviso(s)")
    if not rep.fallos:
        print("Listo para trabajar.")
    return 1 if rep.fallos else 0


if __name__ == "__main__":
    raise SystemExit(main())
