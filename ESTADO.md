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
- **Oficina 24/7 Mac↔S5**, SQLite WAL, panel 8787 con PIN/CSRF, router de agentes y cascada
  de 4 niveles (grep → Antigravity → subagente → Lui). Mercados: ES y USA.
- **TTS Gemini "Enceladus"** en `voice_engine.py` (`VOICE_PROVIDER=gemini_tts`, fallback a
  `edge_neural` si se acaba cuota). Librería de música instrumental en `assets/musica/`.

## En prueba
- **Conectar `contexto/viral_playbook.md` al banco de guiones 3D** (pedido 14-dic): hoy solo
  se usa en el flujo LLM genérico (`crear_pieza_del_dia`), NO en `BANCO_GUIONES_3D` (guiones
  fijos). Objetivo: que `motor-reels-v2` genere guion dinámico con la skill de viralidad +
  investigación de competencia, para comparar tráfico contra el banco fijo de `main`.
- **Cupo de Antigravity bajo** — delegar ahí es casi imposible por ahora.

## Descartado
- `mv`/`os.replace` para restaurar SQLite WAL; `sqlite3` CLI en Termux; confiar en
  `CF-Connecting-IP` fuera de loopback; voz `Giuseppe`; `motor-reels-cinema-v1` (Ken Burns,
  mala calidad visual).
