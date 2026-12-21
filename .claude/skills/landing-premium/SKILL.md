# Landing nivel agencia (Awwwards), lo que SÍ funcionó

Reglas sacadas de construir `docs/preview-v2/index.html` de El Socio, probándola en PC y
celular reales. Cargar esta skill cuando un cliente pida una web/landing y se quiera nivel
premium (referencia: trionn.com, lineage.agency), no una plantilla genérica.

## Contenido real, nunca inventado
- Cero testimonios/reseñas falsas atribuidas a alguien. Si no hay reseña real, no se pone
  sección de reseñas — mejor casos verificables (archivos entregados o venta cerrada).
- Si el cliente YA tiene fotos/videos/renders reales (aunque sean de redes, de otro proyecto,
  o capturas de su propia app), úsalos antes de inventar un ícono o un SVG genérico. Un
  screenshot real de su producto vende más que cualquier placeholder bonito.
- Si vas a imitar la interfaz real de un producto del cliente (ej. una videollamada, un
  dashboard), saca la paleta de colores REAL de su propio código/tailwind config — nunca
  inventes colores genéricos tipo "Zoom azul-gris", porque se nota que no es el producto real.
- Fotos "antes" sin editar + pieza de marca terminada "después" (mismo contenido, dos
  tratamientos) cuenta la historia mejor que un ícono abstracto.

## Animación de scroll: que SIEMPRE se vea
- Nunca uses `once: true` en ScrollTrigger para una animación con payoff (contador, reveal,
  absorción). Si el visitante scrollea rápido, la animación ya "gastó" su única oportunidad
  antes de que la vea. Usa `ScrollTrigger.create({ onEnter, onEnterBack })` llamando una
  función que resetea el estado inicial y vuelve a reproducir — así se repite cada vez que la
  pieza entra en pantalla, subiendo o bajando.
- Llama `ScrollTrigger.refresh()` en `window.addEventListener("load", ...)` y después de que
  carguen las imágenes/gifs de peso variable — si no, las posiciones de disparo se calculan
  mal y la animación dispara en el punto equivocado (o nunca).
- Oculta el indicador de "scroll" del hero con `@media (max-height: 680px)` — en ventanas
  bajas se monta encima del botón principal.

## Rendimiento (clientes con equipos viejos, Mac Intel incluido)
- Video (mp4, muted+loop+playsinline) en vez de GIF animado. Un GIF de 850KB se volvió un mp4
  de 60-85KB, con decodificación por hardware en vez de por CPU — la diferencia se siente.
- Si hay fondo decorativo con muchos elementos animados infinitos (ej. red de nodos en varias
  secciones), agrúpalos en UNA timeline de GSAP por sección y pausa esa timeline entera con
  `ScrollTrigger` (`onToggle`) cuando la sección no está en pantalla. Si no, todo el fondo
  decorativo de TODA la página anima sin parar a la vez aunque no se vea — eso es lo que vuelve
  pesada la página en equipos más viejos.
- Si hay una galería con muchos videos (carrusel, marquee), reprodúce SOLO el/los que están
  realmente visibles (`IntersectionObserver`), pausa el resto. Nunca autoplay en los 6-12 a la
  vez.
- No dupliques contenido para simular un loop infinito si el cliente pidió "solo uno de cada
  uno" — mejor un carrusel que avanza y hace un reset silencioso (transición apagada) al
  volver al inicio, sin clones visibles.

## Demos interactivos simulados
- Si vas a simular que alguien "usa" la app (escribe su nombre, entra a una clase), NO uses un
  `<input>`/`<button>` real — en móvil dispara el teclado del sistema y aparecen íconos nativos
  feos (autocompletar, pegar). Simula con `<span>` + texto que se auto-escribe por JS + caret
  parpadeante CSS. Se ve como una grabación real de uso, no como un formulario suelto.
- El demo debe mostrar la EXPERIENCIA real del producto (ej. la videollamada en vivo con los
  participantes), no solo el paso de login. Saca el layout/paleta real del código del cliente
  si existe.

## Responsive: probar en 3 anchos, no solo uno
- 375px (celular), 768px (tablet), 1440px (desktop). Arreglar uno sin probar los otros rompe el
  otro — pasó varias veces en esta sesión.
- Verificación rápida sin screenshots: en la consola, `document.documentElement.scrollWidth ===
  document.documentElement.clientWidth` en los 3 anchos — si no son iguales, hay overflow
  horizontal real.
- Para widgets decorativos de tamaño fijo (px), usa ancho fluido (`%`, `max-width`) en vez de
  solo `px`, y agrega un bloque `@media (max-width:640px)` achicando proporciones y otro
  `@media (min-width:1280px)` agrandándolas — un tamaño fijo único se ve bien en un extremo y
  mal en el otro.

## Verificación antes de dar por terminado
1. Extraer el/los `<script>` sin `src=` y correr `node --check` sobre ese archivo (el check
   directo sobre `.html` falla por la extensión).
2. `grep` de cualquier credencial/clave/número que no se deba tocar (API keys, números de
   WhatsApp) — confirmar que sigue ahí después de cada edición grande.
3. Si el entorno de preview no composita frames (pestaña sin foco), no asumas que algo está
   roto solo por un screenshot en negro — verifica por DOM (`querySelector`, conteo de
   elementos, `naturalWidth` de imágenes) antes de concluir que hay un bug.
