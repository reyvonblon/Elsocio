import React from "react";
import { PALETA } from "../objetos/piezas";
import { Silueta } from "./lugares";

/**
 * EL RESTO DEL FONDO DE ARMARIO: el carro, el perro, el gato, el teléfono, el reloj y la
 * persona. Igual que `lugares.tsx`, no son de ningún nicho: son para el que venga.
 *
 * Receta de §20: planos que TAPAN, tres valores de la misma tinta (cara 0,82 · costado 0,46 ·
 * canto 0,62), lo importante es lo más marcado del cuadro, pocas cosas.
 *
 * El perro y el gato van en SILUETA, no dibujados: a 376 px un animal con pelo, ojos y hocico
 * es una mancha, y lo que los hace reconocibles de lejos es el perfil entero — las orejas
 * caídas y la cola baja del uno, las orejas de punta y la cola levantada del otro.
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

// ------------------------------------------------------------------ el carro

/**
 * Un carro de perfil. Lo que lo hace un carro y no una caja con ruedas es la línea del
 * TECHO: baja hacia atrás y se junta con el capó. Dos ruedas, dos ventanas y nada más.
 */
export const Carro: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  const carroceria =
    "M 118 372 L 128 296 C 134 274 158 268 196 266 L 262 212 C 276 198 300 192 336 192 L 480 192 C 516 192 540 200 556 216 L 606 266 C 646 272 660 284 664 302 L 668 372 Z";
  return (
    <Lienzo ancho={ancho} vista="80 150 620 320">
      <Suelo cx={392} cy={424} rx={262} tinta={t} />
      {/* la carrocería */}
      <path d={carroceria} fill={t} opacity={CARA} />
      {/* la zona baja, en sombra: lo que separa el lateral del bajo */}
      <path d="M 118 372 L 124 330 L 664 330 L 668 372 Z" fill={t} opacity={COSTADO} />
      {/* las ventanas */}
      <path d="M 282 262 L 336 212 L 386 212 L 386 262 Z" fill={t} opacity={0.16} />
      <path d="M 404 212 L 476 212 C 504 212 522 218 534 230 L 566 262 L 404 262 Z" fill={t} opacity={0.16} />
      <g fill="none" stroke={t} strokeWidth={2.4} opacity={0.75}>
        <path d="M 282 262 L 336 212 L 386 212 L 386 262 Z" />
        <path d="M 404 212 L 476 212 C 504 212 522 218 534 230 L 566 262 L 404 262 Z" />
      </g>
      {/* el faro, la única nota de acento */}
      <rect x={638} y={300} width={32} height={20} rx={7} fill={acento} opacity={0.9} />
      <path d={carroceria} fill="none" stroke={t} strokeWidth={3} opacity={0.92} />

      {/* las ruedas, TAPANDO la carrocería: así se apoyan en vez de flotar detrás */}
      {[232, 566].map((cx) => (
        <g key={cx}>
          <circle cx={cx} cy={372} r={62} fill={t} opacity={0.95} />
          <circle cx={cx} cy={372} r={30} fill={t} opacity={COSTADO} />
          <circle cx={cx} cy={372} r={30} fill="none" stroke={t} strokeWidth={2.6} opacity={0.5} />
        </g>
      ))}
    </Lienzo>
  );
};

// ------------------------------------------------------------------ el perro y el gato

/**
 * Un perro de perfil, de pie. Orejas caídas, hocico largo y cola baja: ese perfil se lee a
 * cualquier tamaño, y un perro con ojos y pelo dibujados no.
 */
export const Perro: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="150 140 500 300">
      <Suelo cx={384} cy={414} rx={162} tinta={t} />
      {/*
        En piezas sueltas y no en un solo contorno. La primera versión era un `path` largo que
        daba la vuelta al animal entero: el cuello y el lomo salían de la misma curva y el
        perro se leía como una vaca con la cabeza torcida. Un perfil de perro es un cuerpo
        horizontal + una cabeza más arriba + cuatro patas; separados, cada trozo se controla.
      */}
      {/* las patas de atrás, en sombra: dan el fondo */}
      <g fill={t} opacity={COSTADO}>
        <rect x={298} y={306} width={28} height={76} rx={12} />
        <rect x={452} y={306} width={28} height={76} rx={12} />
      </g>
      {/* la cola, levantada */}
      <path
        d="M 272 286 C 232 282 214 252 224 220"
        fill="none"
        stroke={t}
        strokeWidth={18}
        strokeLinecap="round"
        opacity={CARA}
      />
      {/* el cuerpo */}
      <rect x={268} y={244} width={242} height={82} rx={41} fill={t} opacity={CARA} />
      {/* el pecho, que sube hacia el cuello */}
      <path d="M 462 318 C 462 262 486 236 516 232 L 536 300 Z" fill={t} opacity={CARA} />
      {/* las patas de delante */}
      <g fill={t} opacity={CARA}>
        <rect x={332} y={306} width={30} height={78} rx={13} />
        <rect x={486} y={300} width={30} height={84} rx={13} />
      </g>
      {/* la cabeza: cráneo y hocico, que es lo que separa un perro de un gato */}
      <ellipse cx={530} cy={212} rx={46} ry={40} fill={t} opacity={CARA} />
      <rect x={556} y={204} width={74} height={40} rx={18} fill={t} opacity={CARA} />
      {/* la oreja caída: la pieza que dice perro y no gato */}
      <path d="M 500 186 C 478 196 474 240 492 256 C 510 250 512 206 508 186 Z" fill={t} opacity={CANTO} />
      {/* el collar */}
      <path d="M 500 262 C 514 284 524 294 538 300" fill="none" stroke={acento} strokeWidth={12} opacity={0.95} />

      <g fill="none" stroke={t} strokeWidth={2.8} opacity={0.92}>
        <rect x={268} y={244} width={242} height={82} rx={41} />
        <ellipse cx={530} cy={212} rx={46} ry={40} />
        <rect x={556} y={204} width={74} height={40} rx={18} />
        <path d="M 500 186 C 478 196 474 240 492 256 C 510 250 512 206 508 186 Z" />
      </g>
    </Lienzo>
  );
};

/**
 * Un gato sentado, de perfil. Lo contrario del perro en las tres cosas que importan: orejas
 * de punta, cuerpo vertical y cola larga enroscada por delante de las patas.
 */
export const Gato: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="180 120 400 340">
      <Suelo cx={382} cy={434} rx={128} tinta={t} />
      {/* el cuerpo sentado, de la cabeza a la base, de una pieza */}
      <path
        d="M 330 188 L 322 148 L 362 174 L 410 174 L 448 148 L 440 190
           C 462 206 466 232 456 252
           C 486 288 494 342 486 400 L 486 418 L 300 418 L 300 400
           C 294 340 306 282 338 250 C 326 230 320 206 330 188 Z"
        fill={t}
        opacity={CARA}
      />
      {/* el muslo, en sombra: sin él el gato sentado es un bolo */}
      <ellipse cx={420} cy={376} rx={58} ry={46} fill={t} opacity={COSTADO} />
      <ellipse cx={420} cy={376} rx={58} ry={46} fill="none" stroke={t} strokeWidth={2.4} opacity={0.6} />
      {/* la cola, enroscada por delante: TAPA las patas, por eso va encima */}
      {/*
        La cola barriendo el suelo por DELANTE de las patas, no levantada por detrás: así se
        lee como cola y no como el asa de una taza, que es lo que parecía enroscada hacia
        arriba contra el borde del cuerpo.
      */}
      <path
        d="M 470 416 C 388 436 304 428 276 398 C 258 378 272 352 296 356"
        fill="none"
        stroke={t}
        strokeWidth={22}
        strokeLinecap="round"
        opacity={0.95}
      />
      {/* el collar */}
      <path d="M 336 248 C 362 262 420 262 452 250" fill="none" stroke={acento} strokeWidth={10} opacity={0.95} />
      <path
        d="M 330 188 L 322 148 L 362 174 L 410 174 L 448 148 L 440 190
           C 462 206 466 232 456 252
           C 486 288 494 342 486 400 L 486 418 L 300 418 L 300 400
           C 294 340 306 282 338 250 C 326 230 320 206 330 188 Z"
        fill="none"
        stroke={t}
        strokeWidth={2.8}
        opacity={0.92}
      />
    </Lienzo>
  );
};

// ------------------------------------------------------------------ el teléfono

/**
 * Un teléfono sonando, de tres cuartos. No es `pantallaReel` —aquel es la pieza
 * reproduciéndose, de frente y entero—: este es el aparato en la mano de alguien, girado,
 * con UN aviso encima. Lo que dice "te están buscando" es el aviso, no la pantalla.
 */
export const Telefono: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="190 80 380 420">
      <Suelo cx={382} cy={478} rx={118} tinta={t} />
      <g transform="rotate(-9 382 300)">
        {/* el canto: el grosor del aparato, lo que lo saca del plano */}
        <rect x={292} y={132} width={190} height={344} rx={28} fill={t} opacity={COSTADO} />
        <rect x={284} y={124} width={190} height={344} rx={28} fill={t} opacity={CANTO} />
        {/* la pantalla */}
        <rect x={296} y={140} width={166} height={312} rx={18} fill={t} opacity={0.16} />
        <rect x={296} y={140} width={166} height={312} rx={18} fill="none" stroke={t} strokeWidth={2.4} opacity={0.6} />
        {/* dos renglones y nada más: lo que importa es el aviso de arriba */}
        <g fill={t}>
          <rect x={318} y={300} width={122} height={11} opacity={0.3} />
          <rect x={318} y={324} width={86} height={9} opacity={0.22} />
        </g>
        <rect x={284} y={124} width={190} height={344} rx={28} fill="none" stroke={t} strokeWidth={2.8} opacity={0.92} />
      </g>
      {/* el aviso: la nota de acento, fuera del giro para que se lea recto */}
      <rect x={316} y={176} width={140} height={54} rx={14} fill={acento} opacity={0.92} />
      <rect x={316} y={176} width={140} height={54} rx={14} fill="none" stroke={t} strokeWidth={2.6} opacity={0.9} />
      <g fill={t} opacity={0.92}>
        <rect x={334} y={192} width={82} height={9} />
        <rect x={334} y={208} width={56} height={7} />
      </g>
      {/* las dos ondas: sin ellas el aviso es una pegatina */}
      <g fill="none" stroke={t} strokeWidth={5} strokeLinecap="round" opacity={0.4}>
        <path d="M 486 158 C 508 174 512 206 498 228" />
        <path d="M 514 134 C 550 164 556 218 530 252" />
      </g>
    </Lienzo>
  );
};

// ------------------------------------------------------------------ el reloj

/**
 * Un reloj de pared. Las manecillas marcan una hora cualquiera y la de los minutos va en
 * acento: es lo único que se mueve en la vida real, así que es lo que tiene que destacar.
 */
export const Reloj: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  const marcas = Array.from({ length: 12 });
  return (
    <Lienzo ancho={ancho} vista="170 90 420 400">
      <Suelo cx={380} cy={466} rx={128} tinta={t} />
      {/*
        La caja es un ARO, no un disco.

        La primera versión rellenó la esfera en claro (0,9) y puso encima las marcas y las
        agujas en la misma tinta: sobre un fondo ya claro, bajar la opacidad no oscurece
        nada, así que las doce marcas desaparecieron y quedó un plato blanco con una raya.
        Esto se dibuja en claro sobre transparente —lo que está dentro tiene que recortarse
        contra lo OSCURO—, así que la esfera va casi vacía y el aro lleva todo el valor.
      */}
      <circle cx={380} cy={296} r={166} fill={t} opacity={COSTADO} />
      <circle cx={380} cy={288} r={166} fill={t} opacity={CANTO} />
      <circle cx={380} cy={288} r={140} fill={t} opacity={0.08} />
      <circle cx={380} cy={288} r={140} fill="none" stroke={t} strokeWidth={4} opacity={0.9} />

      {marcas.map((_, i) => {
        const a = (i / 12) * Math.PI * 2;
        const r1 = i % 3 === 0 ? 104 : 116;
        return (
          <line
            key={i}
            x1={380 + Math.sin(a) * r1}
            y1={288 - Math.cos(a) * r1}
            x2={380 + Math.sin(a) * 128}
            y2={288 - Math.cos(a) * 128}
            stroke={t}
            strokeWidth={i % 3 === 0 ? 9 : 4}
            opacity={i % 3 === 0 ? 0.85 : 0.45}
          />
        );
      })}

      {/* la aguja de las horas */}
      <line x1={380} y1={288} x2={446} y2={226} stroke={t} strokeWidth={14} strokeLinecap="round" opacity={0.9} />
      {/* la de los minutos, en acento */}
      <line x1={380} y1={288} x2={380} y2={176} stroke={acento} strokeWidth={11} strokeLinecap="round" opacity={0.95} />
      <circle cx={380} cy={288} r={13} fill={t} opacity={0.95} />
      <circle cx={380} cy={288} r={166} fill="none" stroke={t} strokeWidth={3.2} opacity={0.92} />
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la persona

/**
 * Una persona, de pie y sola. Sin cara, sin gesto y sin animación propia: lo que §20 dejó
 * descartado es el personaje que ACTÚA, no la figura que está. Sirve para "alguien", "el
 * dueño", "el que contesta" — y no tiene que parecerse a nadie.
 */
export const Persona: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="230 80 300 430">
      <Suelo cx={380} cy={478} rx={104} tinta={t} />
      <Silueta tinta={t} x={380} suelo={470} alto={366} valor={1} />
      {/* el suelo bajo los pies, en acento tenue: ancla la figura sin dibujarle zapatos */}
      <rect x={288} y={470} width={184} height={9} fill={acento} opacity={0.75} />
    </Lienzo>
  );
};
