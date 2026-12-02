# Guía de estilo de video — El Socio

Destilada de los 3 archivos de `contexto/referencias_video/` midiéndolos con `ffprobe`/`ffmpeg` e
inspeccionando 20 fotogramas clave. Reemplaza a `redes/ESTILO_VIDEO.md` como fuente única.

**Qué son las referencias (dato medido, no suposición):** no son 3 reels sueltos. Son 3 grabaciones
de pantalla de Instagram, de 1:46, 3:54 y 5:34, donde se recorren varios reels ajenos seguidos. Por eso
se ve la interfaz de IG (botón "Me gusta", contador de comentarios, panel de comentarios).
Cuentas visibles: `@aldopaucaria`, `@aigencyx.labs`, `dajent.co`, "Método Atómico", y una colección
guardada llamada "Videos Claude".

| | Video 1 | Video 2 | Video 3 |
|---|---|---|---|
| Resolución | 384x600 | 350x600 | 350x600 |
| Duración | 234.45 s | 106.27 s | 334.17 s |
| FPS (nominal / real) | 60 / 55.5 | 60 / 57.4 | 60 / 45.2 |
| Códec | h264 yuv420p | h264 yuv420p | h264 yuv420p |
| **Audio** | **ninguno** | **ninguno** | **ninguno** |

> **Advertencia sobre el audio:** los 3 archivos **no tienen pista de audio** (se grabaron con el
> altavoz silenciado; el icono de mute es visible en casi todos los fotogramas). Cualquier regla sobre
> voz en off, música o SFX en este documento es **convención de la plataforma, no algo medido aquí**, y
> está marcada como tal. Nada de lo que sigue permite afirmar cómo suenan esos reels.

---

## 1. Ritmo (medido con detección de escena)

- **Un corte o cambio de plano cada ~2 segundos.** Medido en el tramo 40–70 s del video 2: cortes en
  44.7, 50.1, 52.3, 54.4, 56.6, 58.6, 60.9, 62.9, 66.1, 67.2 y 69.3 s → intervalo medio **2.1 s**,
  mínimo 1.1 s, máximo 3.2 s (ese 3.2 es el plano más lento de todo el tramo).
- **Dentro de cada plano hay una ráfaga de micro-cambios de 0.03–0.12 s que dura 0.3–0.6 s.** Esa es la
  animación de entrada del texto: la frase no aparece de golpe, entra palabra por palabra en medio segundo.
- **Los cortes duros son raros.** Con umbral alto (scene > 0.4) solo salen 12–13 por video, y aparecen
  agrupados: marcan el cambio de un reel a otro o de un bloque narrativo a otro, no el ritmo interno.
- **Traducción para El Socio:** a 30 fps, **cambio visual cada 60 frames** y **entrada de texto en 9–18
  frames**. Ningún plano estático más de 90 frames (3 s).

## 2. Estructura de guion (la que repiten los 3)

El esqueleto dominante es **A vs B**, literal: "Dos DJs", "Dos cafés. Misma cuadra", "ASÍ LO HACÍA /
ASÍ LO HACE AHORA", "NOVATO vs PRO", "TU MOTION 2D / PASADO A 3D".

| Tiempo | Qué pasa |
|---|---|
| 0.0–2.5 s | **Gancho sin calentamiento.** Frase directa ya visible en el frame 1 que nombra el problema real o la verdad incómoda del oficio, nunca el logo solo. |
| 2.5–7 s | **Contexto claro con un solo sujeto.** Se explica qué pasa hoy en ese negocio concreto (nunca mezclar dos historias ni inventar "Marca A / Marca B" a mitad del video; la comparación solo existe si el plan es `comparacion`/`partido` desde el segundo 1). |
| 7–15 s | **Qué construye o resuelve El Socio.** Paso concreto y entendible para cualquiera (en palabras normales, cero metáforas abstractas): qué entregamos y cómo cambia la operación diaria. |
| 15–20 s | **Resultado visible y cierre del plan.** El cambio práctico que gana el dueño, cerrado con el tipo de cierre que pide el plan (`marca`, `resumen`, `contraste`, `giro` o `pregunta-flotando`) + tarjeta de marca. Nada de pedir comentarios ni "link en bio". |

## 3. Reglas visuales y tipográficas

1. **9:16 vertical pleno.** Texto en la mitad superior, escena/acción en la inferior. Nunca texto sobre el centro de interés.
2. **Tipografía:** una sola sans-serif grotesca muy pesada (peso 700–900), tamaño enorme. **2–4 palabras por línea, máximo 2 líneas.** Cero párrafos.
3. **El resalte sigue la voz, no se queda quieto** (corregido el 2026-11-26). La caja vino va sobre la palabra que se está diciendo en ese instante y salta a la siguiente: una sola caja a la vez, viajando por toda la frase. Dejarla clavada en una sola palabra durante los 4 s del plano se ve como una imagen fija y fue el error que Raymond frenó. Lo implementa `Titular` + `tiemposPalabras` en `comun.tsx`: el reparto es por largo de palabra dentro del tramo real de voz (`tiemposBloques`), así no hace falta transcripción. **Los tres formatos lo usan** (mundo y duelo vía `Titular`, collage vía su `Karaoke`). Toda palabra lleva el mismo relleno y solo cambia el color del fondo, para que el texto no se reacomode cuando la caja salta.
4. **Badge persistente arriba-izquierda** ("EP.2/50", "● CASO") y marca de agua discreta arriba-derecha.
5. **Un solo mundo, nunca un fondo vacío.** (Corregido el 2026-11-24 tras analizar "Dos cafés" fotograma por fotograma.) Arriba va una banda crema con el texto que se funde con la escena; abajo, SIEMPRE un lugar lleno de cosas. El motor viejo alternaba fondo negro/crema con 4 escenas genéricas y por eso salían "3 cuadros sin nada": eso queda descartado (ver §6).
6. **Escenas isométricas vectoriales con etiquetas flotantes tipo tooltip:** "4,128 TRACKS", "Café 2", "Martina siempre pide Latte y 2 medialunas". El dato concreto va en la etiqueta, no en el locutor.
7. **Subtítulo quemado abajo**, 2–3 palabras, con una resaltada: "MUEVE LA LUZ", "TUS MOTION".
8. **Paleta de El Socio** (sustituye a la de las referencias): fondo `#0a0a0a`, texto `#ffffff`, resalte vino `#9c1c2e` / `#b22337`, fondo claro alterno crema `#f5f0e6`. Las referencias usan cian eléctrico, naranja y dorado: **no se copian.**

## 4. Qué NO copiar

- **Cualquier cifra.** Los videos exhiben números todo el tiempo ("−40 CRÉDITOS", "4,128 TRACKS", "50%"). El Socio no dice cifras: ni precios, ni plazos, ni resultados (`identidad.md`, regla 1). Un dato de ejemplo dentro de una escena inventada igual se lee como promesa: no va.
- **Vender la herramienta en vez del resultado.** Dos de los tres videos ponen la interfaz de Claude en pantalla como protagonista ("CLAUDE DID THIS"). El Socio vende que el problema queda resuelto, no con qué se resolvió.
- **Promesas de viralidad y lenguaje de hype** ("10 Claude Animation styles To Go Viral"). Choca de frente con la voz sobria.
- **Estética gamer/neón** del video 3: barras de vida, moneda "VS" dorada, cian eléctrico, HUD de videojuego.
- **PiP de la cara del creador hablando** (video 3). Solo tiene sentido si Raymond decide grabarse; mientras no, el camino es 100% vectorial.
- **Estilos generativos frame a frame** (Lego, pixel art, CGI): rompen la identidad y obligan a generar imágenes pesadas.
- **"Link en bio", flechas o botones dentro del video.** Se ve como video viejo de Facebook. El link vive en el pie de publicación; el video cierra con la tarjeta de marca (§8).

## 5. Parámetros técnicos (Remotion en Mac Monterey)

- **Composición:** 1080x1920, **30 fps**. Los Reels salen con **`ReelMundo`** (`redes/video-logo/src/ReelMundo.tsx` + carpeta `mundo/`). `ReelVertical` queda solo como respaldo (`REEL_MOTOR=ReelVertical`).
- **Render:** `remotion render ... --sequence --image-format=png` + `ffmpeg` para unir. El render directo de Remotion exige macOS 15; esta ruta ya está probada y vive en `redes/generar_video.sh`.
- **Límite real del pipeline actual:** el patrón de `ffmpeg` es `element-%03d.png`, o sea **máximo 999 frames = 33.3 s a 30 fps**. Para videos más largos hay que pasar el patrón a `%04d`.
- **Duración objetivo:** 20–30 s → 600–900 frames. Cabe en el límite de arriba sin tocar nada.
- **Flags obligatorios en este Mac:** `--browser-executable` apuntando a Chrome, `--gl=swiftshader`, `--concurrency=1`.
- **Zonas seguras de Reels** (convención de la plataforma, no medida aquí): ~220 px arriba, ~380 px abajo, ~160 px a la derecha sobre 1080x1920.
- **Audio** (convención, no medido): si se suma voz o música, la cama va por debajo de la voz. Pendiente de validar contra material real con audio.


---

## 6. Lección fotograma a fotograma: "Dos cafés" (Coffeefy) — la referencia que manda

Analizada con `redes/analizar_referencia.sh` sobre el video 2, tramo 30–60 s, a 2 fotogramas por segundo.
Es la referencia a copiar en **mecánica** (no en colores ni en marca).

| Seg | Voz / texto | Qué se ve | Cámara |
|---|---|---|---|
| 0.0 | "Dos cafés. Misma cuadra." | La cuadra entera desde arriba, píldoras "Café 1" y "Café 2" | plano general, quieta |
| 2.0 | "Dos cafés." | Fachada del Café 1 con toldo, gente en la acera | baja y se acerca al Café 1 |
| 9.0 | "Buen café. Buenos precios." | Los dos cafés en la misma toma | se abre para mostrar ambos |
| 14.7 | "Solo uno está siempre lleno." | El Café 2 se ilumina (brillo cálido) | se desliza hacia el Café 2 |
| 17.2 | "¿Por qué?" | Café 2 sigue iluminado | casi quieta (pausa dramática) |
| 20.2 | "Tiene un sistema." | El techo desaparece: se ve el interior lleno de gente | entra al local |
| 22.3 | "QR en la mesa → sellos → premio" | Barra y mesa con el QR; el texto se arma con flechas | zoom a la barra |
| 26.6 | "Recuerda lo que piden." | Tooltip sobre una clienta: "Martina siempre pide Latte y 2 medialunas" | paneo a las mesas |
| 28.6 | "Te avisa quién dejó de venir." | Tarjeta de interfaz flotante sobre la escena | quieta, la tarjeta entra |

**Las 5 reglas que salen de ahí (y que el motor ya aplica en código):**
1. **Un mundo continuo.** Toda la historia pasa en la misma cuadra. Nunca se corta a un fondo vacío.
2. **La cámara viaja en vez de cortar.** ciudad → calle → entra al local (el techo se desvanece) → detalle. Para pasar del local A al B, se aleja a la calle y vuelve a entrar.
3. **Cada frase tiene su toma y muestra el sustantivo exacto que dice la voz.** Si la voz dice "taller", se ve un taller; si dice "pared", la cámara está en la pared; si dice "audios", se ven los audios. Este es el error que tenían los reels viejos ("habla de taller y muestra una sala").
4. **Escenas llenas de detalle**: personas, carros moviéndose, árboles, muebles, herramientas, papeles. Un cuarto con un solo objeto no es una escena.
5. **El dato va en un tooltip o una tarjeta de UI** encima del objeto, no en un párrafo.

## 7. Storyboard (`planos`): cómo se le dice al motor qué mostrar

Cada Reel lleva un plano por frase, en orden: gancho, cada bloque, y el cierre. Campos (todos opcionales:
si falta uno, `ReelMundo` lo deduce de las palabras de la frase):

- `toma`: `ciudad` (los dos locales de lejos) · `pareja` (los dos, más cerca) · `calle` (fachada de uno) · `local` (adentro) · `detalle` (zoom a un objeto)
- `lado`: `A` = el negocio sin sistema (caos) · `B` = el negocio con El Socio (orden)
- `foco` (objeto exacto, por nicho):
  - **taller** (confección): mesa, ficha, audios, maquinas, perchero, maniqui, lote, persona, pared
  - **obra** (remodelación/espacios): pared, andamio, plano, sala, sofa, ventana, cables, persona
  - **estudio** (catálogo/e-commerce): inventario, producto, luces, celular, camara, pantalla, ropa, persona
  - **oficina** (agencias/automatización): escritorio, pantalla, agenda, telefono, papeles, persona
- `estado`: `caos` u `orden` (por defecto A=caos, B=orden)
- `tooltip`: etiqueta flotante, máx 26 caracteres, cero cifras. En 2 o 3 planos, no en todos.
- `tarjeta`: `correo`, `agenda`, `ficha`, `catalogo`, `render`, `chat` (audios sueltos). Máx 2 por reel.

**Escribe frases con objetos que se puedan mostrar** ("audios sueltos", "la ficha", "la pared", "las cajas sin foto", "la bandeja", "la agenda"). Una frase abstracta ("optimizamos tus procesos") no tiene qué mostrar y deja la cámara sin destino.

## 8. Gancho y cierre (aprobado por Raymond, 2026-11-24)

- **Gancho:** tensión en el primer segundo con algo que se pierde: "Uno de estos dos talleres te va a arruinar la colección." El texto está COMPLETO desde el fotograma 1 y la cámara cae en picada sobre la cuadra en 0.7 s.
- **Cierre de venta, no despedida:** "No seas el Taller A. Sé el Taller B. Con tu Socio, te lo solucionamos." Cada oración es un golpe con su toma (A apagado → B iluminado) y la última es la **tarjeta de marca**: fondo crema, sombrero + gafas, "El Socio" y la línea de venta. Lo arma el código (`content_manager.cierre_de_venta`) según el nicho: Taller / Local / Tienda / Agencia.
- **Prohibido dentro del video:** "link en bio", "comenta", flechas, botones. Elegante o nada.

## 9. Cómo aprender de una referencia nueva

Ver `contexto/director-de-video.md`. Resumen: `redes/analizar_referencia.sh` → leer las
hojas de contacto → llenar la tabla de §6 para la referencia nueva → sacar reglas → si piden un objeto o
escenario que el mundo no tiene, se agrega en `redes/video-logo/src/mundo/` antes de usarlo en un guion.

---

## 10. Formato "collage" — aprendido de "Harvey, un vendedor con IA" (video 1, 66–120 s)

| Seg | Voz / subtítulo | Qué se ve | Movimiento |
|---|---|---|---|
| 0–3 | "Un vendedor con IA te trae clientes" | Rótulo de cinta arriba; papelitos-correo volando alrededor de la mascota | papeles caen y rebotan |
| 3–6 | "tiene una función: traerte más clientes" | Un imán gigante; personitas recortadas vuelan hacia él | el imán entra con rebote |
| 6–9 | "Se llama Harvey y es gratis" | Etiqueta "HOLA ME LLAMO" que se escribe letra por letra | pared cambia a rosa |
| 9–13 | "Le decís qué vendés y a quién" | Diana con flecha que se clava | pared azul |
| 13–18 | "Encuentra leads, investiga cada uno" | Pecera con personitas y un anzuelo que saca una | pared verde agua; contador sube |
| 18–22 | "Separa los que mejor encajan" | Máquina con luces "ENCAJAN" | pared mostaza |
| 22–28 | "Escribe e-mails personalizados" | Tostadora que bota sobres | pared roja |
| 28–33 | "Hace seguimiento de las respuestas" | Embudo sobre una parrilla: LEADS → CHARLAS | pared mostaza |
| 33–36 | "Trabaja hasta agendarte las reuniones" | Agenda "VACÍA" → "LLENA", apretón de manos | pared morada |
| 36–42 | "Todo solo, en tu computadora / panel en vivo" | Pantalla con embudo de barras de colores, "EN VIVO" | fondo azul noche con circuitos |

**Reglas que salen de ahí:**
1. **Cada paso cambia el color de la pared** (rayas verticales). La composición se repite, el color hace el corte.
2. **Un objeto-metáfora por paso, grande y recortado en papel** (borde blanco + sombra dura). El objeto ES lo que dice la voz.
3. **Rótulo de cinta arriba** con el nombre del paso y **contador pequeño** que avanza (aquí sin números: puntos que se llenan).
4. **Mascota pequeña** que reacciona: en El Socio es El Socio mismo (sombrero + gafas), triste en el lado A, feliz en el B.
5. **Subtítulo karaoke abajo**: 2-3 palabras en papelitos, la que suena en vino.
6. Ideal para **explicar un proceso paso a paso** — justo la oferta ancla (buscar clientes → correos → seguimiento → agenda).

## 11. Formato "duelo" — aprendido de "Novato vs Pro" (video 3, 36–96 s)

| Seg | Voz | Arriba (NOVATO) | Abajo (PRO) |
|---|---|---|---|
| 0–4 | "Mismo tema. Mismas ganas." | ventana con el mismo tema | ventana con el mismo tema |
| 4–15 | "El novato abre… pide la escena… otra vez" | contador de créditos bajando en rojo | apagado, esperando con "..." |
| 15–25 | "Claude, conectado a su carpeta… escribe… con código" | apagado | la ventana se llena, luna = trabaja de noche |
| 25–35 | "El novato publica… y se acabó" | teléfono con un video, visitas quietas | multiplica versiones |
| 35–50 | "No contesta a nadie" vs "le llega su enlace solo" | comentarios sin responder | comentarios activados, enlaces que salen solos |
| 50–58 | "Mismo tema" | reloj, ventas en cero | reloj, venta nueva |

**Reglas:**
1. **Pantalla partida horizontal** con línea brillante y **moneda VS** en el centro.
2. **Cada frase actualiza SOLO su mitad**; la otra se apaga para que el ojo sepa dónde mirar.
3. Cada mitad = **ventana de app** (qué pasa) + **medidor grande** (cómo va). En El Socio el medidor es un anillo que se vacía (A) o se llena (B), **nunca un número**.
4. El lado B espera vacío con "..." hasta que le toca: eso crea la tensión.
5. En el cierre: sello **"NO"** sobre A y **"SÍ"** sobre B, luego la tarjeta de marca.

## 12. Rotación de formatos (regla de código)

`content_manager.elegir_formato()` garantiza que **nunca salen dos reels seguidos con el mismo formato** y
que en cada vuelta se usen los tres (mundo, collage, duelo). El cerebro sugiere el que mejor cuente la idea;
si repite el anterior, el código lo cambia por el menos usado. La voz, la sincronía y el cierre de venta son
los mismos en los tres.

## 13. Referencias estudiadas pero todavía sin formato propio

- **"¿Sync es trampa?" (video 1, ~170–230 s):** formato *debate/mito*. Un objeto protagonista enorme (el botón SYNC)
  con sello "¿TRAMPA?", y luego argumentos "EN CONTRA" / "A FAVOR" con íconos (oído vs perilla). Sirve para
  "¿Automatizar tus ventas es trampa?". Candidato a cuarto formato.
- **"EP.2/50 Máster de Claude" (video 1, ~118–160 s):** formato *serie explicativa*: badge de episodio, agenda
  numerada de lo que se va a ver, íconos que aparecen con su etiqueta. Útil si El Socio arranca una serie.
- **"Dos DJs" (video 2, 0–30 s):** el mismo mecanismo de mundo isométrico pero de noche (fondo azul oscuro,
  pantallas que brillan) con la app real en primer plano. Variante nocturna posible del formato mundo.
- **Descartados** (por la guía §4): "10 Claude animation styles", estilos generativos (Lego, Pixar, GTA),
  monos con IA, lluvia de monedas, avatares y caras.

---

## §14 Render real en el Mac (medido el 2026-11-24, no estimado)

Los tres formatos se renderizaron de verdad en este Mac (Intel, macOS Monterey 12.7, Chrome +
swiftshader, `--concurrency=1`) con voz neuronal. Lo que se aprendió, para no repetirlo:

### Tiempos reales de un reel de 27,5 s (825 fotogramas, 1080x1920 @ 30 fps)

| Formato | Antes | Después de optimizar | Qué lo hacía lento |
|---|---|---|---|
| mundo | 15:12 | ~14:15 | recortaba la ciudad con 420 px de margen y dibujaba edificios enteros, ventana por ventana, fuera de cámara |
| collage | 18:39 | ~13:30 | dos `filter: drop-shadow` por fotograma (el 36 % del tiempo: swiftshader no tiene GPU) |
| duelo | 13:07 | ~13:00 | ya estaba bien |

La voz tarda ~45 s aparte (Edge neural por WebSocket) y el `ffmpeg` final, segundos.
**Regla: un reel cuesta entre 13 y 15 minutos de Mac.** No se pueden encolar cinco reels seguidos
esperando que acaben rápido; `TIMEOUT_RENDER` está en 1800 s por eso.

**Sombras sin filtro.** Una sombra dura (sin desenfoque) nunca va con `filter: drop-shadow`: se dibuja
el mismo grupo dos veces, la copia de abajo desplazada y en negro (`ReelCollage.CSS_SOMBRA_PAPEL`,
una regla CSS gana sobre los atributos `fill` de cada forma). Se ve idéntico y cuesta un tercio menos.

**Recorte de la ciudad.** `visibleMedio` = media pantalla + 260 px (lo que mide el objeto más ancho,
un edificio ≈ 173 px en isométrico). Con 420 no se notaba nada en pantalla y se pagaba en cada frame.

### Para iterar sin esperar 15 minutos
```bash
cd redes/video-logo && npx remotion still Reel salida.png --frame=N --props=props.json \
  --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --gl=swiftshader
```
Tarda ~25 s y sirve para revisar un encuadre o el subtítulo. **El `--browser-executable` no es opcional en este Mac:** el Chrome que trae Remotion no arranca en Monterey (falla con `SIGABRT` en VideoToolbox). El video completo solo al final.

### Fuentes
**"Playfair Display" no está instalada en este Mac** y no se carga de ninguna parte: el render cae a
**Georgia**, que sí existe (`/System/Library/Fonts/Supplemental/Georgia.ttf`) y se ve elegante en la
tarjeta de marca. La cascada se deja como está por si algún día se instala. El sans (`-apple-system`)
resuelve a SF Pro sin problema.

### Red
El TTS neuronal necesita salida a `speech.platform.bing.com` por WebSocket TLS. Si la red está
bloqueada, `generar_video.sh` cae solo a una pista de diseño sonoro sin voz y avisa por `stderr`:
el video igual sale, pero mudo. Si el reel sale sin voz, el problema es la red, no el motor.

### Lo que el primer render destapó (y ya está corregido en código)

| Se veía | Por qué | Arreglo |
|---|---|---|
| "El patronista adivina medidas" con una ficha exacta y el rótulo "FICHA EXACTA" | el mapeo palabra→objeto no miraba el lado | `EQUIVALENTE_EN_CAOS` en `ReelCollage`: en el lado A, ficha→papeles, agenda→reloj, pantalla→papeles |
| "Las máquinas cosen" mostrando una ficha | `duelo` no tenía panel de máquina y caía en `/adivina/` | panel `maquina` nuevo + su regla, antes que las demás |
| 3,5 s de arranque congelado en `duelo` | el gancho esperaba con las dos ventanas vacías ("...") | en el gancho las dos mitades reciben el MISMO encargo, escalonado a lo largo de toda la frase |
| "No seas el Taller A" mostrando un techo con una píldora | el cierre usaba toma `calle` | el cierre usa toma `local`: se ve el taller A en caos y el B en orden |
| medio segundo largo del local equivocado al cambiar de lado | transición de 1,05 s | 0,78 s (`trans` en `camaraEn`) |
| los dos locales diminutos y pegados al titular en el gancho | `ciudad` con zoom 0,74 y cámara a z=40 | zoom 0,9 y z=118: la cuadra baja al centro del encuadre |

### Cifras: la última puerta
La guarda de ventas deja pasar plazos ("sale en 15 días") a propósito, porque en un correo son
normales. En un video NO: §4 prohíbe toda cifra. `content_manager._cifras_en_pantalla()` bloquea
ahora cualquier dígito en gancho, guion, caption, etiquetas y tooltips de una pieza. La misma idea en
letras ("en quince días") sí pasa: lo prohibido es el dígito en pantalla, no la idea.

---

## §15 Referencia "MADE IN CHINA" (MOKO) — la que pidió Raymond el 2026-11-26

Archivo: `contexto/referencias_video/moko_made_in_china.mov` (45,4 s · 1104x1908 · 60 fps).
Hojas de contacto del análisis en `contexto/referencias_video/moko_analisis/`.

### Lo que NO se puede copiar (y por qué)
Es animación de personajes 2D dibujados, con expresión facial, labios sincronizados y cámara de cine.
El motor de El Socio es SVG isométrico vectorial: no dibuja caras ni actúa personajes. Intentar
imitar el **estilo** sería pelear contra el material. Se copia la **mecánica** (guía §4).

### Medición (mismo indicador que usamos en los reels propios)
| | Micro-movimiento (scene > 0,1) | Cortes duros (scene > 0,25) |
|---|---|---|
| MOKO | **76 por 30 s** | **1 por 30 s** |
| Referencia vieja (video 2) | 87 por 30 s | 10 por 30 s |
| `content_0005` (mundo) | **2 por 30 s** | 2 por 30 s |

**El hallazgo que corrige §1:** esta referencia es la que Raymond llama "fluida y limpia", y casi no
tiene cortes (1 cada 30 s). La fluidez NO viene de cortar más. Viene de que **nada está quieto nunca**
entre corte y corte. El §1 pedía "un corte cada 2 s" leyendo otra referencia; para el efecto que
Raymond quiere, lo que manda es el movimiento continuo, no la frecuencia de corte.

### Las 5 reglas que sí se copian
1. **La cámara no se detiene jamás.** En los 6 s analizados fotograma a fotograma no hay un solo plano
   fijo: siempre hay paneo o acercamiento lento. Un plano quieto es un plano muerto.
2. **Un sujeto grande por plano.** El protagonista ocupa 50-70% del alto del cuadro. Nunca una vista
   general donde todo es pequeño. En isométrico: acercarse al objeto que nombra la voz, no mostrar
   la escena entera desde lejos.
3. **Profundidad por capas.** Siempre hay algo en primer plano (botellas, platos) delante del sujeto,
   y fondo oscuro detrás. El Socio dibuja todo en un plano único: falta ese delante/detrás.
4. **Paleta oscura con acentos saturados.** Fondo nocturno + un rojo o azul fuerte en el punto de
   interés. El Socio hoy es beige sobre beige: en el feed se pierde.
5. **Subtítulo discreto.** Dos o tres palabras pequeñas abajo, blancas, sin caja. No compite con la
   imagen. (El karaoke grande actual ocupa el triple.)

### Pendiente antes de escribir guiones que lo usen
Las reglas 3 y 4 necesitan trabajo en `mundo/`: hoy no existe capa de primer plano ni variante
nocturna de las escenas.

### §15.1 Cómo anima MOKO a los personajes (medido a 10 fps sobre el tramo 7,5-9,5 s)

Hoja de contacto: `contexto/referencias_video/moko_analisis/personaje.jpg`.

| Qué se mueve | Cada cuánto | Lo que teníamos |
|---|---|---|
| **La boca, al hablar** | abre/cierra cada 2-3 fotogramas | boca dibujada como path FIJO: la misma mueca 27 s |
| Cabeza: gira e inclina | continuo, nunca fija | cabeza clavada al torso |
| Hombros y torso | continuo | torso rígido |
| Manos: gesticulan, suben a la cara | por frase | `Persona` solo tenía brazos si `brazosArriba` |
| Piernas | al caminar | existía `paso`, pero NINGUNA llamada se lo pasaba |

**La regla:** un personaje vivo mueve el cuerpo ENTERO todo el rato, no una parte. Y cada eje va a su
propia frecuencia con su desfase — si todo oscila al mismo compás se ve como un muñeco de cuerda.

**Lo más barato y lo que más rinde: la boca.** Es lo que más hace que un dibujo parezca vivo. En
`Mascota` (collage) ya está: un ciclo cada 7 frames (~4 veces por segundo).

**Techo conocido:** en el formato `mundo` las personas miden ~65 px de alto con el zoom máximo.
Animarlas mejora, pero no se percibe como en MOKO, donde el personaje ocupa 50-70% del cuadro
(regla 2 de §15). Para acercarse de verdad al efecto haría falta un personaje grande en primer
plano, que hoy solo existe en `collage` (la mascota) y no en `mundo`.

---

## §16 EL FORMATO DEFINITIVO: "objeto en pantalla" (2026-11-28)

Reemplaza a TODOS los anteriores: `ReelMundo`, `ReelCollage`, `ReelDuelo`, `ReelEscenaReal`,
`ReelPixel` (isométrico) y `ReelLateral` (pixel art de lado).
Motor: `src/ReelObjetos.tsx` + `src/objetos/piezas.tsx` (los objetos) + `src/objetos/elector.tsx`
(qué objeto le toca a cada frase). Render por el pipeline normal (`REEL_MOTOR=ReelObjetos`) o a
mano con `python3 redes/generar_reel_objetos.py <capitulo>`.

### Por qué murieron los seis anteriores
Todos dibujaban personas, y ahí está el techo: **la gente dibujada con código no llega a la
calidad de una referencia dibujada a mano**, y se intentó cinco veces (vectorial, mundo, collage,
duelo, escena real, pixel isométrico, pixel lateral). El isométrico además tenía un fallo de
construcción: el pintor ordenaba por la esquina trasera del mueble (`i + j`), así que los
personajes caminaban por encima de las mesas.

El dato que destrabó todo: mirando los reels que Raymond tiene guardados
(`contexto/referencias_video`, grabación de las 1.03 p.m.), **la mayoría no tiene personajes**.
El estilo que más se repite es el de `@algoncyx.labs` (EP.x/56): un objeto en el centro,
tipografía arriba y etiquetas de interfaz.

### Las reglas (medidas sobre el tramo 150-200 s de esa grabación)
1. **Fondo negro y UN acento por nicho.** Nunca dos. La tabla vive en `elector.tsx`
   (`ACENTO_NICHO`): confección amarillo, espacios azul, catálogo verde, agencias naranja,
   inmobiliario morado, cocinas cian, citas rojo, mayoristas lima.
2. **El subtítulo va ARRIBA**, con la palabra que suena en caja del acento. Antes iba abajo a
   300 px del borde, o sea DEBAJO de los botones de Instagram.
3. **Un objeto por frase, y los objetos se acumulan** en vez de reemplazarse.
4. **Cada objeto lleva su etiqueta** en monoespaciada mayúscula. El dato va en la etiqueta,
   nunca dentro de una frase larga.
5. **Badge `EP.xx/60` arriba-izquierda y arroba arriba-derecha**, fijos todo el reel.
6. **Zonas seguras**: 230 px arriba, 400 abajo.
7. **La tarjeta de marca es la MARCA**: logo real (`panel/assets/icono-512.png`), "EL SOCIO" y
   la arroba. Sin número de episodio, sin título de capítulo, sin cifras, sin "link en bio".

### Por qué este sí se automatiza
El elector (`elector.tsx`) lee cada frase del guion, la compara contra una tabla de pistas y
decide qué objeto se ve: notas de voz, bandeja sin responder, foto borrosa, ficha técnica,
agenda, plano, cuadrícula de prendas, lista de precios tachados, ventana de aplicación, regla
mal marcada o botón. La última frase siempre recibe el objeto que RESUELVE, por nicho. Nunca
repite objeto en dos frases seguidas; si no hay alternativa, lo muestra en otro estado (la
cuadrícula con fallas, la agenda llena, el cuarto amoblado) y ese cambio de estado es el relato.

Resultado: cualquier guion que escriba el cerebro produce un reel coherente, con las zonas
seguras y la paleta garantizadas por construcción y no por el pulso de nadie.

### Cómo se itera sin esperar el render
`npx remotion still ContactoObjetos hoja.png` saca todas las escenas del capítulo en una imagen
(25 s). Con `--props='{"capitulos":["taller","obra",...]}'` saca una escena de cada nicho, que es
como se revisa de un vistazo que ninguno se vea igual que otro.

---

## §17 EL MOTOR QUE MANDA: `ReelSocio` + plan de 6 ejes (2026-11-28, tarde)

§16 ("objeto en pantalla") sigue siendo una estética válida, pero como **motor** falló por dos
motivos que Raymond señaló el mismo día: *"todos los reels salen iguales (solo cambia el nicho)
y la animación no coincide con lo que dice la voz"*. Las dos cosas tenían la misma causa.

### Lo que estaba mal (y por qué no era un problema de guion)
1. **Toda la variación estaba indexada por nicho.** `objetos/elector.tsx` tenía `APERTURA_NICHO`,
   `REPERTORIO_NICHO`, `DISPOSICION_NICHO`, `ACENTO_NICHO`, `SOLUCION_NICHO`. El único eje capaz
   de cambiar entre dos reels era justo el que la regla dice que **no cuenta**.
2. **El visual se adivinaba con expresiones regulares** sobre la frase ya escrita (`PISTAS`). Por
   eso "el pedido se cae ahí, no en el precio" sacaba una lista de precios: la palabra estaba, el
   sentido era el contrario. Y sin coincidencias rotaba por el repertorio: un objeto al azar.
3. **Una sola animación para todo**: opacidad + escala 0,34 s y flotación de seno. Daba igual que
   la frase dijera "volvió el lote completo" o "la agenda se llena sola".
4. El karaoke repartía el tiempo entre palabras por partes iguales y acababa resaltando "en",
   "por", "la". En las hojas de contacto se leía como un error de render.

### Lo que manda ahora
- **El guion trae el visual escrito**: `src/socio/guiones.json`, un bloque por frase con
  `{voz, ve, anim, marca}` — exactamente el Paso 4 de la skill `reel-del-socio`. Si un bloque no
  tiene qué mostrar **se reescribe la frase**; no hay nada que adivinar.
- **El `plan` de 6 ejes** (estructura, narrador, gancho, visual, ritmo, cierre) decide el cromo
  (`socio/cromo.tsx`: fondo, dónde va el subtítulo, rótulo) y el cierre. Mínimo 3 cambian entre
  un reel y el anterior; **el nicho no es un eje**. Lo vigila `scripts/reel_plan.py` + `reels_log.md`.
- **Verbos de animación** (`socio/anim.ts`): `cuenta` solo sobre un número, `tacha` sobre algo que
  se desmiente, `apila` sobre algo que se acumula, `barre`, `empuja`, `parte`, `cae`, `golpe`, `late`.
- **El tiempo lo sigue mandando la voz** (`voice_engine.py --reel-props`). Cada bloque dura lo que
  dura su frase medida sobre el audio real.
- **El énfasis del subtítulo lo escribe el guion** (`marca`), como tramo contiguo y en una sola caja.

### Cómo se revisa (nunca renderizar a ciegas: 30 min por reel en este Mac)
```bash
cd redes/video-logo && npx remotion still ContactoSocio /tmp/hoja.png \
  --props='{"clave":"demo"}' \
  --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --gl=swiftshader
```
Y antes de nada: `python3 scripts/reel_plan.py --revisar` (escenas vacías, "link en bio", guarda de
precios sobre voz **y** sobre lo que se lee en pantalla, y las dos reglas anti-repetición).

---

## §18 LA PIEL: de qué MATERIAL está hecho cada reel (2026-11-29)

§17 arregló el **esqueleto**: el motor `ReelSocio` + un plan de 6 ejes que decide estructura,
narrador, gancho, visual, ritmo y cierre. Eso funciona y no se toca. Pero Raymond volvió a
mirar los seis reels aprobados y seguían pareciéndose, y esta vez el motivo era otro.

### Lo que NO cambiaba en los seis

Una sola tipografía · el mismo subtítulo (texto blanco + palabra marcada en caja de acento +
rayita de avance; solo cambiaba de sitio) · la misma esquina `● RÓTULO … @elsociotuia` · negro
con un acento (cambiaba el color, no la lógica) · **todos los objetos del mismo material**
(vector plano, mismo gris, mismo borde) · la misma tarjeta final · **la misma voz a la misma
velocidad**.

Dicho corto: los seis tenían distinto guion y el mismo cuerpo.

### La pista la dio él sin buscarla

De los seis reels, las dos cosas que RESALTAN son la foto borrosa y el pedido escrito a mano.
Resaltan porque están dibujadas en otro material. Eso deja de ser un accidente y pasa a ser la
regla: **cada formato es un objeto físico distinto.**

| Formato | Es, literalmente | Material | Tipografía | Esquina |
|---|---|---|---|---|
| `primera` | una nota escrita a máquina | papel crema, veta, hoja girada −1,1° | American Typewriter | sello de goma |
| `errores` | un bloc de taller | papel ocre, renglones, margen rojo | Marker Felt | **ninguna** |
| `caso` | una copia de laboratorio | plancha fotográfica + grano + margen crema | Didot | pie de foto abajo |
| `pregunta` | un retrato a contraluz | plancha fotográfica fría, sin margen | Baskerville cursiva | **ninguna** |
| `b2b` | una hoja de especificación | trazo de un pelo, cruces de registro, cotas | Helvetica Neue + mono | rótulo |
| `mito` | una corrección en tinta roja | el mismo trazo técnico, filete vino | Gill Sans + mono | sello |
| `comparativo` | un cartel de imprenta | tinta plana + desfase de registro de 11 px | Futura | rótulo |
| `demo` | una pantalla encendida | bisel, cristal, línea de barrido | del sistema + mono | rótulo |

Vive en `src/socio/piel.tsx`. Lo aplica `ReelSocio` (`Plancha`, `Esquina`), lo consumen las
vistas (`socio/vistas.tsx`) y la tarjeta final (`socio/cromo.tsx`).

### Por qué la piel cuelga del FORMATO y no del eje `visual`

El cromo (fondo, dónde va el subtítulo, qué tamaño) ya cuelga del eje `visual`. Si la piel
colgara del mismo eje, los dos cambiarían a la vez y habría **seis** aspectos posibles en
total. Colgando del formato son **8 × 6 = 48**, y el formato ya tiene cuota propia en
`scripts/reel_plan.py` (`_cuota`: ventana de 12, tope de 2), así que el material rota solo.
Además es coherente con el contenido: el confesional ES una nota, el caso ES una página de
revista. El material no decora el formato, lo nombra. El nicho sigue sin pintar nada más que
el color de acento.

### Tres trampas que ya costaron una pasada de hojas de contacto

1. **El filtro de material invierte la luminancia** (`invert(1) hue-rotate(180deg)`): convierte
   un vector pensado para fondo negro en tinta sobre papel sin redibujarlo. Pero **no se aplica
   a lo que ya está escrito en tinta** (la palabra gigante, la cifra, el sello: `esVistaDeTexto`)
   ni a las tres piezas que ya son de otro material (`lista`, `pedido`, `foto`:
   `tieneMaterialPropio`) — el pedido a mano salía como una losa negra sobre el papel amarillo.
2. **Las vistas no pueden llevar su ancho clavado.** Llevaban 900 / 920 / 960 px fijos; dentro
   de una plancha de 968 px con relleno, el contenido se salía y `overflow: hidden` lo
   recortaba ("Carpintero A" aparecía cortado por la izquierda). El ancho lo reparte quien
   dibuja la plancha: `anchoDeContenido(piel, enPlancha)`.
3. **El acento del nicho hay que corregirlo sobre soporte claro.** Los ocho acentos están
   elegidos para brillar sobre `#08080b`; el amarillo `#e8c33a` sobre crema desaparece.
   `acentoEn(piel, acento)` lo oscurece — pero solo para el texto nativo, porque lo que pasa
   por el filtro ya se corrige solo.

### La velocidad de voz: el eje `ritmo` por fin suena

Hasta esta sesión `rapido`, `medio` y `pausado` decidían el cromo y la duración estimada del
cuadro, y se locutaban **exactamente igual**. Ahora (`voice_engine.DELTAS_RATE_RITMO` y
`FACTOR_PAUSA_RITMO`) mueven dos palancas, porque una sola no se oye: la tasa de palabra
(+9 / 0 / −8 puntos sobre `VOICE_RATE`) y la respiración entre fases (×0,72 / ×1 / ×1,34). Un
locutor rápido no solo habla rápido: respira menos.

La dinámica de cuatro tiempos de §17 sigue montada encima, así que un reel `pausado` todavía
acelera en el desarrollo y frena en el cierre; simplemente vive más abajo. Ninguna fase se
solapa entre ritmos y ninguna llega a los topes de `ajustar_rate_relativo`
(`scripts/test_autonomous_brain.py::test_el_eje_ritmo_cambia_de_verdad_la_voz`).

**No es gusto, hay un dato**: de las cuatro piezas con insights reales, la de 16 s retuvo el
53 % y la de 23,5 s el 27 % — y esa fue la única con 0 guardados y 0 compartidos. El ritmo no
es decoración, es retención. (Cuatro piezas a 24 h no son muestra para decidir nada: el motor
de aprendizaje sigue apagado a propósito, ver `ciclo-insights.md` §5.)

### Cómo se revisa, y cómo se re-renderiza sin romper la cola

```bash
cd redes/video-logo && npx remotion still ContactoSocio ../hojas/piel_<clave>.png \
  --props='{"clave":"<clave>"}' \
  --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --gl=swiftshader
```

Para volver a renderizar un reel **que ya está en la cola**, nunca `generar_reel_socio.py`
(escribiría una entrada duplicada en `reels_log.md` y pisaría el mp4 que el orquestador está a
punto de publicar). Se usa:

```bash
python3 scripts/repiel_reels.py errores caso comparativo
```

Renderiza a un nombre temporal y solo pisa el definitivo al final, de un golpe, y únicamente si
la pieza sigue en estado `generado`.

### §18 bis — La piel tiene que llegar al OBJETO, no solo al marco

Raymond, viendo los reels ya con piel: *"mejoraron mucho pero siento que se puede mejorar"*, y
acto seguido el diagnóstico exacto: *"¿se le podría agregar aún más detalle? en el del carpintero
que se vea el dibujo a mano y en el B que se vea como un plano hecho"*.

Tenía razón y el fallo se veía solo al mirar un fotograma a tamaño real: la voz decía **"los puse
todos en el mismo plano, con la misma luz"** y en pantalla había **nueve cuadrados blancos**. El
papel, la plancha fotográfica y el cartel impreso estaban preciosos — y dentro seguía habiendo
cajas genéricas. La piel llegaba al marco y se paraba ahí.

**Regla nueva: si la voz nombra una cosa concreta, esa cosa se dibuja.** Un rectángulo redondeado
no es un producto, y una caja con líneas rectas no es un plano.

#### Lo que se construyó

- **`socio/trazo.ts`** — convierte una geometría exacta en línea a pulso. La diferencia entre un
  boceto y un plano no es el contenido, es el **trazo**: temblor, esquinas que se pasan, y dos
  pasadas porque nadie acierta a la primera. Es determinista (la semilla manda): una línea que
  tiemble distinta en cada frame se vería como ruido de video, no como un dibujo. Sin librerías
  (`rough.js` son sesenta líneas y una dependencia nueva en un render de 25 min sale cara).
- **`socio/croquis.tsx`** — la **misma cocina** (una sola tabla de coordenadas, `G`) en dos
  acabados: `bocetoCocina` y `planoCocina`. Que la geometría sea la misma es el punto entero: si
  fueran dos cocinas distintas el reel diría "dos cosas distintas", y lo que tiene que decir es
  "lo mismo, enseñado de dos maneras, y una te ahorra rehacer la puerta".
- **`SiluetaProducto`** en `objetos/piezas.tsx` — nueve productos reconocibles (silla, lámpara,
  taza, bolso, zapato, botella, maceta, marco, cojín) para la galería del catálogo. Siluetas
  **simples a propósito**: a 60 px de lado, una silla con detalle es una mancha.

#### Dos cosas que costaron una pasada de hojas de contacto

1. **Un dibujo se diseña para el tamaño en que se va a ver, no para el lienzo.** Dentro de un
   `partido` cada columna mide ~376 px de los 1080: el cajetín de tres líneas, los cuatro fuegos
   y las sub-cotas se fundían en una mancha gris y el plano dejaba de distinguirse del boceto —
   que es lo ÚNICO que ese par de piezas tiene que conseguir. Por debajo de 480 px el croquis
   **recorta el encuadre** sobre la cocina y se queda solo con lo que se lee.
2. **"Más recto" no basta para que algo se vea terminado.** La primera versión del lado B era un
   dibujo de líneas limpio, y de lejos los dos lados se leían igual: los dos eran dibujos. Lo que
   hace que algo parezca acabado es el **valor**, no el color: superficies rellenas en cuatro
   tonos de la misma tinta, sombra proyectada bajo los muebles altos y reflejo en el suelo. Sin
   meter un tono nuevo en la paleta — importante, porque la piel de cartel impreso le da la vuelta
   a la luminancia y un color inventado sale por donde no se espera.

### §18 ter — Las tres cosas que seguían iguales (2026-11-29, noche)

Con la piel puesta y los objetos dibujados, Raymond: *"mejoraron mucho pero siento que se puede
mejorar"*. Lo que quedaba eran tres cosas, y las tres eran la misma: **el cuadro se repartía
siempre igual**.

#### 1. El subtítulo era uno solo

Texto blanco centrado, una palabra metida en caja de acento, rayita de avance. Cambiarle la
familia tipográfica no arregló nada: **la mecánica es lo que el ojo reconoce**, y la mecánica
era una. Ahora hay ocho, una por formato (`socio/subtitulo.tsx`), y **ninguna es una caja de
color**:

| Mecanismo | Cómo marca | Formato |
|---|---|---|
| `subrayado` | trazo de lápiz por debajo | primera (nota a máquina) |
| `circulo` | rodeado a mano, como quien señala | errores (bloc de taller) |
| `sumario` | antetítulo con folio, filete y cursiva | caso (revista) |
| `cita` | cursiva con la marca en **redonda** | pregunta (libro) |
| `barra` | franja con índice y bloques de avance | b2b (especificación) |
| `tachado` | corregido encima, en rojo | mito (corrección) |
| `banda` | tinta plana con la marca **calada** | comparativo (cartel) |
| `pildora` | subtítulo de video con barrido | demo (pantalla) |

El trazo del subrayado, del círculo y del tachado sale del mismo motor que el boceto de la
cocina (`socio/trazo.ts`): es la misma mano.

#### 2. Había una sola maquetación

Banda de texto arriba o abajo, objeto centrado flotando. Seis disposiciones reales, por el eje
`visual` (`LUGAR` en `socio/cromo.tsx`): `centro`, `pleno`, `sangre` (el objeto llega a los
bordes), `apilado` (todo colgando de un margen, con folio y filete), `desplazado` (el objeto se
sale por la izquierda) y `apaisado`.

**El objeto puede salirse del cuadro; el texto no.** Y nunca por la derecha: ahí está la
botonera de Instagram. Por eso las pieles con soporte propio (papel, bloc, cartel) tienen su
propio juego de sitios (`soporte`): llevan el texto escrito encima, así que la hoja se
**estrecha** para poder moverse dentro del cuadro en vez de salirse de él.

#### 3. Sobraba negro

Tres causas y tres arreglos:

- **El objeto no sabía cuánto hueco tenía.** Cada composición trae su `escala` y su `origen`, en
  `transform: scale` (no en la propiedad suelta `scale`, que no crea bloque contenedor y
  desanclaba los `position: absolute` de dentro). Ojo: hay que **acotar** el ancho resultante —
  968 px por 1,16 son 1123 sobre un lienzo de 1080 y la hoja salía cortada por los dos lados,
  que no se lee como una decisión sino como un fallo. Solo `sangre` desborda a propósito, y aun
  así con el escalado justo para que no se coma el texto de dentro.
- **El texto flotaba fuera del soporte.** Un reel que durante veinte segundos es una hoja de
  papel no puede tener la frase en un rectángulo negro por debajo de la hoja: se lee como la
  foto de un papel con un pie, no como un papel escrito. Con soporte propio, el subtítulo va
  **dentro** de la plancha (y fuera del div filtrado, que si no el filtro de material lo
  invertiría).
- **Nada tocaba el suelo.** Una banda baja con el acento muy rebajado, para que el objeto se
  apoye en algo en vez de flotar. Es la regla §3.5 que ya teníamos escrita ("un solo mundo,
  nunca un fondo vacío") y que estábamos incumpliendo en los seis reels.

### §18 quater — El movimiento (2026-11-29, madrugada)

Raymond: *"¿algo más que podamos arreglarle para que sean más dinámicos y únicos los videos y la
animación?"*. Sí: la animación era el único eje sin tocar, y el diagnóstico salió de medir los
seis reels contra **nuestra propia guía §1**, que no es opinión — son los números que sacamos de
las referencias que él eligió.

| Reel | s/bloque | §1: nada quieto más de 3 s |
|---|---|---|
| primera | 2,2 s | ✓ |
| caso | 2,7 s | ✓ |
| errores · demo | 3,5 s | ✗ |
| comparativo | 4,0 s | ✗ |
| b2b | 4,5 s | ✗ |

Cuatro de seis lo incumplían, y eran justo los lentos.

#### Lo que se construyó

**El movimiento es ahora DOS CAPAS que se componen, más una deriva.**

- **La entrada la manda el MATERIAL** (`Movimiento` en la piel del formato) — era el último
  sitio donde la piel no había llegado: una hoja, una pantalla y un cartel entraban todos con
  la misma opacidad y los mismos 48 px. Ahora: `asienta` (papel: cae poco, llega girada y se
  endereza), `revela` (copia fotográfica: solo densidad), `traza` (plano: se dibuja de
  izquierda a derecha, como un plotter), `estampa` (cartel: la prensa, llega de golpe y
  rebota), `desliza` (pantalla: empuja desde abajo).
- **El comportamiento lo manda el VERBO del guion**: qué pasa durante la frase. No cambia.
- **La deriva** no para nunca: 7-14 px y un 1,5% de acercamiento repartidos en todo el bloque,
  con la dirección sacada de la semilla del bloque para que dos planos seguidos no deriven
  hacia el mismo sitio. Si se nota como un efecto, está mal: es lo que separa "hay una cámara"
  de "hay una diapositiva", y no mete un solo elemento nuevo en pantalla.

**Tres latidos por bloque, en vez de uno.** (1) el objeto llega a la manera de su material,
(2) el trazo de la marca se dibuja **cuando la voz llega a esa palabra** —estimado por
caracteres sobre la duración real del bloque, que `voice_engine` mide sobre el audio—, y (3) la
etiqueta **aterriza después**, al 46%: primero se ve la cosa, después se nombra. Con eso, un
bloque de 4,5 s pasa de un cambio visual a tres, uno cada segundo y pico.

**La frase entra palabra por palabra.** Guía §1: *"la frase no aparece de golpe, entra palabra
por palabra en medio segundo"* (9-18 frames). Lo teníamos escrito y no lo hacíamos. La ráfaga
dura **0,45 s en todos los bloques** —no un porcentaje—, o en uno de 4,5 s la frase tardaría más
de un segundo en acabar de aparecer. Lo mismo vale para la entrada del objeto.

#### Cuatro cosas que costaron una pasada

1. **Las tres capas no se pueden devolver como tres objetos de estilo.** `translate`, `scale` y
   `rotate` son propiedades sueltas: la última pisa a las anteriores. Se suman en números y se
   componen al final.
2. **Si el verbo dice una dirección, manda el verbo.** Un `cae` (entra desde arriba) sobre una
   piel de pantalla (desliza desde abajo) se cancelaba solo y la cosa entraba desde ningún
   sitio.
3. **Una caja no parte de línea.** El tramo marcado va en UNA entrada solo para los tres
   mecanismos que dibujan un trazo encima; en los otros cinco, una marca de cinco palabras era
   una caja de 700 px que se salía del cartel.
4. **El calado no se hace con una caja por palabra.** Cinco recuadros seguidos con hueco entre
   ellos se leen como cinco fallos. Se hace con el color del papel sobre la tinta, sin caja —
   que es como se hace de verdad.

#### Cómo se revisa la animación sin renderizar

La hoja de contacto toma cada bloque al 78%, donde todo está ya asentado y la animación **ya
pasó**. Por eso `ContactoSocio` acepta `instante`:

```bash
npx remotion still ContactoSocio /tmp/t.png --props='{"clave":"b2b","instante":0.14}' ...
```

`0.12`-`0.15` para ver las entradas, `0.5` para el latido de en medio, por defecto `0.78` para
revisar que la escena coincide con la frase.

---

## §19 EL LARGO NO LO DECIDE EL RITMO (2026-11-30)

El eje `ritmo` se oye desde el 29-nov (`voice_engine.DELTAS_RATE_RITMO`: tasa de palabra y
respiración). Pero eso son ±13 %. **Lo que decide cuánto dura un reel es el número de palabras**,
y hasta hoy eso no lo regulaba nadie: el único límite era `content_manager.MAX_BLOQUES = 8` y el
modelo lo saturaba siempre. Los seis primeros guiones salieron **todos con 8 bloques** y entre 59
y 113 palabras — de 19,8 s a 38,6 s.

Medido sobre esos seis (palabras ÷ duración real del mp3): `rapido` ≈ 3,62 pal/s · `medio` ≈ 3,27
· `pausado` ≈ 3,18.

**La regla nueva: `ritmo` cambia la DENSIDAD, no el largo.** Los tres aterrizan en la misma
ventana corta y lo que cambia es cuántas frases caben dentro: rápido son muchas frases apretadas,
pausado son pocas con aire y más peso cada una.

| ritmo | bloques (+ gancho) | palabras totales | ~segundos |
|---|---|---|---|
| rapido | 5 a 6 (6-7 frases) | 60 a 72 | 17-20 s |
| medio | 4 a 5 (5-6 frases) | 52 a 64 | 16-20 s |
| pausado | 3 a 4 (4-5 frases) | 44 a 56 | 14-18 s |

**Por qué el presupuesto NO crece con el ritmo** (el prompt pedía justo lo contrario: *"pausado =
35-45 s, 7 a 8 bloques, frases más largas"*): si creciera, un `pausado` sería lento **y** largo —
las dos cosas se suman— y un tercio de los reels viviría en 35-42 s. La única señal de retención
real que hay dice que ahí se muere: **16 s retuvo el 53 % y 23,5 s el 27 %**, y ésa fue la única
pieza con 0 guardados y 0 compartidos.

**Dos números, no uno** (`scripts/reel_plan.py`):
- La **horquilla** (`PRESUPUESTO_RITMO`) es el objetivo de estilo y es lo que va en el prompt.
- La **pared** (`pared()`, derivada de `TECHO_SEGUNDOS = 22` y los pal/s medidos) es donde se
  rechaza la pieza. Un modelo que pide 72 palabras y escribe 74 no puede costar un día sin
  contenido: solo hay 2 reintentos. Lo que se tira es lo que de verdad está largo.

Se rechaza, no se recorta: el **último bloque es el cierre hablado** del reel, así que truncar
dejaría la pieza sin cierre. Y va en código (`revisar_presupuesto`, llamado desde
`content_brain._validar_propuesta` y desde `reel_plan.revisar_guion`) y no en el prompt: el prompt
viejo es exactamente la prueba de que una instrucción se diluye.

**Los guiones que ya están en `reels_log.md` no se tocan.** `revisar_guion` se salta el
presupuesto si el guion ya está registrado: es una pieza ya locutada y renderizada (en cola o
publicada), rechazarla no la acorta y solo bloquearía un `repiel_reels.py` que es seguro. Los
cuatro de la cola (25 demo, 27 comparativo, 28 caso, 29 errores) salen como están, por decisión
de Raymond el 30-nov. La regla aplica desde el reel #30.

---

## §20 EL MOTOR TIENE QUE SABER DIBUJAR LO QUE LA VOZ NOMBRA (2026-11-30)

§18 bis dejó escrita la regla —*"si la voz nombra una cosa concreta, esa cosa se dibuja"*— y la
aplicó a la cocina. Lo que no hizo fue repasar el resto del repertorio. Al escribir los guiones
de `mito` y `pregunta`, los dos primeros formatos que nunca se habían renderizado, el fallo
volvió con otra cara: la voz decía *"lo amoblo"* y en pantalla había **cuatro rectángulos de
colores** (`AntesDespues`). Exactamente el mismo fallo, en la pieza de al lado.

Raymond, viendo la hoja de contacto: *"enséñale al motor a dibujar, siento que eso puede ser lo
principal"*. Tenía razón en el orden: el guion no se puede arreglar si el motor no sabe dibujar.

### Lo que se construyó: `socio/habitacion.tsx`

La misma habitación, vacía y amoblada, con la misma receta que el croquis de la cocina: **una
sola geometría, dos lecturas**. Si fueran dos habitaciones distintas el reel diría "dos sitios",
y lo que tiene que decir es "el mismo sitio, y uno de los dos se deja imaginar".

Perspectiva de un punto construida con **dos funciones**, `piso(u, t)` y `subir(h, t)`, no a
ojo: los muebles se colocan en coordenadas de PLANTA y la perspectiva los sitúa sola. Poner
cada mueble en coordenadas de pantalla a mano es como se consigue que una silla flote.

### Tres cosas que costaron tres pasadas de hoja de contacto

1. **Un volumen translúcido no es un mueble, es una caja de cristal.** La primera versión tenía
   los rellenos entre 0,13 y 0,34: se veían las aristas de la cara de atrás a través del sofá y
   el cuarto amoblado se leía como un armazón de vidrio. No era falta de dibujo — era que
   **ningún plano tapaba**. Tapa 0,88 · frente ×0,72 · costado ×0,46: tres valores de la misma
   tinta, que es lo mismo que ya había aprendido el plano de la cocina.
2. **Lo que importa tiene que ser lo más marcado del cuadro.** Las paredes tenían casi el mismo
   valor que los muebles. Se APAGÓ el cuarto (paredes a 0,03-0,07, aristas a 0,3) para que lo
   que se mete dentro resalte. Un cuarto vacío con las esquinas muy marcadas se come a su propio
   sofá.
3. **Menos cosas y que se lean.** La planta de la esquina quedaba detrás de la lámpara y solo
   metía ruido; fuera. Y el respaldo del sofá subió de 52 a 84: con 52 la silueta se leía como
   un banco, y lo que hace reconocible un sofá de un vistazo es que el respaldo sea claramente
   más alto que los brazos.

### Y la maquetación: el objeto se sale, el texto NO (otra vez)

La regla de §18 ter estaba escrita y se incumplía en dos sitios, los dos sacados por la misma
hoja de contacto. Los dos solo se disparan con `visual: objeto` (composición `desplazado`) sobre
una piel **sin soporte propio** —foto, técnico, pantalla—, que son 5 de los 8 formatos; por eso
no había salido antes: el único reel con ese eje era el del bloc de taller, que sí tiene hoja.

- **La etiqueta del objeto viaja dentro de la plancha**, así que se iba del cuadro con ella: se
  leía «LICS, NINGUNA VISITA». Una etiqueta es texto. `desplazado` sangra ahora 92 px en vez de
  150, con lo que la etiqueta cabe entera aunque gaste los 22 caracteres del vocabulario.
- **El objeto pisaba el subtítulo**, y el subtítulo no se puede bajar para hacerle sitio: por
  debajo de `SEGURO.abajo` (400 px) está la botonera de Instagram. Lo que se mueve es el objeto
  (de 610 a 392).
- **Una vista de texto no es un objeto**: no se desplaza ni se agranda. `LUGAR.texto` le da su
  propio sitio centrado cuando la composición saca el objeto por el borde — si no, una palabra
  gigante se salía por la izquierda y se leía «engañar» sin la primera letra.

### Lo que la pieza recibe ahora

`PIEZA` pasó de `(acento)` a `(acento, ancho)`. Las piezas llevaban el ancho clavado (760 px) y
dentro de una plancha de 744 se recortaban por los dos lados, mientras que en `pleno` sobraban
90 px que nadie usaba. Es la trampa 2 de §18, que estaba arreglada para las vistas y no para las
piezas. Las que no saben dibujarse a otro tamaño ignoran el segundo argumento.

### Lo que esto deja escrito para la próxima

El repertorio visual es el cuello de botella, no el plan — la skill ya lo decía. Al escribir
`pregunta` NO había ningún objeto libre: `ficha` y `regla` salieron en el #24, `galeria` en el
#28, `pedido` en el #29 y la cocina se la acababa de llevar el `mito`. Un formato nuevo no se
puede escribir sin mirar antes qué objetos quedan, y si no queda ninguno **lo que toca es
dibujar uno**, no reciclar el de hace dos reels.

### §20 bis — El libro y la prenda, y lo que ya no costó tres pasadas

Los dos mejores casos del banco pedían objetos que el motor no sabía dibujar: el libro
publicado en cuatro idiomas y la prenda de la que habla una ficha técnica. Se contaban con
`ficha`, `galeria` y `grid` — funcionaba, pero no era lo que la frase nombra.

`socio/producto.tsx`: `libro`, `libroSerie`, `gorra` y `prenda`. Con la receta de §20 aplicada
**desde el primer trazo**, no después de tres pasadas: planos que tapan, tres valores de la
misma tinta (cara `0,82` · costado `0,46` · canto `0,62`) y pocas cosas.

- **`libroSerie` es EL MISMO libro cuatro veces**, no cuatro libros. Mismo alto, misma faja,
  el de delante a pleno valor y los de atrás cayendo. Es la misma regla de la cocina y de la
  habitación: cuatro objetos distintos dirían "cuatro cosas", y lo que el caso cuenta es "el
  mismo, en cuatro idiomas".
- **El canto de las hojas va a la DERECHA, no arriba.** La primera versión lo puso arriba y del
  ancho entero de la portada: el libro se leía como una caja de cartón. Lo que identifica un
  libro de pie en tres cuartos con el lomo a la izquierda es el bloque de páginas asomando por
  el lado contrario.
- **La gorra y la camiseta van LISAS**, y eso no es pereza de dibujo. El caso de VBLON tiene
  permiso para decir el nombre y su diseño está en la lista `prohibido`: el reel cuenta que la
  ficha existe y para qué sirve, nunca qué dice ni cómo es la prenda. Un estampado dibujado
  aquí se saltaría ese freno sin que nadie se diera cuenta.
- Las costuras de la prenda en acento y a trazos **gruesos**: con 2 px no se veían, y son la
  mitad del sentido de esa pieza — separan "una camiseta" de "una camiseta que alguien tiene
  que fabricar".

### §20 ter — Veintiséis objetos de golpe, y las cuatro reglas que ya no cuestan tres pasadas

§20 dejó escrito que el repertorio visual es el cuello de botella y no el plan. Esta sesión lo
atacó entero: tres nichos que no tenían **ni un solo objeto propio** (video, restaurantes y
bares, herramientas internas) y un fondo de armario para el nicho que venga.

- `socio/rodaje.tsx` — cámara, claqueta, `montaje`/`montajeOk`, pantallaReel.
- `socio/mesa.tsx` — `plato`/`platoOk`, mesaPuesta, taza, barra.
- `socio/oficina.tsx` — `carpetas`/`carpetasOk`, archivador, tablero, caja.
- `socio/lugares.tsx` — casa, edificio, `local`/`localLleno`, mapaPunto.
- `socio/cosas.tsx` — carro, perro, gato, teléfono, reloj, persona.

**Cinco pares con dos lecturas**, que es lo que mejor ha funcionado desde la cocina: los
mismos cinco clips tirados y cuadrados, el mismo plato con los mismos tres elementos servido
y emplatado, las mismas cinco carpetas en montón y en fila, el mismo local un martes y otro
martes. Dos objetos distintos dicen "dos cosas"; la misma geometría dice "lo mismo, y una de
las dos te ahorra el problema".

La receta de §20 (planos que tapan · cara 0,82 / costado 0,46 / canto 0,62 · lo importante es
lo más marcado · pocas cosas) se aplicó desde el primer trazo y aguantó: de veintiséis piezas,
solo seis necesitaron una segunda pasada. Lo que falló fue siempre otra cosa:

1. **Cinco superficies claras pegadas no son cinco objetos, son un muro.** Las carpetas de
   pie, rectas y juntas, se leían como una valla. Lo que las devuelve a ser objetos es que
   estén TODAS inclinadas igual y apoyadas en una guía: el ojo lee el canto de cada una.
2. **Dentro de una superficie clara no se puede dibujar en claro.** La esfera del reloj se
   rellenó a 0,9 y encima fueron las marcas en la misma tinta a 0,26: sobre un fondo ya claro
   bajar la opacidad no oscurece nada, así que quedó un plato blanco con una raya. Esto se
   dibuja **en claro sobre transparente**: el detalle se recorta contra lo OSCURO, así que la
   esfera va casi vacía y el aro lleva todo el valor. Es la regla 3 vista del revés.
3. **Un contorno largo que da la vuelta al animal entero no controla nada.** El perro salió de
   un solo `path` y el cuello y el lomo venían de la misma curva: se leía como una vaca con la
   cabeza torcida. En piezas separadas —cuerpo horizontal, cabeza más arriba, cuatro patas—
   cada trozo se corrige solo.
4. **Una silueta de animal se reconoce por tres rasgos, y hay que elegirlos.** Perro: oreja
   caída, hocico largo, cuerpo horizontal. Gato: orejas de punta, cuerpo vertical sentado,
   cola barriendo el suelo **por delante** de las patas (enroscada hacia arriba por detrás
   parecía el asa de una taza).

Y la nota de la cola del local: las siluetas caían encima de la puerta, que es la nota de
acento, y salían recortadas en azul. **Una figura se pone contra el valor neutro**, nunca
contra la única mancha de color del cuadro.

Sobre las personas: siguen descartados los formatos con personaje —§20— porque un personaje
que ACTÚA no se consigue con código. Una silueta que ESTÁ (de pie, en fila) sí: sin cara, sin
gesto y sin animación propia. `persona` y la cola de `localLleno` son eso.

Y lo de siempre: la gorra, la camiseta y el rótulo del local van **lisos**. Ningún objeto
lleva el diseño de un cliente, ni dicho ni quemado en pantalla.

## §21 EL MODO CINE: UNA LUZ, UN CÁLIDO, Y LA CÁMARA NUNCA QUIETA (2026-11-30)

Viene de una pregunta de Raymond que parecía de dibujo y era de dirección: *"¿podrías
enseñarle a Lui a dibujar más detallado? con textura, sombras, colores? que parezca más
real"*, y después seis referencias y el criterio que lo decidió todo: ***"el que lo haga ver
mejor y más HD, más netflix"***.

### Las tres vías que se probaron, y por qué ganó la tercera

Se dibujaron **la misma taza y la misma casa** en tres acabados, para decidir mirando:

| Vía | Qué es | Veredicto |
|---|---|---|
| `socio/acabado.tsx` | La pieza de siempre + luz por cara, trama de impresión, sombra difusa y reflejo | Mejora, pero sigue siendo un diagrama bien pintado |
| `socio/color.tsx` | Ilustración plana a color, nivel referencia: contorno de 7 px, silueta orgánica, dos tonos por superficie | Se ve muy bien **y no es lo que se buscaba**: look de app, no de serie |
| `socio/cine.tsx` | Alto contraste, una luz, un cálido, capas | **Gana, y no está cerca** |

El error que había que corregir era mío: di por hecho que "más real" quería decir más color.
Lo que el catálogo de una serie tiene es exactamente lo contrario — **casi nada de color**.

### Las cuatro reglas del modo cine

1. **UNA sola fuente de luz, y que se note de dónde viene.** Todo lo demás cae de ahí.
2. **Paleta de UN color.** Todo en un gris azulado frío y **un único cálido** —la luz
   práctica: las ventanas encendidas, el café devolviendo la luz— que se lleva la atención
   entera. Dos colores peleando es lo que convierte una imagen en infografía.
3. **`RIM LIGHT`**: un filo claro, y solo en el canto que mira al foco. Separa el objeto del
   fondo **sin dibujarle contorno**. Y es lo que hace que se vea nítido: lo que el ojo lee
   como definición es un borde claro pegado a uno oscuro.
4. **Profundidad por capas**: algo delante en negro puro, el tema en medio, el fondo lavado
   por la atmósfera. Una sola capa se ve plana por bien dibujada que esté.

### "Más HD" no se arregla con píxeles

El render ya sale a 1080×1920. Lo que se percibe como nitidez es **contraste local**, no
resolución: la casa en modo cine se ve más definida que la plana con exactamente los mismos
píxeles. Subir la resolución solo sube el tiempo de render.

### El fotograma propio, que resolvió el problema del color de regalo

Las piezas de cine traen **su propio fondo con sus bordes**, como un fotograma. Eso las mete
en `MATERIAL_PROPIO` (`socio/vistas.tsx`), la lista que ya existía para `foto`, `pedido` y
`lista`: **no se tiñen con la piel, se incrustan en ella**. Así desaparece de golpe la pelea
con el `filtroObjeto` que hundía la versión a color — en la piel de cartel la taza menta salía
verde botella con el café rosa salmón.

### La cámara: lo que convierte el dibujo en metraje

Raymond, en la misma frase: *"que junto con la animación podemos hacer un formato fluido como
grabado que parezca con estabilizador y a 60fps"*. Las capas del punto 4 existen para esto.

- **Dolly lento**: acercamiento constante y pequeñísimo. Si se nota, está mal. Lo que tiene
  que notarse es que la imagen **nunca** está quieta, no hacia dónde va.
- **Deriva del operador**: dos senos de periodo que no es múltiplo uno del otro, con amplitud
  de pocos píxeles. Un solo seno se oye como un bucle a los tres segundos. Eso es lo que hace
  un estabilizador de verdad: no quita el movimiento del cuerpo, lo suaviza.
- **PARALLAX**: cada capa multiplica el movimiento por su factor (1,9 lo que está pegado al
  objetivo · 1 el tema · 0,3 el fondo). **Sin esto no hay nada que ganar con haber dibujado en
  capas**: la escena entera se desliza como una postal.
- **La viñeta no se mueve.** Va pegada al objetivo, es el borde del encuadre.

La cámara vive dentro de la pieza (`useCurrentFrame`), no en el motor: así ninguna firma
cambia y la hoja de contacto —que congela un frame— sigue funcionando igual.

### Lo que costó una pasada

**Un objeto a contraluz sigue necesitando SILUETA.** La taza iba del mismo valor que el fondo:
en grande era elegante y a tamaño de columna una mancha, solo se veían el filo de luz y el
café. Se le sube el valor al cuerpo y se le deja en la masa oscura **solo el lado por donde no
entra la luz**. Es la regla 3 de §20 otra vez, disfrazada.

### Dónde NO va el modo cine

En las columnas de un `partido`. Ahí el cuadro mide 376 px, el negro se come el dibujo y lo
que hace falta es silueta limpia en una tinta. El modo cine es para el objeto protagonista —
uno o dos por reel, a pantalla grande.

### §21 bis — El movimiento era de sala, y esto se ve en un feed

Raymond, viendo la primera prueba de movimiento: *"siento que podría ser muchooooo más
agresivo"*. Y después: *"muchas más velocidad como película de acción"*.

Tenía razón las dos veces, y el fallo era de criterio, no de código. Yo había escrito, con
todas las letras, *"si el movimiento se nota, está mal"* — que es **la regla de una sala de
cine**, donde el espectador ya decidió mirar durante dos horas. Un reel vertical compite en
un feed contra el pulgar: ahí **lo que no se mueve no se mira**, y la regla se invierte.

#### Lo que hubo que añadir, y por qué ninguna de las tres sobra

1. **PANEO CON DIRECCIÓN** (`travel`). Antes solo había flotación, y la flotación sola se lee
   como "la imagen respira", no como "alguien está grabando esto". Hace falta que la cámara
   vaya *a algún sitio*.
2. **MICRO-VIBRACIÓN.** Una mano real tiembla **deprisa**, no solo flota. Son los términos de
   alta frecuencia (7-13 Hz, amplitud de 1-2 px) los que separan la cámara en mano de una
   grúa. Más amplitud y es un terremoto de parodia.
3. **MOTION BLUR DIRECCIONAL**, y no es un adorno: sin él, el movimiento rápido se ve **a
   saltos** por muchos fps que tenga, porque cada fotograma es nítido y el ojo los lee de uno
   en uno. Lo que una cámara hace durante la exposición es emborronar en la dirección del
   movimiento, y eso es literalmente lo que el ojo lee como *velocidad*.

   No hace falta renderizar sub-fotogramas, que sería carísimo: la velocidad se sabe restando
   la posición del fotograma anterior, y `feGaussianBlur` acepta desviaciones distintas en X y
   en Y — o sea, un desenfoque **con dirección**. Cuesta un filtro por capa y solo cuando la
   velocidad pasa de medio píxel.

4. **El ROLL se reparte por capa** como todo lo demás. Si el fondo girase lo mismo que el
   primer plano, la escena sería una sola foto inclinándose.

#### El único límite que no es opinión

Por encima de **vigor 9** el parallax 2D **se destapa**: las capas se separan tanto que se ve
el hueco detrás de la de delante, y el roll empieza a marear en vertical. Eso no se arregla
con gusto, se arregla sobredimensionando las capas — y llega un punto en que lo que hace falta
es 3D de verdad, no capas.

### §21 ter — Y se queda como ESTILO ALTERNATIVO, no como el estándar

Raymond, después de ver las tres velocidades: *"si mejor no lo llevemos tan complicado, dame
los 3 ejemplos y lo dejamos como una animación alternativa para tener más estilos para
reels"*.

Es la decisión correcta y conviene dejar escrito por qué, porque la tentación de convertir
las 48 piezas era real:

- **Las piezas planas no estaban rotas.** Funcionan en las ocho pieles, se leen a 376 px
  dentro de un `partido` y son baratas de dibujar. El modo cine no las sustituye: hace otra
  cosa.
- **El modo cine no sirve para todo.** Trae su propio fotograma, así que **no se tiñe con la
  piel** — y la piel es la mitad de la variación del motor. Un reel entero en modo cine
  renuncia a eso a cambio de un plano de película.
- **Y es más caro**: capas, luces prácticas y motion blur por capa. Para una columna de
  comparación es gasto tirado.

**La regla de uso es una sola, y es dura: o todas las piezas de un reel son de la familia
cine, o ninguna.** Una pieza nocturna con su fotograma metida entre piezas planas no se lee
como variedad, se lee como un error de montaje. Está escrita en la descripción del campo
`pieza` de `scripts/reel_visual.py`, que es lo único que el cerebro lee.

Queda disponible: `casaCine`, `tazaCine`, `localCine`, `localCineLleno`, con el vigor de
cámara regulable (4 se nota, 7 es acción, 10 destapa el parallax).

### §21 quater — Cómo alterna, y por qué todavía no alterna

Raymond: *"el 4 y el 7 para videos más movidos no está nada mal, se lo puedes enseñar a Lui
para que alterne este estilo 1-2 veces a la semana"*.

**Se decide por día de la semana** (`estilo_del_dia()` en `scripts/reel_visual.py`): martes y
viernes. No por cuota en `reels_log.md`, y las dos razones importan:

- No hace falta estado nuevo ni una columna más en el log, que lee media docena de scripts.
- **Si un día salen dos reels, los dos van en el mismo estilo.** Lo que se publica junto se ve
  junto, y medio día en cada estilo se lee como descuido, no como variedad.

El enganche no tocó ni el plan ni el cerebro: el cerebro ya leía `guia_plano_texto()`, así que
basta con que el **enum del campo `pieza` sea el de la familia de hoy**. Y el portero
(`normalizar_plano`) rechaza una pieza de la otra familia con el motivo escrito. Las dos
familias no se mezclan: una pieza nocturna con su fotograma entre piezas planas no se lee como
variedad, se lee como un error de montaje.

#### La guarda que lo mantiene apagado hoy

`MIN_PIEZAS_CINE = 8`, y hay **cuatro** dibujadas. Un reel gasta cinco o seis vistas y la regla
es «todas de la familia o ninguna»: con cuatro piezas, un reel en modo cine repetiría objeto
dos veces — que es justo lo que el motor entero existe para evitar.

**Se enciende solo** en cuanto haya ocho. No hay que acordarse de nada ni cambiar una línea:
está probado que el martes y el viernes pasan a `cine` en el momento en que el repertorio
llega. Mientras tanto el cerebro sigue viendo exactamente las 48 piezas planas de siempre.

Faltan cuatro. Las candidatas obvias son las que ya tienen una luz práctica dentro, que es de
lo que vive este estilo: la **barra** de un bar de noche, el **teléfono** sonando a oscuras, la
**pantalla de montaje** encendida en un cuarto sin luz y el **carro** con los faros dados.

#### El vigor

Queda fijo en 7 (`VIGOR_POR_DEFECTO` en `socio/cine.tsx`), que es el de acción. El 4 también
gustó, pero alternar el vigor por reel obligaría a pasar un prop nuevo por toda la cadena y
Raymond pidió explícitamente no complicarlo: *"mejor no lo llevemos tan complicado"*.
