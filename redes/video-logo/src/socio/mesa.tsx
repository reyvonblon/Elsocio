import React from "react";
import { PALETA } from "../objetos/piezas";

/**
 * LO QUE SE VE CUANDO SE HABLA DE UN RESTAURANTE O UN BAR: el plato, la mesa puesta, la taza
 * y la barra.
 *
 * `nichos/contenido-restaurantes-bares.md` se contaba con `galeria` y `foto`, que hablan de
 * fotos, no de comida. Misma regla de §20: si la voz nombra una cosa concreta, esa cosa se
 * dibuja.
 *
 * Receta: planos que TAPAN, tres valores de la misma tinta (cara 0,82 · costado 0,46 ·
 * canto 0,62), lo importante es lo más marcado del cuadro, y pocas cosas — a 376 px el
 * detalle es una mancha.
 *
 * El par con dos lecturas es `plato` / `platoOk`: EL MISMO plato con LOS MISMOS tres
 * elementos, servido a lo que salga y emplatado. Dos platos distintos dirían "dos platos";
 * estos dos dicen "lo mismo que ya cocinas, y por qué una foto se ve cara y la otra no".
 */

const W = 760;
const H = 560;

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

const Suelo: React.FC<{ cx: number; cy: number; rx: number; tinta: string }> = ({ cx, cy, rx, tinta }) => (
  <ellipse cx={cx} cy={cy} rx={rx} ry={rx * 0.14} fill={tinta} opacity={0.22} />
);

// ------------------------------------------------------------------ el plato, dos veces

/**
 * LOS MISMOS TRES ELEMENTOS, en el mismo plato: la pieza principal, la guarnición y la
 * verdura. Lo único que cambia entre las dos versiones es DÓNDE están y si respetan el aro
 * interior — que es exactamente lo que separa un plato servido de un plato emplatado.
 */
const PlatoBase: React.FC<{ tinta: string; children: React.ReactNode }> = ({ tinta, children }) => (
  <>
    <Suelo cx={380} cy={492} rx={196} tinta={tinta} />
    {/* el ala del plato, muy apagada: lo que importa es lo que lleva encima (§20, regla 3) */}
    <circle cx={380} cy={296} r={212} fill={tinta} opacity={0.12} />
    <circle cx={380} cy={296} r={212} fill="none" stroke={tinta} strokeWidth={3} opacity={0.5} />
    {/* el aro interior: la frontera que una versión respeta y la otra no */}
    <circle cx={380} cy={296} r={150} fill={tinta} opacity={0.07} />
    <circle cx={380} cy={296} r={150} fill="none" stroke={tinta} strokeWidth={2.2} opacity={0.34} />
    {children}
  </>
);

/** La pieza principal, vista desde arriba. Un óvalo con su canto: sin canto es una mancha. */
const Pieza: React.FC<{ tinta: string; x: number; y: number; giro: number }> = ({ tinta, x, y, giro }) => (
  <g transform={`translate(${x} ${y}) rotate(${giro})`}>
    <ellipse cx={0} cy={6} rx={78} ry={46} fill={tinta} opacity={CANTO} />
    <ellipse cx={0} cy={0} rx={78} ry={46} fill={tinta} opacity={CARA} />
    <ellipse cx={0} cy={0} rx={78} ry={46} fill="none" stroke={tinta} strokeWidth={2.6} opacity={0.92} />
    {/* las marcas de la plancha: dos trazos, nada más */}
    <g stroke={tinta} strokeWidth={4} opacity={0.3}>
      <line x1={-46} y1={-14} x2={46} y2={-14} />
      <line x1={-46} y1={14} x2={46} y2={14} />
    </g>
  </g>
);

/** La guarnición: tres bultos. En montón o repartidos, son los mismos tres. */
const Guarnicion: React.FC<{ tinta: string; puntos: [number, number][] }> = ({ tinta, puntos }) => (
  <g>
    {puntos.map(([x, y], i) => (
      <g key={i}>
        <ellipse cx={x} cy={y} rx={26} ry={20} fill={tinta} opacity={i === 1 ? COSTADO : CARA} />
        <ellipse cx={x} cy={y} rx={26} ry={20} fill="none" stroke={tinta} strokeWidth={2.4} opacity={0.9} />
      </g>
    ))}
  </g>
);

/** La verdura: una franja con nervio. */
const Verdura: React.FC<{ tinta: string; x: number; y: number; giro: number }> = ({ tinta, x, y, giro }) => (
  <g transform={`translate(${x} ${y}) rotate(${giro})`}>
    <path d="M -62 0 C -40 -26 40 -26 62 0 C 40 26 -40 26 -62 0 Z" fill={tinta} opacity={COSTADO} />
    <path d="M -62 0 C -40 -26 40 -26 62 0 C 40 26 -40 26 -62 0 Z" fill="none" stroke={tinta} strokeWidth={2.4} opacity={0.9} />
    <line x1={-54} y1={0} x2={54} y2={0} stroke={tinta} strokeWidth={2.2} opacity={0.5} />
  </g>
);

export const Plato: React.FC<{ acento?: string; ancho?: number; emplatado?: boolean }> = ({
  acento = PALETA.acento,
  ancho = 720,
  emplatado = false,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="140 60 480 470">
      <PlatoBase tinta={t}>
        {emplatado ? (
          <>
            {/* repartidos, los tres dentro del aro y con aire entre ellos */}
            <Guarnicion tinta={t} puntos={[[310, 222], [374, 206], [438, 224]]} />
            <Verdura tinta={t} x={380} y={372} giro={0} />
            <Pieza tinta={t} x={380} y={298} giro={0} />
            {/* los tres puntos de salsa, alineados: la única nota de acento */}
            <g fill={acento} opacity={0.9}>
              <circle cx={252} cy={330} r={9} />
              <circle cx={252} cy={300} r={6} />
              <circle cx={252} cy={274} r={4} />
            </g>
          </>
        ) : (
          <>
            {/* amontonados, solapándose, y uno pisando el ala */}
            <Verdura tinta={t} x={468} y={376} giro={-22} />
            <Guarnicion tinta={t} puntos={[[292, 352], [318, 318], [272, 310]]} />
            <Pieza tinta={t} x={352} y={246} giro={-17} />
            {/* la salsa derramada, cruzando el aro */}
            <path
              d="M 300 410 C 360 440 440 430 496 452"
              fill="none"
              stroke={acento}
              strokeWidth={11}
              strokeLinecap="round"
              opacity={0.85}
            />
            <circle cx={520} cy={244} r={7} fill={acento} opacity={0.7} />
          </>
        )}
      </PlatoBase>
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la mesa puesta

/**
 * Un puesto de mesa, desde arriba. Lo que dice "restaurante" y no "cocina de casa" es que
 * los cubiertos estén colocados: tenedor a la izquierda, cuchillo a la derecha, copa arriba.
 * Cuatro cosas y ninguna más.
 */
export const MesaPuesta: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="80 70 600 420">
      {/* el mantel, apagadísimo: es el fondo, no el tema */}
      <rect x={96} y={86} width={568} height={388} fill={t} opacity={0.045} />
      <rect x={96} y={86} width={568} height={388} fill="none" stroke={t} strokeWidth={2} opacity={0.22} />

      {/* el plato */}
      <circle cx={380} cy={310} r={118} fill={t} opacity={0.2} />
      <circle cx={380} cy={310} r={118} fill="none" stroke={t} strokeWidth={3} opacity={0.9} />
      <circle cx={380} cy={310} r={78} fill={t} opacity={CANTO} />
      <circle cx={380} cy={310} r={78} fill="none" stroke={t} strokeWidth={2.4} opacity={0.75} />

      {/* el tenedor: mango y tres dientes */}
      <g fill={t} opacity={CARA}>
        <rect x={214} y={296} width={16} height={116} rx={8} />
        <rect x={210} y={226} width={24} height={74} rx={6} />
      </g>
      <g stroke={t} strokeWidth={3} opacity={0.95}>
        <line x1={214} y1={226} x2={214} y2={268} />
        <line x1={222} y1={226} x2={222} y2={268} />
        <line x1={230} y1={226} x2={230} y2={268} />
      </g>

      {/* el cuchillo: hoja y mango */}
      <path d="M 532 226 C 548 240 548 300 536 312 L 526 312 L 526 226 Z" fill={t} opacity={CARA} />
      <rect x={526} y={310} width={14} height={102} rx={7} fill={t} opacity={COSTADO} />
      <path d="M 532 226 C 548 240 548 300 536 312 L 526 312 L 526 226 Z" fill="none" stroke={t} strokeWidth={2.4} opacity={0.9} />

      {/* la copa, vista desde arriba: dos círculos y el vino */}
      <circle cx={548} cy={160} r={44} fill={t} opacity={0.18} />
      <circle cx={548} cy={160} r={44} fill="none" stroke={t} strokeWidth={2.8} opacity={0.9} />
      <circle cx={548} cy={160} r={27} fill={acento} opacity={0.8} />

      {/* la servilleta doblada */}
      {/* doblada en tres: sin los pliegues es un rectángulo gris y no se lee como tela */}
      <polygon points="168,124 268,124 268,206 168,206" fill={t} opacity={COSTADO} />
      <polygon points="168,124 268,124 268,206 234,206 234,124" fill={t} opacity={CANTO} />
      <g stroke={t} strokeWidth={2.4} opacity={0.55}>
        <line x1={201} y1={124} x2={201} y2={206} />
        <line x1={234} y1={124} x2={234} y2={206} />
      </g>
      <polygon points="168,124 268,124 268,206 168,206" fill="none" stroke={t} strokeWidth={2.6} opacity={0.92} />
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la taza

/**
 * Una taza de café con su platillo, de perfil. De frente una taza es un círculo; de perfil
 * se reconoce por el ASA y por el platillo debajo. El vapor son dos trazos: es lo que
 * separa "una taza" de "un café recién servido".
 */
export const Taza: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="170 110 420 350">
      <Suelo cx={378} cy={436} rx={146} tinta={t} />

      {/* el vapor */}
      <g fill="none" stroke={t} strokeWidth={5} strokeLinecap="round" opacity={0.3}>
        <path d="M 344 232 C 326 208 362 194 344 170" />
        <path d="M 398 234 C 380 210 416 196 398 172" />
      </g>

      {/* el asa, detrás del cuerpo para que el cuerpo la TAPE */}
      <path
        d="M 452 288 C 512 282 516 358 452 356"
        fill="none"
        stroke={t}
        strokeWidth={22}
        opacity={COSTADO}
      />
      <path d="M 452 288 C 512 282 516 358 452 356" fill="none" stroke={t} strokeWidth={26} opacity={0} />

      {/* el cuerpo: tronco de cono */}
      <path d="M 288 266 L 466 266 L 442 388 L 312 388 Z" fill={t} opacity={CARA} />
      <path d="M 404 266 L 466 266 L 442 388 L 392 388 Z" fill={t} opacity={COSTADO} />
      {/* la boca y el café dentro */}
      <ellipse cx={377} cy={266} rx={89} ry={23} fill={t} opacity={CANTO} />
      <ellipse cx={377} cy={266} rx={70} ry={17} fill={acento} opacity={0.85} />

      {/* el platillo */}
      <ellipse cx={377} cy={400} rx={148} ry={34} fill={t} opacity={COSTADO} />
      <ellipse cx={377} cy={394} rx={148} ry={34} fill={t} opacity={CANTO} />

      <g fill="none" stroke={t} strokeWidth={2.8} opacity={0.92}>
        <path d="M 288 266 L 466 266 L 442 388 L 312 388 Z" />
        <ellipse cx={377} cy={266} rx={89} ry={23} />
        <ellipse cx={377} cy={394} rx={148} ry={34} />
      </g>
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la barra

/**
 * La barra de un bar, de frente. Tres cosas la hacen reconocible: el TABLERO con su canto
 * grueso, los TABURETES delante y las botellas en la estantería de atrás. Sin los
 * taburetes es un mostrador de cualquier cosa.
 */
export const Barra: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  const botellas = [0, 1, 2, 3, 4];
  return (
    <Lienzo ancho={ancho} vista="20 90 720 400">
      {/* la pared y la estantería de atrás, apagadas: el fondo no se come a la barra */}
      <rect x={40} y={110} width={680} height={190} fill={t} opacity={0.045} />
      <rect x={96} y={214} width={568} height={10} fill={t} opacity={0.26} />
      {botellas.map((i) => {
        const bx = 152 + i * 92;
        // con hombro y cuello: un rectángulo con un palito encima no se lee como botella
        return (
          <path
            key={i}
            d={`M ${bx} 214 L ${bx} 170 C ${bx} 156 ${bx + 11} 152 ${bx + 11} 140 L ${bx + 11} 124 L ${bx + 21} 124 L ${bx + 21} 140 C ${bx + 21} 152 ${bx + 32} 156 ${bx + 32} 170 L ${bx + 32} 214 Z`}
            fill={t}
            opacity={0.36}
          />
        );
      })}

      {/* el tablero: el canto grueso es lo que dice "barra" */}
      <rect x={60} y={300} width={640} height={26} fill={t} opacity={CANTO} />
      <rect x={60} y={326} width={640} height={16} fill={t} opacity={COSTADO} />
      {/* el frente de la barra */}
      <rect x={82} y={342} width={596} height={128} fill={t} opacity={CARA} />
      {/* los listones del frente */}
      <g stroke={t} strokeWidth={2.4} opacity={0.26}>
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <line key={i} x1={82 + 85 + i * 85} y1={342} x2={82 + 85 + i * 85} y2={470} />
        ))}
      </g>

      {/* el vaso servido sobre la barra: la única nota de acento */}
      <rect x={566} y={252} width={44} height={48} fill={t} opacity={COSTADO} />
      <rect x={566} y={272} width={44} height={28} fill={acento} opacity={0.85} />
      <rect x={566} y={252} width={44} height={48} fill="none" stroke={t} strokeWidth={2.4} opacity={0.9} />

      {/*
        Dos taburetes, delante y por tanto TAPANDO la barra.

        La primera versión era un disco grande sobre un tallo fino y una base ancha: se leían
        como dos champiñones. Un taburete de bar se reconoce por el ARO REPOSAPIÉS a media
        altura y por las cuatro patas que se abren — no por el asiento, que es solo un disco.
      */}
      {[228, 456].map((cx) => (
        <g key={cx}>
          {/* las patas, abriéndose hacia el suelo */}
          <g stroke={t} strokeWidth={9} strokeLinecap="round" opacity={CARA}>
            <line x1={cx - 24} y1={390} x2={cx - 40} y2={486} />
            <line x1={cx + 24} y1={390} x2={cx + 40} y2={486} />
            <line x1={cx - 9} y1={390} x2={cx - 14} y2={478} />
            <line x1={cx + 9} y1={390} x2={cx + 14} y2={478} />
          </g>
          {/* el aro reposapiés: lo que dice "de bar" y no "de cocina" */}
          <ellipse cx={cx} cy={444} rx={34} ry={9} fill="none" stroke={t} strokeWidth={6} opacity={CANTO} />
          {/* el asiento: canto grueso, acolchado */}
          <ellipse cx={cx} cy={392} rx={48} ry={14} fill={t} opacity={COSTADO} />
          <rect x={cx - 48} y={378} width={96} height={14} fill={t} opacity={COSTADO} />
          <ellipse cx={cx} cy={378} rx={48} ry={14} fill={t} opacity={CARA} />
          <g fill="none" stroke={t} strokeWidth={2.6} opacity={0.92}>
            <ellipse cx={cx} cy={378} rx={48} ry={14} />
            <path d={`M ${cx - 48} 378 L ${cx - 48} 392 A 48 14 0 0 0 ${cx + 48} 392 L ${cx + 48} 378`} />
          </g>
        </g>
      ))}

      <g fill="none" stroke={t} strokeWidth={2.8} opacity={0.92}>
        <rect x={60} y={300} width={640} height={26} />
        <rect x={82} y={342} width={596} height={128} />
      </g>
    </Lienzo>
  );
};
