import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";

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

/**
 * LA CÁMARA.
 *
 * Raymond: *"con ese detalle que junto con la animación podemos hacer un formato fluido como
 * grabado que parezca con estabilizador"*. Eso no es un efecto de entrada, es movimiento
 * CONTINUO — y es lo que separa "animación de vectores" de "metraje".
 *
 * Dos cosas sumadas, y las dos hacen falta:
 *
 *   1. UN DOLLY LENTO. Acercamiento constante y pequeñísimo (2 % en toda la escena). Si se
 *      nota, está mal; lo que tiene que notarse es que la imagen NUNCA está quieta.
 *   2. LA DERIVA DEL OPERADOR. Dos senos de periodo que no es múltiplo uno del otro, con
 *      amplitudes de pocos píxeles. Un solo seno se oye como un bucle a los tres segundos;
 *      dos que no cierran a la vez no se repiten dentro del reel. Eso es exactamente lo que
 *      hace un estabilizador: no quita el movimiento del cuerpo, lo suaviza.
 *
 * Y el PARALLAX, que es lo que convierte las dos cosas de arriba en profundidad de verdad:
 * cada capa multiplica el movimiento por su factor. Lo que está delante se mueve casi el
 * doble, el fondo apenas un tercio. Sin esto la escena entera se desliza como una postal y
 * no hay nada que ganar con haberla dibujado en capas.
 */
const camara = (frame: number, fps: number, vigor: number) => {
  const t = frame / Math.max(1, fps);
  return {
    // el push-in: crece con el CUADRADO del vigor, porque un acercamiento se percibe por
    // cuánto cambia el encuadre, no por su velocidad
    escala: 1 + t * 0.006 * vigor * vigor,
    // el paneo: una dirección dominante y constante. Sin él solo hay flotación, y la
    // flotación sola se lee como "la imagen respira", no como "alguien está grabando esto"
    travel: t * 5.2 * vigor,
    x:
      (Math.sin(t * 0.61) * 7 + Math.sin(t * 1.13 + 1.2) * 3.1) * vigor +
      // LA MICRO-VIBRACIÓN. Una mano real tiembla deprisa, no solo flota: son los términos
      // de alta frecuencia los que hacen que se lea como cámara en mano y no como una grúa.
      // Amplitud de 1-2 px: más, y es un terremoto de parodia.
      (Math.sin(t * 7.3) * 1.3 + Math.sin(t * 11.9 + 0.6) * 0.8) * vigor,
    y:
      (Math.cos(t * 0.47) * 5 + Math.sin(t * 0.97 + 0.4) * 2.2) * vigor +
      (Math.cos(t * 8.1 + 1.1) * 1.1 + Math.sin(t * 13.3) * 0.6) * vigor,
    // el roll: grados. La cámara en mano SIEMPRE se inclina un poco, y es lo que más vende
    // que haya una persona detrás. Medio grado ya se nota; dos marean
    giro: (Math.sin(t * 0.53 + 0.7) * 0.17 + Math.sin(t * 0.31) * 0.1) * vigor,
  };
};

export const VIGOR_POR_DEFECTO = 7;
const CamaraCtx = React.createContext(VIGOR_POR_DEFECTO);

/**
 * Una capa a su profundidad. `f` es cuánto le afecta la cámara: 1,9 lo que está pegado al
 * objetivo, 1 el tema, 0,3 el fondo.
 *
 * El `transform` se escribe a mano y no con `style`: dentro de un SVG la propiedad CSS
 * `scale` suelta no crea el mismo origen que el atributo, y las capas se iban cada una por
 * su lado.
 */
const Capa: React.FC<{ f: number; cx: number; cy: number; children: React.ReactNode }> = ({
  f,
  cx,
  cy,
  children,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const vigor = React.useContext(CamaraCtx);
  const c = camara(frame, fps, vigor);
  const previo = camara(frame - 1, fps, vigor);
  const e = 1 + (c.escala - 1) * f;
  const dx = (c.x - c.travel) * f;
  const dy = c.y * f;
  /*
    MOTION BLUR DIRECCIONAL, y no es un adorno: sin él, el movimiento rápido se ve a SALTOS
    (cada fotograma es nítido y el ojo los lee de uno en uno) por muchos fps que tenga. Lo
    que una cámara real hace durante la exposición es emborronar en la dirección del
    movimiento, y eso es exactamente lo que se lee como "velocidad".

    No hace falta renderizar sub-fotogramas, que sería carísimo: la velocidad se sabe
    restando la posición del fotograma anterior, y `feGaussianBlur` acepta una desviación
    distinta en X y en Y — o sea, un desenfoque con dirección, que es lo que es.
  */
  const vx = Math.abs(dx - (previo.x - previo.travel) * f);
  const vy = Math.abs(dy - previo.y * f);
  const bx = Math.min(9, vx * 0.55);
  const by = Math.min(9, vy * 0.55);
  const id = React.useId().replace(/[^a-zA-Z0-9]/g, "");
  const conBlur = bx > 0.35 || by > 0.35;
  // el roll se reparte por capa igual que todo lo demás: si el fondo girase lo mismo que el
  // primer plano, la escena sería una sola foto inclinándose
  const giro = c.giro * f;
  return (
    <g
      transform={`translate(${dx.toFixed(2)} ${dy.toFixed(2)}) rotate(${giro.toFixed(3)} ${cx} ${cy}) translate(${cx} ${cy}) scale(${e.toFixed(4)}) translate(${-cx} ${-cy})`}
      filter={conBlur ? `url(#mb${id})` : undefined}
    >
      {conBlur && (
        <defs>
          <filter id={`mb${id}`} x="-25%" y="-25%" width="150%" height="150%">
            <feGaussianBlur stdDeviation={`${bx.toFixed(2)} ${by.toFixed(2)}`} />
          </filter>
        </defs>
      )}
      {children}
    </g>
  );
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

export const CasaCine: React.FC<{ acento?: string; ancho?: number; vigor?: number }> = ({
  ancho = 720,
  vigor = VIGOR_POR_DEFECTO,
}) => {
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
    <CamaraCtx.Provider value={vigor}>
    <Fotograma ancho={ancho} vista={V} id={id}>
      <rect x={0} y={0} width={760} height={560} fill={`url(#${id}-cielo)`} />

      <Capa f={0.3} cx={380} cy={300}>
      {/* CAPA 3 — el fondo, lavado por la atmósfera: una loma y dos árboles apenas */}
      <path d="M 0 392 C 160 356 300 372 420 388 C 540 404 672 386 760 366 L 760 420 L 0 420 Z" fill={C.niebla} opacity={0.22} />
      <g fill={C.niebla} opacity={0.3}>
        <path d="M 60 392 C 60 346 96 330 96 330 C 96 330 132 346 132 392 Z" />
        <path d="M 648 388 C 648 348 678 332 678 332 C 678 332 708 348 708 388 Z" />
      </g>

      </Capa>

      <Capa f={1} cx={380} cy={330}>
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

      </Capa>

      {/*
        CAPA 1 — delante y en negro puro: la rama. La profundidad es esto, no el dibujo.
        Con f = 1,9 se mueve casi el doble que la casa: es el trozo que de verdad hace que se
        lea como una cámara desplazándose y no como una postal deslizándose entera.
      */}
      <Capa f={1.9} cx={100} cy={120}>
      <path
        d="M 0 70 C 90 96 128 60 196 92 C 164 96 150 112 120 108 C 142 124 140 142 160 150
           C 120 150 96 126 68 120 C 86 142 84 158 96 172 C 62 150 44 112 0 104 Z"
        fill={C.frente}
      />
      </Capa>
      {/* la viñeta NO se mueve: va pegada al objetivo, como el borde del encuadre */}
      <rect x={0} y={0} width={760} height={560} fill={`url(#${id}-vineta)`} />
    </Fotograma>
    </CamaraCtx.Provider>
  );
};

// ------------------------------------------------------------------ la taza, a contraluz

export const TazaCine: React.FC<{ acento?: string; ancho?: number; vigor?: number }> = ({
  ancho = 720,
  vigor = VIGOR_POR_DEFECTO,
}) => {
  const id = "cnTz";
  const V = "0 0 760 560";
  const cuerpo = "M 252 268 C 248 356 272 424 322 448 C 364 468 442 468 484 446 C 534 420 558 352 554 268 Z";
  return (
    <CamaraCtx.Provider value={vigor}>
    <Fotograma ancho={ancho} vista={V} id={id}>
      <rect x={0} y={0} width={760} height={560} fill={`url(#${id}-cielo)`} />
      {/* el haz: la luz entra por la izquierda y se ve el aire. Al fondo, se mueve poco */}
      <Capa f={0.35} cx={200} cy={280}>
        <polygon points="0,40 250,0 470,560 0,560" fill={C.calido} opacity={0.07} filter={`url(#${id}-glow)`} />
      </Capa>
      <Capa f={1} cx={400} cy={330}>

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
      </Capa>
      <rect x={0} y={0} width={760} height={560} fill={`url(#${id}-vineta)`} />
    </Fotograma>
    </CamaraCtx.Provider>
  );
};

// ------------------------------------------------------------------ el local, de noche

/**
 * EL MISMO LOCAL, cerrado y con cola. En modo cine y de noche, que es cuando un negocio
 * tiene algo que enseñar: la luz del escaparate es la única fuente del cuadro.
 *
 * Y el contraluz resuelve de regalo el problema de dibujar gente. §20 dejó descartado el
 * personaje que ACTÚA porque con código no se llega a animación dibujada a mano. Una
 * silueta RECORTADA CONTRA LA LUZ no tiene cara, ni gesto, ni ropa, ni piel que acertar: es
 * una mancha negra con una forma humana, y eso es lo que de verdad se ve en una calle de
 * noche. Lo que en la versión plana era una limitación, aquí es la técnica correcta.
 *
 * Las dos versiones comparten la geometría entera, como manda la regla del par: mismo
 * toldo, mismo escaparate, misma puerta. Lo único que cambia es si hay alguien y cuánta luz
 * sale por la puerta.
 */
export const LocalCine: React.FC<{ acento?: string; ancho?: number; lleno?: boolean; vigor?: number }> = ({
  ancho = 720,
  lleno = false,
  vigor = VIGOR_POR_DEFECTO,
}) => {
  const id = lleno ? "cnLcL" : "cnLc";
  const V = "0 0 760 560";
  const cola = [
    { x: 300, alto: 150, ancho: 46 },
    { x: 238, alto: 138, ancho: 42 },
    { x: 180, alto: 146, ancho: 44 },
    { x: 122, alto: 134, ancho: 40 },
  ];
  return (
    <CamaraCtx.Provider value={vigor}>
    <Fotograma ancho={ancho} vista={V} id={id}>
      <rect x={0} y={0} width={760} height={560} fill={`url(#${id}-cielo)`} />

      {/* CAPA 3 — la calle de enfrente: una masa y una farola. Apenas se ve, y ese es el punto */}
      <Capa f={0.3} cx={380} cy={200}>
        <rect x={40} y={96} width={300} height={190} fill={C.niebla} opacity={0.17} />
        <rect x={520} y={120} width={210} height={166} fill={C.niebla} opacity={0.13} />
        <g opacity={0.5}>
          <circle cx={676} cy={150} r={26} fill={C.calido} filter={`url(#${id}-glow)`} />
          <circle cx={676} cy={150} r={8} fill={C.calidoFuerte} />
          <rect x={672} y={158} width={6} height={150} fill={C.masa} />
        </g>
      </Capa>

      {/* CAPA 2 — el local */}
      <Capa f={1} cx={380} cy={340}>
        {/* el aire encendido alrededor del escaparate */}
        <ellipse cx={330} cy={400} rx={230} ry={130} fill={C.calido} opacity={0.12} filter={`url(#${id}-glow)`} />

        {/* la fachada, en masa */}
        <rect x={96} y={168} width={568} height={312} fill={C.masa} />
        {/* el rótulo: apagado, solo con su filo de luz. Nunca el nombre de un cliente */}
        <rect x={160} y={186} width={440} height={54} fill={C.frente} />
        <line x1={160} y1={186} x2={600} y2={186} stroke={C.rim} strokeWidth={3} />
        <rect x={214} y={202} width={300} height={22} fill={C.rimSuave} opacity={0.35} />

        {/* el toldo: masa negra con el filo de luz por arriba */}
        <polygon points="112,252 648,252 680,320 80,320" fill={C.frente} />
        <line x1={112} y1={252} x2={648} y2={252} stroke={C.rim} strokeWidth={3.4} />
        <path
          d="M 80 320 q 25 22 50 0 q 25 22 50 0 q 25 22 50 0 q 25 22 50 0 q 25 22 50 0 q 25 22 50 0
             q 25 22 50 0 q 25 22 50 0 q 25 22 50 0 q 25 22 50 0 q 25 22 50 0 q 25 22 50 0"
          fill={C.frente}
        />

        {/*
          EL ESCAPARATE: la única fuente de luz, y por tanto lo más claro del cuadro. El
          glow va primero y el cristal encima, que es el orden en que se construye una luz
          práctica — al revés, el resplandor se come el cristal.
        */}
        <rect x={150} y={332} width={266} height={130} fill={C.calido} opacity={0.8} filter={`url(#${id}-glow)`} />
        <rect x={150} y={332} width={266} height={130} fill={C.calido} />
        <rect x={158} y={340} width={250} height={54} fill={C.calidoFuerte} opacity={0.55} />
        <line x1={283} y1={332} x2={283} y2={462} stroke={C.frente} strokeWidth={5} />
        {/* dos bultos dentro, en silueta: un local vacío de verdad no tiene nada dentro */}
        <rect x={186} y={400} width={54} height={62} fill={C.frente} opacity={0.75} />
        <rect x={322} y={392} width={46} height={70} fill={C.frente} opacity={0.75} />

        {/* la puerta: abierta con la cola, casi cerrada sin ella */}
        <rect x={466} y={330} width={118} height={132} fill={C.masa} />
        <rect x={466} y={330} width={lleno ? 118 : 26} height={132} fill={C.calido} opacity={lleno ? 0.95 : 0.5} />
        <rect x={466} y={330} width={118} height={132} fill="none" stroke={C.rimSuave} strokeWidth={3} />

        {/* la acera, y el reflejo del escaparate en el suelo: es lo que dice "de noche" */}
        <rect x={0} y={462} width={760} height={98} fill={C.suelo} />
        <line x1={0} y1={462} x2={760} y2={462} stroke={C.rimSuave} strokeWidth={2} opacity={0.4} />
        <ellipse cx={288} cy={486} rx={190} ry={20} fill={C.calido} opacity={0.17} filter={`url(#${id}-glow)`} />
        <ellipse cx={524} cy={490} rx={96} ry={14} fill={C.calido} opacity={lleno ? 0.2 : 0.1} filter={`url(#${id}-glow)`} />

        {/*
          LA COLA, en negro puro contra la luz. Sin cara, sin gesto y sin animación propia:
          en contraluz no hay nada de eso que dibujar, y por eso aquí sí funciona.
        */}
        {lleno &&
          cola.map((p) => {
            const rCabeza = p.ancho * 0.3;
            const hombro = 462 - p.alto + rCabeza * 2.2;
            return (
              <g key={p.x} fill={C.frente}>
                <path
                  d={`M ${p.x - p.ancho / 2} 462
                      L ${p.x - p.ancho / 2} ${hombro + 8}
                      C ${p.x - p.ancho / 2} ${hombro - 10} ${p.x + p.ancho / 2} ${hombro - 10} ${p.x + p.ancho / 2} ${hombro + 8}
                      L ${p.x + p.ancho / 2} 462 Z`}
                />
                <circle cx={p.x} cy={462 - p.alto + rCabeza} r={rCabeza} />
              </g>
            );
          })}
      </Capa>

      {/*
        CAPA 1 — un carro aparcado, cortado por la esquina. Da la calle entera y es lo que
        más se mueve (f = 1,9), que es de donde sale la sensación de cámara.

        La primera versión era solo una curva baja y se leía como una loma negra. Lo que
        hace reconocible un carro recortado contra una luz es el ESCALÓN del techo a la
        cabina y la rueda asomando: sin los dos, cualquier silueta tumbada es un montículo.
      */}
      <Capa f={1.9} cx={200} cy={520}>
        <path
          d="M -40 560 L -40 500
             C 20 498 48 494 70 476
             C 96 454 180 450 212 474
             C 240 494 272 498 320 502
             L 320 560 Z"
          fill={C.frente}
        />
        <path
          d="M -40 500 C 20 498 48 494 70 476 C 96 454 180 450 212 474 C 240 494 272 498 320 502"
          fill="none"
          stroke={C.rimSuave}
          strokeWidth={3}
          opacity={0.6}
        />
        {/* la ventanilla: el hueco que confirma que es una cabina y no un bulto */}
        <path d="M 92 474 C 108 460 134 458 150 460 L 150 474 Z" fill={C.rimSuave} opacity={0.3} />
        {/* la rueda, asomando por debajo del faldón */}
        <circle cx={246} cy={530} r={34} fill={C.frente} />
        <path d="M 212 530 A 34 34 0 0 1 280 530" fill="none" stroke={C.rimSuave} strokeWidth={3} opacity={0.5} />
      </Capa>
      <rect x={0} y={0} width={760} height={560} fill={`url(#${id}-vineta)`} />
    </Fotograma>
    </CamaraCtx.Provider>
  );
};
