# Relevo — 2026-11-28

Pega esto como primer mensaje en la sesión nueva.

---

Lee `CLAUDE.md`, `ESTADO.md`, `contexto/MODO_TRABAJO.md` y **`contexto/guia-estilo-video.md` §16**
antes de tocar nada.

## Dónde quedó todo

El formato de video quedó cerrado y conectado al pipeline. Se llama **"objeto en pantalla"**
y es el séptimo intento: los seis anteriores (`ReelMundo`, `ReelCollage`, `ReelDuelo`,
`ReelEscenaReal`, `ReelPixel` isométrico, `ReelLateral` pixel art) murieron todos en el mismo
techo — **dibujaban personas, y con código no se llega a la calidad de una animación dibujada
a mano**. Raymond los rechazó uno por uno; el último, textual: "parece South Park pero pixelado".

Lo que destrabó el problema fue mirar sus propias referencias guardadas
(`contexto/referencias_video/Grabación de pantalla 2026-11-23 a la(s) 1.03.40 p.m..mov`, tramo
150-200 s): **la mayoría de los reels que le gustan NO tienen personajes**. El estilo que más se
repite (`@algoncyx.labs`, "EP.x/56") es un objeto en el centro, tipografía arriba y etiquetas de
interfaz. Eso sí lo hace bien un motor de código.

### Archivos del formato
- `redes/video-logo/src/ReelObjetos.tsx` — la composición.
- `redes/video-logo/src/objetos/piezas.tsx` — los objetos (chat con notas de voz, bandeja,
  ficha técnica, agenda, plano, cuadrícula, lista de precios tachados, ventana, regla, botón,
  antes/después, logo).
- `redes/video-logo/src/objetos/elector.tsx` — **lo que lo hace automático**: lee cada frase del
  guion y decide qué objeto se ve. Cualquier guion del cerebro produce un reel coherente.
- `scripts/content_manager.py` — `FORMATOS_EN_ROTACION = ("objetos",)`, `REEL_MOTOR=ReelObjetos`
  y el cierre hablado por nicho (`_SOLUCION_POR_NICHO`).
- Render manual de los 8 capítulos de referencia: `python3 redes/generar_reel_objetos.py taller`.
- Iterar sin esperar los 12 min de render: `npx remotion still ContactoObjetos hoja.png`
  (25 s) o con `--props='{"capitulos":["taller","obra","estudio","oficina","inmueble","cocina","citas","catalogo"]}'`.

### Probado de punta a punta
`content_manager.encolar(...)` → voz del pipeline → `ReelObjetos` → mp4. Salieron
`out/content_0016.mp4` y `out/content_0017.mp4`. Todas las pruebas en verde
(`python3 scripts/test_autonomous_brain.py`, `test_content_manager.py`, `test_sales_agent.py`,
`test_insights.py`; no hay pytest).

## Lo PRIMERO que hay que hacer

1. **Preguntarle a Raymond si aprueba el formato** mirando `out/content_0017.mp4`. Todo lo demás
   depende de eso. Si lo aprueba:
2. **Volver a encender la publicación automática**: está en 0 porque se pausó a propósito.
   `python3 -c "import sys;sys.path.insert(0,'scripts');import database;database.update_settings({'ig_auto_publish':'1'})"`
   **Está apagada por una razón**: el 2026-11-28 a las 08:27 el cerebro publicó solo una pieza de
   PRUEBA mía (`media_id 18062562908592035`) con el cierre viejo y una falta de ortografía.
   Raymond decidió dejarla publicada. Mientras esté en 1, cualquier pieza que generes para probar
   SE PUBLICA SOLA — genera pruebas solo con `remotion still`, no por la cola.

## Lo que quedó pendiente, por orden de valor

1. **Sonido.** Los reels solo llevan voz, ni un efecto. Verificado y gratis: **earshot**
   (201 SFX generados en código, CPU, sin red ni claves — sirve en este Mac Intel), **Real SFX**
   (los coloca en el fotograma exacto) y **Openverse** (banco con licencia abierta, que además
   cierra el pendiente de "licencia comercial verificada"). Es lo que más sube la calidad
   percibida por el menor trabajo.
2. **Los 4 nichos nuevos no tienen leads todavía.** Se agregaron hoy
   (`home-staging-inmobiliario`, `cocinas-closets-render`, `agente-whatsapp-citas`,
   `catalogo-mayorista-digital`): 201 consultas en total contra 120 de antes. Hay que correr
   `prospect_hunter` y ver si traen gente real.
3. **NZSTUDIO**: Raymond lo nombró como referencia; se buscó y no existe nada con ese nombre.
   Pedirle el enlace o el @ y estudiarlo con el método de `contexto/director-de-video.md` §1.
4. Ciclo de insights: faltan el puntaje y las 3 guardas (muestra mínima 5, exploración 20-25%,
   techo de concentración).
5. Contestar DMs/comentarios de IG: el token trae `instagram_manage_messages` pero no
   `instagram_manage_comments`. Hace falta un token nuevo, y eso **solo se puede desde la cuenta
   Rey Vonblon** (Raymond es Desarrollador en la app Meta, no Administrador).

## Cómo trabaja Raymond (no lo olvides)

- No programa: ejecuta tú, nunca le pidas correr comandos.
- Responde directo, en español, sin relleno.
- **Te va a frenar si algo está flojo, y suele tener razón.** Sus tres críticas de hoy al primer
  reel fueron todas correctas y ya están aplicadas: el badge del nicho convertía la marca en
  "Confecciones El Socio"; faltaba contexto ("¿a quién se le envía el audio?" → el chat ahora
  lleva remitente y estado por nicho); y estaba "demasiado sencillo" (→ rejilla de fondo, líneas
  de encuadre y etiqueta bajo el objeto).
- **Antes de proponer otro cambio de estética, léelo dos veces.** Siete formatos empezados y uno
  solo publicado. Lo que falta no es un motor nuevo: es sonido, leads y la primera venta.
