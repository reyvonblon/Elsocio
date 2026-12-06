/**
 * PERSONAJES DE ALTA RESOLUCIÓN, dibujados por partes.
 *
 * El diagnóstico (Raymond, 2026-11-28, mirando un primer plano): "que sean personajes con más
 * calidad, que se vean". Tenía razón y el problema estaba medido mal por mí: no era el pixel
 * art, era la RESOLUCIÓN. Un sprite de 24x44 ampliado x6 son bloques de 6x6 píxeles — la cara
 * queda plana y el traje es una mancha negra. A 56x104 hay sitio para cejas, pupila, pliegues
 * del traje, dedos y sombras.
 *
 * Y se dibuja POR PARTES (cabeza, torso, dos brazos, piernas) en vez de como una sola lámina:
 *  - Actuar deja de ser "intercambiar filas" y pasa a ser mover una parte. La cabeza puede
 *    girar e inclinarse, los brazos suben y bajan, el torso se balancea — que es exactamente
 *    lo que §15.1 midió en la referencia y lo que no teníamos.
 *  - Cada parte se dibuja UNA vez al cargar el módulo y se reutiliza en los 687 fotogramas.
 *
 * Las partes se dibujan con primitivas (rectángulo, elipse, trapecio) y no a mano celda por
 * celda: una elipse de 26 píxeles sale perfecta y simétrica, y a mano no.
 */

import { estampar, pintar, type Rejilla, type Sprite } from "./lienzo";

// ------------------------------------------------------------------ lienzo de caracteres

type Lamina = { w: number; h: number; celdas: string[][] };

const lamina = (w: number, h: number): Lamina => ({
  w,
  h,
  celdas: Array.from({ length: h }, () => new Array<string>(w).fill(".")),
});

const punto = (L: Lamina, x: number, y: number, c: string): void => {
  const px = Math.round(x);
  const py = Math.round(y);
  if (px < 0 || px >= L.w || py < 0 || py >= L.h) return;
  L.celdas[py][px] = c;
};

const rect = (L: Lamina, x: number, y: number, w: number, h: number, c: string): void => {
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) punto(L, x + i, y + j, c);
};

/** Elipse rellena, centrada en (cx,cy). Lo que hace que una cabeza no sea una caja. */
const elipse = (L: Lamina, cx: number, cy: number, rx: number, ry: number, c: string): void => {
  for (let dy = -ry; dy <= ry; dy++) {
    const span = rx * Math.sqrt(Math.max(0, 1 - (dy / ry) ** 2));
    for (let dx = -Math.round(span); dx <= Math.round(span); dx++) punto(L, cx + dx, cy + dy, c);
  }
};

/** Trapecio vertical: ancho `wArriba` arriba y `wAbajo` abajo. Hombros, faldón, piernas. */
const trapecio = (L: Lamina, cx: number, y: number, h: number, wArriba: number, wAbajo: number, c: string): void => {
  for (let j = 0; j < h; j++) {
    const w = wArriba + ((wAbajo - wArriba) * j) / Math.max(1, h - 1);
    for (let i = -Math.round(w / 2); i <= Math.round(w / 2); i++) punto(L, cx + i, y + j, c);
  }
};

const aSprite = (L: Lamina, paleta: Record<string, string>): Sprite => ({
  paleta,
  lineas: L.celdas.map((f) => f.join("")),
});

// ------------------------------------------------------------------ paletas

const PAL = {
  K: "#17171d", // traje
  k: "#23232c", // traje iluminado
  n: "#0b0b0f", // traje en sombra
  W: "#f3ead7", // ala del sombrero, camisa
  w: "#cdc2a9", // sombra del ala
  S: "#e2b68e", // piel
  s: "#c58c63", // sombra de piel
  h: "#a96c45", // sombra fuerte
  L: "#b9cbd6", // lente
  l: "#e8f1f5", // brillo del lente
  M: "#3a3a44", // montura
  R: "#9c1c2e", // corbata y cinta
  r: "#64101c", // sombra de la corbata
  B: "#2a1f17", // mostacho y cejas
  A: "#3f5163", // camisa del cliente
  a: "#2d3b49", // sombra de su camisa
  J: "#47536a", // pantalón
  j: "#333c4d", // sombra del pantalón
  H: "#2b2420", // pelo
  P: "#1b1b22", // zapatos
  O: "#000000", // contorno
};

// ------------------------------------------------------------------ El Socio, por partes

/**
 * Cabeza con sombrero: 56 x 48. El ancla (lo que se alinea con el cuello) es el centro
 * horizontal y la última fila.
 *
 * Mantiene la identidad del logo: ala blanca ancha, cinta vino, gafas de doble trazo,
 * mostacho de puntas. A esta resolución además hay sitio para la pupila y para las cejas, que
 * es lo que hace que una cara mire en vez de estar dibujada.
 */
const construirCabeza = (boca: number, cejas: number): Sprite => {
  const L = lamina(56, 48);
  // --- cara
  elipse(L, 28, 28, 13, 15, "S");
  rect(L, 15, 28, 27, 12, "S");
  // mentón y mandíbula en sombra
  elipse(L, 28, 38, 12, 6, "S");
  for (let x = 16; x < 41; x++) punto(L, x, 43, "s");
  // orejas
  elipse(L, 14, 29, 2, 4, "s");
  elipse(L, 42, 29, 2, 4, "s");
  // --- cejas (suben o bajan con `cejas`: -1 enojado, 0 normal, 1 sorprendido)
  rect(L, 18, 22 - cejas, 8, 2, "B");
  rect(L, 31, 22 - cejas, 8, 2, "B");
  // --- gafas: montura de doble trazo y lentes con brillo
  rect(L, 16, 25, 11, 9, "M");
  rect(L, 30, 25, 11, 9, "M");
  rect(L, 27, 28, 3, 2, "M");
  rect(L, 18, 27, 8, 6, "L");
  rect(L, 32, 27, 8, 6, "L");
  rect(L, 18, 27, 3, 2, "l");
  rect(L, 32, 27, 3, 2, "l");
  // patillas de las gafas
  rect(L, 13, 27, 3, 2, "M");
  rect(L, 41, 27, 3, 2, "M");
  // --- nariz
  rect(L, 27, 34, 3, 3, "s");
  punto(L, 26, 36, "s");
  // --- mostacho de puntas enrolladas (la firma de la marca)
  rect(L, 19, 37, 19, 4, "B");
  rect(L, 16, 36, 4, 3, "B");
  rect(L, 37, 36, 4, 3, "B");
  punto(L, 15, 35, "B");
  punto(L, 41, 35, "B");
  // --- boca: se abre debajo del mostacho
  if (boca > 0) {
    rect(L, 24, 41, 9, boca, "n");
    rect(L, 25, 41 + boca, 7, 1, "h");
  }
  // --- sombrero: copa, cinta y ala
  rect(L, 17, 2, 23, 12, "K");
  elipse(L, 28, 3, 12, 3, "k");
  rect(L, 16, 11, 25, 4, "R");
  rect(L, 16, 14, 25, 1, "r");
  elipse(L, 28, 16, 27, 4, "W");
  elipse(L, 28, 18, 26, 2, "w");
  return aSprite(L, PAL);
};

/** Torso con traje, camisa y corbata: 44 x 38. Ancla: centro, fila 0 (el cuello). */
const construirTorso = (): Sprite => {
  const L = lamina(44, 38);
  // cuello y camisa
  rect(L, 18, 0, 8, 4, "S");
  trapecio(L, 22, 3, 7, 14, 20, "W");
  // saco
  trapecio(L, 22, 4, 34, 26, 32, "K");
  // solapas en V
  for (let j = 0; j < 14; j++) {
    const d = 7 - Math.round(j * 0.42);
    rect(L, 22 - d - 3, 4 + j, 3, 1, "k");
    rect(L, 22 + d, 4 + j, 3, 1, "k");
  }
  // corbata: nudo y caída
  rect(L, 20, 4, 5, 4, "R");
  trapecio(L, 22, 8, 16, 4, 6, "R");
  rect(L, 21, 22, 4, 2, "r");
  // botón y bolsillo
  punto(L, 25, 24, "k");
  rect(L, 28, 20, 6, 1, "k");
  // sombra inferior del saco
  rect(L, 6, 35, 32, 3, "n");
  return aSprite(L, PAL);
};

/**
 * Brazo: 12 x 30, con mano. Ancla: centro, fila 0 (el hombro). El ángulo se consigue
 * desplazando cada fila, que a esta resolución se lee como un brazo doblado.
 */
const construirBrazo = (inclinacion: number, abierta: boolean): Sprite => {
  const L = lamina(16, 32);
  for (let j = 0; j < 24; j++) {
    const dx = Math.round((inclinacion * j) / 23);
    rect(L, 5 + dx, j, 6, 1, j < 12 ? "K" : "k");
    punto(L, 4 + dx, j, "n");
  }
  // puño de camisa
  const dxFin = Math.round(inclinacion);
  rect(L, 5 + dxFin, 23, 6, 2, "W");
  // mano: cerrada o abierta con dedos insinuados
  const mx = 8 + dxFin;
  elipse(L, mx, 27, 4, 4, "S");
  if (abierta) {
    punto(L, mx - 3, 30, "s");
    punto(L, mx - 1, 31, "s");
    punto(L, mx + 1, 31, "s");
    punto(L, mx + 3, 30, "s");
  } else {
    rect(L, mx - 3, 28, 7, 2, "s");
  }
  return aSprite(L, PAL);
};

/** Piernas y zapatos: 32 x 36. Ancla: centro, fila 0 (la cintura). `paso` separa las piernas. */
const construirPiernas = (paso: number, pantalon: string, zapato: string): Sprite => {
  const L = lamina(32, 36);
  const sep = 3 + paso;
  for (let j = 0; j < 29; j++) {
    const d = Math.round((paso * j) / 28);
    rect(L, 16 - sep - 6 + (paso > 0 ? -d : 0), j, 7, 1, pantalon);
    rect(L, 16 + sep - 1 + (paso > 0 ? d : 0), j, 7, 1, pantalon);
  }
  // zapatos, un poco más largos hacia adelante
  rect(L, 16 - sep - 7 + (paso > 0 ? -paso : 0), 29, 10, 5, zapato);
  rect(L, 16 + sep - 2 + (paso > 0 ? paso : 0), 29, 10, 5, zapato);
  rect(L, 16 - sep - 7, 34, 10, 2, "O");
  rect(L, 16 + sep - 2, 34, 10, 2, "O");
  return aSprite(L, PAL);
};

// ------------------------------------------------------------------ el cliente

/** Cabeza del cliente: 48 x 40. Sin sombrero, con pelo y ojos de verdad (parpadea). */
const construirCabezaCliente = (boca: number, ojos: boolean, cejas: number): Sprite => {
  const L = lamina(48, 40);
  elipse(L, 24, 20, 13, 15, "S");
  rect(L, 11, 20, 27, 11, "S");
  elipse(L, 24, 30, 12, 6, "S");
  for (let x = 12; x < 37; x++) punto(L, x, 35, "s");
  elipse(L, 10, 21, 2, 4, "s");
  elipse(L, 38, 21, 2, 4, "s");
  // pelo
  elipse(L, 24, 10, 14, 9, "H");
  rect(L, 10, 10, 29, 4, "H");
  for (let x = 11; x < 38; x += 5) rect(L, x, 13, 3, 2, "H");
  // cejas
  rect(L, 14, 16 - cejas, 7, 2, "H");
  rect(L, 27, 16 - cejas, 7, 2, "H");
  // ojos: blanco, iris y pupila. Cerrados = una línea.
  if (ojos) {
    rect(L, 14, 19, 7, 5, "W");
    rect(L, 27, 19, 7, 5, "W");
    rect(L, 16, 20, 3, 3, "M");
    rect(L, 29, 20, 3, 3, "M");
    punto(L, 16, 20, "l");
    punto(L, 29, 20, "l");
  } else {
    rect(L, 14, 21, 7, 2, "s");
    rect(L, 27, 21, 7, 2, "s");
  }
  // nariz
  rect(L, 23, 25, 3, 3, "s");
  // boca
  if (boca > 0) rect(L, 20, 30, 8, boca, "h");
  else rect(L, 20, 31, 8, 1, "s");
  return aSprite(L, PAL);
};

/** Torso del cliente: camiseta lisa, 40 x 34. El color se cambia por recolor de `A`. */
const construirTorsoCliente = (): Sprite => {
  const L = lamina(40, 34);
  rect(L, 16, 0, 8, 4, "S");
  trapecio(L, 20, 3, 31, 24, 28, "A");
  // costuras de las mangas y pliegue central
  rect(L, 8, 6, 2, 12, "a");
  rect(L, 30, 6, 2, 12, "a");
  rect(L, 19, 8, 1, 20, "a");
  // cuello
  elipse(L, 20, 4, 5, 2, "a");
  rect(L, 5, 31, 30, 3, "a");
  return aSprite(L, PAL);
};

const construirBrazoCliente = (inclinacion: number, abierta: boolean): Sprite => {
  const L = lamina(16, 30);
  for (let j = 0; j < 21; j++) {
    const dx = Math.round((inclinacion * j) / 20);
    rect(L, 5 + dx, j, 6, 1, j < 11 ? "A" : "a");
  }
  const dxFin = Math.round(inclinacion);
  const mx = 8 + dxFin;
  elipse(L, mx, 24, 4, 4, "S");
  if (abierta) {
    punto(L, mx - 3, 27, "s");
    punto(L, mx - 1, 28, "s");
    punto(L, mx + 1, 28, "s");
    punto(L, mx + 3, 27, "s");
  } else {
    rect(L, mx - 3, 25, 7, 2, "s");
  }
  return aSprite(L, PAL);
};

// ------------------------------------------------------------------ catálogo precalculado

/**
 * Todo se construye UNA vez al cargar el módulo. Son ~40 sprites; construirlos en cada
 * fotograma multiplicaría por 687 un trabajo que no cambia.
 */
const bocas = [0, 2, 3, 4];
const inclinaciones = [-5, -3, 0, 3, 5, 8];

export const SOCIO_CABEZA = bocas.map((b) => [-1, 0, 1].map((c) => construirCabeza(b, c)));
export const SOCIO_TORSO = construirTorso();
export const SOCIO_BRAZO = inclinaciones.map((i) => [false, true].map((a) => construirBrazo(i, a)));
export const SOCIO_PIERNAS = [0, 1, 2, 3].map((p) => construirPiernas(p, "K", "P"));

export const CLIENTE_CABEZA = bocas.map((b) => [true, false].map((o) => [-1, 0, 1].map((c) => construirCabezaCliente(b, o, c))));
export const CLIENTE_TORSO = construirTorsoCliente();
export const CLIENTE_BRAZO = inclinaciones.map((i) => [false, true].map((a) => construirBrazoCliente(i, a)));
export const CLIENTE_PIERNAS = [0, 1, 2, 3].map((p) => construirPiernas(p, "J", "P"));

export const INCLINACIONES = inclinaciones;
export const PALETA_FIGURA = PAL;

/** Altura total de una figura armada, en píxeles de sprite. Es la unidad del mundo. */
export const ALTO_FIGURA = 104;

export type { Rejilla };
export { pintar };

// ------------------------------------------------------------------ ensamblaje y actuación


/**
 * Dónde se engancha cada parte, medido en píxeles de sprite desde los PIES (0) hacia arriba.
 * Es la única tabla que define la anatomía: moverla cambia las proporciones de los dos
 * personajes a la vez, y por eso la serie no se desalinea sola.
 */
const ANCLA = { piernas: 0, torso: 34, brazo: 36, cabeza: 62 } as const;

/** Alto real de la figura armada, en píxeles de sprite (= 55 unidades de mundo a U=2). */
export const ALTO_ARMADO = 110;

export type PoseFig = "quieto" | "camina" | "carga" | "niega" | "senala" | "encoge";

export type EstadoFigura = {
  frame: number;
  habla?: boolean;
  pose?: PoseFig;
  /** Dos actores con el mismo desfase respiran igual y se ven autómatas (§15.1). */
  desfase?: number;
};

const onda = (f: number, periodo: number, desfase: number): number =>
  Math.sin(((f + desfase) * Math.PI * 2) / periodo);

const indiceCercano = (valor: number): number => {
  let mejor = 0;
  INCLINACIONES.forEach((v, i) => {
    if (Math.abs(v - valor) < Math.abs(INCLINACIONES[mejor] - valor)) mejor = i;
  });
  return mejor;
};

const recolorear = (sp: Sprite, recolor?: Record<string, string>): Sprite =>
  recolor ? { lineas: sp.lineas, paleta: { ...sp.paleta, ...recolor } } : sp;

/**
 * Arma y estampa una figura completa. `px`/`py` son los PIES en el lienzo.
 *
 * Toda la actuación vive aquí, y cada eje va a su propio periodo: cabeza, torso, brazos y
 * respiración nunca coinciden, que es la diferencia entre una persona y un muñeco de cuerda.
 */
export const dibujarFigura = (
  g: Rejilla,
  quien: "socio" | "cliente",
  px: number,
  py: number,
  escala: number,
  espejo: boolean,
  recolor: Record<string, string> | undefined,
  est: EstadoFigura,
): void => {
  const { frame, habla = false, pose = "quieto", desfase = 0 } = est;
  const esSocio = quien === "socio";
  const anda = pose === "camina";

  // --- boca: ~4 aperturas por segundo, con tamaños distintos para que no sea un metrónomo
  const ciclo = frame % 10;
  const boca = habla ? (ciclo < 3 ? 2 : ciclo < 5 ? 3 : ciclo < 7 ? 1 : 0) : 0;
  // --- cejas: suben al hablar fuerte, bajan al negar
  const cejas = pose === "niega" ? -1 : habla && frame % 94 < 26 ? 1 : 0;
  // --- parpadeo: 2 fotogramas cada 3,2 s
  const ojos = (frame + desfase * 7) % 96 >= 2;

  // --- micro-actuación: tres periodos primos entre sí
  const dxCabeza = Math.round(onda(frame, habla ? 44 : 101, desfase * 11) * 1.6);
  const dyCabeza = Math.round(onda(frame, 67, desfase * 5) * 0.8);
  const dxTorso = Math.round(onda(frame, 139, desfase * 3) * 0.9);
  const respira = onda(frame, 71, desfase * 13) > 0.5 ? 1 : 0;

  // --- brazos: el de atrás cuelga, el de delante gesticula cuando habla
  let incFrente = 0;
  let incAtras = 0;
  let manoAbierta = false;
  if (pose === "carga") {
    incFrente = 8;
    incAtras = 8;
    manoAbierta = true;
  } else if (pose === "senala") {
    incFrente = 8;
    manoAbierta = true;
  } else if (pose === "encoge") {
    incFrente = 5;
    incAtras = -5;
    manoAbierta = true;
  } else if (anda) {
    incFrente = Math.round(onda(frame, 16, 0) * 4);
    incAtras = -incFrente;
  } else if (habla) {
    // gesticula a tramos: habla con las manos un rato y las baja otro
    const g2 = frame % 78;
    incFrente = g2 < 30 ? Math.round(onda(frame, 26, 0) * 3) - 3 : 0;
    manoAbierta = g2 < 30;
  }

  const paso = anda ? [0, 1, 2, 1][Math.floor(frame / 4) % 4] : 0;

  const cabezas = esSocio ? SOCIO_CABEZA : null;
  const parte = (sp: Sprite, dx: number, base: number): void =>
    estampar(g, recolorear(sp, recolor), px + dx * escala, py - base * escala, escala, espejo);

  const brazoDe = (inc: number, abierta: boolean): Sprite => {
    const banco = esSocio ? SOCIO_BRAZO : CLIENTE_BRAZO;
    return banco[indiceCercano(inc)][abierta ? 1 : 0];
  };

  const sentido = espejo ? -1 : 1;
  const hombro = esSocio ? 14 : 12;

  // orden de pintado: brazo de atrás, piernas, torso, cabeza, brazo de delante
  parte(brazoDe(incAtras, false), -hombro * sentido + dxTorso, ANCLA.brazo + respira);
  parte((esSocio ? SOCIO_PIERNAS : CLIENTE_PIERNAS)[paso], 0, ANCLA.piernas);
  parte(esSocio ? SOCIO_TORSO : CLIENTE_TORSO, dxTorso, ANCLA.torso + respira);
  if (cabezas) {
    parte(cabezas[boca][cejas + 1], dxCabeza + dxTorso, ANCLA.cabeza + respira + dyCabeza);
  } else {
    parte(CLIENTE_CABEZA[boca][ojos ? 0 : 1][cejas + 1], dxCabeza + dxTorso, ANCLA.cabeza - 6 + respira + dyCabeza);
  }
  parte(brazoDe(incFrente, manoAbierta), hombro * sentido + dxTorso, ANCLA.brazo + respira);
};
