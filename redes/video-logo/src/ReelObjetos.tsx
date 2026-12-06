import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { FUENTE } from "./comun";
import {
  Agenda,
  AntesDespues,
  Bandeja,
  BotonGrande,
  Cuadricula,
  FichaTecnica,
  FotoBorrosa,
  FUENTE_UI,
  LIENZO,
  LogoSocio,
  NotaDeVoz,
  PALETA,
  ListaVieja,
  Pildora,
  Plano,
  Regla,
  SEGURO,
  Ventana,
} from "./objetos/piezas";
import { ACENTO_NICHO, ACENTO_POR_DEFECTO, escenasDesdeGuion } from "./objetos/elector";

/**
 * EL FORMATO "objeto en pantalla", aprendido de @algoncyx.labs (EP.x/56) — el estilo que más
 * se repite en los reels que Raymond guardó.
 *
 * La decisión que hay detrás (2026-11-28, después de seis intentos): dejamos de dibujar
 * personajes. Los seis formatos anteriores murieron en el mismo sitio — la gente dibujada con
 * código no llega a la calidad de una referencia dibujada a mano. Y mirando los guardados de
 * Raymond resultó que la mayoría de los reels que le gustan NO TIENEN personajes: tienen un
 * objeto en el centro, tipografía grande y etiquetas de interfaz.
 *
 * Las reglas medidas sobre la referencia (grabación de las 1.03 p.m., tramo 150-200 s):
 *  1. Fondo negro y UN acento por capítulo. Nunca dos.
 *  2. El subtítulo va ARRIBA, con la palabra que suena en caja de color. (Los nuestros iban
 *     abajo, y además a 300 px del borde: debajo de los botones de Instagram.)
 *  3. Un objeto por frase, y los objetos se ACUMULAN en vez de reemplazarse: la composición
 *     crece con el guion, y por eso el reel no se siente como láminas sueltas.
 *  4. Cada objeto lleva su etiqueta en monoespaciada mayúscula. El dato va en la etiqueta,
 *     nunca en una frase larga.
 *  5. Badge de episodio arriba-izquierda y arroba arriba-derecha, fijos todo el reel.
 */

const FPS = 30;
const CIERRE_SEG = 2.2;

type Obj = {
  id: string;
  /** Centro del objeto, en píxeles del lienzo de 1080x1920. */
  x: number;
  y: number;
  nodo: React.ReactNode;
  /** Etiqueta en monoespaciada bajo el objeto. */
  etiqueta?: string;
};

type Escena = { texto: string; objetos: Obj[] };

export type CapituloObj = {
  titulo: string;
  numero: number;
  total: number;
  acento: string;
  escenas: Escena[];
};

// ---------------------------------------------------------------- capítulo 03 · confección

const A = "#e8c33a";

const CAP_TALLER: CapituloObj = {
  titulo: "El lote que volvió",
  numero: 3,
  total: 60,
  acento: A,
  escenas: [
    {
      texto: "Mandaste la muestra por WhatsApp.",
      objetos: [{ id: "voz1", x: 540, y: 1040, nodo: <NotaDeVoz segundos="0:47" acento={A} semilla={1} /> }],
    },
    {
      texto: "Tres notas de voz y una foto borrosa.",
      objetos: [
        { id: "voz1", x: 540, y: 700, nodo: <NotaDeVoz segundos="0:47" acento={A} semilla={1} /> },
        { id: "voz2", x: 540, y: 860, nodo: <NotaDeVoz segundos="1:12" acento={A} semilla={5} /> },
        { id: "voz3", x: 540, y: 1020, nodo: <NotaDeVoz segundos="2:03" acento={A} semilla={9} /> },
        { id: "foto", x: 540, y: 1360, nodo: <FotoBorrosa ancho={430} />, etiqueta: "LA ÚNICA FOTO" },
      ],
    },
    {
      texto: "El patronista no se equivocó. Lo que hizo fue adivinar.",
      objetos: [
        { id: "patron", x: 540, y: 1000, nodo: <Ventana titulo="patrón.pdf" ancho={860} lineas={6} acento={A} />, etiqueta: "SIN MEDIDAS" },
        { id: "adivino", x: 540, y: 1420, nodo: <Pildora texto="ADIVINÓ" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "Y el lote salió dos centímetros corto.",
      objetos: [
        { id: "regla", x: 540, y: 1000, nodo: <Regla ancho={920} marcaEn={0.74} acento={A} /> },
        { id: "corto", x: 540, y: 1330, nodo: <Pildora texto="MAL MARCADO" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "El lote completo. Otra vez.",
      objetos: [
        { id: "grid", x: 540, y: 1010, nodo: <Cuadricula filas={5} cols={6} falladas={[2, 7, 11, 14, 19, 23, 26, 28]} /> },
        { id: "otravez", x: 540, y: 1480, nodo: <Pildora texto="OTRA VEZ" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "Una ficha dice medidas, telas y costuras.",
      objetos: [
        {
          id: "ficha",
          x: 540,
          y: 1040,
          nodo: <FichaTecnica campos={["MEDIDAS", "TELAS", "COSTURAS", "AVÍOS"]} acento={A} />,
        },
      ],
    },
    {
      texto: "El taller deja de adivinar.",
      objetos: [
        {
          id: "ficha",
          x: 540,
          y: 950,
          nodo: <FichaTecnica campos={["MEDIDAS", "TELAS", "COSTURAS", "AVÍOS"]} acento={A} sello="EXACTO" />,
        },
        { id: "boton", x: 540, y: 1480, nodo: <BotonGrande texto="SIN ADIVINAR" color={A} /> },
      ],
    },
  ],
};


// ---------------------------------------------------------------- los demás capítulos
//
// Un acento por nicho, fijo: así el feed se lee como una serie con capítulos distinguibles y
// no como piezas sueltas. Regla de guion que se mantiene de la serie anterior: NO todos
// cierran vendiendo, o es un infomercial seriado y muere la retención.

const AZUL = "#4f9ad8";
const VERDE = "#5bbd82";
const NARANJA = "#e27c3c";
const MORADO = "#9b7bd4";
const CIAN = "#49c2c2";
const ROJO = "#d8574f";
const LIMA = "#b8cf4a";

/** Modelado 3D de espacios. Cierra en el dolor, no vende. */
const CAP_OBRA: CapituloObj = {
  titulo: "El metro cuadrado invisible",
  numero: 11,
  total: 60,
  acento: AZUL,
  escenas: [
    {
      texto: "Te lo entregaron en obra gris.",
      objetos: [{ id: "cuarto", x: 540, y: 1020, nodo: <AntesDespues acento={AZUL} /> }],
    },
    {
      texto: "El vendedor dijo: aquí le cabe de todo.",
      objetos: [
        { id: "cuarto", x: 540, y: 960, nodo: <AntesDespues acento={AZUL} /> },
        { id: "cabe", x: 540, y: 1360, nodo: <Pildora texto="AQUÍ LE CABE DE TODO" color={PALETA.textoApagado} /> },
      ],
    },
    {
      texto: "Y tú asientes, porque no te imaginas nada.",
      objetos: [{ id: "plano", x: 540, y: 1000, nodo: <Plano acento={AZUL} />, etiqueta: "LO ÚNICO QUE TIENES" }],
    },
    {
      texto: "La cocina la decides el jueves.",
      objetos: [{ id: "plano", x: 540, y: 1000, nodo: <Plano resaltado={1} acento={AZUL} />, etiqueta: "LA COCINA" }],
    },
    {
      texto: "Con un plano doblado y la plata ya puesta.",
      objetos: [
        { id: "plano", x: 540, y: 980, nodo: <Plano resaltado={1} acento={AZUL} /> },
        { id: "ya", x: 540, y: 1420, nodo: <Pildora texto="SIN VUELTA ATRÁS" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "Suerte.",
      objetos: [{ id: "cuarto", x: 540, y: 1020, nodo: <AntesDespues acento={AZUL} /> }],
    },
  ],
};

/** Catálogo visual para e-commerce. Cierra en pregunta. */
const CAP_ESTUDIO: CapituloObj = {
  titulo: "El estudio que nunca llega",
  numero: 8,
  total: 60,
  acento: VERDE,
  escenas: [
    {
      texto: "Tienes la colección entera lista para vender.",
      objetos: [{ id: "grid", x: 540, y: 1020, nodo: <Cuadricula filas={5} cols={6} /> }],
    },
    {
      texto: "Y una sola foto decente.",
      objetos: [
        { id: "grid", x: 540, y: 950, nodo: <Cuadricula filas={4} cols={6} falladas={[]} /> },
        { id: "foto", x: 540, y: 1400, nodo: <FotoBorrosa ancho={330} />, etiqueta: "LA DE HACE MESES" },
      ],
    },
    {
      texto: "El estudio no tiene cupo. El modelo cancela.",
      objetos: [{ id: "agenda", x: 540, y: 1020, nodo: <Agenda ocupados={[1, 4, 7, 9, 13, 16, 19, 22]} acento={VERDE} />, etiqueta: "SIN CUPO" }],
    },
    {
      texto: "Entonces subes la del celular.",
      objetos: [{ id: "foto", x: 540, y: 1020, nodo: <FotoBorrosa ancho={520} />, etiqueta: "SOBRE LA MESA DE LA COCINA" }],
    },
    {
      texto: "Y te preguntas por qué nadie compra.",
      objetos: [
        { id: "tienda", x: 540, y: 1000, nodo: <Ventana titulo="tu tienda" ancho={860} lineas={5} acento={VERDE} /> },
        { id: "nadie", x: 540, y: 1420, nodo: <Pildora texto="SIN PEDIDOS" color={PALETA.marca} /> },
      ],
    },
  ],
};

/** Automatización para agencias y estudios. Cierra vendiendo. */
const CAP_OFICINA: CapituloObj = {
  titulo: "La hoja de cálculo que nadie quiere abrir",
  numero: 21,
  total: 60,
  acento: NARANJA,
  escenas: [
    {
      texto: "Alguien de tu equipo copia datos de un lado a otro.",
      objetos: [{ id: "hoja", x: 540, y: 1020, nodo: <Ventana titulo="informe_final_v7.xlsx" ancho={860} lineas={8} acento={NARANJA} /> }],
    },
    {
      texto: "Todos los lunes. Toda la mañana.",
      objetos: [
        { id: "hoja", x: 540, y: 940, nodo: <Ventana titulo="informe_final_v7.xlsx" ancho={860} lineas={8} acento={NARANJA} /> },
        { id: "lunes", x: 540, y: 1420, nodo: <Pildora texto="TODOS LOS LUNES" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "No es que falte gente. Es que esa tarea no la debería hacer nadie.",
      objetos: [{ id: "agenda", x: 540, y: 1020, nodo: <Agenda ocupados={[0, 6, 12, 18]} acento={NARANJA} />, etiqueta: "LA MISMA FRANJA" }],
    },
    {
      texto: "Un proceso que corre solo no se le olvida a nadie.",
      objetos: [{ id: "boton", x: 540, y: 1020, nodo: <BotonGrande texto="CORRE SOLO" color={NARANJA} /> }],
    },
    {
      texto: "Y tu equipo vuelve a atender cuentas.",
      objetos: [
        { id: "boton", x: 540, y: 920, nodo: <BotonGrande texto="CORRE SOLO" color={NARANJA} /> },
        { id: "agenda", x: 540, y: 1300, nodo: <Agenda ocupados={[2, 3, 8, 9, 14, 15, 20, 21]} acento={NARANJA} /> },
      ],
    },
  ],
};

/** Amoblado virtual para inmobiliarias. Cierra vendiendo. */
const CAP_INMUEBLE: CapituloObj = {
  titulo: "El apartamento que nadie visita",
  numero: 27,
  total: 60,
  acento: MORADO,
  escenas: [
    {
      texto: "Lo publicaste hace meses.",
      objetos: [{ id: "cuarto", x: 540, y: 1000, nodo: <AntesDespues acento={MORADO} />, etiqueta: "LA FOTO DEL AVISO" }],
    },
    {
      texto: "Paredes blancas y piso vacío.",
      objetos: [
        { id: "cuarto", x: 540, y: 960, nodo: <AntesDespues acento={MORADO} /> },
        { id: "vacio", x: 540, y: 1380, nodo: <Pildora texto="VACÍO" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "La gente mira el aviso y sigue de largo.",
      objetos: [{ id: "aviso", x: 540, y: 1000, nodo: <Ventana titulo="tu publicación" ancho={860} lineas={6} acento={MORADO} />, etiqueta: "CLICS, CERO VISITAS" }],
    },
    {
      texto: "Nadie compra un espacio que no se puede imaginar.",
      objetos: [{ id: "cuarto", x: 540, y: 1020, nodo: <AntesDespues acento={MORADO} /> }],
    },
    {
      texto: "Amoblado, el mismo apartamento ya se entiende.",
      objetos: [{ id: "cuarto", x: 540, y: 1000, nodo: <AntesDespues amoblado acento={MORADO} />, etiqueta: "EL MISMO, AMOBLADO" }],
    },
    {
      texto: "Y entonces sí piden la visita.",
      objetos: [
        { id: "cuarto", x: 540, y: 900, nodo: <AntesDespues amoblado acento={MORADO} /> },
        { id: "boton", x: 540, y: 1340, nodo: <BotonGrande texto="AGENDAR VISITA" color={MORADO} /> },
      ],
    },
  ],
};

/** Render de cocinas y closets. Cierra vendiendo. */
const CAP_COCINA: CapituloObj = {
  titulo: "La puerta que tocó rehacer",
  numero: 34,
  total: 60,
  acento: CIAN,
  escenas: [
    {
      texto: "El cliente aprobó la cocina mirando un dibujo a mano.",
      objetos: [{ id: "plano", x: 540, y: 1000, nodo: <Plano acento={CIAN} />, etiqueta: "EL DIBUJO" }],
    },
    {
      texto: "Dijo que sí, y se imaginó otra cosa.",
      objetos: [
        { id: "plano", x: 540, y: 960, nodo: <Plano resaltado={4} acento={CIAN} /> },
        { id: "otra", x: 540, y: 1420, nodo: <Pildora texto="OTRA COSA" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "La madera ya estaba cortada.",
      objetos: [{ id: "grid", x: 540, y: 1010, nodo: <Cuadricula filas={4} cols={5} falladas={[3, 8, 12, 17]} /> }],
    },
    {
      texto: "Y el cambio lo pagaste tú.",
      objetos: [
        { id: "grid", x: 540, y: 950, nodo: <Cuadricula filas={4} cols={5} falladas={[3, 8, 12, 17]} /> },
        { id: "pagas", x: 540, y: 1450, nodo: <Pildora texto="REPROCESO" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "Con una imagen antes de cortar, aprueba lo que va a recibir.",
      objetos: [{ id: "render", x: 540, y: 1000, nodo: <AntesDespues amoblado acento={CIAN} />, etiqueta: "ANTES DE CORTAR" }],
    },
  ],
};

/** Agente de WhatsApp para citas. Cierra vendiendo. */
const CAP_CITAS: CapituloObj = {
  titulo: "Los mensajes del domingo",
  numero: 42,
  total: 60,
  acento: ROJO,
  escenas: [
    {
      texto: "Alguien preguntó por una cita el sábado en la noche.",
      objetos: [{ id: "bandeja", x: 540, y: 1020, nodo: <Bandeja filas={4} sinLeer={3} acento={ROJO} /> }],
    },
    {
      texto: "Lo leíste el lunes.",
      objetos: [
        { id: "bandeja", x: 540, y: 950, nodo: <Bandeja filas={4} sinLeer={3} acento={ROJO} /> },
        { id: "lunes", x: 540, y: 1430, nodo: <Pildora texto="48 HORAS DESPUÉS" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "Ya había reservado en otro lado.",
      objetos: [{ id: "agenda", x: 540, y: 1020, nodo: <Agenda ocupados={[2, 9, 15]} acento={ROJO} />, etiqueta: "TU AGENDA" }],
    },
    {
      texto: "No te faltan clientes. Te falta quien conteste.",
      objetos: [{ id: "bandeja", x: 540, y: 1020, nodo: <Bandeja filas={5} sinLeer={5} acento={ROJO} /> }],
    },
    {
      texto: "Si alguien contesta y agenda a cualquier hora, la agenda se llena sola.",
      objetos: [
        { id: "agenda", x: 540, y: 980, nodo: <Agenda ocupados={[0, 1, 4, 5, 7, 10, 12, 13, 16, 19, 20, 22]} acento={ROJO} /> },
        { id: "boton", x: 540, y: 1420, nodo: <BotonGrande texto="CONTESTADO" color={ROJO} /> },
      ],
    },
  ],
};

/** Catálogo digital para mayoristas. Cierra vendiendo. */
const CAP_CATALOGO: CapituloObj = {
  titulo: "El catálogo con precios tachados",
  numero: 49,
  total: 60,
  acento: LIMA,
  escenas: [
    {
      texto: "Tus vendedores mandan el catálogo por WhatsApp.",
      objetos: [{ id: "lista", x: 540, y: 1020, nodo: <ListaVieja lineas={7} />, etiqueta: "EL QUE MANDAN HOY" }],
    },
    {
      texto: "Es el mismo archivo del año pasado.",
      objetos: [
        { id: "lista", x: 540, y: 960, nodo: <ListaVieja lineas={7} /> },
        { id: "viejo", x: 540, y: 1430, nodo: <Pildora texto="PRECIOS TACHADOS" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "El cliente pregunta por una referencia y nadie la encuentra.",
      objetos: [{ id: "bandeja", x: 540, y: 1020, nodo: <Bandeja filas={4} sinLeer={4} acento={LIMA} /> }],
    },
    {
      texto: "El pedido se cae ahí, no en el precio.",
      objetos: [
        { id: "bandeja", x: 540, y: 950, nodo: <Bandeja filas={4} sinLeer={4} acento={LIMA} /> },
        { id: "cae", x: 540, y: 1430, nodo: <Pildora texto="PEDIDO PERDIDO" color={PALETA.marca} /> },
      ],
    },
    {
      texto: "Un catálogo que se actualiza desde tu propia lista no envejece.",
      objetos: [{ id: "catalogo", x: 540, y: 1000, nodo: <Ventana titulo="catálogo vivo" ancho={860} lineas={7} acento={LIMA} />, etiqueta: "AL DÍA" }],
    },
  ],
};

export const CAPITULOS_OBJ: Record<string, CapituloObj> = {
  taller: CAP_TALLER,
  obra: CAP_OBRA,
  estudio: CAP_ESTUDIO,
  oficina: CAP_OFICINA,
  inmueble: CAP_INMUEBLE,
  cocina: CAP_COCINA,
  citas: CAP_CITAS,
  catalogo: CAP_CATALOGO,
};

/** Qué capítulo le toca a cada nicho de `nichos/*.md`. */
/**
 * Capítulo armado desde el guion que escribió el cerebro. Es la vía automática: el pipeline
 * manda gancho, bloques y nicho, y el elector decide qué objeto se ve en cada frase. Los
 * capítulos escritos a mano de arriba quedan como referencia y para pruebas.
 */
export const capituloDesdeGuion = (p: {
  gancho?: string;
  bloques?: string[];
  cierre?: string;
  nicho?: string;
  numero?: number;
}): CapituloObj => {
  const nicho = (p.nicho ?? "").trim();
  const frases = [p.gancho ?? "", ...(p.bloques ?? []), ...(p.cierre ? [p.cierre] : [])]
    .map((f) => f.trim())
    .filter(Boolean);
  return {
    titulo: (p.gancho ?? "").slice(0, 48),
    numero: p.numero ?? 1,
    total: 60,
    acento: ACENTO_NICHO[nicho] ?? ACENTO_POR_DEFECTO,
    escenas: escenasDesdeGuion(frases.length ? frases : ["El Socio"], nicho),
  };
};

export const CAPITULO_DE_NICHO: Record<string, string> = {
  "fichas-tecnicas-ropa": "taller",
  "modelado-3d-espacios": "obra",
  "ecommerce-catalogo-visual": "estudio",
  "automatizacion-agencias-estudios": "oficina",
  "home-staging-inmobiliario": "inmueble",
  "cocinas-closets-render": "cocina",
  "agente-whatsapp-citas": "citas",
  "catalogo-mayorista-digital": "catalogo",
};

// ---------------------------------------------------------------- línea de tiempo

const duracionFrase = (t: string): number => Math.min(3.4, Math.max(1.5, t.trim().split(/\s+/).length * 0.34 + 0.45));

const linea = (cap: CapituloObj, tiempos?: number[]) => {
  const tramos: { inicio: number; fin: number; i: number }[] = [];
  let t = 0;
  cap.escenas.forEach((e, k) => {
    const d = tiempos?.[k] ?? duracionFrase(e.texto);
    tramos.push({ inicio: t, fin: t + d, i: k });
    t += d;
  });
  return { tramos, fin: t };
};

export const duracionObjetos = (props: PropsObjetos): number => {
  const cap = resolverCapitulo(props);
  return Math.round((linea(cap, tiemposDeVoz(props)).fin + CIERRE_SEG) * FPS);
};

// ---------------------------------------------------------------- el cuadro

export type PropsObjetos = {
  capitulo?: string;
  tiempos?: number[];
  /** Vía automática: lo que manda el pipeline (`content_manager`). */
  gancho?: string;
  bloques?: string[];
  cierre?: string;
  nicho?: string;
  numero?: number;
  /** Lo que devuelve `voice_engine.py --reel-props`: inicios de cada bloque, en segundos. */
  tiemposBloques?: number[];
  tiempoCierre?: number;
  duracionFrames?: number;
};

/**
 * La voz manda sobre el tiempo. `voice_engine` devuelve los INICIOS de cada tramo medidos
 * sobre el audio real; aquí se pasan a duraciones, que es lo que necesita el karaoke para
 * caer exacto sobre lo que se oye. Sin esto el subtítulo se desincroniza en cuanto una frase
 * dura algo distinto a la estimación por número de palabras.
 */
const tiemposDeVoz = (p: PropsObjetos): number[] | undefined => {
  if (p.tiempos?.length) return p.tiempos;
  if (!p.tiemposBloques?.length || p.tiempoCierre === undefined || !p.duracionFrames) return undefined;
  const inicios = [0, ...p.tiemposBloques, p.tiempoCierre];
  const total = p.duracionFrames / FPS;
  return inicios.map((t, i) => Math.max(0.6, (i + 1 < inicios.length ? inicios[i + 1] : total) - t));
};

/** El capítulo que toca: el del guion si viene guion, si no el escrito a mano. */
const resolverCapitulo = (p: PropsObjetos): CapituloObj => {
  if (p.gancho || (p.bloques && p.bloques.length)) return capituloDesdeGuion(p);
  return CAPITULOS_OBJ[p.capitulo ?? "taller"] ?? CAP_TALLER;
};

export const CuadroObjetos: React.FC<PropsObjetos & { frame: number }> = (props) => {
  const { frame } = props;
  const tiempos = tiemposDeVoz(props);
  const cap = resolverCapitulo(props);
  const { tramos, fin } = linea(cap, tiempos);
  const seg = frame / FPS;
  const tramo = tramos.find((t) => seg >= t.inicio && seg < t.fin) ?? tramos[tramos.length - 1];
  const escena = cap.escenas[tramo.i];
  const previa = tramo.i > 0 ? cap.escenas[tramo.i - 1] : undefined;
  const enCierre = seg >= fin;

  const palabras = escena.texto.split(/\s+/);
  const avance = (seg - tramo.inicio) / Math.max(0.1, tramo.fin - tramo.inicio);
  const sonando = Math.min(palabras.length - 1, Math.floor(avance * palabras.length));

  const cierreVis = interpolate(seg, [fin, fin + 0.4], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ backgroundColor: PALETA.fondo, fontFamily: FUENTE, overflow: "hidden" }}>
      {/*
        Fondo con textura. Raymond, sobre el primer reel publicado: "está demasiado sencillo".
        Tenía razón: negro plano con un objeto flotando es un cuadro vacío con algo encima. La
        rejilla técnica y el halo del acento dan profundidad sin competir con el objeto — la
        referencia hace lo mismo con su fondo de velas y partículas.
      */}
      <AbsoluteFill
        style={{
          backgroundImage:
            `linear-gradient(${PALETA.linea}55 1px, transparent 1px), linear-gradient(90deg, ${PALETA.linea}55 1px, transparent 1px)`,
          backgroundSize: "90px 90px",
          opacity: 0.5,
          maskImage: "radial-gradient(70% 46% at 50% 54%, #000 0%, transparent 100%)",
          WebkitMaskImage: "radial-gradient(70% 46% at 50% 54%, #000 0%, transparent 100%)",
        }}
      />
      <AbsoluteFill
        style={{ background: `radial-gradient(56% 34% at 50% 54%, ${cap.acento}26 0%, transparent 74%)` }}
      />
      {/* líneas de encuadre: marcan las zonas seguras y hacen que el cuadro se lea como un panel */}
      <AbsoluteFill style={{ pointerEvents: "none" }}>
        <div style={{ position: "absolute", left: 56, right: 56, top: SEGURO.arriba - 118, height: 2, backgroundColor: PALETA.linea }} />
        <div style={{ position: "absolute", left: 56, right: 56, bottom: SEGURO.abajo - 118, height: 2, backgroundColor: PALETA.linea }} />
        <div style={{ position: "absolute", left: 56, top: SEGURO.arriba - 118, width: 2, height: 34, backgroundColor: cap.acento }} />
        <div style={{ position: "absolute", right: 56, bottom: SEGURO.abajo - 118, width: 2, height: 34, backgroundColor: cap.acento }} />
      </AbsoluteFill>

      {!enCierre && (
        <>
          {/* badge de episodio y arroba: fijos, como en la referencia */}
          <div
            style={{
              position: "absolute",
              top: SEGURO.arriba - 90,
              left: 64,
              right: 64,
              display: "flex",
              justifyContent: "space-between",
              fontFamily: FUENTE_UI,
              fontSize: 26,
              letterSpacing: "0.12em",
              color: PALETA.textoApagado,
            }}
          >
            <span>
              <span style={{ color: cap.acento }}>●</span> EP.{String(cap.numero).padStart(2, "0")}/{cap.total}
            </span>
            <span>@elsociotuia</span>
          </div>

          {/* subtítulo ARRIBA, con la palabra que suena en caja */}
          <div
            style={{
              position: "absolute",
              top: SEGURO.arriba,
              left: 80,
              right: 80,
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "center",
              gap: "12px 14px",
            }}
          >
            {palabras.map((p, k) => (
              <span
                key={k}
                style={{
                  fontSize: 52,
                  fontWeight: 800,
                  color: k === sonando ? "#14110a" : PALETA.texto,
                  backgroundColor: k === sonando ? cap.acento : "transparent",
                  padding: k === sonando ? "2px 14px" : "2px 0",
                  borderRadius: 6,
                }}
              >
                {p}
              </span>
            ))}
          </div>

          {/* el escenario: los objetos de la frase, acumulándose */}
          {escena.objetos.map((o) => {
            const yaEstaba = previa?.objetos.some((p) => p.id === o.id) ?? false;
            const t = Math.max(0, Math.min(1, (seg - tramo.inicio) / 0.34));
            const entrada = yaEstaba ? 1 : t * t * (3 - 2 * t);
            // micro-flotación permanente: cada objeto con su periodo, para que nada quede quieto
            const sem = o.id.length * 7 + o.id.charCodeAt(0);
            const flota = Math.sin((frame + sem * 3) * (Math.PI * 2) / (150 + (sem % 70))) * 5;
            return (
              <div
                key={o.id}
                style={{
                  position: "absolute",
                  left: o.x,
                  top: o.y + flota,
                  transform: `translate(-50%,-50%) scale(${0.9 + entrada * 0.1})`,
                  opacity: entrada,
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "center",
                  gap: 20,
                }}
              >
                {o.nodo}
                {o.etiqueta && <Pildora texto={o.etiqueta} color={cap.acento} />}
              </div>
            );
          })}
        </>
      )}

      {/* tarjeta de marca: sin nicho pegado al logo, sin cifras, sin "link en bio" */}
      {enCierre && (
        <AbsoluteFill style={{ display: "flex", alignItems: "center", justifyContent: "center", opacity: cierreVis }}>
          <div style={{ textAlign: "center", display: "flex", flexDirection: "column", alignItems: "center" }}>
            <LogoSocio alto={300} />
            <div style={{ marginTop: 26, fontSize: 98, fontWeight: 900, letterSpacing: "-0.03em", color: PALETA.texto }}>EL SOCIO</div>
            <div style={{ margin: "16px auto 0", width: 170, height: 6, backgroundColor: cap.acento }} />
            {/* Ni número de episodio ni título del capítulo: la tarjeta de marca es la MARCA.
                El episodio ya va arriba durante todo el reel, y repetirlo aquí deja al logo
                compitiendo con dos líneas de texto que al espectador no le dicen nada. */}
            <div style={{ marginTop: 34, fontSize: 42, fontWeight: 900, color: cap.acento }}>@elsociotuia</div>
          </div>
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};

export const ReelObjetos: React.FC<PropsObjetos> = (props) => {
  const frame = useCurrentFrame();
  return <CuadroObjetos frame={frame} {...props} />;
};

/**
 * Hoja de contacto. Con `capitulo` muestra las escenas de ese capítulo; con `capitulos`
 * muestra una escena de cada uno, que es como se revisa de un vistazo que los ocho nichos
 * tengan contenido y que dos capítulos no se vean iguales.
 */
export const ContactoObjetos: React.FC<{
  capitulo?: string;
  capitulos?: string[];
  escena?: number;
  /** Vía automática: un guion del cerebro, para revisar sus escenas sin renderizar el mp4. */
  guion?: { gancho?: string; bloques?: string[]; cierre?: string; nicho?: string };
}> = ({
  capitulo = "taller",
  capitulos,
  escena = 2,
  guion,
}) => {
  const esc = 1 / 4;
  const celdas: { clave: string; cap: string; frame: number; guion?: PropsObjetos }[] = [];
  // Un guion de la vía automática: todas sus escenas, que es como se ve de un vistazo si dos
  // nichos distintos están produciendo el mismo video (lo que Raymond frenó el 2026-11-28).
  if (guion) {
    const cp = capituloDesdeGuion(guion);
    for (const t of linea(cp).tramos) {
      celdas.push({
        clave: `g-${t.i}`, cap: "", guion,
        frame: Math.round((t.inicio + (t.fin - t.inicio) * 0.75) * FPS),
      });
    }
  } else if (capitulos?.length) {
    for (const c of capitulos) {
      const cp = CAPITULOS_OBJ[c];
      if (!cp) continue;
      const { tramos } = linea(cp);
      const t = tramos[Math.min(escena, tramos.length - 1)];
      celdas.push({ clave: c, cap: c, frame: Math.round((t.inicio + (t.fin - t.inicio) * 0.8) * FPS) });
    }
  } else {
    const cp = CAPITULOS_OBJ[capitulo] ?? CAP_TALLER;
    for (const t of linea(cp).tramos) {
      celdas.push({ clave: `${capitulo}-${t.i}`, cap: capitulo, frame: Math.round((t.inicio + (t.fin - t.inicio) * 0.75) * FPS) });
    }
  }
  return (
    <AbsoluteFill style={{ backgroundColor: "#000", display: "flex", flexWrap: "wrap", alignContent: "flex-start" }}>
      {celdas.map((c) => (
        <div key={c.clave} style={{ position: "relative", width: LIENZO.w * esc, height: LIENZO.h * esc, overflow: "hidden", outline: "2px solid #22222a" }}>
          <div style={{ width: LIENZO.w, height: LIENZO.h, transform: `scale(${esc})`, transformOrigin: "top left" }}>
            {c.guion ? (
              <CuadroObjetos frame={c.frame} {...c.guion} />
            ) : (
              <CuadroObjetos frame={c.frame} capitulo={c.cap} />
            )}
          </div>
        </div>
      ))}
    </AbsoluteFill>
  );
};
