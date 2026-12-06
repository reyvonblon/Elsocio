import React from "react";
import { PALETA } from "../objetos/piezas";

/**
 * PRUEBA DE ACABADO (no la ve el cerebro todavía: no está en `scripts/reel_visual.py`).
 *
 * Raymond: *"¿podrías enseñarle a Lui a dibujar más detallado? con textura, sombras,
 * colores? que parezca más real"*. Esto es la mitad que SÍ se puede, hecha sobre dos piezas
 * que ya existen —la taza y la casa— para poder comparar una al lado de la otra.
 *
 * Lo que se le añade a un objeto plano, y por qué cada cosa:
 *
 *   1. LUZ EN LA CARA. Un relleno plano es una pegatina. Una misma cara con un degradado
 *      entre dos valores de la misma tinta ya tiene orientación: se ve de dónde viene la luz.
 *   2. SOMBRA PROYECTADA DE VERDAD. La elipse plana de debajo dice "esto está apoyado"; una
 *      sombra desenfocada y DESPLAZADA en la dirección de la luz dice además dónde está el
 *      sol. Las dos sombras del cuadro tienen que caer al mismo lado o el cuadro se rompe.
 *   3. TRAMA DE IMPRESIÓN. Una retícula de puntos finísima sobre las caras claras. Es lo que
 *      hace que una superficie parezca material impreso y no plástico de vector.
 *   4. REFLEJO. En lo que es curvo y liso (la loza de la taza), una banda clara pegada al
 *      borde. Es el único truco que realmente dice "esto no es papel, es cerámica".
 *
 * Lo que NO se le añade, y no es pereza:
 *
 *   - COLORES PROPIOS, no. La piel de cartel impreso invierte la luminancia entera
 *     (`filtroObjeto: invert(1) hue-rotate(180deg)`), así que un color metido aquí sale por
 *     donde no se espera en 3 de las 8 pieles. El color lo pone la PIEL; el objeto pone el
 *     valor. Esa separación es lo que permite que la misma pieza funcione en papel, en
 *     plancha fotográfica, en cartel y en pantalla.
 *   - SOMBRAS "DE VERDAD" DENTRO DE UNA CARA, tampoco, y esto es física del formato: se
 *     dibuja en claro sobre transparente, así que más pintura = más CLARO. Una sombra no se
 *     añade encima, se consigue pintando menos. Por eso todo esto son degradados y no
 *     manchas oscuras.
 *
 * Los `id` de los degradados van prefijados: dentro de un `partido` hay dos SVG en el mismo
 * documento y los ids son globales — dos piezas con el mismo id se roban el degradado.
 */

// Aquí no hay tres constantes de valor: los tres valores viven dentro de los degradados de
// `Acabado`, que es justo la diferencia con las piezas planas.
const Lienzo: React.FC<{ ancho: number; vista: string; children: React.ReactNode }> = ({
  ancho,
  vista,
  children,
}) => {
  const [, , vw, vh] = vista.split(" ").map(Number);
  return (
    <svg width={ancho} height={(ancho * vh) / vw} viewBox={vista} style={{ display: "block", overflow: "visible" }}>
      {children}
    </svg>
  );
};

/**
 * Los recursos del acabado: dos degradados de luz, la trama y el desenfoque de la sombra.
 * Van juntos porque o se usan los cuatro o el objeto queda a medio terminar — una cara con
 * degradado al lado de otra plana se lee peor que las dos planas.
 */
const Acabado: React.FC<{ id: string; tinta: string }> = ({ id, tinta }) => (
  <defs>
    {/* la luz entra por arriba a la izquierda: el mismo ángulo en todas las caras */}
    <linearGradient id={`${id}-cara`} x1="0" y1="0" x2="0.65" y2="1">
      <stop offset="0%" stopColor={tinta} stopOpacity={0.95} />
      <stop offset="100%" stopColor={tinta} stopOpacity={0.58} />
    </linearGradient>
    <linearGradient id={`${id}-costado`} x1="0" y1="0" x2="1" y2="0.7">
      <stop offset="0%" stopColor={tinta} stopOpacity={0.56} />
      <stop offset="100%" stopColor={tinta} stopOpacity={0.3} />
    </linearGradient>
    <linearGradient id={`${id}-canto`} x1="0" y1="0" x2="0.3" y2="1">
      <stop offset="0%" stopColor={tinta} stopOpacity={0.78} />
      <stop offset="100%" stopColor={tinta} stopOpacity={0.48} />
    </linearGradient>
    {/* la trama: puntos de 1 px cada 6. Más gruesa se ve la trama en vez del objeto */}
    <pattern id={`${id}-trama`} width="6" height="6" patternUnits="userSpaceOnUse">
      <circle cx="1.5" cy="1.5" r="1" fill={tinta} opacity={0.5} />
    </pattern>
    <filter id={`${id}-difusa`} x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="16" />
    </filter>
  </defs>
);

/** La sombra proyectada: desenfocada y caída al lado contrario de la luz. */
const SombraLarga: React.FC<{ id: string; tinta: string; d: string }> = ({ id, tinta, d }) => (
  <path d={d} fill={tinta} opacity={0.3} filter={`url(#${id}-difusa)`} />
);

// ------------------------------------------------------------------ la taza

export const TazaAcabada: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  const id = "acTz";
  const cuerpo = "M 288 266 L 466 266 L 442 388 L 312 388 Z";
  return (
    <Lienzo ancho={ancho} vista="170 110 420 350">
      <Acabado id={id} tinta={t} />
      {/* la sombra, tirada hacia la derecha porque la luz entra por la izquierda */}
      <SombraLarga id={id} tinta={t} d="M 300 402 L 560 396 C 600 404 600 428 548 436 L 300 436 Z" />

      <g fill="none" stroke={t} strokeWidth={5} strokeLinecap="round" opacity={0.3}>
        <path d="M 344 232 C 326 208 362 194 344 170" />
        <path d="M 398 234 C 380 210 416 196 398 172" />
      </g>

      {/* el asa, con su propio degradado: en plano se leía como un alambre */}
      <path d="M 452 288 C 512 282 516 358 452 356" fill="none" stroke={`url(#${id}-costado)`} strokeWidth={24} />
      <path d="M 452 288 C 512 282 516 358 452 356" fill="none" stroke={t} strokeWidth={26} opacity={0.14} />

      {/* el cuerpo */}
      <path d={cuerpo} fill={`url(#${id}-cara)`} />
      <path d={cuerpo} fill={`url(#${id}-trama)`} opacity={0.1} />
      {/* el costado en sombra, degradado hacia el borde */}
      <path d="M 404 266 L 466 266 L 442 388 L 392 388 Z" fill={`url(#${id}-costado)`} />
      {/*
        EL REFLEJO. Una banda clara pegada al borde iluminado. Es lo único de los cuatro
        trucos que dice "loza" en vez de "cartón": la cerámica tiene un brillo largo y
        estrecho, no un degradado suave.
      */}
      <linearGradient id="acTz-brillo" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor={t} stopOpacity={0.55} />
        <stop offset="100%" stopColor={t} stopOpacity={0.05} />
      </linearGradient>
      <path d="M 314 278 L 326 278 L 316 372 L 304 372 Z" fill="url(#acTz-brillo)" />
      {/* la oclusión del fondo: la taza se oscurece justo donde apoya */}
      <path d="M 312 388 L 442 388 L 438 364 L 316 364 Z" fill={t} opacity={0.1} />

      <ellipse cx={377} cy={266} rx={89} ry={23} fill={`url(#${id}-canto)`} />
      <ellipse cx={377} cy={266} rx={70} ry={17} fill={acento} opacity={0.85} />
      {/* el café también tiene luz: un filo claro en el borde de atrás */}
      <path d="M 320 262 C 344 252 410 252 434 262" fill="none" stroke={t} strokeWidth={3} opacity={0.4} />

      <ellipse cx={377} cy={400} rx={148} ry={34} fill={`url(#${id}-costado)`} />
      <ellipse cx={377} cy={394} rx={148} ry={34} fill={`url(#${id}-canto)`} />
      <ellipse cx={377} cy={394} rx={148} ry={34} fill={`url(#${id}-trama)`} opacity={0.1} />

      <g fill="none" stroke={t} strokeWidth={2.8} opacity={0.92}>
        <path d={cuerpo} />
        <ellipse cx={377} cy={266} rx={89} ry={23} />
        <ellipse cx={377} cy={394} rx={148} ry={34} />
      </g>
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la casa

export const CasaAcabada: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  const id = "acCs";
  const tejas = Array.from({ length: 9 });
  return (
    <Lienzo ancho={ancho} vista="80 90 600 420">
      <Acabado id={id} tinta={t} />
      <SombraLarga id={id} tinta={t} d="M 200 440 L 620 410 C 668 420 664 452 600 462 L 200 468 Z" />

      <rect x={462} y={96} width={42} height={84} fill={`url(#${id}-costado)`} />
      <rect x={454} y={88} width={58} height={16} fill={`url(#${id}-canto)`} />
      <g fill="none" stroke={t} strokeWidth={2.6} opacity={0.9}>
        <rect x={462} y={96} width={42} height={84} />
        <rect x={454} y={88} width={58} height={16} />
      </g>

      {/* el tejado, ahora CON TEJAS: es la textura que más se nota porque es la cara mayor */}
      <polygon points="150,250 348,136 556,136 380,250" fill={`url(#${id}-canto)`} />
      <g stroke={t} strokeWidth={2} opacity={0.26}>
        {tejas.map((_, i) => (
          <line key={i} x1={150 + (i + 1) * 22} y1={250 - (i + 1) * 12.6} x2={380 + (i + 1) * 20} y2={250 - (i + 1) * 12.6} />
        ))}
      </g>
      <polygon points="150,250 348,136 380,250" fill={t} opacity={0.22} />
      <polygon points="348,136 556,136 592,250 380,250" fill={`url(#${id}-costado)`} />
      <g stroke={t} strokeWidth={2} opacity={0.2}>
        {tejas.slice(0, 6).map((_, i) => (
          <line key={i} x1={380 + i * 36} y1={250} x2={348 + i * 36} y2={136} />
        ))}
      </g>

      {/* la fachada */}
      <rect x={166} y={250} width={214} height={194} fill={`url(#${id}-cara)`} />
      <rect x={166} y={250} width={214} height={194} fill={`url(#${id}-trama)`} opacity={0.12} />
      {/*
        LA OCLUSIÓN DEL ALERO. Una franja justo bajo el tejado, pintada con MENOS tinta.
        Es la que más trabajo hace de las cuatro: sin ella el tejado parece posado encima y
        con ella parece que cuelga por delante.
      */}
      <rect x={166} y={250} width={214} height={26} fill={t} opacity={0.1} />
      <polygon points="380,250 578,250 578,408 380,444" fill={`url(#${id}-costado)`} />
      <polygon points="380,250 578,250 578,408 380,444" fill={`url(#${id}-trama)`} opacity={0.08} />

      <rect x={200} y={330} width={66} height={114} fill={`url(#${id}-canto)`} />
      <rect x={200} y={330} width={66} height={114} fill="none" stroke={t} strokeWidth={2.4} opacity={0.9} />
      <circle cx={256} cy={390} r={5} fill={t} opacity={0.95} />

      <rect x={300} y={312} width={58} height={58} fill={acento} opacity={0.85} />
      {/* la luz que sale de la ventana y cae en la fachada: pintar MÁS, que aquí es aclarar */}
      <polygon points="300,370 358,370 374,410 288,410" fill={t} opacity={0.12} />
      <g stroke={t} strokeWidth={2.6} opacity={0.9}>
        <line x1={329} y1={312} x2={329} y2={370} />
        <line x1={300} y1={341} x2={358} y2={341} />
      </g>
      <polygon points="430,312 500,312 500,364 430,370" fill={t} opacity={0.2} />
      <polygon points="430,312 500,312 500,364 430,370" fill="none" stroke={t} strokeWidth={2.2} opacity={0.6} />

      <g fill="none" stroke={t} strokeWidth={2.8} opacity={0.92}>
        <rect x={166} y={250} width={214} height={194} />
        <polygon points="380,250 578,250 578,408 380,444" />
        <polygon points="150,250 348,136 556,136 592,250" />
      </g>
    </Lienzo>
  );
};
