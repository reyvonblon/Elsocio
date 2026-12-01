import React from "react";
import { PALETA } from "../objetos/piezas";

/**
 * EL FONDO DE ARMARIO DE SITIOS: la casa, el edificio, el local con toldo y el mapa.
 *
 * No son de un nicho: son de CUALQUIER nicho futuro. §20 dejó escrito que el repertorio
 * visual es el cuello de botella —al escribir `pregunta` no quedaba un solo objeto libre—,
 * así que estas cuatro existen antes de que haga falta escribir el reel que las use.
 *
 * Receta: planos que TAPAN, tres valores de la misma tinta (cara 0,82 · costado 0,46 ·
 * canto 0,62), lo importante es lo más marcado del cuadro, pocas cosas.
 *
 * El par con dos lecturas es `local` / `localLleno`: EL MISMO local, el mismo toldo y el
 * mismo escaparate, un día sin nadie y un día con cola en la puerta. Dos locales distintos
 * dirían "mira ese otro negocio"; este dice "tu local, un martes".
 *
 * Sobre las siluetas de la cola: §20 dejó descartados los formatos con personaje, porque un
 * personaje que ACTÚA no se consigue con código. Una silueta que ESTÁ —de pie, en fila— sí.
 * Sin cara, sin gesto y sin animación propia.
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

/**
 * Una persona, de pie. Cabeza y cuerpo, nada más: sin cara, sin brazos y sin gesto.
 * Exportada porque la usan el local lleno y cualquier fila que haga falta después.
 */
export const Silueta: React.FC<{ tinta: string; x: number; suelo: number; alto: number; valor: number }> = ({
  tinta,
  x,
  suelo,
  alto,
  valor,
}) => {
  const anchoCuerpo = alto * 0.3;
  const rCabeza = alto * 0.112;
  const yHombro = suelo - alto + rCabeza * 2.5;
  return (
    <g>
      <ellipse cx={x} cy={suelo + 4} rx={anchoCuerpo * 0.75} ry={anchoCuerpo * 0.16} fill={tinta} opacity={0.2 * valor} />
      <path
        d={`M ${x - anchoCuerpo / 2} ${suelo}
            L ${x - anchoCuerpo / 2} ${yHombro + anchoCuerpo * 0.4}
            C ${x - anchoCuerpo / 2} ${yHombro} ${x + anchoCuerpo / 2} ${yHombro} ${x + anchoCuerpo / 2} ${yHombro + anchoCuerpo * 0.4}
            L ${x + anchoCuerpo / 2} ${suelo} Z`}
        fill={tinta}
        opacity={CARA * valor}
      />
      <circle cx={x} cy={suelo - alto + rCabeza} r={rCabeza} fill={tinta} opacity={CARA * valor} />
    </g>
  );
};

// ------------------------------------------------------------------ la casa

/**
 * Una casa en tres cuartos. Lo que la hace casa y no bloque es el TEJADO a dos aguas y la
 * chimenea: una fachada con ventanas puede ser cualquier cosa.
 */
export const Casa: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="80 90 600 420">
      <Suelo cx={380} cy={472} rx={224} tinta={t} />
      {/* la chimenea, detrás del tejado */}
      {/* arranca por encima del caballete: a la altura del faldón se la traga el tejado */}
      <rect x={462} y={96} width={42} height={84} fill={t} opacity={COSTADO} />
      <rect x={454} y={88} width={58} height={16} fill={t} opacity={CANTO} />
      <g fill="none" stroke={t} strokeWidth={2.6} opacity={0.9}>
        <rect x={462} y={96} width={42} height={84} />
        <rect x={454} y={88} width={58} height={16} />
      </g>

      {/* el faldón de atrás y el de delante: dos valores, que es lo que da el caballete */}
      <polygon points="150,250 348,136 556,136 380,250" fill={t} opacity={CANTO} />
      <polygon points="150,250 348,136 380,250" fill={t} opacity={0.9} />
      <polygon points="348,136 556,136 592,250 380,250" fill={t} opacity={COSTADO} />

      {/* la fachada y el costado */}
      <rect x={166} y={250} width={214} height={194} fill={t} opacity={CARA} />
      <polygon points="380,250 578,250 578,408 380,444" fill={t} opacity={COSTADO} />

      {/* la puerta */}
      <rect x={200} y={330} width={66} height={114} fill={t} opacity={CANTO} />
      <rect x={200} y={330} width={66} height={114} fill="none" stroke={t} strokeWidth={2.4} opacity={0.9} />
      <circle cx={256} cy={390} r={5} fill={t} opacity={0.95} />

      {/* la ventana iluminada: la única nota de acento */}
      <rect x={300} y={312} width={58} height={58} fill={acento} opacity={0.85} />
      <g stroke={t} strokeWidth={2.6} opacity={0.9}>
        <line x1={329} y1={312} x2={329} y2={370} />
        <line x1={300} y1={341} x2={358} y2={341} />
      </g>
      {/* la ventana del costado */}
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

// ------------------------------------------------------------------ el edificio

/**
 * Un bloque de oficinas en tres cuartos. Cinco plantas y la entrada: con diez plantas y
 * ochenta ventanas, a 376 px es una trama gris.
 */
export const Edificio: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  const plantas = [0, 1, 2, 3, 4];
  const cols = [0, 1, 2];
  return (
    <Lienzo ancho={ancho} vista="140 70 480 450">
      <Suelo cx={382} cy={492} rx={168} tinta={t} />
      {/* la cubierta */}
      <polygon points="232,152 310,112 548,112 470,152" fill={t} opacity={CANTO} />
      {/* el costado */}
      <polygon points="470,152 548,112 548,432 470,472" fill={t} opacity={COSTADO} />
      {/* la fachada */}
      <rect x={232} y={152} width={238} height={320} fill={t} opacity={CARA} />

      {/* las ventanas: una encendida por planta, en el valor más oscuro */}
      {plantas.map((p) =>
        cols.map((c) => (
          <rect
            key={`${p}-${c}`}
            x={256 + c * 72}
            y={176 + p * 56}
            width={50}
            height={36}
            fill={t}
            opacity={(p + c) % 4 === 0 ? 0.14 : 0.3}
          />
        )),
      )}
      {/* las del costado, en fuga */}
      {plantas.map((p) => (
        <polygon
          key={p}
          points={`490,${172 + p * 56} 532,${152 + p * 56} 532,${186 + p * 56} 490,${206 + p * 56}`}
          fill={t}
          opacity={0.22}
        />
      ))}

      {/* la entrada: el acento va aquí, que es por donde se entra */}
      <rect x={312} y={402} width={78} height={70} fill={acento} opacity={0.85} />
      <rect x={312} y={402} width={78} height={70} fill="none" stroke={t} strokeWidth={2.6} opacity={0.9} />
      <rect x={300} y={392} width={102} height={12} fill={t} opacity={CANTO} />

      <g fill="none" stroke={t} strokeWidth={2.8} opacity={0.92}>
        <rect x={232} y={152} width={238} height={320} />
        <polygon points="470,152 548,112 548,432 470,472" />
        <polygon points="232,152 310,112 548,112 470,152" />
      </g>
    </Lienzo>
  );
};

// ------------------------------------------------------------------ el local, con y sin cola

/**
 * EL MISMO local: el mismo toldo, el mismo escaparate y la misma puerta. Lo único que cambia
 * es si hay alguien delante.
 */
export const Local: React.FC<{ acento?: string; ancho?: number; lleno?: boolean }> = ({
  acento = PALETA.acento,
  ancho = 720,
  lleno = false,
}) => {
  const t = PALETA.texto;
  const franjas = [0, 1, 2, 3, 4, 5, 6];
  return (
    <Lienzo ancho={ancho} vista="60 90 640 400">
      {/* la fachada */}
      <rect x={110} y={120} width={540} height={330} fill={t} opacity={0.14} />
      <rect x={110} y={120} width={540} height={330} fill="none" stroke={t} strokeWidth={2.6} opacity={0.6} />
      {/* el rótulo, en barras: nunca el nombre de un cliente */}
      <rect x={176} y={142} width={408} height={38} fill={t} opacity={0.3} />
      <rect x={210} y={152} width={248} height={18} fill={t} opacity={0.6} />

      {/* el toldo a rayas: la pieza. Sin él esto es un portal */}
      <polygon points="128,196 632,196 664,266 96,266" fill={t} opacity={CANTO} />
      {franjas.map((i) => (
        <polygon
          key={i}
          points={`${128 + i * 72},196 ${128 + (i + 1) * 72},196 ${96 + (i + 1) * 81},266 ${96 + i * 81},266`}
          fill={t}
          opacity={i % 2 ? 0.9 : COSTADO}
        />
      ))}
      <polygon points="128,196 632,196 664,266 96,266" fill="none" stroke={t} strokeWidth={2.8} opacity={0.92} />
      {/* el faldón ondulado del borde */}
      <path
        d="M 96 266 q 24 22 48 0 q 24 22 48 0 q 24 22 48 0 q 24 22 48 0 q 24 22 48 0 q 24 22 48 0 q 24 22 48 0 q 24 22 48 0 q 24 22 48 0 q 24 22 48 0 q 24 22 48 0 q 24 22 48 0"
        fill={t}
        opacity={COSTADO}
      />

      {/* el escaparate y la puerta, debajo del toldo */}
      <rect x={150} y={286} width={250} height={164} fill={t} opacity={0.3} />
      <rect x={150} y={286} width={250} height={164} fill="none" stroke={t} strokeWidth={2.6} opacity={0.9} />
      <line x1={275} y1={286} x2={275} y2={450} stroke={t} strokeWidth={2.4} opacity={0.5} />
      <rect x={444} y={286} width={120} height={164} fill={acento} opacity={0.75} />
      <rect x={444} y={286} width={120} height={164} fill="none" stroke={t} strokeWidth={2.8} opacity={0.92} />
      <circle cx={552} cy={372} r={6} fill={t} opacity={0.95} />

      {/* la acera */}
      <rect x={60} y={450} width={640} height={12} fill={t} opacity={CANTO} />

      {/*
        La cola. Siluetas que ESTÁN, en fila y de pie: sin cara, sin gesto y sin animación
        propia. Lo que falló en §20 fue el personaje que ACTÚA, no la figura que ocupa un sitio.
      */}
      {lleno &&
        /*
          La cola va delante del ESCAPARATE, no de la puerta: la puerta es la nota de acento
          y encima de ella las siluetas salían recortadas en azul en vez de leerse en tinta.
        */
        [
          { x: 408, alto: 166, v: 1 },
          { x: 344, alto: 152, v: 0.94 },
          { x: 282, alto: 162, v: 0.88 },
          { x: 214, alto: 148, v: 0.82 },
        ].map((p) => <Silueta key={p.x} tinta={t} x={p.x} suelo={452} alto={p.alto} valor={p.v} />)}
    </Lienzo>
  );
};

// ------------------------------------------------------------------ el mapa

/**
 * Un mapa con un punto. Dos vías y una manzana, no una ciudad: lo que tiene que resaltar es
 * el PUNTO, y con quince calles el punto es una chincheta en un plano de arquitecto.
 */
export const MapaPunto: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="80 70 600 430">
      {/* la hoja del mapa */}
      <rect x={100} y={92} width={560} height={386} fill={t} opacity={0.07} />
      <rect x={100} y={92} width={560} height={386} fill="none" stroke={t} strokeWidth={2.6} opacity={0.5} />

      {/* las manzanas: muy apagadas, son el fondo */}
      <g fill={t} opacity={0.1}>
        <rect x={132} y={124} width={178} height={128} />
        <rect x={360} y={124} width={266} height={128} />
        <rect x={132} y={316} width={178} height={128} />
        <rect x={360} y={316} width={266} height={128} />
      </g>

      {/* las dos vías */}
      <g stroke={t} strokeWidth={26} opacity={0.2}>
        <line x1={100} y1={286} x2={660} y2={286} />
        <line x1={336} y1={92} x2={336} y2={478} />
      </g>
      <g stroke={t} strokeWidth={2.6} strokeDasharray="18 16" opacity={0.5}>
        <line x1={100} y1={286} x2={660} y2={286} />
        <line x1={336} y1={92} x2={336} y2={478} />
      </g>

      {/* el punto: lo más marcado del cuadro, que es de lo que va la pieza */}
      <ellipse cx={452} cy={344} rx={46} ry={13} fill={t} opacity={0.26} />
      <path
        d="M 452 334 C 420 300 414 276 414 258 A 38 38 0 1 1 490 258 C 490 276 484 300 452 334 Z"
        fill={acento}
        opacity={0.95}
      />
      <path
        d="M 452 334 C 420 300 414 276 414 258 A 38 38 0 1 1 490 258 C 490 276 484 300 452 334 Z"
        fill="none"
        stroke={t}
        strokeWidth={3}
        opacity={0.92}
      />
      <circle cx={452} cy={256} r={14} fill={t} opacity={0.9} />
    </Lienzo>
  );
};
