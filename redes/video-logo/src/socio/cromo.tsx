import React from "react";
import { PALETA, SEGURO } from "../objetos/piezas";
import type { Plan, TipoCierre, Visual } from "./tipos";
import { acentoEn, LogoEnPiel, Plancha } from "./piel";
import type { Piel } from "./piel";

/**
 * EL CROMO: el marco del reel, que cambia con el eje `visual` del plan.
 *
 * Esto es lo que hacía falta para que dos reels no se vieran iguales ni de lejos. Antes el
 * cromo era UNO solo para todo: rejilla de 90 px, halo del acento, subtítulo arriba a 230 px,
 * badge `EP.xx/60` y arroba. Daba igual el formato, el ritmo o el público — el ojo reconocía
 * el mismo cuadro antes de leer una palabra. Aquí cada visual dominante trae su propio fondo,
 * su propia posición de subtítulo y su propia tipografía.
 */

/**
 * CÓMO SE REPARTE EL CUADRO. Seis disposiciones de verdad, no una sola con el texto arriba o
 * abajo.
 *
 * Raymond, 2026-11-29: *"hay una sola maquetación"*. Y sobraba negro — el tercio de abajo
 * vacío en casi todos, incumpliendo nuestra propia regla (§3.5: "un solo mundo, nunca un fondo
 * vacío"). Las dos cosas eran la misma: una banda de texto y un objeto centrado flotando.
 *
 *   centro      objeto grande al medio, subtítulo debajo          (zoom)
 *   pleno       la palabra ocupa el cuadro, lectura silenciosa    (tipografía)
 *   sangre      el objeto llega a los bordes, texto encima        (interfaz)
 *   apilado     todo alineado a un margen, con pie de página      (datos)
 *   desplazado  el objeto se sale por la izquierda, texto a la derecha (objeto)
 *   apaisado    el objeto ocupa la mitad baja a lo ancho          (partido)
 */
export type Composicion = "centro" | "pleno" | "sangre" | "apilado" | "desplazado" | "apaisado";

export type Cromo = {
  composicion: Composicion;
  tamSubtitulo: number;
  fondo: React.ReactNode;
  /** Rótulo en monoespaciada de la esquina superior izquierda. */
  rotulo: string;
};

const ROTULO: Record<Visual, string> = {
  tipografia: "EL SOCIO",
  interfaz: "● EN VIVO",
  datos: "INFORME",
  objeto: "EP",
  partido: "A / B",
  zoom: "DE CERCA",
};

/** Fondo de informe: pautado horizontal, sobrio, sin halo. Para los reels de datos. */
const FondoPautado: React.FC<{ acento: string }> = ({ acento }) => (
  <>
    <div
      style={{
        position: "absolute", inset: 0,
        backgroundImage: `repeating-linear-gradient(0deg, ${PALETA.linea}44 0px, ${PALETA.linea}44 2px, transparent 2px, transparent 76px)`,
        opacity: 0.55,
      }}
    />
    <div style={{ position: "absolute", left: 0, right: 0, top: 0, height: 10, backgroundColor: acento }} />
  </>
);

/** Fondo pleno: un degradado profundo y nada más. La palabra tiene que respirar. */
const FondoPleno: React.FC<{ acento: string }> = ({ acento }) => (
  <div
    style={{
      position: "absolute", inset: 0,
      background: `radial-gradient(120% 60% at 50% 18%, ${acento}1f 0%, transparent 62%), linear-gradient(180deg, #0b0b10 0%, #06060a 100%)`,
    }}
  />
);

/** Fondo de pantalla: viñeta cerrada, como mirar un celular a oscuras. */
const FondoPantalla: React.FC<{ acento: string }> = ({ acento }) => (
  <>
    <div style={{ position: "absolute", inset: 0, background: `radial-gradient(64% 40% at 50% 42%, ${acento}1a 0%, transparent 70%)` }} />
    <div style={{ position: "absolute", inset: 0, boxShadow: "inset 0 0 340px 120px rgba(0,0,0,0.92)" }} />
  </>
);

/** Fondo de rejilla técnica: el del formato "objeto en pantalla" que ya estaba aprobado. */
const FondoRejilla: React.FC<{ acento: string }> = ({ acento }) => (
  <>
    <div
      style={{
        position: "absolute", inset: 0,
        backgroundImage: `linear-gradient(${PALETA.linea}55 1px, transparent 1px), linear-gradient(90deg, ${PALETA.linea}55 1px, transparent 1px)`,
        backgroundSize: "90px 90px",
        opacity: 0.5,
        maskImage: "radial-gradient(70% 46% at 50% 54%, #000 0%, transparent 100%)",
        WebkitMaskImage: "radial-gradient(70% 46% at 50% 54%, #000 0%, transparent 100%)",
      }}
    />
    <div style={{ position: "absolute", inset: 0, background: `radial-gradient(56% 34% at 50% 54%, ${acento}26 0%, transparent 74%)` }} />
  </>
);

/** Fondo partido: una línea vertical que separa los dos lados antes incluso de que entren. */
const FondoPartido: React.FC<{ acento: string }> = ({ acento }) => (
  <>
    <div style={{ position: "absolute", inset: 0, background: "linear-gradient(90deg, #0a0a10 0%, #07070c 50%, #0a0a10 100%)" }} />
    {/* Nada de línea vertical propia: las dos columnas de la vista ya parten el cuadro, y la
        línea del fondo no cuadraba con el hueco entre ellas. Solo el degradado lateral. */}
    <div style={{ position: "absolute", inset: 0, boxShadow: "inset 0 0 300px 110px rgba(0,0,0,0.85)" }} />
  </>
);

export const cromoDe = (plan: Plan, acento: string): Cromo => {
  switch (plan.visual) {
    case "tipografia":
      return { composicion: "pleno", tamSubtitulo: 38, fondo: <FondoPleno acento={acento} />, rotulo: ROTULO.tipografia };
    case "interfaz":
      return { composicion: "sangre", tamSubtitulo: 46, fondo: <FondoPantalla acento={acento} />, rotulo: ROTULO.interfaz };
    case "datos":
      return { composicion: "apilado", tamSubtitulo: 44, fondo: <FondoPautado acento={acento} />, rotulo: ROTULO.datos };
    case "partido":
      return { composicion: "apaisado", tamSubtitulo: 46, fondo: <FondoPartido acento={acento} />, rotulo: ROTULO.partido };
    case "zoom":
      return { composicion: "centro", tamSubtitulo: 48, fondo: <FondoPantalla acento={acento} />, rotulo: ROTULO.zoom };
    default:
      return { composicion: "desplazado", tamSubtitulo: 50, fondo: <FondoRejilla acento={acento} />, rotulo: ROTULO.objeto };
  }
};

/**
 * Dónde va cada cosa, en píxeles del lienzo de 1080x1920.
 *
 * Zona segura de Reels: Instagram tapa ~220 arriba, ~380 abajo y ~160 a la derecha. El TEXTO
 * no sale de ahí nunca. El OBJETO sí puede salirse —que se corte por un borde es justo lo que
 * hace que el cuadro deje de parecer una diapositiva— pero nunca por la derecha, que es donde
 * está la columna de botones de la app.
 */
export const LUGAR: Record<Composicion, {
  ancho: number;
  objeto: React.CSSProperties;
  sub: React.CSSProperties;
  /**
   * Cuánto se agranda el objeto dentro de su hueco, y desde dónde crece.
   *
   * Hace falta porque las vistas tienen un tamaño propio (una conversación mide lo que miden
   * sus burbujas) y ese tamaño no sabe nada del hueco que le tocó: el objeto quedaba pequeño
   * en medio del cuadro y debajo sobraban seiscientos píxeles de negro — la tercera cosa que
   * Raymond señaló.
   *
   * Va en `transform: scale`, no en la propiedad suelta `scale`: `transform` crea bloque
   * contenedor para los `position: absolute` de dentro (las piezas encogidas del partido), y
   * con la propiedad suelta se anclaban al lienzo entero. Tampoco pisa a los verbos de
   * animación, que usan las propiedades `scale` y `translate` por separado.
   */
  escala: number;
  origen: string;
  /**
   * El ALTO que tiene el objeto, en píxeles del LIENZO (1920 de alto), ya descontados
   * la zona segura de arriba (`SEGURO.arriba`, donde va la esquina) y la de abajo
   * (`SEGURO.abajo` = 400 px, donde Instagram pone su botonera) más el sitio del subtítulo.
   *
   * Es UN número por composición —seis en total— y no uno por pieza: quien sabe cuánto hueco
   * hay es la maquetación, no el dibujo. Quien lo usa lo pasa a píxeles de la vista
   * dividiéndolo entre `escala` y el acercamiento del verbo, igual que ya se hacía con el
   * ancho. `Encaja` (socio/encaja.tsx) mide la vista y la encoge si no cabe, así que una
   * pieza nueva nunca puede volver a pisar el texto.
   */
  alto: number;

  /** Ancho forzado de la plancha de material, cuando la composición lo pide. */
  plancha?: number;
  /**
   * `true` solo donde salirse del cuadro ES el efecto (la pantalla a sangre). En el resto hay
   * que acotar: al agrandar el objeto, una plancha de 968 px por 1,16 son 1123 px sobre un
   * lienzo de 1080 y la hoja aparecía cortada por los dos lados a la vez — que no se lee como
   * una decisión, se lee como un fallo de maquetación.
   */
  desborda?: boolean;
  /**
   * Dónde y de qué tamaño va la hoja CUANDO LLEVA EL TEXTO ESCRITO ENCIMA (pieles de papel,
   * bloc y cartel impreso).
   *
   * No se puede reutilizar `objeto`: esas composiciones sacan el objeto por el borde a
   * propósito, y un objeto cortado está bien pero un TEXTO cortado no se lee. Así que la hoja
   * se estrecha para poder moverse dentro del cuadro en vez de salirse de él — con 968 px de
   * ancho solo quedan 112 de juego y todas las composiciones acababan siendo la misma hoja
   * centrada.
   */
  soporte: { ancho: number; objeto: React.CSSProperties };
  /**
   * Dónde va la vista cuando NO lleva plancha: una palabra gigante, una cifra, un sello.
   *
   * Solo hace falta donde la composición saca el objeto por el borde. Un objeto cortado está
   * bien —es el efecto— pero una PALABRA cortada se lee como un fallo de maquetación, y en la
   * hoja de contacto del formato `pregunta` se leía «engañar» sin la primera letra. La vista
   * de texto no es un objeto: no se desplaza y no se agranda, se centra.
   */
  texto?: React.CSSProperties;
}> = {
  centro: {
    ancho: 940,
    objeto: { left: "50%", top: 752, translate: "-50% -50%" },
    sub: { left: 80, right: 170, bottom: 400 },
    escala: 1.16, origen: "center center",
    alto: 1044,
    soporte: { ancho: 940, objeto: { left: "50%", top: 900, translate: "-50% -50%" } },
  },
  pleno: {
    ancho: 980,
    objeto: { left: "50%", top: 800, translate: "-50% -50%" },
    sub: { left: 110, right: 190, bottom: 330 },
    escala: 1, origen: "center center",
    alto: 1120,
    soporte: { ancho: 976, objeto: { left: "50%", top: 880, translate: "-50% -50%" } },
  },
  sangre: {
    // el objeto arranca arriba y crece hacia abajo hasta donde empieza el texto: la pantalla
    // no cabe en el cuadro, y eso es exactamente lo que se quiere contar
    ancho: 1000,
    objeto: { left: "50%", top: 340, translate: "-50% 0" },
    sub: { left: 60, right: 170, bottom: 400 },
    escala: 1.08, origen: "center top",
    alto: 950,
    plancha: 1000, desborda: true,
    soporte: { ancho: 1000, objeto: { left: "50%", top: 400, translate: "-50% 0" } },
  },
  apilado: {
    // todo colgando de un mismo margen izquierdo, como una página maquetada
    ancho: 880,
    objeto: { left: 96, top: 640 },
    sub: { left: 96, right: 180, top: 268 },
    escala: 1.2, origen: "left top",
    alto: 985,
    soporte: { ancho: 888, objeto: { left: 96, top: 470 } },
  },
  desplazado: {
    /*
      El objeto se sale POR LA IZQUIERDA (nunca por la derecha, ahí está la botonera de IG).

      Pero se sale MENOS de lo que se salía, y por una razón que solo apareció al mirar la
      hoja de contacto del formato `pregunta`: la etiqueta del objeto viaja DENTRO de la
      plancha, así que se iba fuera del cuadro con ella y se leía «LICS, NINGUNA VISITA». La
      regla de §18 ter es "el objeto puede salirse del cuadro, el texto no", y una etiqueta es
      texto. Con 92 px de sangrado la plancha visible va de −92 a 831 y la etiqueta, centrada
      en ~370, cabe entera aunque gaste los 22 caracteres que permite el vocabulario.

      Y el objeto SUBE. Antes arrancaba en 610 y con el alto de la plancha acababa pisando el
      subtítulo, que no se puede bajar para hacerle sitio: a menos de `SEGURO.abajo` (400 px)
      está la botonera de Instagram. Así que lo que se mueve es el objeto.
    */
    ancho: 900,
    objeto: { left: -92, top: 392 },
    // el texto ya no tiene que esquivar al objeto por la derecha: cabe centrado en el cuadro
    sub: { left: 110, right: 170, bottom: 400 },
    texto: { left: 70, right: 70, top: 430 },
    escala: 1.24, origen: "left top",
    alto: 895,
    soporte: { ancho: 848, objeto: { left: 40, top: 520 } },
  },
  apaisado: {
    ancho: 968,
    objeto: { left: "50%", top: 1120, translate: "-50% -50%" },
    sub: { left: 80, right: 170, top: 258 },
    escala: 1.04, origen: "center center",
    alto: 800,
    soporte: { ancho: 968, objeto: { left: "50%", top: 1020, translate: "-50% -50%" } },
  },
};

// ------------------------------------------------------------------ tarjeta de cierre

/**
 * El cierre vende, y vende DISTINTO en dos ejes a la vez.
 *
 * `plan.cierre` decide la RETÓRICA (una marca, una pregunta que queda flotando, un resumen, un
 * contraste) y la piel del formato decide el MATERIAL y la tipografía. Antes era una sola
 * tarjeta para todo: logo, "EL SOCIO", raya, arroba — el último segundo de los seis reels era
 * literalmente el mismo plano, que es lo primero que delata un video repetido. Con los dos
 * ejes hay 5 retóricas × 8 materiales.
 *
 * La tarjeta va sobre la plancha de la piel cuando esa piel tiene soporte propio (el papel y
 * el cartel impreso): un reel que ha sido una hoja de papel durante veinte segundos no puede
 * acabar en una pantalla negra. Sin filtro, porque aquí todo es texto escrito en su tinta.
 *
 * Sin "link en bio" en ninguna variante.
 */
export const TarjetaCierre: React.FC<{
  tipo: TipoCierre; remate: string; acento: string; vis: number; piel: Piel;
}> = ({ tipo, remate, acento, vis, piel }) => {
  const sobrePapel = piel.plancha === "siempre";
  const tinta = sobrePapel ? piel.tinta : PALETA.texto;
  const tintaSuave = sobrePapel ? piel.tintaSuave : PALETA.textoApagado;
  const ac = sobrePapel ? acentoEn(piel, acento) : acento;
  const titular = (tam: number, peso = piel.pesoTitular): React.CSSProperties => ({
    fontFamily: piel.fuente,
    fontSize: Math.round(tam * piel.escalaTexto),
    fontWeight: peso,
    fontStyle: piel.cursiva ? "italic" : "normal",
    letterSpacing: piel.trackingTitular,
    color: tinta,
  });

  const arroba = (
    <div style={{ fontFamily: piel.fuenteUI, fontSize: 40, fontWeight: 700, letterSpacing: "0.04em", color: ac }}>
      @elsociotuia
    </div>
  );

  const dentro = (() => {
    if (tipo === "pregunta-flotando") {
      return (
        <div style={{ textAlign: "center", display: "flex", flexDirection: "column", alignItems: "center", gap: 60, padding: sobrePapel ? 0 : "0 90px" }}>
          <div style={{ ...titular(84), lineHeight: 1.08 }}>{remate}</div>
          <div style={{ display: "flex", alignItems: "center", gap: 24 }}>
            <LogoEnPiel piel={sobrePapel ? piel : { ...piel, soporteClaro: false }} alto={92} />
            {arroba}
          </div>
        </div>
      );
    }

    if (tipo === "resumen" || tipo === "giro") {
      return (
        <div style={{ textAlign: "center", display: "flex", flexDirection: "column", alignItems: "center", gap: 42, padding: sobrePapel ? 0 : "0 80px" }}>
          <div style={{ width: 120, height: 6, backgroundColor: ac }} />
          <div style={{ ...titular(66, Math.min(800, piel.pesoTitular)), lineHeight: 1.16, maxWidth: 880 }}>{remate}</div>
          <LogoEnPiel piel={sobrePapel ? piel : { ...piel, soporteClaro: false }} alto={150} />
          {arroba}
        </div>
      );
    }

    if (tipo === "contraste") {
      return (
        <div style={{ textAlign: "center", display: "flex", flexDirection: "column", alignItems: "center", gap: 34 }}>
          <div style={{ fontFamily: piel.fuenteUI, fontSize: 36, letterSpacing: "0.14em", color: tintaSuave }}>{remate}</div>
          <div style={{ ...titular(132, Math.max(piel.pesoTitular, 700)), lineHeight: 0.95, textTransform: "uppercase" }}>EL SOCIO</div>
          <div style={{ width: 220, height: 8, backgroundColor: ac }} />
          {arroba}
        </div>
      );
    }

    // "marca"
    return (
      <div style={{ textAlign: "center", display: "flex", flexDirection: "column", alignItems: "center" }}>
        <LogoEnPiel piel={sobrePapel ? piel : { ...piel, soporteClaro: false }} alto={300} />
        <div style={{ ...titular(98, Math.max(piel.pesoTitular, 700)), marginTop: 26, textTransform: "uppercase" }}>EL SOCIO</div>
        <div style={{ margin: "16px auto 0", width: 170, height: 6, backgroundColor: ac }} />
        <div style={{ marginTop: 34 }}>{arroba}</div>
      </div>
    );
  })();

  if (!sobrePapel) return <div style={{ opacity: vis }}>{dentro}</div>;
  return (
    <div style={{ opacity: vis }}>
      <Plancha piel={piel} acento={ac} ancho={880} filtrar={false}>
        <div style={{ display: "flex", justifyContent: "center", padding: "40px 0" }}>{dentro}</div>
      </Plancha>
    </div>
  );
};

export const ZONA = SEGURO;
