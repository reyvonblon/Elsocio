import React from "react";
import { staticFile } from "remotion";
import { FUENTE_UI, LogoSocio, PALETA } from "../objetos/piezas";
import type { Formato, Plan } from "./tipos";
import type { MecanismoSub } from "./subtitulo";
import type { Movimiento } from "./anim";

/**
 * LA PIEL: de qué MATERIAL está hecho el reel.
 *
 * El 2026-11-28 se arregló el esqueleto (`ReelSocio` + el plan de 6 ejes). Raymond volvió a
 * mirar los 6 reels y lo que seguía pareciéndose no era la estructura: era la piel. En los
 * seis no cambiaba NADA de esto —
 *
 *   una sola tipografía · el mismo subtítulo · la misma esquina `● RÓTULO … @elsociotuia` ·
 *   negro con un acento · TODOS los objetos del mismo material (vector plano, mismo gris,
 *   mismo borde) · la misma tarjeta final.
 *
 * El dato que dio la pista lo encontró él mismo, sin querer: en los seis reels, las dos cosas
 * que RESALTAN son la foto borrosa y el pedido escrito a mano — y resaltan porque son de otro
 * material. Aquí eso deja de ser un accidente y se vuelve la regla.
 *
 * ## Qué eje la decide, y por qué NO es `visual`
 *
 * El cromo (`socio/cromo.tsx`) ya cuelga del eje `visual`: fondo, dónde va el subtítulo, qué
 * tamaño. Si la piel colgara del mismo eje, los dos cambiarían juntos y seguiríamos teniendo
 * un solo "look" por visual: seis aspectos en total. Cuelga del **formato** (los ocho del Paso
 * 1 de la skill), que es un campo distinto del plan:
 *
 *   - 8 formatos × 6 visuales = 48 combinaciones de aspecto, no 6.
 *   - El formato TAMBIÉN tiene cuota en `scripts/reel_plan.py` (`_cuota`: ventana de 12, tope
 *     de 2), así que el material rota solo, sin una regla nueva que mantener.
 *   - Y es coherente con el contenido: el confesional en primera persona ES una nota en papel;
 *     el caso con métrica ES una página de revista; el B2B ES una hoja de especificación.
 *     El material no decora el formato, lo nombra.
 *
 * El nicho sigue sin pintar nada: solo elige el color de acento, como antes.
 */

// ------------------------------------------------------------------ el contrato

export type Material = "papel" | "foto" | "tecnico" | "imprenta" | "pantalla";

export type Piel = {
  material: Material;
  /** Lo que el espectador debería reconocer en dos décimas: un objeto físico, no un estilo. */
  artefacto: string;

  // --- tipografía: una familia por formato, no una para todo
  /** Familia del titular y del subtítulo. */
  fuente: string;
  /** Familia de etiquetas, píldoras y rótulos. */
  fuenteUI: string;
  /** Las serifs y las de rotulador NO aguantan 900: Chrome lo sintetiza y se ve embarrado. */
  pesoTitular: number;
  trackingTitular: string;
  mayusculas: boolean;
  cursiva: boolean;
  /** Multiplicador del tamaño del subtítulo: una Didot a 46 px se lee más chica que una Helvetica. */
  escalaTexto: number;

  // --- el soporte (la "plancha" donde vive lo que se ve)
  /** `siempre`: también el texto grande va sobre el soporte. `objeto`: solo los objetos. */
  plancha: "siempre" | "objeto";
  /** CSS de fondo del soporte. */
  soporte: string;
  /** Si el soporte es claro, el texto de dentro va en tinta oscura. */
  soporteClaro: boolean;
  tinta: string;
  tintaSuave: string;
  borde: string;
  radio: number;
  sombra: string;
  /** Giro del soporte en grados. Una hoja de papel nunca está perfectamente recta. */
  giro: number;
  relleno: number;
  textura: "fibra" | "grano" | "renglones" | "scanline" | "ninguna";
  /** Filtro CSS sobre el objeto que va dentro. Es lo que lo convierte en otro material. */
  filtroObjeto: string;

  /**
   * Cómo se marca el énfasis en el subtítulo. NO es un estilo: es un mecanismo distinto
   * (subrayar a lápiz, rodear, tachar, calar sobre tinta plana…). Ver `socio/subtitulo.tsx`:
   * cambiar solo la tipografía sobre la misma caja de color dejaba los seis reels con el
   * mismo subtítulo, que es lo que más se mira de todo el reel.
   */
  subtitulo: MecanismoSub;

  /**
   * Cómo LLEGA lo que se ve. Es el último sitio donde la piel no había llegado: una hoja de
   * papel, una pantalla y un cartel impreso entraban todos con la misma opacidad y los mismos
   * 48 px de desplazamiento. Una hoja se asienta, una copia se revela, un plano se traza, un
   * cartel se estampa y una pantalla desliza.
   */
  movimiento: Movimiento;

  // --- la esquina y la tarjeta final
  esquina: "rotulo" | "sello" | "pie" | "ninguna";
};

// ------------------------------------------------------------------ color

/** Mezcla un hex hacia negro (`k<0`) o hacia blanco (`k>0`). */
const mezclar = (hex: string, k: number): string => {
  const n = parseInt(hex.replace("#", ""), 16);
  const canal = (desp: number) => {
    const v = (n >> desp) & 255;
    const m = k < 0 ? v * (1 + k) : v + (255 - v) * k;
    return Math.max(0, Math.min(255, Math.round(m)));
  };
  return `#${[16, 8, 0].map((d) => canal(d).toString(16).padStart(2, "0")).join("")}`;
};

/**
 * El acento del nicho, corregido para que SE VEA sobre el soporte de esta piel.
 *
 * Sin esto la piel de papel salía ilegible: los ocho acentos (`ACENTO_NICHO`) están elegidos
 * para brillar sobre `#08080b`, y el amarillo `#e8c33a` sobre crema `#e8e0cd` desaparece —
 * la caja del subtítulo quedaba en blanco y la rayita de avance invisible.
 */
export const acentoEn = (piel: Piel, acento: string): string =>
  piel.soporteClaro ? mezclar(acento, -0.52) : acento;

// ------------------------------------------------------------------ las ocho pieles

const TIPOGRAFICO = {
  mono: FUENTE_UI,
  maquina: "'American Typewriter','Courier New',serif",
  rotulador: "'Marker Felt','Noteworthy','Comic Sans MS',cursive",
  revista: "'Didot','Hoefler Text',Georgia,serif",
  libro: "'Baskerville','Palatino',Georgia,serif",
  ingenieria: "'Helvetica Neue',Helvetica,Arial,sans-serif",
  seca: "'Gill Sans','Gill Sans MT','Avenir Next',sans-serif",
  cartel: "'Futura','Avenir Next Condensed','Helvetica Neue',sans-serif",
  sistema: "-apple-system,BlinkMacSystemFont,'SF Pro Display','Helvetica Neue',sans-serif",
};

/**
 * Un papel, con su tono. `primera` y `errores` comparten material pero no soporte: uno es una
 * hoja crema envejecida y el otro un bloc de taller amarillo con renglones. Dos formatos
 * pueden compartir material siempre que no compartan soporte NI tipografía.
 */
const papel = (tono: string, veta: string, textura: Piel["textura"]): Partial<Piel> => ({
  material: "papel",
  plancha: "siempre",
  soporte: `linear-gradient(176deg, ${mezclar(tono, 0.06)} 0%, ${tono} 48%, ${veta} 100%)`,
  soporteClaro: true,
  tinta: "#1b1813",
  tintaSuave: "#6a6354",
  borde: "none",
  radio: 3,
  // la sombra de una hoja apoyada, no la de una tarjeta flotando
  sombra: "0 2px 0 rgba(0,0,0,0.5), 0 26px 46px rgba(0,0,0,0.62)",
  relleno: 52,
  textura,
  // invertir + girar el tono 180° deja la LUMINANCIA al revés y el color en su sitio: un
  // objeto pensado para negro se vuelve tinta sobre papel sin tener que redibujarlo.
  filtroObjeto: "invert(1) hue-rotate(180deg) sepia(0.22) saturate(1.1) contrast(0.94)",
});

export const PIEL: Record<Formato, Piel> = {
  // 1. La confesión. Una hoja suelta, escrita a máquina, apoyada y un poco torcida.
  primera: {
    ...papel("#e5dcc6", "#d6cbb0", "fibra"),
    artefacto: "una nota escrita a máquina",
    fuente: TIPOGRAFICO.maquina,
    fuenteUI: TIPOGRAFICO.maquina,
    pesoTitular: 700,
    trackingTitular: "-0.005em",
    mayusculas: false,
    cursiva: false,
    escalaTexto: 0.92,
    giro: -1.1,
    movimiento: "asienta",
    subtitulo: "subrayado",
    esquina: "sello",
  } as Piel,

  // 2. La lista de errores. Un bloc de taller: amarillo, con renglones y el canto gastado.
  errores: {
    ...papel("#e8d99a", "#d8c478", "renglones"),
    artefacto: "un bloc de taller",
    fuente: TIPOGRAFICO.rotulador,
    fuenteUI: TIPOGRAFICO.rotulador,
    pesoTitular: 400,          // Marker Felt no tiene negra: pedir 900 lo emborrona
    trackingTitular: "0.005em",
    mayusculas: false,
    cursiva: false,
    escalaTexto: 1.0,
    giro: 1.4,
    movimiento: "asienta",
    subtitulo: "circulo",
    esquina: "ninguna",        // un bloc no lleva rótulo de cadena de televisión
  } as Piel,

  // 3. El caso. Una página de revista: plancha fotográfica, grano, serif de titular.
  caso: {
    material: "foto",
    artefacto: "una página de revista",
    fuente: TIPOGRAFICO.revista,
    fuenteUI: TIPOGRAFICO.revista,
    pesoTitular: 700,
    trackingTitular: "-0.015em",
    mayusculas: true,
    cursiva: false,
    escalaTexto: 1.06,
    plancha: "objeto",
    soporte: "radial-gradient(118% 92% at 50% 34%, #34363f 0%, #1d1f26 56%, #101116 100%)",
    soporteClaro: false,
    tinta: PALETA.texto,
    tintaSuave: "#938d82",
    borde: "16px solid #ddd5c4",
    radio: 2,
    sombra: "0 34px 88px rgba(0,0,0,0.9)",
    giro: 0,
    relleno: 46,
    textura: "grano",
    // El margen de una copia de laboratorio. Sin él, la plancha fotográfica se fundía con el
    // fondo oscuro del cromo y el material no se notaba: se veía "más oscuro", no "una foto".
    // Es la misma razón por la que la foto borrosa y el pedido a mano ya resaltaban.
    // menos saturación y más contraste: deja de parecer un vector y empieza a parecer un
    // objeto fotografiado con luz dura
    filtroObjeto: "saturate(0.5) contrast(1.16) brightness(1.18)",
    movimiento: "revela",
    subtitulo: "sumario",
    esquina: "pie",
  },

  // 4. La pregunta. El mismo material fotográfico pero frío y más cerrado, y una serif de
  //    libro en cursiva: la pregunta se lee como una cita, no como un titular.
  pregunta: {
    material: "foto",
    artefacto: "un retrato a contraluz",
    fuente: TIPOGRAFICO.libro,
    fuenteUI: TIPOGRAFICO.libro,
    pesoTitular: 600,
    trackingTitular: "0em",
    mayusculas: false,
    cursiva: true,
    escalaTexto: 1.1,
    plancha: "objeto",
    soporte: "radial-gradient(96% 78% at 50% 44%, #2a3744 0%, #141b24 58%, #0b0f15 100%)",
    soporteClaro: false,
    tinta: PALETA.texto,
    tintaSuave: "#7e8794",
    borde: "none",
    radio: 2,
    sombra: "0 30px 90px rgba(0,0,0,0.92)",
    giro: 0,
    relleno: 48,
    textura: "grano",
    filtroObjeto: "saturate(0.34) contrast(1.06) brightness(1.14) hue-rotate(-12deg)",
    movimiento: "revela",
    subtitulo: "cita",
    esquina: "ninguna",
  },

  // 5. El B2B. Una hoja de especificación: trazo de un pelo, marcas de medida, nada de sombras.
  b2b: {
    material: "tecnico",
    artefacto: "una hoja de especificación",
    fuente: TIPOGRAFICO.ingenieria,
    fuenteUI: TIPOGRAFICO.mono,
    pesoTitular: 800,
    trackingTitular: "-0.035em",
    mayusculas: false,
    cursiva: false,
    escalaTexto: 0.98,
    plancha: "objeto",
    soporte: "linear-gradient(180deg, #0c0e12 0%, #090a0d 100%)",
    soporteClaro: false,
    tinta: PALETA.texto,
    tintaSuave: "#6f7682",
    borde: "1px solid rgba(214,222,235,0.34)",
    radio: 0,
    sombra: "none",            // un plano no proyecta sombra
    giro: 0,
    relleno: 44,
    textura: "ninguna",
    filtroObjeto: "grayscale(0.78) brightness(1.1) contrast(0.92)",
    movimiento: "traza",
    subtitulo: "barra",
    esquina: "ninguna",
  },

  // 6. El mito. El mismo trazo técnico, pero es una CORRECCIÓN: tinta roja encima de algo que
  //    ya estaba dibujado. El soporte lleva la marca de revisado.
  mito: {
    material: "tecnico",
    artefacto: "una corrección en tinta roja",
    fuente: TIPOGRAFICO.seca,
    fuenteUI: TIPOGRAFICO.mono,
    pesoTitular: 600,
    trackingTitular: "0.01em",
    mayusculas: true,
    cursiva: false,
    escalaTexto: 1.02,
    plancha: "objeto",
    soporte: "linear-gradient(180deg, #11100f 0%, #0b0a09 100%)",
    soporteClaro: false,
    tinta: PALETA.texto,
    tintaSuave: "#7d7267",
    borde: `2px solid ${PALETA.marca}aa`,
    radio: 0,
    sombra: `inset 0 0 0 1px rgba(156,28,46,0.22)`,
    giro: 0,
    relleno: 44,
    textura: "ninguna",
    filtroObjeto: "grayscale(0.9) brightness(1.06) sepia(0.12)",
    movimiento: "traza",
    subtitulo: "tachado",
    esquina: "sello",
  },

  // 7. El comparativo. Un cartel de imprenta: tinta plana, sin degradados, sin sombra suave, y
  //    el desfase de registro de 5 px que delata que algo se imprimió en dos pasadas.
  comparativo: {
    material: "imprenta",
    artefacto: "un cartel de imprenta",
    fuente: TIPOGRAFICO.cartel,
    fuenteUI: TIPOGRAFICO.cartel,
    pesoTitular: 700,
    trackingTitular: "-0.01em",
    mayusculas: true,
    cursiva: false,
    escalaTexto: 0.96,
    plancha: "siempre",
    soporte: "#ddd8cc",
    soporteClaro: true,
    tinta: "#15140f",
    tintaSuave: "#5f5c52",
    borde: "none",
    radio: 0,
    sombra: "",                // la rellena `Plancha` con el desfase de registro en el acento
    giro: 0,
    relleno: 46,
    textura: "ninguna",
    filtroObjeto: "invert(1) hue-rotate(180deg) saturate(1.3) contrast(1.18)",
    movimiento: "estampa",
    subtitulo: "banda",
    esquina: "rotulo",
  },

  // 8. La demo. Una pantalla de verdad: bisel, cristal y la línea de barrido fina.
  demo: {
    material: "pantalla",
    artefacto: "una pantalla encendida",
    fuente: TIPOGRAFICO.sistema,
    fuenteUI: TIPOGRAFICO.mono,
    pesoTitular: 800,
    trackingTitular: "-0.03em",
    mayusculas: false,
    cursiva: false,
    escalaTexto: 1.0,
    plancha: "objeto",
    soporte: "linear-gradient(168deg, #1a1d24 0%, #0d0f14 46%, #05060a 100%)",
    soporteClaro: false,
    tinta: PALETA.texto,
    tintaSuave: "#79808d",
    borde: "10px solid #1d2029",
    radio: 34,
    sombra: "0 0 0 2px #2b303b, 0 40px 90px rgba(0,0,0,0.88)",
    giro: 0,
    relleno: 30,
    textura: "scanline",
    filtroObjeto: "saturate(1.08) brightness(1.04)",
    movimiento: "desliza",
    subtitulo: "pildora",
    esquina: "rotulo",
  },
};

export const pielDe = (plan: Plan): Piel => PIEL[plan.formato] ?? PIEL.b2b;

// ------------------------------------------------------------------ la textura

/**
 * La capa de material, encima del soporte y debajo del contenido.
 *
 * `grano` y `fibra` son dos PNG de 64 px (`public/grano.png`, `public/fibra.png`) repetidos
 * por CSS, no un `feTurbulence`: el filtro SVG se recalcula en cada frame sobre el lienzo
 * entero y en este Mac el render ya cuesta 25-30 minutos. Un tile repetido se compone una
 * vez y cuesta cero por frame.
 */
export const Textura: React.FC<{ piel: Piel; acento: string }> = ({ piel, acento }) => {
  if (piel.textura === "ninguna") return null;
  if (piel.textura === "renglones") {
    return (
      <>
        <div
          style={{
            position: "absolute", inset: 0,
            backgroundImage: `repeating-linear-gradient(0deg, transparent 0px, transparent 61px, ${mezclar(acento, -0.3)}2e 61px, ${mezclar(acento, -0.3)}2e 63px)`,
            backgroundPosition: "0 18px",
          }}
        />
        {/* el margen rojo del bloc, a la izquierda */}
        <div style={{ position: "absolute", top: 0, bottom: 0, left: 54, width: 2, backgroundColor: "#b5403a66" }} />
        <div
          style={{
            position: "absolute", inset: 0,
            backgroundImage: `url(${staticFile("fibra.png")})`,
            backgroundSize: "128px 128px", opacity: 0.5, mixBlendMode: "multiply",
          }}
        />
      </>
    );
  }
  if (piel.textura === "scanline") {
    return (
      <>
        <div
          style={{
            position: "absolute", inset: 0,
            backgroundImage: "repeating-linear-gradient(0deg, rgba(255,255,255,0.028) 0px, rgba(255,255,255,0.028) 1px, transparent 1px, transparent 4px)",
          }}
        />
        {/* el reflejo del cristal: una diagonal muy suave en la esquina de arriba */}
        <div
          style={{
            position: "absolute", inset: 0,
            background: "linear-gradient(118deg, rgba(255,255,255,0.065) 0%, rgba(255,255,255,0) 34%)",
          }}
        />
      </>
    );
  }
  const tile = piel.textura === "fibra" ? "fibra.png" : "grano.png";
  return (
    <div
      style={{
        position: "absolute", inset: 0,
        backgroundImage: `url(${staticFile(tile)})`,
        backgroundSize: piel.textura === "fibra" ? "160px 160px" : "96px 96px",
        opacity: piel.textura === "fibra" ? 0.62 : 0.5,
        mixBlendMode: piel.soporteClaro ? "multiply" : "overlay",
      }}
    />
  );
};

// ------------------------------------------------------------------ la plancha

/**
 * El soporte físico donde vive lo que se ve. Es la pieza que hace que dos reels con la misma
 * estructura no se parezcan: una hoja de papel, una plancha fotográfica, un plano técnico, un
 * cartel impreso o una pantalla.
 *
 * El `filtroObjeto` va en un div INTERIOR y no en la plancha: puesto fuera, el `invert` de la
 * piel de papel invertía también el propio papel y salía una hoja negra.
 */
/**
 * El ancho de la plancha, y de ahí el presupuesto de ancho de lo que va dentro
 * (`anchoDeContenido`). 968 px sobre un lienzo de 1080 deja 56 px de aire a cada lado: lo
 * suficiente para que se lea como un objeto apoyado y no como un recorte a sangre.
 */
export const ANCHO_PLANCHA = 880;

/**
 * Las cuatro cruces de registro y las cotas del borde. Son lo que convierte un recuadro con
 * borde fino en una hoja de especificación: el material técnico no se reconoce por el color,
 * se reconoce porque está MEDIDO.
 */
const MarcasDeCota: React.FC<{ acento: string }> = ({ acento }) => {
  const trazo = "rgba(214,222,235,0.42)";
  const cruz = (estilo: React.CSSProperties) => (
    <div style={{ position: "absolute", width: 26, height: 26, ...estilo }}>
      <div style={{ position: "absolute", top: 12, left: 0, right: 0, height: 1, backgroundColor: trazo }} />
      <div style={{ position: "absolute", left: 12, top: 0, bottom: 0, width: 1, backgroundColor: trazo }} />
    </div>
  );
  return (
    <>
      {cruz({ top: 10, left: 10 })}
      {cruz({ top: 10, right: 10 })}
      {cruz({ bottom: 10, left: 10 })}
      {cruz({ bottom: 10, right: 10 })}
      {/* la cota de arriba: dos topes y la línea entre ellos */}
      <div style={{ position: "absolute", top: 22, left: 58, right: 58, height: 1, backgroundColor: trazo, opacity: 0.6 }} />
      <div style={{ position: "absolute", top: 17, left: 58, width: 1, height: 11, backgroundColor: trazo }} />
      <div style={{ position: "absolute", top: 17, right: 58, width: 1, height: 11, backgroundColor: trazo }} />
      {/* la escala lateral: diez marcas a la izquierda */}
      {Array.from({ length: 10 }, (_, i) => (
        <div
          key={i}
          style={{
            position: "absolute", left: 10, top: `${8 + i * 9}%`,
            width: i % 5 === 0 ? 20 : 11, height: 1,
            backgroundColor: i % 5 === 0 ? acento : trazo,
            opacity: i % 5 === 0 ? 0.75 : 0.5,
          }}
        />
      ))}
    </>
  );
};

export const Plancha: React.FC<{
  piel: Piel; acento: string; ancho?: number | string;
  /**
   * `false` para lo que ya está escrito en la tinta de la piel (una palabra gigante, una
   * cifra, la tarjeta final). Ver `esVistaDeTexto` en `socio/vistas.tsx`.
   */
  filtrar?: boolean;
  /** Alto mínimo. Sube cuando la hoja lleva además el texto escrito encima. */
  minAlto?: number;
  children: React.ReactNode;
}> = ({ piel, acento, ancho, filtrar = true, minAlto = 560, children }) => {
  const registro = piel.material === "imprenta";
  /*
    Un soporte propio (papel, cartel) necesita TAMAÑO DE SOPORTE. La primera versión dejaba
    que la hoja se encogiera hasta el tamaño de su texto y en la hoja de contacto se leían
    ocho tarjetas de visita flotando en negro, no una página escrita a máquina. Es el mismo
    error que ya se corrigió en `Partido` ("dos cajas del alto de su texto"). Las pieles de
    soporte oscuro no lo necesitan: ahí la plancha es el marco del objeto, no una página.
  */
  const propio = piel.plancha === "siempre";
  return (
    <div
      style={{
        position: "relative",
        /*
          `border-box` o el ancho miente. Con la caja por defecto, `width: 872` más 46 px de
          relleno por lado más el margen de 16 px de la copia fotográfica son 996 px reales;
          escalados por 1,16 se salen del lienzo de 1080 por los dos lados. Quien reparte el
          sitio (`LUGAR`) razona en píxeles de pantalla, así que la caja tiene que medir lo
          que dice que mide.
        */
        boxSizing: "border-box",
        width: ancho ?? (propio ? ANCHO_PLANCHA : undefined),
        minHeight: propio ? minAlto : undefined,
        display: propio ? "flex" : undefined,
        flexDirection: propio ? "column" : undefined,
        justifyContent: propio ? "center" : undefined,
        maxWidth: ANCHO_PLANCHA,
        padding: piel.relleno,
        background: piel.soporte,
        border: piel.borde,
        borderRadius: piel.radio,
        // el desfase de registro: una pasada de tinta del acento 5 px corrida, plana y dura,
        // que es exactamente lo que delata un cartel impreso de verdad
        boxShadow: registro ? `11px 11px 0 0 ${acento}, 22px 22px 0 0 rgba(0,0,0,0.5)` : piel.sombra,
        rotate: `${piel.giro}deg`,
        overflow: "hidden",
      }}
    >
      <Textura piel={piel} acento={acento} />
      {piel.material === "tecnico" && <MarcasDeCota acento={acento} />}
      {/*
        Solo el PRIMER hijo pasa por el filtro de material; lo que venga detrás (el subtítulo
        escrito en el soporte) se dibuja en su tinta y no se invierte.
      */}
      {React.Children.map(children, (hijo, i) =>
        i === 0
          ? <div style={{ position: "relative", filter: filtrar ? piel.filtroObjeto : "none" }}>{hijo}</div>
          : hijo)}
    </div>
  );
};

// ------------------------------------------------------------------ la esquina

/**
 * La esquina. Antes era UNA para los seis reels: `● RÓTULO … @elsociotuia` arriba, y solo
 * cambiaba la palabra. Es además el tic tipográfico más reconocible de una pieza hecha por
 * IA — una etiqueta en versalitas espaciadas encima de todo.
 *
 * Ahora la FORMA la decide el formato (la piel) y el TEXTO lo sigue decidiendo el visual (el
 * cromo). Dos ejes distintos pintando la misma esquina: ocho formas × seis textos. Y en tres
 * de los ocho formatos no hay esquina ninguna, que es la variante más barata de todas.
 */
export const Esquina: React.FC<{ piel: Piel; rotulo: string; acento: string; arriba: number }> = ({
  piel, rotulo, acento, arriba,
}) => {
  if (piel.esquina === "ninguna") return null;

  if (piel.esquina === "sello") {
    // Sello de goma dentro de zona segura IG (debajo de notch/cámara y lejos del borde derecho).
    return (
      <div style={{ position: "absolute", top: Math.max(204, arriba - 26), right: 86, rotate: "-4deg", opacity: 0.9 }}>
        <div
          style={{
            padding: "12px 22px 10px",
            border: `4px double ${acento}`,
            borderRadius: 5,
            fontFamily: piel.fuenteUI,
            fontSize: 30,
            fontWeight: 700,
            letterSpacing: "0.05em",
            color: acento,
            textAlign: "center",
            lineHeight: 1.08,
          }}
        >
          {rotulo}
          <div style={{ fontSize: 19, letterSpacing: "0.08em", opacity: 0.78, marginTop: 4 }}>@elsociotuia</div>
        </div>
      </div>
    );
  }

  if (piel.esquina === "pie") {
    // Crédito editorial arriba a la izquierda (en bottom: 112 lo tapaba el caption de IG).
    return (
      <div
        style={{
          position: "absolute", top: Math.max(212, arriba - 18), left: 82,
          display: "flex", alignItems: "center", gap: 16,
          fontFamily: piel.fuenteUI, fontSize: 24, color: PALETA.textoApagado,
        }}
      >
        <div style={{ width: 48, height: 1, backgroundColor: acento }} />
        <span>{rotulo}</span>
        <span style={{ opacity: 0.45 }}>@elsociotuia</span>
      </div>
    );
  }

  return (
    <div
      style={{
        position: "absolute", top: Math.max(210, arriba - 20), left: 82, right: 82,
        display: "flex", justifyContent: "space-between",
        fontFamily: piel.fuenteUI, fontSize: 24, letterSpacing: "0.1em", color: PALETA.textoApagado,
      }}
    >
      <span>
        <span style={{ color: acento }}>●</span> {rotulo}
      </span>
      <span>@elsociotuia</span>
    </div>
  );
};

// ------------------------------------------------------------------ el logo, en su material

/**
 * El logo, según sobre qué esté.
 *
 * Sobre fondo oscuro va con su disco, como siempre. Sobre un soporte claro va **sin disco y
 * sin filtro**: el dibujo (cabeza negra, sombrero y gafas blancos, corbata roja) ya funciona
 * sobre papel, y lo único que estorbaba era el disco oscuro de detrás. El primer intento lo
 * invertía todo para "adaptarlo" y lo que conseguía era dejar el disco BLANCO encima del
 * papel amarillo — que es como un sello puesto sobre una pegatina.
 */
export const LogoEnPiel: React.FC<{ piel: Piel; alto: number }> = ({ piel, alto }) => (
  <LogoSocio alto={piel.soporteClaro ? alto * 1.34 : alto} sinDisco={piel.soporteClaro} />
);
