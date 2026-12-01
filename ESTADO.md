# ESTADO
## Base aprobada
- Orquestador `socio_cerebro.py` (launchd c/15 min): IMAP+landing → `prospect_hunter` → `sales_agent` → SMTP → `content_brain` → `ig_publisher` → panel `8787`. Todo en `data/el_socio.db`. Pruebas en verde (`python3 scripts/test_X.py`). El media de IG se sirve desde GitHub Pages con un commit construido sobre `origin/main` (`commit-tree` + `push <sha>:main`): no toca la rama en la que esté el repo.
- **12 nichos**, 281 consultas. Precio y link de pago: solo Raymond. Correo 15/día, c/15-16 min, ventana 8-21. **Token IG de usuario del sistema (SUAT)**: no vence **ni se invalida**. Panel PWA `panel/monitor.html` con `PANEL_PIN` + enlace fijo `https://elsocio-panel.l--ocio.workers.dev/monitor.html` + push ntfy.
- Voz: `voice_engine.py`, Giuseppe multilingüe, gratis, máster a -14 LUFS con diseño sonoro. **El eje `ritmo` ya se oye** (2026-11-29): `DELTAS_RATE_RITMO` (+9/0/−8) y `FACTOR_PAUSA_RITMO` (×0,72/×1/×1,34) — tasa de palabra Y respiración. **Y ya no decide el largo (2026-11-30, §19):** `ritmo` = DENSIDAD, no duración (`reel_plan.PRESUPUESTO_RITMO`: rapido 60-72 pal · medio 52-64 · pausado 44-56, todos 14-20 s) con una pared de 22 s que **rechaza** la pieza (no la recorta: el último bloque es el cierre hablado). Antes el único tope era `MAX_BLOQUES=8` y el modelo lo saturaba: los 6 primeros guiones salieron con 8 bloques y 59-113 palabras, o sea hasta 38,6 s, justo donde la retención muere. Los guiones ya en `reels_log.md` se saltan la guarda a propósito.
- **Motor de video: `src/ReelSocio.tsx`.** Cada frase trae escrito qué se ve y cómo se mueve (`src/socio/guiones.json`). **Cuatro capas de variación, en ejes distintos del plan** (§17, §18, §18 bis/ter/quater de `guia-estilo-video.md`): (1) el *esqueleto* lo decide el plan de 6 ejes (`reel_plan.py`, cuotas + anti-repetición); (2) la **piel** —material, tipografía, esquina, tarjeta final y **mecanismo de subtítulo**— la decide el **formato** (`socio/piel.tsx` + `socio/subtitulo.tsx`): papel, plancha fotográfica, línea técnica, cartel de imprenta y pantalla, con ocho formas distintas de marcar el énfasis y ninguna es una caja de color; (3) la **maquetación** la decide el eje `visual` (`LUGAR` en `socio/cromo.tsx`): centro, pleno, sangre, apilado, desplazado y apaisado — **zona segura IG estricta (01-dic)**: nada sangra por fuera del lienzo (`left` nunca negativo, `ANCHO_PLANCHA=880`, tarjetas de soporte `836` con margen ≥110 px, `Esquina` en `top>=204` y `sub` en `bottom=430`/`right=176`), `Encaja` mide `scrollWidth` real, `PalabraGigante`/`Sello`/`DatoGrande` detectan mayúsculas reales y fuentes anchas, y `caja.h` descuenta padding+borde+subtítulo para cero choques; (4) el **movimiento** (pulido el 01-dic): curvas de velocidad editoriales en `socio/anim.ts` sin rebotes de caricatura (`IMPACTO`/`SECO` limpias), blur de movimiento CSS solo en los 6–8 frames rápidos de entrada y salida whip-out sincronizada (`filter` omitido al asentar para cero costo en SwiftShader), y subtítulos entrando palabra por palabra con enfoque suave (`blur → nítido`) en `socio/subtitulo.tsx`. Tres latidos por bloque (el objeto llega · el trazo de la marca se dibuja cuando la voz llega a esa palabra · la etiqueta aterriza al 46%), contra la regla §1 de "nada quieto más de 3 s". Los objetos se dibujan de verdad: `socio/trazo.ts` + `socio/croquis.tsx` (el mismo alzado a pulso y medido) y `SiluetaProducto`. **Nunca renderizar a ciegas** (25-30 min): hoja de contacto en 25 s con `npx remotion still ContactoSocio ... --props='{"clave":"demo"}'`, y `instante` (0.06 / 0.5 / 0.78) para revisar la animación.
- **Me llamo Lui** (2026-11-30): es el nombre del orquestador, no de la marca — no sale nunca delante de un cliente. Y tengo **banco de casos reales** (`casos/*.md` + `scripts/casos.py`): **VBLON** (el caso fundacional: le pasaron un número alto por una gorra de su propia marca y de la ficha técnica nació El Socio; empata con el nicho `fichas-tecnicas-ropa` que ya se vende), el libro en Amazon en cuatro idiomas, la app que ordena archivos, las historias del bar y los dos sitios de comida, la serie 808. Lo usan los formatos `caso` y `demo` (**2 de 8**, para no volver el feed un "mira lo que hice"). Tres reglas en código: **un ángulo se usa una vez y no vuelve** (`casos_log.md`), dos reels seguidos no salen del mismo caso, y **sin permiso escrito el nombre del cliente no sale ni dicho ni quemado** (mensajes listos para pedirlo en `casos/_permisos.md`). Los casos **futuros se descubren solos** (`scripts/casos_scout.py`, 1/día desde el latido): exige **prueba de entregable** en disco o una venta cerrada — un README es un proyecto planeado, no un caso — y distingue obra propia de encargo pagado por la tabla `ventas`, no por el README. Un caso nuevo al día como máximo. **`permiso` tapa el NOMBRE; el trabajo confidencial se tapa con la lista `prohibido`** (bloquea aunque haya permiso: así VBLON se puede nombrar y su diseño no sale nunca), y un proyecto entero se deja fuera con un archivo `.sin-casos` en su carpeta.
- **El motor ya sabe dibujar una habitación (2026-11-30, §20).** `socio/habitacion.tsx`: el mismo cuarto vacío y amoblado, perspectiva de un punto con los muebles puestos en coordenadas de PLANTA. Sustituye a `AntesDespues`, que eran cuatro rectángulos de colores — el mismo fallo de §18 bis en la pieza de al lado. Tres lecciones: un volumen translúcido es una caja de cristal (tapa 0,88 · frente ×0,72 · costado ×0,46, que TAPEN), el cuarto se apaga para que los muebles resalten, y menos cosas que se lean. Y con ello **tres fallos de maquetación** que solo se disparan con `visual: objeto` sobre piel sin soporte propio (5 de 8 formatos): la etiqueta se iba del cuadro con el objeto, el objeto pisaba el subtítulo (que no se puede bajar: a 400 px está la botonera de IG) y una palabra gigante se salía por la izquierda. `PIEZA` recibe ahora el ancho que le queda, como el resto de vistas.

## En prueba / Pendiente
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
- **Carruseles e Historias rediseñados con sistema editorial propio (01-dic).**
  `src/socio/editorial.tsx` + `CarruselLaminas.tsx` + `HistoriaVertical.tsx` sustituyen la plantilla vieja del Día 1 (cajita roja, "VERDAD DE NEGOCIO", "SOLUCIONES REALES", botón rojo falso en historias). Ahora rotan 4 superficies editoriales (`papel`, `imprenta`, `estudio`, `técnico`) con texturas reales (`fibra.png`/`grano.png`), ilustraciones por nicho desde `src/socio/` (12 nichos mapeados, 3 escenas cada uno), énfasis tipográfico limpio, 3 layouts alternados en carrusel y zonas seguras reales en Stories. `content_manager.py` y `generar_historia.sh` ya pasan `nicho` y `variante` (aprobado visualmente en antes/después; aplica desde la próxima pieza nueva porque #36 ya se había publicado).
- **Segmentación y copy de correo frío arreglados de raíz (01-dic).**
  Auditoría real de `outbox`/`leads`: 41 % de los envíos iban a `agencias` (con contadores, ferreterías gigantes y competidores de IA colados) mientras 8 de 12 nichos tenían 0 envíos, y en `nuevo_lead` había 16 entidades ajenas (BBVA, DAVIbank, Datacrédito, El Comercio, Mayorca, La Lonja, IPS/hospitales grandes). Arreglado en tres frentes: (1) `prospect_hunter` cubre los 12 nichos y `evaluar_encaje_lead` bloquea bancos, medios, hospitales/IPS, gremios, cadenas 10+ sedes, contadores/abogados y competidores de IA; (2) `sales_agent.correr` corre esa guarda **antes de llamar a la API** (`descarte_encaje`, \$0,00), elimina el caso hardcodeado del bar en otros rubros y quita cierres sumisos; (3) `database.list_cold_leads_for_agent` rota en round-robin por nichos menos enviados. Limpiados los 16 leads basura de la cola y 3 pendientes flojos (#110, #114, #115). Raymond decide seguir en Gmail gratuito (techo conocido de entregabilidad corporativa).
- **Presupuesto pactado en 0,75 USD/día y REPARTIDO por lo medido** (`.env`): contenido **0,35**
  (cuesta 0,29) y a ventas le quedan **0,40** (`CONTENT_SALES_RESERVE_USD=0.25`). Subir el total sin
  tocar el reparto le daba todo el aumento a ventas —el lado que no lo necesita— y contenido se
  cortaba igual. **Se reajusta cuando se arregle la segmentación del correo.** Consumo real esperado
  ahora: **~0,39/día** (ventas 7 correos ≈ 0,10 + contenido ≈ 0,29), así que 0,75 es techo con aire.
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

## Descartado
- **Todos los formatos con personajes dibujados** (`ReelMundo`, `ReelCollage`, `ReelDuelo`, `ReelEscenaReal`, `ReelPixel`, `ReelLateral`): con código no se llega a una animación dibujada a mano. Siguen en el repo.
- **`objetos/elector.tsx` como forma de decidir el visual**: adivinaba el objeto con expresiones regulares y tenía TODA la variación indexada por nicho — la causa raíz de "todos los reels son el mismo con otro nicho".
- **Colgar la piel del eje `visual`**: cambiaría a la vez que el cromo y dejaría 6 aspectos en vez de 48. **Filtros SVG (`feTurbulence`) para el grano**: se recalculan cada frame y disparan un render de 30 min; se usan dos PNG de 64 px por CSS. **Volúmenes translúcidos** para dibujar un mueble: se ven las aristas de atrás y queda una caja de cristal. Token de página derivado de un usuario; badge del nicho junto al logo; voces robóticas (`say`); SSML `<lang>`; bots no oficiales de IG; `remotion render` nativo en Monterey; Tailscale; Calendly externo; cambiar de motor a HyperFrames.
