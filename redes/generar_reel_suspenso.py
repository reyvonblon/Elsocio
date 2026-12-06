#!/usr/bin/env python3
"""Genera un capítulo de ReelSuspenso (historias interactivas estilo Reddit) en MP4.

    python3 redes/generar_reel_suspenso.py [cap02|cap01] [--solo-audio] [--remux-audio]

Costo de tokens de video/Omni: 0 USD.
- Voz continua ágil: `en-US-BrianMultilingualNeural` (+4%, -2Hz) leyendo todo el guion
  de corrido vía `scripts/voice_engine.py`, sincronizada con `SentenceBoundary`.
- Audio y SFX 100% reales: Apple Synth Drone + notificaciones reales Apple (`Glass`, `Submarine`, `Pop`)
  + grabaciones reales de estática CCTV, puerta, teléfono y latido cardíaco.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ / "scripts") not in sys.path:
    sys.path.insert(0, str(RAIZ / "scripts"))

import voice_engine  # noqa: E402

VIDEO = RAIZ / "redes" / "video-logo"
SFX_DIR = VIDEO / "public" / "suspenso" / "sfx"
TMP_BASE_DIR = RAIZ / "produccion" / "808"
SALIDA_DIR = RAIZ / "clientes" / "808"

VOZ_DEFECTO = "en-US-BrianMultilingualNeural"
PITCH_DEFECTO = "-2Hz"
RATE_DEFECTO = "+4%"
ARROBA_DEFECTO = "@808.flix"
SR = 44100

MARCA_BLOQUE = {
    "cap01": ("const CAP_TURNO_NOCTURNO: EscenaSuspenso[] = [", "const CAP_DEPOSITO_42K"),
    "cap02": ("const CAP_DEPOSITO_42K: EscenaSuspenso[] = [", "const CAP_DEPOSITO_42K_P2"),
    "cap02_p2": ("const CAP_DEPOSITO_42K_P2: EscenaSuspenso[] = [", "const CAP_HERENCIA_CAJA"),
    "cap03": ("const CAP_HERENCIA_CAJA: EscenaSuspenso[] = [", "const CAP_DESPIDO_CONTRATO"),
    "cap04": ("const CAP_DESPIDO_CONTRATO: EscenaSuspenso[] = [", "const CAP_LAS_DOS_VELAS"),
    "cap05": ("const CAP_LAS_DOS_VELAS: EscenaSuspenso[] = [", "const CAP_CHAQUETA_BILL"),
    "cap06": ("const CAP_CHAQUETA_BILL: EscenaSuspenso[] = [", "const CAP_RETRASO_15MIN"),
    "cap07": ("const CAP_RETRASO_15MIN: EscenaSuspenso[] = [", "export const CAPITULOS_SUSPENSO"),
}

SALIDA_POR_CAP = {
    "cap01": "cap01_turno_nocturno.mp4",
    "cap02": "cap02_deposito_42k.mp4",
    "cap02_p2": "cap02_p2_opcion_b.mp4",
    "cap03": "cap03_herencia_caja.mp4",
    "cap04": "cap04_despido_contrato.mp4",
    "cap05": "cap05_las_dos_velas.mp4",
    "cap06": "cap06_chaqueta_bill.mp4",
    "cap07": "cap07_retraso_15min.mp4",
}

VOZ_POR_CAP = {
    "cap05": ("en-US-AvaMultilingualNeural", "+0Hz", "+4%"),
}

CAMA_POR_CAP = {
    "cap05": 0.00,
    "cap06": 0.00,
}


def leer_escenas(capitulo: str) -> list[dict[str, str]]:
    """Extrae texto, voz opcional y tipo de cada escena del capítulo en ReelSuspenso.tsx."""
    src = (VIDEO / "src" / "ReelSuspenso.tsx").read_text(encoding="utf-8")
    ini_tok, fin_tok = MARCA_BLOQUE[capitulo]
    ini = src.index(ini_tok)
    fin = src.index(fin_tok, ini)
    bloque = src[ini:fin]

    escenas: list[dict[str, str]] = []
    for m in re.finditer(r"\{([^{}]+)\}", bloque, re.DOTALL):
        item = m.group(1)
        m_texto = re.search(r'texto:\s*"([^"]+)"', item)
        m_tipo = re.search(r'tipo:\s*"([^"]+)"', item)
        if not m_texto or not m_tipo:
            continue
        m_voz = re.search(r'voz:\s*"([^"]+)"', item)
        escenas.append({
            "texto": m_texto.group(1),
            "voz": m_voz.group(1) if m_voz else m_texto.group(1),
            "tipo": m_tipo.group(1),
        })
    if not escenas:
        raise RuntimeError(f"No se encontraron escenas para {capitulo}.")
    return escenas


def duracion(ruta: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def locutar_toma_continua(
    escenas: list[dict[str, str]],
    tmp_dir: Path,
    voz: str = VOZ_DEFECTO,
    pitch: str = PITCH_DEFECTO,
    rate: str = RATE_DEFECTO,
) -> tuple[Path, list[dict], float]:
    """Sintetiza todo el guion de corrido para preservar la fluidez humana y extrae marcas exactas."""
    frases_voz = [e["voz"].strip() for e in escenas]
    guion_completo = " ".join(frases_voz)
    firma = hashlib.sha1(f"{voz}:{pitch}:{rate}:{guion_completo}".encode("utf-8")).hexdigest()[:12]

    voz_mp3 = tmp_dir / f"toma_{firma}.mp3"
    marcas_json = tmp_dir / f"marcas_{firma}.json"
    voz_wav = tmp_dir / f"toma_{firma}.wav"

    if voz_mp3.exists() and marcas_json.exists() and voz_wav.exists():
        marcas_oracion = json.loads(marcas_json.read_text(encoding="utf-8"))
    else:
        cfg = {"VOICE_NAME": voz, "VOICE_PITCH": pitch, "VOICE_RATE": rate}
        audio_bytes, marcas_oracion = voice_engine.sintetizar_edge_con_marcas(guion_completo, cfg)
        voz_mp3.write_bytes(audio_bytes)
        marcas_json.write_text(json.dumps(marcas_oracion, ensure_ascii=False, indent=2), encoding="utf-8")
        raw_wav = tmp_dir / f"raw_{firma}.wav"
        voice_engine._decodificar_a_wav_24k(voz_mp3, raw_wav, sample_rate=SR)
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_wav),
                "-af", "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-42dB,aresample=44100",
                "-ar", str(SR), "-ac", "1", str(voz_wav),
            ],
            check=True,
        )

    dur_voz = duracion(voz_wav)
    if len(marcas_oracion) == len(escenas):
        offset0 = float(marcas_oracion[0]["offset_seg"])
        inicios = [max(0.0, float(m["offset_seg"]) - offset0) for m in marcas_oracion]
    else:
        print(f"  AVISO: marcas_oracion={len(marcas_oracion)} vs escenas={len(escenas)}; usando alineación por texto.")
        inicios = voice_engine._extraer_inicios_desde_marcas(frases_voz, marcas_oracion, dur_voz)

    # Arranque inmediato (0.08s) para no perder retención en los primeros 2 segundos
    delay_ini = 0.08
    cola_fin = 0.55
    dur_total = round(delay_ini + dur_voz + cola_fin, 3)

    marcas: list[dict] = []
    for i, esc in enumerate(escenas):
        t_ini = delay_ini + inicios[i] if i > 0 else 0.0
        t_fin = delay_ini + inicios[i + 1] if i + 1 < len(inicios) else dur_total
        d_esc = round(max(0.8, t_fin - t_ini), 3)
        marcas.append({
            "inicio": round(t_ini, 3),
            "duracion": d_esc,
            "tipo": esc["tipo"],
        })

    voz_alineada = tmp_dir / "voz_alineada.wav"
    ms_ini = int(round(delay_ini * 1000))
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(voz_wav),
            "-af", f"adelay={ms_ini}|{ms_ini},apad=whole_dur={dur_total:.3f}",
            "-ar", str(SR), "-ac", "1", str(voz_alineada),
        ],
        check=True,
    )
    return voz_alineada, marcas, dur_total


def preparar_clips_sfx(tmp: Path) -> dict[str, Path]:
    """Prepara clips cortos normalizados desde grabaciones reales y sonidos Apple."""
    clips = {
        "notif": tmp / "sfx_notif.wav",
        "sub": tmp / "sfx_sub.wav",
        "pop": tmp / "sfx_pop.wav",
        "knock": tmp / "sfx_knock.wav",
        "static": tmp / "sfx_static.wav",
        "phone": tmp / "sfx_phone.wav",
        "heartbeat": tmp / "sfx_heartbeat.wav",
    }
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(SFX_DIR / "notif_apple.mp3"),
            "-af", "lowpass=f=4800,afade=t=in:st=0:d=0.015,volume=0.72",
            "-ar", str(SR), "-ac", "1", str(clips["notif"]),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(SFX_DIR / "sub_apple.mp3"),
            "-af", "lowpass=f=240,afade=t=in:st=0:d=0.06,volume=0.75",
            "-ar", str(SR), "-ac", "1", str(clips["sub"]),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(SFX_DIR / "pop_apple.mp3"),
            "-af", "lowpass=f=3800,afade=t=in:st=0:d=0.01,volume=0.72",
            "-ar", str(SR), "-ac", "1", str(clips["pop"]),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-ss", "2.22", "-t", "0.78", "-i", str(SFX_DIR / "door_knock_real.mp3"),
            "-af", "highpass=f=70,lowpass=f=2400,afade=t=in:st=0:d=0.025,afade=t=out:st=0.52:d=0.26,volume=0.78",
            "-ar", str(SR), "-ac", "1", str(clips["knock"]),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-ss", "0.10", "-t", "0.38", "-i", str(SFX_DIR / "static_real.mp3"),
            "-af", "bandpass=f=1200:width_type=h:w=1400,afade=t=in:st=0:d=0.03,afade=t=out:st=0.16:d=0.22,volume=0.24",
            "-ar", str(SR), "-ac", "1", str(clips["static"]),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-ss", "0.18", "-t", "0.95", "-i", str(SFX_DIR / "phone_ring_real.mp3"),
            "-af", "highpass=f=320,lowpass=f=3600,afade=t=in:st=0:d=0.04,afade=t=out:st=0.70:d=0.25,volume=0.40",
            "-ar", str(SR), "-ac", "1", str(clips["phone"]),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-ss", "0.20", "-t", "3.20", "-i", str(SFX_DIR / "heartbeat_real.mp3"),
            "-af", "lowpass=f=150,afade=t=in:st=0:d=0.25,afade=t=out:st=2.40:d=0.80,volume=0.55",
            "-ar", str(SR), "-ac", "1", str(clips["heartbeat"]),
        ],
        check=True,
    )
    return clips


def armar_audio_con_sfx_reales(
    voz_wav: Path,
    marcas: list[dict],
    dur_total: float,
    salida_m4a: Path,
    capitulo: str = "cap02",
) -> None:
    """Mezcla voz continua con Apple Drone + SFX reales sincronizados a cada escena."""
    clips = preparar_clips_sfx(salida_m4a.parent)
    drone_src = SFX_DIR / "drone_apple.mp3"

    inputs = [
        "-i", str(voz_wav),
        "-stream_loop", "-1", "-i", str(drone_src),
    ]
    sfx_nodes: list[str] = []
    cama_vol = CAMA_POR_CAP.get(capitulo, 0.10)
    filtros: list[str] = [
        "[0:a]highpass=f=80,equalizer=f=150:t=q:w=1.1:g=1.6,equalizer=f=300:t=q:w=1.2:g=-1.8,"
        "equalizer=f=6500:t=q:w=1.6:g=-1.2,acompressor=threshold=-18dB:ratio=2.4:attack=12:release=140[voz]",
        f"[1:a]atrim=0:{dur_total:.3f},asetpts=PTS-STARTPTS,lowpass=f=480,"
        f"afade=t=in:st=0:d=0.9,afade=t=out:st={max(0.4, dur_total - 0.9):.3f}:d=0.85,volume={cama_vol:.2f}[cama]",
    ]

    idx_in = 2

    def agregar_sfx(archivo: Path, t_sec: float, gain: float = 1.0) -> None:
        nonlocal idx_in
        inputs.extend(["-i", str(archivo)])
        ms = max(0, int(round(t_sec * 1000)))
        etq = f"s{idx_in}"
        gain_suave = gain * 0.42
        filtros.append(f"[{idx_in}:a]adelay={ms}|{ms},volume={gain_suave:.2f}[{etq}]")
        sfx_nodes.append(f"[{etq}]")
        idx_in += 1

    for m in marcas:
        t0 = m["inicio"]
        d = m["duracion"]
        tipo = m["tipo"]
        # Cap 01
        if tipo == "puerta_golpes":
            agregar_sfx(clips["knock"], t0 + d * 0.30, 0.72)
        elif tipo == "cam4_static":
            agregar_sfx(clips["static"], t0 + 0.02, 0.65)
        elif tipo == "telefono_timbre_1":
            agregar_sfx(clips["phone"], t0 + d * 0.72, 0.55)
        elif tipo == "telefono_timbre_3":
            agregar_sfx(clips["phone"], t0 + 0.06, 0.62)
            agregar_sfx(clips["phone"], t0 + d * 0.42, 0.68)
        # Cap 02
        elif tipo == "iphone_deposito":
            agregar_sfx(clips["notif"], 0.04, 0.75)
        elif tipo == "mensaje_oculto":
            agregar_sfx(clips["notif"], t0 + d * 0.45, 0.65)
        elif tipo == "mensaje_amenaza":
            agregar_sfx(clips["sub"], t0 + 0.08, 0.72)
        elif tipo == "cam_carro_cctv":
            agregar_sfx(clips["static"], t0 + 0.02, 0.65)
        elif tipo == "iphone_vibra":
            agregar_sfx(clips["notif"], t0 + 0.06, 0.65)
        elif tipo == "timer_0060":
            agregar_sfx(clips["heartbeat"], t0 + 0.02, 0.85)
        # Cap 02 Parte 2 (Opción B)
        elif tipo == "b_apagon":
            agregar_sfx(clips["pop"], 0.04, 0.26)
        elif tipo == "b_captura_prueba":
            agregar_sfx(clips["pop"], t0 + d * 0.35, 0.28)
        elif tipo == "b_puerta_bajan":
            agregar_sfx(clips["static"], t0 + 0.02, 0.30)
        elif tipo == "b_pasos_porche":
            agregar_sfx(clips["heartbeat"], t0 + 0.02, 0.42)
        elif tipo == "b_911_responde":
            agregar_sfx(clips["notif"], t0 + 0.05, 0.24)
        elif tipo == "b_perilla_gira":
            agregar_sfx(clips["knock"], t0 + d * 0.28, 0.38)
        elif tipo == "b_mensaje_saben":
            agregar_sfx(clips["sub"], t0 + 0.06, 0.38)
        elif tipo == "b_sirenas_luces":
            agregar_sfx(clips["notif"], t0 + 0.05, 0.28)
            agregar_sfx(clips["sub"], t0 + d * 0.30, 0.34)
        elif tipo == "b_corren_carro":
            agregar_sfx(clips["static"], t0 + 0.02, 0.26)
        elif tipo == "b_policia_explica":
            agregar_sfx(clips["pop"], t0 + d * 0.30, 0.24)
        elif tipo == "b_trampa_revelada":
            agregar_sfx(clips["sub"], t0 + 0.06, 0.36)
        elif tipo == "b_cuenta_congelada":
            agregar_sfx(clips["pop"], t0 + d * 0.30, 0.24)
        elif tipo == "b_cierre_p2":
            agregar_sfx(clips["notif"], t0 + d * 0.35, 0.22)
        # Cap 03
        elif tipo == "caja_hook":
            agregar_sfx(clips["sub"], 0.04, 0.52)
            agregar_sfx(clips["notif"], t0 + d * 0.42, 0.48)
        elif tipo == "lectura_escrituras":
            agregar_sfx(clips["pop"], t0 + d * 0.38, 0.42)
        elif tipo == "entrega_caja":
            agregar_sfx(clips["pop"], t0 + d * 0.32, 0.42)
        elif tipo == "risas_salon":
            agregar_sfx(clips["pop"], t0 + d * 0.25, 0.48)
        elif tipo == "clausula_deuda":
            agregar_sfx(clips["sub"], t0 + d * 0.30, 0.78)
        elif tipo == "giro_llave":
            agregar_sfx(clips["notif"], t0 + 0.05, 0.70)
        elif tipo == "acciones_empresa":
            agregar_sfx(clips["notif"], t0 + 0.05, 0.55)
            agregar_sfx(clips["pop"], t0 + d * 0.48, 0.45)
        elif tipo == "silencio_manejo":
            agregar_sfx(clips["sub"], t0 + 0.05, 0.75)
        elif tipo == "silencio_sala":
            agregar_sfx(clips["phone"], t0 + d * 0.38, 0.48)
        elif tipo == "dilema_contrato":
            agregar_sfx(clips["heartbeat"], t0 + 0.02, 0.75)
        # Cap 04
        elif tipo == "despido_hook":
            agregar_sfx(clips["sub"], 0.04, 0.52)
            agregar_sfx(clips["pop"], t0 + d * 0.40, 0.42)
        elif tipo == "tres_anos_trabajo":
            agregar_sfx(clips["pop"], t0 + d * 0.38, 0.38)
        elif tipo == "jefe_roba_credito":
            agregar_sfx(clips["pop"], t0 + d * 0.38, 0.40)
        elif tipo == "secreto_confianza":
            agregar_sfx(clips["notif"], t0 + d * 0.25, 0.58)
        elif tipo == "llamada_cliente":
            agregar_sfx(clips["phone"], t0 + 0.05, 0.58)
        elif tipo == "verdad_directa":
            agregar_sfx(clips["pop"], t0 + d * 0.72, 0.45)
        elif tipo == "lunes_cancelacion":
            agregar_sfx(clips["sub"], t0 + d * 0.28, 0.80)
        elif tipo == "propuesta_agencia":
            agregar_sfx(clips["notif"], t0 + 0.05, 0.68)
        elif tipo == "decision_tomada":
            agregar_sfx(clips["pop"], t0 + d * 0.35, 0.50)
        elif tipo == "exjefe_rogando":
            agregar_sfx(clips["notif"], t0 + 0.06, 0.52)
        elif tipo == "bloqueo_final":
            agregar_sfx(clips["sub"], t0 + 0.06, 0.65)
        elif tipo == "remate_final":
            agregar_sfx(clips["notif"], t0 + d * 0.38, 0.45)
        # Cap 05: Las dos velas
        elif tipo == "v_pastel_velas":
            agregar_sfx(clips["pop"], t0 + d * 0.30, 0.42)
        elif tipo == "v_guardar_dato":
            agregar_sfx(clips["notif"], t0 + 0.05, 0.62)
        elif tipo == "v_manos_raras":
            agregar_sfx(clips["heartbeat"], t0 + 0.05, 0.65)
        elif tipo == "v_velas_71":
            agregar_sfx(clips["sub"], t0 + d * 0.25, 0.78)
        elif tipo == "v_remate_71":
            agregar_sfx(clips["sub"], t0 + 0.04, 0.85)
        # Cap 06: La chaqueta de Bill
        elif tipo == "c_guardar_bill":
            agregar_sfx(clips["notif"], t0 + 0.05, 0.60)
        elif tipo == "c_chaqueta_sangre":
            agregar_sfx(clips["sub"], t0 + 0.06, 0.68)
        elif tipo == "c_debajo_cama":
            agregar_sfx(clips["heartbeat"], t0 + 0.04, 0.65)
        elif tipo == "c_grito_error":
            agregar_sfx(clips["sub"], t0 + 0.04, 0.85)
        elif tipo == "c_revelacion_bill":
            agregar_sfx(clips["heartbeat"], t0, 1.35)
            agregar_sfx(clips["sub"], t0 + d * 0.55, 1.55)
        # Cap 07: El retraso de 15 minutos
        elif tipo == "r_guardar_resenas":
            agregar_sfx(clips["notif"], t0 + 0.05, 0.62)
        elif tipo == "r_alerta_noche":
            agregar_sfx(clips["notif"], t0 + d * 0.35, 0.70)
        elif tipo == "r_intruso_lente":
            agregar_sfx(clips["static"], t0 + 0.02, 0.60)
        elif tipo == "r_cuarto_vacio":
            agregar_sfx(clips["heartbeat"], t0 + 0.05, 0.72)
        elif tipo == "r_lee_resena":
            agregar_sfx(clips["pop"], t0 + 0.05, 0.55)
        elif tipo == "r_debajo_cama":
            agregar_sfx(clips["sub"], t0 + 0.05, 0.82)
        elif tipo == "r_yo_entrando":
            agregar_sfx(clips["sub"], t0 + 0.05, 0.90)
        elif tipo in ("opcion_a", "opcion_b"):
            agregar_sfx(clips["pop"], t0 + 0.04, 0.55)

    mezclados = "[voz][cama]" + "".join(sfx_nodes)
    n_inputs = 2 + len(sfx_nodes)
    fade_out_st = max(0.2, dur_total - 0.3)
    filtros.append(
        f"{mezclados}amix=inputs={n_inputs}:duration=first:dropout_transition=0:normalize=0,"
        f"loudnorm=I=-14:TP=-1.5:LRA=9,afade=t=out:st={fade_out_st:.3f}:d=0.25[out]"
    )

    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            *inputs,
            "-filter_complex", ";".join(filtros),
            "-map", "[out]",
            "-t", f"{dur_total:.3f}", "-c:a", "aac", "-b:a", "192k", str(salida_m4a),
        ],
        check=True,
    )


def generar(
    capitulo: str = "cap02",
    voz: str = VOZ_DEFECTO,
    pitch: str = PITCH_DEFECTO,
    rate: str = RATE_DEFECTO,
    solo_audio: bool = False,
    remux_audio: bool = False,
) -> Path:
    print(f"\n=== Generando ReelSuspenso · {capitulo} (Voz ágil continua + SFX reales) ===")
    escenas = leer_escenas(capitulo)
    tmp = TMP_BASE_DIR / f"tmp_{capitulo}_v2"
    tmp.mkdir(parents=True, exist_ok=True)

    if capitulo in VOZ_POR_CAP and voz == VOZ_DEFECTO:
        voz, pitch, rate = VOZ_POR_CAP[capitulo]
    voz_wav, marcas, dur_total = locutar_toma_continua(escenas, tmp, voz=voz, pitch=pitch, rate=rate)
    tiempos = [m["duracion"] for m in marcas]
    for idx, (esc, m) in enumerate(zip(escenas, marcas)):
        print(f"  [{idx + 1:02d}/{len(escenas)}] @{m['inicio']:5.2f}s ({m['duracion']:4.2f}s) «{esc['texto']}»")

    SALIDA_DIR.mkdir(parents=True, exist_ok=True)
    audio_final = tmp / f"{capitulo}_mix.m4a"
    armar_audio_con_sfx_reales(voz_wav, marcas, dur_total, audio_final, capitulo=capitulo)
    print(f"  Audio maestro (-14 LUFS): {duracion(audio_final):.2f}s -> {audio_final}")

    if solo_audio:
        return audio_final

    mp4 = SALIDA_DIR / SALIDA_POR_CAP[capitulo]
    if remux_audio and mp4.exists():
        mp4_tmp = tmp / f"{capitulo}_remux.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-i", str(mp4), "-i", str(audio_final),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(mp4_tmp),
            ],
            check=True,
        )
        mp4_tmp.replace(mp4)
        print(f"  LISTO (audio remuxeado): {mp4} ({duracion(mp4):.1f}s)")
        return mp4

    props = json.dumps({
        "capitulo": capitulo,
        "arroba": ARROBA_DEFECTO,
        "tiempos": tiempos,
    }, ensure_ascii=False)

    frames = tmp / "frames"
    subprocess.run(["rm", "-rf", str(frames)], check=True)
    subprocess.run(
        [
            "npx", "remotion", "render", "ReelSuspenso", str(frames),
            "--sequence", "--image-format=png", f"--props={props}",
            "--browser-executable=/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "--gl=swiftshader", "--concurrency=1", "--timeout=60000", "--is-production=false",
        ],
        cwd=VIDEO, check=True,
    )

    primero = sorted(frames.glob("*.png"))[0].stem
    prefijo, _, numero = primero.rpartition("-")
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-framerate", "30", "-i", str(frames / f"{prefijo}-%0{len(numero)}d.png"),
            "-i", str(audio_final),
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(mp4),
        ],
        check=True,
    )
    subprocess.run(["rm", "-rf", str(frames)], check=True)
    print(f"  LISTO: {mp4} ({duracion(mp4):.1f}s)")
    return mp4


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    cap = args[0] if args else "cap02"
    generar(
        capitulo=cap,
        solo_audio="--solo-audio" in sys.argv,
        remux_audio="--remux-audio" in sys.argv,
    )
