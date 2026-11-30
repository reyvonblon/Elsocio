import React from "react";
import { PALETA } from "../objetos/piezas";

/**
 * EL LIBRO Y LA PRENDA: los dos objetos que piden los mejores casos del banco.
 *
 * `casos/libro-amazon.md` habla de un libro publicado en cuatro idiomas y
 * `casos/vblon-ficha-tecnica.md` de una gorra de la marca de Raymond. Hasta ahora esas dos
 * historias se contaban con `ficha`, `galeria` y `grid`: funciona, pero no es lo que la frase
 * nombra, y la regla de §18 bis es justo esa — si la voz nombra una cosa concreta, esa cosa
 * se dibuja.
 *
 * Lo aprendido con la habitación (§20) se aplica desde el primer trazo y no después de tres
 * pasadas de hoja de contacto:
 *
 *   1. Los planos tienen que TAPAR. Un volumen traslúcido se lee como una caja de cristal,
 *      no como un objeto: se ven las aristas de la cara de atrás.
 *   2. Tres valores de la misma tinta (cara iluminada, cara en sombra, canto) es lo que da
 *      volumen. El color no hace falta y además viajaría mal: la piel de cartel impreso le da
 *      la vuelta a la luminancia de todo esto.
 *   3. Pocas cosas y que se lean. A tamaño de columna (376 px) el detalle es una mancha.
 *
 * Y una regla que solo vale aquí: **estos objetos no llevan el diseño de nadie**. La gorra va
 * lisa a propósito. El caso de VBLON tiene permiso para que se diga el nombre y su diseño
 * está en la lista `prohibido`: el reel cuenta que la ficha existe y para qué sirve, nunca
 * qué dice la ficha ni cómo es la prenda. Un estampado dibujado aquí se saltaría ese freno
 * sin que nadie se diera cuenta.
 */

const W = 760;
const H = 560;

type Tinta = { tinta: string; acento: string };

/** Los tres valores del volumen, siempre los mismos: cara, costado y canto. */
const CARA = 0.82;
const COSTADO = 0.46;
const CANTO = 0.62;

const Lienzo: React.FC<{ ancho: number; vista?: string; children: React.ReactNode }> = ({
  ancho,
  vista,
  children,
}) => {
  const v = vista ?? `0 0 ${W} ${H}`;
  const [, , vw, vh] = v.split(" ").map(Number);
  return (
    <svg width={ancho} height={(ancho * vh) / vw} viewBox={v} style={{ display: "block", overflow: "visible" }}>
      {children}
    </svg>
  );
};

/** La sombra de contacto. Sin ella el objeto flota, que es la regla §3.5 de la guía. */
const Suelo: React.FC<{ cx: number; cy: number; rx: number; tinta: string }> = ({ cx, cy, rx, tinta }) => (
  <ellipse cx={cx} cy={cy} rx={rx} ry={rx * 0.14} fill={tinta} opacity={0.22} />
);

// ------------------------------------------------------------------ el libro

/**
 * Un libro de pie, en tres cuartos. Lo que lo hace reconocible no es la portada: es el LOMO
 * y el canto de las páginas. Un rectángulo con una banda es un cartel; un rectángulo con
 * lomo y hojas es un libro.
 */
const UnLibro: React.FC<Tinta & { x: number; y: number; w: number; alto: number; valor: number; conBanda?: boolean }> = ({
  tinta,
  acento,
  x,
  y,
  w,
  alto,
  valor,
  conBanda = true,
}) => {
  const lomo = w * 0.3;
  const canto = alto * 0.035;
  return (
    <g>
      {/* el lomo, que se va hacia atrás: es la cara en sombra */}
      <polygon
        points={`${x},${y + canto} ${x + lomo},${y} ${x + lomo},${y + alto} ${x},${y + alto + canto * 0.6}`}
        fill={tinta}
        opacity={COSTADO * valor}
      />
      {/* la portada */}
      <rect x={x + lomo} y={y} width={w} height={alto} fill={tinta} opacity={CARA * valor} />
      {/*
        EL CANTO DE LAS HOJAS, en el lado derecho y no arriba.

        La primera versión lo puso arriba, del ancho entero de la portada, y el libro se leía
        como una caja de cartón. Lo que identifica un libro de pie visto en tres cuartos con
        el lomo a la izquierda es el bloque de páginas asomando por el lado contrario, con sus
        líneas horizontales. Arriba queda solo una pestaña fina, que es el grosor real.
      */}
      <polygon
        points={`${x + lomo},${y} ${x + lomo + w},${y} ${x + lomo + w},${y - canto} ${x + lomo + canto * 0.8},${y - canto}`}
        fill={tinta}
        opacity={CANTO * valor}
      />
      <rect x={x + lomo + w} y={y} width={canto * 2.2} height={alto} fill={tinta} opacity={CANTO * valor * 0.82} />
      {[0.14, 0.3, 0.46, 0.62, 0.78].map((f) => (
        <line
          key={f}
          x1={x + lomo + w}
          y1={y + alto * f}
          x2={x + lomo + w + canto * 2.2}
          y2={y + alto * f}
          stroke={tinta}
          strokeWidth={1.3}
          opacity={0.42}
        />
      ))}
      {/* el contorno: sin él los tres valores se funden a tamaño de columna */}
      <g fill="none" stroke={tinta} strokeWidth={2.2} opacity={0.9}>
        <rect x={x + lomo} y={y} width={w} height={alto} />
        <polygon points={`${x},${y + canto} ${x + lomo},${y} ${x + lomo},${y + alto} ${x},${y + alto + canto * 0.6}`} />
      </g>
      {conBanda && (
        <>
          {/* la faja del título: dos barras, nunca texto inventado */}
          <rect x={x + lomo + w * 0.12} y={y + alto * 0.17} width={w * 0.66} height={alto * 0.045} fill={tinta} opacity={0.5} />
          <rect x={x + lomo + w * 0.12} y={y + alto * 0.26} width={w * 0.42} height={alto * 0.03} fill={tinta} opacity={0.34} />
          {/* la única nota de acento: el sello de la edición */}
          <rect x={x + lomo + w * 0.12} y={y + alto * 0.74} width={w * 0.3} height={alto * 0.055} fill={acento} opacity={0.85} />
        </>
      )}
    </g>
  );
};

export const Libro: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => (
  <Lienzo ancho={ancho} vista="140 60 480 440">
    <Suelo cx={380} cy={452} rx={168} tinta={PALETA.texto} />
    <UnLibro tinta={PALETA.texto} acento={acento} x={214} y={108} w={272} alto={330} valor={1} />
  </Lienzo>
);

/**
 * EL MISMO libro, cuatro veces. Igual que la cocina y que la habitación: la geometría no
 * cambia, cambia la lectura. Cuatro libros distintos dirían "cuatro libros"; estos cuatro,
 * del mismo alto y la misma faja, dicen "el mismo, cuatro veces" — que es lo que el caso
 * cuenta (un libro publicado en cuatro idiomas).
 */
export const LibroSerie: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const base = 118;
  return (
    <Lienzo ancho={ancho} vista="20 90 720 380">
      <Suelo cx={380} cy={432} rx={330} tinta={PALETA.texto} />
      {[0, 1, 2, 3].map((i) => (
        <UnLibro
          key={i}
          tinta={PALETA.texto}
          acento={acento}
          x={56 + i * 176}
          y={150}
          w={base}
          alto={262}
          // el de delante a pleno valor y los de atrás cayendo: así se lee una fila, no un friso
          valor={1 - i * 0.13}
        />
      ))}
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la prenda

/**
 * Una gorra de perfil. De frente una gorra es un círculo con una sombra; de perfil se
 * reconoce de lejos por la curva de la copa y la visera, que es lo único que hace falta.
 *
 * LISA, sin estampado ni logotipo: ver la nota de arriba sobre el caso de VBLON.
 */
export const Gorra: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="130 120 500 320">
      <Suelo cx={380} cy={408} rx={176} tinta={t} />
      {/* la copa */}
      <path d="M 236 352 C 236 220 324 168 396 168 C 470 168 530 222 530 352 Z" fill={t} opacity={CARA} />
      {/* el gajo lateral, en sombra: lo que le da volumen a la copa */}
      <path d="M 396 168 C 470 168 530 222 530 352 L 462 352 C 462 236 432 182 396 168 Z" fill={t} opacity={COSTADO} />
      {/* la costura del gajo de delante */}
      <path d="M 338 180 C 300 224 288 288 288 352" fill="none" stroke={t} strokeWidth={2} opacity={0.4} />
      {/* la visera, curvada */}
      <path d="M 232 348 C 180 356 142 378 150 398 C 160 420 300 408 352 356 Z" fill={t} opacity={CANTO} />
      {/* la cinta de la frente */}
      <path d="M 236 340 C 300 352 466 352 530 340 L 530 356 C 466 368 300 368 236 356 Z" fill={acento} opacity={0.8} />
      {/* el botón de arriba */}
      <circle cx={396} cy={166} r={11} fill={t} opacity={CANTO} />
      <g fill="none" stroke={t} strokeWidth={2.4} opacity={0.92}>
        <path d="M 236 352 C 236 220 324 168 396 168 C 470 168 530 222 530 352 Z" />
        <path d="M 232 348 C 180 356 142 378 150 398 C 160 420 300 408 352 356 Z" />
      </g>
    </Lienzo>
  );
};

/**
 * Una camiseta extendida, de frente. El nicho que de verdad se vende es el de las fichas
 * técnicas de confección, y la prenda es el objeto del que habla la ficha.
 *
 * Con las marcas de costura dibujadas: son lo que separa "una camiseta" de "una camiseta que
 * alguien tiene que fabricar", que es de lo que va el caso.
 */
export const Prenda: React.FC<{ acento?: string; ancho?: number; conCosturas?: boolean }> = ({
  acento = PALETA.acento,
  ancho = 720,
  conCosturas = true,
}) => {
  const t = PALETA.texto;
  const cuerpo =
    "M 300 140 L 268 158 L 196 206 L 244 288 L 288 262 L 288 452 L 472 452 L 472 262 L 516 288 L 564 206 L 492 158 L 460 140 C 446 176 314 176 300 140 Z";
  return (
    <Lienzo ancho={ancho} vista="150 100 460 400">
      <Suelo cx={380} cy={468} rx={132} tinta={t} />
      <path d={cuerpo} fill={t} opacity={CARA} />
      {/* las mangas en otro valor: sin esto la silueta es una mancha con picos */}
      <path d="M 268 158 L 196 206 L 244 288 L 288 262 L 288 196 Z" fill={t} opacity={COSTADO} />
      <path d="M 492 158 L 564 206 L 516 288 L 472 262 L 472 196 Z" fill={t} opacity={COSTADO} />
      {/* el cuello */}
      <path d="M 300 140 C 314 176 446 176 460 140 C 432 128 328 128 300 140 Z" fill={t} opacity={CANTO} />
      <path d={cuerpo} fill="none" stroke={t} strokeWidth={2.6} opacity={0.92} />
      {conCosturas && (
        <g stroke={acento} strokeWidth={3.6} opacity={0.95} fill="none" strokeDasharray="12 9">
          <path d="M 288 262 L 288 452" />
          <path d="M 472 262 L 472 452" />
          <path d="M 288 452 L 472 452" />
          <path d="M 300 140 C 314 176 446 176 460 140" />
        </g>
      )}
    </Lienzo>
  );
};
