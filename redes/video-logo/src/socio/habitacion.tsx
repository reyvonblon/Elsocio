import React from "react";
import { PALETA } from "../objetos/piezas";

/**
 * LA MISMA HABITACIÓN, VACÍA Y AMOBLADA.
 *
 * Nace del mismo fallo que ya arreglamos una vez con la cocina (`croquis.tsx`, §18 bis de
 * `contexto/guia-estilo-video.md`) y que seguía vivo en esta pieza: `AntesDespues` dibujaba un
 * marco gris con un rectángulo celeste de ventana y, cuando estaba "amoblado", cuatro
 * rectángulos de colores. La voz decía "lo amoblo" y en pantalla había cuatro cajas. Un
 * rectángulo redondeado no es un sofá, igual que no era un producto.
 *
 * Igual que en la cocina, lo que hace que las dos versiones digan algo es que **la geometría es
 * la misma**: el mismo cuarto, la misma ventana, la misma luz entrando por el mismo sitio. Si
 * fueran dos habitaciones distintas el reel diría "dos sitios", y lo que tiene que decir es
 * "el mismo sitio, y uno de los dos se deja imaginar".
 *
 * Perspectiva de un punto, construida con dos funciones (`piso` y `subir`) en vez de a ojo: los
 * muebles se colocan en coordenadas de PLANTA (u = de izquierda a derecha, t = de la pared del
 * fondo hacia el espectador) y la perspectiva los coloca sola. Dibujar cada mueble con
 * coordenadas de pantalla a mano es cómo se consigue que una silla flote por encima del suelo.
 *
 * Se dibuja en claro sobre transparente, como el resto de piezas: la piel de soporte claro le
 * da la vuelta a la luminancia con su `filtroObjeto` y esto se convierte en tinta sobre papel
 * sin tener que saber nada.
 */

const W = 760;
const H = 560;

/** El cuarto, en coordenadas. Las dos versiones leen de aquí: por eso se reconoce que es el mismo. */
const R = {
  // la pared del fondo, el rectángulo del que cuelga todo lo demás
  fondo: { x: 236, y: 168, w: 320, h: 256 },
  // las esquinas del cuadro, adonde van a morir las líneas de fuga
  marco: { x0: 24, y0: 40, x1: 736, y1: 528 },
  // la ventana, en la pared del fondo. Es lo único que tiene un cuarto vacío, y es de donde
  // sale la luz que cae en el suelo: por eso está aquí arriba y no dentro de una versión.
  ventana: { x: 418, y: 206, w: 118, h: 142 },
  zocalo: 13,
};

const sueloFondo = R.fondo.y + R.fondo.h;

/**
 * Un punto del SUELO en coordenadas de planta.
 * `u` = 0 pegado a la pared izquierda, 1 a la derecha. `t` = 0 contra la pared del fondo,
 * 1 en el borde de abajo del cuadro.
 */
const piso = (u: number, t: number): [number, number] => {
  const xF = R.fondo.x + u * R.fondo.w;
  const xC = R.marco.x0 + u * (R.marco.x1 - R.marco.x0);
  return [xF + (xC - xF) * t, sueloFondo + (R.marco.y1 - sueloFondo) * t];
};

/**
 * Cuánto sube en pantalla una altura `h` medida en la pared del fondo, cuando está a
 * profundidad `t`. Lo que está más cerca se ve más grande: sin esto, un sofá en primer plano
 * mide lo mismo que un cuadro colgado al fondo y el cuarto se lee plano.
 */
const subir = (h: number, t: number): number => h * (1 + 0.78 * t);

type Caja = { u0: number; u1: number; t0: number; t1: number; h: number; base?: number };

/** Las tres caras visibles de un volumen apoyado en el suelo: tapa, frente y costado. */
const caras = ({ u0, u1, t0, t1, h, base = 0 }: Caja) => {
  const p = (u: number, t: number, altura: number): string => {
    const [x, y] = piso(u, t);
    return `${x.toFixed(1)},${(y - subir(altura, t)).toFixed(1)}`;
  };
  return {
    // la tapa: lo que se ve desde arriba
    tapa: [p(u0, t0, base + h), p(u1, t0, base + h), p(u1, t1, base + h), p(u0, t1, base + h)].join(" "),
    // el frente: la cara que mira al espectador
    frente: [p(u0, t1, base + h), p(u1, t1, base + h), p(u1, t1, base), p(u0, t1, base)].join(" "),
    // el costado izquierdo, que es el que se ve con la fuga a la derecha del mueble
    costado: [p(u0, t0, base + h), p(u0, t1, base + h), p(u0, t1, base), p(u0, t0, base)].join(" "),
  };
};

/** La sombra que un mueble deja en el suelo. Sin esto todo flota, que es la queja de §18 ter. */
const sombraDe = ({ u0, u1, t0, t1 }: Caja, tinta: string, key: string) => (
  <polygon
    key={key}
    points={[piso(u0 - 0.015, t0), piso(u1 + 0.03, t0), piso(u1 + 0.05, t1 + 0.03), piso(u0, t1 + 0.02)]
      .map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`)
      .join(" ")}
    fill={tinta}
    opacity={0.42}
  />
);

// ------------------------------------------------------------------ el cuarto, sin nada dentro

const Cuarto: React.FC<{ tinta: string }> = ({ tinta }) => {
  const f = R.fondo;
  const m = R.marco;
  const poli = (pts: [number, number][]) => pts.map(([x, y]) => `${x},${y}`).join(" ");
  return (
    <>
      <defs>
        <linearGradient id="hab-luz" x1="0" y1="0" x2="0.4" y2="1">
          <stop offset="0%" stopColor={tinta} stopOpacity={0.3} />
          <stop offset="100%" stopColor={tinta} stopOpacity={0} />
        </linearGradient>
        <linearGradient id="hab-pared" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={tinta} stopOpacity={0.09} />
          <stop offset="100%" stopColor={tinta} stopOpacity={0.03} />
        </linearGradient>
        <linearGradient id="hab-cristal" x1="0" y1="0" x2="0.3" y2="1">
          <stop offset="0%" stopColor={tinta} stopOpacity={0.42} />
          <stop offset="100%" stopColor={tinta} stopOpacity={0.16} />
        </linearGradient>
      </defs>

      {/* las cuatro superficies del cuarto, cada una en su valor: eso es lo que da la esquina */}
      <polygon points={poli([[m.x0, m.y0], [f.x, f.y], [f.x + f.w, f.y], [m.x1, m.y0]])} fill={tinta} opacity={0.03} />
      <polygon points={poli([[m.x0, m.y0], [f.x, f.y], [f.x, sueloFondo], [m.x0, m.y1]])} fill={tinta} opacity={0.07} />
      <polygon points={poli([[m.x1, m.y0], [f.x + f.w, f.y], [f.x + f.w, sueloFondo], [m.x1, m.y1]])} fill={tinta} opacity={0.045} />
      <rect x={f.x} y={f.y} width={f.w} height={f.h} fill="url(#hab-pared)" />
      <polygon points={poli([[f.x, sueloFondo], [f.x + f.w, sueloFondo], [m.x1, m.y1], [m.x0, m.y1]])} fill={tinta} opacity={0.1} />

      {/* las aristas: las dos verticales del fondo y las cuatro que se van a la fuga */}
      <g stroke={tinta} strokeWidth={1.3} opacity={0.3} fill="none">
        <line x1={f.x} y1={f.y} x2={f.x} y2={sueloFondo} />
        <line x1={f.x + f.w} y1={f.y} x2={f.x + f.w} y2={sueloFondo} />
        <line x1={f.x} y1={f.y} x2={f.x + f.w} y2={f.y} />
        <line x1={f.x} y1={sueloFondo} x2={f.x + f.w} y2={sueloFondo} />
        <line x1={f.x} y1={f.y} x2={m.x0} y2={m.y0} />
        <line x1={f.x + f.w} y1={f.y} x2={m.x1} y2={m.y0} />
        <line x1={f.x} y1={sueloFondo} x2={m.x0} y2={m.y1} />
        <line x1={f.x + f.w} y1={sueloFondo} x2={m.x1} y2={m.y1} />
      </g>

      {/* el rodapié. Es el detalle que convierte tres polígonos en una habitación de verdad */}
      <g fill={tinta} opacity={0.22}>
        <rect x={f.x} y={sueloFondo - R.zocalo} width={f.w} height={R.zocalo} />
        <polygon points={poli([[f.x, sueloFondo - R.zocalo], [f.x, sueloFondo], [m.x0, m.y1], [m.x0, m.y1 - R.zocalo * 2.1]])} />
        <polygon points={poli([[f.x + f.w, sueloFondo - R.zocalo], [f.x + f.w, sueloFondo], [m.x1, m.y1], [m.x1, m.y1 - R.zocalo * 2.1]])} />
      </g>

      {/* la ventana: marco, cristal y cruceta */}
      <g>
        <rect x={R.ventana.x - 7} y={R.ventana.y - 7} width={R.ventana.w + 14} height={R.ventana.h + 14} fill={tinta} opacity={0.2} />
        <rect x={R.ventana.x} y={R.ventana.y} width={R.ventana.w} height={R.ventana.h} fill="url(#hab-cristal)" />
        <g stroke={tinta} strokeWidth={2.2} opacity={0.55}>
          <line x1={R.ventana.x + R.ventana.w / 2} y1={R.ventana.y} x2={R.ventana.x + R.ventana.w / 2} y2={R.ventana.y + R.ventana.h} />
          <line x1={R.ventana.x} y1={R.ventana.y + R.ventana.h * 0.42} x2={R.ventana.x + R.ventana.w} y2={R.ventana.y + R.ventana.h * 0.42} />
        </g>
        <rect x={R.ventana.x} y={R.ventana.y} width={R.ventana.w} height={R.ventana.h} fill="none" stroke={tinta} strokeWidth={2.6} opacity={0.62} />
      </g>

      {/* la luz que entra por la ventana y cae torcida en el suelo */}
      <polygon
        points={poli([
          [R.ventana.x, sueloFondo],
          [R.ventana.x + R.ventana.w, sueloFondo],
          piso(1.02, 0.56),
          piso(0.34, 0.52),
        ])}
        fill="url(#hab-luz)"
      />
    </>
  );
};

// ------------------------------------------------------------------ lo que se le mete dentro

const Muebles: React.FC<{ tinta: string; acento: string }> = ({ tinta, acento }) => {
  const sofa: Caja = { u0: 0.17, u1: 0.61, t0: 0.28, t1: 0.54, h: 44 };
  const respaldo: Caja = { u0: 0.17, u1: 0.61, t0: 0.28, t1: 0.34, h: 84, base: 44 };
  const brazoI: Caja = { u0: 0.17, u1: 0.23, t0: 0.28, t1: 0.54, h: 60 };
  const brazoD: Caja = { u0: 0.55, u1: 0.61, t0: 0.28, t1: 0.54, h: 60 };
  const mesa: Caja = { u0: 0.29, u1: 0.5, t0: 0.68, t1: 0.82, h: 30 };

  const cuerpo = (c: Caja, key: string, claro = 0.3) => {
    const k = caras(c);
    return (
      <g key={key}>
        <polygon points={k.costado} fill={tinta} opacity={claro * 0.46} />
        <polygon points={k.frente} fill={tinta} opacity={claro * 0.72} />
        <polygon points={k.tapa} fill={tinta} opacity={claro} />
        <g fill="none" stroke={tinta} strokeWidth={2.1} opacity={0.88}>
          <polygon points={k.tapa} />
          <polygon points={k.frente} />
        </g>
      </g>
    );
  };

  // el cojín va en el acento: es la única nota de color de la habitación, y es justo lo que
  // hace que una foto amoblada se vea "decorada" en vez de "llena de muebles"
  const cojin = caras({ u0: 0.26, u1: 0.35, t0: 0.32, t1: 0.38, h: 34, base: 44 });
  const lamparaPie = piso(0.9, 0.56);

  return (
    <>
      {/* la alfombra, antes que nada: todo lo demás se apoya encima */}
      <polygon
        points={[piso(0.12, 0.22), piso(0.74, 0.22), piso(0.8, 0.82), piso(0.06, 0.82)]
          .map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`)
          .join(" ")}
        fill={tinta}
        opacity={0.22}
        stroke={tinta}
        strokeWidth={2}
        strokeOpacity={0.5}
      />

      {sombraDe(sofa, tinta, "s-sofa")}
      {sombraDe(mesa, tinta, "s-mesa")}

      {/* el sofá: asiento, respaldo y los dos brazos. Cuatro volúmenes, no un rectángulo */}
      {cuerpo(respaldo, "respaldo", 0.6)}
      {cuerpo(sofa, "asiento", 0.88)}
      <polygon points={cojin.frente} fill={acento} opacity={0.85} />
      <polygon points={cojin.tapa} fill={acento} opacity={0.6} />
      {cuerpo(brazoI, "brazo-i", 0.8)}
      {cuerpo(brazoD, "brazo-d", 0.8)}

      {/* mesa de centro: tapa y cuatro patas finas */}
      {cuerpo(mesa, "mesa", 0.78)}
      {[
        [0.31, 0.7],
        [0.49, 0.7],
        [0.3, 0.81],
        [0.5, 0.81],
      ].map(([u, t], i) => {
        const [x, y] = piso(u, t);
        return <line key={i} x1={x} y1={y} x2={x} y2={y - subir(30, t)} stroke={tinta} strokeWidth={2.6} opacity={0.8} />;
      })}

      {/* lámpara de pie: poste y pantalla. Es lo que dice "aquí se enciende algo de noche" */}
      <g stroke={tinta} fill="none">
        <line x1={lamparaPie[0]} y1={lamparaPie[1]} x2={lamparaPie[0]} y2={lamparaPie[1] - subir(176, 0.42)} strokeWidth={3.4} opacity={0.85} />
        <line x1={lamparaPie[0] - 20} y1={lamparaPie[1]} x2={lamparaPie[0] + 20} y2={lamparaPie[1]} strokeWidth={4.4} opacity={0.75} />
      </g>
      <polygon
        points={[
          [lamparaPie[0] - 34, lamparaPie[1] - subir(176, 0.42)],
          [lamparaPie[0] + 34, lamparaPie[1] - subir(176, 0.42)],
          [lamparaPie[0] + 24, lamparaPie[1] - subir(222, 0.42)],
          [lamparaPie[0] - 24, lamparaPie[1] - subir(222, 0.42)],
        ]
          .map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`)
          .join(" ")}
        fill={tinta}
        opacity={0.58}
        stroke={tinta}
        strokeWidth={2.1}
        strokeOpacity={0.9}
      />

      {/* el cuadro encima del sofá, y las cortinas a los lados de la ventana */}
      <g>
        <rect x={R.fondo.x + 40} y={R.fondo.y + 18} width={104} height={74} fill={tinta} opacity={0.3} stroke={tinta} strokeWidth={2.4} strokeOpacity={0.85} />
        <line x1={R.fondo.x + 40} y1={R.fondo.y + 74} x2={R.fondo.x + 144} y2={R.fondo.y + 50} stroke={tinta} strokeWidth={1.8} opacity={0.6} />
      </g>
      {[R.ventana.x - 30, R.ventana.x + R.ventana.w + 8].map((x, i) => (
        <rect key={i} x={x} y={R.ventana.y - 20} width={22} height={R.ventana.h + 46} fill={tinta} opacity={0.4} stroke={tinta} strokeWidth={1.8} strokeOpacity={0.75} />
      ))}
    </>
  );
};

// ------------------------------------------------------------------ el despachador

/**
 * Igual que el croquis de la cocina: por debajo de 480 px el dibujo se RECORTA en vez de
 * encogerse. A tamaño de columna, el rodapié, la cruceta de la ventana y las patas de la mesa
 * se funden en una mancha gris y el cuarto amoblado deja de distinguirse del vacío — que es lo
 * único que este par de piezas tiene que conseguir.
 */
const ENCUADRE_COMPACTO = "90 120 580 420";

export const Habitacion: React.FC<{ amoblada?: boolean; acento?: string; ancho?: number }> = ({
  amoblada = false,
  acento = PALETA.acento,
  ancho = 720,
}) => {
  const compacto = ancho < 480;
  const vista = compacto ? ENCUADRE_COMPACTO : `0 0 ${W} ${H}`;
  const [, , vw, vh] = vista.split(" ").map(Number);
  return (
    <svg width={ancho} height={(ancho * vh) / vw} viewBox={vista} style={{ display: "block", overflow: "visible" }}>
      <Cuarto tinta={PALETA.texto} />
      {amoblada && <Muebles tinta={PALETA.texto} acento={acento} />}
    </svg>
  );
};
