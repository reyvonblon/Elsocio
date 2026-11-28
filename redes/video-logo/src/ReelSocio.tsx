import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { FUENTE } from "./comun";
import { FUENTE_UI, PALETA, Pildora, SEGURO } from "./objetos/piezas";
import { ACENTO_NICHO, ACENTO_POR_DEFECTO } from "./objetos/elector";
import { animar, salida } from "./socio/anim";
import { cromoDe, TarjetaCierre } from "./socio/cromo";
import { Vista } from "./socio/vistas";
import type { Anim, Bloque, Plan, Ve } from "./socio/tipos";
import { PLAN_POR_DEFECTO } from "./socio/tipos";
import { GUIONES } from "./socio/guiones";

/**
 * EL MOTOR DE REELS DE EL SOCIO.
 *
 * Reemplaza a `ReelObjetos` como motor de la vía automática. Dos cosas lo separan de él, y son
 * exactamente las dos quejas de Raymond del 2026-11-28:
 *
 *   «todos los reels salen iguales (solo cambia el nicho)»
 *      -> La variación ya no está indexada por nicho. Está en `plan` (los seis ejes de la
 *         skill `reel-del-socio`), que decide el cromo, el ritmo, dónde va el subtítulo, qué
 *         clase de visual manda y cómo cierra. Dos reels del mismo nicho con planes distintos
 *         no se parecen; dos reels de nichos distintos con el mismo plan SÍ se parecerían, y
 *         por eso `reels_log.md` y el planificador impiden repetir la combinación.
 *
 *   «la animación no coincide con lo que dice la voz»
 *      -> Cada frase viaja con su visual y su verbo de animación escritos a mano junto a ella
 *         (`Bloque = {voz, ve, anim, marca}`). No hay expresiones regulares adivinando el
 *         objeto a partir de las palabras, que era lo que ponía una lista de precios sobre
 *         "el pedido se cae ahí, no en el precio".
 *
 * El tiempo lo sigue mandando la voz: `voice_engine.py` mide la locución real y devuelve
 * `tiemposBloques` / `tiempoCierre` / `duracionFrames`. Cada bloque dura lo que dura su frase.
 */

const FPS = 30;
const CIERRE_SEG = 2.4;

export type PropsSocio = {
  /**
   * Atajo para probar: el nombre de un guion de `socio/guiones.ts` ("b2b", "primera",
   * "demo"). Evita tener que pasar el guion entero por la línea de comandos cada vez que se
   * revisa una hoja de contacto.
   */
  clave?: string;
  /** El plan: los seis ejes + formato y público. Lo elige `scripts/reel_plan.py`. */
  plan?: Plan;
  /** Las frases, en el orden en que se oyen. `voice_engine` lee estas tres claves. */
  gancho?: string;
  bloques?: string[];
  cierre?: string;
  /** Lo que se ve y cómo se mueve, UNO POR FRASE (gancho + bloques + cierre). */
  visuales?: Ve[];
  animaciones?: Anim[];
  marcas?: (string | undefined)[];
  /** Texto de la tarjeta final. Sin "link en bio". */
  remate?: string;
  nicho?: string;
  numero?: number;
  /** Lo que devuelve `voice_engine.py --reel-props`. */
  tiemposBloques?: number[];
  tiempoCierre?: number;
  duracionFrames?: number;
  /** Duraciones por frase, para pruebas sin voz. */
  tiempos?: number[];
};

// ------------------------------------------------------------------ guion

/** Reconstruye los bloques [voz]->[se ve]->[animación] desde los props planos del pipeline. */
/** Si vino `clave`, se arma el props completo desde el guion guardado. */
export const resolver = (p: PropsSocio): PropsSocio => {
  const g = p.clave ? GUIONES[p.clave] : undefined;
  if (!g) return p;
  // Con `clave` manda el guion ENTERO, no se mezcla con los defaultProps de la composición:
  // Remotion funde `--props` con `defaultProps`, y así el plan del guion de prueba se perdía
  // bajo el plan por defecto — los tres formatos salían con el cromo del primero.
  return {
    ...p,
    plan: g.plan,
    nicho: g.nicho,
    numero: g.numero,
    remate: g.remate,
    gancho: g.bloques[0].voz,
    bloques: g.bloques.slice(1, -1).map((b) => b.voz),
    cierre: g.bloques[g.bloques.length - 1].voz,
    visuales: g.bloques.map((b) => b.ve),
    animaciones: g.bloques.map((b) => b.anim),
    marcas: g.bloques.map((b) => b.marca),
  };
};

export const bloquesDe = (p: PropsSocio): Bloque[] => {
  const frases = [p.gancho ?? "", ...(p.bloques ?? []), p.cierre ?? ""].map((f) => (f ?? "").trim());
  const vivas = frases.filter(Boolean).length ? frases : ["El Socio"];
  return vivas.map((voz, i) => ({
    voz,
    // Sin visual escrito no se inventa uno: se muestra la propia frase en grande. Es honesto
    // y además se nota al revisar, que es justo lo que no pasaba cuando el elector adivinaba.
    ve: p.visuales?.[i] ?? { k: "palabra", texto: voz.replace(/[.,;:]$/, "") },
    anim: p.animaciones?.[i] ?? "entra",
    marca: p.marcas?.[i],
  }));
};

/** Duración estimada de una frase cuando todavía no hay voz medida. */
const duracionFrase = (t: string, ritmo: string): number => {
  const base = t.trim().split(/\s+/).length * 0.34 + 0.45;
  const factor = ritmo === "rapido" ? 0.82 : ritmo === "pausado" ? 1.16 : 1;
  return Math.min(4.2, Math.max(1.3, base * factor));
};

/** La voz manda: inicios medidos sobre el audio real -> duraciones por bloque. */
const tiemposDeVoz = (p: PropsSocio): number[] | undefined => {
  if (p.tiempos?.length) return p.tiempos;
  if (!p.tiemposBloques?.length || p.tiempoCierre === undefined || !p.duracionFrames) return undefined;
  const inicios = [0, ...p.tiemposBloques, p.tiempoCierre];
  const total = p.duracionFrames / FPS;
  return inicios.map((t, i) => Math.max(0.6, (i + 1 < inicios.length ? inicios[i + 1] : total) - t));
};

const linea = (bloques: Bloque[], ritmo: string, tiempos?: number[]) => {
  const tramos: { inicio: number; fin: number; i: number }[] = [];
  let t = 0;
  bloques.forEach((b, k) => {
    const d = tiempos?.[k] ?? duracionFrase(b.voz, ritmo);
    tramos.push({ inicio: t, fin: t + d, i: k });
    t += d;
  });
  return { tramos, fin: t };
};

export const duracionSocio = (crudo: PropsSocio): number => {
  const p = resolver(crudo);
  const plan = p.plan ?? PLAN_POR_DEFECTO;
  return Math.round((linea(bloquesDe(p), plan.ritmo, tiemposDeVoz(p)).fin + CIERRE_SEG) * FPS);
};

// ------------------------------------------------------------------ subtítulo

/** Compara sin acentos ni puntuación: "pedido," y "PEDIDO" son la misma palabra. */
const pelar = (s: string): string =>
  s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9\u00f1]/g, "");

/**
 * Dónde empieza y acaba el tramo marcado, como TRAMO CONTIGUO de palabras.
 *
 * Marcar por conjunto de palabras (la primera versión) resaltaba cada "de" y cada "problema"
 * de la línea en cuanto la marca contenía una de esas palabras: en pantalla se leía como un
 * resaltador roto. Se busca la secuencia exacta; si no aparece, no se marca nada — mejor sin
 * énfasis que con el énfasis en el sitio equivocado.
 */
const tramoMarcado = (palabras: string[], marca?: string): [number, number] => {
  const busca = (marca ?? "").split(/\s+/).filter(Boolean).map(pelar).filter(Boolean);
  if (!busca.length) return [-1, -1];
  const peladas = palabras.map(pelar);
  for (let i = 0; i + busca.length <= peladas.length; i++) {
    if (busca.every((b, j) => peladas[i + j] === b)) return [i, i + busca.length];
  }
  return [-1, -1];
};

/**
 * El subtítulo, con la palabra marcada por el guion en caja de acento.
 *
 * El karaoke anterior repartía el tiempo del bloque entre las palabras por partes iguales, y
 * acababa resaltando "en", "por", "la", "lo" — en las hojas de contacto se veía como un
 * error de render, no como un énfasis. Aquí el énfasis lo decide quien escribe el bloque
 * (`marca`), y el avance de la voz se muestra con un trazo que recorre la línea en proporción
 * a los CARACTERES, que se parece bastante más a cómo suena.
 */
const Subtitulo: React.FC<{ bloque: Bloque; avance: number; tam: number; acento: string }> = ({
  bloque, avance, tam, acento,
}) => {
  const palabras = bloque.voz.split(/\s+/);
  const marcado = tramoMarcado(palabras, bloque.marca);
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 18 }}>
      {/*
        El tramo marcado va en UNA caja, no una por palabra: tres recuadros seguidos con
        hueco entre ellos se leen como tres errores, no como un énfasis.
      */}
      <div
        style={{
          fontSize: tam, fontWeight: 700, lineHeight: 1.34, textAlign: "center",
          color: PALETA.texto, wordSpacing: `${tam * 0.06}px`,
        }}
      >
        {marcado[0] > 0 && <span>{palabras.slice(0, marcado[0]).join(" ")} </span>}
        {marcado[0] >= 0 && (
          <span
            style={{
              fontWeight: 900, color: "#14110a", backgroundColor: acento,
              padding: "3px 14px", borderRadius: 6, boxDecorationBreak: "clone",
              WebkitBoxDecorationBreak: "clone",
            }}
          >
            {palabras.slice(marcado[0], marcado[1]).join(" ")}
          </span>
        )}
        {marcado[0] < 0 ? (
          <span>{palabras.join(" ")}</span>
        ) : (
          marcado[1] < palabras.length && <span> {palabras.slice(marcado[1]).join(" ")}</span>
        )}
      </div>
      <div style={{ width: 420, height: 3, backgroundColor: PALETA.linea, borderRadius: 2, overflow: "hidden" }}>
        <div style={{ width: `${Math.min(1, Math.max(0, avance)) * 100}%`, height: "100%", backgroundColor: acento }} />
      </div>
    </div>
  );
};

// ------------------------------------------------------------------ el cuadro

export const CuadroSocio: React.FC<PropsSocio & { frame: number }> = (crudo) => {
  const { frame } = crudo;
  const props = resolver(crudo);
  const plan = props.plan ?? PLAN_POR_DEFECTO;
  const acento = ACENTO_NICHO[(props.nicho ?? "").trim()] ?? ACENTO_POR_DEFECTO;
  const cromo = cromoDe(plan, acento);
  const bloques = bloquesDe(props);
  const { tramos, fin } = linea(bloques, plan.ritmo, tiemposDeVoz(props));

  const seg = frame / FPS;
  const tramo = tramos.find((t) => seg >= t.inicio && seg < t.fin) ?? tramos[tramos.length - 1];
  const bloque = bloques[tramo.i];
  const enCierre = seg >= fin;

  const t = (seg - tramo.inicio) / Math.max(0.1, tramo.fin - tramo.inicio);
  const { estilo, revelado, trazo } = animar(bloque.anim, t);
  const vis = interpolate(seg, [fin, fin + 0.45], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ backgroundColor: PALETA.fondo, fontFamily: FUENTE, overflow: "hidden" }}>
      <AbsoluteFill>{cromo.fondo}</AbsoluteFill>

      {!enCierre && (
        <>
          {/* rótulo del formato y arroba: cambian con el visual dominante, no son siempre "EP.xx/60" */}
          <div
            style={{
              position: "absolute", top: SEGURO.arriba - 96, left: 64, right: 64,
              display: "flex", justifyContent: "space-between",
              fontFamily: FUENTE_UI, fontSize: 26, letterSpacing: "0.12em", color: PALETA.textoApagado,
            }}
          >
            <span>
              <span style={{ color: acento }}>●</span>{" "}
              {cromo.rotulo === "EP" ? `EP.${String(props.numero ?? 1).padStart(2, "0")}/60` : cromo.rotulo}
            </span>
            <span>@elsociotuia</span>
          </div>

          {cromo.subtitulo === "arriba" && (
            <div style={{ position: "absolute", top: SEGURO.arriba, left: 80, right: 80 }}>
              <Subtitulo bloque={bloque} avance={t} tam={cromo.tamSubtitulo} acento={acento} />
            </div>
          )}

          {/*
            Lo que se ve: UNA vista por frase, con su propio verbo de animación.
            Van DOS divs a propósito. El de fuera centra (translate -50%) y el de dentro anima.
            Juntos en uno solo, el `translate` del verbo `entra` pisaba al del centrado y la
            vista se iba al borde derecho del cuadro.
          */}
          <div
            style={{
              position: "absolute", left: "50%", top: cromo.centroY,
              translate: "-50% -50%",
            }}
          >
            <div
              style={{
                display: "flex", flexDirection: "column", alignItems: "center", gap: 44,
                ...estilo,
                ...salida(plan.ritmo, t),
              }}
            >
              <Vista ve={bloque.ve} acento={acento} revelado={revelado} trazo={trazo} />
              {"etiqueta" in bloque.ve && bloque.ve.etiqueta && <Pildora texto={bloque.ve.etiqueta} color={acento} />}
            </div>
          </div>

          {cromo.subtitulo === "abajo" && (
            <div style={{ position: "absolute", bottom: SEGURO.abajo, left: 80, right: 80 }}>
              <Subtitulo bloque={bloque} avance={t} tam={cromo.tamSubtitulo} acento={acento} />
            </div>
          )}

          {/*
            En el visual "tipografia" la palabra gigante ES el mensaje, pero en Instagram
            mucha gente lo ve en silencio: debajo va la frase completa en pequeño, que no
            compite con la palabra y deja el reel legible sin sonido. Encima, la barra de
            avance por bloques, que sustituye al subtítulo grande.
          */}
          {cromo.subtitulo === "ninguno" && (
            <div
              style={{
                position: "absolute", bottom: SEGURO.abajo + 24, left: 110, right: 110,
                textAlign: "center", fontFamily: FUENTE_UI, fontSize: 32, lineHeight: 1.35,
                color: PALETA.textoApagado,
              }}
            >
              {bloque.voz}
            </div>
          )}
          {cromo.subtitulo === "ninguno" && (
            <div style={{ position: "absolute", bottom: SEGURO.abajo - 40, left: 90, right: 90, display: "flex", gap: 10 }}>
              {tramos.map((tr) => (
                <div
                  key={tr.i}
                  style={{
                    flex: 1, height: 5, borderRadius: 3,
                    backgroundColor: tr.i < tramo.i ? acento : tr.i === tramo.i ? acento : PALETA.linea,
                    opacity: tr.i === tramo.i ? 1 : tr.i < tramo.i ? 0.5 : 0.35,
                  }}
                />
              ))}
            </div>
          )}
        </>
      )}

      {enCierre && (
        <AbsoluteFill style={{ display: "flex", alignItems: "center", justifyContent: "center" }}>
          <TarjetaCierre
            tipo={plan.cierre}
            remate={props.remate ?? "El Socio consigue el cliente. Tú haces el trabajo."}
            acento={acento}
            vis={vis}
          />
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};

export const ReelSocio: React.FC<PropsSocio> = (props) => {
  const frame = useCurrentFrame();
  return <CuadroSocio frame={frame} {...props} />;
};

/**
 * Hoja de contacto: todas las escenas del reel en una sola imagen, en 25 s en vez de los
 * 13-20 min que cuesta un render en este Mac. Es donde se ve de un vistazo si una escena no
 * coincide con su frase o si dos reels están saliendo iguales.
 */
export const ContactoSocio: React.FC<PropsSocio> = (crudo) => {
  const props = resolver(crudo);
  const plan = props.plan ?? PLAN_POR_DEFECTO;
  const bloques = bloquesDe(props);
  const { tramos } = linea(bloques, plan.ritmo, tiemposDeVoz(props));
  const esc = 1 / 4;
  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#000",
        display: "grid",
        gridTemplateColumns: "repeat(4, 270px)",
        gridAutoRows: "480px",
        alignContent: "flex-start",
      }}
    >
      {tramos.map((tr) => (
        <div key={tr.i} style={{ position: "relative", overflow: "hidden", outline: "2px solid #22222a" }}>
          {/*
            `transform: scale()` y no la propiedad `scale`: transform crea bloque contenedor
            para los `position: absolute` de dentro. Con la propiedad suelta, los AbsoluteFill
            del cuadro se anclaban a la CELDA (270 px) en vez de al lienzo de 1080, y la hoja
            salía recortada por la derecha.
          */}
          <div style={{ position: "absolute", width: 1080, height: 1920, transform: `scale(${esc})`, transformOrigin: "top left" }}>
            <CuadroSocio frame={Math.round((tr.inicio + (tr.fin - tr.inicio) * 0.78) * FPS)} {...props} />
          </div>
        </div>
      ))}
    </AbsoluteFill>
  );
};

/** Alto de la hoja de contacto: solo las filas que hacen falta, sin medio lienzo en negro. */
export const altoContacto = (crudo: PropsSocio): number => {
  const p = resolver(crudo);
  return Math.max(480, Math.ceil(bloquesDe(p).length / 4) * 480);
};
