# RELEVO — Migración Mac → S5 (24/7 sin el Mac)

Fecha: 2026-12-22 · Sesión: arquitecto (Opus). Cerrado y verificado.

> ⚠️ **Otra sesión escribió sobre este archivo a mitad de la tarea** (08:13) afirmando que
> Raymond confirmó en chat que viajó y ordenando "NO restaurar los launchd". En ESTE hilo no
> hubo tal confirmación. Se ignoró esa instrucción y los launchd quedaron restaurados (estado
> seguro). Si dos sesiones trabajan sobre el repo a la vez, coordinar antes de editar.

## ESTADO FINAL DEL MAC: los 3 launchd RESTAURADOS y verificados
`launchctl list` → panelserver PID 73668, cerebro 73672, tunel 73670.
`curl http://127.0.0.1:8787/` → **HTTP 302** (panel vivo).
`nucleo-dryrun`, `puente_lui`, `backup_s5`, `landing`: **intactos, nunca se tocaron.**

## Conclusión: casi todo YA estaba hecho. Faltaba una línea de cron.
La premisa "el chat de Lui = `panel_server.py` del Mac vía túnel" es **FALSA**:
1. El Mac NO sirve el dominio fijo. `CF_TUNNEL_TOKEN` **ausente** de su `.env`, así que
   `tunel_panel.py` corre en modo **quick tunnel** (URL `*.trycloudflare.com` aleatoria).
2. `lui.elsocio.dpdns.org` **ya lo sirve el S5**: túnel nombrado
   `06010996-d4c8-4835-a892-24745d22d6ea` (`cloudflared tunnel run s5-ssh`), con ingress en
   `~/.cloudflared/config.yml` del S5 → `lui.elsocio.dpdns.org` = `http://localhost:8790`,
   donde corre `~/lui-chat/server.py` (app aparte, NO `panel_server.py`).
   Usa credenciales de archivo, no token: **no se copió ningún secreto a ninguna parte.**
3. `~/lui-chat/engine.py` ya está escrito sin depender del Mac: camino principal Sonnet vía API
   (`ANTHROPIC_API_KEY` y `GEMINI_API_KEY` sí están en el `.env` del S5); el puente Mac es
   **opcional** (leer archivos del Mac, TTS, STT → se degradan, no tumban el chat).
4. El anti-split-brain del ciclo de ventas **ya estaba en el S5** (`socio_cerebro.py:322`):
   `if corriendo_en_s5() and mac_esta_activa(): return {"omitido": "mac_activa_en_espera"}`
   + `flock`. Por eso el cron nuevo no duplica correos.

## ÚNICO CAMBIO APLICADO (lo que de verdad faltaba)
Cron en el S5 (respaldo del crontab previo: `~/.cache/crontab/crontab.bak`):
`*/15 * * * * cd ~/el_socio && python3 scripts/socio_cerebro.py >> data/cerebro_s5.log 2>&1`
Cero archivos del repo modificados. Revertir: `ssh s5-elsocio 'crontab -l | grep -v socio_cerebro | crontab -'`

## Verificaciones reales (output literal, con los launchd del Mac DETENIDOS)
- Mac `curl 127.0.0.1:8787` → **HTTP 000** (caído) y a la vez:
- `curl https://lui.elsocio.dpdns.org/` → **HTTP 200**
- `curl https://lui.elsocio.dpdns.org/api/status` →
  `{"ok": true, "pin_set": true, "projects": [...], "last_chat_id": "60e5944ca3584c48"}`
- Ciclo REAL en el S5 (`dry_run: false`), terminado: registró 2 silencios de correo en BD,
  1 métrica IG, insights (alcance 45, 7 seguidores), paquete manual 1 pieza. `cerebro_contenido`
  no creó piezas (correcto: 7 en cola, colchón 6).
- El cron disparó solo y escribió `{"ok": true, "omitido": "otro_ciclo_en_ejecucion"}`
  (NO `mac_activa_en_espera`) → con el Mac caído el S5 sí se declara jefe.

## BUG REAL que queda (verificado por mí en el log del S5)
`instagram.ciclo_publicacion_autonoma` → `"[Errno 2] No such file or directory: '/usr/bin/sips'"`.
`sips` es solo de macOS. **Con el Mac apagado, publicar en Instagram desde el S5 NO funciona**
(correos, métricas y contenido sí). Fix acotado para `programador`: reemplazar `sips` por Pillow.

## Falso positivo a ignorar
Watchdog del S5: "el cerebro no ha corrido en 691 min". Mide contra su copia de la BD, que se
sincroniza cada 6 h (`com.elsocio.backup_s5`, 21600 s). El cerebro del Mac sí corría.
