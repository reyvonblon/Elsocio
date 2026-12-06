import React from "react";
import { AbsoluteFill } from "remotion";
import { CuadroLateral, CAPITULOS_LAT } from "./ReelLateral";

/**
 * Hoja de contacto: seis momentos del capítulo en una sola imagen fija.
 *
 * Por qué existe: un render completo cuesta 11 minutos en este Mac, y el encuadre se corrige a
 * base de mirarlo. Con esto una iteración cuesta 25 segundos y se ven los seis planos juntos,
 * que además es la única forma de notar si dos planos quedaron iguales.
 *
 *     npx remotion still ContactoLateral hoja.png --props='{"capitulo":"taller"}'
 */

const FPS = 30;

/** Un fotograma representativo por plano: a mitad de la primera frase que lo usa. */
const momentos = (capitulo: string): { frame: number; etiqueta: string }[] => {
  const cap = CAPITULOS_LAT[capitulo];
  const dur = (texto: string) => Math.min(3.4, Math.max(1.5, texto.trim().split(/\s+/).length * 0.34 + 0.45));
  const puntos: { frame: number; etiqueta: string }[] = [];
  let t = 0;
  const vistos = new Set<number>();
  cap.frases.forEach((f) => {
    const d = dur(f.texto);
    if (!vistos.has(f.plano)) {
      vistos.add(f.plano);
      puntos.push({ frame: Math.round((t + d * 0.55) * FPS), etiqueta: `plano ${f.plano} · x${cap.planos[f.plano].escala}` });
    }
    t += d;
  });
  return puntos;
};

/**
 * `frames` fuerza qué fotogramas mirar. Con fotogramas seguidos del mismo plano se revisa la
 * ACTUACIÓN (cabeza, manos, boca); sin él, se revisa el storyboard (un plano por celda).
 */
export const ContactoLateral: React.FC<{ capitulo?: string; frames?: number[] }> = ({ capitulo = "taller", frames }) => {
  const puntos = frames?.length
    ? frames.map((f) => ({ frame: f, etiqueta: `f${f}` }))
    : momentos(capitulo);
  const cols = 3;
  const filas = Math.ceil(puntos.length / cols);
  // cada celda es el cuadro completo (1080x1920) reducido para que quepan 3 por fila
  const escala = 1 / cols;

  return (
    <AbsoluteFill style={{ backgroundColor: "#0b0a0c", display: "flex", flexWrap: "wrap", alignContent: "flex-start" }}>
      {puntos.map((p, k) => (
        <div
          key={k}
          style={{
            position: "relative",
            width: 1080 * escala,
            height: 1920 * escala,
            overflow: "hidden",
            outline: "2px solid #2a2630",
          }}
        >
          <div style={{ width: 1080, height: 1920, transform: `scale(${escala})`, transformOrigin: "top left" }}>
            <CuadroLateral frame={p.frame} capitulo={capitulo} />
          </div>
          <div
            style={{
              position: "absolute",
              left: 8,
              top: 8,
              padding: "4px 10px",
              backgroundColor: "rgba(0,0,0,0.72)",
              color: "#d4c7a6",
              fontSize: 18,
              fontWeight: 800,
              fontFamily: "monospace",
            }}
          >
            {p.etiqueta} · f{p.frame}
          </div>
        </div>
      ))}
      <div style={{ height: filas * 0 }} />
    </AbsoluteFill>
  );
};
