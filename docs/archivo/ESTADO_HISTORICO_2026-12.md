# ESTADO
## Base aprobada
- **El relevo Mac↔S5 nunca jalaba datos del S5 de vuelta: arreglado y probado en vivo
  (2026-12-05).** Síntoma: la batería del Galaxy S5 en el panel llevaba 16 h sin refrescar.
  Causa raíz: Termux no trae el binario `sqlite3` (solo la librería), así que
  `sync_s5.adoptar_lo_mas_reciente()` corría `sqlite3 ...` por SSH y fallaba en silencio
  ("sin datos") — la Mac JAMÁS llegó a adoptar la base del S5 tras un apagón, solo
  sobrevivía porque el `empujar_a_s5()` de la Mac siempre sobrescribe al S5 al final de
  cada latido. Arreglado en `sync_s5.py`: las operaciones remotas corren por `python3 -c`
  (en base64, sin pelear comillas) en vez del CLI que no existe. Segunda causa: la
  comparación de "quién tiene más reciente" solo miraba `agent_log`/`outbox`/`leads`/
  `content_queue` — un S5 que solo reporta batería (sin lead/correo nuevo) nunca se veía
  "más nuevo", así que ahora `settings.salud_s5_json` entra también a esa comparación.
  Probado en vivo: jaló la base real del S5 a la Mac sin perder nada (338 leads, 179
  outbox intactos) y la batería quedó al segundo. Efecto colateral bueno: esto también
  tapa el riesgo de perder leads/correos que el S5 hiciera solo durante un apagón largo
  de la Mac, que antes de hoy nunca se habían adoptado de verdad.
- **Panel de cupo en anillos + router automático (2026-12-05, con datos reales).** Los anillos
  muestran lo que QUEDA (tanque lleno = cupo intacto), no lo gastado. Cuatro medidores: Claude 5 h,
  Claude semanal, Antigravity semanal y saldo de API. **Antigravity ya no se adivina**: sale de
  `agy usage --json` (fracción exacta + hora de reinicio) — la versión anterior decía "99% libre"
  cuando la pantalla decía 6%, y con eso aconsejaba delegarle todo. El cupo de Claude nadie lo
  publica en el Mac: se mide de los transcripts y se calibra con el % de la app
  (`scripts/calibrar_cupo.py --claude-5h N --claude-semana N`). Medido hoy: Claude 47% libre de la
  ventana de 5 h, 71% de la semana; **Antigravity 4,6% semanal (reinicia en 3d 8h) y los modelos
  Claude dentro de Antigravity en 0%** — o sea, delegar NO es gratis esta semana. El router corre
  solo en cada mensaje (hook `UserPromptSubmit` → `scripts/hook_router.py`) y se niega a delegar
  por debajo del 3%. El panel se abre en el S5 con `python3 scripts/proyectar_s5.py`.
- **Antigravity enchufado como segundo agente (2026-12-05, probado de punta a punta).** CLI `agy`
  1.5.24 en `~/.local/bin` (macOS 12 Intel, usa la sesión de Antigravity ya logueada, sin API key).
  `scripts/socio_router.py` decide por reglas —cero tokens— a quién va cada tarea: shell (buscar,
  contar), Hydrogen (leer/resumir), Carbon (código simple), Neon en modo plan (código avanzado:
  propone, Lui aplica) y **Lui obligatorio para venta, precios, nichos y reels** (dependen de
  humanizer + psicología + editor). Ningún agente externo escribe el repo solo. Cada llamada queda
  en la tabla `agente_uso`. Panel nuevo en `/uso.html` + `/api/uso` (`scripts/uso_agentes.py`):
  separa los tres bolsillos y marca cuál cuesta plata de verdad. Medido hoy, 7 días: Claude Code
  19,9M tok (suscripción, equiv. USD 766), API propia 1,37M tok = **USD 5,27 reales**, Antigravity
  26,9k. Prueba real: Hydrogen resumió `reel_plan.py` en 9,5 s y encontró un riesgo de verdad
  (las restricciones del plan pueden sobre-restringirse y quedarse sin combinación válida).
- **España y EE. UU. ya se buscan de verdad (2026-12-05, probado contra la web real).** El cambio
  de mercados (`mercados_activos() = ES, USA`, Colombia pausada) estaba hecho en la selección, los
  nichos y las 112 consultas, pero **la capa de búsqueda seguía siendo BINARIA: USA o Colombia.**
  Las 53 consultas de España salían con región `co-es` en DuckDuckGo, por `co.search.yahoo.com` y
  con " Colombia" pegado detrás en Bing — devolvían negocios colombianos, que el filtro de mercados
  tiraba. Medido en `leads`: **0 prospectos de España, nunca uno.** Arreglado con `_REGION_BUSQUEDA`
  (`es-es` / `es.search.yahoo.com` / sufijo "España", y Colombia intacta por si se reactiva) y el
  país no se pega dos veces si la consulta ya lo nombra. **Resultado real: 0 → 7 leads de España,
  USA 8 → 15, cola en frío 3 → 17 alternando ES/USA.** Tres fugas más que destapó la prueba en
  seco, las tres cerradas: (1) el parámetro `query` de `detectar_mercado` era **código muerto**
  —ningún llamador lo pasaba— así que un negocio español en un `.com` que no nombra su ciudad caía
  al defecto `CO` (pausado) después de pagar búsqueda, descarga y verificación del correo; ahora
  `scrape_site_contact` lo pasa. (2) Había una **segunda** regla de mercado en el descubrimiento que
  reescribía a ES/USA solo por la consulta y **pisaba la evidencia de la propia web**:
  `distribuidora2d.com`, cuya portada dice "Envíos a todo Colombia", salió etiquetada `ES` porque
  la encontró una consulta de España — eso es peor que perderla, la mete en la cola como española.
  Borrada: el mercado se decide en un solo sitio y la señal del país manda sobre la consulta.
  (3) El filtro de mercados activos vivía **solo** dentro de `discover_new_prospects`, así que OSM,
  el rescate de descartados y Amazon seguían guardando de un mercado pausado (entraron dos leads
  colombianos el 4-dic, ya borrados); ahora el portero está en `guardar_prospectos`, por donde
  pasan las cuatro fuentes, y el despachador dejó de llevar su propia copia del guardado sin
  filtro. 157 pruebas de ventas en verde, suite completa en verde.
- **El cerebro de contenido dejó de quemar medio presupuesto en lo que se tira (2026-12-04, medido
  contra `agent_log`, sin gastar una llamada nueva).** Antes: 0,32-0,41 USD/día para 2-4 piezas de
  una cuota de 5 (**0,10-0,18 USD por pieza**). Tres fugas medidas, tres arreglos, **ninguna guarda
  debilitada** (las de 2 bloques y §19 siguen igual): (1) **20.092 chars (~5.500 tokens) idénticos
  viajaban SIN caché en cada llamada** —nichos 16.886 + aprendizaje de mercado + señales— a 2,00
  USD/MTok: 0,0099 por llamada, 0,069 el 4-dic (17 % del día). Ahora van en el tramo `system`
  cacheado con UN solo punto de corte (`construir_contexto_estable` + `_bloques_system`): el
  mensaje de cada tanda bajó de 24.395 a 4.301 chars y el neto es **−0,026 a −0,056 USD por
  corrida** según las llamadas. (2) **El modelo escribía a ciegas entre tandas**: las piezas
  aceptadas se encolan al FINAL de la corrida, así que la tanda 2 pedía su guion sin saber qué
  gancho, escena o nicho había quemado la tanda 1 — **4 de las 6 llamadas del 4-dic murieron por
  repetición (0,145 USD) y el segundo reel del día no se escribió nunca**. Ahora el estado vivo de
  la corrida viaja en cada prompt y el reintento dice el rechazo exacto, las escenas libres y los
  ganchos recién quemados (`_recordatorio_de_estado`); y cuando se agotan las 4 escenas se le DICE
  que la guarda ya permite repetir (si no, gastaba la llamada creyéndolas todas prohibidas).
  (3) **Una tanda cortada en `max_tokens` se perdía entera**: 8 cortes desde el 25-nov, **0,89
  USD, 0 piezas**, y el camino sin bloque `tool_use` ni se registraba (invisible en el panel).
  Ahora el corte se anota siempre y lo que no cupo vuelve a la cola **partido en dos** —una tanda
  más chica sí cabe—, con dos topes para que el rescate no cueste más que la pérdida: una tanda de
  UNA pieza no se reparte (volver a pedir lo mismo es una moneda al aire a 0,06 USD el tiro) y lo
  que nació de un rescate no se vuelve a partir. Más una **segunda ronda, una sola vez**, por lo
  que faltó — y solo si la corrida logró al menos una pieza: si no salió NI UNA, el problema no es
  la ceguera y pagar otra ronda es gasto doble. 446 pruebas en verde.
- **SSH remoto al S5 desde cualquier internet (2026-12-04), probado en vivo:** dominio gratis
  `elsocio.dpdns.org` (DigitalPlat) → nameservers a Cloudflare → túnel `cloudflared` (`s5-ssh`)
  en tmux del S5, sobrevive reinicio (`~/.termux/boot/start-oficina.sh`). Desde la Mac: `ssh
  s5-elsocio`. `sshd` del S5 ya exige llave (`PasswordAuthentication no`). Detalle completo en
  `tools/s5/README.md` (no entra a Git). Tailscale quedó descartado por tercera vez: bloqueó por
  SIP debilitado en la Mac y por deuda de iCloud en el iPhone — este túnel no depende de ninguno.
  Correo de alerta (`RAYMOND_EMAIL` + `send_smtp_email`) agregado como respaldo de `NTFY_TOPIC`
  (que nunca estaba configurado) en `notificar.py` — probado, llega de verdad.
- **Respaldo 24/7 en el Galaxy S5 (2026-12-04), probado en vivo:** `presencia_mac.py` decide quién
  manda (Mac si está prendida y visible en `192.168.1.44:8787`; si no, el S5 solo). `sync_s5.py`
  sincroniza `el_socio.db` en los dos bordes del relevo (Mac empuja copia fresca al S5 al terminar
  cada latido; al volver, la Mac adopta la base del S5 si él avanzó más) usando la llave fija en
  `tools/s5/` (gitignored) — ya NO depende de la carpeta scratch de Antigravity. El S5 renderiza con
  `render_ligero_s5.py` (Pillow+FFmpeg, sin Chrome/Node) cuando le toca generar. El túnel público
  (`tunel_panel.py`) también respeta el mismo guard: solo uno de los dos empuja al Worker fijo, así
  no salta entre paneles. Batería/temp/disco del S5 viajan en `settings.salud_s5_json` y se ven en
  `panel/monitor.html`. **Encontrado y corregido el mismo día:** el S5 ya llevaba corriendo el
  pipeline completo en paralelo desde el 1-2 dic (copia de otra sesión Antigravity) con el MISMO
  SMTP/IG_ACCESS_TOKEN que la Mac — mandó correos duplicados reales a leads el 4-dic antes de
  detectarlo; reconciliado a mano (314 leads / 174 outbox, iguales en ambos lados). **Pendiente:**
  2-3 días de prueba con la Mac apagada antes del viaje (ver abajo) y limpiar el GitHub Pages del
  sitio público del IG (no toca ninguna de las dos máquinas, no tiene este riesgo).
- Orquestador `socio_cerebro.py` (launchd c/15 min): IMAP+landing → `prospect_hunter` → `sales_agent` → SMTP → `content_brain` → `ig_publisher` → panel `8787`. Todo en `data/el_socio.db`. Pruebas en verde (`python3 scripts/test_X.py`). El media de IG se sirve desde GitHub Pages con un commit construido sobre `origin/main` (`commit-tree` + `push <sha>:main`): no toca la rama en la que esté el repo.
- **12 nichos**, 281 consultas. Precio y link de pago: solo Raymond. Correo 15/día, c/15-16 min, ventana 8-21. **Token IG: el que manda vive en la BD (`settings.ig_access_token`), NO en `.env`.** Es de usuario del sistema de Meta Business y no vence, porque no cuelga de una sesión de Facebook que se pueda romper. **En `.env` había quedado el token viejo ya muerto** (subcode 460, una sesión de Facebook invalidada) y es una trampa que ya costó una falsa alarma el 04-dic: se probó ESE y se concluyó que Instagram estaba caído, cuando llevaba publicando todo el día. `.env` quedó vacío con el aviso escrito. Para saber cuál se usa de verdad, lo único fiable es `python3 scripts/renovar_token_ig.py --estado`. Panel PWA `panel/monitor.html` con `PANEL_PIN` + enlace fijo `https://elsocio-panel.l--ocio.workers.dev/monitor.html` + push ntfy.
- Voz: `voice_engine.py`, Giuseppe multilingüe, gratis, máster a -14 LUFS con diseño sonoro. **El eje `ritmo` ya se oye** (2026-11-29): `DELTAS_RATE_RITMO` (+9/0/−8) y `FACTOR_PAUSA_RITMO` (×0,72/×1/×1,34) — tasa de palabra Y respiración. **Y ya no decide el largo (2026-11-30, §19):** `ritmo` = DENSIDAD, no duración (`reel_plan.PRESUPUESTO_RITMO`: rapido 60-72 pal · medio 52-64 · pausado 44-56, todos 14-20 s) con una pared de 22 s que **rechaza** la pieza (no la recorta: el último bloque es el cierre hablado). Antes el único tope era `MAX_BLOQUES=8` y el modelo lo saturaba: los 6 primeros guiones salieron con 8 bloques y 59-113 palabras, o sea hasta 38,6 s, justo donde la retención muere. Los guiones ya en `reels_log.md` se saltan la guarda a propósito.
- **Motor de video: `src/ReelSocio.tsx`.** Cada frase trae escrito qué se ve y cómo se mueve (`src/socio/guiones.json`). **Cuatro capas de variación, en ejes distintos del plan** (§17, §18, §18 bis/ter/quater de `guia-estilo-video.md`): (1) el *esqueleto* lo decide el plan de 6 ejes (`reel_plan.py`, cuotas + anti-repetición — **01-dic**: además prohíbe repetir `formato`, `material` o dos hojas claras seguidas `primera`/`errores`/`comparativo`, y exige 2 reels entre el mismo material); (2) la **piel** —material, tipografía, esquina, tarjeta final y **mecanismo de subtítulo**— la decide el **formato** (`socio/piel.tsx` + `socio/subtitulo.tsx`): papel, plancha fotográfica, línea técnica, cartel de imprenta y pantalla, con ocho formas distintas de marcar el énfasis y ninguna es una caja de color; (3) la **maquetación** la decide el eje `visual` (`LUGAR` en `socio/cromo.tsx`): centro, pleno, sangre, apilado, desplazado y apaisado — **zona segura IG estricta (01-dic)**: nada sangra por fuera del lienzo (`left` nunca negativo, `ANCHO_PLANCHA=880`, tarjetas de soporte `836` con margen ≥110 px, `Esquina` en `top>=204` y `sub` en `bottom=430`/`right=176`), `Encaja` mide `scrollWidth` real, `PalabraGigante`/`Sello`/`DatoGrande` detectan mayúsculas reales y fuentes anchas, y `caja.h` descuenta padding+borde+subtítulo para cero choques; (4) el **movimiento** (pulido el 01-dic): curvas de velocidad editoriales en `socio/anim.ts` sin rebotes de caricatura (`IMPACTO`/`SECO` limpias), blur de movimiento CSS solo en los 6–8 frames rápidos de entrada y salida whip-out sincronizada (`filter` omitido al asentar para cero costo en SwiftShader), y subtítulos entrando palabra por palabra con enfoque suave (`blur → nítido`) en `socio/subtitulo.tsx`. Tres latidos por bloque (el objeto llega · el trazo de la marca se dibuja cuando la voz llega a esa palabra · la etiqueta aterriza al 46%), contra la regla §1 de "nada quieto más de 3 s". Los objetos se dibujan de verdad: `socio/trazo.ts` + `socio/croquis.tsx` (el mismo alzado a pulso y medido) y `SiluetaProducto`. **Nunca renderizar a ciegas** (25-30 min): hoja de contacto en 25 s con `npx remotion still ContactoSocio ... --props='{"clave":"demo"}'`, y `instante` (0.06 / 0.5 / 0.78) para revisar la animación.
- **Me llamo Lui** (2026-11-30): es el nombre del orquestador, no de la marca — no sale nunca delante de un cliente. Y tengo **banco de casos reales** (`casos/*.md` + `scripts/casos.py`): **VBLON** (el caso fundacional: le pasaron un número alto por una gorra de su propia marca y de la ficha técnica nació El Socio; empata con el nicho `fichas-tecnicas-ropa` que ya se vende), el libro en Amazon en cuatro idiomas, la app que ordena archivos, las historias del bar y los dos sitios de comida, la serie 808. Lo usan los formatos `caso` y `demo` (**2 de 8**, para no volver el feed un "mira lo que hice"). Tres reglas en código: **un ángulo se usa una vez y no vuelve** (`casos_log.md`), dos reels seguidos no salen del mismo caso, y **sin permiso escrito el nombre del cliente no sale ni dicho ni quemado** (mensajes listos para pedirlo en `casos/_permisos.md`). Los casos **futuros se descubren solos** (`scripts/casos_scout.py`, 1/día desde el latido): exige **prueba de entregable** en disco o una venta cerrada — un README es un proyecto planeado, no un caso — y distingue obra propia de encargo pagado por la tabla `ventas`, no por el README. Un caso nuevo al día como máximo. **`permiso` tapa el NOMBRE; el trabajo confidencial se tapa con la lista `prohibido`** (bloquea aunque haya permiso: así VBLON se puede nombrar y su diseño no sale nunca), y un proyecto entero se deja fuera con un archivo `.sin-casos` en su carpeta.
- **El motor ya sabe dibujar una habitación (2026-11-30, §20).** `socio/habitacion.tsx`: el mismo cuarto vacío y amoblado, perspectiva de un punto con los muebles puestos en coordenadas de PLANTA. Sustituye a `AntesDespues`, que eran cuatro rectángulos de colores — el mismo fallo de §18 bis en la pieza de al lado. Tres lecciones: un volumen translúcido es una caja de cristal (tapa 0,88 · frente ×0,72 · costado ×0,46, que TAPEN), el cuarto se apaga para que los muebles resalten, y menos cosas que se lean. Y con ello **tres fallos de maquetación** que solo se disparan con `visual: objeto` sobre piel sin soporte propio (5 de 8 formatos): la etiqueta se iba del cuadro con el objeto, el objeto pisaba el subtítulo (que no se puede bajar: a 400 px está la botonera de IG) y una palabra gigante se salía por la izquierda. `PIEZA` recibe ahora el ancho que le queda, como el resto de vistas.

## En prueba / Pendiente
- **La medición se recolecta sola (`scripts/medicion.py`, 2026-12-05).** Cuelga del latido
  (`socio_cerebro`, paso 8, después de insights), **solo lee: cero API, cero costo**, y reescribe
  la fila de HOY en cada ciclo, así que es idempotente. Tabla `medicion_diaria`: gasto y piezas de
  contenido, llamadas/bloqueos/cortes, leads nuevos por mercado, cola en frío, correos enviados
  **y destinatarios distintos**, respuestas de personas (los rebotes no cuentan), alcance /
  seguidores / visitas de IG con la **hora de captura** y acumulados de likes, guardados,
  compartidos y comentarios. La lectura: `python3 scripts/medicion.py --lectura`, que compara
  contra la línea base congelada en el propio archivo. Dos trampas ya codificadas: una captura de
  `account_metrics` de madrugada se marca **parcial** y no se promedia con las de la tarde (el
  2-dic a las 10:01 y el 5-dic a las 00:56 daban una caída que no existía), y la cola en frío de un
  día pasado se deja en NULL en vez de escribir la de hoy. Con prueba de que **el latido la llama**
  —el colector de insights no lo llamaba nadie y por eso había 4 reels medidos de 12—.
- **El tope diario de correos no se respetaba: arreglado (2026-12-05).** Medido en `outbox`:
  14-25 envíos al día con `MAX_DAILY_EMAILS=10`. Dos causas, las dos cerradas con prueba.
  (1) **`count_sent_emails_today` contaba por `scheduled_for`, que es cuándo se ENCOLÓ el
  correo** — y `update_outbox_job` solo escribía `status`, así que la hora real de salida **no se
  guardaba en ninguna parte**. El tope se rompía por los dos lados: un correo encolado ayer y
  enviado hoy no gastaba cupo de hoy (así se acumula atraso y sale de golpe, que es justo como se
  multa una cuenta de Gmail), y uno encolado hoy pero enviado mañana ya ocupaba cupo de hoy. Ahora
  `outbox` tiene columna **`sent_at`**, se sella al marcar `sent` (un `failed` no la toca) y el
  tope cuenta por ella, con respaldo a `scheduled_for` para las filas viejas y para una copia de
  la base sin migrar (`sync_s5` mueve la base entre la Mac y el S5: un tope que revienta por una
  columna que falta deja el ciclo entero tirado). (2) **Había dos remitentes.** `_DISPATCH_LOCK`
  es un candado en memoria y no sabe nada de la otra máquina, así que el S5 y la Mac enviaban con
  el MISMO SMTP respetando cada uno su propio tope de 10 — y el 3 y 4-dic salieron **13 correos
  repetidos al mismo destinatario** (3-dic: 25 envíos a 16 personas; 4-dic: 14 a 10).
  `dispatch_due_jobs` ahora corre `soy_el_que_envia()`, con el criterio de `presencia_mac` —el
  mismo que ya usan `socio_cerebro` y `tunel_panel` a propósito—: en el S5, con la Mac viva y
  visible, no sale nada. Si no se puede decidir, se envía: callar al único remitente vivo es peor
  que un duplicado, y el duplicado ahora se cuenta solo cada día en `medicion_diaria`.
- **MIDIENDO HASTA EL 12-DIC. Raymond decidió NO mover presupuesto hasta ver si los cambios del
  4/5-dic sirven de algo.** Nada de tocar cuotas, topes ni fuentes de prospección en esa semana:
  si entran leads por una vía nueva o cambia el cupo, no se puede saber qué funcionó. Línea base
  exacta contra la que comparar:
  · **Contenido** — 4-dic: 0,4061 USD, 4 piezas, **0,1015 USD/pieza**, 8 llamadas, 5 bloqueos.
    Esperado con el arreglo: 0,05-0,07 USD/pieza y 4-5 piezas. Consulta:
    `select date(fecha),round(sum(costo_usd),4),sum(herramienta='content_brain_pieza') from agent_log
     where herramienta like 'content_brain%' group by 1;`
  · **Correo** — 5-dic 01:00: ES **7** leads, USA **15**, cola en frío **17**. Antes: ES 0, USA 8,
    cola 3. Lo que hay que ver: si el latido sigue llenando ES/USA solo, y si alguien RESPONDE
    (hasta hoy, 0 respuestas de los 3 contactados de USA).
  · **Instagram** — alcance de cuenta 4 (4-dic, captura de tarde), 7 seguidores desde el 29-nov,
    0 comentarios en 30 piezas. Lo único que movería la aguja es que suban los SEGUIDORES; el
    alcance sin seguidores ya se demostró que no compone.
- **Instagram no está penalizado: el pico se acabó y la cuenta no tiene público (medido, 5-dic).**
  Raymond confirmó el "Estado de la cuenta" **limpio**, así que no hay castigo de Meta, y eso cambia
  la lectura: no fue una caída, fue **un pico de exposición inicial que terminó**. `account_metrics`
  completo: 26-nov **3** (2 seguidores) · 29-nov 131 · 1-dic 167 · 3-dic 5 · 4-dic 4. Los 3 del
  26-nov son el suelo de donde salió; 131-167 fueron dos días. (Las filas del 2-dic y 5-dic se
  capturaron a las 10:01 y 00:56 — días a medias, no sirven para comparar; las de 29-nov, 1, 3 y
  4-dic son todas de la tarde.) **Y la tasa de interacción NO es el problema**: en las 12 piezas con
  ventana de 24 h hay 861 de alcance, 29 likes (3,4 %), 8 guardados y 11 compartidos (2,2 % juntos)
  y 34,6 % de retención media. Eso es sano. Lo que está roto es el **embudo**: 19 guardados+
  compartidos y 29 likes produjeron **cero seguidores nuevos** (7 congelados desde el 29-nov) y las
  visitas de perfil van en 0-3. La gente interactúa con la pieza y no entra al perfil, así que no
  hay nada que capitalice el alcance y el sistema deja de repartirlo. Cero comentarios en 30 piezas
  es aritmética con 3-143 de alcance, no una señal. **Consecuencia para el negocio:** a ~4 de
  alcance diario, IG no es hoy un canal de consecución de clientes, y el motor de contenido se
  lleva la mayor parte del tope de 0,50 USD/día. Decisión de Raymond pendiente: cuánto presupuesto
  merece el contenido mientras el correo a ES/USA —que acaba de empezar a funcionar y cuesta 0 por
  envío— tiene 17 leads en cola.
- **La cola de España está viva pero es flaca: 7 leads.** El buscador ya los encuentra, pero hay
  169 leads colombianos congelados y solo 22 del exterior. Hasta que el latido corra unos días con
  las consultas nuevas, el cupo de envío (7/día) va a quedar por encima de lo que hay en cola.
- **Decisión de Raymond: 4 escenas para una cuota de 5 piezas/día.** `content_manager.ESCENAS`
  tiene 4 y la guarda prohíbe repetir escena entre piezas del MISMO día de cualquier tipo. El
  4-dic salieron 4 piezas y ocuparon exactamente las 4 (`contraste`, `agenda`, `espacio3d`,
  `flujo`): la quinta solo pasa por la puerta de salida de la guarda ("si ya se usaron las 4, se
  deja repetir"), que ya se le explica al modelo pero sigue siendo un parche. Las dos salidas
  reales son **añadir una 5ª escena al motor** (toca el motor de video, fuera de alcance hoy) o
  **bajar la cuota a 4 piezas/día**. Sin elegir una, el día seguirá cerrando en 4.
- **El arreglo del cerebro está medido contra la base, NO probado contra la API real.** Lo que se
  puede verificar sin gastar está verificado (446 pruebas, conteos de chars y tokens contra
  `agent_log`); el costo por pieza real se sabrá en la corrida del 5-dic. Antes: 0,1015 USD/pieza
  el 4-dic. Esperado: 0,05-0,07 con 4-5 piezas.
- **168 prospectos en cola y los 12 nichos encendidos otra vez (04-dic-2026, decisión de
  Raymond: "vender como sea, al nicho que sea").** El hallazgo que lo destrabó: de los 161
  leads en `no_interesado`, **115 (el 71%) no eran rechazos sino descartes del propio filtro**
  con la nota "buzón de empresa, no una persona que decide" — y al revisarlos a mano eran
  `cafealtoperfil@gmail.com` (un Gmail no tiene departamento), `tato@tatoestudio.com` (Tato ES
  el dueño) y agencias de tres personas. **Esa regla es de empresa grande y se le estaba
  aplicando a micro-negocios.** Antes se intentó lo obvio —buscarles "la persona real" en su
  web— y dio **0 de 10**: esa persona no existe en ninguna parte del sitio, porque el buzón ES
  la persona. Ahora `buzon_lo_lee_el_dueno()` decide por el TAMAÑO del negocio (dominio
  gratuito = chico; dominio propio = chico salvo que la web muestre vacantes, sedes, PQRS o
  línea de atención), el filtro duro de `scrape_site_contact` dejó de descartar por la forma
  del correo, y la misma regla está escrita en el prompt del redactor — si no, el modelo los
  volvía a descartar uno por uno gastando API. Los 115 ya volvieron a `nuevo_lead` (nunca uno
  al que ya se le escribió: el candado de 60 h manda).
- **Y se arregló el rescate, que llevaba tiempo sin servir:** `leads_descartados_por_buzon()`
  decía buscar los descartados por buzón pero su SQL tomaba CUALQUIER `no_interesado` ordenado
  por el más reciente, así que repasaba un diario, una clínica y un gremio —ya decididos que
  no son cliente— gastando una visita a su web, y no llegaba nunca a los 115 que sí tenían
  arreglo. Ahora filtra por el motivo y excluye explícitamente los "no encaja" y "competidor".
- **Cola repartida (10 correos/día = ~17 días de material sin buscar nada nuevo):**
  automatizacion-agencias 39 · modelado-3d 32 · ecommerce 28 · fichas-ropa 27 · home-staging 14
  · otros 28. **El tope se queda en 10/día a propósito**: con Gmail gratuito, subirlo es lo que
  manda el remitente a spam y ahí se pierde todo el material de golpe.
- **KDP queda como nicho de CONTENIDO, no de correo frío.** Cuatro vías de contacto probadas y
  medidas el mismo día (buscador web, ficha de libro en Amazon, flujo inverso, Instagram) y las
  cuatro se rompen en el mismo punto: identificar a la persona correcta. Tiene 1 lead en cola.
  Lo que se construyó sirve y queda (`--amazon` descubre autores reales con su título), pero el
  canal para alcanzarlos todavía no existe.
- **Las buenas noticias ya vibran en el celular (04-dic-2026, probado en vivo).** Hasta hoy el
  canal al celular (`notificar.py`: ntfy + correo) servía SOLO para fallos, y lo único que
  importa —un lead que responde "sí, me interesa", un cliente que escribe por la landing, una
  cotización pendiente— avisaba únicamente con `notify_mac_desktop`, que es un globo que se
  desvanece y que arranca con `if sys.platform != "darwin": return False`. O sea: **con el Mac
  apagado, que es el plan del viaje, una venta no avisaba a nadie.** Ahora `avisar_a_raymond()`
  manda por los dos lados a la vez y los cuatro avisos que importan la usan. Prioridad `high`
  (4) en ntfy, que es la que vibra con la pantalla bloqueada; `max` se deja sin usar a propósito
  (si todo es urgente, se silencia la app y se pierde el canal). **El correo del lead NO viaja
  en el aviso**: un topic de ntfy.sh no tiene contraseña y cualquiera que adivine el nombre lo
  lee — el aviso dice que alguien quiere comprar y quién, y el dato está en el panel tras el PIN.
  **Probado de punta a punta en el iPhone 15 (04-dic, 10:28 pm):** la notificación aparece en
  la pantalla bloqueada con la app de ntfy. En iPhone la vía web NO sirve suelta —Safari no
  entrega notificaciones web a menos que la página esté instalada como app— así que lo que
  funcionó fue la app. Y el título llegaba partido ("El Socio fall algo") porque
  `titulo.encode("ascii","ignore")` BORRA lo que no es ASCII en vez de transcribirlo: se comía
  la `ó` de "falló"; `_titulo_para_cabecera()` ahora transcribe. **Ojo para el futuro:** con el
  iPhone en silencio (🔕) la notificación llega pero no suena ni vibra, y eso parece un fallo
  del sistema cuando no lo es.
- **Giro del correo frío a un solo nicho: autores KDP (04-dic-2026).** El diagnóstico salió de la
  base, no de una intuición: **165 correos en 11 días** (no 30) a **100 personas distintas**, con
  **1 sola respuesta humana** (un "no") y 14 rebotes. Los 161 leads marcados `no_interesado` engañan:
  **144 nunca recibieron correo**, los descartó el filtro por ser buzón `info@`. Y lo decisivo: los
  165 correos se repartieron entre 11 nichos **sin una sola venta**, mientras `autores-kdp-amazon`
  —el único que ya cobró— llevaba **0 correos enviados**. El nicho de más volumen
  (`automatizacion-agencias-estudios`, 61 correos) le escribe a agencias de software, o sea a la
  competencia. Cambios: interruptor `settings.nichos_activos` (hoy solo KDP; vacío = todos, nada
  borrado), oferta real en la ficha (traducción 4 idiomas + portada, **sin Amazon Ads** porque las
  campañas de Francis no convierten) con el **bono de palabras clave por idioma nombrado como
  REGALO**, tope de seguimientos **1 → 3** (4 correos por lead: la mitad de los 100 recibió uno
  solo y se abandonó), candado **anti-duplicado de 60 h** antes de enviar (el S5 mandó dos correos
  el mismo día a 15 leads), y correo diario **14 → 10**. Copy: prohibido el femenino (6 correos
  reales salieron "Quedo atenta" firmados Raymond) y la falsa conversación previa en primer
  contacto (3 correos); la línea de baja ya no dice "te saco de la lista", que confesaba el envío
  masivo. **Pendiente de medir:** si con la lista buena el correo convierte. Nada de esto prueba
  todavía que el correo frío sirva — con 100 prospectos no se puede distinguir "está roto" de
  "mala suerte"; lo que se arregló es que el experimento por fin apunte a quien ya compró.
- **Dos trampas del nicho KDP, encontradas al enfocarlo (04-dic):** (1) el **filtro de precios
  borra líneas por palabra, no solo por cifra** — "dólares", "cobra" y "vale" se llevaron la línea
  del REGALO y la del dolor central antes de que llegaran al redactor; se reescribieron sin esas
  palabras y partidas en varias líneas, para que una palabra no mate un párrafo entero. (2) Los 4
  únicos leads del nicho eran **El Comercio, Xataka y una app**: el buscador traía medios que
  *escriben sobre* libros. Se bloquearon los medios y las queries pasaron de "autor libro contacto"
  a frases que solo aparecen en la web de un autor ("autor del libro" + "disponible en Amazon").
- **Los autores ya se descubren DESDE AMAZON, no desde un buscador (04-dic-2026).**
  `prospect_hunter.descubrir_autores_amazon()` + `--amazon`: Amazon da el nombre y el título real
  del libro, el buscador da su web, la web da el correo y MX confirma que puede recibirlo. Si falta
  un dato real, el autor se descarta. **Medido en vivo:** `amazon.com/s` devuelve **503** a
  cualquier petición sin navegador, pero **`amazon.es` responde 200** con resultados reales — por eso
  España va primero, y no por gusto: es el único mercado donde hoy se pueden descubrir autores solos
  y en volumen. Pide cabeceras de navegador (`sec-fetch-*`, `Accept-Language` de España); con las del
  hunter devuelve 503. Tres filtros: ordena por fecha (`date-desc-rank`, un libro reciente casi
  siempre es autopublicado), descarta ~38 autores de editorial grande (Dispenza, Tracy, Rojas Estapé)
  que no son cliente porque ya tienen quien les traduzca, y exige **título en español** (la búsqueda
  mezcla inglés y portugués aunque se le pida es_ES). Es la PRIMERA fuente del reponedor cuando KDP
  está activo, no la última. Probado: devuelve autores-coach reales con método propio.
- **El cuello de botella NO es encontrar autores, es encontrar su CORREO (medido 04-dic).**
  Amazon da nombre y título; el correo nunca está ahí y hay que buscar su web aparte. Primera
  corrida real: **23 autores hallados, 1 solo con correo — y ese 1 era un falso positivo**
  (una fundación que menciona el tema del libro pasó por autora del libro). Dos causas medidas:
  (1) muchos autores autopublicados **no tienen web propia** indexada; (2) `search_duckduckgo_urls`
  **no respeta las comillas de frase exacta** y, peor, al pasar de ~70 peticiones en pocos minutos
  el buscador contesta con su página `anomaly / challenge` y desde ahí devuelve resultados
  degradados y sin relación — `zara.com` para "Sara Navarro", `claude.com` para "Claudia Martínez".
  Esa basura es lo que hacía pasar webs ajenas por webs del autor. **Arreglado:** `_web_es_del_autor`
  exige probar la PERSONA (nombre completo, los dos apellidos juntos, o el dominio armado con su
  nombre) y **el título solo ya no basta**; una consulta por autor en vez de tres, tope de 10
  autores por corrida y pausa de 2-4 s entre autores. En la corrida medida esa guarda **rechazó 59
  webs ajenas**: sin ella el motor le habría escrito a 59 desconocidos diciéndoles "vi que tu libro
  X está en Amazon", que no es un correo perdido sino quedar como un estafador.
- **Instagram también se probó, y falla por lo MISMO (04-dic, medido con el token bueno).**
  `business_discovery` de la API oficial SÍ funciona y entrega `website` y `biography` de
  cuentas ajenas (probado con @natgeo y @marianrojasestape, que devuelve su linktr.ee). Lo que
  NO se puede es el puente del nombre a la cuenta: Amazon da "Claudia Martínez", no su @usuario.
  Adivinando variantes (`nombreapellido`, `nombre.apellido`, …) de 4 autores reales: 2 sin
  cuenta hallable y **2 "encontrados" que eran OTRA PERSONA** —@sara_navarro resultó ser de
  SirocoArtLab y @claudia.martinez una embajadora de Fashion Nova—. O sea que el método acierta
  cuando el nombre es común, que es justo cuando la respuesta está mal. **Tres vías medidas
  (buscador web, Amazon directo, Instagram) y las tres se rompen en el mismo punto: identificar
  a la PERSONA correcta.** No es un problema de herramienta, es que un nombre no identifica a
  nadie. Conclusión para decidir con Raymond: este nicho tiene buena señal de compra y buen
  precio, pero **el correo frío automático no tiene vía fiable de contacto**; lo que no exige
  adivinar identidades es el camino inverso (que el autor llegue solo: contenido y búsqueda).

- **Pendiente, y es lo que decide si el nicho vive:** subir la tasa de correo hallado. Hoy es
  baja de verdad. Rutas sin probar: un buscador que sí respete frase exacta (Bing y el endpoint
  `html.duckduckgo.com` SÍ encontraron la frase exacta; lo que falta es parsear sus resultados, que
  el extractor actual no saca), e Instagram, que la propia ficha señala como el canal donde los
  autores anuncian el lanzamiento. **No se tocó el volumen de correo para compensar:** es mejor
  mandar 3 correos a autores verificados que 10 a gente que no escribió ningún libro.

- **Mercado `ES` y prioridad por bolsillo (04-dic, decisión de Raymond).** `database.MERCADOS_VALIDOS`
  pasa a `("CO","USA","ES")` y el reparto por mercado ya no está escrito a mano. `.es` y `.mx` salieron
  de `BLOCKED_DOMAIN_SUFFIXES`: la ficha pedía autores de España y México y el buscador los tiraba por
  su dominio — una contradicción silenciosa. Orden de prioridad: **España, luego EE. UU. hispano**,
  porque el servicio se cobra en dólares y ahí el precio no es el obstáculo. `.gob.mx`/`.edu.mx` siguen
  fuera, y los medios españoles (elpais, abc, elmundo, expansion) siguen bloqueados por nombre.
- **Dominio propio para enviar: aplazado por decisión de Raymond (04-dic), no por descuido.** Sin
  presupuesto ahora. Ruta descartada por falsa: Brevo/Resend dan SMTP gratis con dominio verificado
  pero **prohíben en sus términos el correo frío a listas no suscritas**, y `elsocio.dpdns.org` es un
  subdominio gratuito que los filtros castigan casi como un Gmail. El Gmail actual sirve a **bajo
  volumen con texto de verdad personal**; se compra el dominio con la primera venta que entre por aquí.
- **Horario de publicación, ordenado (01-dic).** Franjas de reel **1 pm · 6 pm · 8 pm**, ventana de
  120 min cada una. Dos reglas nuevas en `ig_publisher`: (1) **dentro de una franja cuyo reel no ha
  salido, la pausa orgánica NO aplica** —el comentario decía "las franjas MANDAN" y tres líneas abajo
  la pausa se las pisaba: una historia de 12:40 desplazaba el reel de la 1pm a las 13:55—; (2)
  **antesala de 75 min** (`MINUTOS_ANTESALA_FRANJA`): nada menor sale 11:45-13:00, 16:45-18:00 ni
  18:45-20:00, así que una historia sale ANTES de la pausa o después del reel, nunca en medio
  gastándole el alcance al ancla del día. El test de la pausa dependía del reloj real y dentro de la
  franja de la 1pm pasaba por suerte; ahora fija la franja y cubre los tres casos.
- **Secretos auditables en un comando: `python3 scripts/revisar_secretos.py`** (sale 1 si hay algo,
  sirve para un hook; nunca imprime un valor). Revisa `.env` y la BD fuera de Git y en 600, claves en
  archivos rastreados Y en el historial, y que el panel no sirva ningún valor de `settings` —vive en
  una URL pública y carga la tabla entera para leer cuotas, así que estaba a un `payload["ajustes"]`
  de publicar la clave: ahora eso es un test en rojo. **Estado: Git limpio** (el repo ES público),
  `.env` pasado de 644 a **600**. Los patrones van calibrados: `EA[A-Z]\w{40,}` saltaba dentro de un
  hash `integrity:` de package-lock y el auditor se detectaba a sí mismo. **Pendiente de Raymond:
  rotar la clave de Anthropic y el token de IG** — se imprimieron en pantalla el 01-dic.
- **Diagnóstico real del alcance cerrado (01-dic): pared exacta en 60 % de salto a los 3 s (`reels_skip_rate`).**
  Estado de la cuenta todo en verde (solo "Presencia establecida" por cuenta nueva: **descartado shadowban/token**).
  Al pedir `reels_skip_rate` directo a Meta API sobre los 9 reels medidos, la separación es limpia: **todos** los 6 reels sanos (107–143 de alcance) tuvieron salto **< 58 %** (25,6–57,4 %) y `watch_time` > 6,3 s; **todos** los 3 derrumbados (#24, #25, #28: 16–34 de alcance) tuvieron salto **> 60 %** (61,1 %, 64,9 %, 61,3 %) y `watch_time` < 6 s. Además, el patrón "reel corto retiene más" era un espejismo de denominador (#27 de 34,6 s retuvo 12,4 s y 126 alcance; #24 de 19,8 s murió en 16). Los 3 mejores reels (#5, #7, #27) comparten apertura de contraste ("uno de estos dos...") + escena clara en el segundo 0.
  Arreglados dos cables del colector: (1) bug UTC vs hora local en `database.reels_por_capturar` (capturaba a las 19 h en vez de 24 h); (2) `skip_rate_pct` agregado a `content_metrics` y pedido automáticamente en `insights_collector.py` (con los 9 históricos ya cargados).
- **Carruseles, Historias y Posts estáticos rediseñados con sistema editorial propio (01-dic).**
  `src/socio/editorial.tsx` + `CarruselLaminas.tsx` + `HistoriaVertical.tsx` + `LogoFrase.tsx` sustituyen toda la plantilla vieja del Día 1 (cajita roja, "VERDAD DE NEGOCIO", texto blanco plano sobre negro). Ahora rotan 4 superficies editoriales (`papel`, `imprenta`, `estudio`, `técnico`) con texturas reales (`fibra.png`/`grano.png`), ilustraciones por nicho desde `src/socio/` (12 nichos mapeados, 3 escenas cada uno), énfasis tipográfico limpio, 3 layouts alternados en carrusel y zonas seguras reales en Stories. `content_manager.py`, `generar_historia.sh` y `generar_post.sh` ya pasan `nicho`, `variante` y `subtexto`.
- **Claridad narrativa de Lui arreglada en `content_brain.py` y `guia-estilo-video.md` (01-dic).**
  Se eliminaron las reglas obsoletas que obligaban "contraste A vs B siempre", "No seas el Taller A / Sé el Taller B" y "dejar sin decir el paso exacto" (responsables de que Lui metiera "Marca A / Marca B" de la nada y dejara guiones abstractos como #35). Ahora todo Reel exige un solo sujeto de principio a fin, lenguaje concreto sin poesía rara y explicación explícita de qué pasa mal, qué construye El Socio y qué gana el dueño. Descartados #32 (post viejo) y #35 (guion confuso).
- **Segmentación y copy de correo frío arreglados de raíz (01-dic).**
  Auditoría real de `outbox`/`leads`: 41 % de los envíos iban a `agencias` (con rubros cruzados y competidores de IA colados) mientras 8 de 12 nichos tenían 0 envíos, y en `nuevo_lead` había 16 entidades ajenas (BBVA, DAVIbank, Datacrédito, El Comercio, La Lonja, IPS/hospitales grandes). Arreglado en cuatro frentes: (1) `prospect_hunter` cubre los 12 nichos y `evaluar_encaje_lead` bloquea bancos, medios, hospitales/IPS, gremios, cadenas 10+ sedes y competidores de IA (contadores y centros comerciales SÍ pasan cuando encajan en su nicho: automatización interna, WhatsApp o contenido/reels, y se descartan si caen en rubros ajenos); (2) `sales_agent.correr` corre esa guarda **antes de llamar a la API** (`descarte_encaje`, \$0,00), elimina el caso hardcodeado del bar en otros rubros y quita cierres sumisos; (3) `database.list_cold_leads_for_agent` rota en round-robin por nichos menos enviados; (4) `database.MAX_FOLLOWUPS_POR_LEAD = 1` (máximo **2 correos totales** por lead: 1 inicial + 1 seguimiento y luego silencio) para no quemar reputación en Gmail. Limpiados los 16 leads basura, 3 pendientes flojos (#110, #114, #115) y los 5 segundos seguimientos pendientes. Raymond decide seguir en Gmail gratuito (techo conocido de entregabilidad corporativa).
- **Expansión medida a EE. UU. hispano + autores KDP (01-dic): 14 correos/día (`7 CO + 7 USA`) dentro del mismo techo de `\$0,75/día`.**
  `leads.mercado` (`CO`/`USA`) + `database.resumen_mercados()` + rotación 50/50 en `list_cold_leads_for_agent` (manteniendo round-robin de nichos adentro de cada mercado). `prospect_hunter` intercala queries de Colombia y EE. UU. hispano (Miami, Houston, Orlando, Dallas, Los Ángeles, Nueva York) con DuckDuckGo `us-es` / Yahoo US / Bing sin forzar "Colombia" y agrega Miami/Houston/Orlando/Dallas a OSM filtrando sitios en español. `sales_agent` adapta tono neutro para EE. UU. y agrega ángulo rápido de **traducción + humanización sin huella de IA para Amazon KDP** en `autores-kdp-amazon`. `.env` actualizado a `MAX_DAILY_EMAILS=14` / `SALES_AGENT_MAX_EMAILS=14` (gasto real esperado ~\$0,50–\$0,57/día dentro del techo de \$0,75).
- **Presupuesto pactado en 0,75 USD/día y REPARTIDO por lo medido** (`.env`): contenido **0,35**
  (cuesta 0,29) y a ventas le quedan **0,40** (`CONTENT_SALES_RESERVE_USD=0.25`). Con 14 correos/día
  (7 CO + 7 USA ≈ \$0,21–\$0,28) + contenido (≈ \$0,29) el consumo real esperado es **~0,50–0,57/día**,
  cabiendo dentro del techo de 0,75 sin subir el presupuesto.
- **Lo que de verdad estaba derrochando: se escribían 15 correos y solo se podían enviar 7.** El
  30-nov se bajó `MAX_DAILY_EMAILS` a 7 para gastar la mitad en ventas, pero `SALES_AGENT_MAX_EMAILS`
  se quedó en 15: el agente siguió redactando (y pagando) 15 — **el ahorro nunca ocurrió** y la cola
  crecía 8 correos/día para siempre. **Escribir cuesta, enviar no**: ahora el ciclo corta con
  `cola_llena` cuando lo enviado hoy más TODA la cola pendiente (la de ayer también ocupa turno)
  cubre el límite de envío. **0,11 USD/día** que se tiraban. Dos grasas más ya cortadas: el **turno
  de cierre en frío** (0,0264 → **0,0137 por lead, −48 %**) y los desbordes de reel.
- **System prompt podado (01-dic): 100.889 → 35.666 chars (~28.000 → ~9.900 tokens, −65 %).**
  `SECCIONES_GUIA_AL_MODELO` en `content_brain.py` elige qué secciones de `guia-estilo-video.md`
  viajan: **solo §2 Estructura de guion, §4 Qué NO copiar y §19 el presupuesto de palabras**. El
  archivo queda **INTACTO** en disco (es el cuaderno de Raymond); lo que se podó es lo que se manda.
  El resto era cuaderno del MOTOR —tiempos de render, por qué murieron seis formatos, §18/§20/§21
  bis/ter/quater— y encima **enseñaba cosas FALSAS**: §7 y §8 describen `toma`/`lado`/`foco`/`tarjeta`,
  el vocabulario de `ReelMundo` (descartado), mientras el vigente ya viaja en el esquema. Escribir el
  caché baja de **0,127 a ~0,045 USD/día**. Si renombran una sección, `_guia_podada` **revienta**: un
  prompt que encoge en silencio es un modelo que dejó de saber una regla.
- **Dos agujeros del esquema que tiraban llamadas enteras** (0,11-0,15 USD cada una, y pasaban desde
  antes de podar): `planos` se describía como obligatorio en prosa pero **no estaba en `required`**,
  así que el modelo lo omitía ("hay 5 frases y 0 planos"); y cada `ve` exige campos propios
  (`chat`→`mensajes`, `barras`→`items`…) que solo conocía el validador — ahora esa regla se **genera
  desde `OBLIGATORIOS`** para que esquema y validador no puedan desincronizarse. Sigue habiendo
  rechazos en el PRIMER intento de vez en cuando; el reintento por tanda los absorbe.
- **`--dry-run --con-api` gastaba de verdad sin anotar nada**: el tope diario y el panel no veían ese
  gasto. El 01-dic se fueron **0,7338 USD** por ahí probando el podado (ya registrados a mano en
  `agent_log`). Ahora lo que se PAGA se anota siempre, aunque sea en seco; lo que no cuesta, no.
- **Excepción de tope con caducidad** (`settings.max_usd_excepcion` = `{"usd":…, "hasta":"YYYY-MM-DD"}`,
  la lee `sales_agent.leer_configuracion`): sube el tope SOLO ese día y se apaga sola. Subirlo en
  `.env` para terminar un día se queda subido para siempre y nadie se acuerda de bajarlo.
- **Probado contra la API real (01-dic): las 6 piezas del día salieron, 3 llamadas, 0 reintentos.**
  Reels #34 y #35 + 3 ligeras, seis nichos distintos. Dos fallos más que destapó la prueba y ya
  están cerrados: el modelo mandó las piezas **como texto JSON** y el lote reventó DESPUÉS de pagar
  (`_piezas_del_bloque` las parsea), y **un reel solo tampoco cabía en 8000 tokens** — medido contra
  `guiones.json`, un storyboard real ocupa **345-516 tokens** y el modelo escribía 8000, o sea 18×.
  Techo a **4000** (un desborde cuesta 0.06 en vez de 0.11) y **reintento propio por tanda**: con
  cupo compartido, dos reels desbordados dejaban sin turno a la última historia.
- **El que manda en el costo ya no son las piezas: es el system prompt.** 100.889 caracteres
  (**~28.000 tokens**, 134 secciones acumuladas de la guía de estilo) que se cachean a 50.909: la
  **primera llamada de cada corrida cuesta 0.17 USD** solo por escribir ese caché, y las siguientes
  0.03-0.05. Con 0.50/día de tope, un tercio se va antes de escribir una línea. **Decisión pendiente
  de Raymond:** podar la guía (muchas §bis/§ter ya están en código) o subir el tope.
- **Tres fallos que destapó la respuesta de Sensorial (01-dic), los tres arreglados y con test.**
  (1) **El saludo cambiaba de persona**: a `juanita.villa@` le escribió "Hola **Juan**" —el truco de
  "el nombre va al principio" encontró `juan` dentro de `juanita`— y contestó que no. Ahora un
  sufijo que cambia de persona (`ita`/`a`/`nita`/`ina`...) tumba el recorte y se saluda a la empresa:
  de 266 leads solo cambian 2 saludos. (2) **El panel escondía la respuesta**: solo pintaba
  `interesado_cita`, así que un "no, gracias" bien clasificado no aparecía en ningún lado. Hay
  tarjeta **Respuestas** (4ª columna) con todo el que contestó de verdad —nunca rebotes ni
  autorrespuestas— y chip con el intent. (3) **Medio presupuesto en una llamada inservible**:
  `content_brain` pidió las 6 piezas del día con storyboard en UNA llamada, se cortó en
  `max_tokens` (0.2255 USD, cero piezas) y el reintento se montó encima de la respuesta truncada
  (0.0424 más). Ahora va por **tandas** (un reel por llamada, ligeras de a tres), cada una con
  conversación propia, y una tanda cortada se abandona en vez de repagarse.
- **El pipeline automatico estaba roto y nadie lo sabia (30-nov).** Probado por primera vez contra la API real: HTTP 400 en cada intento (el storyboard mandaba 40 campos opcionales, el limite son 24). Arreglado — viaja como texto JSON y lo valida `normalizar_plano` — y detras salio `stop=max_tokens` (1600 -> 4000). **Lui ya escribe**: un reel valido de 52 palabras usando la habitacion nueva. Y dos agujeros mas: lo escrito a mano era invisible para el (vive en `guiones.json`, no en la cola) y copiar cambiando las palabras colaba (solo se comparaba la frase literal). Los dos cerrados, con prueba del caso real.
- **Nichos: 12 de los ~36 que pide la regla de 20 dias a 1,8 reels/dia.** Los cuatro nuevos salen de trabajo ya hecho: `autores-kdp-amazon` (el servicio de la UNICA venta, y no estaba en el motor), `video-reels-marcas`, `contenido-restaurantes-bares`, `herramientas-internas-pymes`. Raymond decide dejar la regla en 20 dias y llenar de nichos: se construye para el trafico que se quiere, no para el que hay.
- **La cola se vació hoy (30-nov): 25, 27 y 28 publicados, solo queda el 29.** Y la creación automática lleva parada desde el 28 por `content_pausa_creacion_hasta=2026-11-30` (y `ig_mix_excepcion` hasta la misma fecha): fue deliberado —se crearon 6 piezas de golpe— pero **vence hoy**, así que mañana el cerebro escribe su primer guion solo **con el presupuesto de §19, el banco de casos y el plan de 6 ejes a la vez, y eso nunca se ha probado contra la API real**.
- **`mito` y `pregunta` escritos, validados y con la hoja revisada; faltan los dos renders.** Son los reels **#7 y #8** del log y los primeros con el presupuesto de §19 (mito: 5 bloques/51 palabras · pregunta: 7/64). `mito` = modelado-3d-espacios, y su subtítulo TACHA la marca, así que **la marca solo cae sobre lo que se desmiente**: la única frase sin tachar es la realidad. `pregunta` = home-staging-inmobiliario, con la habitación nueva.
- **Los 4 reels de la cola (25 demo, 27 comparativo, 28 caso, 29 errores) llevan TODO** (piel, objetos dibujados, maquetación, animación). Se re-renderizan solo con `scripts/repiel_reels.py`: nombre temporal + `os.replace` únicamente si la pieza sigue `generado`, y nunca anota en `reels_log.md`. Hojas en `redes/hojas/`. Salen **como están**: Raymond decidió el 30-nov no reescribirlos por el presupuesto nuevo (aplica desde el #30). **Ya publicados y no se tocan: #23 (b2b, piel vieja) y #24 (primera, con el disco blanco del logo)** — archivar antes de 7 días mata sus métricas.
- **Arreglado y probado en vivo (29-nov):** `socio_cerebro` le pasaba a `ig_publisher` el cfg crudo de `.env` y publicaba con el token de página muerto (190/460 cada 15 min desde las 16:14) mientras `renovar_token_ig --estado` decía "válido" porque ése sí usa `cargar_config_ig()`. Regla: **a `ig_publisher` nunca se le pasa el cfg de `.env`.**
- **Pipeline conectado**: el cerebro escribe el storyboard y el plan se lo da `reel_plan.proponer_varios()`. **Falta probarlo contra la API real.** `ig_auto_publish` en **1** (historia #26 el 29-nov 16:10). **Insights reales**: alcance 117-143 por pieza, 7 seguidores. No archivar un reel antes de 7 días. **Contestar DMs y comentarios ya es posible** (`instagram_manage_comments`/`_messages`) — sin construir, esperando que Raymond lo pida.
- **Aprendizaje: cableado y apagado a propósito.** `reel_aprendizaje.py` cruza plan ↔ métricas; la guarda pide 5 reels medidos a 7 días y solo desempata (25 % de exploración fija, no se quita). Primer patrón medido: **el reel más corto retiene mucho más** — 16 s → 53 %, 23,5 s → 27 %. Ya actuado: el presupuesto de palabras por `ritmo` (arriba).
- **1ª venta cerrada (2026-11-28):** *Pago Auto Sanación* (Francis Jaramillo), $1,000 USD en $3.300.000 COP (tabla `ventas`). Cola fría: 244 leads, cero interesados por correo frío. Cuello de botella: la PyME colombiana no publica a su gente en la web.
- **Incidente 2026-12-03: `com.elsocio.cerebro` estaba descargado de launchd** (solo corrían `puente_lui` y `backup_s5`) — por eso nada nuevo desde el 2-dic y las últimas 3 historias/2 posts quedaron idénticos en piel/color (mismo lote, nunca se generó el siguiente). Recargados `cerebro`, `landing`, `panelserver`, `tunel` con `launchctl load -w`. **Mismo día, 2ª falla: el ciclo de las 17:08 quedó colgado 73 min (0% CPU, sin avanzar) y se perdió la ventana de publicar el reel de las 6pm** — matado a mano y relanzado a las 18:21. **Causa confirmada el 4-dic**: el Mac se reinició completo (boot 13:28:16 del 4-dic) — se perdieron también los reels de 6pm y 8pm del 3-dic y todo quedó muerto hasta que `launchd` relanzó `cerebro` solo al prender (`RunAtLoad`). Ya corriendo de nuevo; `caffeinate` activo para evitar que vuelva a dormirse.

## Descartado
- **Todos los formatos con personajes dibujados** (`ReelMundo`, `ReelCollage`, `ReelDuelo`, `ReelEscenaReal`, `ReelPixel`, `ReelLateral`): con código no se llega a una animación dibujada a mano. Siguen en el repo.
- **`objetos/elector.tsx` como forma de decidir el visual**: adivinaba el objeto con expresiones regulares y tenía TODA la variación indexada por nicho — la causa raíz de "todos los reels son el mismo con otro nicho".
- **Colgar la piel del eje `visual`**: cambiaría a la vez que el cromo y dejaría 6 aspectos en vez de 48. **Filtros SVG (`feTurbulence`) para el grano**: se recalculan cada frame y disparan un render de 30 min; se usan dos PNG de 64 px por CSS. **Volúmenes translúcidos** para dibujar un mueble: se ven las aristas de atrás y queda una caja de cristal. Token de página derivado de un usuario; badge del nicho junto al logo; voces robóticas (`say`); SSML `<lang>`; bots no oficiales de IG; `remotion render` nativo en Monterey; Tailscale; Calendly externo; cambiar de motor a HyperFrames.
