import React from "react";
import { PALETA } from "../objetos/piezas";

/**
 * LO QUE SE VE CUANDO SE HABLA DE VIDEO: cámara, claqueta, línea de tiempo y la pieza
 * terminada en pantalla.
 *
 * `nichos/video-reels-marcas.md` no tenía un solo objeto propio: se contaba con `ventana`,
 * `galeria` y `grid`, que son de otros nichos. Es el fallo de §20 otra vez — la voz nombra
 * una cosa concreta y el motor no sabe dibujarla.
 *
 * Receta de §20 aplicada desde el primer trazo:
 *   1. Los planos TAPAN. Un volumen traslúcido es una caja de cristal, no un objeto.
 *   2. Tres valores de la misma tinta dan el volumen: cara 0,82 · costado 0,46 · canto 0,62.
 *      Sin colores nuevos: la piel de cartel impreso invierte la luminancia.
 *   3. Lo que importa es lo más marcado del cuadro.
 *   4. Pocas cosas y que se lean a 376 px.
 *
 * Y el par con dos lecturas, que es lo que mejor ha funcionado tres veces seguidas:
 * `montaje` y `montajeOk` son LA MISMA línea de tiempo —los mismos cinco clips, con los
 * mismos anchos— una con el material tirado y otra cuadrada. Dos líneas de tiempo distintas
 * dirían "dos cosas"; estas dos dicen "tu material, y lo que le falta".
 */

const W = 760;
const H = 560;

/** Los tres valores del volumen, los mismos que en `producto.tsx`. */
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

/** La sombra de contacto. Sin ella el objeto flota (§3.5 de la guía). */
const Suelo: React.FC<{ cx: number; cy: number; rx: number; tinta: string }> = ({ cx, cy, rx, tinta }) => (
  <ellipse cx={cx} cy={cy} rx={rx} ry={rx * 0.14} fill={tinta} opacity={0.22} />
);

// ------------------------------------------------------------------ la cámara

/**
 * Una cámara de video sobre trípode, de perfil.
 *
 * De frente una cámara es un círculo dentro de un cuadrado, igual que cualquier aparato. Lo
 * que la hace reconocible de un vistazo son tres cosas, y solo tres están dibujadas: el
 * OBJETIVO saliendo por delante, el ASA de arriba y las TRES PATAS. Un cuerpo con botones y
 * ranuras a 376 px es una mancha.
 */
export const Camara: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  return (
    <Lienzo ancho={ancho} vista="150 110 460 400">
      <Suelo cx={388} cy={494} rx={150} tinta={t} />

      {/* el trípode: tres patas y la columna. Es lo que dice "rodaje" y no "cámara de fotos" */}
      <g stroke={t} strokeWidth={9} strokeLinecap="round" opacity={COSTADO + 0.2}>
        <line x1={388} y1={352} x2={300} y2={480} />
        <line x1={388} y1={352} x2={474} y2={480} />
        <line x1={388} y1={352} x2={396} y2={472} />
      </g>
      <rect x={364} y={330} width={48} height={30} fill={t} opacity={COSTADO} />

      {/* el cuerpo: cara, tapa y costado — tres valores de la misma tinta */}
      <polygon points="258,208 294,180 544,180 508,208" fill={t} opacity={CANTO} />
      <polygon points="508,208 544,180 544,310 508,338" fill={t} opacity={COSTADO} />
      <rect x={258} y={208} width={250} height={130} fill={t} opacity={CARA} />

      {/* el objetivo, por delante: barril y aro frontal */}
      <rect x={196} y={238} width={64} height={70} fill={t} opacity={COSTADO} />
      <ellipse cx={196} cy={273} rx={13} ry={37} fill={t} opacity={CANTO} />
      <ellipse cx={196} cy={273} rx={7} ry={21} fill={t} opacity={0.95} />

      {/* el asa */}
      <rect x={312} y={150} width={168} height={16} fill={t} opacity={CANTO} />
      <rect x={322} y={166} width={16} height={18} fill={t} opacity={COSTADO} />
      <rect x={452} y={166} width={16} height={18} fill={t} opacity={COSTADO} />

      {/* la única nota de acento: la luz de grabando */}
      <circle cx={290} cy={234} r={11} fill={acento} opacity={0.95} />

      {/* el contorno: sin él los tres valores se funden a tamaño de columna */}
      <g fill="none" stroke={t} strokeWidth={2.6} opacity={0.92}>
        <rect x={258} y={208} width={250} height={130} />
        <polygon points="258,208 294,180 544,180 508,208" />
        <polygon points="508,208 544,180 544,310 508,338" />
        <rect x={196} y={238} width={64} height={70} />
      </g>
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la claqueta

/**
 * Una claqueta abierta. La silueta entera está en el BRAZO inclinado con sus dientes: sin él
 * es una pizarra. Los campos del tablero van en barras, nunca en texto inventado.
 */
export const Claqueta: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  // el brazo, levantado: se dibuja recto y se gira entero sobre la bisagra
  const dientes = [0, 1, 2, 3, 4, 5, 6];
  return (
    <Lienzo ancho={ancho} vista="160 130 440 370">
      <Suelo cx={392} cy={470} rx={168} tinta={t} />

      {/* el tablero */}
      <rect x={224} y={250} width={336} height={196} fill={t} opacity={CARA} />
      {/* la banda de dientes fija, la que cierra contra el brazo */}
      <rect x={224} y={250} width={336} height={34} fill={t} opacity={CANTO} />
      {dientes.map((i) => (
        <polygon
          key={`f${i}`}
          points={`${236 + i * 48},250 ${260 + i * 48},250 ${248 + i * 48},284 ${224 + i * 48},284`}
          fill={t}
          opacity={i % 2 ? COSTADO : 0.9}
        />
      ))}
      {/* los campos: tres renglones y una casilla, en barras */}
      <g fill={t}>
        <rect x={250} y={316} width={200} height={13} opacity={0.42} />
        <rect x={250} y={350} width={146} height={11} opacity={0.32} />
        <rect x={250} y={382} width={176} height={11} opacity={0.32} />
      </g>
      <rect x={468} y={312} width={66} height={54} fill={acento} opacity={0.85} />
      <g stroke={t} strokeWidth={2} opacity={0.38}>
        <line x1={250} y1={300} x2={534} y2={300} />
        <line x1={458} y1={300} x2={458} y2={430} />
      </g>

      {/* el brazo levantado, con sus dientes: la silueta de la claqueta */}
      <g transform="rotate(-17 236 250)">
        <rect x={224} y={196} width={336} height={44} fill={t} opacity={COSTADO} />
        {dientes.map((i) => (
          <polygon
            key={`b${i}`}
            points={`${224 + i * 48},196 ${248 + i * 48},196 ${260 + i * 48},240 ${236 + i * 48},240`}
            fill={t}
            opacity={i % 2 ? 0.9 : COSTADO}
          />
        ))}
        <rect x={224} y={196} width={336} height={44} fill="none" stroke={t} strokeWidth={2.6} opacity={0.92} />
      </g>

      {/* la bisagra */}
      <circle cx={236} cy={250} r={13} fill={t} opacity={CANTO} />
      <circle cx={236} cy={250} r={13} fill="none" stroke={t} strokeWidth={2.4} opacity={0.9} />

      <rect x={224} y={250} width={336} height={196} fill="none" stroke={t} strokeWidth={2.8} opacity={0.92} />
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la línea de tiempo

/**
 * LA MISMA línea de tiempo, con el material tirado y ya montada.
 *
 * Los cinco clips tienen los MISMOS anchos en las dos versiones: es la regla de la cocina y
 * de la habitación. Si fueran otros clips el reel diría "dos proyectos distintos", y lo que
 * tiene que decir es "este material, y lo que le falta para ser una pieza".
 *
 * Revuelto: los clips sueltos, desalineados y con huecos; el audio por su cuenta y sin
 * cabezal. Montado: pegados, a ras, el audio debajo con su onda y el cabezal corriendo.
 */
const ANCHOS = [118, 72, 152, 88, 128];
const HUECOS = [0, 34, -18, 46, 12];
const SALTOS = [0, -26, 18, -12, 30];

export const Montaje: React.FC<{ acento?: string; ancho?: number; ordenado?: boolean }> = ({
  acento = PALETA.acento,
  ancho = 720,
  ordenado = false,
}) => {
  const t = PALETA.texto;
  const x0 = 86;
  const yVideo = 232;
  const altoVideo = 96;
  const yAudio = ordenado ? 346 : 392;

  let x = x0;
  const clips = ANCHOS.map((w, i) => {
    const px = ordenado ? x : x + HUECOS.slice(0, i + 1).reduce((a, b) => a + b, 0);
    x += w + (ordenado ? 0 : 0);
    return { x: px, w, y: yVideo + (ordenado ? 0 : SALTOS[i]) };
  });
  const finVideo = clips[clips.length - 1].x + clips[clips.length - 1].w;

  return (
    <Lienzo ancho={ancho} vista="40 150 680 330">
      {/* las dos pistas: muy apagadas, para que lo que se mete dentro resalte (§20, regla 3) */}
      <g fill={t}>
        <rect x={60} y={yVideo - 16} width={640} height={altoVideo + 32} opacity={0.05} />
        <rect x={60} y={yAudio - 12} width={640} height={76} opacity={0.04} />
      </g>
      {/* la regla de tiempos */}
      <g stroke={t} strokeWidth={2} opacity={0.22}>
        <line x1={60} y1={196} x2={700} y2={196} />
        {[0, 1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
          <line key={i} x1={60 + i * 80} y1={182} x2={60 + i * 80} y2={196} />
        ))}
      </g>

      {/* los clips de video */}
      {clips.map((c, i) => (
        <g key={i}>
          <rect x={c.x} y={c.y} width={c.w} height={altoVideo} fill={t} opacity={CARA} />
          {/* el canto: lo que hace que un clip sea un trozo de algo y no un rectángulo */}
          <rect x={c.x} y={c.y} width={c.w} height={18} fill={t} opacity={CANTO} />
          <rect x={c.x} y={c.y} width={c.w} height={altoVideo} fill="none" stroke={t} strokeWidth={2.4} opacity={0.9} />
          {/* el fotograma de dentro, en dos trazos */}
          <g stroke={t} strokeWidth={2} opacity={0.3}>
            <line x1={c.x + 10} y1={c.y + altoVideo - 26} x2={c.x + c.w - 10} y2={c.y + altoVideo - 26} />
          </g>
          {ordenado && i > 0 && (
            /* la transición: solo existe cuando están pegados, y es la mitad del sentido */
            <polygon
              points={`${c.x - 13},${c.y} ${c.x + 13},${c.y} ${c.x + 13},${c.y + altoVideo} ${c.x - 13},${c.y + altoVideo}`}
              fill={acento}
              opacity={0.75}
            />
          )}
        </g>
      ))}

      {/* el audio */}
      {ordenado ? (
        <g>
          <rect x={x0} y={yAudio} width={finVideo - x0} height={52} fill={t} opacity={COSTADO} />
          <g stroke={t} strokeWidth={2.6} opacity={0.9}>
            {Array.from({ length: 34 }).map((_, i) => {
              const h = 8 + ((i * 7) % 11) * 1.9;
              const px = x0 + 10 + i * ((finVideo - x0 - 20) / 34);
              return <line key={i} x1={px} y1={yAudio + 26 - h} x2={px} y2={yAudio + 26 + h} />;
            })}
          </g>
          <rect x={x0} y={yAudio} width={finVideo - x0} height={52} fill="none" stroke={t} strokeWidth={2.2} opacity={0.9} />
        </g>
      ) : (
        /* suelto: dos trozos de audio que no cuadran con nada */
        <g>
          <rect x={x0 + 74} y={yAudio} width={150} height={44} fill={t} opacity={COSTADO} />
          <rect x={x0 + 330} y={yAudio + 10} width={96} height={44} fill={t} opacity={COSTADO} />
          <g fill="none" stroke={t} strokeWidth={2.2} opacity={0.88}>
            <rect x={x0 + 74} y={yAudio} width={150} height={44} />
            <rect x={x0 + 330} y={yAudio + 10} width={96} height={44} />
          </g>
        </g>
      )}

      {/* el cabezal: solo en la montada. Una línea de tiempo sin cabezal no se está viendo */}
      {ordenado && (
        <g>
          <line x1={x0 + 250} y1={176} x2={x0 + 250} y2={yAudio + 66} stroke={acento} strokeWidth={4} opacity={0.95} />
          <polygon
            points={`${x0 + 236},176 ${x0 + 264},176 ${x0 + 250},196`}
            fill={acento}
            opacity={0.95}
          />
        </g>
      )}
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la pieza terminada

/**
 * La pieza montada, en la pantalla donde se va a ver: vertical, con el botón de reproducir y
 * la barra de avance. Es el final del nicho — lo que el cliente recibe.
 *
 * Dentro NO hay un diseño de nadie: un horizonte y un volumen, lo mínimo para que se lea
 * "hay algo grabado ahí" sin dibujar la marca de un cliente.
 */
export const PantallaReel: React.FC<{ acento?: string; ancho?: number }> = ({
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const t = PALETA.texto;
  const x = 282;
  const y = 84;
  const w = 196;
  const h = 408;
  return (
    <Lienzo ancho={ancho} vista="210 50 340 490">
      <Suelo cx={380} cy={508} rx={118} tinta={t} />
      {/* el bisel */}
      <rect x={x - 14} y={y - 14} width={w + 28} height={h + 28} rx={26} fill={t} opacity={COSTADO} />
      {/* el cristal: la cara, el plano que TAPA */}
      <rect x={x} y={y} width={w} height={h} rx={14} fill={t} opacity={0.14} />
      <rect x={x} y={y} width={w} height={h} rx={14} fill="none" stroke={t} strokeWidth={2.4} opacity={0.6} />

      {/* lo grabado: un horizonte y un volumen. Nada reconocible de ningún cliente */}
      <rect x={x} y={y + 230} width={w} height={h - 230} fill={t} opacity={0.3} />
      <polygon
        points={`${x + 44},${y + 230} ${x + 96},${y + 168} ${x + 148},${y + 230}`}
        fill={t}
        opacity={CANTO}
      />
      <rect x={x + 120} y={y + 196} width={56} height={34} fill={t} opacity={CARA} />

      {/* el botón de reproducir: lo que dice "esto es video" y no "esto es una foto" */}
      <circle cx={x + w / 2} cy={y + 150} r={40} fill={t} opacity={0.2} />
      <circle cx={x + w / 2} cy={y + 150} r={40} fill="none" stroke={t} strokeWidth={3} opacity={0.85} />
      <polygon
        points={`${x + w / 2 - 13},${y + 130} ${x + w / 2 + 20},${y + 150} ${x + w / 2 - 13},${y + 170}`}
        fill={t}
        opacity={0.95}
      />

      {/* la barra de avance: la única nota de acento */}
      <rect x={x + 18} y={y + h - 46} width={w - 36} height={7} fill={t} opacity={0.28} />
      <rect x={x + 18} y={y + h - 46} width={(w - 36) * 0.62} height={7} fill={acento} opacity={0.95} />
      {/* los subtítulos, en barras: nunca texto inventado */}
      <g fill={t}>
        <rect x={x + 40} y={y + h - 86} width={w - 80} height={10} opacity={0.5} />
        <rect x={x + 62} y={y + h - 70} width={w - 124} height={8} opacity={0.34} />
      </g>

      <rect x={x - 14} y={y - 14} width={w + 28} height={h + 28} rx={26} fill="none" stroke={t} strokeWidth={2.8} opacity={0.92} />
    </Lienzo>
  );
};
