/**
 * Motor de PIXEL ART en VISTA LATERAL por capas (el escenario de teatro).
 *
 * Por qué reemplaza al isométrico (decisión de Raymond, 2026-11-28):
 *
 *  1. **El bug no existe aquí.** En isométrico hay que decidir en cada fotograma quién tapa a
 *     quién, y el pintor ordenaba por la esquina TRASERA del objeto (`i + j`): con muebles de
 *     tamaños distintos eso está mal por construcción, y por eso los personajes caminaban por
 *     encima de las mesas. De lado no hay nada que decidir: el orden de las capas es fijo y lo
 *     escribe el decorado. Un personaje en la capa `accion` SIEMPRE está delante del `fondo` y
 *     SIEMPRE detrás del `frente`.
 *  2. **El sujeto puede ser grande** (§15 regla 2 de la guía). En isométrico, acercarse mostraba
 *     que el cuarto era una maqueta; de lado, acercarse es acercarse y ya.
 *  3. **Profundidad real** (§15 regla 3): cuatro capas que se desplazan a velocidades distintas.
 *     Eso además deja la pantalla llena de micro-movimiento aunque nadie camine, que es la
 *     medida en la que estábamos 10 veces por debajo de la referencia.
 *
 * Coordenadas del mundo: `x` crece a la derecha, `y` es ALTURA SOBRE EL SUELO (y=0 es el piso,
 * y crece hacia arriba). Así se coloca un objeto diciendo "a 40 píxeles del suelo", que es como
 * se piensa un decorado, en vez de calcular contra el borde del lienzo.
 */

import { caja, estampar, pintar, rejilla, type Rejilla, type Sprite } from "./lienzo";
import { dibujarFigura, type EstadoFigura } from "./figura";

/**
 * Unidad del mundo: cuántos píxeles de lienzo mide una unidad de decorado a escala 1.
 *
 * Vale 2 porque las personas pasaron a dibujarse a 110 px de alto (antes 44): para que el
 * decorado conserve la proporción con ellas hay que agrandarlo igual. Siendo entero, los
 * bloques caen en píxeles exactos y los sprites del decorado se amplían sin deformarse — con
 * 2,5 habría bordes de medio píxel, que en pixel art se ven como suciedad.
 */
export const U = 2;

// ------------------------------------------------------------------ capas

/**
 * El orden de este arreglo ES el orden de pintado, y el número es el paralaje: cuánto se
 * desplaza la capa respecto de la cámara. `accion` vale 1 (velocidad real); el cielo no se
 * mueve, el fondo se arrastra, el primer plano se adelanta.
 */
export const CAPAS = ["cielo", "lejos", "fondo", "medio", "accion", "frente"] as const;
export type Capa = (typeof CAPAS)[number];

/**
 * Medido el 2026-11-28: con los valores de scroller (fondo 0.45) el cuarto se DESARMA — la
 * estantería se va al borde mientras la mesa sigue en el centro, y deja de leerse como un
 * mismo lugar. En un interior la pared está a dos metros, no a un kilómetro: el paralaje tiene
 * que ser sutil. Se nota como profundidad, no como que el decorado se mueve solo.
 */
export const PARALAJE: Record<Capa, number> = {
  cielo: 0,
  lejos: 0.88,
  fondo: 0.93,
  medio: 0.97,
  accion: 1,
  frente: 1.14,
};

export type CamaraLat = {
  /** Punto del mundo (en la capa `accion`) que queda en el centro horizontal del cuadro. */
  x: number;
  /** Fila del lienzo donde cae la línea del suelo. */
  yPiso: number;
  /** Multiplicador ENTERO. Entero a propósito: un zoom fraccionario deforma los píxeles. */
  escala: number;
};

/** Mundo -> lienzo. `w` es el ancho del lienzo. */
export const aPant = (c: CamaraLat, capa: Capa, x: number, y: number, w: number): [number, number] => [
  Math.round(w / 2 + (x - c.x) * PARALAJE[capa] * c.escala * U),
  Math.round(c.yPiso - y * c.escala * U),
];

// ------------------------------------------------------------------ tonos

/** Un material de lado son tres tonos: cara, el filo de arriba que recibe luz, y la base. */
export type Tono = { cara: string; luz: string; sombra: string };

export const TONOS: Record<string, Tono> = {
  madera: { cara: "#a5713f", luz: "#c9935f", sombra: "#6b4526" },
  maderaOscura: { cara: "#6f4a2f", luz: "#8d6240", sombra: "#452c1b" },
  metal: { cara: "#948f86", luz: "#bdb8af", sombra: "#5f5b54" },
  blanco: { cara: "#ded8cb", luz: "#f4efe4", sombra: "#a9a397" },
  vino: { cara: "#9c1c2e", luz: "#c1283d", sombra: "#5e0f1a" },
  tinta: { cara: "#23232c", luz: "#383843", sombra: "#101014" },
  carton: { cara: "#b08a55", luz: "#d2a86f", sombra: "#7a5c36" },
  piedra: { cara: "#aaa59a", luz: "#cfcabd", sombra: "#75716a" },
  tela: { cara: "#7d8f6a", luz: "#9bad84", sombra: "#55634a" },
  pared: { cara: "#4a3f46", luz: "#5d5055", sombra: "#352d33" },
};

// ------------------------------------------------------------------ elementos del decorado

type Base = {
  capa: Capa;
  /** Desplazamiento animado, en píxeles de mundo. Es lo que mantiene el fondo vivo. */
  mueve?: (frame: number) => [number, number];
  /** Parpadeo / humo / chispa: si devuelve false, el elemento no se pinta ese fotograma. */
  vive?: (frame: number) => boolean;
};

export type Elem = Base &
  (
    | { t: "bloque"; x: number; y: number; w: number; h: number; mat: keyof typeof TONOS }
    | { t: "plano"; x: number; y: number; w: number; h: number; color: string }
    | { t: "sprite"; sp: Sprite | ((frame: number) => Sprite); x: number; y: number; escala?: number; espejo?: boolean }
  );

export type Decorado = {
  nombre: string;
  /** Bandas horizontales del fondo, de arriba a abajo (lo que se ve detrás de todo). */
  cielo: string[];
  /** Color del suelo y de su veta. */
  suelo: string;
  sueloVeta: string;
  /** Ancho del mundo jugable, en píxeles de mundo. La cámara se mueve dentro de esto. */
  ancho: number;
  elementos: Elem[];
};

// ------------------------------------------------------------------ pintado

/** Bloque sólido con filo de luz arriba y sombra abajo: volumen sin dibujar nada. */
export const bloque = (g: Rejilla, x: number, y: number, w: number, h: number, t: Tono, k: number): void => {
  if (w <= 0 || h <= 0) return;
  caja(g, x, y, w, h, t.cara);
  caja(g, x, y, w, Math.max(1, k), t.luz);
  caja(g, x, y + h - Math.max(1, k), w, Math.max(1, k), t.sombra);
};

/** Oscurece un color (para la capa de primer plano, que va a contraluz). */
export const sombrear = (hex: string, cant: number): string => {
  const h = hex.replace("#", "");
  const f = (i: number) =>
    Math.max(0, Math.round(parseInt(h.slice(i, i + 2), 16) * (1 - cant)))
      .toString(16)
      .padStart(2, "0");
  return `#${f(0)}${f(2)}${f(4)}`;
};

/** Mancha ovalada de sombra al pie de un sprite: sin esto el personaje flota. */
const sombraPie = (g: Rejilla, x: number, y: number, ancho: number, color: string): void => {
  const rx = Math.max(2, Math.round(ancho * 0.46));
  const ry = Math.max(1, Math.round(rx * 0.22));
  for (let dy = -ry; dy <= ry; dy++) {
    const span = Math.round(rx * Math.sqrt(Math.max(0, 1 - (dy / ry) ** 2)));
    for (let dx = -span; dx <= span; dx++) pintar(g, x + dx, y + dy, color);
  }
};

export type Actuante = {
  capa: Capa;
  /** Posición en el mundo: x horizontal, y altura del punto de los PIES. */
  x: number;
  y: number;
  escala: number;
  espejo?: boolean;
  /** Utilería: un sprite suelto. */
  sprite?: Sprite;
  /** Persona: se arma por partes y actúa (ver `figura.tsx`). */
  figura?: { quien: "socio" | "cliente"; est: EstadoFigura; recolor?: Record<string, string> };
};

/**
 * Dibuja el decorado completo. Los actores entran por `actuantes` y se insertan en su capa,
 * detrás de lo que esa capa tenga escrito después — o sea, el decorado decide qué queda
 * delante del personaje poniéndolo en `frente`. Nunca hay una comparación que pueda fallar.
 */
export const dibujarLateral = (
  g: Rejilla,
  c: CamaraLat,
  d: Decorado,
  frame: number,
  actuantes: Actuante[],
): void => {
  const W = g[0].length;
  const H = g.length;
  const k = Math.max(1, Math.round((c.escala * U) / 2));

  // --- cielo: bandas fijas que ocupan todo el cuadro
  const banda = Math.ceil(H / d.cielo.length);
  d.cielo.forEach((col, i) => caja(g, 0, i * banda, W, banda, col));

  // --- suelo: desde la línea de piso hasta abajo, con veta que se arrastra con la cámara
  caja(g, 0, c.yPiso, W, H - c.yPiso, d.suelo);
  caja(g, 0, c.yPiso, W, Math.max(1, k), sombrear(d.suelo, 0.3));
  const paso = 14 * c.escala * U;
  const desfase = Math.round(((W / 2 - c.x * c.escala * U) % paso) + paso) % paso;
  for (let x = desfase - paso; x < W; x += paso) caja(g, x, c.yPiso + 2 * k, Math.max(1, k), H - c.yPiso, d.sueloVeta);

  const pintarElem = (e: Elem): void => {
    if (e.vive && !e.vive(frame)) return;
    const [mx, my] = e.mueve ? e.mueve(frame) : [0, 0];
    const alFrente = e.capa === "frente";
    if (e.t === "sprite") {
      const [px, py] = aPant(c, e.capa, e.x + mx, e.y + my, W);
      const sp = typeof e.sp === "function" ? e.sp(frame) : e.sp;
      const esc = (e.escala ?? 1) * c.escala * U;
      const ancho = Math.max(...sp.lineas.map((l) => l.length)) * esc;
      if (e.capa === "accion" || e.capa === "medio") sombraPie(g, px, py, ancho, sombrear(d.suelo, 0.34));
      estampar(g, sp, px, py, esc, e.espejo);
      return;
    }
    const [px, py] = aPant(c, e.capa, e.x + mx, e.y + my + e.h, W);
    const w = Math.round(e.w * c.escala * U);
    const h = Math.round(e.h * c.escala * U);
    if (e.t === "plano") {
      caja(g, px, py, w, h, alFrente ? sombrear(e.color, 0.45) : e.color);
    } else {
      const t = TONOS[e.mat];
      bloque(g, px, py, w, h, alFrente ? { cara: sombrear(t.cara, 0.45), luz: sombrear(t.luz, 0.45), sombra: sombrear(t.sombra, 0.45) } : t, k);
    }
  };

  // --- capa por capa, en orden fijo. Los actuantes se pintan al final de SU capa.
  for (const capa of CAPAS) {
    for (const e of d.elementos) if (e.capa === capa) pintarElem(e);
    for (const a of actuantes) {
      if (a.capa !== capa) continue;
      const [px, py] = aPant(c, capa, a.x, a.y, W);
      const esc = a.escala * c.escala * U;
      if (a.figura) {
        sombraPie(g, px, py, 30 * esc, sombrear(d.suelo, 0.34));
        dibujarFigura(g, a.figura.quien, px, py, esc, !!a.espejo, a.figura.recolor, a.figura.est);
      } else if (a.sprite) {
        const ancho = Math.max(...a.sprite.lineas.map((l) => l.length)) * esc;
        sombraPie(g, px, py, ancho, sombrear(d.suelo, 0.34));
        estampar(g, a.sprite, px, py, esc, a.espejo);
      }
    }
  }
};

/** Lienzo nuevo del tamaño pedido. */
export const lienzo = (w: number, h: number): Rejilla => rejilla(w, h);
