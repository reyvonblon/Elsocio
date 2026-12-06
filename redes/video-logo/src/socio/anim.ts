import { Easing, interpolate } from "remotion";
import type { Anim } from "./tipos";

/**
 * EL MOVIMIENTO. Dos capas que se componen, y una deriva que no para nunca.
 *
 * ## Cómo llegó a ser así
 *
 * Primera versión: UNA animación para todo (opacidad + escala 0,9→1 en 0,34 s y una flotación
 * de seno). Daba igual que la frase dijera "volvió el lote completo" o "la agenda se llena
 * sola". Eso era la mitad de por qué dos reels se sentían el mismo video.
 *
 * Segunda: once VERBOS, uno por frase, elegidos en el guion (`cuenta` solo sobre un número,
 * `tacha` sobre algo que se desmiente). Eso arregló que la animación no coincidiera con la
 * voz, pero dejó dos cosas:
 *
 *   - **Todo se congelaba al 28% del bloque.** Con bloques de 3,5 a 4,5 s —medido sobre los
 *     seis reels— eso son tres o cuatro segundos de lámina quieta. Nuestra propia guía §1,
 *     sacada de las referencias que eligió Raymond, dice: *"ningún plano estático más de 90
 *     frames (3 s)"*. Lo incumplían cuatro de los seis.
 *   - **El movimiento no sabía de qué material era la cosa.** Una hoja de papel, una pantalla
 *     y un cartel impreso entraban igual: opacidad y 48 px de desplazamiento.
 *
 * ## Las dos capas
 *
 * **La ENTRADA la manda el material** (`Movimiento`, que viene de la piel del formato): una
 * hoja se asienta y se endereza, una copia fotográfica se revela, un plano se traza de
 * izquierda a derecha, un cartel se estampa de golpe, una pantalla desliza. Es el último sitio
 * donde la piel no había llegado.
 *
 * **El COMPORTAMIENTO lo manda el verbo del guion**: qué pasa DURANTE la frase — el número
 * sube, los mensajes llegan uno a uno, la línea tacha lo que se desmiente, el plano se abre en
 * dos. Eso no cambia.
 *
 * Y encima de las dos, **la deriva**: unos pocos píxeles y un acercamiento mínimo que no paran
 * en todo el bloque. Es lo que separa "hay una cámara" de "hay una diapositiva", y cuesta
 * cero: ningún elemento nuevo en pantalla.
 *
 * Todo recibe `t` = avance local del bloque (0 al empezar la frase, 1 al acabarla). Nada
 * depende del frame global: así un bloque dura lo que dura su voz.
 */

// Curvas de velocidad editoriales: arranque rápido y frenado sedoso, sin rebotes de caricatura.
const SUAVE = Easing.bezier(0.16, 1, 0.3, 1);
const IMPACTO = Easing.bezier(0.19, 1, 0.22, 1);
const SECO = Easing.bezier(0.22, 1.04, 0.36, 1);
const SALIDA_ACEL = Easing.bezier(0.7, 0, 0.84, 0);

/** Cómo LLEGA una cosa, según de qué está hecha. Lo elige la piel del formato. */
export type Movimiento = "asienta" | "revela" | "traza" | "estampa" | "desliza";

export type EstadoAnim = {
  estilo: React.CSSProperties;
  /** 0..1: cuánto se ha revelado. Las vistas lo usan para destapar su contenido. */
  revelado: number;
  /** 0..1: el trazo de `tacha`. */
  trazo: number;
};

/**
 * Cuánto dura la entrada, EN SEGUNDOS y no en fracción del bloque.
 *
 * Era una fracción (0,28) y eso hacía que la entrada de un bloque de 4,5 s durase 1,26 s —una
 * eternidad— y la de uno de 2,2 s apenas 0,6. La guía §1 mide la entrada de la referencia en
 * 9-18 frames; 0,42 s (~13 frames) da arranque vivo y frenado sedoso en todos los bloques.
 */
const ENTRADA_SEG = 0.42;

const lim = (v: number) => Math.min(1, Math.max(0, v));

/** mulberry32 recortado: la deriva tiene que ser la misma en cada pasada del render. */
const azar = (semilla: number): number => {
  let x = (semilla + 0x6d2b79f5) >>> 0;
  let t = Math.imul(x ^ (x >>> 15), 1 | x);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};

// ------------------------------------------------------------------ capa 1: el material

type Pose = { op: number; tx: number; ty: number; sc: number; rot: number; clip: number; blur: number };

const ENTRADAS: Record<Movimiento, (e: number) => Pose> = {
  // una hoja soltada sobre la mesa: cae suave con enfoque rápido y se endereza sin rebotar
  asienta: (e) => ({
    op: interpolate(e, [0, 0.32], [0, 1], { extrapolateRight: "clamp" }),
    tx: interpolate(e, [0, 1], [-28, 0], { easing: SUAVE, extrapolateRight: "clamp" }),
    ty: interpolate(e, [0, 1], [-58, 0], { easing: SUAVE, extrapolateRight: "clamp" }),
    sc: interpolate(e, [0, 1], [1.03, 1], { easing: SUAVE, extrapolateRight: "clamp" }),
    rot: interpolate(e, [0, 1], [-2.2, 0], { easing: SUAVE, extrapolateRight: "clamp" }),
    clip: 0,
    blur: interpolate(e, [0, 0.55], [4.5, 0], { easing: SUAVE, extrapolateRight: "clamp" }),
  }),
  // una copia que aparece enfocándose: sin desplazamiento brusco, solo densidad y nitidez
  revela: (e) => ({
    op: interpolate(e, [0, 0.78], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" }),
    tx: 0,
    ty: 0,
    sc: interpolate(e, [0, 1], [1.04, 1], { easing: SUAVE, extrapolateRight: "clamp" }),
    rot: 0,
    clip: 0,
    blur: interpolate(e, [0, 0.65], [6, 0], { easing: SUAVE, extrapolateRight: "clamp" }),
  }),
  // un plotter dibujando: se descubre de izquierda a derecha, nítido como trazo técnico
  traza: (e) => ({
    op: 1,
    tx: 0,
    ty: 0,
    sc: 1,
    rot: 0,
    clip: interpolate(e, [0, 1], [1, 0], { easing: SUAVE, extrapolateRight: "clamp" }),
    blur: 0,
  }),
  // la prensa: llega firme y frena en seco con micro-asentamiento, sin rebote de caricatura
  estampa: (e) => ({
    op: interpolate(e, [0, 0.14], [0, 1], { extrapolateRight: "clamp" }),
    tx: 0,
    ty: 0,
    sc: interpolate(e, [0, 1], [1.12, 1], { easing: SECO, extrapolateRight: "clamp" }),
    rot: interpolate(e, [0, 1], [1.0, 0], { easing: SECO, extrapolateRight: "clamp" }),
    clip: 0,
    blur: interpolate(e, [0, 0.45], [5, 0], { easing: IMPACTO, extrapolateRight: "clamp" }),
  }),
  // una pantalla empujando contenido con curva rápida y blur de movimiento al deslizar
  desliza: (e) => ({
    op: interpolate(e, [0, 0.36], [0, 1], { extrapolateRight: "clamp" }),
    tx: 0,
    ty: interpolate(e, [0, 1], [96, 0], { easing: IMPACTO, extrapolateRight: "clamp" }),
    sc: 1,
    rot: 0,
    clip: 0,
    blur: interpolate(e, [0, 0.55], [6.5, 0], { easing: IMPACTO, extrapolateRight: "clamp" }),
  }),
};

// ------------------------------------------------------------------ capa 2: el verbo

type Comportamiento = { sc: number; ty: number; rot: number; clip: number; revelado: number; trazo: number };

const QUIETO: Comportamiento = { sc: 1, ty: 0, rot: 0, clip: 0, revelado: 1, trazo: 0 };

const comportar = (anim: Anim, q: number): Comportamiento => {
  switch (anim) {
    case "empuja":
      // acercamiento lento durante TODO el bloque. 1,08 y no 1,14: se suma al de la
      // composición (`LUGAR.escala`) y entre los dos sacaban la plancha del lienzo.
      return { ...QUIETO, sc: interpolate(q, [0, 1], [1, 1.08], { extrapolateRight: "clamp" }) };
    case "late":
      // una respiración calma por bloque, no un temblor nervioso de tres ciclos
      return { ...QUIETO, sc: 1 + Math.sin(q * Math.PI * 2) * 0.016 };
    case "golpe":
      // impacto corto con frenado exponencial limpio (sin rebote elástico)
      return { ...QUIETO, sc: interpolate(q, [0, 0.22], [1.14, 1], { easing: IMPACTO, extrapolateRight: "clamp" }) };
    case "cae":
      return { ...QUIETO, ty: interpolate(q, [0, 0.28], [-110, 0], { easing: IMPACTO, extrapolateRight: "clamp" }) };
    case "tacha":
      // la línea se dibuja a la mitad: la voz tiene tiempo de decir qué se desmiente
      return { ...QUIETO, trazo: interpolate(q, [0.42, 0.72], [0, 1], { easing: SUAVE, extrapolateLeft: "clamp", extrapolateRight: "clamp" }) };
    case "barre":
      return {
        ...QUIETO,
        clip: interpolate(q, [0, 0.55], [1, 0], { easing: SUAVE, extrapolateRight: "clamp" }),
        revelado: interpolate(q, [0, 0.55], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" }),
      };
    case "parte":
      return { ...QUIETO, revelado: interpolate(q, [0, 0.4], [0, 1], { easing: SUAVE, extrapolateRight: "clamp" }) };
    case "apila":
    case "escribe":
    case "cuenta":
      // lo que se escalona es el CONTENIDO, vía `revelado`, no el contenedor
      return {
        ...QUIETO,
        revelado: interpolate(q, [0.02, 0.74], [0, 1], {
          easing: anim === "cuenta" ? SUAVE : Easing.linear,
          extrapolateLeft: "clamp", extrapolateRight: "clamp",
        }),
      };
    default:
      return QUIETO;
  }
};

// ------------------------------------------------------------------ la deriva

/**
 * Unos pocos píxeles que no paran nunca.
 *
 * Es lo que separa "hay una cámara" de "hay una diapositiva". La amplitud es deliberadamente
 * pequeña (14 px en cuatro segundos, 1,5% de acercamiento): si se nota como un efecto, está
 * mal. La DIRECCIÓN la decide la semilla del bloque, para que dos planos seguidos no deriven
 * hacia el mismo sitio — si no, el reel entero parece que se va cayendo hacia un lado.
 */
const derivar = (q: number, semilla: number) => {
  const a = azar(semilla) * Math.PI * 2;
  const amp = 7 + azar(semilla + 7) * 7;
  return {
    tx: Math.cos(a) * amp * q,
    ty: Math.sin(a) * amp * q,
    sc: 1 + q * 0.015,
  };
};

// ------------------------------------------------------------------ la mezcla

export const animar = (
  anim: Anim,
  t: number,
  opciones: { movimiento: Movimiento; semilla: number; duracionSeg: number },
): EstadoAnim => {
  const { movimiento, semilla, duracionSeg } = opciones;
  const q = lim(t);
  // la entrada dura lo mismo en todos los bloques, se mida en segundos y no en porcentaje
  const e = lim(t / Math.min(0.5, ENTRADA_SEG / Math.max(0.8, duracionSeg)));

  const ent = ENTRADAS[movimiento](e);
  const com = comportar(anim, q);
  const der = derivar(q, semilla);

  // `translate`, `scale` y `rotate` son propiedades sueltas, así que las tres capas se suman
  // AQUÍ, en números. Devolver tres objetos de estilo y dejar que se pisen entre ellos fue el
  // primer intento y se perdía siempre la última capa.
  const sc = ent.sc * com.sc * der.sc;
  const tx = ent.tx + der.tx;
  // Cuando el VERBO dice una dirección (`cae` entra desde arriba), manda él: sumarle la del
  // material se cancelaba sola — un `cae` sobre una piel de pantalla (que desliza desde
  // abajo) acababa entrando desde ningún sitio.
  const ty = (com.ty !== 0 ? com.ty : ent.ty) + der.ty;
  const rot = ent.rot + com.rot;
  const clip = Math.max(ent.clip, com.clip);

  // El blur solo vive en los ~6-8 frames rápidos de entrada; en cuanto cae por debajo de
  // 0,25 px se omite la propiedad `filter` entera para que los frames quietos cuesten cero.
  const estilo: React.CSSProperties = {
    opacity: ent.op,
    translate: `${tx.toFixed(2)}px ${ty.toFixed(2)}px`,
    scale: sc.toFixed(4),
    ...(rot !== 0 ? { rotate: `${rot.toFixed(2)}deg` } : {}),
    ...(clip > 0.0005 ? { clipPath: `inset(0 ${(clip * 100).toFixed(2)}% 0 0)` } : {}),
    ...(ent.blur >= 0.25 ? { filter: `blur(${ent.blur.toFixed(2)}px)` } : {}),
  };
  return { estilo, revelado: com.revelado, trazo: com.trazo };
};

/**
 * Transición de salida entre bloques (whip-out acelerado en segundos fijos, no en % del bloque).
 *
 * Se aplica en un contenedor externo al de `animar` para no pisar la deriva. En los últimos
 * ~5-7 frames acelera hacia la izquierda con blur de movimiento ligero; el resto del bloque
 * devuelve `{}` (cero costo en SwiftShader y hojas de contacto intactas a `instante=0.78`).
 */
export const salida = (ritmo: string, t: number, duracionSeg = 2.5): React.CSSProperties => {
  const segSalida = ritmo === "rapido" ? 0.16 : ritmo === "pausado" ? 0.24 : 0.2;
  const fraccion = Math.min(0.22, segSalida / Math.max(0.8, duracionSeg));
  const inicio = 1 - fraccion;
  if (t <= inicio) return {};
  const p = lim((t - inicio) / fraccion);
  const dx = interpolate(p, [0, 1], [0, ritmo === "rapido" ? -92 : -68], {
    easing: SALIDA_ACEL,
    extrapolateRight: "clamp",
  });
  const op = interpolate(p, [0, 1], [1, 0], { easing: SALIDA_ACEL, extrapolateRight: "clamp" });
  const blur = interpolate(p, [0, 1], [0, 6.5], { easing: SALIDA_ACEL, extrapolateRight: "clamp" });
  return {
    opacity: op,
    translate: `${dx.toFixed(2)}px 0px`,
    ...(blur >= 0.25 ? { filter: `blur(${blur.toFixed(2)}px)` } : {}),
  };
};

/**
 * El acercamiento máximo SOSTENIDO que pueden añadir las capas de movimiento: el verbo
 * `empuja` (1,08) más la deriva (1,015). Lo usa `ReelSocio` para acotar el ancho de la
 * plancha: los escalados se multiplican y entre todos sacaban el objeto del lienzo.
 *
 * `golpe` y `estampa` arrancan por encima pero caen a 1 en unos pocos frames: ese rebase dura
 * lo que dura el impacto y se lee como impacto, no como un recorte. Por eso no cuentan.
 */
export const ESCALA_MAX_ANIM = 1.08 * 1.015;
