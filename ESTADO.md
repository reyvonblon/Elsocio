# ESTADO
## Base aprobada
- Orquestador `socio_cerebro.py` (launchd c/15 min): IMAP+landing → `prospect_hunter` → `sales_agent` → SMTP → `content_brain` → `ig_publisher` → panel `8787`. Todo en `data/el_socio.db`. **Todas las pruebas en verde** (`python3 scripts/test_X.py`, no hay pytest).
- **8 nichos** (antes 4): fichas-ropa, modelado-3d, ecommerce-visual, automatización-agencias + **home-staging-inmobiliario, cocinas-closets-render, agente-whatsapp-citas, catalogo-mayorista-digital**. 201 consultas de búsqueda (antes 120). Precio y link de pago: solo Raymond. Carpintería/cocinas se SACÓ de modelado-3d: compartían señales y el lead recibía el correo equivocado.
- Correo: 15/día, 1 c/15-16 min, ventana 8-21. IG con token de **página que no vence**; `vigilar_token()` en cada latido. Cambiar la app Meta solo desde la cuenta **Rey Vonblon** (Raymond es Desarrollador, no Admin).
- Panel móvil `panel/monitor.html` (PWA): estado real, cola con vista previa, pausar lead. Notificación push a celular en fallos (`NTFY_TOPIC` en `.env`).
- **FORMATO DE VIDEO DEFINITIVO (2026-11-28): "objeto en pantalla"**, aprendido de `@algoncyx.labs` en los guardados de Raymond. `src/ReelObjetos.tsx` + `objetos/piezas.tsx` + `objetos/elector.tsx`. Reglas completas en `contexto/guia-estilo-video.md` §16. **Sin personajes**: fondo negro, un acento por nicho, subtítulo ARRIBA, un objeto por frase que se acumula, etiquetas monoespaciadas, badge `EP.xx/60`, cierre con el logo real (`panel/assets/icono-512.png`).
- **El elector lo hace automático**: lee cada frase del guion del cerebro y decide qué objeto se ve (chat con notas de voz, bandeja, foto borrosa, ficha, agenda, plano, cuadrícula, lista de precios, ventana, regla, botón). Cualquier guion produce un reel coherente; zonas seguras y paleta garantizadas por código.
- Pipeline conectado: `FORMATOS_EN_ROTACION = ("objetos",)` y `REEL_MOTOR=ReelObjetos`. Probado de punta a punta (voz del pipeline → render → mp4). El cierre hablado ahora nombra el objeto que resuelve, por nicho (antes decía "No seas el Taller A", que era de los formatos de pantalla partida).
- Iterar sin renderizar 12 min: `npx remotion still ContactoObjetos hoja.png` (todas las escenas) o `--props='{"capitulos":[...]}'` (una por nicho), 25 s.

## En prueba / Pendiente
- **Falta el visto bueno de Raymond al formato.** Críticas ya aplicadas del primer reel publicado: le faltaba contexto ("¿a quién se le envía el audio?" → ahora el chat lleva remitente y estado por nicho) y estaba "demasiado sencillo" (→ rejilla de fondo, líneas de encuadre y etiqueta bajo el objeto).
- **OJO: `ig_auto_publish` estaba en 1, no en 0 como decía este archivo.** El cerebro publicó solo una pieza de PRUEBA el 2026-11-28 08:27 (`media_id 18062562908592035`, salió con el cierre viejo y una falta de ortografía). Raymond decidió dejarla. **Ahora está en 0**: para que mañana publique solo hay que volverlo a poner en 1.
- Falta SONIDO: los reels solo llevan voz. Verificado y gratis: **earshot** (201 SFX en código, CPU, sin red), **Real SFX** (los coloca en el frame) y **Openverse** (banco con licencia abierta).
- **NZSTUDIO**: Raymond lo menciona como referencia; buscado y NO aparece. Falta el enlace.
- Ciclo de insights contra Meta funcionando (alcance 3, seguidores 2). Faltan el puntaje y las 3 guardas. Regla: no archivar un reel antes de 7 días (sale de la API y su dato se pierde).
- Cola: 40 personas. Cuello de botella: la PyME colombiana no publica a su gente en la web. Cero interesados reales: falta la 1ª venta.
- Contestar DMs/comentarios de IG no existe: el token trae `instagram_manage_messages` pero no `instagram_manage_comments`.

## Descartado
- **Todos los formatos con personajes dibujados**: `ReelMundo`, `ReelCollage`, `ReelDuelo`, `ReelEscenaReal`, `ReelPixel` (isométrico) y `ReelLateral` (pixel art de lado). Seis intentos, un solo techo: **con código no se llega a la calidad de una animación dibujada a mano**. El isométrico además tenía un fallo de construcción (el pintor ordenaba por la esquina trasera del mueble, así que los personajes caminaban por encima de las mesas) y el pixel lateral "parecía South Park pero pixelado". Siguen en el repo y se pueden pedir con `generar --formato mundo`.
- Badge del nicho junto al logo: convertía la marca en "Confecciones El Socio". Va arriba, con el número de capítulo.
- Cifras en pantalla y en la voz ("Sesenta prendas" se escuchaba mal, además de ser cifra).
- Voces robóticas (`say`) y las 5 voces gratis alternativas; SSML `<lang>` (el endpoint gratuito devuelve 0 bytes); bots/scrapers no oficiales de IG; `remotion render` directo en Monterey; Tailscale; Calendly externo.
- Cambiar de motor a HyperFrames: real y gratis (HTML+CSS+GSAP, de HeyGen), pero reescribir el pipeline no arregla lo que fallaba. Remotion es gratis bajo 3 personas.
