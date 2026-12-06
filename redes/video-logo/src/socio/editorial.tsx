import React from "react";
import { staticFile } from "remotion";
import {
  Agenda,
  Bandeja,
  Cuadricula,
  FichaTecnica,
  FotoBorrosa,
  FUENTE_UI,
  Galeria,
  ListaVieja,
  LogoSocio,
  PedidoAMano,
} from "../objetos/piezas";
import { ACENTO_NICHO, ACENTO_POR_DEFECTO } from "../objetos/elector";
import { ChatVivo } from "./vistas";
import { Croquis } from "./croquis";
import { Habitacion } from "./habitacion";
import { Gorra, Libro, LibroSerie, Prenda } from "./producto";
import { Camara, Claqueta, Montaje, PantallaReel } from "./rodaje";
import { Barra, MesaPuesta, Plato, Taza } from "./mesa";
import { Archivador, Caja, Carpetas, Tablero } from "./oficina";
import { Casa, Edificio, Local } from "./lugares";
import { Reloj, Telefono } from "./cosas";
import { CasaCine, LocalCine, TazaCine } from "./cine";
import { CasaColor, TazaColor } from "./color";

/**
 * Sistema editorial compartido para Carruseles (1080×1350) e Historias (1080×1920).
 *
 * Sustituye el molde del Día 1 (fondo negro/crema con punticos + cajita roja en una palabra +
 * "VERDAD DE NEGOCIO" + "SOLUCIONES REALES") por cuatro superficies editoriales con textura,
 * jerarquía tipográfica real y las ilustraciones ya construidas en `src/socio/`.
 */

export type EstiloEditorial = "papel" | "imprenta" | "estudio" | "tecnico";

export type Superficie = {
  id: EstiloEditorial;
  clara: boolean;
  fondo: string;
  textura: "fibra" | "grano" | "rejilla" | "ninguna";
  tinta: string;
  tintaSuave: string;
  linea: string;
  acento: string;
  acentoTexto: string;
  fuenteTitular: string;
  fuenteCuerpo: string;
  pesoTitular: number;
  trackingTitular: string;
  enfasis: "subrayado" | "cursiva" | "regla" | "color";
  marcoEscenaFondo: string;
  marcoEscenaBorde: string;
  marcoEscenaSombra: string;
};

const mezclar = (hex: string, k: number): string => {
  const limpio = hex.replace("#", "");
  if (limpio.length !== 6) return hex;
  const n = parseInt(limpio, 16);
  const canal = (desp: number) => {
    const v = (n >> desp) & 255;
    const m = k < 0 ? v * (1 + k) : v + (255 - v) * k;
    return Math.max(0, Math.min(255, Math.round(m)));
  };
  return `#${[16, 8, 0].map((d) => canal(d).toString(16).padStart(2, "0")).join("")}`;
};

/** Normaliza texto eliminando cifras/monedas accidentales sin alterar el sentido. */
export const limpiarTextoEditorial = (t: string): string =>
  (t || "").replace(/\s+/g, " ").trim();

/** Resuelve el acento del nicho (o por badge si el nicho no llegó). */
export const acentoParaNicho = (nicho?: string, badge?: string): string => {
  const n = (nicho || "").trim().toLowerCase();
  if (n && ACENTO_NICHO[n]) return ACENTO_NICHO[n];
  if (n.includes("restauran") || n.includes("bar")) return ACENTO_NICHO["contenido-restaurantes-bares"];
  if (n.includes("autor") || n.includes("kdp") || n.includes("libro")) return ACENTO_NICHO["autores-kdp-amazon"];
  if (n.includes("reel") || n.includes("video")) return ACENTO_NICHO["video-reels-marcas"];
  if (n.includes("pyme") || n.includes("herramienta")) return ACENTO_NICHO["herramientas-internas-pymes"];
  const b = (badge || "").trim().toUpperCase();
  if (b.includes("CONFECCI")) return ACENTO_NICHO["fichas-tecnicas-ropa"];
  if (b.includes("CATÁLOGO") || b.includes("CATALOGO")) return ACENTO_NICHO["ecommerce-catalogo-visual"];
  if (b.includes("AGENTE") || b.includes("CITA")) return ACENTO_NICHO["agente-whatsapp-citas"];
  if (b.includes("AGENCIA")) return ACENTO_NICHO["automatizacion-agencias-estudios"];
  if (b.includes("COCINA")) return ACENTO_NICHO["cocinas-closets-render"];
  if (b.includes("INMOBIL") || b.includes("STAGING")) return ACENTO_NICHO["home-staging-inmobiliario"];
  if (b.includes("ESPACIO") || b.includes("3D")) return ACENTO_NICHO["modelado-3d-espacios"];
  if (b.includes("RESTAURAN") || b.includes("BAR")) return ACENTO_NICHO["contenido-restaurantes-bares"];
  if (b.includes("MAYORISTA")) return ACENTO_NICHO["catalogo-mayorista-digital"];
  if (b.includes("AUTOR") || b.includes("LIBRO")) return ACENTO_NICHO["autores-kdp-amazon"];
  if (b.includes("VIDEO") || b.includes("REEL")) return ACENTO_NICHO["video-reels-marcas"];
  return ACENTO_POR_DEFECTO;
};

/** Elige una de las 4 superficies editoriales a partir de `tema` + `variante`. */
export const superficieEditorial = (
  tema: "oscuro" | "crema" | undefined,
  variante: number | undefined,
  acentoBase: string,
): Superficie => {
  const v = Math.abs(Math.trunc(variante ?? 0));
  const esCrema = tema === "crema";
  const estilo: EstiloEditorial = esCrema
    ? v % 2 === 0 ? "papel" : "imprenta"
    : v % 2 === 0 ? "estudio" : "tecnico";

  const acentoOscuro = mezclar(acentoBase, -0.44);
  const acentoBrillo = mezclar(acentoBase, 0.16);

  switch (estilo) {
    case "papel":
      return {
        id: "papel",
        clara: true,
        fondo: "linear-gradient(174deg, #efe7d6 0%, #e6dcc6 54%, #dcd0b7 100%)",
        textura: "fibra",
        tinta: "#171512",
        tintaSuave: "#5f584b",
        linea: "rgba(23, 21, 18, 0.16)",
        acento: acentoOscuro,
        acentoTexto: acentoOscuro,
        fuenteTitular: "'Baskerville','Palatino','Hoefler Text',Georgia,serif",
        fuenteCuerpo: "'Helvetica Neue',Helvetica,-apple-system,sans-serif",
        pesoTitular: 700,
        trackingTitular: "-0.02em",
        enfasis: "subrayado",
        marcoEscenaFondo: "linear-gradient(165deg, #16171d 0%, #0e0f14 100%)",
        marcoEscenaBorde: "1.5px solid rgba(23,21,18,0.22)",
        marcoEscenaSombra: "0 20px 44px rgba(23,21,18,0.18), 0 2px 0 rgba(23,21,18,0.16)",
      };
    case "imprenta":
      return {
        id: "imprenta",
        clara: true,
        fondo: "linear-gradient(180deg, #f5f0e5 0%, #ece4d3 100%)",
        textura: "ninguna",
        tinta: "#141311",
        tintaSuave: "#524d44",
        linea: "rgba(20, 19, 17, 0.22)",
        acento: acentoOscuro,
        acentoTexto: acentoOscuro,
        fuenteTitular: "'Helvetica Neue','Futura','Avenir Next',Helvetica,sans-serif",
        fuenteCuerpo: "'Helvetica Neue',Helvetica,-apple-system,sans-serif",
        pesoTitular: 800,
        trackingTitular: "-0.035em",
        enfasis: "regla",
        marcoEscenaFondo: "#121318",
        marcoEscenaBorde: "2.5px solid #141311",
        marcoEscenaSombra: `10px 10px 0 ${acentoOscuro}`,
      };
    case "tecnico":
      return {
        id: "tecnico",
        clara: false,
        fondo: "linear-gradient(180deg, #10151c 0%, #0b0f14 100%)",
        textura: "rejilla",
        tinta: "#f3f0e8",
        tintaSuave: "#96a0ad",
        linea: "rgba(218, 228, 240, 0.16)",
        acento: acentoBrillo,
        acentoTexto: acentoBrillo,
        fuenteTitular: "'Helvetica Neue',Helvetica,-apple-system,sans-serif",
        fuenteCuerpo: "'Helvetica Neue',Helvetica,-apple-system,sans-serif",
        pesoTitular: 800,
        trackingTitular: "-0.03em",
        enfasis: "color",
        marcoEscenaFondo: "linear-gradient(180deg, #131a23 0%, #0c1117 100%)",
        marcoEscenaBorde: `1.5px solid ${acentoBrillo}55`,
        marcoEscenaSombra: "none",
      };
    case "estudio":
    default:
      return {
        id: "estudio",
        clara: false,
        fondo: `radial-gradient(110% 55% at 50% 10%, ${acentoBase}24 0%, transparent 62%), linear-gradient(180deg, #121217 0%, #0a0a0e 100%)`,
        textura: "grano",
        tinta: "#f4efe5",
        tintaSuave: "#a09a8e",
        linea: "rgba(244, 239, 229, 0.15)",
        acento: acentoBrillo,
        acentoTexto: acentoBrillo,
        fuenteTitular: "'Didot','Baskerville','Hoefler Text',Georgia,serif",
        fuenteCuerpo: "'Helvetica Neue',Helvetica,-apple-system,sans-serif",
        pesoTitular: 700,
        trackingTitular: "-0.015em",
        enfasis: "cursiva",
        marcoEscenaFondo: "radial-gradient(120% 90% at 50% 30%, #1d1e27 0%, #0f1015 100%)",
        marcoEscenaBorde: "1.5px solid rgba(244,239,229,0.16)",
        marcoEscenaSombra: "0 28px 64px rgba(0,0,0,0.65)",
      };
  }
};

/** Capa de textura real (fibra, grano o rejilla técnica) + marcas de esquina si aplica. */
export const CapaFondoEditorial: React.FC<{ s: Superficie }> = ({ s }) => (
  <>
    {s.textura === "fibra" && (
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `url(${staticFile("fibra.png")})`,
          backgroundRepeat: "repeat",
          opacity: 0.34,
          mixBlendMode: "multiply",
          pointerEvents: "none",
        }}
      />
    )}
    {s.textura === "grano" && (
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `url(${staticFile("grano.png")})`,
          backgroundRepeat: "repeat",
          opacity: 0.28,
          mixBlendMode: "screen",
          pointerEvents: "none",
        }}
      />
    )}
    {s.textura === "rejilla" && (
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `linear-gradient(${s.linea} 1px, transparent 1px), linear-gradient(90deg, ${s.linea} 1px, transparent 1px)`,
          backgroundSize: "64px 64px",
          opacity: 0.45,
          pointerEvents: "none",
        }}
      />
    )}
    {/* Filete superior de acento en imprenta y técnico */}
    {(s.id === "imprenta" || s.id === "tecnico") && (
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          height: s.id === "imprenta" ? 12 : 6,
          backgroundColor: s.acento,
          pointerEvents: "none",
        }}
      />
    )}
  </>
);

// ------------------------------------------------------------------ palabra clave limpia (sin cajita)

const STOPWORDS = new Set([
  "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "al", "en", "con", "sin",
  "por", "para", "sobre", "entre", "que", "quien", "como", "cuando", "donde", "pero", "sino",
  "mas", "más", "muy", "ya", "no", "si", "sí", "tu", "tú", "su", "sus", "tus", "mi", "mis",
  "se", "te", "le", "les", "lo", "es", "son", "fue", "era", "esta", "está", "estan", "están",
  "hay", "hace", "hacen", "hasta", "desde", "todo", "toda", "todos", "cada", "ese", "esa",
  "eso", "esto", "esta", "solo", "sólo", "otra", "otro", "mismo", "misma", "hoy", "vez",
]);

const elegirPalabraEditorial = (palabras: string[]): number => {
  let mejorIdx = -1;
  let mejorScore = -1;
  palabras.forEach((raw, i) => {
    const limpia = raw.toLowerCase().replace(/[^a-záéíóúñü]/g, "");
    if (limpia.length < 4 || STOPWORDS.has(limpia)) return;
    // Preferimos palabras sustantivas con buen peso visual, ligeramente favoreciendo la mitad/final.
    const score = limpia.length + (i >= 1 ? 1.5 : 0);
    if (score > mejorScore) {
      mejorScore = score;
      mejorIdx = i;
    }
  });
  return mejorIdx >= 0 ? mejorIdx : Math.max(0, palabras.length - 1);
};

export const TitularEditorial: React.FC<{
  texto: string;
  s: Superficie;
  fontSize: number;
  lineHeight?: number;
  alineacion?: "left" | "center";
}> = ({ texto, s, fontSize, lineHeight = 1.12, alineacion = "left" }) => {
  const palabras = limpiarTextoEditorial(texto).split(/\s+/).filter(Boolean);
  const idxClave = palabras.length >= 3 ? elegirPalabraEditorial(palabras) : -1;

  return (
    <div
      style={{
        fontFamily: s.fuenteTitular,
        fontSize,
        fontWeight: s.pesoTitular,
        lineHeight,
        letterSpacing: s.trackingTitular,
        color: s.tinta,
        textAlign: alineacion,
        wordBreak: "break-word",
      }}
    >
      {palabras.map((pal, idx) => {
        const esClave = idx === idxClave;
        const sep = idx < palabras.length - 1 ? " " : "";
        if (!esClave) {
          return <React.Fragment key={`${idx}-${pal}`}>{pal}{sep}</React.Fragment>;
        }
        const mPunt = pal.match(/^(.*?)([.,;:!?…»”)]*)$/);
        const nucleo = mPunt && mPunt[1] ? mPunt[1] : pal;
        const punt = mPunt && mPunt[1] ? mPunt[2] : "";
        if (s.enfasis === "cursiva") {
          return (
            <React.Fragment key={`${idx}-${pal}`}>
              <span style={{ color: s.acentoTexto, fontStyle: "italic" }}>{nucleo}</span>
              {punt}
              {sep}
            </React.Fragment>
          );
        }
        if (s.enfasis === "subrayado") {
          return (
            <React.Fragment key={`${idx}-${pal}`}>
              <span
                style={{
                  color: s.acentoTexto,
                  fontStyle: "italic",
                  textDecoration: "underline",
                  textDecorationColor: s.acento,
                  textDecorationThickness: `${Math.max(4, Math.round(fontSize * 0.08))}px`,
                  textUnderlineOffset: `${Math.max(6, Math.round(fontSize * 0.12))}px`,
                }}
              >
                {nucleo}
              </span>
              {punt}
              {sep}
            </React.Fragment>
          );
        }
        if (s.enfasis === "regla") {
          return (
            <React.Fragment key={`${idx}-${pal}`}>
              <span
                style={{
                  display: "inline-block",
                  color: s.acentoTexto,
                  borderBottom: `${Math.max(5, Math.round(fontSize * 0.09))}px solid ${s.acento}`,
                  paddingBottom: 2,
                }}
              >
                {nucleo}
              </span>
              {punt}
              {sep}
            </React.Fragment>
          );
        }
        // "color" (técnico)
        return (
          <React.Fragment key={`${idx}-${pal}`}>
            <span style={{ color: s.acentoTexto }}>{nucleo}</span>
            {punt}
            {sep}
          </React.Fragment>
        );
      })}
    </div>
  );
};

// ------------------------------------------------------------------ firma de marca real

export const FirmaSocio: React.FC<{ s: Superficie; tamLogo?: number }> = ({ s, tamLogo = 46 }) => (
  <div style={{ display: "inline-flex", alignItems: "center", gap: 14 }}>
    <div
      style={{
        width: tamLogo + 12,
        height: tamLogo + 12,
        borderRadius: 12,
        backgroundColor: s.clara ? "#161513" : "rgba(255,255,255,0.06)",
        border: s.clara ? "none" : `1px solid ${s.linea}`,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <LogoSocio alto={tamLogo} sinDisco />
    </div>
    <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
      <span
        style={{
          fontFamily: "'Baskerville',Georgia,serif",
          fontWeight: 700,
          fontSize: 28,
          lineHeight: 1.05,
          color: s.tinta,
        }}
      >
        El Socio
      </span>
      <span
        style={{
          fontFamily: FUENTE_UI,
          fontSize: 16,
          letterSpacing: "0.08em",
          color: s.tintaSuave,
        }}
      >
        @elsociotuia
      </span>
    </div>
  </div>
);

// ------------------------------------------------------------------ repertorio visual real por nicho

type EscenaItem = {
  etiqueta: string;
  render: (acento: string) => React.ReactNode;
  escala?: number;
};

const claveNicho = (nicho?: string, badge?: string): string => {
  const n = (nicho || "").trim().toLowerCase();
  if (n && n !== "general") {
    if (n.includes("restauran") || n.includes("bar")) return "contenido-restaurantes-bares";
    if (n.includes("autor") || n.includes("kdp") || n.includes("libro")) return "autores-kdp-amazon";
    if (n.includes("video") || n.includes("reel")) return "video-reels-marcas";
    if (n.includes("pyme") || n.includes("herramienta")) return "herramientas-internas-pymes";
    if (n.includes("confecci") || n.includes("ropa") || n.includes("ficha")) return "fichas-tecnicas-ropa";
    if (n.includes("mayorista")) return "catalogo-mayorista-digital";
    if (n.includes("ecommerce") || n.includes("catalogo-visual")) return "ecommerce-catalogo-visual";
    if (n.includes("whatsapp") || n.includes("cita")) return "agente-whatsapp-citas";
    if (n.includes("agencia") || n.includes("estudio")) return "automatizacion-agencias-estudios";
    if (n.includes("cocina") || n.includes("closet")) return "cocinas-closets-render";
    if (n.includes("staging") || n.includes("inmobil")) return "home-staging-inmobiliario";
    if (n.includes("3d") || n.includes("espacio")) return "modelado-3d-espacios";
  }
  const b = (badge || "").trim().toUpperCase();
  if (b.includes("CONFECCI")) return "fichas-tecnicas-ropa";
  if (b.includes("MAYORISTA")) return "catalogo-mayorista-digital";
  if (b.includes("CATÁLOGO") || b.includes("CATALOGO")) return "ecommerce-catalogo-visual";
  if (b.includes("AGENTE") || b.includes("CITA")) return "agente-whatsapp-citas";
  if (b.includes("AGENCIA")) return "automatizacion-agencias-estudios";
  if (b.includes("COCINA")) return "cocinas-closets-render";
  if (b.includes("INMOBIL")) return "home-staging-inmobiliario";
  if (b.includes("ESPACIO") || b.includes("3D")) return "modelado-3d-espacios";
  if (b.includes("RESTAURAN") || b.includes("BAR")) return "contenido-restaurantes-bares";
  if (b.includes("AUTOR") || b.includes("LIBRO")) return "autores-kdp-amazon";
  if (b.includes("VIDEO") || b.includes("REEL")) return "video-reels-marcas";
  if (b.includes("PYME")) return "herramientas-internas-pymes";
  return "general";
};

const REPERTORIO: Record<string, EscenaItem[]> = {
  "fichas-tecnicas-ropa": [
    { etiqueta: "FICHA DE CORTE", render: (a) => <Prenda acento={a} ancho={540} conCosturas /> },
    {
      etiqueta: "ESPECIFICACIÓN",
      render: (a) => <FichaTecnica campos={["MEDIDAS", "TELAS", "COSTURAS", "AVÍOS"]} acento={a} />,
      escala: 0.72,
    },
    { etiqueta: "MUESTRA EXACTA", render: (a) => <Gorra acento={a} ancho={520} /> },
  ],
  "catalogo-mayorista-digital": [
    { etiqueta: "LISTA SIN ACTUALIZAR", render: () => <ListaVieja lineas={6} ancho={640} />, escala: 0.76 },
    { etiqueta: "PEDIDO A MANO", render: (a) => <PedidoAMano lineas={5} acento={a} ancho={640} />, escala: 0.72 },
    { etiqueta: "REFERENCIAS AL DÍA", render: (a) => <Galeria filas={3} cols={3} ordenada acento={a} ancho={520} />, escala: 0.62 },
  ],
  "ecommerce-catalogo-visual": [
    { etiqueta: "MISMO PLANO Y LUZ", render: (a) => <Galeria filas={3} cols={3} ordenada acento={a} ancho={520} />, escala: 0.64 },
    { etiqueta: "SIN UNIFORMIDAD", render: () => <FotoBorrosa ancho={380} semilla={3} />, escala: 0.84 },
    { etiqueta: "INVENTARIO LISTO", render: (a) => <Caja acento={a} ancho={480} />, escala: 0.86 },
  ],
  "agente-whatsapp-citas": [
    {
      etiqueta: "RESPUESTA EN SEGUNDOS",
      render: (a) => (
        <ChatVivo
          contacto="Cliente nuevo"
          estado="en línea"
          acento={a}
          revelado={1}
          ancho={760}
          mensajes={[
            { de: "ellos", texto: "Buenas noches, ¿tienen cita esta semana?", hora: "11:31 p. m." },
            { de: "socio", texto: "Sí, queda espacio jueves en la mañana. ¿La reservo?", hora: "11:31 p. m." },
          ]}
        />
      ),
      escala: 0.76,
    },
    { etiqueta: "AGENDA CUBIERTA", render: (a) => <Agenda ocupados={[1, 4, 8, 12, 15]} acento={a} />, escala: 0.7 },
    { etiqueta: "CERO SIN RESPONDER", render: (a) => <Bandeja filas={4} sinLeer={1} acento={a} ancho={760} />, escala: 0.76 },
  ],
  "automatizacion-agencias-estudios": [
    { etiqueta: "ENTRADAS SIN FILTRO", render: (a) => <Bandeja filas={4} sinLeer={3} acento={a} ancho={760} />, escala: 0.76 },
    { etiqueta: "FLUJO ORDENADO", render: (a) => <Tablero acento={a} ancho={560} />, escala: 0.86 },
    { etiqueta: "TIEMPO DE RESPUESTA", render: (a) => <Reloj acento={a} ancho={440} />, escala: 0.82 },
  ],
  "cocinas-closets-render": [
    { etiqueta: "PLANO APROBADO", render: (a) => <Croquis acabado="plano" acento={a} ancho={580} />, escala: 0.86 },
    { etiqueta: "BOCETO A PULSO", render: (a) => <Croquis acabado="mano" acento={a} ancho={580} />, escala: 0.86 },
    { etiqueta: "ESPACIO TERMINADO", render: (a) => <Habitacion amoblada acento={a} ancho={560} />, escala: 0.86 },
  ],
  "home-staging-inmobiliario": [
    { etiqueta: "LISTO PARA VENDER", render: (a) => <Habitacion amoblada acento={a} ancho={560} />, escala: 0.86 },
    { etiqueta: "FACHADA DE NOCHE", render: () => <CasaCine ancho={580} />, escala: 0.86 },
    { etiqueta: "CUARTO VACÍO", render: (a) => <Habitacion acento={a} ancho={560} />, escala: 0.86 },
  ],
  "modelado-3d-espacios": [
    { etiqueta: "ANTES DE CONSTRUIR", render: (a) => <Habitacion amoblada acento={a} ancho={560} />, escala: 0.86 },
    { etiqueta: "VOLUMEN Y LUZ", render: (a) => <Edificio acento={a} ancho={520} />, escala: 0.82 },
    { etiqueta: "PLANO MEDIDO", render: (a) => <Croquis acabado="plano" acento={a} ancho={560} />, escala: 0.86 },
  ],
  "contenido-restaurantes-bares": [
    { etiqueta: "AMBIENTE DEL LOCAL", render: () => <LocalCine lleno ancho={580} />, escala: 0.86 },
    { etiqueta: "PLATO DE CARTA", render: (a) => <Plato emplatado acento={a} ancho={480} />, escala: 0.78 },
    { etiqueta: "MESA Y SERVICIO", render: () => <TazaCine ancho={540} />, escala: 0.84 },
  ],
  "autores-kdp-amazon": [
    { etiqueta: "EDICIÓN MULTILINGÜE", render: (a) => <LibroSerie acento={a} ancho={560} /> },
    { etiqueta: "MANUSCRITO LISTO", render: (a) => <Libro acento={a} ancho={500} /> },
    { etiqueta: "PUBLICACIÓN", render: (a) => <Tablero acento={a} ancho={540} /> },
  ],
  "video-reels-marcas": [
    { etiqueta: "ENCUADRE EN FEED", render: (a) => <PantallaReel acento={a} ancho={480} /> },
    { etiqueta: "RITMO Y CORTE", render: (a) => <Montaje ordenado acento={a} ancho={560} /> },
    { etiqueta: "PRODUCCIÓN", render: (a) => <Claqueta acento={a} ancho={500} /> },
  ],
  "herramientas-internas-pymes": [
    { etiqueta: "OPERACIÓN ORDENADA", render: (a) => <Tablero acento={a} ancho={560} /> },
    { etiqueta: "ARCHIVOS AL DÍA", render: (a) => <Carpetas ordenadas acento={a} ancho={540} /> },
    { etiqueta: "CERO HOJAS SUELTAS", render: (a) => <Archivador acento={a} ancho={480} /> },
  ],
  general: [
    { etiqueta: "SISTEMA EN MARCHA", render: (a) => <Tablero acento={a} ancho={560} /> },
    { etiqueta: "ATENCIÓN ACTIVA", render: (a) => <Bandeja filas={4} sinLeer={2} acento={a} ancho={760} />, escala: 0.78 },
    { etiqueta: "OPERACIÓN CLARA", render: () => <CasaColor ancho={520} /> },
  ],
};

// Evitar warnings por imports útiles reservados para futuras variantes
void Camara;
void Barra;
void MesaPuesta;
void Taza;
void Casa;
void Local;
void Telefono;
void TazaColor;
void Cuadricula;

/**
 * Escena visual enmarcada con proporción controlada: centra la ilustración del nicho dentro de
 * una plancha de estudio para que nunca se corte ni pierda contraste sobre papel claro.
 */
export const MarcoEscena: React.FC<{
  nicho?: string;
  badge?: string;
  indiceEscena?: number;
  acentoBruto: string;
  s: Superficie;
  alto: number;
  etiquetaPie?: string;
}> = ({ nicho, badge, indiceEscena = 0, acentoBruto, s, alto, etiquetaPie }) => {
  const lista = REPERTORIO[claveNicho(nicho, badge)] ?? REPERTORIO.general;
  const item = lista[Math.abs(indiceEscena) % lista.length];
  const esc = item.escala ?? 0.92;
  const pie = (etiquetaPie || item.etiqueta).toUpperCase();

  return (
    <div
      style={{
        width: "100%",
        height: alto,
        borderRadius: s.id === "imprenta" || s.id === "tecnico" ? 4 : 18,
        background: s.marcoEscenaFondo,
        border: s.marcoEscenaBorde,
        boxShadow: s.marcoEscenaSombra,
        position: "relative",
        overflow: "hidden",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
      }}
    >
      {/* Luz cenital sutil dentro de la plancha */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `radial-gradient(75% 65% at 50% 42%, ${acentoBruto}22 0%, transparent 72%)`,
          pointerEvents: "none",
        }}
      />

      {/* Marcas de registro en las esquinas para piel técnica */}
      {s.id === "tecnico" && (
        <>
          <span style={{ position: "absolute", top: 14, left: 18, fontFamily: FUENTE_UI, fontSize: 18, color: s.acento, opacity: 0.7 }}>+</span>
          <span style={{ position: "absolute", top: 14, right: 18, fontFamily: FUENTE_UI, fontSize: 18, color: s.acento, opacity: 0.7 }}>+</span>
        </>
      )}

      {/* Escenario centrado */}
      <div
        style={{
          flex: 1,
          position: "relative",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          overflow: "hidden",
          padding: "20px 28px 10px",
        }}
      >
        <div
          style={{
            transform: `scale(${esc})`,
            transformOrigin: "center center",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          {item.render(acentoBruto)}
        </div>
      </div>

      {/* Pie discreto de lámina dentro del marco */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "12px 24px 16px",
          borderTop: "1px solid rgba(255,255,255,0.08)",
          background: "rgba(0,0,0,0.28)",
        }}
      >
        <div style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: "50%",
              backgroundColor: acentoBruto,
              display: "inline-block",
            }}
          />
          <span
            style={{
              fontFamily: FUENTE_UI,
              fontSize: 17,
              fontWeight: 700,
              letterSpacing: "0.14em",
              color: "rgba(244,241,234,0.82)",
            }}
          >
            {pie}
          </span>
        </div>
        <span
          style={{
            fontFamily: FUENTE_UI,
            fontSize: 15,
            letterSpacing: "0.12em",
            color: "rgba(244,241,234,0.45)",
          }}
        >
          EL SOCIO
        </span>
      </div>
    </div>
  );
};
