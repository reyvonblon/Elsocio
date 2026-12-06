/**
 * ACTUACIÓN de los personajes.
 *
 * El diagnóstico de Raymond el 2026-11-28, y tiene razón: los cinco formatos anteriores no
 * fallaron por el motor, fallaron porque al lado de la referencia nuestros personajes están
 * PARADOS. La referencia (MOKO, §15.1) mueve cabeza, hombros, manos y cara todo el rato; aquí
 * había boca, pasos y negar, y nada más — o sea, un muñeco que abre la boca.
 *
 * Lo que hace este archivo, y por qué cada cosa:
 *
 *  1. **Micro-actuación que nunca se apaga.** Cabeza, torso y respiración oscilan SIEMPRE, cada
 *     uno a su periodo y con su desfase. La regla de §15.1 es literal: si todo oscila al mismo
 *     compás parece un muñeco de cuerda; si nada oscila, es una estatua. Esto corre sin que el
 *     guion pida nada, así que ningún capítulo puede olvidarse de animar a alguien.
 *  2. **Gestos con las manos al hablar.** El que habla gesticula cada ~22 fotogramas. Es lo que
 *     convierte "tiene la boca abierta" en "está diciendo algo".
 *  3. **Parpadeo.** Dos fotogramas cada tres segundos y medio, con desfase por actor.
 *  4. **Poses del guion** (`niega`, `señala`, `encoge`, `carga`, `camina`): las que el capítulo
 *     pide para que la acción corresponda a la frase.
 *
 * Todo esto cuesta casi nada porque un sprite es una lista de cadenas: mover la cabeza es
 * desplazar un bloque de filas, no redibujar nada.
 */

import type { Sprite } from "./lienzo";
import { CLIENTE, SOCIO } from "./sprites";

const cambiar = (lineas: string[], cambios: Record<number, string>): string[] =>
  lineas.map((l, i) => cambios[i] ?? l);

/** Desplaza un bloque de filas en horizontal (cabeza que gira, torso que se balancea). */
const desplazarFilas = (lineas: string[], desde: number, hasta: number, dx: number): string[] => {
  if (dx === 0) return lineas;
  return lineas.map((l, i) => {
    if (i < desde || i > hasta) return l;
    return dx > 0 ? ".".repeat(dx) + l.slice(0, l.length - dx) : l.slice(-dx) + ".".repeat(-dx);
  });
};

/**
 * Baja un bloque de filas `dy` píxeles, pisando lo que haya debajo. Es como se asiente y como
 * se encogen los hombros: la cabeza baja y el cuello desaparece dentro del torso.
 */
const bajarFilas = (lineas: string[], desde: number, hasta: number, dy: number): string[] => {
  if (dy <= 0) return lineas;
  const out = [...lineas];
  for (let i = hasta; i >= desde; i--) out[i + dy] = lineas[i];
  for (let i = desde; i < desde + dy; i++) out[i] = ".".repeat(lineas[i].length);
  return out;
};

const onda = (frame: number, periodo: number, desfase: number): number =>
  Math.sin(((frame + desfase) * Math.PI * 2) / periodo);

/** ±1 píxel: en pixel art un píxel de cabeza es un gesto entero. */
const paso1 = (v: number, umbral = 0.55): number => (v > umbral ? 1 : v < -umbral ? -1 : 0);

// ------------------------------------------------------------------ El Socio

/** El Socio no tiene boca: el que habla es el mostacho, y debajo se abre el hueco. */
const SOCIO_BOCA_ABIERTA: Record<number, string> = {
  16: "......KKKKKKKKKKKK......",
  17: "......SSSKKKKKKSSS......",
};

const SOCIO_PASO_A: Record<number, string> = {
  36: "......KKKK....KKKK......",
  37: "......KKKK....KKKK......",
  38: "......KKKK....KKKK......",
  39: "......KKKK....KKKK......",
  40: "......KKKK....KKKK......",
  41: ".....nKKKK....KKKKn.....",
  42: ".....KKKKK....KKKKK.....",
  43: ".....KKKKK....KKKKK.....",
};

const SOCIO_PASO_B: Record<number, string> = {
  36: ".......KKKKKKKKKK.......",
  37: ".......KKKKKKKKKK.......",
  38: ".......KKKKKKKKKK.......",
  39: ".......KKKKKKKKKK.......",
  40: ".......KKKKKKKKKK.......",
  41: "......nKKKKKKKKKKn......",
  42: "......KKKKKKKKKKKK......",
  43: "......KKKKKKKKKKKK......",
};

/** Mano derecha levantada a la altura del pecho: el gesto de explicar. */
const SOCIO_MANO_ALTA: Record<number, string> = {
  20: "...KKKKKKKWRRWKKKKKKK...",
  21: "...KKnKKKKWRRWKKKKKKK..S",
  22: "...KKnKKKKWRRWKKKKKKKKSS",
  23: "...KKnKKKKWRRWKKKKKKnKK.",
};

/** Las dos manos al frente, separadas: el gesto de "esto es lo que hay". */
const SOCIO_MANOS_FRENTE: Record<number, string> = {
  24: "..SKKnKKKKWRRWKKKKnKKS..",
  25: ".SSKKnKKKKWRRWKKKKnKKSS.",
};

/** Brazo extendido señalando a la derecha: se usa cuando nombra el objeto que resuelve. */
const SOCIO_SENALA: Record<number, string> = {
  21: "...KKnKKKKWRRWKKKKKKKKKK",
  22: "...KKnKKKKWRRWKKKKKKKKSS",
  23: "...KKnKKKKWRRWKKKKnKK...",
};

// ------------------------------------------------------------------ el cliente

const CLIENTE_BOCA_ABIERTA: Record<number, string> = { 6: "....SSSSKKKKSSSS...." };
/** Ojos cerrados: se borran las dos pupilas de la fila 4. */
const CLIENTE_PARPADEO: Record<number, string> = { 4: "....SSSSSSSSSSSS...." };

/** Manos al frente: se usa cuando trae algo. El objeto se estampa encima. */
const CLIENTE_CARGA: Record<number, string> = {
  16: "..AAaAAASSSSAAAaAA..",
  17: "..AAaAAASSSSAAAaAA..",
};

/** Hombros encogidos y manos abiertas: el gesto de "y yo qué sé". */
const CLIENTE_ENCOGE: Record<number, string> = {
  10: "..AAAAAAAAAAAAAAAA..",
  11: "SSAAaAAAAAAAAAAaAASS",
  12: "SSAAaAAAAAAAAAAaAASS",
};

const CLIENTE_MANO_ALTA: Record<number, string> = {
  12: "..AAaAAAAAAAAAAaAAS.",
  13: "..AAaAAAAAAAAAAaAASS",
};

export type Pose = "quieto" | "camina" | "carga" | "niega" | "senala" | "encoge";

export type EstadoActor = { habla?: boolean; camina?: boolean; pose?: Pose; frame: number };

/**
 * Micro-actuación común: lo que hace que un sprite parado siga pareciendo una persona.
 * Tres ejes a tres periodos primos entre sí, para que el ciclo completo no se repita a la vista.
 */
const microActuacion = (
  lineas: string[],
  frame: number,
  desfase: number,
  finCabeza: number,
  finTorso: number,
  habla: boolean,
): string[] => {
  let out = lineas;
  // cabeza: gira un píxel a un lado y al otro, lento. Si habla, va al doble de ritmo.
  const perCabeza = habla ? 47 : 97;
  out = desplazarFilas(out, 0, finCabeza, paso1(onda(frame, perCabeza, desfase), 0.62));
  // torso: su propio compás, más lento que la cabeza
  out = desplazarFilas(out, finCabeza + 1, finTorso, paso1(onda(frame, 137, desfase * 2), 0.78));
  return out;
};

export const socioAnimado = ({ habla, pose = "quieto", frame }: EstadoActor): Sprite => {
  let l = SOCIO.lineas;
  const desfase = 0;

  // boca ~4 veces por segundo (lo más barato y lo que más rinde, §15.1)
  if (habla && frame % 8 < 4) l = cambiar(l, SOCIO_BOCA_ABIERTA);

  if (pose === "camina") {
    l = cambiar(l, frame % 16 < 8 ? SOCIO_PASO_A : SOCIO_PASO_B);
  } else if (pose === "senala") {
    l = cambiar(l, SOCIO_SENALA);
  } else if (habla) {
    // gesticula al hablar: alterna mano alta y manos al frente cada ~22 fotogramas, con
    // tramos sin gesto para que no parezca un molino
    const ciclo = frame % 66;
    if (ciclo < 22) l = cambiar(l, SOCIO_MANO_ALTA);
    else if (ciclo < 38) l = cambiar(l, SOCIO_MANOS_FRENTE);
  }

  // negar: la cabeza se mueve sola y el cuerpo se queda. Convierte "está ahí" en "reacciona".
  if (pose === "niega") {
    l = desplazarFilas(l, 0, 19, paso1(Math.sin(frame * 0.33), 0.4));
  } else if (pose !== "camina") {
    l = microActuacion(l, frame, desfase + 7, 19, 29, !!habla);
  }

  return l === SOCIO.lineas ? SOCIO : { paleta: SOCIO.paleta, lineas: l };
};

export const clienteAnimado = ({ habla, pose = "quieto", frame }: EstadoActor): Sprite => {
  let l = CLIENTE.lineas;

  if (habla && frame % 8 < 4) l = cambiar(l, CLIENTE_BOCA_ABIERTA);
  // parpadeo: 2 fotogramas cada 3,5 segundos
  if (frame % 105 < 2) l = cambiar(l, CLIENTE_PARPADEO);

  if (pose === "carga") {
    l = cambiar(l, CLIENTE_CARGA);
  } else if (pose === "encoge") {
    l = cambiar(l, CLIENTE_ENCOGE);
    l = bajarFilas(l, 0, 9, 1);
  } else if (pose === "camina") {
    l = cambiar(
      l,
      frame % 16 < 8
        ? { 26: "....JJJJ..JJJJ......", 27: "...JJJJ....JJJJ.....", 28: "...JJJJ....JJJJ.....", 31: "...KKKKK..KKKKK.....", 32: "..KKKKK....KKKKK....", 33: "..KKKKK....KKKKK...." }
        : { 26: ".....JJJJJJJJ.......", 27: ".....JJJJJJJJ.......", 28: ".....JJJJJJJJ.......", 31: "....KKKKKKKKKK......", 32: "....KKKKKKKKKK......", 33: "....KKKKKKKKKK......" },
    );
  } else if (habla) {
    if (frame % 70 < 24) l = cambiar(l, CLIENTE_MANO_ALTA);
  }

  if (pose !== "camina") l = microActuacion(l, frame, 23, 9, 18, !!habla);

  return l === CLIENTE.lineas ? CLIENTE : { paleta: CLIENTE.paleta, lineas: l };
};

/**
 * Respiración: el pecho sube un píxel. Va aparte de la micro-actuación porque la aplica el
 * motor sobre la posición del sprite (y no sobre sus filas), así escala con la cámara.
 */
export const respiracion = (frame: number, desfase = 0): number =>
  Math.sin((frame + desfase) * 0.17) > 0.55 ? 1 : 0;
