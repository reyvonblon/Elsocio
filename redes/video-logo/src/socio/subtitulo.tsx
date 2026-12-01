import React from "react";
import { Easing, interpolate } from "remotion";
import { PALETA } from "../objetos/piezas";
import { aMano } from "./trazo";
import type { Piel } from "./piel";
import type { Bloque } from "./tipos";

/**
 * EL SUBTÍTULO, OCHO MANERAS.
 *
 * Es lo que más se mira de un reel —en Instagram mucha gente lo ve en silencio— y hasta el
 * 2026-11-29 era **el mismo en los seis**: texto blanco centrado, una palabra metida en una
 * caja de acento, y una rayita de avance debajo. Cambiar la familia tipográfica no lo arregló:
 * la MECÁNICA seguía siendo una sola, y la mecánica es lo que el ojo reconoce.
 *
 * Raymond, después de ver la primera tanda con piel: *"mejoraron mucho pero siento que se puede
 * mejorar"*. Esta era la primera de las tres cosas.
 *
 * Aquí el énfasis se marca de ocho formas distintas, y ninguna es una caja de color:
 *
 *   subrayado  el trazo del lápiz por debajo       (papel · nota a máquina)
 *   circulo    rodeado a mano, como quien señala   (bloc de taller)
 *   sumario    antetítulo, filete y cursiva        (revista)
 *   cita       cursiva con la marca en redonda     (libro)
 *   barra      franja con índice y bloques         (hoja de especificación)
 *   tachado    corregido encima, en rojo           (la corrección de un mito)
 *   banda      todo en tinta plana, calado         (cartel de imprenta)
 *   pildora    subtítulo de video con barrido      (pantalla)
 *
 * El mecanismo lo decide la PIEL (el formato), igual que el material y la tipografía. La
 * POSICIÓN la sigue decidiendo el cromo (el eje `visual`). Dos ejes distintos otra vez, para
 * que se multipliquen en vez de moverse juntos.
 */

export type MecanismoSub =
  | "subrayado" | "circulo" | "sumario" | "cita" | "barra" | "tachado" | "banda" | "pildora";

/** Compara sin acentos ni puntuación: "pedido," y "PEDIDO" son la misma palabra. */
const pelar = (s: string): string =>
  s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9ñ]/g, "");

/**
 * Dónde empieza y acaba el tramo marcado, como TRAMO CONTIGUO de palabras.
 *
 * Marcar por conjunto de palabras resaltaba cada "de" y cada "problema" de la línea en cuanto
 * la marca contenía una de esas palabras: se leía como un resaltador roto. Se busca la
 * secuencia exacta; si no aparece, no se marca nada — mejor sin énfasis que con el énfasis en
 * el sitio equivocado.
 */
export const tramoMarcado = (palabras: string[], marca?: string): [number, number] => {
  const busca = (marca ?? "").split(/\s+/).filter(Boolean).map(pelar).filter(Boolean);
  if (!busca.length) return [-1, -1];
  const peladas = palabras.map(pelar);
  for (let i = 0; i + busca.length <= peladas.length; i++) {
    if (busca.every((b, j) => peladas[i + j] === b)) return [i, i + busca.length];
  }
  return [-1, -1];
};

export type PropsSub = {
  bloque: Bloque;
  /** 0..1 dentro de este bloque. Lo usan los mecanismos que avanzan con la voz. */
  avance: number;
  tam: number;
  acento: string;
  piel: Piel;
  /** Para los índices ("03 / 08"): en qué bloque vamos y cuántos hay. */
  indice: number;
  total: number;
  /** Sobre fondo claro (dentro de una plancha de papel) la tinta cambia. */
  sobreClaro?: boolean;
  /** Cuánto dura este bloque. La entrada dura 0,45 s, no un porcentaje del bloque. */
  duracionSeg: number;
};

type Palabra = { texto: string; marcada: boolean };

/**
 * `agrupar` junta el tramo marcado en UNA sola entrada.
 *
 * Hace falta para los tres mecanismos que dibujan un trazo encima (subrayado, círculo,
 * tachado): necesitan un único elemento que rodear, porque con tres palabras sueltas salían
 * tres círculos seguidos y eso se lee como un error, no como un énfasis.
 *
 * Y NO se hace en los otros cinco, porque una caja no parte de línea: en el cartel, la marca
 * "una imagen de la cocina terminada" era una sola caja de 700 px que se salía de la banda de
 * tinta y aparecía cortada por el canto del cartel.
 */
const palabrasDe = (bloque: Bloque, agrupar: boolean): Palabra[] => {
  const sueltas = bloque.voz.split(/\s+/).filter(Boolean);
  const [i, j] = tramoMarcado(sueltas, bloque.marca);
  if (i < 0) return sueltas.map((texto) => ({ texto, marcada: false }));
  if (!agrupar) return sueltas.map((texto, k) => ({ texto, marcada: k >= i && k < j }));
  return [
    ...sueltas.slice(0, i).map((texto) => ({ texto, marcada: false })),
    { texto: sueltas.slice(i, j).join(" "), marcada: true },
    ...sueltas.slice(j).map((texto) => ({ texto, marcada: false })),
  ];
};

/**
 * En qué momento del bloque la voz LLEGA a la palabra marcada, de 0 a 1.
 *
 * Se estima por caracteres, que es lo mismo que ya hacía la rayita de avance y se parece
 * bastante a cómo suena. No hace falta transcripción: el bloque dura lo que dura su frase
 * (medido sobre el audio real por `voice_engine`), así que repartir ese tiempo en proporción
 * al largo de cada palabra acierta de sobra para lo que se usa — que el subrayado, el círculo
 * o el tachado NO estén ya puestos antes de que la voz diga la palabra.
 *
 * Es además el segundo latido del bloque: con bloques de 3,5 a 4,5 s, un solo cambio visual
 * al principio deja tres segundos de lámina quieta.
 */
const momentoDeLaMarca = (palabras: Palabra[]): number => {
  const total = palabras.reduce((n, p) => n + p.texto.length + 1, 0);
  let antes = 0;
  for (const p of palabras) {
    if (p.marcada) break;
    antes += p.texto.length + 1;
  }
  return total > 0 ? Math.min(0.72, antes / total) : 0;
};

/**
 * La frase ENTRANDO PALABRA POR PALABRA.
 *
 * Guía §1, medido sobre las referencias: *"dentro de cada plano hay una ráfaga de
 * micro-cambios de 0.03–0.12 s que dura 0.3–0.6 s. Esa es la animación de entrada del texto:
 * la frase no aparece de golpe, entra palabra por palabra en medio segundo"*. Lo teníamos
 * escrito y no lo hacíamos: la línea aparecía entera.
 *
 * La ráfaga dura 0,45 s en TODOS los bloques (no un porcentaje), o en un bloque de 4,5 s la
 * frase tardaría más de un segundo en acabar de aparecer.
 */
const ENFOQUE_PALABRA = Easing.bezier(0.16, 1, 0.3, 1);

const Linea: React.FC<{
  palabras: Palabra[];
  avance: number;
  duracionSeg: number;
  estilo: React.CSSProperties;
  /** Cómo se ve una palabra marcada. Es lo que cambia entre los ocho mecanismos. */
  marca?: (p: Palabra, i: number) => React.ReactNode;
}> = ({ palabras, avance, duracionSeg, estilo, marca }) => {
  const rafaga = Math.min(0.55, 0.45 / Math.max(0.8, duracionSeg));
  return (
    <div style={estilo}>
      {palabras.map((p, i) => {
        const ini = (i / palabras.length) * rafaga;
        const fin = ini + rafaga / Math.max(2, palabras.length) + 0.025;
        const a = interpolate(avance, [ini, fin], [0, 1], {
          easing: ENFOQUE_PALABRA,
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });
        const blur = (1 - a) * 4.5;
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              opacity: a,
              // Enfoque suave de 8 px al aparecer; sin filter cuando ya asentó (cero costo).
              translate: `0px ${((1 - a) * 8).toFixed(2)}px`,
              ...(blur >= 0.25 ? { filter: `blur(${blur.toFixed(2)}px)` } : {}),
              whiteSpace: "pre",
            }}
          >
            {marca && p.marcada ? marca(p, i) : p.texto}
            {i < palabras.length - 1 ? " " : ""}
          </span>
        );
      })}
    </div>
  );
};

/** Un trazo a mano alzada por debajo (o encima) de un trozo de texto. */
const TrazoSobreTexto: React.FC<{
  ancho: number; color: string; grosor: number; semilla: number; avance?: number;
}> = ({ ancho, color, grosor, semilla, avance = 1 }) => (
  <svg
    width="100%" height={grosor * 3} viewBox={`0 0 ${Math.max(40, ancho)} ${grosor * 3}`}
    preserveAspectRatio="none"
    style={{ position: "absolute", left: 0, right: 0, display: "block", overflow: "visible" }}
  >
    <path
      d={aMano([[2, grosor * 1.6], [Math.max(40, ancho) - 2, grosor * 1.4]], semilla, grosor * 0.9)}
      fill="none" stroke={color} strokeWidth={grosor} strokeLinecap="round"
      style={{ clipPath: `inset(0 ${(1 - Math.min(1, Math.max(0, avance))) * 100}% 0 0)` }}
    />
  </svg>
);

// ------------------------------------------------------------------ los ocho

export const Subtitulo: React.FC<PropsSub> = (p) => {
  const { bloque, avance, tam, acento, piel, indice, total, sobreClaro, duracionSeg } = p;
  const tinta = sobreClaro ? piel.tinta : PALETA.texto;
  const suave = sobreClaro ? piel.tintaSuave : PALETA.textoApagado;
  // Solo los tres que dibujan un trazo encima necesitan la marca en una sola caja.
  const conTrazo = piel.subtitulo === "subrayado" || piel.subtitulo === "circulo" || piel.subtitulo === "tachado";
  const palabras = palabrasDe(bloque, conTrazo);
  const semilla = bloque.voz.length * 37 + indice * 11;

  /*
    EL TRAZO LLEGA CUANDO LA VOZ LLEGA A LA PALABRA, no desde el primer frame.

    Era lo tercero que fallaba: el subrayado, el círculo y el tachado ya estaban puestos antes
    de que se dijera la palabra, así que marcaban algo que el espectador todavía no había
    oído. Ahora se dibujan en 0,16 del bloque a partir del momento estimado — y de paso son el
    segundo latido, que es lo que rompe el plano quieto.
  */
  const mMarca = momentoDeLaMarca(palabras);
  const trazo = interpolate(avance, [mMarca, mMarca + 0.16], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });

  const base: React.CSSProperties = {
    fontFamily: piel.fuente,
    fontSize: tam,
    fontWeight: Math.min(700, piel.pesoTitular),
    fontStyle: piel.cursiva ? "italic" : "normal",
    lineHeight: 1.3,
    color: tinta,
  };
  const linea = (estilo: React.CSSProperties, marca?: (p: Palabra, i: number) => React.ReactNode) => (
    <Linea palabras={palabras} avance={avance} duracionSeg={duracionSeg} estilo={{ ...base, ...estilo }} marca={marca} />
  );

  switch (piel.subtitulo) {
    // ---------------------------------------------------------- papel: el lápiz por debajo
    case "subrayado":
      return linea({ textAlign: "left", lineHeight: 1.46 }, (w) => (
        <span style={{ position: "relative", display: "inline-block" }}>
          {w.texto}
          <span style={{ position: "absolute", left: 0, right: 0, top: "100%", marginTop: 2 }}>
            <TrazoSobreTexto ancho={w.texto.length * tam * 0.5} color={acento} grosor={5} semilla={semilla} avance={trazo} />
          </span>
        </span>
      ));

    // ---------------------------------------------------------- bloc: rodeado a mano
    case "circulo":
      return linea({ textAlign: "left", lineHeight: 1.62 }, (w) => {
        const an = Math.max(60, w.texto.length * tam * 0.52);
        const al = tam * 1.7;
        return (
          <span style={{ position: "relative", display: "inline-block" }}>
            {w.texto}
            <svg
              width={an + 34} height={al + 18} viewBox={`0 0 ${an + 34} ${al + 18}`}
              style={{ position: "absolute", left: -17, top: -9, overflow: "visible", pointerEvents: "none" }}
            >
              {/* una elipse a pulso: el gesto de quien rodea algo en una hoja, no un borde */}
              <path
                d={aMano(
                  Array.from({ length: 15 }, (_, k) => {
                    const g = (k / 14) * Math.PI * 2.08 - 0.25;
                    return [(an + 34) / 2 + Math.cos(g) * ((an + 30) / 2), (al + 18) / 2 + Math.sin(g) * ((al + 10) / 2)] as [number, number];
                  }),
                  semilla, 3.2,
                )}
                fill="none" stroke={acento} strokeWidth={5} strokeLinecap="round"
                style={{ clipPath: `inset(0 ${(1 - trazo) * 100}% 0 0)` }}
              />
            </svg>
          </span>
        );
      });

    // ---------------------------------------------------------- revista: filete y cursiva
    case "sumario":
      return (
        <div style={{ textAlign: "left" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 18, marginBottom: 18 }}>
            <div
              style={{
                width: 64, height: 2, backgroundColor: acento,
                // el filete se traza antes que la frase: es lo que abre el plano
                scale: `${interpolate(avance, [0, 0.1], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })} 1`,
                transformOrigin: "left center",
              }}
            />
            <span style={{ fontFamily: piel.fuenteUI, fontSize: tam * 0.46, color: suave, letterSpacing: "0.06em" }}>
              {String(indice + 1).padStart(2, "0")} / {String(total).padStart(2, "0")}
            </span>
          </div>
          {linea({ lineHeight: 1.24 }, (w) => (
            <em style={{ fontStyle: "italic", color: acento }}>{w.texto}</em>
          ))}
        </div>
      );

    // ---------------------------------------------------------- libro: la marca en REDONDA
    case "cita":
      // el énfasis clásico de imprenta: dentro de una cursiva, lo que resalta es la redonda.
      // Sin caja, sin color, sin negrita.
      return linea({ fontStyle: "italic", textAlign: "center", lineHeight: 1.46 }, (w) => (
        <span style={{ fontStyle: "normal", fontWeight: 700 }}>{w.texto}</span>
      ));

    // ---------------------------------------------------------- especificación: franja e índice
    case "barra":
      return (
        <div style={{ borderTop: `1px solid ${suave}66`, borderBottom: `1px solid ${suave}33`, padding: "20px 0 16px" }}>
          <div style={{ display: "flex", gap: 24, alignItems: "flex-start" }}>
            <span style={{ fontFamily: piel.fuenteUI, fontSize: tam * 0.5, color: acento, paddingTop: 6, minWidth: 74 }}>
              {String(indice + 1).padStart(2, "0")}
            </span>
            {linea({ flex: 1, textAlign: "left", lineHeight: 1.28 }, (w) => (
              <span style={{ fontWeight: 900, color: acento }}>{w.texto}</span>
            ))}
          </div>
          <div style={{ display: "flex", gap: 5, marginTop: 18 }}>
            {Array.from({ length: total }, (_, k) => (
              <div
                key={k}
                style={{
                  flex: 1, height: 3,
                  backgroundColor: k < indice ? acento : k === indice ? acento : `${suave}55`,
                  // el bloque en curso se llena con la frase: una barra de avance de verdad
                  opacity: k === indice ? 0.35 + 0.65 * avance : 1,
                }}
              />
            ))}
          </div>
        </div>
      );

    // ---------------------------------------------------------- mito: corregido encima
    case "tachado":
      return linea({ textAlign: "left", lineHeight: 1.42 }, (w) => (
        <span style={{ position: "relative", display: "inline-block", opacity: 1 - trazo * 0.26 }}>
          {w.texto}
          <span style={{ position: "absolute", left: -6, right: -6, top: "50%", marginTop: -3 }}>
            <TrazoSobreTexto ancho={w.texto.length * tam * 0.5} color={PALETA.marca} grosor={6} semilla={semilla} avance={trazo} />
          </span>
        </span>
      ));

    // ---------------------------------------------------------- cartel: tinta plana, calado
    case "banda":
      return (
        <div
          style={{
            display: "inline-block", backgroundColor: acento, padding: "18px 26px",
            // la tinta se imprime de izquierda a derecha antes de que entren las palabras
            clipPath: `inset(0 ${(1 - interpolate(avance, [0, 0.12], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })) * 100}% 0 0)`,
          }}
        >
          {linea(
            {
              color: sobreClaro ? "#f3efe4" : "#12110c", textAlign: "left", lineHeight: 1.2,
              textTransform: "uppercase", fontWeight: Math.max(piel.pesoTitular, 700),
            },
            (w) => (
              /*
                Calado de imprenta: la palabra sale en el color del PAPEL sobre la tinta
                plana. Sin caja. La primera versión le ponía un recuadro del color del papel a
                cada palabra marcada, y una marca de cinco palabras salía como cinco recuadros
                con hueco entre ellos — que es el mismo error que ya se había corregido en el
                subtítulo viejo: se lee como cinco fallos, no como un énfasis.
              */
              <span style={{ color: sobreClaro ? piel.soporte : PALETA.texto, fontWeight: 900 }}>
                {w.texto}
              </span>
            ),
          )}
        </div>
      );

    // ---------------------------------------------------------- pantalla: subtítulo de video
    default:
      return (
        <div style={{ display: "flex", justifyContent: "center" }}>
          <div
            style={{
              display: "inline-block", backgroundColor: "rgba(8,8,11,0.82)", borderRadius: 14,
              padding: "16px 28px", maxWidth: "100%",
            }}
          >
            {linea({ textAlign: "center", lineHeight: 1.26 }, (w) => (
              <span style={{ position: "relative", display: "inline-block", color: acento, fontWeight: 900 }}>
                {w.texto}
                <span
                  style={{
                    position: "absolute", left: 0, bottom: -4, height: 4, backgroundColor: acento,
                    width: `${trazo * 100}%`,
                  }}
                />
              </span>
            ))}
          </div>
        </div>
      );
  }
};
