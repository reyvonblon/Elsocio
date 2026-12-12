# Guía maestra — El Socio

> Referencia técnica permanente para retomar el proyecto en cualquier sesión nueva.
> Se sobrescribe cuando algo cambia de fondo; no es historial.

## 1. Qué es

"El Socio" (`@elsociotuia`) es un sistema autónomo de ventas y contenido. El agente
interno se llama **Lui** — nunca se menciona a clientes ni en copy público. Raymond
no programa: Lui ejecuta y prueba el código.

## 2. Hardware

- **Mac Intel 2012 (macOS Monterey 12.7)** — control, lógica y daemons `launchctl`
  (`com.elsocio.panelserver`, `com.elsocio.puente_lui`, `com.elsocio.tunel`,
  `com.elsocio.backup_s5`, `com.elsocio.landing`, `com.elsocio.cerebro`). Prohibido
  Docker o dependencias Apple Silicon.
- **HP Worker (Windows, GTX 1650 4 GB) + Blender 4.5 LTS EEVEE Next** —
  `scripts/hp_worker.py` SSHea desde el Mac, sube el script `.bpy`, renderiza headless
  y trae los archivos de vuelta. Todo aislado en `D:\ElSocioWorker`, cero escrituras
  en `C:`. También corre **Ollama** (`qwen2.5:3b`) para el Nivel 1 del router.
- **Samsung Galaxy S5 (Termux + SQLite WAL + `sync_s5.py`)** — relevo 24/7 si la Mac
  se apaga. Base en modo WAL, sincronizada en los bordes del latido.

## 3. Motor de contenido 3D (`motor-reels-v2`)

Estética Cómic Noir / Art-Deco, vertical 1080×1920 @ 24 fps. Voz `Enceladus` v3
(Gemini TTS) con fallback `es-CO-SalomeNeural`. Rig 3D Mixamo con 28 animaciones en
`catalogo_animaciones.json`. Rotación obligatoria de 4 formatos sin repetir 2 seguidos.
Ver `motor-reels-v2` para el detalle completo — esta guía vive en `main` y no lo toca.

## 4. Router multimodelo (`scripts/llm_router.py`)

Centraliza TODAS las llamadas a LLM (ventas + contenido) en niveles configurables por
`.env`. Ya existía una base de 3 niveles (barato/estándar/opus); en `opt-costos-ig-v1`
se completó a 4, con el Nivel 0 explícito y un nivel Haiku dedicado:

| Nivel | Qué es | Cuándo se usa | Costo |
|---|---|---|---|
| **0 — Python puro** | Diagnóstico, gasto/saldo, estado de `content_queue`, salud Mac↔S5 | `database.agent_cost_today_usd()`, `doctor.py`, chequeos de cola | $0, nunca llama a un LLM |
| **1 — `NIVEL_BARATO`** | Ollama en la HP (`LOCAL_GPU_BASE_URL`) → OpenRouter gratis → Haiku si ambos fallan | Tareas mecánicas en `TAREAS_BARATAS_PERMITIDAS` (clasificar IMAP, resumir, metadatos/hashtags) | $0 normalmente |
| **2 — `NIVEL_HAIKU`** | `claude-haiku-4-5` directo (3× más barato que Sonnet) | Diagnóstico/operación explícitos (`TAREAS_HAIKU_PERMITIDAS`: `diagnostico_puente`, `chat_operacion`, `followup_rutina`, `calificacion_intermedia`) | Bajo |
| **3 — `NIVEL_ESTANDAR`** | `claude-sonnet-5` con Prompt Caching | Piso mínimo obligatorio: bucle Tool Use, correos, `revisar_borrador`, guiones/ganchos de Reels (`TAREAS_PISO_ESTANDAR`) | Alto ROI |
| *(aparte)* `NIVEL_OPUS` | `claude-opus-5`, bloqueado salvo motivo autorizado | Cliente de alto valor / estrategia compleja / brief Claude Code | Reservado, con topes de gasto y de llamadas/día |

**Semáforo de VRAM (GTX 1650, 4 GB).** `scripts/vram_lock.py` es un candado de
archivo en `data/hp_render.lock`. `hp_worker.render_3d_remoto()` lo mantiene activo
durante TODO el render (SSH bloqueante desde el Mac); mientras está activo,
`llm_router` **nunca** intenta Ollama — cae directo a OpenRouter o Haiku. El candado
expira solo a los 40 min si algo lo deja pegado (nunca puede bloquear el router para
siempre), y nunca toca ni puede tumbar el render — solo decide si el Mac llama a
Ollama o no.

**Escalamiento automático.** Si `NIVEL_BARATO` devuelve vacío, JSON inválido o
`confianza="baja"`, el router reintenta automáticamente en `NIVEL_ESTANDAR` y deja
rastro en `agent_log` (`escalamiento_a_estandar`).

## 5. Observabilidad del gasto

- **`agent_log`** (en `database.py`) es la tabla real de costos: una fila por cada
  llamada a LLM de ventas o contenido, con `modelo`, `tokens_entrada/salida`,
  `tokens_cache_creacion/lectura`, `costo_usd` y ahora **`nivel_router`** (columna
  nueva, migrada con `ALTER TABLE`). Los call-sites en `content_brain.py` y
  `sales_agent.py` ya propagan `nivel_router` desde `resp["_router"]["nivel"]` al
  loguear — sin duplicar filas: el router mismo NO loguea, solo anota metadata en
  `resp["_router"]` para que el caller la reenvíe.
- **`database.agent_cost_today_breakdown()`** — nuevo: desglose del gasto de hoy por
  `modelo` + `nivel_router`, expuesto en `panel_mensajes.py` (`gasto_desglose`).
- **`agente_uso`** (tabla aparte) registra el uso de Claude Code CLI / Antigravity vía
  `socio_router.py`, no las llamadas del `llm_router`. No confundir las dos tablas.

## 6. Presupuestos (`.env`)

Ya estaban separados antes de esta rama — no se tocaron los nombres para no arrastrar
un rename riesgoso por todo `sales_agent.py`/`content_brain.py`:

- `SALES_AGENT_MAX_DAILY_USD=0.95` — tope de ventas.
- `CONTENT_MAX_DAILY_USD=0.35` — tope de contenido/Reels.
- El `0.22` que aparece en `content_brain.py:416` es solo el **valor por defecto de
  emergencia** si `.env` no define `CONTENT_MAX_DAILY_USD` — no es un hardcode que
  ignore el `.env`; hoy manda el `0.35` configurado.

## 7. Qué quedó fuera de `opt-costos-ig-v1` (y por qué)

- **No se renombraron** `SALES_AGENT_MAX_DAILY_USD`/`CONTENT_MAX_DAILY_USD` a
  `VENTAS_MAX_DAILY_USD`/`CONTENT_MAX_DAILY_USD` porque ya cumplen la misma función
  (dos bolsas independientes) y el rename tocaría media docena de archivos sin
  cambiar el comportamiento — puro riesgo.
- **No hay conector Gemini Flash gratuito de texto** todavía como fallback de Nivel 1
  antes de Haiku — hoy la cascada es Ollama → OpenRouter → Haiku. Agregar Gemini
  Flash es un conector nuevo (API key, cuota, tarifa) que no existía en el repo;
  queda para una rama aparte cuando haya la clave.
- **El candado de VRAM vive en el Mac, no en la HP.** La HP es Windows y el único
  punto de control real es el SSH bloqueante que ya hace `hp_worker.py` desde el Mac
  — así que el candado del Mac es más simple y más confiable que intentar replicar un
  lock file dentro de `D:\ElSocioWorker` y leerlo por SSH en cada llamada a Ollama.
