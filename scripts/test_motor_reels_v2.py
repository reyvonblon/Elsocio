#!/usr/bin/env python3
"""Suite unitaria completa del Motor de Reels v2 (rama `motor-reels-v2`).

Cero red, cero tokens, cero cambios a `data/el_socio.db` ni a `contexto/RESULTADOS_MERCADO.md`.

    python3 scripts/test_motor_reels_v2.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import struct
import sys
import tempfile
import unittest
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

import content_brain  # noqa: E402
import content_manager  # noqa: E402
import database  # noqa: E402
import filtro_confidencial  # noqa: E402
import hp_worker  # noqa: E402
import ig_publisher  # noqa: E402
import insights_collector as ic  # noqa: E402
import minar_casos  # noqa: E402
import render_serie_socio  # noqa: E402
import vision_gate  # noqa: E402

DB_REAL = PROJECT_ROOT / "data" / "el_socio.db"


def _huella(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest() if ruta.exists() else "(no existe)"


def _escribir_png_sintetico(ruta: Path, ancho: int, alto: int, *, negro: bool = False) -> None:
    """Genera un PNG RGB válido usando solo stdlib (`struct` + `zlib`), sin depender de Pillow."""
    def _chunk(tipo: bytes, datos: bytes) -> bytes:
        crc = zlib.crc32(tipo + datos) & 0xFFFFFFFF
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", crc)

    raw = bytearray()
    for y in range(alto):
        raw.append(0)  # filtro None
        if negro:
            raw.extend(b"\x00\x00\x00" * ancho)
        else:
            # Banda superior clara (hueso) + franja rojo vino + bloque carbón: alto contraste real
            if y < alto // 3:
                color = bytes((244, 242, 236))
            elif y < (alto * 2) // 3:
                color = bytes((158, 27, 36))
            else:
                color = bytes((11, 11, 13))
            raw.extend(color * ancho)

    ihdr = struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(bytes(raw), level=1))
        + _chunk(b"IEND", b"")
    )
    ruta.write_bytes(png)


class BaseV2(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)
        self.db_path = self.tmp_dir / "v2_test.db"
        self.p_db = mock.patch.object(database, "DB_PATH", self.db_path)
        self.p_db.start()
        database.init_db()
        self.db_antes = _huella(DB_REAL)
        self.addCleanup(self._db_real_intacta)
        self.addCleanup(self.p_db.stop)
        self.addCleanup(self.tmp.cleanup)

    def _db_real_intacta(self) -> None:
        self.assertEqual(_huella(DB_REAL), self.db_antes, "una prueba tocó data/el_socio.db")


# --------------------------------------------------------- 1. Biblia y Casos Semilla

class TestBibliaYCasosSemilla(unittest.TestCase):
    def test_personaje_el_socio_max_50_lineas_y_sin_nombre_interno(self) -> None:
        ruta = PROJECT_ROOT / "data" / "PERSONAJE_EL_SOCIO.md"
        self.assertTrue(ruta.is_file(), "falta data/PERSONAJE_EL_SOCIO.md")
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lineas), 50, f"superó 50 líneas ({len(lineas)})")
        texto = "\n".join(lineas)
        self.assertIn("El Socio", texto)
        self.assertIn("#0B0B0D", texto)
        self.assertIn("#9E1B24", texto)
        # No debe mencionar el nombre interno del agente ni siquiera en la biblia pública
        self.assertNotIn("lui", texto.lower())

    def test_casos_aprobados_max_50_lineas_con_5_semillas_anonimizadas(self) -> None:
        ruta = PROJECT_ROOT / "data" / "CASOS_APROBADOS.md"
        self.assertTrue(ruta.is_file(), "falta data/CASOS_APROBADOS.md")
        lineas = ruta.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(lineas), 50, f"superó 50 líneas ({len(lineas)})")
        casos = minar_casos.cargar_casos_aprobados(ruta)
        self.assertEqual(len(casos), 5)
        ids = [c["caso_id"] for c in casos]
        self.assertEqual(ids[0], "libro-4-idiomas")
        for c in casos:
            res = filtro_confidencial.escanear_textos(c["titulo"], c["dolor"], c["solucion"], c["resultado"])
            self.assertTrue(res["ok"], f"caso semilla filtró término prohibido: {c['caso_id']} -> {res}")

    def test_confidencial_txt_esta_en_gitignore(self) -> None:
        gi = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("data/CONFIDENCIAL.txt", gi)
        self.assertTrue((PROJECT_ROOT / "data" / "CONFIDENCIAL.txt").is_file())


# --------------------------------------------------------- 2. Filtro Confidencial (0 tokens)

class TestFiltroConfidencial(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.conf = Path(self.tmp.name) / "CONFIDENCIAL.txt"
        self.conf.write_text("# comentarios\nCliente Secreto\nProyecto Alfa\nAutosanación\n", encoding="utf-8")
        self.addCleanup(self.tmp.cleanup)

    def test_bloquea_termino_de_confidencial_y_tildes(self) -> None:
        res = filtro_confidencial.escanear_textos(
            "Este libro de autosanacion quedó listo.", ruta_confidencial=self.conf
        )
        self.assertFalse(res["ok"])
        self.assertTrue(any("Autosanación" in h for h in res["hallazgos"]))

    def test_siempre_bloquea_nombre_interno_sin_falsos_positivos(self) -> None:
        vacio = Path(self.tmp.name) / "no_existe.txt"
        # Nombre interno prohibido siempre
        malo = filtro_confidencial.escanear_textos("Esto lo hizo Lui en la madrugada.", ruta_confidencial=vacio)
        self.assertFalse(malo["ok"])
        # Substring normal ('fluir', 'incluir') NO debe bloquearse
        bueno = filtro_confidencial.escanear_textos(
            "Todo debe fluir e incluir control editorial.", ruta_confidencial=vacio
        )
        self.assertTrue(bueno["ok"], bueno)

    def test_detecta_nombre_propio_no_autorizado_y_aborta(self) -> None:
        with self.assertRaises(filtro_confidencial.ErrorConfidencialidad) as ctx:
            filtro_confidencial.validar_o_abortar(
                {"guion": "A medianoche nos llamó Carlos Pérez para salvar su libro."},
                ruta_confidencial=self.conf,
            )
        self.assertTrue(any("Carlos Pérez" in h for h in ctx.exception.hallazgos))

    def test_piloto_01_pasa_filtro_confidencial_limpio(self) -> None:
        props = render_serie_socio.episodio_piloto_01_props()
        res = filtro_confidencial.validar_o_abortar(props)
        self.assertTrue(res["ok"], res)


# --------------------------------------------------------- 3. Minar Casos (Lista Blanca 0 tokens)

class TestMinarCasos(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "Proyectos_IA"
        self.root.mkdir()
        self.aprobados_md = PROJECT_ROOT / "data" / "CASOS_APROBADOS.md"
        self.addCleanup(self.tmp.cleanup)

    def test_lista_blanca_estricta_nunca_abre_pdf_excel_imagenes_ni_codigo(self) -> None:
        # Proyecto 1: solo archivos prohibidos (PDF, xlsx, png, py) y SIN ESTADO.md
        p_priv = self.root / "Proyecto_Privado"
        p_priv.mkdir()
        (p_priv / "contrato.pdf").write_bytes(b"%PDF-1.4 secreto")
        (p_priv / "finanzas.xlsx").write_bytes(b"PK\x03\x04 secreto")
        (p_priv / "captura.png").write_bytes(b"\x89PNG secreto")
        (p_priv / "main.py").write_text("base aprobada\npublicable: si\n", encoding="utf-8")

        # Proyecto 2: ESTADO.md con `base aprobada` pero SIN `publicable: si`
        p_sin_flag = self.root / "Proyecto_Solo_Base"
        p_sin_flag.mkdir()
        (p_sin_flag / "ESTADO.md").write_text("# Proyecto interno\nEstado: base aprobada\n", encoding="utf-8")

        # Proyecto 3: ESTADO.md con `publicable: si` pero SIN `base aprobada`
        p_sin_base = self.root / "Proyecto_Sin_Base"
        p_sin_base.mkdir()
        (p_sin_base / "ESTADO.md").write_text("# Borrador\npublicable: si\n", encoding="utf-8")

        # Proyecto 4: ESTADO.md válido (base aprobada + publicable: si, 100% anonimizado)
        p_ok = self.root / "Motor_Catalogo_Moda"
        p_ok.mkdir()
        (p_ok / "ESTADO.md").write_text(
            "# Catálogo automatizado para marca independiente\n"
            "Estado: base aprobada\n"
            "publicable: si\n"
            "nicho: ecommerce-catalogo-visual\n"
            "dolor: Fotos inconsistentes frenando lanzamientos.\n"
            "solucion: Pipeline visual uniforme por lote.\n"
            "resultado: Catálogo parejo listo para tienda.\n",
            encoding="utf-8",
        )
        # Archivo prohibido al lado del ESTADO.md válido: nunca debe abrirse
        (p_ok / "clientes.pdf").write_bytes(b"%PDF-1.4")

        res = minar_casos.escanear_proyectos(self.root, ruta_aprobados=self.aprobados_md)
        self.assertTrue(res["ok"])
        # Solo se leyeron archivos exactamente llamados ESTADO.md
        for leido in res["archivos_leidos"]:
            self.assertEqual(Path(leido).name, "ESTADO.md", f"abrió archivo prohibido: {leido}")
        ids = [c["caso_id"] for c in res["casos"]]
        # 5 semillas + 1 proyecto aprobado en disco
        self.assertEqual(len(ids), 6)
        self.assertIn("motor-catalogo-moda", ids)
        self.assertNotIn("proyecto-privado", ids)
        self.assertNotIn("proyecto-solo-base", ids)
        self.assertNotIn("proyecto-sin-base", ids)


# --------------------------------------------------------- 4. Prioridad 100% Reels y Anti-Repetición Global

class TestPrioridadReelsYAntirepeticion(BaseV2):
    def test_solo_reels_por_defecto_y_configurable_por_flag(self) -> None:
        # Por defecto / CONTENT_SOLO_REELS=true -> 100% Reels
        conf_default = content_brain.leer_config_contenido({"ANTHROPIC_API_KEY": "k"})
        self.assertTrue(conf_default["solo_reels"])
        self.assertEqual(conf_default["max_videos"], 2)
        self.assertEqual(conf_default["max_posts"], 0)
        self.assertEqual(conf_default["max_historias"], 0)
        self.assertEqual(conf_default["max_carruseles"], 0)
        self.assertEqual(content_brain.calcular_faltantes_hoy(conf_default), ["video", "video"])

        # Forzar carrusel o historia con CONTENT_SOLO_REELS=true bloquea sin llamar API
        with mock.patch.object(content_brain.sales_agent, "llamar_api",
                               side_effect=AssertionError("no debe gastar API en carrusel")):
            res = content_brain.CerebroContenido({"ANTHROPIC_API_KEY": "k"}).crear_pieza_del_dia(
                tipo_forzado="carrusel", renderizar=False
            )
        self.assertFalse(res["ok"])
        self.assertIn("CONTENT_SOLO_REELS=true", str(res["motivo"]))

        # Flag en false reactiva el mix completo
        conf_mix = content_brain.leer_config_contenido({"ANTHROPIC_API_KEY": "k", "CONTENT_SOLO_REELS": "false"})
        self.assertFalse(conf_mix["solo_reels"])
        self.assertEqual(conf_mix["max_carruseles"], 1)
        self.assertEqual(conf_mix["max_historias"], 2)

    def test_ventanas_diferenciadas_antirepeticion_global(self) -> None:
        # Insertar 10 piezas mezclando Reels y carruseles:
        # La más vieja (#1) tiene caso_id='caso-viejo' y nicho='nicho-viejo'
        database.enqueue_content(
            tipo="carrusel", gancho="Gancho 1", nicho="nicho-viejo",
            caso_id="caso-viejo", formato="carrusel", color_fondo="carbon", escenario="terraza",
        )
        for i in range(2, 11):
            database.enqueue_content(
                tipo="video" if i % 2 == 0 else "carrusel",
                gancho=f"Gancho {i}",
                nicho=f"nicho-{i}",
                caso_id=f"caso-{i}",
                formato="serie_socio" if i % 2 == 0 else "carrusel",
                color_fondo="carbon" if i % 2 == 0 else "hueso",
                escenario="terraza" if i % 2 == 0 else "consola",
            )
        # Ahora la pieza #10 (más reciente) es: video, nicho-10, caso-10, serie_socio, carbon, terraza
        # 1) caso_id: 'caso-viejo' sigue dentro de los últimos 10 -> BLOQUEADO
        rep_caso = database.verificar_antirepeticion_global(caso_id="caso-viejo")
        self.assertTrue(any("caso_id" in m for m in rep_caso))

        # 2) nicho: 'nicho-viejo' está en la posición 10 (fuera de ventana 5) -> PERMITIDO;
        #    'nicho-7' está dentro de los últimos 5 -> BLOQUEADO
        self.assertEqual(database.verificar_antirepeticion_global(nicho="nicho-viejo"), [])
        rep_nicho = database.verificar_antirepeticion_global(nicho="nicho-7")
        self.assertTrue(any("nicho" in m for m in rep_nicho))

        # 3) color_fondo: último 1 post fue 'carbon' -> 'carbon' BLOQUEADO, 'hueso' PERMITIDO
        rep_color = database.verificar_antirepeticion_global(color_fondo="carbon")
        self.assertTrue(any("color_fondo" in m for m in rep_color))
        self.assertEqual(database.verificar_antirepeticion_global(color_fondo="hueso"), [])

        # 4) formato (multi-formato): último 1 fue 'serie_socio' -> 'serie_socio' BLOQUEADO, 'carrusel' OK
        rep_fmt = database.verificar_antirepeticion_global(formato="serie_socio", solo_reels_serie=False)
        self.assertTrue(any("formato" in m for m in rep_fmt))
        self.assertEqual(database.verificar_antirepeticion_global(formato="carrusel", solo_reels_serie=False), [])

        # 5) modo solo_reels_serie=True: permite repetir formato='serie_socio', pero exige variar 'escenario'
        rep_esc_igual = database.verificar_antirepeticion_global(
            formato="serie_socio", escenario="terraza", color_fondo="hueso", solo_reels_serie=True
        )
        self.assertTrue(any("escenario" in m for m in rep_esc_igual))
        self.assertEqual(
            database.verificar_antirepeticion_global(
                formato="serie_socio", escenario="oficina-caos", color_fondo="hueso", solo_reels_serie=True
            ),
            [],
        )


# --------------------------------------------------------- 5. Métricas de Carruseles y Posts

class TestMetricasCarruselesYPosts(BaseV2):
    def _publicar(self, tipo: str, media_id: str, horas: float = 30.0) -> int:
        pid = database.enqueue_content(tipo=tipo, gancho=f"Gancho {tipo} {media_id}")
        database.update_content(pid, estado="publicado", ig_media_id=media_id)
        sello = (datetime.now() - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M:%S")
        with sqlite3.connect(database.DB_PATH) as conn:
            conn.execute("UPDATE content_queue SET published_at=? WHERE id=?", (sello, pid))
        return pid

    def test_captura_reels_carruseles_y_posts_excluyendo_historias(self) -> None:
        pid_reel = self._publicar("video", "M_REEL")
        pid_car = self._publicar("carrusel", "M_CAR")
        pid_post = self._publicar("post", "M_POST")
        self._publicar("historia", "M_HIST")

        llamadas_tipo: list[tuple[str, str]] = []

        def fake_insights(media_id: str, base: str, token: str, *, tipo: str = "video") -> dict:
            llamadas_tipo.append((media_id, tipo))
            if tipo == "video":
                return {
                    "views": 1200, "reach": 950, "saved": 42, "shares": 19,
                    "likes": 65, "ig_reels_avg_watch_time": 14500, "reels_skip_rate": 28.4,
                }
            return {"views": 640, "reach": 510, "saved": 31, "shares": 11, "likes": 40}

        with mock.patch.object(ic.ig_publisher, "cargar_config_ig",
                               return_value={"IG_ACCESS_TOKEN": "T", "IG_USER_ID": ""}), \
             mock.patch.object(ic.ig_publisher, "_url_base_graph", return_value="https://graph"), \
             mock.patch.object(ic, "insights_de_media", side_effect=fake_insights), \
             mock.patch.object(ic, "comentarios_de_media", return_value=(2, 1, "")), \
             mock.patch.object(ic, "duracion_de", return_value=27.0):
            res = ic.capturar()

        self.assertTrue(res["ok"])
        self.assertEqual(len(res["capturadas"]), 3)
        self.assertEqual(dict(llamadas_tipo), {"M_REEL": "video", "M_CAR": "carrusel", "M_POST": "post"})

        m_reel = database.metricas_de(pid_reel, "24h")
        self.assertEqual((m_reel["vistas"], m_reel["alcance"], m_reel["guardados"], m_reel["compartidos"]),
                         (1200, 950, 42, 19))
        self.assertEqual(m_reel["watch_time_ms"], 14500)
        self.assertEqual(m_reel["skip_rate_pct"], 28.4)

        m_car = database.metricas_de(pid_car, "24h")
        self.assertEqual((m_car["vistas"], m_car["alcance"], m_car["guardados"], m_car["compartidos"]),
                         (640, 510, 31, 11))
        self.assertEqual(m_car["watch_time_ms"], 0)
        self.assertIsNone(m_car["skip_rate_pct"])

        m_post = database.metricas_de(pid_post, "24h")
        self.assertEqual(m_post["vistas"], 640)


# --------------------------------------------------------- 6. Vision Gate + HP-First Fallback + Cover URL

class TestVisionGateYRenderOrchestrator(BaseV2):
    def test_vision_gate_rechaza_pantalla_negra_y_aprueba_frame_valido(self) -> None:
        negro = self.tmp_dir / "negro.png"
        valido_0 = self.tmp_dir / "frame0.png"
        valido_m = self.tmp_dir / "medio.png"
        _escribir_png_sintetico(negro, 180, 320, negro=True)
        _escribir_png_sintetico(valido_0, 180, 320, negro=False)
        _escribir_png_sintetico(valido_m, 180, 320, negro=False)

        # Mockear estadísticas cuando ni Pillow ni ffmpeg estén en el PATH del sandbox
        def fake_stats(p: Path) -> dict[str, float]:
            if p.name == "negro.png":
                return {"luma_media": 0.0, "luma_std": 0.0, "pct_no_oscuro": 0.0}
            return {"luma_media": 92.4, "luma_std": 64.1, "pct_no_oscuro": 0.66}

        with mock.patch.object(vision_gate, "_estadisticas_pixeles", side_effect=fake_stats):
            r_negro = vision_gate.evaluar_render(negro, valido_m, offline=True)
            self.assertFalse(r_negro["aprobado"])
            self.assertTrue(any("negra" in e for e in r_negro["errores"]))

            r_ok_off = vision_gate.evaluar_render(valido_0, valido_m, offline=True)
            self.assertTrue(r_ok_off["aprobado"], r_ok_off)

            # Con Claude Vision mockeado aprobando
            with mock.patch.object(
                vision_gate, "llamar_claude_vision",
                return_value={
                    "pantalla_negra": False, "portada_visible_frame_0": True,
                    "legible_en_celular": True, "texto_cortado": False,
                    "aprobado": True, "resumen": "Portada nítida y legible.", "hallazgos": [],
                },
            ):
                r_vis = vision_gate.evaluar_render(
                    valido_0, valido_m, offline=False, cfg={"ANTHROPIC_API_KEY": "k"}
                )
            self.assertTrue(r_vis["aprobado"], r_vis)

            # Con Claude Vision detectando texto cortado -> rechaza
            with mock.patch.object(
                vision_gate, "llamar_claude_vision",
                return_value={
                    "pantalla_negra": False, "portada_visible_frame_0": True,
                    "legible_en_celular": True, "texto_cortado": True,
                    "aprobado": False, "resumen": "Texto cortado.", "hallazgos": ["margen derecho"],
                },
            ):
                r_cut = vision_gate.evaluar_render(
                    valido_0, valido_m, offline=False, cfg={"ANTHROPIC_API_KEY": "k"}
                )
            self.assertFalse(r_cut["aprobado"])

    def test_hp_first_y_fallback_automatico_al_mac(self) -> None:
        props = render_serie_socio.episodio_piloto_01_props()
        out_dir = self.tmp_dir / "preview_test"
        cover_f = out_dir / "cover_piloto_01.jpg"
        medio_f = out_dir / "frame_medio.jpg"
        mp4_f = out_dir / "episodio_01_piloto.mp4"

        def _crear_salidas(*_a, **_kw) -> dict:
            out_dir.mkdir(parents=True, exist_ok=True)
            _escribir_png_sintetico(cover_f, 180, 320, negro=False)
            _escribir_png_sintetico(medio_f, 180, 320, negro=False)
            mp4_f.write_bytes(b"fake-mp4")
            return {
                "ok": True, "motor": "hp_gpu", "codec": "h264_nvenc",
                "mp4": str(mp4_f), "cover": str(cover_f), "frame_medio": str(medio_f),
            }

        # Caso A: HP responde -> delega a HP GPU sin tocar Mac
        with mock.patch.object(hp_worker, "hp_disponible", return_value=True), \
             mock.patch.object(hp_worker, "render_serie_remoto", side_effect=_crear_salidas) as m_hp, \
             mock.patch.object(render_serie_socio, "_render_fallback_mac",
                               side_effect=AssertionError("no debe caer al Mac si HP responde")), \
             mock.patch.object(vision_gate, "_estadisticas_pixeles",
                               return_value={"luma_media": 80.0, "luma_std": 55.0, "pct_no_oscuro": 0.6}):
            res_hp = render_serie_socio.producir_episodio(props, out_dir, con_voz=False, vision_offline=True)
        self.assertTrue(res_hp["ok"], res_hp)
        self.assertEqual(res_hp["motor_render"], "hp_gpu")
        self.assertEqual(res_hp["codec"], "h264_nvenc")
        self.assertFalse(res_hp["publicado"])
        self.assertEqual(m_hp.call_count, 1)

        # Caso B: HP apagada (timeout 2s) -> fallback automático al Mac
        def _crear_salidas_mac(*_a, **_kw) -> dict:
            res = _crear_salidas()
            res["motor"] = "mac_fallback"
            res["codec"] = "libx264"
            return res

        with mock.patch.object(hp_worker, "hp_disponible", return_value=False), \
             mock.patch.object(hp_worker, "render_serie_remoto",
                               side_effect=AssertionError("no debe llamar render remoto si HP está apagada")), \
             mock.patch.object(render_serie_socio, "_render_fallback_mac", side_effect=_crear_salidas_mac) as m_mac, \
             mock.patch.object(vision_gate, "_estadisticas_pixeles",
                               return_value={"luma_media": 80.0, "luma_std": 55.0, "pct_no_oscuro": 0.6}):
            res_mac = render_serie_socio.producir_episodio(props, out_dir, con_voz=False, vision_offline=True)
        self.assertTrue(res_mac["ok"], res_mac)
        self.assertEqual(res_mac["motor_render"], "mac_fallback")
        self.assertEqual(m_mac.call_count, 1)

    def test_candado_reels_requiere_aprobacion_activo_en_env(self) -> None:
        self.assertFalse(
            ig_publisher.modo_autonomo_activo({"IG_AUTO_PUBLISH": "1", "REELS_REQUIERE_APROBACION": "true"})
        )


# --------------------------------------------------------- 7. XTTS-v2 HP-First + Edge-TTS Fallback + EL_SOCIO_VOICE_WAV

class TestXttsV2HpFirstYFallback(BaseV2):
    def test_cadena_baritono_nocturno_cumple_eq_compresor_lufs_sin_acelerar(self) -> None:
        f = hp_worker.FILTRO_BARITONO_NOCTURNO
        self.assertIn("highpass=f=60", f)
        self.assertIn("equalizer=f=120", f)
        self.assertIn("acompressor=", f)
        self.assertIn("loudnorm=I=-14", f)
        self.assertNotIn("atempo", f)
        self.assertIn("highpass=f=300", hp_worker.FILTRO_TELEFONO_CLIENTE)
        self.assertIn("lowpass=f=3200", hp_worker.FILTRO_TELEFONO_CLIENTE)

    def test_giuseppe_prohibido_para_el_socio(self) -> None:
        import voice_engine
        self.assertNotIn("Giuseppe", voice_engine.VOZ_EDGE_DEFECTO)
        with self.assertRaises(voice_engine.ErrorVoz):
            voice_engine.validar_voz_permitida("it-IT-GiuseppeMultilingualNeural")
        self.assertEqual(voice_engine.validar_voz_permitida("es-AR-TomasNeural"), "es-AR-TomasNeural")

    def test_xtts_hp_first_usa_hp_si_responde_y_soporta_voice_wav(self) -> None:
        out_wav = self.tmp_dir / "voz_ok.wav"
        ref_wav = self.tmp_dir / "mi_voz.wav"
        ref_wav.write_bytes(b"RIFF0000WAVEfmt ")

        capturado: dict[str, object] = {}

        def fake_lote(tareas, out_dir, *, voice_wav_local=None, timeout_s=240):
            capturado["tareas"] = tareas
            capturado["voice_wav_local"] = voice_wav_local
            out_wav.write_bytes(b"RIFF0000WAVEfmt ")
            return {
                "ok": True,
                "motor": "hp_xtts_v2",
                "gpu": "NVIDIA GeForce GTX 1650",
                "t_load_s": 6.2,
                "duracion_total_s": 9.8,
                "vram_peak_mb": 1820.5,
                "vram_after_free_mb": 0.0,
                "vram_post_proceso_mb": "120",
                "resultados": [{
                    "id": "voz",
                    "speaker": "mi_voz.wav",
                    "modo_voz": "clone_wav",
                    "duracion_gen_s": 3.1,
                    "duracion_audio_s": 12.4,
                }],
            }

        with mock.patch.dict(os.environ, {"EL_SOCIO_VOICE_WAV": str(ref_wav)}, clear=False), \
             mock.patch.object(hp_worker, "hp_disponible", return_value=True) as m_ping, \
             mock.patch.object(hp_worker, "_ejecutar_lote_xtts_en_hp", side_effect=fake_lote), \
             mock.patch.object(hp_worker, "sintetizar_edge_fallback",
                               side_effect=AssertionError("no debe caer a Edge si HP responde")):
            res = hp_worker.sintetizar_xtts_hp_first("Prueba barítono nocturno.", out_wav)

        self.assertTrue(res["ok"], res)
        self.assertEqual(res["motor"], "hp_xtts_v2")
        self.assertEqual(res["modo_voz"], "clone_wav")
        self.assertFalse(res["fallback_mac"])
        self.assertEqual(capturado["voice_wav_local"], ref_wav.resolve())
        m_ping.assert_called_once_with(timeout=2.0)

    def test_xtts_hp_apagada_cae_automatico_a_edge_grave(self) -> None:
        out_wav = self.tmp_dir / "voz_fb.wav"
        with mock.patch.object(hp_worker, "hp_disponible", return_value=False) as m_ping, \
             mock.patch.object(hp_worker, "_ejecutar_lote_xtts_en_hp",
                               side_effect=AssertionError("no debe llamar HP si timeout 2s falla")), \
             mock.patch.object(
                 hp_worker, "sintetizar_edge_fallback",
                 return_value={"ok": True, "motor": "edge_fallback", "voz": "es-ES-AlvaroNeural", "fallback_mac": True},
             ) as m_fb:
            res = hp_worker.sintetizar_xtts_hp_first("Prueba fallback.", out_wav)

        self.assertTrue(res["ok"], res)
        self.assertEqual(res["motor"], "edge_fallback")
        self.assertEqual(res["motivo_fallback"], "hp_apagada_o_timeout_2s")
        m_ping.assert_called_once_with(timeout=2.0)
        m_fb.assert_called_once()

    def test_voice_wav_inexistente_falla_limpio(self) -> None:
        out_wav = self.tmp_dir / "voz_bad.wav"
        res = hp_worker.sintetizar_xtts_hp_first("Hola", out_wav, speaker_wav=self.tmp_dir / "no_existe.wav")
        self.assertFalse(res["ok"])
        self.assertIn("EL_SOCIO_VOICE_WAV", str(res.get("motivo")))

    def test_voz_s5_enceladus_delega_a_s5_y_cliente_usa_salome(self) -> None:
        import voz_socio_s5
        out_wav = self.tmp_dir / "enceladus.wav"

        def fake_s5(texto: str, raw_out: Path, *, timeout_s: int = 30, direccion: str = ""):
            raw_out.write_bytes(b"RIFF0000WAVEfmt ")
            return True, "Enceladus", "gemini-2.5-flash-preview-tts", ""

        with mock.patch.object(voz_socio_s5.voz_nativa_s5, "_leer_env_var", side_effect=lambda k, d="": "" if k == "GEMINI_TTS_API_KEY" else d), \
             mock.patch.object(voz_socio_s5, "_sintetizar_en_s5_ssh", side_effect=fake_s5) as m_s5:
            res = voz_socio_s5.sintetizar_voz_enceladus("¿Aló?", out_wav, masterizar=False)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["voz"], "Enceladus")
        self.assertEqual(res["modelo"], "gemini-2.5-flash-preview-tts")
        self.assertEqual(res["origen"], "gemini_tts_via_s5")
        self.assertTrue(out_wav.is_file())
        m_s5.assert_called_once()

    def test_voz_s5_prompt_actoral_colombiano_neutro_prohibe_mexicano_y_espana(self) -> None:
        import voz_socio_s5
        prompt = voz_socio_s5._construir_prompt_actoral("Qué ternura... sostén mi vaso.")
        low = prompt.lower()
        self.assertIn("colombiana", low)
        self.assertIn("prohibido", low)
        self.assertIn("mexicano", low)
        self.assertIn("españa", low)
        self.assertIn("lucifer", low)
        self.assertIn("pícaro", low)
        self.assertIn("sonrisa irónica", low)
        self.assertIn("Qué ternura... sostén mi vaso.", prompt)
        self.assertEqual(voz_socio_s5.MODELO_ACTORAL_PRIMARIO, "gemini-2.5-flash-preview-tts")
        self.assertIn("gemini-3.1-flash-tts-preview", voz_socio_s5.MODELOS_ACTORALES)

    def test_pipeline_3d_blender_y_mixamo_rig_sintaxis_y_estandares(self) -> None:
        import ast
        rig_src = (PROJECT_ROOT / "scripts" / "blender_socio_rig.py").read_text(encoding="utf-8")
        set_src = (PROJECT_ROOT / "scripts" / "blender_terraza_noir.py").read_text(encoding="utf-8")
        gen_src = (PROJECT_ROOT / "scripts" / "generar_malla_mixamo.py").read_text(encoding="utf-8")
        cln_src = (PROJECT_ROOT / "scripts" / "blender_limpiar_para_mixamo.py").read_text(encoding="utf-8")
        for src in (rig_src, set_src, gen_src, cln_src):
            ast.parse(src)
        # Rig 3D debe exponer Shader Cómic Noir, cabeza 3D, lip-sync bigote y acoplador Mixamo NLA
        for simbolo in (
            "def crear_shader_comic_noir",
            "def construir_cabeza_socio_3d",
            "def aplicar_lipsync_audio",
            "def ensamblar_socio_mixamo",
            "mixamorig:Head",
            r"D:\ElSocioWorker\assets_3d\mixamo",
        ):
            self.assertIn(simbolo, rig_src)
        # Set 3D #1 debe operar a 24 fps, sin vaso duplicado por defecto y sin Image as Plane
        self.assertIn("FPS_SERIE = 24", set_src)
        self.assertIn('"con_vaso_mesa": "0"', set_src)
        self.assertNotIn("Socio_Plano_25D", set_src)
        self.assertNotIn("Principled Volume", set_src)
        # Limpiador Mixamo debe normalizar a 1.82 m, exportar socio_para_mixamo.fbx y generar vistas de control
        self.assertIn("socio_para_mixamo.fbx", cln_src)
        self.assertIn("1.82", cln_src)
        self.assertIn("preview_malla_frente.png", cln_src)
        self.assertIn("preview_malla_espalda.png", cln_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)



