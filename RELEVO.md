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

## Lo PRIMERO que hay que hacer: las 5 muestras

Raymond no aprueba el formato con un solo video. Quiere **4 o 5 reels completos de nichos
distintos**, verlos juntos, y recién ahí decidir. Hasta que apruebe, NO se activa nada.

**Haz esto antes que cualquier otra cosa:**

1. Genera **5 reels completos con voz**, uno por nicho, por la **vía automática** (props de
   guion, no los capítulos escritos a mano): es lo que el motor hará solo cuando corra, y es lo
   que Raymond tiene que juzgar. Nichos sugeridos, por color y objeto distintos:
   `fichas-tecnicas-ropa` (amarillo, ficha) · `agente-whatsapp-citas` (rojo, bandeja + agenda) ·
   `home-staging-inmobiliario` (morado, antes/después) · `catalogo-mayorista-digital` (lima,
   lista + ventana) · `cocinas-closets-render` (cian, plano).
2. **Escribe guiones nuevos**, no reuses los de prueba. Cada frase tiene que nombrar un objeto
   que se pueda mostrar ("tres notas de voz", "la foto borrosa", "la agenda del jueves"), porque
   de ahí sale lo que se ve. Nada de cifras, ni en pantalla ni en la voz.
3. **Uno a uno, no en paralelo**: el render tarda ~12 min y hay un lock de carpeta. Son ~1 hora.
   Lánzalos en segundo plano y mientras tanto adelanta otra cosa.
4. **Mándaselos con SendUserFile a medida que salgan**, no todos al final.
5. Antes de empezar, **confirma que `ig_auto_publish` está en 0**. Si estuviera en 1, cualquier
   pieza que encoles SE PUBLICA SOLA (ya pasó el 2026-11-28 a las 08:27: el cerebro publicó una
   pieza de prueba, `media_id 18062562908592035`, con el cierre viejo y una falta de ortografía;
   Raymond decidió dejarla).

Cómo generar cada uno (ejemplo; cambia guion y nicho en cada llamada):

```python
import sys; sys.path.insert(0, "scripts")
import content_manager as cm
r = cm.encolar(
    tipo="video",
    gancho="Alguien te escribio el sabado por la noche para pedir una cita.",
    guion="Lo leiste el lunes.\nYa habia reservado en otro lado.\nNo te faltan clientes, te falta quien conteste.",
    nicho="agente-whatsapp-citas",
)
print(cm.generar(r["id"]))   # ~12 min
```

**Solo cuando Raymond diga que los aprueba:**

```bash
python3 -c "import sys;sys.path.insert(0,'scripts');import database;database.update_settings({'ig_auto_publish':'1'})"
```

Y avísale de la cuota: 2 videos + 2 historias al día, publicación en pausa hasta ese momento.

## Lo que quedó pendiente, por orden de valor

1. **NZSTUDIO**: Raymond lo nombró como referencia; se buscó y no existe nada con ese nombre.
   Pedirle el enlace o el @ y estudiarlo con el método de `contexto/director-de-video.md` §1.
2. Ciclo de insights: faltan el puntaje y las 3 guardas (muestra mínima 5, exploración 20-25%,
   techo de concentración).
3. Contestar DMs/comentarios de IG: el token trae `instagram_manage_messages` pero no
   `instagram_manage_comments`. Hace falta un token nuevo, y eso **solo se puede desde la cuenta
   Rey Vonblon** (Raymond es Desarrollador en la app Meta, no Administrador).

## Hecho en la misma sesión, después del relevo inicial

- **Sonido**: la cama y los whooshes ya existían; se añadió la capa de interfaz que el formato
  nuevo pedía (tic en cada objeto que entra, dos tonos de notificación en el gancho). Máster
  medido en -14,1 LUFS. earshot / Real SFX / Openverse quedan como opción si se quieren sonidos
  grabados en vez de sintetizados.
- **Leads de los nichos nuevos**: corriendo `prospect_hunter`, los cuatro traen gente real el
  primer día (inmobiliario 4, citas 4, cocinas 3, mayorista 3). Cola total: 244.
- **Fallo silencioso encontrado**: la guarda de precios de `sales_agent` borra la línea entera
  que contenga "precios" o "cuesta", y dejaba a `catalogo-mayorista-digital` y
  `home-staging-inmobiliario` sin dolor ni ángulo en el correo. Reescritos. **Al crear un nicho
  nuevo, verifícalo con `sales_agent.cargar_contexto_nicho_sin_precios(nicho)`.**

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
