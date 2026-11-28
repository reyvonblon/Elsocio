/**
 * Decorados en vista lateral. Un decorado es DATO: bandas de fondo, color de suelo y una lista
 * de elementos con su capa. Igual que los escenarios isométricos, pero sin la trampa del orden
 * de pintado — aquí la capa lo decide todo y no hay comparación que pueda fallar.
 *
 * ESCALA (fijada el 2026-11-28, no se cambia por capítulo):
 *  - El Socio mide 44 de alto. Todo lo demás está a esa medida.
 *  - El cuarto mide 164 de alto hasta el techo (es una bodega, no una sala).
 *    Esa proporción es la que hace que el plano general se lea como un lugar y no como una
 *    maqueta, y el primer plano (escala 6) deja al personaje en 55% del cuadro, que es lo que
 *    pide §15 regla 2.
 *  - La acción vive entre x=0 y x=210. Con el plano general se ven 90 unidades: todo lo que
 *    importa en una frase tiene que caber en esa ventana, o la cámara se queda mirando pared.
 *
 * Regla que ninguno puede romper (§6 regla 4 y el checklist de `director-de-video.md`): un cuarto
 * con tres objetos no es una escena, y al menos CINCO elementos tienen que estar animados —
 * perdíamos contra la referencia 10 a 1 no por el dibujo, sino porque nada se movía.
 */

import type { Sprite } from "./lienzo";
import type { Decorado, Elem } from "./lateral";

// ------------------------------------------------------------------ sprites de vista lateral

const PAL_TELA: Record<string, string> = {
  R: "#9c1c2e",
  r: "#68101d",
  M: "#948f86",
};

/** Prenda colgada de una percha, 11 x 16. El color se cambia por recolor de la `R`. */
export const COLGADA: Sprite = {
  paleta: PAL_TELA,
  lineas: [
    ".....M.....",
    "....MMM....",
    "...RRRRR...",
    "..RRRRRRR..",
    ".RRRRRRRRR.",
    "RRRRRRRRRRR",
    "RRRRRRRRRRR",
    ".RRRRRRRRR.",
    ".RRRRRRRRR.",
    ".RRRRRRRRR.",
    ".RRRRRRRRR.",
    ".rRRRRRRRr.",
    ".rRRRRRRRr.",
    ".rrRRRRRrr.",
    "..rRRRRRr..",
    "..rrrrrrr..",
  ],
};

/** Maniquí de sastre de lado, 13 x 30. */
export const MANIQUI_LAT: Sprite = {
  paleta: { C: "#d8ccb2", c: "#b3a68c", K: "#3a3a44" },
  lineas: [
    "....CCCC.....",
    "...CCCCCC....",
    "..CCCCCCCC...",
    ".CCCCCCCCCC..",
    "CCCCCCCCCCCC.",
    "CCCCCCCCCCCC.",
    "CCCCCCCCCCCC.",
    "CCCCCCCCCCCC.",
    "cCCCCCCCCCCc.",
    "cCCCCCCCCCCc.",
    ".cCCCCCCCCc..",
    ".cCCCCCCCCc..",
    "..cCCCCCCc...",
    "..cCCCCCCc...",
    "...cCCCCc....",
    "...cCCCCc....",
    "....cCCc.....",
    "....cCCc.....",
    ".....KK......",
    ".....KK......",
    ".....KK......",
    ".....KK......",
    ".....KK......",
    ".....KK......",
    ".....KK......",
    "....KKKK.....",
    "...KKKKKK....",
    "..KKKKKKKK...",
    ".KKKKKKKKKK..",
    ".KKKKKKKKKK..",
  ],
};

/** Planta de interior, 14 x 20. Lo único vivo que no es persona. */
export const PLANTA: Sprite = {
  paleta: { V: "#6f8160", v: "#4c5a41", T: "#9a7749", t: "#6b5030" },
  lineas: [
    "...v....v.....",
    "..vVv..vVv....",
    ".vVVVvvVVVv...",
    "vVVVVVVVVVVv..",
    ".vVVVVVVVVVv..",
    "..vVVVVVVVv...",
    "...vVVVVVv....",
    "....vVVVv.....",
    "...vVVVVVv....",
    "..vVVVVVVVv...",
    "...vVVVVVv....",
    "....vVVVv.....",
    ".....vVv......",
    ".....TTT......",
    "....TTTTT.....",
    "....TTTTT.....",
    "....TTTTT.....",
    "....tTTTt.....",
    "....tTTTt.....",
    "....ttttt.....",
  ],
};

/** Aspas del ventilador de techo, en 4 fases. De lado, girar = cambiar de ancho. */
const aspa = (ancho: number): Sprite => {
  const w = 29;
  const medio = Math.floor(w / 2);
  const fila = (n: number): string => {
    const a = Math.max(0, Math.min(medio, n));
    return ".".repeat(medio - a) + "K".repeat(a * 2 + 1) + ".".repeat(medio - a);
  };
  return {
    paleta: { K: "#33333d", M: "#5f5b54" },
    lineas: ["..........MMMMMMMMM..........", fila(ancho), fila(Math.max(0, ancho - 2))],
  };
};
const ASPAS = [aspa(14), aspa(9), aspa(3), aspa(9)];
export const ventilador = (frame: number): Sprite => ASPAS[Math.floor(frame / 2) % 4];

/** Vapor de la plancha. */
const VAPOR: Sprite = {
  paleta: { W: "#cfc8b8", w: "#a49d8f" },
  lineas: ["..ww..", ".wWWw.", "wWWWWw", ".wWWw.", "..ww.."],
};

const osc = (frame: number, periodo: number, amp: number, desfase = 0): number =>
  Math.sin((frame + desfase) * ((Math.PI * 2) / periodo)) * amp;

// ------------------------------------------------------------------ taller de confección

/**
 * Alto del cuarto, del suelo al techo. 164 y no 120 por una razón de ENCUADRE, no de realismo:
 * con 120, el plano general (escala 2) dejaba un tercio del cuadro en negro sobre el techo.
 * Un taller de verdad es una bodega con techo alto, así que subirlo arregla la composición y
 * además gana verdad.
 */
const ALTO = 164;

/**
 * TALLER. Nicho: fichas técnicas de ropa.
 *
 * Reparto del espacio (y por qué): la mesa de corte está en el centro porque es donde pasa el
 * capítulo; la puerta queda a la derecha despejada para que el cliente pueda ENTRAR sin
 * aparecer encima de un mueble; y la máquina de coser y la plancha quedan a los lados, donde
 * siguen sonando y moviéndose aunque la cámara no las esté mirando.
 */
export const TALLER_LAT: Decorado = {
  nombre: "taller de confección",
  // techo oscuro cálido arriba, luz de trabajo abajo: el cuadro entero nunca es beige (§15 regla 4)
  cielo: ["#17121a", "#1b151c", "#201920", "#261e25"],
  suelo: "#6f5a45",
  sueloVeta: "#52412e",
  ancho: 215,
  elementos: [
    // ================= lejos: pared, ventanas y techo
    { capa: "lejos", t: "plano", x: -120, y: 0, w: 620, h: ALTO, color: "#473b44" },
    // halo de las dos ventanas: la pared no es de un solo color, la luz llega y se apaga
    { capa: "lejos", t: "plano", x: 2, y: 14, w: 100, h: 108, color: "#53454e" },
    { capa: "lejos", t: "plano", x: 12, y: 26, w: 80, h: 86, color: "#5c4c55" },
    { capa: "lejos", t: "plano", x: 134, y: 18, w: 74, h: 96, color: "#4f424a" },
    // zócalo y friso: dos líneas que le dan altura a la pared
    { capa: "lejos", t: "plano", x: -120, y: 0, w: 620, h: 8, color: "#2e262d" },
    { capa: "lejos", t: "plano", x: -120, y: 112, w: 620, h: 3, color: "#4c404a" },
    // ventana grande de taller: el hueco claro al que va el ojo
    { capa: "lejos", t: "plano", x: 22, y: 38, w: 60, h: 66, color: "#564c52" },
    { capa: "lejos", t: "plano", x: 26, y: 42, w: 52, h: 58, color: "#93a9b6" },
    { capa: "lejos", t: "plano", x: 51, y: 42, w: 2, h: 58, color: "#564c52" },
    { capa: "lejos", t: "plano", x: 26, y: 62, w: 52, h: 2, color: "#564c52" },
    { capa: "lejos", t: "plano", x: 26, y: 82, w: 52, h: 2, color: "#564c52" },
    { capa: "lejos", t: "plano", x: 148, y: 40, w: 46, h: 58, color: "#564c52" },
    { capa: "lejos", t: "plano", x: 152, y: 44, w: 38, h: 50, color: "#869cab" },
    { capa: "lejos", t: "plano", x: 152, y: 66, w: 38, h: 2, color: "#564c52" },
    // techo con vigas: cierra el cuadro por arriba, para que no quede una franja negra
    { capa: "lejos", t: "bloque", x: -120, y: ALTO - 10, w: 620, h: 10, mat: "maderaOscura" },
    { capa: "lejos", t: "bloque", x: 10, y: 128, w: 6, h: 28, mat: "maderaOscura" },
    { capa: "lejos", t: "bloque", x: 96, y: 128, w: 6, h: 28, mat: "maderaOscura" },
    { capa: "lejos", t: "bloque", x: 182, y: 128, w: 6, h: 28, mat: "maderaOscura" },
    // tirantes en diagonal, insinuados con bloques: techo de bodega
    { capa: "lejos", t: "bloque", x: -120, y: 126, w: 620, h: 4, mat: "maderaOscura" },

    // ================= fondo: estantería del lote, tablero de herramienta, reloj, puerta
    { capa: "fondo", t: "bloque", x: -4, y: 20, w: 44, h: 4, mat: "maderaOscura" },
    { capa: "fondo", t: "bloque", x: -4, y: 40, w: 44, h: 4, mat: "maderaOscura" },
    { capa: "fondo", t: "bloque", x: -4, y: 60, w: 44, h: 4, mat: "maderaOscura" },
    { capa: "fondo", t: "bloque", x: 36, y: 0, w: 4, h: 64, mat: "maderaOscura" },
    { capa: "fondo", t: "bloque", x: 2, y: 24, w: 9, h: 16, mat: "vino" },
    { capa: "fondo", t: "bloque", x: 13, y: 24, w: 9, h: 16, mat: "tela" },
    { capa: "fondo", t: "bloque", x: 24, y: 24, w: 9, h: 16, mat: "blanco" },
    { capa: "fondo", t: "bloque", x: 2, y: 44, w: 13, h: 16, mat: "carton" },
    { capa: "fondo", t: "bloque", x: 17, y: 44, w: 13, h: 16, mat: "vino" },
    { capa: "fondo", t: "bloque", x: 4, y: 64, w: 14, h: 10, mat: "carton" },
    { capa: "fondo", t: "bloque", x: 20, y: 64, w: 14, h: 10, mat: "carton" },
    // tablero de herramienta sobre la pared
    { capa: "fondo", t: "plano", x: 100, y: 44, w: 44, h: 30, color: "#443a41" },
    { capa: "fondo", t: "bloque", x: 105, y: 52, w: 3, h: 18, mat: "metal" },
    { capa: "fondo", t: "bloque", x: 112, y: 56, w: 3, h: 14, mat: "metal" },
    { capa: "fondo", t: "bloque", x: 119, y: 50, w: 4, h: 20, mat: "vino" },
    { capa: "fondo", t: "bloque", x: 127, y: 54, w: 3, h: 16, mat: "blanco" },
    { capa: "fondo", t: "bloque", x: 134, y: 52, w: 4, h: 18, mat: "tela" },
    // reloj
    { capa: "fondo", t: "plano", x: 88, y: 60, w: 11, h: 11, color: "#ded8cb" },
    { capa: "fondo", t: "plano", x: 92, y: 64, w: 2, h: 5, color: "#23232c" },
    // puerta del fondo, a la derecha: por ahí entra el cliente
    { capa: "fondo", t: "plano", x: 196, y: 0, w: 30, h: 58, color: "#2c2429" },
    { capa: "fondo", t: "bloque", x: 194, y: 0, w: 3, h: 60, mat: "maderaOscura" },
    { capa: "fondo", t: "bloque", x: 225, y: 0, w: 3, h: 60, mat: "maderaOscura" },
    { capa: "fondo", t: "bloque", x: 194, y: 58, w: 34, h: 3, mat: "maderaOscura" },

    // ================= medio: ventilador, perchero, cajas, maniquí
    { capa: "medio", t: "bloque", x: 108, y: 112, w: 4, h: 18, mat: "metal" },
    { capa: "medio", t: "sprite", sp: ventilador, x: 110, y: 112 },
    // lámpara de trabajo que se balancea sobre la mesa
    { capa: "medio", t: "bloque", x: 72, y: 92, w: 2, h: 36, mat: "metal", mueve: (f) => [osc(f, 150, 1.4), 0] },
    { capa: "medio", t: "plano", x: 66, y: 86, w: 15, h: 6, color: "#3a3a44", mueve: (f) => [osc(f, 150, 1.4), 0] },
    { capa: "medio", t: "plano", x: 69, y: 83, w: 9, h: 3, color: "#f2e2a8", mueve: (f) => [osc(f, 150, 1.4), 0] },
    // perchero con tres prendas que se mecen, cada una a su ritmo
    { capa: "medio", t: "bloque", x: 148, y: 0, w: 3, h: 50, mat: "metal" },
    { capa: "medio", t: "bloque", x: 186, y: 0, w: 3, h: 50, mat: "metal" },
    { capa: "medio", t: "bloque", x: 148, y: 48, w: 41, h: 3, mat: "metal" },
    { capa: "medio", t: "sprite", sp: COLGADA, x: 156, y: 31, mueve: (f) => [osc(f, 96, 0.9), 0] },
    {
      capa: "medio",
      t: "sprite",
      sp: { ...COLGADA, paleta: { ...COLGADA.paleta, R: "#3f5163", r: "#2d3b49" } },
      x: 168,
      y: 31,
      mueve: (f) => [osc(f, 112, 0.9, 30), 0],
    },
    {
      capa: "medio",
      t: "sprite",
      sp: { ...COLGADA, paleta: { ...COLGADA.paleta, R: "#7d8f6a", r: "#55634a" } },
      x: 180,
      y: 31,
      mueve: (f) => [osc(f, 88, 0.9, 55), 0],
    },
    // el lote devuelto: cajas apiladas
    { capa: "medio", t: "bloque", x: 119, y: 0, w: 22, h: 15, mat: "carton" },
    { capa: "medio", t: "bloque", x: 121, y: 15, w: 19, h: 14, mat: "carton" },
    { capa: "medio", t: "bloque", x: 123, y: 29, w: 16, h: 13, mat: "carton" },
    { capa: "medio", t: "bloque", x: 142, y: 0, w: 18, h: 13, mat: "carton" },
    { capa: "medio", t: "bloque", x: 143, y: 13, w: 16, h: 12, mat: "carton" },
    { capa: "medio", t: "sprite", sp: MANIQUI_LAT, x: 196, y: 0 },

    // ================= acción: mesa de corte, máquina de coser, plancha
    // mesa de corte: 56 a 104, el centro del capítulo
    { capa: "accion", t: "bloque", x: 56, y: 17, w: 50, h: 4, mat: "madera" },
    { capa: "accion", t: "bloque", x: 59, y: 0, w: 4, h: 17, mat: "maderaOscura" },
    { capa: "accion", t: "bloque", x: 99, y: 0, w: 4, h: 17, mat: "maderaOscura" },
    { capa: "accion", t: "bloque", x: 62, y: 5, w: 38, h: 3, mat: "maderaOscura" },
    { capa: "accion", t: "bloque", x: 60, y: 21, w: 12, h: 2, mat: "vino" },
    { capa: "accion", t: "bloque", x: 74, y: 21, w: 9, h: 1, mat: "metal" },

    // máquina de coser: la aguja no para
    { capa: "accion", t: "bloque", x: 118, y: 15, w: 30, h: 4, mat: "madera" },
    { capa: "accion", t: "bloque", x: 120, y: 0, w: 4, h: 15, mat: "maderaOscura" },
    { capa: "accion", t: "bloque", x: 142, y: 0, w: 4, h: 15, mat: "maderaOscura" },
    { capa: "accion", t: "bloque", x: 123, y: 19, w: 20, h: 6, mat: "tinta" },
    { capa: "accion", t: "bloque", x: 123, y: 25, w: 5, h: 9, mat: "tinta" },
    { capa: "accion", t: "bloque", x: 123, y: 32, w: 17, h: 4, mat: "tinta" },
    { capa: "accion", t: "bloque", x: 137, y: 27, w: 2, h: 5, mat: "metal", mueve: (f) => [0, -Math.abs(osc(f, 8, 3))] },
    { capa: "accion", t: "bloque", x: 128, y: 27, w: 7, h: 6, mat: "vino" },

    // tabla de planchar con vapor, al extremo izquierdo
    { capa: "accion", t: "bloque", x: 6, y: 15, w: 28, h: 3, mat: "blanco" },
    { capa: "accion", t: "bloque", x: 11, y: 0, w: 3, h: 15, mat: "metal" },
    { capa: "accion", t: "bloque", x: 26, y: 0, w: 3, h: 15, mat: "metal" },
    { capa: "accion", t: "bloque", x: 13, y: 18, w: 10, h: 4, mat: "tinta" },
    { capa: "accion", t: "sprite", sp: VAPOR, x: 18, y: 30, mueve: (f) => [osc(f, 70, 2), (f % 70) * 0.17], vive: (f) => f % 70 < 44 },
    { capa: "accion", t: "sprite", sp: VAPOR, x: 22, y: 27, mueve: (f) => [osc(f, 70, 2, 35), ((f + 35) % 70) * 0.15], vive: (f) => (f + 35) % 70 < 40 },

    // motas de polvo: cuatro píxeles que nunca paran (lo más barato que existe)
    { capa: "accion", t: "plano", x: 48, y: 46, w: 1, h: 1, color: "#d8ccb2", mueve: (f) => [osc(f, 190, 9), osc(f, 150, 5)] },
    { capa: "accion", t: "plano", x: 92, y: 58, w: 1, h: 1, color: "#d8ccb2", mueve: (f) => [osc(f, 220, 11, 40), osc(f, 170, 6, 20)] },
    { capa: "accion", t: "plano", x: 142, y: 50, w: 1, h: 1, color: "#c3bcad", mueve: (f) => [osc(f, 240, 8, 90), osc(f, 190, 7, 60)] },
    { capa: "accion", t: "plano", x: 24, y: 54, w: 1, h: 1, color: "#c3bcad", mueve: (f) => [osc(f, 205, 10, 130), osc(f, 160, 5, 100)] },

    // ================= frente: lo que cruza por delante de la cámara (§15 regla 3)
    { capa: "frente", t: "bloque", x: -16, y: 0, w: 26, h: 24, mat: "carton" },
    { capa: "frente", t: "bloque", x: -12, y: 24, w: 19, h: 15, mat: "carton" },
    { capa: "frente", t: "bloque", x: 104, y: 0, w: 10, h: 32, mat: "vino" },
    { capa: "frente", t: "bloque", x: 116, y: 0, w: 10, h: 27, mat: "tela" },
    { capa: "frente", t: "sprite", sp: PLANTA, x: 176, y: 0, escala: 2 },
  ],
};

/** Índice de decorados de la serie. */
export const DECORADOS: Record<string, Decorado> = {
  taller: TALLER_LAT,
};

export type { Elem };
