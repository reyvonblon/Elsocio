"""Test manual de PluginFactoria contra la copia LOCAL de prueba de factoria.db
(nunca contra el archivo real del S5). Inserta filas ficticias en esa copia y
ejercita las 7 herramientas, confirmando el UPDATE/INSERT esperado en cada una.

Uso:
    FACTORIA_DB_PRUEBA=data/factoria_prueba.db python3 scripts/nucleo/negocios/test_factoria_manual.py
(o sin la env var: usa el default de ruta_db(), data/factoria_prueba.db en el repo)
"""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent
_PROJECT_ROOT = _SCRIPTS_DIR.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.nucleo.negocios.factoria import PluginFactoria  # noqa: E402


def _sembrar_datos_ficticios(ruta_db: str) -> dict:
    conn = sqlite3.connect(ruta_db)
    try:
        cur = conn.execute(
            """
            INSERT INTO streamers_objetivo (nombre, plataforma, canal_slug, url_canal, prioridad, rpm_promedio_usd, vistas_totales)
            VALUES ('StreamerDePrueba', 'kick', 'streamer-de-prueba-test', 'https://kick.com/streamer-de-prueba-test', 8, 1.2, 50000)
            """
        )
        streamer_id = cur.lastrowid

        cur = conn.execute(
            """
            INSERT INTO streams_vods (streamer_id, vod_id_externo, titulo, url_vod, duracion_seg, estado)
            VALUES (?, 'vod-test-001', 'VOD de prueba', 'https://kick.com/vod-test', 3600, 'pendiente')
            """,
            (streamer_id,),
        )
        vod_pendiente_id = cur.lastrowid

        cur = conn.execute(
            """
            INSERT INTO streams_vods (streamer_id, vod_id_externo, titulo, url_vod, duracion_seg, estado, intentos)
            VALUES (?, 'vod-test-002', 'VOD en error', 'https://kick.com/vod-test-2', 1800, 'error', 1)
            """,
            (streamer_id,),
        )
        vod_error_id = cur.lastrowid

        cur = conn.execute(
            """
            INSERT INTO clips (streamer_id, titulo_amarillista, caption, formato_objetivo, duracion_seg, score_viral, escudo_estado, ruta_archivo, estado)
            VALUES (?, 'Titulo clip de prueba', 'caption de prueba', 'shorts_reels', 45.0, 60, 'aprobado', '/tmp/clip_prueba.mp4', 'en_cola')
            """,
            (streamer_id,),
        )
        clip_zona_gris_id = cur.lastrowid

        conn.commit()
        return {
            "streamer_id": streamer_id,
            "vod_pendiente_id": vod_pendiente_id,
            "vod_error_id": vod_error_id,
            "clip_zona_gris_id": clip_zona_gris_id,
        }
    finally:
        conn.close()


def main() -> int:
    plugin = PluginFactoria()
    ruta_db = plugin.ruta_db()
    print(f"Usando base de prueba: {ruta_db}")
    assert "prueba" in ruta_db.lower() or os.environ.get("FACTORIA_DB_PRUEBA"), (
        "SEGURIDAD: ruta_db() no parece ser una copia de prueba. Abortando test."
    )

    ids = _sembrar_datos_ficticios(ruta_db)
    print("Datos ficticios sembrados:", ids)

    fallas = []

    # 1. listar_vods_pendientes
    ok, msg = plugin.ejecutar_herramienta("listar_vods_pendientes", {})
    print("1. listar_vods_pendientes:", ok, msg[:200])
    if not ok or str(ids["vod_pendiente_id"]) not in msg:
        fallas.append("listar_vods_pendientes no trajo el VOD sembrado")

    # 2. decidir_procesar_vod
    ok, msg = plugin.ejecutar_herramienta(
        "decidir_procesar_vod",
        {"vod_id": ids["vod_pendiente_id"], "procesar": True, "motivo": "test manual: streamer prioritario"},
    )
    print("2. decidir_procesar_vod:", ok, msg)
    if not ok:
        fallas.append("decidir_procesar_vod falló")
    else:
        conn = sqlite3.connect(ruta_db)
        fila = conn.execute("SELECT estado, motivo_lui FROM streams_vods WHERE id=?", (ids["vod_pendiente_id"],)).fetchone()
        conn.close()
        if fila != ("escaneado", "test manual: streamer prioritario"):
            fallas.append(f"decidir_procesar_vod no actualizó bien: {fila}")

    # 3. decidir_publicacion
    ok, msg = plugin.ejecutar_herramienta(
        "decidir_publicacion",
        {"clip_id": ids["clip_zona_gris_id"], "publicar": True, "motivo": "test manual: score aceptable", "titulo_alt": "Titulo alternativo test"},
    )
    print("3. decidir_publicacion:", ok, msg)
    if not ok:
        fallas.append("decidir_publicacion falló")
    else:
        conn = sqlite3.connect(ruta_db)
        fila = conn.execute("SELECT estado, motivo_lui, titulo_amarillista FROM clips WHERE id=?", (ids["clip_zona_gris_id"],)).fetchone()
        conn.close()
        if fila != ("en_cola", "test manual: score aceptable", "Titulo alternativo test"):
            fallas.append(f"decidir_publicacion no actualizó bien: {fila}")

    # 4. reintentar_vod
    ok, msg = plugin.ejecutar_herramienta(
        "reintentar_vod", {"vod_id": ids["vod_error_id"], "motivo": "test manual: reintento"}
    )
    print("4. reintentar_vod:", ok, msg)
    if not ok:
        fallas.append("reintentar_vod falló (debería pasar, intentos=1 < 3)")
    else:
        conn = sqlite3.connect(ruta_db)
        fila = conn.execute("SELECT estado, intentos FROM streams_vods WHERE id=?", (ids["vod_error_id"],)).fetchone()
        conn.close()
        if fila != ("pendiente", 2):
            fallas.append(f"reintentar_vod no actualizó bien: {fila}")

    # 4b. reintentar_vod debe rechazar si intentos >= 3
    conn = sqlite3.connect(ruta_db)
    conn.execute("UPDATE streams_vods SET intentos = 3, estado = 'error' WHERE id = ?", (ids["vod_error_id"],))
    conn.commit()
    conn.close()
    ok, msg = plugin.ejecutar_herramienta(
        "reintentar_vod", {"vod_id": ids["vod_error_id"], "motivo": "no debería pasar"}
    )
    print("4b. reintentar_vod (tope 3):", ok, msg)
    if ok:
        fallas.append("reintentar_vod debió rechazar con intentos=3")

    # 5. ajustar_streamer
    ok, msg = plugin.ejecutar_herramienta(
        "ajustar_streamer",
        {"streamer_id": ids["streamer_id"], "prioridad": 10, "motivo": "test manual: sube prioridad"},
    )
    print("5. ajustar_streamer:", ok, msg)
    if not ok:
        fallas.append("ajustar_streamer falló")
    else:
        conn = sqlite3.connect(ruta_db)
        fila = conn.execute("SELECT prioridad FROM streamers_objetivo WHERE id=?", (ids["streamer_id"],)).fetchone()
        conn.close()
        if fila != (10,):
            fallas.append(f"ajustar_streamer no actualizó bien: {fila}")

    # 6. consultar_rendimiento
    ok, msg = plugin.ejecutar_herramienta("consultar_rendimiento", {"dias": 14})
    print("6. consultar_rendimiento:", ok, msg[:200])
    if not ok:
        fallas.append("consultar_rendimiento falló")

    # 7. anotar_aprendizaje
    ok, msg = plugin.ejecutar_herramienta(
        "anotar_aprendizaje", {"texto": "Prueba manual de PluginFactoria ejecutada correctamente.", "etiqueta": "test"}
    )
    print("7. anotar_aprendizaje:", ok, msg)
    if not ok:
        fallas.append("anotar_aprendizaje falló")
    else:
        from scripts.nucleo.negocios.factoria import _RUTA_APRENDIZAJES
        if not _RUTA_APRENDIZAJES.exists() or "Prueba manual" not in _RUTA_APRENDIZAJES.read_text(encoding="utf-8"):
            fallas.append("anotar_aprendizaje no escribió el archivo esperado")

    # decisiones_lui debe tener filas
    conn = sqlite3.connect(ruta_db)
    n_decisiones = conn.execute("SELECT COUNT(*) FROM decisiones_lui WHERE negocio='factoria'").fetchone()[0]
    conn.close()
    print(f"decisiones_lui registradas: {n_decisiones}")
    if n_decisiones < 3:
        fallas.append(f"decisiones_lui tiene menos filas de las esperadas: {n_decisiones}")

    print("\n--- evaluar_despertar ---")
    decision = plugin.evaluar_despertar({}, {})
    print(decision)

    if fallas:
        print("\nFALLAS:")
        for f in fallas:
            print(" -", f)
        return 1

    print("\nTODAS LAS HERRAMIENTAS PASARON")
    return 0


if __name__ == "__main__":
    sys.exit(main())
