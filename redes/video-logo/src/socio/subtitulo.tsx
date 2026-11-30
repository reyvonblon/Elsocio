import React from "react";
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
};

type Partes = { antes: string; marca: string; despues: string; hayMarca: boolean };

const partir = (bloque: Bloque): Partes => {
  const palabras = bloque.voz.split(/\s+/);
  const [i, j] = tramoMarcado(palabras, bloque.marca);
  if (i < 0) return { antes: bloque.voz, marca: "", despues: "", hayMarca: false };
  return {
    antes: palabras.slice(0, i).join(" "),
    marca: palabras.slice(i, j).join(" "),
    despues: palabras.slice(j).join(" "),
    hayMarca: true,
  };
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
  const { bloque, avance, tam, acento, piel, indice, total, sobreClaro } = p;
  const tinta = sobreClaro ? piel.tinta : PALETA.texto;
  const suave = sobreClaro ? piel.tintaSuave : PALETA.textoApagado;
  const { antes, marca, despues, hayMarca } = partir(bloque);
  const base: React.CSSProperties = {
    fontFamily: piel.fuente,
    fontSize: tam,
    fontWeight: Math.min(700, piel.pesoTitular),
    fontStyle: piel.cursiva ? "italic" : "normal",
    lineHeight: 1.3,
    color: tinta,
  };
  const semilla = bloque.voz.length * 37 + indice * 11;

  switch (piel.subtitulo) {
    // ---------------------------------------------------------- papel: el lápiz por debajo
    case "subrayado":
      return (
        <div style={{ ...base, textAlign: "left", lineHeight: 1.42 }}>
          {antes && <span>{antes} </span>}
          {hayMarca && (
            <span style={{ position: "relative", display: "inline-block" }}>
              {marca}
              <span style={{ position: "absolute", left: 0, right: 0, top: "100%", marginTop: 2 }}>
                <TrazoSobreTexto ancho={marca.length * tam * 0.5} color={acento} grosor={5} semilla={semilla} avance={avance * 2} />
              </span>
            </span>
          )}
          {despues && <span> {despues}</span>}
        </div>
      );

    // ---------------------------------------------------------- bloc: rodeado a mano
    case "circulo": {
      const w = Math.max(60, marca.length * tam * 0.52);
      const h = tam * 1.7;
      return (
        <div style={{ ...base, textAlign: "left", lineHeight: 1.55 }}>
          {antes && <span>{antes} </span>}
          {hayMarca && (
            <span style={{ position: "relative", display: "inline-block" }}>
              {marca}
              <svg
                width={w + 34} height={h + 18} viewBox={`0 0 ${w + 34} ${h + 18}`}
                style={{ position: "absolute", left: -17, top: -9, overflow: "visible", pointerEvents: "none" }}
              >
                {/* una elipse a pulso: el gesto de quien rodea algo en una hoja, no un borde */}
                <path
                  d={aMano(
                    Array.from({ length: 15 }, (_, k) => {
                      const a = (k / 14) * Math.PI * 2.08 - 0.25;
                      return [(w + 34) / 2 + Math.cos(a) * ((w + 30) / 2), (h + 18) / 2 + Math.sin(a) * ((h + 10) / 2)] as [number, number];
                    }),
                    semilla, 3.2,
                  )}
                  fill="none" stroke={acento} strokeWidth={5} strokeLinecap="round"
                  style={{ clipPath: `inset(0 ${(1 - Math.min(1, avance * 1.8)) * 100}% 0 0)` }}
                />
              </svg>
            </span>
          )}
          {despues && <span> {despues}</span>}
        </div>
      );
    }

    // ---------------------------------------------------------- revista: filete y cursiva
    case "sumario":
      return (
        <div style={{ textAlign: "left" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 18, marginBottom: 18 }}>
            <div style={{ width: 64, height: 2, backgroundColor: acento }} />
            <span style={{ fontFamily: piel.fuenteUI, fontSize: tam * 0.46, color: suave, letterSpacing: "0.06em" }}>
              {String(indice + 1).padStart(2, "0")} / {String(total).padStart(2, "0")}
            </span>
          </div>
          <div style={{ ...base, lineHeight: 1.22 }}>
            {antes && <span>{antes} </span>}
            {hayMarca && <em style={{ fontStyle: "italic", color: acento }}>{marca}</em>}
            {despues && <span> {despues}</span>}
          </div>
        </div>
      );

    // ---------------------------------------------------------- libro: la marca en REDONDA
    case "cita":
      return (
        <div style={{ ...base, fontStyle: "italic", textAlign: "center", lineHeight: 1.44, letterSpacing: "0.005em" }}>
          {antes && <span>{antes} </span>}
          {/* el énfasis clásico de imprenta: dentro de una cursiva, lo que resalta es la
              redonda. Sin caja, sin color, sin negrita. */}
          {hayMarca && <span style={{ fontStyle: "normal", fontWeight: 700 }}>{marca}</span>}
          {despues && <span> {despues}</span>}
        </div>
      );

    // ---------------------------------------------------------- especificación: franja e índice
    case "barra":
      return (
        <div style={{ borderTop: `1px solid ${suave}66`, borderBottom: `1px solid ${suave}33`, padding: "20px 0 16px" }}>
          <div style={{ display: "flex", gap: 24, alignItems: "flex-start" }}>
            <span style={{ fontFamily: piel.fuenteUI, fontSize: tam * 0.5, color: acento, paddingTop: 6, minWidth: 74 }}>
              {String(indice + 1).padStart(2, "0")}
            </span>
            <div style={{ ...base, flex: 1, textAlign: "left", lineHeight: 1.26 }}>
              {antes && <span>{antes} </span>}
              {hayMarca && <span style={{ fontWeight: 900, color: acento }}>{marca}</span>}
              {despues && <span> {despues}</span>}
            </div>
          </div>
          <div style={{ display: "flex", gap: 5, marginTop: 18 }}>
            {Array.from({ length: total }, (_, k) => (
              <div key={k} style={{ flex: 1, height: 3, backgroundColor: k <= indice ? acento : `${suave}55` }} />
            ))}
          </div>
        </div>
      );

    // ---------------------------------------------------------- mito: corregido encima
    case "tachado":
      return (
        <div style={{ ...base, textAlign: "left", lineHeight: 1.38 }}>
          {antes && <span>{antes} </span>}
          {hayMarca && (
            <span style={{ position: "relative", display: "inline-block", opacity: 0.74 }}>
              {marca}
              <span style={{ position: "absolute", left: -6, right: -6, top: "50%", marginTop: -3 }}>
                <TrazoSobreTexto ancho={marca.length * tam * 0.5} color={PALETA.marca} grosor={6} semilla={semilla} avance={avance * 2.2} />
              </span>
            </span>
          )}
          {despues && <span> {despues}</span>}
        </div>
      );

    // ---------------------------------------------------------- cartel: tinta plana, calado
    case "banda":
      return (
        <div style={{ display: "inline-block", backgroundColor: acento, padding: "18px 26px" }}>
          <div style={{ ...base, color: sobreClaro ? "#f3efe4" : "#12110c", textAlign: "left", lineHeight: 1.18, textTransform: "uppercase", fontWeight: Math.max(piel.pesoTitular, 700) }}>
            {antes && <span>{antes} </span>}
            {/* calado: la marca se abre en el bloque de tinta y deja ver el papel */}
            {hayMarca && (
              <span style={{ backgroundColor: sobreClaro ? piel.soporte : PALETA.fondo, color: sobreClaro ? piel.tinta : PALETA.texto, padding: "0 10px" }}>
                {marca}
              </span>
            )}
            {despues && <span> {despues}</span>}
          </div>
        </div>
      );

    // ---------------------------------------------------------- pantalla: subtítulo de video
    default:
      return (
        <div style={{ display: "flex", justifyContent: "center" }}>
          <div
            style={{
              display: "inline-block", backgroundColor: "rgba(8,8,11,0.82)", borderRadius: 14,
              padding: "16px 28px", backdropFilter: "blur(2px)", maxWidth: "100%",
            }}
          >
            <div style={{ ...base, textAlign: "center", lineHeight: 1.24 }}>
              {antes && <span>{antes} </span>}
              {hayMarca && (
                <span
                  style={{
                    position: "relative", display: "inline-block", color: acento, fontWeight: 900,
                    boxShadow: `inset 0 -${Math.round(tam * 0.1)}px 0 0 ${acento}44`,
                  }}
                >
                  {marca}
                  <span
                    style={{
                      position: "absolute", left: 0, bottom: -4, height: 4, backgroundColor: acento,
                      width: `${Math.min(1, avance * 1.6) * 100}%`,
                    }}
                  />
                </span>
              )}
              {despues && <span> {despues}</span>}
            </div>
          </div>
        </div>
      );
  }
};
