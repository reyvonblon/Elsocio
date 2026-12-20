# ESTADO — El Socio

> Solo el estado VIVO. El historial completo hasta 2026-12 está en
> `docs/archivo/ESTADO_HISTORICO_2026-12.md`. Este archivo se SOBRESCRIBE y se
> mantiene bajo 4 KB.

## Base aprobada (lo que funciona hoy)
- **Motor de Reels 3D (`content_brain.producir_reel_3d_y_stories` + `render_reel_3d_socio.py`)
  recuperado y mergeado a `main` (14-dic).** Estaba en un `git stash` sin aplicar sobre
  `motor-reels-v2` desde hace días — por eso dejó de generar reels solo. Verificado generando
  `g04_brindis_notas_voz` real (hp-gpu, 4 formatos: monologo_directo/caminata_noir/
  llamada_altavoz/brindis_ironico). `motor-reels-v2` sigue viva para seguir iterando ahí.
- **Motor #3 El Socio Oficina (`content_brain.producir_reel_oficina` + `render_reel_oficina.py` +
  `redes/oficina_motor_escena.html`) aprobado y activo (16-dic).** 100% aislado de los otros 2
  motores: SVG animado 24 FPS (4 workers Playwright), voz oficial `Enceladus`, bigote expresivo
  sin boca, subtítulos virales 1 palabra con pop, 6 escenas distintas sin repetir y banco propio
  (`BANCO_GUIONES_OFICINA`). Rota 1 de cada 3 reels autónomos `$0` y también corre con
  `python3 scripts/content_brain.py --motor-oficina`.
- **Oficina 24/7 Mac↔S5**, SQLite WAL, panel 8787 con PIN/CSRF, router de agentes y cascada
  de 4 niveles (grep → Antigravity → subagente → Lui). Mercados: ES y USA.
- **TTS Gemini "Enceladus"** en `voice_engine.py` (`VOICE_PROVIDER=gemini_tts`, fallback a
  `edge_neural` si se acaba cuota). Librería de música instrumental en `assets/musica/`.

## En prueba
- **Núcleo genérico de Lui (`scripts/nucleo/`, commiteado 19-dic)**: `MotorLui` + lease
  Mac↔S5 + divergencia, en dry-run cada 15 min (solo observa, no actúa). `PluginFactoria`
  (7 herramientas) y bucle de tool-use auditado por Opus, 8/8 tests. `llamar_emergencia`
  confirmado S5-only (depende de `termux-telephony-call`, nunca corre en Mac). Falta:
  comparar dry-run 48h vs `socio_cerebro.py` antes de reemplazarlo de verdad (Fase 3), y
  mover el disparo del ciclo de ventas al S5 (hoy solo corre vía `launchd` en Mac).
- **`viral_playbook.md` + guiones 3D (20-dic, investigado):** NO hace falta tocar código —
  `BANCO_GUIONES_3D` (fijo, con tests propios) y el flujo dinámico con viral_playbook ya
  están separados a propósito; el camino dinámico (`adaptar_propuesta_a_guion_3d`) ya existe
  en `motor-reels-v2`. Solo falta decidir activarlo (sale del modo `$0`, cuesta por pieza)
  para comparar tráfico contra el banco fijo. Pendiente de decisión, no de código.
- **Web del Socio rediseñada nivel Awwwards (20-dic)**: `docs/index.html` reescrito completo
  (paleta ink/bone/grey, Clash Display/Syne+JetBrains Mono+Plus Jakarta Sans, Lenis+GSAP,
  5 casos con tratamientos únicos, sin 3D ni avatar con cara). Verificado: JS sin errores,
  WhatsApp/Web3Forms intactos. Falta: Raymond reemplace los 4 SVG placeholder en
  `docs/assets/casos/` por fotos/video reales, y decidir el push a GitHub Pages.
- **Cupo de Antigravity bajo** — delegar ahí es casi imposible por ahora.

## Descartado
- `mv`/`os.replace` para restaurar SQLite WAL; `sqlite3` CLI en Termux; confiar en
  `CF-Connecting-IP` fuera de loopback; voz `Giuseppe`; `motor-reels-cinema-v1` (Ken Burns,
  mala calidad visual).
- **Personaje 3D compuesto sobre fotos de fondo** (formato "expositor", 3 intentos 15-dic:
  blur, alternancia sin blur, luces+sombra+grain) — el Socio es cel-shading "Comic Noir", nunca
  cuadra con foto real sea cual sea el tratamiento de luz/corte. No volver a iterar aquí.
