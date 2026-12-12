# ESTADO — El Socio

> Solo el estado VIVO. El historial completo (todo lo aprobado y descartado hasta
> 2026-12) está en `docs/archivo/ESTADO_HISTORICO_2026-12.md`. Este archivo se
> SOBRESCRIBE, no se acumula: si pasa de 4 KB, lo que sobra se va al archivo.

## Base aprobada (lo que funciona hoy)
- **Oficina 24/7 en dos patas.** Mac manda; el Galaxy S5 (Termux) toma el relevo si la
  Mac se apaga. Quién manda lo decide `presencia_mac.py`; la base se sincroniza en los
  bordes del latido con `sync_s5.py`. La BD es SQLite en modo WAL y se restaura SIEMPRE
  con `backup()` + `quick_check`, nunca con `mv`/`replace`.
- **Relevo Mac↔S5 jala datos en los dos sentidos** (arreglado 2026-12-05). 345 leads.
- **El panel sobrevive al Mac apagado** (2026-12-06). `tunel_panel.py` revisa cada 60 s
  quién manda y republica la URL en el Worker fijo; antes lo hacía una sola vez al
  arrancar y el enlace quedaba muerto. El S5 ya abre su túnel siempre, pero calla
  mientras vea la Mac viva. **El motor SÍ está parado: saldo API en cero (06-dic).**
- **Router de agentes.** `socio_router.py` decide por reglas y sin gastar tokens quién
  hace cada tarea: shell, Hydrogen (leer), Carbon (código simple), Neon en modo plan
  (código avanzado: propone, Lui aplica) y **Lui obligatorio para venta, precios,
  nichos y reels**. Corre solo en cada mensaje vía hook `UserPromptSubmit`.
- **Cascada de 4 niveles (2026-12-05).** Al router se le sumaron los subagentes locales:
  grep/find (0 tokens) → Antigravity → subagente (`lector` Haiku para leer, `programador`
  Sonnet para código acotado) → Lui/Opus solo para pensar, repartir y revisar. Si Antigravity
  no tiene cupo, el plan B es el subagente, nunca Opus. Ya no hace falta escribir `/orquesta`.
  Los agentes del proyecto viven en `.claude/agents/` con las reglas de la casa escritas.
- **Barra de uso arriba de la ventana** (`scripts/statusline.py`): semana, 5 h y Antigravity
  en verde/amarillo/rojo, leída del caché del panel. Ritmo ideal: 10,7M tokens/día de 74,7M
  semanales. El hook también la imprime en cada mensaje.
- **Mercados activos: ES y USA** (Colombia pausada). Búsqueda regionalizada de verdad.
- **Panel** en 8787 con PIN, cookie de sesión, bloqueo por intentos, anti-spoofing de
  IP y CSRF en los POST mutadores. Se abre en el S5 con `proyectar_s5.py`.
- **Observabilidad.** `log_socio.py`: JSONL con rotación (2 MB x 3) en
  `data/el_socio_eventos.log`. `doctor.py` revisa la máquina en un comando.

- **La adopción de base ya no borra el trabajo de la Mac** (2026-12-05). La
  telemetría del S5 (`salud_s5_json`) salió de la comparación de "quién es más
  reciente" y se trae aparte con `sync_s5.traer_salud_s5()`.
- **Motor de Reels activo: `motor-reels-v2`** (rama). Rig 3D Mixamo, Enceladus v3 y
  render en EEVEE siguen siendo el camino en producción (2026-12-12).
- **`opt-costos-ig-v1` mergeado en `motor-reels-v2` (12-dic).** `llm_router.py` a 4
  niveles (Python puro / Ollama HP+OpenRouter / Haiku / Sonnet) + semáforo VRAM
  (`vram_lock.py`, nunca Ollama junto al render) + cascada $0 (`claude -p`/`agy -p`/
  Qwen HP antes del `tool_use` pagado) en `content_brain.crear_pieza_del_dia` y
  `casos_scout.redactar`. `agent_log.nivel_router` nuevo. Detalle en
  `GUIA_MAESTRA_EL_SOCIO.md`. Conflicto real único: 2 imports en `hp_worker.py`
  (`PROJECT_ROOT` + `vram_lock`), resueltos conservando ambos. 111/111 tests OK
  tras el merge. `planear_y_crear_lote_diario()` queda fuera, sin cascada $0 todavía.
- **Lui → MCP Puente (12-dic).** `scripts/mcp_puente_client.py` (solo stdlib, timeout
  4s, nunca lanza excepción) reporta un relevo al final de cada ciclo de
  `autopilot_dispatcher.py` vía `guardar_relevo`. Confirmado en `/api/dashboard/stats`
  bajo el cliente `Lui`. Si el puente está apagado, el ciclo sigue normal.

## En prueba
- **Cupo de Antigravity al 3,2% semanal** (reinicia 2026-12-08). Los modelos Claude
  dentro de Antigravity están en 0%. Delegar esta semana es casi imposible: el router
  se niega por debajo del 3%.
- **CI en GitHub Actions** (`.github/workflows/ci.yml`): recién creado, sin correr aún
  en remoto. Valida tests + secretos + lint de `redes/video-logo`.
- **Ollama en la HP validado en vivo (12-dic).** 0.40.21 como tarea programada,
  firewall abierto, qwen2.5:3b (cabe en GTX 1650 4GB), responde desde la Mac por
  Tailscale. Falta validar el semáforo VRAM con un render real corriendo a la vez.

## Descartado
- `mv`/`os.replace` para restaurar la BD — con WAL deja `-wal` huérfanos: corrupción.
- Binario CLI `sqlite3` en operaciones de sync — Termux no lo trae; todo va por Python.
- Creerle a `CF-Connecting-IP`/`X-Forwarded-For` siempre — se falsean y anulan el
  bloqueo por intentos. Solo se les cree si la conexión entra por loopback.
- `except Exception: pass` en el cerebro y en salud — borraba la causa de los fallos.
- Meter `salud_s5_json` en la comparación de frescura del sync — el S5 la escribe cada
  15 min para siempre, así que siempre se veía "más nuevo" y la Mac adoptaba su base
  entera encima de su propio trabajo. Medido: una fila de `agente_uso` escrita a las
  10:39 desapareció a las 11:00.
- **`motor-reels-cinema-v1`** (rama y worktree borrados, 2026-12-12) — el fallback
  Ken Burns daba mala calidad visual; `motor-reels-v2` sigue siendo el motor activo.

## Pendiente antes del viaje
1. Llevar estos cambios al S5 (`git pull` allá, ver `docs/pre_viaje_s5.md`).
2. Correr `python3 scripts/doctor.py --con-s5` con el S5 en la red de casa.
3. Renovar el token de Instagram si quedan menos de ~15 días.
