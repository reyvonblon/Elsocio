import type { GuionReel } from "./tipos";
import datos from "./guiones.json";

/**
 * LOS GUIONES. El contenido vive en `guiones.json` y no en este archivo a propósito: el
 * mismo texto lo tiene que leer Remotion (para pintar) y Python (para locutar la voz y para
 * dejar la entrada en `reels_log.md`). Con el guion escrito en TypeScript había que
 * transpilarlo para que el generador pudiera verlo, y una de las dos copias acababa vieja.
 *
 * Cada guion está escrito como pide el Paso 4 de la skill `reel-del-socio`:
 *   [voz] -> [qué se ve] -> [animación], una entrada por frase.
 *
 * Los tres de prueba son de formatos distintos y cambian LOS SEIS ejes entre uno y otro (la
 * regla pide tres). El nicho es lo de menos: si a cualquiera le cambias el nicho, sigue
 * siendo un video distinto de los otros dos — que es justo lo que no pasaba antes.
 *
 * Guarda de precios (`sales_agent.revisar_guarda_precios`): ni moneda, ni porcentajes, ni
 * cifras con separador de miles, ni palabras de precio — ni en la voz ni en pantalla.
 */
export const GUIONES = datos as unknown as Record<string, GuionReel>;

export const GUION_B2B = GUIONES.b2b;
export const GUION_PRIMERA = GUIONES.primera;
export const GUION_DEMO_AGENTE = GUIONES.demo;

/** El que carga la composición por defecto en Remotion Studio. */
export const GUION_DEMO = {
  plan: GUION_B2B.plan,
  nicho: GUION_B2B.nicho,
  numero: GUION_B2B.numero,
  remate: GUION_B2B.remate,
  gancho: GUION_B2B.bloques[0].voz,
  bloques: GUION_B2B.bloques.slice(1, -1).map((b) => b.voz),
  cierre: GUION_B2B.bloques[GUION_B2B.bloques.length - 1].voz,
  visuales: GUION_B2B.bloques.map((b) => b.ve),
  animaciones: GUION_B2B.bloques.map((b) => b.anim),
  marcas: GUION_B2B.bloques.map((b) => b.marca),
};
