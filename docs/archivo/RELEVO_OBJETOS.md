# Relevo: enseñarle a Lui a dibujar

Sesión dedicada **solo a dibujar piezas nuevas**. No toques nada más del motor: ni el plan, ni
las guardas, ni la cola, ni el presupuesto. Si encuentras algo roto, anótalo al final de este
archivo y sigue dibujando — el saldo de esta sesión es para dibujos.

Proyecto: `~/Desktop/Proyectos_IA/El Socio`, rama `reels-coherencia`.

## Lee solo esto (no hace falta más)

- `contexto/guia-estilo-video.md`, **§18 bis, §20 y §20 bis**. Ahí está la receta entera.
- `redes/video-logo/src/socio/habitacion.tsx` y `producto.tsx`: los dos ejemplos buenos.
  Cópiales la estructura.

## La receta, en cuatro reglas que ya costaron tres pasadas cada una

1. **Los planos tienen que TAPAR.** Un volumen traslúcido no es un objeto, es una caja de
   cristal: se ven las aristas de la cara de atrás. La primera habitación tenía los rellenos
   entre 0,13 y 0,34 y el sofá parecía un armazón de vidrio.
2. **Tres valores de la misma tinta dan el volumen**, y nada más: cara iluminada `0,82` ·
   costado en sombra `0,46` · canto `0,62` (constantes `CARA`, `COSTADO`, `CANTO` en
   `producto.tsx`). Sin colores nuevos: la piel de cartel impreso invierte la luminancia y un
   color inventado sale por donde no se espera.
3. **Lo que importa tiene que ser lo más marcado del cuadro.** Si dibujas un cuarto con
   muebles, las paredes van a 0,03-0,07 y las aristas a 0,3, o el cuarto se come a su sofá.
4. **Pocas cosas y que se lean.** A tamaño de columna (376 px) el detalle es una mancha. Quité
   una planta de la habitación porque solo metía ruido. Y sube lo que define la silueta: el
   respaldo del sofá pasó de 52 a 84 porque con 52 se leía como un banco.

Y una regla que no es de dibujo: **ningún objeto lleva el diseño de un cliente**. La gorra y la
camiseta van lisas a propósito — el caso de VBLON puede decir su nombre pero tiene el diseño en
su lista `prohibido`. Un estampado dibujado se saltaría ese freno sin que nadie lo note.

### Si dibujas personas, lee esto antes

Los seis formatos con personajes dibujados están **descartados** (`ESTADO.md`): con código no
se llega a una animación dibujada a mano. Lo que falló fue el personaje que *actúa*. Una
silueta de persona que *está* —sentada en el sofá, haciendo fila, atendiendo una barra— sí
funciona y es lo que hace falta. Figuras simples, sin cara, sin gesto, sin animación propia.

## El contrato: una pieza nueva se registra en CUATRO sitios

Si falta uno, o no compila o Python y TypeScript se desincronizan (hay prueba que lo detecta).

1. **El dibujo**: `redes/video-logo/src/socio/<familia>.tsx`. Firma obligatoria:
   ```tsx
   export const Lo Que Sea: React.FC<{ acento?: string; ancho?: number }> = ({
     acento = PALETA.acento, ancho = 720,
   }) => ( ... );
   ```
   Dibuja en **claro sobre transparente** y respeta `ancho` (la piel se encarga del resto).
2. **`src/socio/tipos.ts`** → añade el id a `PiezaId`.
3. **`src/socio/vistas.tsx`** → al mapa `PIEZA` como `(a, w) => <X acento={a} ancho={w} />`,
   y a `PIEZA_CHICA` con `ancho={376}` (la versión para una columna del partido).
4. **`scripts/reel_visual.py`** → a la tupla `PIEZAS` **y** una frase en la descripción del
   campo `pieza` dentro de `esquema_plano()`. Esa frase es lo único que Lui lee para saber
   que la pieza existe: si no está, nunca la va a usar.

## Cómo se verifica (sin quemar media hora)

```bash
cd redes/video-logo && npx tsc --noEmit
python3 scripts/test_reel_plan.py          # incluye la sincronía TypeScript ↔ Python
```

Y para VER las piezas, una hoja de contacto por **lote de 4-5 piezas** (no una por pieza):
escribe un props de prueba en el scratchpad con un bloque por pieza y renderiza

```bash
cd redes/video-logo && npx remotion still ContactoSocio ../hojas/prueba_X.png \
  --props=/ruta/props.json \
  --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --gl=swiftshader
```

**El props TIENE que llevar `"clave": ""`** o el `defaultProps` de la composición (`b2b`) pisa
todo y te renderiza un reel viejo. Me pasó. El resto del props: copia
`props_productos.json` del ejemplo de §20 bis (plan, nicho, gancho, bloques, cierre,
visuales, animaciones, marcas).

## Qué dibujar, por orden de utilidad

**Primero, los tres nichos que se abrieron el 30-nov y no tienen objeto propio:**

- `video-reels-marcas`: una cámara, una claqueta, una línea de tiempo de edición, una pantalla
  con la pieza montada.
- `contenido-restaurantes-bares`: un plato servido, una mesa puesta, una taza de café, la barra
  de un bar.
- `herramientas-internas-pymes`: carpetas desordenadas contra carpetas ordenadas (el mismo
  truco de la cocina y la habitación: misma geometría, dos lecturas), un archivador, un tablero
  de tareas.

**Después, el fondo de armario** que sirve para cualquier nicho futuro: casa, edificio, local
con toldo, carro, caja/paquete, perro y gato, silueta de persona (ver el aviso de arriba),
teléfono, reloj, mapa con un punto.

**Pares con dos lecturas siempre que puedas.** Es lo que mejor ha funcionado tres veces
seguidas (cocina a pulso contra cocina medida, cuarto vacío contra amoblado, galería revuelta
contra galería pareja): la misma geometría enseñada de dos maneras dice "lo mismo, y una de las
dos te ahorra el problema". Dos objetos distintos solo dicen "dos cosas".

## Lo que NO hay que hacer

- No renderizar reels (25-35 min cada uno). Solo hojas de contacto.
- No tocar `reels_log.md`, `casos_log.md`, `guiones.json` ni la base de datos.
- No tocar `panel/monitor.html`, `docs/`, `scripts/panel_server.py`, `panel/worker/`,
  `scripts/tunel_panel.py`, `.wrangler/`, `.env.example`, `scripts/instalar_piloto.py`,
  `redes/paquete_hoy/`: son de otra sesión.
- No cambiar `AntesDespues` ni nada de `ReelObjetos`/`elector`: es el motor viejo, descartado.
- Commit por lote, no uno por pieza.

## Cómo trabaja Raymond

Español, directo, sin relleno. No sabe programar: ejecuta tú, nunca le pidas que corra
comandos. **Enséñale mirando, no leyendo**: hojas de contacto, no párrafos. Tienes permiso y
obligación de llevarle la contraria si algo no va a funcionar.

---

## Anotaciones de la sesión

(Si encuentras algo roto y no es un dibujo, escríbelo aquí en vez de arreglarlo.)
