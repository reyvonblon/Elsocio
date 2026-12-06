import React from "react";
import { PALETA } from "../objetos/piezas";

/**
 * LO QUE SE VE CUANDO SE HABLA DE PAPELES: las carpetas, el archivador, el tablero de tareas
 * y la caja.
 *
 * `nichos/herramientas-internas-pymes.md` se contaba con `lista` y `grid`, que hablan de un
 * archivo viejo y de un lote de producción. Misma regla de §20: lo que la voz nombra, se
 * dibuja.
 *
 * Receta: planos que TAPAN, tres valores de la misma tinta (cara 0,82 · costado 0,46 ·
 * canto 0,62), lo importante es lo más marcado del cuadro, pocas cosas.
 *
 * El par con dos lecturas es `carpetas` / `carpetasOk`: LAS MISMAS CINCO carpetas, del mismo
 * ancho y con la misma pestaña, tiradas en un montón y puestas de pie en fila. No son cinco
 * carpetas malas y cinco buenas: son las que la empresa ya tiene.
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

// ------------------------------------------------------------------ las carpetas, dos veces

/**
 * Una carpeta: tapa, pestaña y los papeles asomando. La pestaña es lo que la separa de un
 * rectángulo — y es lo que en una versión está alineada y en la otra no.
 */
const Carpeta: React.FC<{
  tinta: string;
  acento: string;
  x: number;
  y: number;
  w: number;
  alto: number;
  pestana: number;
  valor: number;
  sobresale?: number;
  marcada?: boolean;
}> = ({ tinta, acento, x, y, w, alto, pestana, valor, sobresale = 0, marcada = false }) => (
  <g>
    {/* los papeles de dentro, asomando: lo que hace que sea una carpeta con algo */}
    {sobresale > 0 && (
      <rect x={x + 10} y={y - sobresale} width={w - 26} height={alto} fill={tinta} opacity={0.9 * valor} />
    )}
    {/* la pestaña */}
    <rect x={x + pestana} y={y - 26} width={w * 0.34} height={28} fill={tinta} opacity={CANTO * valor} />
    <rect x={x + pestana} y={y - 26} width={w * 0.34} height={28} fill="none" stroke={tinta} strokeWidth={2.2} opacity={0.8} />
    {/* la tapa */}
    <rect x={x} y={y} width={w} height={alto} fill={tinta} opacity={CARA * valor} />
    <rect x={x} y={y} width={w} height={alto} fill="none" stroke={tinta} strokeWidth={2.6} opacity={0.92} />
    {/* el lomo, en sombra */}
    <rect x={x} y={y} width={14} height={alto} fill={tinta} opacity={COSTADO * valor} />
    {/* la etiqueta, en barras: nunca texto inventado */}
    <rect
      x={x + pestana + 8}
      y={y - 18}
      width={w * 0.34 - 16}
      height={9}
      fill={marcada ? acento : tinta}
      opacity={marcada ? 0.95 : 0.4}
    />
  </g>
);

const CINCO = [
  { w: 150, alto: 196 },
  { w: 150, alto: 196 },
  { w: 150, alto: 196 },
  { w: 150, alto: 196 },
  { w: 150, alto: 196 },
];

export const Carpetas: React.FC<{ acento?: string; ancho?: number; ordenadas?: boolean }> = ({
  acento = PALETA.acento,
  ancho = 720,
  ordenadas = false,
}) => {
  const t = PALETA.texto;
  // el montón: giro, desplazamiento y cuántos papeles se salen. Mismas carpetas, otro sitio.
  const tirado = [
    { x: 164, y: 312, g: -9, sob: 16 },
    { x: 282, y: 268, g: 7, sob: 0 },
    { x: 214, y: 212, g: -3, sob: 24 },
    { x: 350, y: 330, g: 12, sob: 10 },
    { x: 404, y: 236, g: -6, sob: 0 },
  ];
  return (
    <Lienzo ancho={ancho} vista="80 110 600 420">
      <Suelo cx={380} cy={494} rx={210} tinta={t} />
      {ordenadas
        ? (
            <>
              {/*
                En fila y TODAS CON LA MISMA INCLINACIÓN, apoyadas en una guía.

                La primera versión las puso rectas y pegadas: cinco tapas claras una al lado de
                otra se leían como un muro, no como cinco cosas. Lo que hace ver que son cinco
                objetos puestos en orden es que estén inclinadas igual —el ojo lee el canto de
                cada una— y que haya una guía debajo que las sostenga.
              */}
              <rect x={108} y={448} width={548} height={13} fill={t} opacity={CANTO} />
              <rect x={108} y={448} width={548} height={13} fill="none" stroke={t} strokeWidth={2.4} opacity={0.85} />
              {CINCO.map((c, i) => (
                <g key={i} transform={`rotate(-8 ${150 + i * 108} 350)`}>
                  <Carpeta
                    tinta={t}
                    acento={acento}
                    x={108 + i * 108}
                    y={252}
                    w={c.w}
                    alto={c.alto}
                    /* las pestañas ESCALONADAS: así se encuentra una sin sacarlas todas */
                    pestana={12 + (i % 3) * 46}
                    valor={1 - i * 0.07}
                    marcada={i === 2}
                  />
                </g>
              ))}
            </>
          )
        : tirado.map((p, i) => (
            <g key={i} transform={`rotate(${p.g} ${p.x + 75} ${p.y + 98})`}>
              <Carpeta
                tinta={t}
                acento={acento}
                x={p.x}
                y={p.y}
                w={CINCO[i].w}
                alto={CINCO[i].alto}
                /* la pestaña cae donde cayó: ninguna coincide con la de al lado */
                pestana={10 + ((i * 37) % 86)}
                valor={1 - i * 0.05}
                sobresale={p.sob}
              />
            </g>
          ))}
    </Lienzo>
  );
};

// ------------------------------------------------------------------ el archivador

/**
 * Un archivador de cuatro cajones con uno abierto. El cajón ABIERTO es la pieza: un mueble
 * cerrado es una caja con tiradores, y lo que esto tiene que decir es que ahí dentro hay
 * cosas guardadas.
 */
export const Archivador: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  const x = 254;
  const y = 104;
  const w = 252;
  const altoCajon = 92;
  return (
    <Lienzo ancho={ancho} vista="150 70 470 460">
      <Suelo cx={388} cy={506} rx={156} tinta={t} />
      {/* el costado, que es lo que le da fondo al mueble */}
      <polygon points={`${x + w},${y} ${x + w + 44},${y - 30} ${x + w + 44},${y + 4 * altoCajon - 30} ${x + w},${y + 4 * altoCajon}`} fill={t} opacity={COSTADO} />
      <polygon points={`${x},${y} ${x + 44},${y - 30} ${x + w + 44},${y - 30} ${x + w},${y}`} fill={t} opacity={CANTO} />
      {/* el frente */}
      <rect x={x} y={y} width={w} height={4 * altoCajon} fill={t} opacity={CARA} />

      {[0, 1, 2, 3].map((i) => {
        const cy = y + i * altoCajon;
        const abierto = i === 1;
        return (
          <g key={i}>
            <rect x={x} y={cy} width={w} height={altoCajon} fill="none" stroke={t} strokeWidth={2.6} opacity={0.9} />
            {!abierto && (
              <>
                <rect x={x + w / 2 - 36} y={cy + altoCajon / 2 - 7} width={72} height={14} fill={t} opacity={COSTADO} />
                <rect x={x + w / 2 - 36} y={cy + altoCajon / 2 - 7} width={72} height={14} fill="none" stroke={t} strokeWidth={2.2} opacity={0.8} />
              </>
            )}
          </g>
        );
      })}

      {/* el cajón abierto: sale hacia el espectador y TAPA el frente */}
      <g>
        <polygon points={`${x - 62},${y + altoCajon + 22} ${x + w - 62},${y + altoCajon + 22} ${x + w},${y + altoCajon} ${x},${y + altoCajon}`} fill={t} opacity={CANTO} />
        {/*
          Las carpetas colgando dentro. Tienen que ASOMAR claramente por encima del frente del
          cajón: en la primera versión acababan justo donde empieza el frente y a tamaño de
          columna se leían como una mancha gris, no como papeles guardados.
        */}
        {[0, 1, 2, 3, 4].map((i) => (
          <g key={i}>
            <rect
              x={x - 46 + i * 44}
              y={y + altoCajon - 58}
              width={36}
              height={84}
              fill={t}
              opacity={i === 2 ? 0.95 : COSTADO}
            />
            <rect
              x={x - 46 + i * 44}
              y={y + altoCajon - 58}
              width={36}
              height={84}
              fill="none"
              stroke={t}
              strokeWidth={2.2}
              opacity={0.85}
            />
          </g>
        ))}
        <rect x={x - 62} y={y + altoCajon + 22} width={w} height={altoCajon} fill={t} opacity={CARA} />
        <rect x={x - 62} y={y + altoCajon + 22} width={w} height={altoCajon} fill="none" stroke={t} strokeWidth={2.8} opacity={0.92} />
        <rect x={x - 62 + w / 2 - 36} y={y + altoCajon + 22 + altoCajon / 2 - 7} width={72} height={14} fill={acento} opacity={0.9} />
      </g>

      <rect x={x} y={y} width={w} height={4 * altoCajon} fill="none" stroke={t} strokeWidth={2.8} opacity={0.92} />
    </Lienzo>
  );
};

// ------------------------------------------------------------------ el tablero de tareas

/**
 * Tres columnas y seis tarjetas. Pocas a propósito: a 376 px, doce tarjetas con rayitas son
 * una trama gris. La columna de la derecha lleva la tarjeta terminada, en acento — es lo
 * único que dice hacia dónde se mueve el trabajo.
 */
export const Tablero: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  const cols = [
    { x: 76, tarjetas: 3 },
    { x: 296, tarjetas: 2 },
    { x: 516, tarjetas: 1 },
  ];
  return (
    <Lienzo ancho={ancho} vista="40 80 700 400">
      {cols.map((c, ci) => (
        <g key={ci}>
          {/* la columna, apagada: lo que importa son las tarjetas */}
          <rect x={c.x} y={120} width={168} height={330} fill={t} opacity={0.05} />
          <rect x={c.x} y={120} width={168} height={330} fill="none" stroke={t} strokeWidth={2.2} opacity={0.26} />
          {/* el título de la columna, en barra */}
          <rect x={c.x + 18} y={138} width={92} height={13} fill={t} opacity={0.42} />
          {Array.from({ length: c.tarjetas }).map((_, i) => {
            const ty = 180 + i * 86;
            const hecha = ci === 2;
            return (
              <g key={i}>
                <rect x={c.x + 16} y={ty + 6} width={136} height={66} fill={t} opacity={COSTADO} />
                <rect x={c.x + 16} y={ty} width={136} height={66} fill={t} opacity={hecha ? CARA : CARA} />
                <rect x={c.x + 16} y={ty} width={136} height={66} fill="none" stroke={t} strokeWidth={2.4} opacity={0.92} />
                {/* el renglón de la tarjeta y su marca de estado */}
                <rect x={c.x + 28} y={ty + 16} width={96} height={10} fill={t} opacity={0.32} />
                <rect x={c.x + 28} y={ty + 34} width={62} height={8} fill={t} opacity={0.24} />
                <rect
                  x={c.x + 28}
                  y={ty + 50}
                  width={hecha ? 48 : 26}
                  height={8}
                  fill={hecha ? acento : t}
                  opacity={hecha ? 0.95 : 0.3}
                />
              </g>
            );
          })}
        </g>
      ))}
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la caja

/**
 * Una caja de cartón abierta, en tres cuartos. Fondo de armario: sirve para un pedido, un
 * envío, una entrega o una mudanza, que es medio catálogo de nichos.
 *
 * Las SOLAPAS abiertas son la pieza: una caja cerrada es un cubo.
 */
export const Caja: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="130 90 500 420">
      <Suelo cx={380} cy={470} rx={168} tinta={t} />

      {/* el interior, visto por la boca abierta: el plano más oscuro, el que da el hueco */}
      <polygon points="238,236 380,196 522,236 380,282" fill={t} opacity={0.14} />

      {/* las dos solapas de atrás, abiertas hacia fuera */}
      <polygon points="238,236 380,196 352,146 216,178" fill={t} opacity={COSTADO} />
      <polygon points="522,236 380,196 408,146 544,178" fill={t} opacity={COSTADO} />

      {/* el cuerpo: frente y costado */}
      <polygon points="238,236 380,282 380,430 238,378" fill={t} opacity={CARA} />
      <polygon points="522,236 380,282 380,430 522,378" fill={t} opacity={CANTO} />

      {/* las dos solapas de delante, caídas sobre el cuerpo */}
      <polygon points="238,236 380,282 356,338 226,284" fill={t} opacity={0.92} />
      <polygon points="522,236 380,282 404,338 534,284" fill={t} opacity={0.74} />

      {/* la cinta y la etiqueta: la nota de acento */}
      <rect x={300} y={344} width={62} height={44} fill={acento} opacity={0.9} transform="rotate(-18 331 366)" />

      <g fill="none" stroke={t} strokeWidth={2.8} opacity={0.92}>
        <polygon points="238,236 380,282 380,430 238,378" />
        <polygon points="522,236 380,282 380,430 522,378" />
        <polygon points="238,236 380,196 352,146 216,178" />
        <polygon points="522,236 380,196 408,146 544,178" />
        <polygon points="238,236 380,282 356,338 226,284" />
        <polygon points="522,236 380,282 404,338 534,284" />
      </g>
    </Lienzo>
  );
};
