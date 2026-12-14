# ESTADO — El Socio

> Solo el estado VIVO. El historial completo hasta 2026-12 está en
> `docs/archivo/ESTADO_HISTORICO_2026-12.md`. Este archivo se SOBRESCRIBE y se
> mantiene bajo 4 KB.

## Base aprobada (lo que funciona hoy)
- **Motor de Reels 3D v2 (`motor-reels-v2`, 100% a `$0`, `REELS_REQUIERE_APROBACION=true`, cero publicaciones):**
  - **Base congelada Piloto #1 v2 (`piloto_ep01_v2/piloto_ep01.mp4`, `31.03 s`, 745 f @ 24 fps):** rig 3D Mixamo sin hueco en cuello, lip-sync bigote +55%, voz unificada `Enceladus` (`sintetizar_bloques_socio_unificados`, `atempo 1.03x–1.10x`, `-14 LUFS`), vaso whisky ámbar translúcido (`-2.5 cm`, 0% clipping), subs `.ass` (`MarginR=175`, `#9E1B24`/`#D82B36`) y placa CTA Art-Deco.
  - **4 formatos rotativos 3D (`scripts/content_brain.py` + `scripts/render_reel_3d_socio.py` + `scripts/blender_piloto_ep01.py` + `scripts/blender_socio_rig.py`):** rotación automática (prohibido repetir 2 episodios seguidos), anti-muletillas (*"Qué ternura"*, *"sostén mi vaso"*, *"Socio, ayúdame"* máx. 1 cada 5) y duración acotada `20–32 s`:
    1. `monologo_directo` (`22–28 s`): sin teléfono ni vaso, gancho desde `0.2 s`, cortes dinámicos y gestos de `gesto_lucifer`.
    2. `caminata_noir` (`20–26 s`): sin teléfono ni vaso, `caminar_estilo` convertido a *In-Place* (`Start Walking` → `Brutal To Happy Walking` / `Walking` → `Stop Walking`) + tracking suave en terraza. Validado en `--dry-run-3d` (`dryrun_caminata_noir/ep_g02_caminata_renders_obra.mp4`, `22.22 s`, 534 f, `vram_post_mb=0`, `C:` intacto).
    3. `llamada_altavoz` (`26–32 s`): teléfono rojo + cliente `es-CO-SalomeNeural` con diálogos variados, `vaso_brindis=false`.
    4. `brindis_ironico` (`18–24 s`): único formato con `vaso_brindis=true` (`Drinking.fbx`), remate ácido corto.
  - **Autonomía 3–5 días a `$0`:** banco local humanizado de 10 guiones (`BANCO_GUIONES_3D`, `guion_id` persistido en `nota` con 0 repeticiones) + fallback automático a `$0` ante `CONTENT_MODO_CERO_USD=true` o fallo/saldo cero de Anthropic.
  - **2 Stories derivadas pulidas (`story_01.jpg` encuesta + `story_02.jpg` CTA):** pie `story_01` actualizado (*"Responde A o B en esta historia · Episodio completo en mi perfil"*), titular `story_02` en `top: 225px` / `54px` sin rozar el sombrero ni la barra IG.
  - **Limpieza en `ig_publisher.py`:** `--archivar-atascadas 38,40,47` disponible; publicación de piezas `generado` corre a `$0` sin depender de saldo LLM.
- **Oficina 24/7 Mac↔S5:** Mac manda (`presencia_mac.py`), Galaxy S5 releva; SQLite WAL con `backup()` + `quick_check`. Panel (puerto 8787) con PIN/CSRF y cola `pendiente_aprobacion`. **API Anthropic en saldo `$0` (06-dic); contenido cubierto al 100% por modo `$0`.**
- **Mercados activos:** ES y USA (Colombia pausada).

## En prueba
- **CI en GitHub Actions** (`.github/workflows/ci.yml`): tests (`test_motor_reels_v2.py` 33/33 en verde) + secretos + lint.

## Descartado
- `mv`/`os.replace` para restaurar SQLite WAL; `sqlite3` CLI en Termux; confiar en `CF-Connecting-IP` fuera de loopback; voz `Giuseppe`; whisky opaco salmón; repetir teléfono + brindis en todos los Reels.

## Pendiente antes del viaje
1. Archivar piezas viejas (`38,40,47`), activar variables `$0` en `.env` y encender publicación autónoma si apruebas `dryrun_caminata_noir`.
2. Sincronizar al S5 (`git pull`) y verificar `python3 scripts/doctor.py --con-s5`.
3. Renovar token de Instagram si quedan menos de ~15 días.
