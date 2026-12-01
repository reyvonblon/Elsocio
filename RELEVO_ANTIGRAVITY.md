# Relevo para Antigravity — El Socio, 2026-12-01

> Raymond sigue el trabajo aquí porque se le acabaron los créditos en la otra sesión.
> **Mismo Mac, misma carpeta, mismo repositorio.** Tienes acceso total al proyecto.

## Antes de tocar nada: esto no es un entorno de pruebas

Este repo corre un motor **vivo** en launchd, cada 15 minutos:

- **Gasta dinero real** de la API de Anthropic. Tope: **0,75 USD/día** (`SALES_AGENT_MAX_DAILY_USD`
  en `.env`), repartido en contenido 0,35 y ventas 0,40. Hoy ya se gastaron **2,17 USD** depurando,
  así que el motor está frenado por tope hasta medianoche: es normal, no lo "arregles".
- **Manda correos reales** a empresas reales por SMTP.
- **Publica solo en Instagram** (`@elsociotuia`) por la API oficial de Meta.

**Reglas de oro:**
1. `python3 scripts/revisar_secretos.py` antes de commitear nada. El repo es **público**.
2. Nunca `git add .env` ni `data/`. Nunca imprimas el contenido de `settings` (tiene la clave de
   Anthropic y el token de IG en claro).
3. Un reel tarda **13-20 min en renderizar** en este Mac. **Nunca renderices a ciegas**: saca la
   hoja de contacto primero —`npx remotion still ContactoSocio hoja.png --props='{"clave":"demo"}'`,
   25 segundos.
4. Lee `CLAUDE.md` y `ESTADO.md` antes de operar. `ESTADO.md` es la memoria del proyecto y se
   sobrescribe, no se acumula.
5. Raymond no programa. Ejecuta tú los cambios o dale pasos exactos.
6. **Está prohibido ser lambón.** Si algo no va a funcionar, frénalo y di por qué, crudo.

## La tarea: el alcance de los reels

Raymond la planteó como *"hay que superar la barrera de las 200 vistas"*. **Esa premisa es
incorrecta y hay que decírselo** — ya se le dijo, pero conviene que lo tengas presente al trabajar.

El 2026-12-01 se descubrió que **`scripts/insights_collector.py` no lo llamaba nadie**: ni el
cerebro ni launchd. Había corrido **una sola vez a mano** el 29-nov, así que solo 4 reels de 12
estaban medidos — y las decisiones del motor de aprendizaje estaban montadas sobre esos cuatro.
Ya quedó conectado al latido (`socio_cerebro.py`) y se corrieron las capturas que faltaban.

Con la serie completa, el cuadro real es **otro**:

| Pieza | Publicado | Alcance | Vistas | Guardados | Compartidos | Duración | Retención |
|---|---|---|---|---|---|---|---|
| 5 | 26-nov | 121 | 161 | 2 | 3 | 30,5 s | 44,9 % |
| 7 | 26-nov | 143 | 183 | 2 | 4 | 27,7 s | 30,6 % |
| 15 | 27-nov | 117 | 140 | 0 | 0 | 23,5 s | 26,7 % |
| 16 | 28-nov | 135 | **191** | 2 | 4 | 16,0 s | **53,4 %** |
| 23 | 29-nov | 107 | 122 | 0 | 0 | 38,6 s | 17,5 % |
| 24 | 29-nov | **16** | **21** | 0 | 0 | 19,8 s | 26,5 % |
| 25 | 30-nov | **34** | **43** | 0 | 0 | 30,3 s | 17,5 % |
| 27 | 30-nov | 126 | 147 | 2 | 0 | 34,6 s | 35,7 % |
| 28 | 30-nov | **32** | **36** | 0 | 0 | 21,1 s | 27,9 % |

**No hay un techo en 200. Hay un derrumbe a partir del 29-nov**, con una varianza brutal: el mismo
día, 16 vistas y 122; el 30-nov, 36 y 147. Del 26 al 28 el alcance era estable en 117-143; después
hay piezas que no llegan a la quinta parte de eso.

**Esa es la pregunta real: por qué el alcance se derrumbó y por qué varía 8× entre piezas del mismo
día.** Hipótesis para descartar (no están comprobadas, no las des por buenas):

- **Volumen.** Se subió a ~5 piezas/día en una cuenta de **7 seguidores**. ¿Limitación de Meta?
- **El token murió el 29-nov** (errores 190/460 desde las 16:14, ver `ESTADO.md`). ¿Coincidencia o
  causa? La fecha encaja sospechosamente bien.
- **La duración.** Las dos de peor retención (17,5 %) duran 38,6 s y 30,3 s. El único patrón medido
  hasta ahora es que **el reel corto retiene mucho más** (16 s → 53 %, 23,5 s → 27 %), y por eso ya
  se bajó el presupuesto de palabras a 14-20 s (§19 de `contexto/guia-estilo-video.md`).
- **Guardados y compartidos en cero** en todas las piezas derrumbadas, y en 2-4 en las sanas. ¿Es
  consecuencia del poco alcance o la causa?

**Lo primero que hay que hacer es conseguir más datos, no más teorías.** Con 9 piezas medidas y
7 seguidores, casi cualquier hipótesis es indistinguible de ruido. La ventana de 7 días (`7d`) se
captura sola ahora: en unos días habrá serie doble.

### Restricciones que NO se pueden saltar

- **Nunca se pide interacción.** Ni "comenta", ni "dale like", ni "link en bio". Es decisión de
  marca y la guarda está en código: rechaza la pieza entera. Si crees que eso cuesta alcance,
  dilo con datos, pero no lo quites por tu cuenta.
- **No se dicen cifras ni precios** en ninguna pieza. Hay guarda en código.
- **No archivar un reel antes de 7 días**: archivarlo lo borra de la API y se pierden sus métricas
  para siempre (ya pasó con las piezas 1 y 2).
- **Sin permiso escrito, el nombre de un cliente no sale** ni dicho ni quemado en pantalla.

## Mapa rápido

| Qué | Dónde |
|---|---|
| Orquestador (launchd, c/15 min) | `scripts/socio_cerebro.py` |
| Agente de ventas (correo frío) | `scripts/sales_agent.py` + `scripts/autopilot_dispatcher.py` |
| Cerebro de contenido (escribe piezas) | `scripts/content_brain.py` |
| Publicación en IG + horarios | `scripts/ig_publisher.py` |
| **Métricas de alcance** | `scripts/insights_collector.py` → tabla `content_metrics` |
| Aprendizaje plan ↔ métricas | `scripts/reel_aprendizaje.py` (apagado a propósito: falta muestra) |
| Motor de video (Remotion) | `redes/video-logo/src/ReelSocio.tsx` |
| Guion de cada reel | `redes/video-logo/src/socio/guiones.json` |
| Plan de 6 ejes | `scripts/reel_plan.py` + `reels_log.md` |
| Todo el estado | `data/el_socio.db` (SQLite, nunca a Git) |
| Auditoría de secretos | `scripts/revisar_secretos.py` |

**Horarios de publicación:** reels a la **1 pm, 6 pm y 8 pm** (ventana de 2 h). En los 75 min
previos a cada franja no sale ninguna pieza menor, para que no le coma el alcance al reel.

## Comandos

```bash
python3 scripts/revisar_secretos.py                 # antes de commitear
for t in scripts/test_*.py; do python3 "$t"; done   # la batería entera (~400 pruebas)
python3 scripts/socio_cerebro.py --dry-run          # diagnóstico sin gastar ni publicar
python3 scripts/insights_collector.py               # capturar métricas de IG ahora
python3 scripts/socio_cerebro.py --sin-contenido    # solo ventas
```

**Ojo con `--dry-run --con-api`:** llama a la API de verdad y cuesta de verdad. Hasta hoy no
registraba el gasto y se fueron 0,73 USD invisibles; ya quedó arreglado, pero sigue costando.

## Qué se hizo hoy (no lo deshagas sin leer el porqué)

Nueve commits, todos con el motivo escrito en el mensaje. En orden:

1. `fcd0812` — el motor le escribió **"Hola Juan" a `juanita.villa@`** y ella contestó que no. El
   código recortaba el diminutivo y cambiaba de persona (y de género).
2. `fcd0812` — el panel solo mostraba `interesado_cita`, así que un "no, gracias" bien clasificado
   **no aparecía en ninguna pantalla**. Hay tarjeta "Respuestas".
3. `1f0f9ca` — el lote diario pedía 6 piezas con storyboard en UNA llamada, se cortaba en
   `max_tokens` y costaba 0,22 USD sin entregar nada. Ahora va por tandas.
4. `f690548` — cada lead pagaba una llamada de cierre inútil: **0,0264 → 0,0137 USD por lead**.
5. `fb19d11` — se escribían **15 correos al día y solo se podían enviar 7**: la cola crecía 8/día
   para siempre y el ahorro que se buscaba el 30-nov nunca ocurrió.
6. `3d853e6` — el system prompt eran **28.000 tokens** y su caché costaba 0,127 USD **cada día**.
   Podado a ~9.900. La guía sigue intacta en disco: se eligió qué secciones viajan.
7. `eb5ca07` — **la pausa orgánica pisaba las franjas de reel**: una historia de las 12:40
   desplazaba el reel de la 1 pm a las 13:55.
8. `698c61f` — auditor de secretos + guarda para que el panel no pueda filtrar una clave.
9. **(este relevo)** — `insights_collector` conectado al latido.

## Cómo quiere Raymond que le hables

Español, directo, sin relleno ni explicación técnica que no pidió. Si algo falla, díselo con el
error delante. Si una idea suya no va a funcionar, frénala antes de ejecutarla.
