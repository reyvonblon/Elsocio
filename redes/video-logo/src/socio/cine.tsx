import React from "react";

/**
 * PRUEBA "CINE" (fuera del cerebro, como `acabado.tsx` y `color.tsx`).
 *
 * Raymond, sobre hasta dónde llevar el repertorio: *"el que lo haga ver mejor y más HD, más
 * netflix"*. Eso no es ninguna de las cuatro opciones que le propuse, es un CRITERIO — y
 * apunta al lado contrario del que yo había asumido.
 *
 * Porque "Netflix" no es la taza verde menta. El look de catálogo de una serie es:
 *
 *   1. UNA sola fuente de luz, y que se note de dónde viene.
 *   2. PALETA DE UN COLOR. Casi todo en un gris azulado frío, y un único cálido —la luz
 *      práctica, las ventanas encendidas— que se lleva toda la atención. Dos colores
 *      peleando es lo que hace que algo parezca infografía.
 *   3. NEGROS DE VERDAD y un borde de luz (`rim light`) en el canto que da al foco. Eso es lo
 *      que separa un objeto de su fondo sin dibujarle un contorno.
 *   4. PROFUNDIDAD POR CAPAS: algo delante en silueta, el tema en medio, el fondo lavado por
 *      la atmósfera. Una sola capa siempre se ve plana, por bien dibujada que esté.
 *
 * Y lo de "más HD" no se arregla con píxeles: el render ya sale a 1080×1920. La nitidez que
 * se percibe en pantalla es CONTRASTE LOCAL —un borde claro pegado a uno oscuro—, no
 * resolución. Por eso esto se ve más definido que la versión plana aunque tenga los mismos
 * píxeles.
 *
 * DECISIÓN DE DISEÑO IMPORTANTE: estas piezas traen su propio FOTOGRAMA (un fondo oscuro con
 * sus bordes), igual que `foto` y `pedido`. Eso resuelve de golpe el problema que tenía la
 * versión a color: no hay que pelearse con el `filtroObjeto` de cada piel, porque la pieza no
 * se tiñe — se incrusta, como una foto pegada en el cartel.
 */

const C = {
  cielo0: "#1B2634",
  cielo1: "#0B0F15",
  suelo: "#0A0D12",
  masa: "#0E141C",
  masaClara: "#19222E",
  frente: "#05070A",
  rim: "#93AFC9",
  rimSuave: "#4B6076",
  calido: "#FFB55C",
  calidoFuerte: "#FFD9A0",
  niebla: "#2B3A4D",
};

const Fotograma: React.FC<{ ancho: number; vista: string; id: string; children: React.ReactNode }> = ({
  ancho,
  vista,
  id,
  children,
}) => {
  const [, , vw, vh] = vista.split(" ").map(Number);
  return (
    <svg width={ancho} height={(ancho * vh) / vw} viewBox={vista} style={{ display: "block" }}>
      <defs>
        {/* el cielo: el degradado hace la mitad del trabajo de "esto es un plano, no un icono" */}
        <linearGradient id={`${id}-cielo`} x1="0" y1="0" x2="0.3" y2="1">
          <stop offset="0%" stopColor={C.cielo0} />
          <stop offset="62%" stopColor={C.cielo1} />
          <stop offset="100%" stopColor={C.suelo} />
        </linearGradient>
        {/* el resplandor de las luces prácticas */}
        <filter id={`${id}-glow`} x="-120%" y="-120%" width="340%" height="340%">
          <feGaussianBlur stdDeviation="22" />
        </filter>
        <filter id={`${id}-glowFino`} x="-120%" y="-120%" width="340%" height="340%">
          <feGaussianBlur stdDeviation="7" />
        </filter>
        {/* la viñeta: oscurece las esquinas y empuja la mirada al centro */}
        <radialGradient id={`${id}-vineta`} cx="0.5" cy="0.48" r="0.76">
          <stop offset="55%" stopColor="#000" stopOpacity={0} />
          <stop offset="100%" stopColor="#000" stopOpacity={0.72} />
        </radialGradient>
        <clipPath id={`${id}-marco`}>
          <rect x={vista.split(" ")[0]} y={vista.split(" ")[1]} width={vw} height={vh} rx={18} />
        </clipPath>
      </defs>
      <g clipPath={`url(#${id}-marco)`}>{children}</g>
    </svg>
  );
};

// ------------------------------------------------------------------ la casa, de noche

export const CasaCine: React.FC<{ acento?: string; ancho?: number }> = ({ ancho = 720 }) => {
  const id = "cnCs";
  const V = "0 0 760 560";
  // las ventanas encendidas: la ÚNICA fuente de color del cuadro
  const luces = [
    { x: 212, y: 318, w: 44, h: 54 },
    { x: 282, y: 318, w: 44, h: 54 },
    { x: 452, y: 330, w: 40, h: 48 },
    { x: 246, y: 410, w: 50, h: 46 },
  ];
  return (
    <Fotograma ancho={ancho} vista={V} id={id}>
      <rect x={0} y={0} width={760} height={560} fill={`url(#${id}-cielo)`} />

      {/* CAPA 3 — el fondo, lavado por la atmósfera: una loma y dos árboles apenas */}
      <path d="M 0 392 C 160 356 300 372 420 388 C 540 404 672 386 760 366 L 760 420 L 0 420 Z" fill={C.niebla} opacity={0.22} />
      <g fill={C.niebla} opacity={0.3}>
        <path d="M 60 392 C 60 346 96 330 96 330 C 96 330 132 346 132 392 Z" />
        <path d="M 648 388 C 648 348 678 332 678 332 C 678 332 708 348 708 388 Z" />
      </g>

      {/* el halo general de la casa: la luz que se escapa y tiñe el aire a su alrededor */}
      <ellipse cx={356} cy={372} rx={210} ry={120} fill={C.calido} opacity={0.1} filter={`url(#${id}-glow)`} />

      {/* CAPA 2 — LA CASA. Masa casi negra: el volumen lo hacen los bordes de luz, no el relleno */}
      <polygon points="150,300 356,176 562,300" fill={C.masa} />
      <rect x={176} y={300} width={360} height={176} fill={C.masa} />
      <polygon points="536,300 562,300 562,462 536,476" fill={C.masaClara} />
      {/* el ala baja de la derecha: una segunda masa que rompe la silueta simétrica */}
      <rect x={536} y={372} width={118} height={104} fill={C.frente} />
      <polygon points="524,382 596,338 668,382" fill={C.frente} />

      {/*
        EL RIM LIGHT. Un filo claro en el canto que mira al foco (arriba a la izquierda) y
        nada más. Es lo que separa la casa del cielo sin dibujarle contorno, y lo que hace
        que se vea nítida en pantalla: un borde claro pegado a uno oscuro.
      */}
      <g stroke={C.rim} strokeWidth={3.4} fill="none" strokeLinecap="round">
        <path d="M 150 300 L 356 176" />
        <path d="M 176 300 L 176 476" />
        <path d="M 524 382 L 596 338" />
      </g>
      <g stroke={C.rimSuave} strokeWidth={2.4} fill="none">
        <path d="M 356 176 L 562 300" opacity={0.55} />
        <path d="M 596 338 L 668 382" opacity={0.5} />
        <path d="M 176 300 L 536 300" opacity={0.45} />
      </g>
      {/* la chimenea */}
      <rect x={430} y={204} width={34} height={64} fill={C.masa} />
      <line x1={430} y1={204} x2={430} y2={268} stroke={C.rim} strokeWidth={3} />
      <line x1={426} y1={204} x2={468} y2={204} stroke={C.rim} strokeWidth={3} />

      {/* las luces prácticas, con su resplandor: primero el glow, luego el cristal */}
      {luces.map((l, i) => (
        <g key={i}>
          <rect x={l.x} y={l.y} width={l.w} height={l.h} fill={C.calido} filter={`url(#${id}-glow)`} opacity={0.75} />
          <rect x={l.x} y={l.y} width={l.w} height={l.h} fill={C.calido} />
          <rect x={l.x + 3} y={l.y + 3} width={l.w - 6} height={l.h * 0.4} fill={C.calidoFuerte} opacity={0.85} />
          <line x1={l.x + l.w / 2} y1={l.y} x2={l.x + l.w / 2} y2={l.y + l.h} stroke={C.masa} strokeWidth={3} />
        </g>
      ))}
      {/* la puerta entreabierta: una cuña de luz saliendo. Cuesta dos trazos y cuenta algo */}
      <rect x={352} y={392} width={46} height={84} fill={C.masa} />
      <polygon points="378,392 398,392 398,476 378,476" fill={C.calido} />
      <polygon points="378,476 398,476 452,560 360,560" fill={C.calido} opacity={0.17} filter={`url(#${id}-glowFino)`} />

      {/* el suelo y el reflejo cálido de las ventanas sobre él */}
      <rect x={0} y={476} width={760} height={84} fill={C.suelo} />
      <ellipse cx={356} cy={486} rx={240} ry={22} fill={C.calido} opacity={0.14} filter={`url(#${id}-glow)`} />
      <line x1={0} y1={476} x2={760} y2={476} stroke={C.rimSuave} strokeWidth={2} opacity={0.4} />

      {/* CAPA 1 — delante y en negro puro: la rama. La profundidad es esto, no el dibujo */}
      <path
        d="M 0 70 C 90 96 128 60 196 92 C 164 96 150 112 120 108 C 142 124 140 142 160 150
           C 120 150 96 126 68 120 C 86 142 84 158 96 172 C 62 150 44 112 0 104 Z"
        fill={C.frente}
      />
      <rect x={0} y={0} width={760} height={560} fill={`url(#${id}-vineta)`} />
    </Fotograma>
  );
};

// ------------------------------------------------------------------ la taza, a contraluz

export const TazaCine: React.FC<{ acento?: string; ancho?: number }> = ({ ancho = 720 }) => {
  const id = "cnTz";
  const V = "0 0 760 560";
  const cuerpo = "M 252 268 C 248 356 272 424 322 448 C 364 468 442 468 484 446 C 534 420 558 352 554 268 Z";
  return (
    <Fotograma ancho={ancho} vista={V} id={id}>
      <rect x={0} y={0} width={760} height={560} fill={`url(#${id}-cielo)`} />
      {/* el haz: la luz entra por la izquierda y se ve el aire */}
      <polygon points="0,40 250,0 470,560 0,560" fill={C.calido} opacity={0.07} filter={`url(#${id}-glow)`} />

      {/* el vapor, ILUMINADO contra el fondo oscuro: a contraluz es lo que más se ve */}
      <g fill="none" stroke={C.calidoFuerte} strokeWidth={7} strokeLinecap="round" opacity={0.5}>
        <path d="M 356 232 C 330 196 382 172 356 128" />
        <path d="M 430 236 C 404 200 456 176 430 132" />
      </g>
      <g fill="none" stroke={C.calidoFuerte} strokeWidth={14} strokeLinecap="round" opacity={0.12} filter={`url(#${id}-glowFino)`}>
        <path d="M 356 232 C 330 196 382 172 356 128" />
        <path d="M 430 236 C 404 200 456 176 430 132" />
      </g>

      {/* el asa y el cuerpo, en masa oscura */}
      {/*
        El cuerpo NO puede ir en la masa más oscura. En la primera pasada la taza iba del
        mismo valor que el fondo y a tamaño de columna era una mancha: solo se veían el filo
        de luz y el café. Un objeto a contraluz sigue necesitando SILUETA — se le sube el
        valor al cuerpo y se le deja el lado derecho en la masa oscura, que es donde no llega
        la luz. Es la misma lección de §20: lo que importa tiene que leerse.
      */}
      <path d="M 548 300 C 630 288 652 400 552 418" fill="none" stroke={C.masaClara} strokeWidth={40} strokeLinecap="round" />
      <path d={cuerpo} fill={C.masaClara} />
      <path d="M 452 272 C 462 356 448 424 400 460 C 448 464 478 456 484 446 C 534 420 558 352 554 268 Z" fill={C.masa} />
      {/* el borde de luz: solo en el canto izquierdo, que es por donde entra */}
      <g stroke={C.rim} fill="none" strokeLinecap="round">
        <path d="M 252 268 C 248 356 272 424 322 448" strokeWidth={5} />
        <path d="M 548 300 C 630 288 652 400 552 418" strokeWidth={3} opacity={0.5} />
      </g>
      <path d="M 484 446 C 534 420 558 352 554 268" fill="none" stroke={C.rimSuave} strokeWidth={2.6} opacity={0.5} />

      {/* la boca y el café: el café devuelve la luz, es el punto más claro del cuadro */}
      <ellipse cx={403} cy={268} rx={151} ry={42} fill={C.masaClara} />
      <ellipse cx={403} cy={270} rx={124} ry={32} fill="#2A1B12" />
      <ellipse cx={356} cy={262} rx={62} ry={15} fill={C.calido} opacity={0.5} filter={`url(#${id}-glowFino)`} />
      <path d="M 300 262 C 330 248 400 246 436 256" fill="none" stroke={C.calidoFuerte} strokeWidth={4} opacity={0.75} />
      <ellipse cx={403} cy={268} rx={151} ry={42} fill="none" stroke={C.rim} strokeWidth={3} opacity={0.6} />

      {/* el plato, y la mesa que devuelve un reflejo largo */}
      <ellipse cx={403} cy={470} rx={196} ry={34} fill={C.masa} />
      <path d="M 207 470 C 240 452 566 452 599 470" fill="none" stroke={C.rim} strokeWidth={3} opacity={0.4} />
      <ellipse cx={403} cy={492} rx={150} ry={16} fill={C.calido} opacity={0.12} filter={`url(#${id}-glow)`} />
      <rect x={0} y={0} width={760} height={560} fill={`url(#${id}-vineta)`} />
    </Fotograma>
  );
};
