import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { FUENTE } from "./comun";
import { aFranjas, type Rejilla, type Sprite } from "./pixel/lienzo";
import { dibujarLateral, lienzo, type Actuante, type CamaraLat } from "./pixel/lateral";
import { DECORADOS, TALLER_LAT } from "./pixel/decorados";
import { clienteAnimado, respiracion, socioAnimado, type Pose } from "./pixel/anim";
import { BOLSA, FICHA, PRENDA } from "./pixel/sprites";

/**
 * EL FORMATO: capítulo en pixel art de VISTA LATERAL.
 *
 * Reemplaza a `ReelPixel` (isométrico), que murió por dos razones medidas el 2026-11-28:
 * los personajes se pintaban por encima de los muebles (el pintor ordenaba por la esquina
 * trasera, y con muebles de tamaños distintos eso está mal por construcción), y acercarse
 * revelaba que el cuarto era una maqueta, así que el sujeto nunca llegaba a ser grande.
 *
 * Lo que manda aquí, y no se negocia por capítulo:
 *  - Línea de suelo fija (`Y_PISO`): todos los capítulos comparten horizonte, así la serie se
 *    ve como una serie y no como piezas sueltas.
 *  - Zoom ENTERO y solo en el corte; dentro del plano la cámara se desplaza. Un zoom continuo
 *    deforma el píxel, y el píxel deformado es lo que delata un pixel art falso.
 *  - La cámara nunca se detiene (§15 regla 1) y hay cuatro capas con paralaje, así que aunque
 *    nadie camine la pantalla entera está cambiando.
 *  - El badge del nicho vive ARRIBA, en la cabecera del capítulo. Nunca junto al logo: pegado
 *    a "EL SOCIO" convertía la marca en "Confecciones El Socio".
 */

const K = 2;
const LOGICO_W = 135 * K;
const LOGICO_H = 240 * K;
const FPS = 30;

/**
 * Dónde cae la línea del suelo, en celdas del lienzo (de 480). A 388 el decorado de 120 de
 * alto llena el cuadro de arriba abajo con el plano general, y deja justo la franja de piso
 * que necesita el subtítulo. Es la constante que amarra la serie: todos los capítulos
 * comparten horizonte.
 */
const Y_PISO = 388

/**
 * Las cuatro distancias del formato. Enteras, y nada entre medias: un zoom fraccionario
 * deforma el píxel y es lo que delata un pixel art falso.
 *
 * El general va a x2 y no a x3 porque a x3 solo caben 90 unidades de mundo — el gancho, que es
 * el plano que decide si alguien se queda, salía mirando una pared vacía.
 */
const PLANO_GENERAL = 2;
const PLANO_MEDIO = 4;
const PLANO_SIGUE = 5;
const PLANO_CERCA = 6;

// ---------------------------------------------------------------- tipos del guion

type Quien = "socio" | "cliente";

/** "En este momento, este actor está en esta x del mundo, haciendo esto". Entre llaves se interpola. */
type Llave = {
  /** Momento en FRASES (2 = al empezar la frase 3; 2.5 = a mitad). Sigue a la locución real. */
  f?: number;
  /** Momento en segundos absolutos, para lo que no depende de lo que se dice. */
  t?: number;
  x: number;
  pose?: Pose;
};

type Actor = {
  quien: Quien;
  x?: number;
  llaves?: Llave[];
  recolor?: Record<string, string>;
  espejo?: boolean;
  desfase?: number;
};

type Pieza = {
  sprite: Sprite;
  llaves?: Llave[];
  x?: number;
  /** Altura sobre el suelo, en unidades de mundo (0 = en el piso). */
  y?: number;
  desdeF?: number;
  hastaF?: number;
};

/** Un plano es un travelling: de qué x a qué x, a qué distancia. Nunca estático. */
type Plano = { x0: number; x1: number; escala: number };

type Frase = { texto: string; plano: number; voz?: Quien };

export type CapituloLat = {
  titulo: string;
  numero: number;
  badge: string;
  decorado: string;
  actores: Actor[];
  piezas?: Pieza[];
  planos: Plano[];
  frases: Frase[];
};

// ---------------------------------------------------------------- capítulo 03: el taller

const CAP_TALLER: CapituloLat = {
  titulo: "El lote que volvió",
  numero: 3,
  badge: "CONFECCIÓN",
  decorado: "taller",
  actores: [
    {
      quien: "cliente",
      recolor: { A: "#6b7f5e", a: "#53634a" },
      // entra POR LA PUERTA (x=210) y llega al otro lado de la mesa de corte
      llaves: [
        { f: 0, x: 206, pose: "camina" },
        { f: 1.7, x: 112, pose: "camina" },
        { f: 2, x: 106, pose: "carga" },
        { f: 3.2, x: 104, pose: "carga" },
        { f: 3.6, x: 104, pose: "quieto" },
        { f: 9, x: 104, pose: "quieto" },
      ],
      espejo: true,
    },
    {
      quien: "socio",
      desfase: 11,
      // al lado izquierdo de la mesa; niega cuando ve la prenda y se acerca a la ficha
      llaves: [
        { f: 0, x: 62, pose: "quieto" },
        { f: 2.1, x: 62, pose: "quieto" },
        { f: 2.4, x: 62, pose: "niega" },
        { f: 3.4, x: 62, pose: "quieto" },
        { f: 5, x: 68, pose: "camina" },
        { f: 5.6, x: 68, pose: "quieto" },
        { f: 9, x: 68, pose: "quieto" },
      ],
    },
  ],
  piezas: [
    // la bolsa viaja con el cliente y queda en el piso junto a la mesa
    {
      sprite: BOLSA,
      llaves: [
        { f: 0, x: 200 },
        { f: 1.7, x: 106 },
        { f: 2, x: 100 },
        { f: 3.2, x: 98 },
        { f: 3.5, x: 94 },
        { f: 9, x: 94 },
      ],
      y: 0,
    },
    // la prenda mal cosida, sobre la tapa de la mesa (y=21)
    { sprite: PRENDA, x: 84, y: 21, desdeF: 3.2, hastaF: 5.0 },
    // y la ficha técnica la reemplaza: es el objeto que resuelve el capítulo
    { sprite: FICHA, x: 84, y: 21, desdeF: 5.0 },
  ],
  planos: [
    // 0 general: el taller completo, con el cliente entrando por la puerta del fondo
    { x0: 104, x1: 118, escala: PLANO_GENERAL },
    // 1 seguimiento: la cámara lo acompaña cruzando el taller, de derecha a izquierda
    { x0: 144, x1: 106, escala: PLANO_SIGUE },
    // 2 primer plano del Socio: ocupa medio cuadro
    { x0: 66, x1: 61, escala: PLANO_CERCA },
    // 3 medio sobre la mesa: los dos flanqueándola, con la prenda mal cosida en medio
    { x0: 90, x1: 82, escala: PLANO_MEDIO },
    // 4 el lote devuelto: la torre de cajas (120-158)
    { x0: 132, x1: 142, escala: PLANO_MEDIO },
    // 5 cerca de la mesa: entra la ficha (x=84)
    { x0: 82, x1: 87, escala: PLANO_CERCA },
    // 6 general de cierre: travelling largo por todo el taller
    { x0: 70, x1: 126, escala: PLANO_GENERAL },
  ],
  frases: [
    { texto: "Mandaste la muestra por WhatsApp.", plano: 0 },
    { texto: "Tres notas de voz y una foto borrosa.", plano: 1 },
    { texto: "El patronista no se equivocó. Lo que hizo fue adivinar.", plano: 2, voz: "socio" },
    { texto: "Y el lote salió dos centímetros corto.", plano: 3 },
    { texto: "Sesenta prendas. Otra vez.", plano: 4 },
    { texto: "Una ficha dice medidas, telas y costuras.", plano: 5, voz: "socio" },
    { texto: "El taller deja de adivinar.", plano: 6, voz: "socio" },
  ],
};

export const CAPITULOS_LAT: Record<string, CapituloLat> = { taller: CAP_TALLER };

// ---------------------------------------------------------------- línea de tiempo

const CIERRE_SEG = 2.1;

const duracionFrase = (texto: string): number => {
  const palabras = texto.trim().split(/\s+/).length;
  return Math.min(3.4, Math.max(1.5, palabras * 0.34 + 0.45));
};

type Tramo = { inicio: number; fin: number; frase: Frase };

const linea = (cap: CapituloLat, tiempos?: number[]): { tramos: Tramo[]; finFrases: number } => {
  const tramos: Tramo[] = [];
  let t = 0;
  cap.frases.forEach((frase, k) => {
    const d = tiempos?.[k] ?? duracionFrase(frase.texto);
    tramos.push({ inicio: t, fin: t + d, frase });
    t += d;
  });
  return { tramos, finFrases: t };
};

export const duracionLateral = (props: { capitulo?: string; tiempos?: number[] }): number => {
  const cap = CAPITULOS_LAT[props.capitulo ?? "taller"] ?? CAP_TALLER;
  return Math.round((linea(cap, props.tiempos).finFrases + CIERRE_SEG) * FPS);
};

const segundoDeFrase = (f: number, tramos: Tramo[]): number => {
  const k = Math.floor(f);
  if (k >= tramos.length) return tramos[tramos.length - 1].fin;
  const tr = tramos[Math.max(0, k)];
  return tr.inicio + (tr.fin - tr.inicio) * (f - k);
};

const resolver = (llaves: Llave[], tramos: Tramo[]): { t: number; x: number; pose: Pose }[] =>
  llaves.map((l) => ({
    t: l.f !== undefined ? segundoDeFrase(l.f, tramos) : (l.t ?? 0),
    x: l.x,
    pose: l.pose ?? "quieto",
  }));

const enTiempo = (ll: { t: number; x: number; pose: Pose }[], t: number): { x: number; pose: Pose } => {
  if (t <= ll[0].t) return ll[0];
  for (let k = 0; k < ll.length - 1; k++) {
    const a = ll[k];
    const b = ll[k + 1];
    if (t >= a.t && t < b.t) {
      const u = (t - a.t) / Math.max(0.01, b.t - a.t);
      return { x: a.x + (b.x - a.x) * u, pose: a.pose };
    }
  }
  return ll[ll.length - 1];
};

// ---------------------------------------------------------------- pintado

const construir = (cap: CapituloLat, cam: CamaraLat, frame: number, seg: number, tramos: Tramo[]): Rejilla => {
  const g = lienzo(LOGICO_W, LOGICO_H);
  const dec = DECORADOS[cap.decorado] ?? TALLER_LAT;

  const actuantes: Actuante[] = cap.actores.map((a) => {
    const pos = a.llaves ? enTiempo(resolver(a.llaves, tramos), seg) : { x: a.x ?? 0, pose: "quieto" as Pose };
    const base = a.quien === "socio" ? socioAnimado : clienteAnimado;
    const sprite = base({ habla: true, pose: pos.pose, frame: frame + (a.desfase ?? 0) });
    return {
      capa: "accion" as const,
      sprite: a.recolor ? { lineas: sprite.lineas, paleta: { ...sprite.paleta, ...a.recolor } } : sprite,
      x: pos.x,
      // la respiración va en el MUNDO, así escala con la cámara igual que el personaje
      y: respiracion(frame, a.desfase ?? 0) * 0.5,
      escala: 1,
      espejo: a.espejo,
    };
  });

  for (const p of cap.piezas ?? []) {
    const desde = p.desdeF === undefined ? -1 : segundoDeFrase(p.desdeF, tramos);
    const hasta = p.hastaF === undefined ? 1e9 : segundoDeFrase(p.hastaF, tramos);
    if (seg < desde || seg >= hasta) continue;
    const pos = p.llaves ? enTiempo(resolver(p.llaves, tramos), seg) : { x: p.x ?? 0, pose: "quieto" as Pose };
    actuantes.push({ capa: "accion", sprite: p.sprite, x: pos.x, y: p.y ?? 0, escala: 1 });
  }

  dibujarLateral(g, cam, dec, frame, actuantes);
  return g;
};

const Pixeles: React.FC<{ g: Rejilla }> = ({ g }) => {
  const franjas = aFranjas(g);
  return (
    <svg viewBox={`0 0 ${LOGICO_W} ${LOGICO_H}`} width="100%" height="100%" shapeRendering="crispEdges" style={{ display: "block" }}>
      {franjas.map((f, k) => (
        <rect key={k} x={f.x} y={f.y} width={f.w} height={1} fill={f.color} />
      ))}
    </svg>
  );
};

// ---------------------------------------------------------------- composición

/**
 * El cuadro, con el fotograma como PARÁMETRO en vez de leerlo del reloj de Remotion.
 * Así la hoja de contacto (`ContactoLateral`) puede pintar seis momentos del capítulo en una
 * sola imagen: iterar el encuadre cuesta 25 s en vez de los 11 min que cuesta un render.
 */
export const CuadroLateral: React.FC<{ frame: number; capitulo?: string; tiempos?: number[] }> = ({ frame, capitulo = "taller", tiempos }) => {
  const cap = CAPITULOS_LAT[capitulo] ?? CAP_TALLER;
  const { tramos, finFrases } = linea(cap, tiempos);
  const seg = frame / FPS;

  const actual = tramos.find((t) => seg >= t.inicio && seg < t.fin) ?? tramos[tramos.length - 1];
  const iPlano = actual.frase.plano;
  const plano = cap.planos[iPlano];

  // el plano abarca de su primera a su última frase: el travelling recorre ESO, no cada frase
  const delPlano = tramos.filter((t) => t.frase.plano === iPlano);
  const p0 = delPlano[0].inicio;
  const p1 = delPlano[delPlano.length - 1].fin;
  const bruto = Math.max(0, Math.min(1, (seg - p0) / Math.max(0.1, p1 - p0)));
  // suavizado: el travelling entra con energía y frena. Lineal, cada corte se siente mecánico.
  const avance = bruto < 0.5 ? 2 * bruto * bruto : 1 - (-2 * bruto + 2) ** 2 / 2;
  const cam: CamaraLat = {
    x: plano.x0 + (plano.x1 - plano.x0) * avance,
    yPiso: Y_PISO,
    escala: plano.escala,
  };

  const g = construir(cap, cam, frame, seg, tramos);

  const palabras = actual.frase.texto.split(/\s+/);
  const dur = actual.fin - actual.inicio;
  const sonando = Math.floor(((seg - actual.inicio) / dur) * palabras.length);

  const enCierre = seg >= finFrases;
  const tituloVisible = interpolate(seg, [0, 0.4, 2.4, 3.0], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const cierreVisible = interpolate(frame, [finFrases * FPS, finFrases * FPS + 12], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ backgroundColor: "#120f14", fontFamily: FUENTE, overflow: "hidden" }}>
      <AbsoluteFill style={{ opacity: enCierre ? 1 - cierreVisible * 0.93 : 1 }}>
        <Pixeles g={g} />
      </AbsoluteFill>

      {/* viñeta: cierra las esquinas y manda el ojo al centro. En pixel art va ENCIMA, porque
          el lienzo de píxeles no tiene degradados y sin esto el cuadro se ve plano. */}
      {!enCierre && (
        <AbsoluteFill
          style={{
            background:
              "radial-gradient(118% 62% at 50% 46%, rgba(0,0,0,0) 38%, rgba(0,0,0,0.28) 72%, rgba(0,0,0,0.62) 100%)",
            pointerEvents: "none",
          }}
        />
      )}

      {/* cabecera del capítulo: dentro de la zona segura de Reels (220 px arriba) */}
      <div style={{ position: "absolute", left: 0, right: 0, top: 252, textAlign: "center", opacity: tituloVisible }}>
        <div style={{ fontSize: 26, fontWeight: 800, letterSpacing: "0.38em", color: "#c8b48c" }}>
          CAPÍTULO {String(cap.numero).padStart(2, "0")} · {cap.badge}
        </div>
        <div
          style={{
            marginTop: 18,
            fontSize: 64,
            fontWeight: 900,
            letterSpacing: "-0.02em",
            color: "#f6efdf",
            textShadow: "0 4px 26px rgba(0,0,0,0.95)",
          }}
        >
          {cap.titulo}
        </div>
      </div>

      {/* subtítulo karaoke, por encima de la zona que tapa la interfaz de Instagram (380 px) */}
      {!enCierre && (
        <>
          <AbsoluteFill
            style={{
              background: "linear-gradient(to top, rgba(10,8,11,0) 18%, rgba(10,8,11,0.82) 30%, rgba(10,8,11,0.82) 40%, rgba(10,8,11,0) 52%)",
              pointerEvents: "none",
            }}
          />
          <div
            style={{
              position: "absolute",
              left: 72,
              right: 72,
              bottom: 404,
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "center",
              gap: "10px 13px",
            }}
          >
            {palabras.map((p, k) => (
              <span
                key={k}
                style={{
                  fontSize: 54,
                  fontWeight: 900,
                  color: k === sonando ? "#ffffff" : "rgba(246,239,223,0.78)",
                  backgroundColor: k === sonando ? "#9c1c2e" : "transparent",
                  padding: k === sonando ? "2px 13px" : "2px 0",
                  textShadow: "0 3px 14px rgba(0,0,0,0.9)",
                }}
              >
                {p}
              </span>
            ))}
          </div>
        </>
      )}

      {/* tarjeta de marca: sin nicho, sin cifras, sin link en bio */}
      {enCierre && (
        <AbsoluteFill style={{ display: "flex", alignItems: "center", justifyContent: "center", opacity: cierreVisible }}>
          <div style={{ textAlign: "center" }}>
            <div style={{ fontSize: 96, fontWeight: 900, letterSpacing: "-0.03em", color: "#f6efdf" }}>EL SOCIO</div>
            <div style={{ marginTop: 10, width: 150, height: 5, backgroundColor: "#b22337", marginLeft: "auto", marginRight: "auto" }} />
            <div style={{ marginTop: 22, fontSize: 32, fontWeight: 800, color: "#c8b48c", letterSpacing: "0.12em" }}>
              UNA SERIE SOBRE NEGOCIOS REALES
            </div>
            <div style={{ marginTop: 34, fontSize: 40, fontWeight: 900, color: "#d4697a", letterSpacing: "0.04em" }}>@elsociotuia</div>
          </div>
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};

/** El reel de verdad: el mismo cuadro, leyendo el reloj de Remotion. */
export const ReelLateral: React.FC<{ capitulo?: string; tiempos?: number[] }> = (props) => {
  const frame = useCurrentFrame();
  return <CuadroLateral frame={frame} {...props} />;
};
