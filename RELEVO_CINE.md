# Relevo: terminar el modo cine

Trabajas en `~/Desktop/Proyectos_IA/El Socio`, rama `reels-coherencia`. Motor de reels con
Remotion. Esta sesión sigue a la que dibujó 26 piezas nuevas y creó el **modo cine**.

## Dónde quedó todo

El repertorio tiene **48 piezas planas** (una tinta, las tiñe la piel) y **4 piezas cine**
(`socio/cine.tsx`): `casaCine`, `tazaCine`, `localCine`, `localCineLleno`. El modo cine es un
**estilo alternativo**, no el estándar: planos nocturnos con su propio fotograma, una sola
luz, un único cálido, siluetas a contraluz y cámara con movimiento agresivo.

`estilo_del_dia()` en `scripts/reel_visual.py` ya alterna **martes y viernes**, pero hay una
guarda: `MIN_PIEZAS_CINE = 8` y solo hay 4. **Hoy no se activa y el cerebro sigue viendo las
48 planas de siempre.** Se enciende solo cuando haya ocho — ya está probado.

## LEE PRIMERO (solo esto)

- `contexto/guia-estilo-video.md`, secciones **§20, §20 bis, §21, §21 bis, §21 ter y §21
  quater**. Ahí está todo lo que costó pasadas de hoja de contacto.
- `redes/video-logo/src/socio/cine.tsx` — el ejemplo bueno, cópiale la estructura entera.

## LA TAREA: las cuatro piezas que faltan

Son las que ya tienen **una luz práctica dentro**, que es de lo que vive este estilo:

1. `barraCine` — la barra de un bar de noche. Luz: las botellas iluminadas por detrás y una
   lámpara baja sobre la barra. Capa 1: el respaldo de un taburete en negro.
2. `telefonoCine` — un teléfono sonando a oscuras. Luz: la pantalla, y nada más. Capa 1: el
   borde de una mesa.
3. `montajeCine` — la pantalla de edición encendida en un cuarto sin luz. Luz: el monitor
   lavando la mesa y la pared. Capa 1: el respaldo de la silla.
4. `carroCine` — un carro con los faros dados. Luz: los dos faros y los pilotos traseros.

**Haz un par con dos lecturas si alguna lo permite** (es lo que mejor ha funcionado cinco
veces seguidas: la misma geometría, dos lecturas — `localCine`/`localCineLleno` es el modelo).

## LA RECETA DEL MODO CINE (está en §21, no la reinventes)

1. **UNA sola fuente de luz**, y que se note de dónde viene.
2. **Paleta de UN color**: todo en el gris azulado frío de `C` y **un único cálido** que se
   lleva la atención. Dos colores peleando = infografía. Usa la constante `C` de `cine.tsx`.
3. **`RIM LIGHT`**: filo claro SOLO en el canto que mira al foco. Separa el objeto del fondo
   sin dibujarle contorno, y es lo que se lee como nitidez.
4. **Capas**: algo delante en negro puro (`C.frente`), el tema en medio, el fondo lavado por
   la atmósfera. Cada una envuelta en `<Capa f={...}>` — **1,9 delante · 1 el tema · 0,3 el
   fondo**. Sin esto el parallax no hace nada y la escena se desliza como una postal.
5. El orden de una luz práctica: **primero el glow, después el cristal**. Al revés, el
   resplandor se come la luz.
6. **La viñeta no va dentro de ninguna capa**: va pegada al objetivo.

Y lo de §20 sigue valiendo: planos que tapan, pocas cosas, y **lo que importa tiene que
leerse a 376 px**.

## TRAMPAS YA PAGADAS — no las repitas

- **Un objeto a contraluz sigue necesitando SILUETA.** La taza iba del mismo valor que el
  fondo: elegante en grande, mancha en columna. Súbele el valor al cuerpo y deja en la masa
  oscura **solo el lado por donde no entra la luz**.
- **Dentro de una superficie clara no se puede dibujar en claro.** Más pintura es más CLARO.
- **Una masa tumbada sin rasgos es un montículo.** El carro de primer plano era una curva y
  se leía como una loma: hizo falta el escalón del techo a la cabina y la rueda asomando.
- **Nada de color de cliente.** Ni dicho ni quemado en pantalla.

## EL CONTRATO: cada pieza se registra en CINCO sitios o no sirve

1. `redes/video-logo/src/socio/cine.tsx` con esta firma exacta:
   ```tsx
   export const X: React.FC<{ acento?: string; ancho?: number; vigor?: number }> = ({
     ancho = 720, vigor = VIGOR_POR_DEFECTO }) => ( ... );
   ```
   Envuelta en `<CamaraCtx.Provider value={vigor}><Fotograma ...>`.
2. `src/socio/tipos.ts` → el id a `PiezaId`.
3. `src/socio/vistas.tsx` → al mapa `PIEZA`, a `PIEZA_CHICA` con `ancho={376}`, **y al set
   `MATERIAL_PROPIO`** (traen su propio fotograma: no se tiñen con la piel).
4. `scripts/reel_visual.py` → a la tupla `PIEZAS` **y a `PIEZAS_CINE`**, y una frase en la
   descripción del campo `pieza` dentro de `esquema_plano()`.
5. Comprueba que con las ocho el estilo se enciende:
   ```python
   python3 -c "import sys;sys.path.insert(0,'scripts');import reel_visual as r,datetime;print([(d,r.estilo_del_dia(datetime.date(2026,12,1)+datetime.timedelta(days=d))) for d in range(7)])"
   ```

## VERIFICAR

```bash
cd redes/video-logo && npx tsc --noEmit
python3 scripts/test_reel_plan.py
```

Hoja de contacto por **lote**, nunca una por pieza. El props TIENE que llevar `"clave": ""` o
el `defaultProps` de la composición pisa todo:

```bash
cd redes/video-logo && npx remotion still ContactoSocio ../hojas/lote10_cine.png \
  --props=/ruta/props.json \
  --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --gl=swiftshader
```

Para ver el MOVIMIENTO (composición `PruebaCine`, 60 fps, acepta `pieza`, `vigor`,
`comparar`). **Dos cosas obligatorias en este Mac:**

- El FFmpeg interno de Remotion **no arranca en Monterey** (`libavdevice` pide un símbolo de
  macOS 13). Se renderiza `--sequence` y se une con el ffmpeg del sistema.
- **`--concurrency=1`** o el root component no carga a tiempo con swiftshader.

```bash
cd redes/video-logo && npx remotion render PruebaCine /tmp/f --sequence --image-format=png \
  --frames=0-179 --timeout=180000 --concurrency=1 \
  --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --gl=swiftshader
ffmpeg -y -framerate 60 -start_number 0 -i "/tmp/f/element-%03d.png" \
  -c:v libx264 -pix_fmt yuv420p -crf 17 redes/hojas/prueba.mp4
```
Cuesta ~10 min por cada 3 s. **Un lote, un video.**

## NO HAGAS

- No renderices reels completos (25-35 min). Solo hojas de contacto y clips de `PruebaCine`.
- No conviertas las 48 piezas planas a cine. **No están rotas** y el cine no las sustituye:
  hace otra cosa, y renuncia a que la piel tiña el objeto, que es media variación del motor.
- No toques `reels_log.md`, `casos_log.md`, `guiones.json` ni la base de datos.
- No toques `panel/`, `docs/`, `scripts/panel_server.py`, `scripts/tunel_panel.py`,
  `.wrangler/`, `.env.example`, `scripts/instalar_piloto.py`, `redes/paquete_hoy/`.
- No toques `AntesDespues`, `ReelObjetos` ni `elector`: motor viejo, descartado.
- No toques `scripts/reel_plan.py` ni las cuotas. El estilo del día vive en `reel_visual.py`
  justamente para no tocarlo.
- Commit por lote, no uno por pieza.

## DECISIONES YA TOMADAS (no las reabras)

- **Flat a color descartado.** Se probó (`socio/color.tsx`, se queda como referencia). Se ve
  bien pero es look de app, no de serie, y pelea con las ocho pieles.
- **Vigor fijo en 7.** El 4 también gustó, pero alternarlo por reel obligaba a pasar un prop
  nuevo por toda la cadena. Primero ver unos cuantos reels a 7.
- **60 fps aún no está en producción.** `redes/generar_video.sh` tiene el framerate clavado a
  30 y subirlo duplica el render (de 13-20 min a 26-40 por reel). Decisión pendiente, no la
  tomes de paso.
- **El modo cine no va en las columnas de un `partido`.** A 376 px el negro se come el dibujo.

## CÓMO TRABAJA RAYMOND

Español, directo, sin relleno. No sabe programar: ejecuta tú, nunca le pidas que corra
comandos. **Enséñale mirando, no leyendo**: hojas de contacto y clips, no párrafos. Tienes
permiso y obligación de llevarle la contraria si algo no va a funcionar — en esta sesión él
tuvo razón dos veces seguidas sobre el movimiento y yo estaba dirigiendo con criterio de sala
de cine en vez de de feed.
