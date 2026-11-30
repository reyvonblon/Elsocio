import { Easing, interpolate } from "remotion";
import type { Anim } from "./tipos";

/**
 * LOS VERBOS DE ANIMACIÓN.
 *
 * Antes había UNA sola animación para todo el reel: opacidad 0->1 y escala 0.9->1 en 0.34 s,
 * más una flotación de seno permanente. Daba igual que la frase dijera "volvió el lote
 * completo" o "la agenda se llena sola": en pantalla pasaba exactamente lo mismo. Eso es la
 * mitad de por qué dos reels se sienten el mismo video.
 *
 * Cada verbo de aquí es una intención, no un efecto: `cuenta` solo sirve sobre un número,
 * `tacha` sobre algo que se desmiente, `apila` sobre algo que se acumula, `parte` sobre una
 * comparación. El bloque del guion elige el verbo junto con la frase.
 *
 * Todos reciben `t` = avance local del bloque (0 al empezar la frase, 1 al terminarla) y
 * devuelven estilo CSS. Nada depende del frame global: así un bloque dura lo que dura su voz.
 */

const SUAVE = Easing.bezier(0.16, 1, 0.3, 1);
const IMPACTO = Easing.bezier(0.2, 1.5, 0.4, 1);

export type EstadoAnim = {
  /** Estilo para el contenedor de la vista. */
  estilo: React.CSSProperties;
  /** 0..1: cuánto se ha revelado. Las vistas lo usan para destapar elementos uno a uno. */
  revelado: number;
  /** 0..1: el trazo de `tacha`, para dibujar la línea encima. */
  trazo: number;
};

/** Cuánto dura la entrada, en fracción del bloque. Una entrada no puede comerse la frase. */
const ENTRADA = 0.28;

export const animar = (anim: Anim, t: number): EstadoAnim => {
  const e = Math.min(1, Math.max(0, t / ENTRADA));    // avance de la entrada
  const q = Math.min(1, Math.max(0, t));              // avance del bloque entero
  const base: React.CSSProperties = { opacity: 1 };

  switch (anim) {
    case "golpe":
      return {
        estilo: {
          opacity: interpolate(e, [0, 0.22], [0, 1], { extrapolateRight: "clamp" }),
          scale: interpolate(e, [0, 1], [1.28, 1], { easing: IMPACTO, extrapolateRight: "clamp", output: "perceptual-scale" }),
        },
        revelado: 1,
        trazo: 0,
      };

    case "cae":
      return {
        estilo: {
          opacity: interpolate(e, [0, 0.3], [0, 1], { extrapolateRight: "clamp" }),
          translate: interpolate(e, [0, 1], ["0px -140px", "0px 0px"], { easing: IMPACTO, extrapolateRight: "clamp" }),
        },
        revelado: 1,
        trazo: 0,
      };

    case "empuja":
      // acercamiento lento durante TODO el bloque: es el verbo de las frases que piden mirar de cerca
      return {
        estilo: {
          opacity: interpolate(e, [0, 1], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" }),
          // 1,08 y no 1,14: este acercamiento se SUMA al de la composición (`LUGAR.escala`), y
          // 1,16 x 1,14 sacaba la plancha del lienzo durante casi todo el bloque. Un empuje
          // más corto se sigue notando y no obliga a encoger el objeto para compensar.
          scale: interpolate(q, [0, 1], [1, 1.08], { extrapolateRight: "clamp", output: "perceptual-scale" }),
        },
        revelado: 1,
        trazo: 0,
      };

    case "late":
      return {
        estilo: {
          opacity: interpolate(e, [0, 1], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" }),
          scale: 1 + Math.sin(q * Math.PI * 6) * 0.022,
        },
        revelado: 1,
        trazo: 0,
      };

    case "tacha":
      return {
        estilo: { ...base, opacity: interpolate(e, [0, 1], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" }) },
        revelado: 1,
        // la línea se dibuja a la mitad del bloque: la voz tiene tiempo de decir qué se desmiente
        trazo: interpolate(q, [0.42, 0.72], [0, 1], { easing: SUAVE, extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
      };

    case "barre":
      return {
        estilo: {
          opacity: 1,
          clipPath: `inset(0 ${(1 - interpolate(q, [0, 0.55], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" })) * 100}% 0 0)`,
        },
        revelado: interpolate(q, [0, 0.55], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" }),
        trazo: 0,
      };

    case "parte":
      return {
        estilo: { opacity: interpolate(e, [0, 0.5], [0, 1], { extrapolateRight: "clamp" }) },
        // las vistas partidas usan `revelado` para separar las dos mitades
        revelado: interpolate(q, [0, 0.4], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" }),
        trazo: 0,
      };

    case "apila":
    case "escribe":
    case "cuenta":
      // el contenedor entra entero y limpio; lo que se escalona es el CONTENIDO, vía `revelado`
      return {
        estilo: {
          opacity: interpolate(e, [0, 0.6], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" }),
          translate: interpolate(e, [0, 1], ["0px 26px", "0px 0px"], { easing: SUAVE, extrapolateRight: "clamp" }),
        },
        revelado: interpolate(q, [0.02, 0.74], [0, 1], { easing: anim === "cuenta" ? SUAVE : Easing.linear, extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
        trazo: 0,
      };

    default: // "entra"
      return {
        estilo: {
          opacity: interpolate(e, [0, 1], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" }),
          translate: interpolate(e, [0, 1], ["0px 48px", "0px 0px"], { easing: SUAVE, extrapolateRight: "clamp" }),
        },
        revelado: 1,
        trazo: 0,
      };
  }
};

/**
 * El corte entre bloques. En ritmo rápido el cambio es seco (como los reels cortados a mano);
 * en pausado hay un respiro de salida. Sin esto, "rápido" y "pausado" se veían igual porque
 * la única diferencia era cuántos segundos duraba cada lámina.
 */
export const salida = (ritmo: string, t: number): React.CSSProperties => {
  if (ritmo === "rapido") return {};
  return {
    opacity: interpolate(t, [0.9, 1], [1, 0.82], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
  };
};

/**
 * El acercamiento máximo SOSTENIDO que puede añadir un verbo de animación (`empuja`). Lo usa
 * `ReelSocio` para acotar el ancho de la plancha: el escalado de la composición y el del verbo
 * se multiplican, y entre los dos sacaban el objeto del lienzo.
 *
 * `golpe` arranca en 1,28 pero cae a 1 en unos pocos frames: ese rebase dura lo que dura el
 * impacto y se lee como impacto, no como un recorte. Por eso no cuenta aquí.
 */
export const ESCALA_MAX_ANIM = 1.08;
