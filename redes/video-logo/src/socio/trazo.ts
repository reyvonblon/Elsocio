/**
 * TRAZO A MANO: convertir una geometría exacta en una línea dibujada a pulso.
 *
 * Por qué hace falta. El 2026-11-29 la piel llegó al MARCO (papel, plancha fotográfica, cartel
 * impreso) pero no al OBJETO: dentro del marco seguían las mismas cajas de vector. Raymond lo
 * señaló mirando el reel de los carpinteros: *"¿se le podría agregar aún más detalle? en el del
 * carpintero que se vea el dibujo a mano y en el B que se vea como un plano hecho"*. Y tenía
 * razón — la voz decía "un dibujo a mano" y en pantalla había un rectángulo perfecto.
 *
 * La diferencia entre un boceto y un plano no es el contenido: es el TRAZO. Un boceto tiene la
 * línea temblorosa, se pasa en las esquinas y está dibujado dos veces porque nadie acierta a la
 * primera. Un plano tiene la línea de un pelo, las esquinas exactas y las cotas puestas.
 *
 * Nada de `rough.js` ni de ninguna librería: son sesenta líneas, y una dependencia nueva en un
 * render que ya cuesta 25 minutos es una forma cara de ahorrarse esto.
 *
 * TODO lo de aquí es DETERMINISTA (la semilla manda). Un render de Remotion dibuja el mismo
 * frame muchas veces —la hoja de contacto, los reintentos, el propio render— y una línea que
 * tiemble distinta en cada pasada se vería como ruido de video, no como un dibujo.
 */

/** mulberry32: generador barato, determinista y con buena distribución. */
const dado = (semilla: number): (() => number) => {
  let x = semilla >>> 0;
  return () => {
    x = (x + 0x6d2b79f5) >>> 0;
    let t = Math.imul(x ^ (x >>> 15), 1 | x);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

export type Punto = [number, number];

/**
 * Un camino SVG que pasa por `pts` como si lo hubiera trazado una mano.
 *
 * Cada tramo se dibuja como una curva cuadrática cuyo punto de control está desviado del centro:
 * eso es lo que hace que la recta "pandee" un poco, que es exactamente lo que hace una línea a
 * pulso. Los extremos también se mueven, o las esquinas quedarían perfectas y se notaría el
 * truco.
 */
export const aMano = (pts: Punto[], semilla: number, amplitud = 2.4, cierra = false): string => {
  if (pts.length < 2) return "";
  const r = dado(semilla);
  const mover = (p: Punto, k = 1): Punto => [
    p[0] + (r() - 0.5) * amplitud * 2 * k,
    p[1] + (r() - 0.5) * amplitud * 2 * k,
  ];
  const lista = cierra ? [...pts, pts[0]] : pts;
  let d = "";
  let previo = mover(lista[0]);
  d += `M ${previo[0].toFixed(1)} ${previo[1].toFixed(1)}`;
  for (let i = 1; i < lista.length; i++) {
    const fin = mover(lista[i]);
    const medio: Punto = [(previo[0] + fin[0]) / 2, (previo[1] + fin[1]) / 2];
    const ctrl = mover(medio, 1.7);
    d += ` Q ${ctrl[0].toFixed(1)} ${ctrl[1].toFixed(1)} ${fin[0].toFixed(1)} ${fin[1].toFixed(1)}`;
    previo = fin;
  }
  return d;
};

/**
 * Las DOS pasadas del lápiz. Nadie dibuja una línea de una sola vez: se tira una, no acaba de
 * gustar, y se repasa. Dibujar las dos con la misma semilla no serviría —saldrían encima— así
 * que la segunda lleva su propia semilla y un poco menos de opacidad.
 */
export const dosPasadas = (pts: Punto[], semilla: number, amplitud = 2.4, cierra = false): [string, string] => [
  aMano(pts, semilla, amplitud, cierra),
  aMano(pts, semilla * 7919 + 13, amplitud * 1.25, cierra),
];

/**
 * Un rectángulo a mano, con las esquinas PASADAS. Es el detalle que más delata un dibujo hecho
 * a pulso: la línea no para donde debería, se pasa dos o tres milímetros.
 */
export const rectAMano = (
  x: number, y: number, w: number, h: number, semilla: number, amplitud = 2.4, pasada = 5,
): [string, string] => {
  const r = dado(semilla + 99);
  const p = () => pasada * (0.5 + r());
  const pts: Punto[] = [
    [x - p(), y], [x + w + p(), y],
    [x + w, y - p()], [x + w, y + h + p()],
    [x + w + p(), y + h], [x - p(), y + h],
    [x, y + h + p()], [x, y - p()],
  ];
  // Cuatro lados sueltos, no un polígono cerrado: así cada esquina se pasa por su cuenta.
  const lados: Punto[][] = [
    [pts[0], pts[1]], [pts[2], pts[3]], [pts[4], pts[5]], [pts[6], pts[7]],
  ];
  return [
    lados.map((l, i) => aMano(l, semilla + i * 31, amplitud)).join(" "),
    lados.map((l, i) => aMano(l, semilla + i * 31 + 557, amplitud * 1.25)).join(" "),
  ];
};

/** Rayado de relleno a mano (el sombreado del boceto), en diagonal. */
export const rayado = (
  x: number, y: number, w: number, h: number, semilla: number, paso = 13,
): string => {
  let d = "";
  for (let k = -h; k < w; k += paso) {
    const a: Punto = [x + k, y + h];
    const b: Punto = [x + k + h, y];
    d += " " + aMano([a, b], semilla + k, 1.8);
  }
  return d.trim();
};
