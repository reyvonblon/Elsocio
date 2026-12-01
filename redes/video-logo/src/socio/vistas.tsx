import React from "react";
import {
  Agenda, Bandeja, BotonGrande, Cuadricula, FichaTecnica, FotoBorrosa, Galeria,
  FUENTE_UI, ListaVieja, NotaDeVoz, PALETA, PedidoAMano, Plano, Regla, Ventana,
} from "../objetos/piezas";
import type { MensajeChat, PiezaId, Ve } from "./tipos";
import type { Piel } from "./piel";
import { Croquis } from "./croquis";
import { Habitacion } from "./habitacion";
import { Gorra, Libro, LibroSerie, Prenda } from "./producto";
import { Camara, Claqueta, Montaje, PantallaReel } from "./rodaje";
import { Barra, MesaPuesta, Plato, Taza } from "./mesa";
import { Archivador, Caja, Carpetas, Tablero } from "./oficina";
import { Casa, Edificio, Local, MapaPunto } from "./lugares";
import { Carro, Gato, Perro, Persona, Reloj, Telefono } from "./cosas";
import { CasaAcabada, TazaAcabada } from "./acabado";
import { CasaColor, TazaColor } from "./color";
import { CasaCine, LocalCine, TazaCine } from "./cine";

/**
 * LO QUE SE VE. Una vista por cada `Ve` del guion.
 *
 * Regla de la skill: "si la voz habla de un número, se ve el número; si habla de un cliente
 * que no contesta, se ve ese momento". Por eso hay vistas que antes no existían — un número
 * grande, barras comparadas, una conversación con respuesta — y no solo el catálogo de
 * objetos quietos. Con catorce objetos ilustrados y ninguna forma de mostrar una cifra, toda
 * frase con un dato acababa sobre una ventana genérica.
 *
 * `revelado` (0..1) viene del verbo de animación: las vistas lo usan para destapar su propio
 * contenido escalonado (mensajes que llegan uno a uno, barras que crecen, números que suben).
 */

export const TEXTO_CLARO = PALETA.texto;

// ------------------------------------------------------------------ tipografía cinética

export const PalabraGigante: React.FC<{
  texto: string; sub?: string; tachado?: string; acento: string; trazo: number;
  piel: Piel; tinta: string; ancho: number;
}> = ({ texto, sub, tachado, acento, trazo, piel, tinta, ancho }) => {
  /*
    El tamaño lo manda la palabra más larga, no el largo total: "ya compraron" son 12
    caracteres y entraba en la regla de 170 px, pero "COMPRARON" sola mide 950 px y se salía
    del cuadro por los dos lados.

    El ancho medio por carácter ya NO es una constante (0,64 era el de la sans del sistema en
    mayúsculas): con una familia por formato, una Didot en caja alta mide bastante más que una
    Marker Felt en caja baja, y con 0,64 para todas la palabra se salía o quedaba enana. Es un
    ancho aproximado por familia, medido a ojo sobre las hojas de contacto — basta, porque solo
    decide el tamaño de arranque y la caja tiene 920 px de holgura.
  */
  const tieneMayus = piel.mayusculas || /[A-ZÁÉÍÓÚÑ]{4,}/.test(texto);
  const esAncha = /Typewriter|Courier|Mono|Menlo|Consolas|Didot|Futura/i.test(piel.fuente);
  const anchoChar = tieneMayus ? (esAncha ? 0.8 : 0.72) : (esAncha ? 0.64 : 0.56);
  const masLarga = Math.max(...texto.split(/\s+/).map((p) => p.length), 1);
  const maxPorAncho = Math.floor((ancho - 56) / (masLarga * anchoChar * piel.escalaTexto));
  const tam = Math.max(44, Math.min(texto.length > 18 ? 116 : 152, maxPorAncho));
  const tipo: React.CSSProperties = {
    fontFamily: piel.fuente,
    fontSize: Math.round(tam * piel.escalaTexto),
    fontWeight: piel.pesoTitular,
    fontStyle: piel.cursiva ? "italic" : "normal",
    lineHeight: piel.mayusculas ? 0.96 : 1.04,
    letterSpacing: piel.trackingTitular,
    textTransform: piel.mayusculas ? "uppercase" : "none",
    overflowWrap: "break-word",
    maxWidth: "100%",
  };
  return (
    <div style={{ width: ancho, maxWidth: ancho, boxSizing: "border-box", padding: "0 16px", display: "flex", flexDirection: "column", alignItems: "center", gap: 28 }}>
      <div style={{ position: "relative", textAlign: "center", maxWidth: "100%" }}>
        <div style={{ ...tipo, color: tinta }}>{texto}</div>
        {/*
          El tachado se dibuja con una COPIA encima, con line-through, descubierta de
          izquierda a derecha. Una barra absoluta solo cruzaba la primera línea: en
          "NO FUE EL TALLER", que ocupa dos, la frase quedaba medio tachada.
        */}
        {tachado && (
          <div
            style={{
              ...tipo,
              position: "absolute",
              inset: 0,
              color: tinta,
              textDecoration: "line-through",
              textDecorationColor: PALETA.marca,
              textDecorationThickness: 12,
              clipPath: `inset(0 ${(1 - trazo) * 100}% 0 0)`,
            }}
          >
            {texto}
          </div>
        )}
      </div>
      {sub && (
        <div style={{ fontFamily: piel.fuenteUI, fontSize: 34, letterSpacing: "0.08em", color: acento, textTransform: piel.mayusculas ? "uppercase" : "none", textAlign: "center", maxWidth: "100%", overflowWrap: "break-word" }}>
          {sub}
        </div>
      )}
    </div>
  );
};

// ------------------------------------------------------------------ datos

/** Saca la parte numérica de "48 h" o "3 de cada 4" para poder contarla. */
const cuentaHasta = (valor: string, desde: string | undefined, revelado: number): string => {
  const m = valor.match(/^(\D*)([\d.,]+)(.*)$/);
  if (!m) return valor;
  const fin = parseFloat(m[2].replace(/\./g, "").replace(",", "."));
  if (!isFinite(fin)) return valor;
  const ini = desde ? parseFloat(desde.replace(/[^\d.,]/g, "").replace(",", ".")) || 0 : 0;
  const v = ini + (fin - ini) * revelado;
  const dec = m[2].includes(",") ? 1 : 0;
  return `${m[1]}${v.toFixed(dec).replace(".", ",")}${m[3]}`;
};

export const DatoGrande: React.FC<{
  valor: string; pie: string; desde?: string; acento: string; revelado: number; piel: Piel; tinta: string; ancho: number;
}> = ({ valor, pie, desde, acento, revelado, piel, tinta, ancho }) => {
  const tamValor = Math.max(
    72,
    Math.min(Math.round(230 * piel.escalaTexto), Math.floor((ancho - 48) / Math.max(valor.length * 0.68, 2))),
  );
  return (
    <div style={{ width: ancho, maxWidth: ancho, boxSizing: "border-box", display: "flex", flexDirection: "column", alignItems: "center", gap: 10 }}>
      <div
        style={{
          fontFamily: piel.fuente,
          fontSize: tamValor,
          fontWeight: piel.pesoTitular,
          fontStyle: piel.cursiva ? "italic" : "normal",
          lineHeight: 0.88,
          letterSpacing: piel.trackingTitular,
          color: acento,
          fontVariantNumeric: "tabular-nums",
          textAlign: "center",
          maxWidth: "100%",
        }}
      >
        {cuentaHasta(valor, desde, revelado)}
      </div>
      <div style={{ width: 150, height: 7, backgroundColor: acento, marginTop: 20, marginBottom: 16 }} />
      <div style={{ fontFamily: piel.fuente, fontSize: 44, fontWeight: Math.min(700, piel.pesoTitular), lineHeight: 1.18, color: tinta, textAlign: "center", maxWidth: ancho - 80 }}>
        {pie}
      </div>
    </div>
  );
};

export const Barras: React.FC<{
  items: { et: string; v: number; marcado?: boolean; valor?: string }[]; pie?: string; acento: string; revelado: number; ancho: number;
}> = ({ items, pie, acento, revelado, ancho }) => (
  <div style={{ width: ancho, display: "flex", flexDirection: "column", gap: 30 }}>
    {items.map((it, i) => {
      // cada barra arranca un poco después de la anterior: se leen en orden, no de golpe
      const paso = Math.min(1, Math.max(0, (revelado - i * 0.16) / 0.5));
      return (
        <div key={it.et} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
            <span style={{ fontFamily: FUENTE_UI, fontSize: 32, letterSpacing: "0.08em", color: it.marcado ? acento : PALETA.textoApagado, textTransform: "uppercase" }}>
              {it.et}
            </span>
            {it.valor && (
              <span style={{ fontSize: 44, fontWeight: 900, color: it.marcado ? acento : PALETA.textoApagado, fontVariantNumeric: "tabular-nums" }}>
                {it.valor}
              </span>
            )}
          </div>
          <div style={{ height: 46, backgroundColor: "#15151c", border: `2px solid ${PALETA.linea}`, borderRadius: 6, overflow: "hidden" }}>
            <div
              style={{
                height: "100%",
                width: `${Math.max(0, Math.min(1, it.v)) * paso * 100}%`,
                backgroundColor: it.marcado ? acento : "#3a3a46",
              }}
            />
          </div>
        </div>
      );
    })}
    {pie && (
      <div style={{ marginTop: 10, fontFamily: FUENTE_UI, fontSize: 30, letterSpacing: "0.08em", color: PALETA.textoApagado, textTransform: "uppercase" }}>
        {pie}
      </div>
    )}
  </div>
);

// ------------------------------------------------------------------ interfaz

const Burbuja: React.FC<{ m: MensajeChat; acento: string }> = ({ m, acento }) => {
  const mio = m.de !== "ellos";
  const fondo = m.de === "socio" ? acento : mio ? "#243028" : "#1e1e28";
  const color = m.de === "socio" ? "#11130f" : TEXTO_CLARO;
  return (
    <div style={{ alignSelf: mio ? "flex-end" : "flex-start", maxWidth: "80%", display: "flex", flexDirection: "column", alignItems: mio ? "flex-end" : "flex-start", gap: 6 }}>
      {m.audio ? (
        <div style={{ width: 560 }}>
          <NotaDeVoz segundos={m.audio} acento={acento} semilla={m.audio.length * 3} />
        </div>
      ) : m.foto ? (
        <div style={{ width: 300, height: 360, borderRadius: 18, border: `2px solid ${PALETA.linea}`, background: "linear-gradient(145deg,#4a4038,#2a2520 46%,#3a3f44)", filter: "blur(4px)" }} />
      ) : (
        <div
          style={{
            padding: "20px 28px",
            borderRadius: mio ? "22px 22px 6px 22px" : "22px 22px 22px 6px",
            backgroundColor: fondo,
            color,
            fontSize: 33,
            lineHeight: 1.3,
            fontWeight: m.de === "socio" ? 700 : 400,
          }}
        >
          {m.texto}
        </div>
      )}
      {m.hora && <div style={{ fontFamily: FUENTE_UI, fontSize: 22, color: PALETA.textoApagado }}>{m.hora}</div>}
    </div>
  );
};

export const ChatVivo: React.FC<{
  contacto: string; estado: string; mensajes: MensajeChat[]; escribiendo?: boolean; acento: string; revelado: number; ancho: number;
}> = ({ contacto, estado, mensajes, escribiendo, acento, revelado, ancho }) => {
  // los mensajes LLEGAN durante la frase, no están todos puestos desde el frame 0:
  // es la diferencia entre "una captura de pantalla" y "ver que alguien contesta"
  const visibles = Math.max(1, Math.ceil(revelado * mensajes.length));
  return (
    <div style={{ width: ancho, backgroundColor: "#101016", border: `3px solid ${PALETA.linea}`, borderRadius: 28, overflow: "hidden", boxShadow: "0 36px 80px rgba(0,0,0,0.85)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 20, padding: "24px 28px", backgroundColor: "#1a1a22", borderBottom: `2px solid ${PALETA.linea}` }}>
        <div style={{ width: 70, height: 70, borderRadius: 35, backgroundColor: acento, display: "flex", alignItems: "center", justifyContent: "center", color: "#14110a", fontSize: 34, fontWeight: 900 }}>
          {contacto.trim().charAt(0).toUpperCase()}
        </div>
        <div style={{ flex: 1 }}>
          <div style={{ color: TEXTO_CLARO, fontSize: 38, fontWeight: 800 }}>{contacto}</div>
          <div style={{ color: PALETA.textoApagado, fontFamily: FUENTE_UI, fontSize: 24, marginTop: 4 }}>{estado}</div>
        </div>
      </div>
      <div style={{ padding: "28px", display: "flex", flexDirection: "column", gap: 20, backgroundColor: "#0d0d12", minHeight: 420 }}>
        {mensajes.slice(0, visibles).map((m, i) => (
          <Burbuja key={i} m={m} acento={acento} />
        ))}
        {escribiendo && visibles >= mensajes.length && (
          <div style={{ alignSelf: "flex-start", padding: "22px 30px", borderRadius: "22px 22px 22px 6px", backgroundColor: "#1e1e28", display: "flex", gap: 12 }}>
            {[0, 1, 2].map((k) => (
              <div
                key={k}
                style={{
                  width: 16, height: 16, borderRadius: 8, backgroundColor: PALETA.textoApagado,
                  opacity: 0.35 + 0.65 * Math.abs(Math.sin((revelado * 10 + k * 0.5) * Math.PI)),
                }}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export const AgendaViva: React.FC<{ ocupados: number[]; nuevos?: number[]; acento: string; revelado: number }> = ({
  ocupados, nuevos = [], acento, revelado,
}) => {
  // las casillas nuevas se encienden una a una mientras la voz lo cuenta
  const encendidos = nuevos.slice(0, Math.ceil(revelado * nuevos.length));
  return <Agenda ocupados={[...ocupados, ...encendidos]} acento={acento} />;
};

// ------------------------------------------------------------------ partido A | B

export const Partido: React.FC<{
  a: { titulo: string; pie?: string; pieza?: PiezaId };
  b: { titulo: string; pie?: string; pieza?: PiezaId };
  gana?: "a" | "b"; acento: string; revelado: number; ancho: number;
}> = ({ a, b, gana, acento, revelado, ancho }) => {
  /*
    Pantalla partida de verdad: dos columnas altas que ocupan el cuadro. La primera versión
    dibujaba dos cajas del alto de su texto y quedaban flotando en medio de un lienzo negro —
    se leía como dos tarjetas de visita, no como un A contra B.
  */
  const lado = (l: { titulo: string; pie?: string; pieza?: PiezaId }, esGanador: boolean, letra: string, signo: number) => (
    <div
      style={{
        flex: 1,
        minWidth: 0,
        minHeight: 860,
        padding: "40px 34px",
        backgroundColor: esGanador ? "#12150e" : "#101014",
        border: `3px solid ${esGanador ? acento : PALETA.linea}`,
        borderRadius: 18,
        display: "flex",
        flexDirection: "column",
        gap: 22,
        translate: `${signo * (1 - revelado) * 72}px 0px`,
        boxShadow: esGanador ? `0 0 0 1px ${acento}33, 0 30px 70px rgba(0,0,0,0.6)` : "none",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
        <div
          style={{
            width: 46, height: 46, borderRadius: 6,
            backgroundColor: esGanador ? acento : PALETA.linea,
            color: esGanador ? "#14110a" : PALETA.textoApagado,
            fontFamily: FUENTE_UI, fontSize: 28, fontWeight: 900,
            display: "flex", alignItems: "center", justifyContent: "center",
          }}
        >
          {letra}
        </div>
        <div style={{ flex: 1, height: 2, backgroundColor: esGanador ? acento : PALETA.linea }} />
      </div>
      <div style={{ fontSize: l.pieza ? 42 : 50, fontWeight: 900, lineHeight: 1.06, color: TEXTO_CLARO, letterSpacing: "-0.025em", overflowWrap: "break-word" }}>
        {l.titulo}
      </div>
      {/* El objeto manda sobre el texto: es lo que hace dinámica la comparación. */}
      {l.pieza && (
        <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", overflow: "hidden" }}>
          {/* 376 px es lo que mide una columna del partido: la pieza que no tenga versión chica
              al menos se dibuja al tamaño que cabe, en vez de a los 760 del cuadro entero. */}
          {(PIEZA_CHICA[l.pieza] ?? PIEZA[l.pieza])(acento, 376)}
        </div>
      )}
      {!l.pieza && <div style={{ flex: 1 }} />}
      {l.pie && (
        <div style={{ fontSize: 36, lineHeight: 1.3, color: esGanador ? acento : PALETA.textoApagado }}>{l.pie}</div>
      )}
    </div>
  );
  return (
    <div style={{ width: ancho, display: "flex", gap: 22, alignItems: "stretch" }}>
      {lado(a, gana === "a", "A", -1)}
      {lado(b, gana === "b", "B", 1)}
    </div>
  );
};

// ------------------------------------------------------------------ lista

export const ListaNumerada: React.FC<{
  titulo?: string; items: string[]; marcado?: number; acento: string; revelado: number; ancho: number;
}> = ({ titulo, items, marcado, acento, revelado, ancho }) => (
  <div style={{ width: ancho, display: "flex", flexDirection: "column", gap: 22 }}>
    {titulo && (
      <div style={{ fontFamily: FUENTE_UI, fontSize: 32, letterSpacing: "0.12em", color: PALETA.textoApagado, textTransform: "uppercase", marginBottom: 6 }}>
        {titulo}
      </div>
    )}
    {items.map((it, i) => {
      const puesto = revelado >= (i + 0.4) / items.length;
      const esElActual = marcado === i;
      return (
        <div
          key={it}
          style={{
            display: "flex",
            alignItems: "center",
            gap: 26,
            padding: "26px 30px",
            borderRadius: 16,
            backgroundColor: esElActual ? "#17170f" : "#121218",
            border: `3px solid ${esElActual ? acento : PALETA.linea}`,
            opacity: puesto ? 1 : 0.18,
          }}
        >
          <div style={{ fontFamily: FUENTE_UI, fontSize: 40, fontWeight: 800, color: esElActual ? acento : PALETA.textoApagado, width: 52 }}>
            {String(i + 1).padStart(2, "0")}
          </div>
          <div style={{ flex: 1, fontSize: 42, fontWeight: 700, lineHeight: 1.15, color: TEXTO_CLARO }}>{it}</div>
        </div>
      );
    })}
  </div>
);

export const Sello: React.FC<{ texto: string; pie?: string; acento: string; piel: Piel; tinta: string; ancho: number }> = ({
  texto, pie, acento, piel, tinta, ancho,
}) => {
  const masLarga = Math.max(...texto.split(/\s+/).map((p) => p.length), 1);
  const tam = Math.max(40, Math.min(62, Math.floor((ancho - 140) / (masLarga * 0.72))));
  return (
    <div style={{ width: ancho, maxWidth: ancho, boxSizing: "border-box", display: "flex", flexDirection: "column", alignItems: "center", gap: 24, padding: "0 16px" }}>
      <div
        style={{
          padding: "22px 42px",
          border: `6px solid ${acento}`,
          borderRadius: 14,
          rotate: "-3deg",
          fontFamily: piel.fuenteUI,
          fontSize: tam,
          fontWeight: 900,
          letterSpacing: "0.06em",
          color: acento,
          textTransform: "uppercase",
          textAlign: "center",
          maxWidth: ancho - 48,
          boxSizing: "border-box",
          overflowWrap: "break-word",
        }}
      >
        {texto}
      </div>
      {pie && <div style={{ fontFamily: piel.fuente, fontSize: 38, color: tinta, opacity: 0.72, textAlign: "center", maxWidth: ancho - 40 }}>{pie}</div>}
    </div>
  );
};

// ------------------------------------------------------------------ piezas ya dibujadas

/*
  La pieza recibe el ANCHO que le queda dentro de la plancha, igual que el resto de vistas
  (§18, trampa 2). Lo llevaban clavado —760 px— y dentro de una plancha de 744 el dibujo se
  recortaba por los dos lados; en la composición `pleno` sobraban en cambio 90 px de hueco
  que nadie usaba. Las piezas que no saben dibujarse a otro tamaño ignoran el segundo
  argumento y se quedan como estaban.
*/
const PIEZA: Record<PiezaId, (acento: string, ancho: number) => React.ReactNode> = {
  ficha: (a, w) => <FichaTecnica campos={["MEDIDAS", "TELAS", "COSTURAS", "AVÍOS"]} acento={a} sello="EXACTO" ancho={w} />,
  agenda: (a, w) => <Agenda ocupados={[1, 4, 9, 13, 18, 21]} acento={a} ancho={w} />,
  plano: (a) => <Plano resaltado={2} acento={a} />,
  cuarto: (a, w) => <Habitacion acento={a} ancho={w} />,
  cuartoOk: (a, w) => <Habitacion amoblada acento={a} ancho={w} />,
  grid: () => <Cuadricula filas={5} cols={6} />,
  gridMal: () => <Cuadricula filas={5} cols={6} falladas={[2, 7, 11, 14, 19, 23, 26]} />,
  lista: (_a, w) => <ListaVieja lineas={7} ancho={w} />,
  regla: (a, w) => <Regla ancho={w} marcaEn={0.74} acento={a} />,
  boton: (a) => <BotonGrande texto="RESUELTO" color={a} />,
  ventana: (a, w) => <Ventana ancho={w} lineas={6} acento={a} />,
  foto: (_a, w) => <FotoBorrosa ancho={Math.min(560, w)} semilla={2} />,
  bandeja: (a, w) => <Bandeja filas={5} sinLeer={4} acento={a} ancho={w} />,
  galeria: (a, w) => <Galeria acento={a} ancho={w} />,
  galeriaOk: (a, w) => <Galeria ordenada acento={a} ancho={w} />,
  pedido: (a, w) => <PedidoAMano acento={a} ancho={w} />,
  bocetoCocina: (a, w) => <Croquis acabado="mano" acento={a} ancho={w} />,
  planoCocina: (a, w) => <Croquis acabado="plano" acento={a} ancho={w} />,
  libro: (a, w) => <Libro acento={a} ancho={w} />,
  libroSerie: (a, w) => <LibroSerie acento={a} ancho={w} />,
  gorra: (a, w) => <Gorra acento={a} ancho={w} />,
  prenda: (a, w) => <Prenda acento={a} ancho={w} />,
  camara: (a, w) => <Camara acento={a} ancho={w} />,
  claqueta: (a, w) => <Claqueta acento={a} ancho={w} />,
  montaje: (a, w) => <Montaje acento={a} ancho={w} />,
  montajeOk: (a, w) => <Montaje ordenado acento={a} ancho={w} />,
  pantallaReel: (a, w) => <PantallaReel acento={a} ancho={w} />,
  plato: (a, w) => <Plato acento={a} ancho={w} />,
  platoOk: (a, w) => <Plato emplatado acento={a} ancho={w} />,
  mesaPuesta: (a, w) => <MesaPuesta acento={a} ancho={w} />,
  taza: (a, w) => <Taza acento={a} ancho={w} />,
  barra: (a, w) => <Barra acento={a} ancho={w} />,
  carpetas: (a, w) => <Carpetas acento={a} ancho={w} />,
  carpetasOk: (a, w) => <Carpetas ordenadas acento={a} ancho={w} />,
  archivador: (a, w) => <Archivador acento={a} ancho={w} />,
  tablero: (a, w) => <Tablero acento={a} ancho={w} />,
  caja: (a, w) => <Caja acento={a} ancho={w} />,
  casa: (a, w) => <Casa acento={a} ancho={w} />,
  edificio: (a, w) => <Edificio acento={a} ancho={w} />,
  local: (a, w) => <Local acento={a} ancho={w} />,
  localLleno: (a, w) => <Local lleno acento={a} ancho={w} />,
  mapaPunto: (a, w) => <MapaPunto acento={a} ancho={w} />,
  carro: (a, w) => <Carro acento={a} ancho={w} />,
  perro: (a, w) => <Perro acento={a} ancho={w} />,
  gato: (a, w) => <Gato acento={a} ancho={w} />,
  telefono: (a, w) => <Telefono acento={a} ancho={w} />,
  reloj: (a, w) => <Reloj acento={a} ancho={w} />,
  persona: (a, w) => <Persona acento={a} ancho={w} />,
  tazaReal: (a, w) => <TazaAcabada acento={a} ancho={w} />,
  casaReal: (a, w) => <CasaAcabada acento={a} ancho={w} />,
  tazaColor: (_a, w) => <TazaColor ancho={w} />,
  casaColor: (_a, w) => <CasaColor ancho={w} />,
  tazaCine: (_a, w) => <TazaCine ancho={w} />,
  casaCine: (_a, w) => <CasaCine ancho={w} />,
  localCine: (_a, w) => <LocalCine ancho={w} />,
  localCineLleno: (_a, w) => <LocalCine lleno ancho={w} />,
};

/**
 * Una pieza encogida dentro de una caja de tamaño fijo.
 *
 * La caja hace falta: `scale` encoge lo que se VE pero no la caja de maquetación, así que un
 * plano de 800 px seguía ocupando 800 px y las dos columnas del partido sumaban más que el
 * lienzo — la columna B se salía por la derecha. Con un contenedor fijo y `overflow: hidden`,
 * el objeto cabe y queda centrado.
 */
const Chica: React.FC<{ esc: number; children: React.ReactNode }> = ({ esc, children }) => (
  <div style={{ width: 376, height: 300, position: "relative", overflow: "hidden" }}>
    <div style={{ position: "absolute", left: "50%", top: "50%", translate: "-50% -50%", scale: String(esc) }}>
      {children}
    </div>
  </div>
);

/** Versión reducida de cada pieza, para que quepa dentro de una columna del partido. */
const PIEZA_CHICA: Partial<Record<PiezaId, (acento: string, ancho: number) => React.ReactNode>> = {
  // Como el croquis y la habitacion: no se encogen con `scale`, se les pide el ancho que cabe.
  // Escalada, la linea de tiempo pierde los huecos —que es lo unico que distingue el par.
  camara: (a) => <Camara acento={a} ancho={376} />,
  claqueta: (a) => <Claqueta acento={a} ancho={376} />,
  montaje: (a) => <Montaje acento={a} ancho={376} />,
  montajeOk: (a) => <Montaje ordenado acento={a} ancho={376} />,
  pantallaReel: (a) => <PantallaReel acento={a} ancho={376} />,
  plato: (a) => <Plato acento={a} ancho={376} />,
  platoOk: (a) => <Plato emplatado acento={a} ancho={376} />,
  mesaPuesta: (a) => <MesaPuesta acento={a} ancho={376} />,
  taza: (a) => <Taza acento={a} ancho={376} />,
  barra: (a) => <Barra acento={a} ancho={376} />,
  carpetas: (a) => <Carpetas acento={a} ancho={376} />,
  carpetasOk: (a) => <Carpetas ordenadas acento={a} ancho={376} />,
  archivador: (a) => <Archivador acento={a} ancho={376} />,
  tablero: (a) => <Tablero acento={a} ancho={376} />,
  caja: (a) => <Caja acento={a} ancho={376} />,
  casa: (a) => <Casa acento={a} ancho={376} />,
  edificio: (a) => <Edificio acento={a} ancho={376} />,
  local: (a) => <Local acento={a} ancho={376} />,
  localLleno: (a) => <Local lleno acento={a} ancho={376} />,
  mapaPunto: (a) => <MapaPunto acento={a} ancho={376} />,
  carro: (a) => <Carro acento={a} ancho={376} />,
  perro: (a) => <Perro acento={a} ancho={376} />,
  gato: (a) => <Gato acento={a} ancho={376} />,
  telefono: (a) => <Telefono acento={a} ancho={376} />,
  reloj: (a) => <Reloj acento={a} ancho={376} />,
  persona: (a) => <Persona acento={a} ancho={376} />,
  tazaReal: (a) => <TazaAcabada acento={a} ancho={376} />,
  casaReal: (a) => <CasaAcabada acento={a} ancho={376} />,
  tazaColor: () => <TazaColor ancho={376} />,
  casaColor: () => <CasaColor ancho={376} />,
  tazaCine: () => <TazaCine ancho={376} />,
  casaCine: () => <CasaCine ancho={376} />,
  localCine: () => <LocalCine ancho={376} />,
  localCineLleno: () => <LocalCine lleno ancho={376} />,
  plano: (a) => <Chica esc={0.42}><Plano resaltado={2} acento={a} /></Chica>,
  // Como el croquis: la habitacion no se encoge con `scale`, se le pide el ancho que cabe.
  // Escalada, el rodapie y las patas se vuelven un pelo y el cuarto amoblado deja de
  // distinguirse del vacio, que es lo unico que este par tiene que conseguir.
  cuarto: (a) => <Habitacion acento={a} ancho={376} />,
  cuartoOk: (a) => <Habitacion amoblada acento={a} ancho={376} />,
  ficha: (a) => <Chica esc={0.48}><FichaTecnica campos={["MEDIDAS", "TELAS", "COSTURAS"]} acento={a} /></Chica>,
  foto: () => <Chica esc={1}><FotoBorrosa ancho={230} semilla={4} /></Chica>,
  grid: () => <Chica esc={0.46}><Cuadricula filas={4} cols={5} /></Chica>,
  gridMal: () => <Chica esc={0.46}><Cuadricula filas={4} cols={5} falladas={[2, 7, 11, 14]} /></Chica>,
  lista: () => <Chica esc={0.46}><ListaVieja lineas={6} /></Chica>,
  regla: (a) => <Chica esc={0.38}><Regla ancho={880} marcaEn={0.74} acento={a} /></Chica>,
  agenda: (a) => <Chica esc={0.42}><Agenda ocupados={[1, 4, 9]} acento={a} /></Chica>,
  ventana: (a) => <Chica esc={0.42}><Ventana ancho={860} lineas={5} acento={a} /></Chica>,
  bandeja: (a) => <Chica esc={0.42}><Bandeja filas={4} sinLeer={3} acento={a} /></Chica>,
  boton: (a) => <Chica esc={0.6}><BotonGrande texto="RESUELTO" color={a} /></Chica>,
  pedido: (a) => <Chica esc={0.46}><PedidoAMano lineas={5} acento={a} /></Chica>,
  galeria: (a) => <Chica esc={0.46}><Galeria filas={3} cols={3} acento={a} /></Chica>,
  galeriaOk: (a) => <Chica esc={0.46}><Galeria filas={3} cols={3} ordenada acento={a} /></Chica>,
  // El croquis no se encoge con `scale`: se le pide el ancho que cabe y se dibuja a ese
  // tamaño. Un SVG escalado pierde el grosor relativo del trazo —la línea de lápiz se vuelve
  // un pelo y el plano deja de distinguirse del boceto, que es justo lo que hay que ver.
  bocetoCocina: (a) => <Croquis acabado="mano" acento={a} ancho={376} />,
  planoCocina: (a) => <Croquis acabado="plano" acento={a} ancho={376} />,
  libro: (a) => <Libro acento={a} ancho={376} />,
  libroSerie: (a) => <LibroSerie acento={a} ancho={376} />,
  gorra: (a) => <Gorra acento={a} ancho={376} />,
  prenda: (a) => <Prenda acento={a} ancho={376} />,
};

// ------------------------------------------------------------------ el despachador

/**
 * Las vistas que son TEXTO escrito nativamente (una palabra gigante, una cifra, un sello) no
 * pueden pasar por el `filtroObjeto` de la piel: ese filtro invierte la luminancia para
 * convertir un vector pensado para fondo negro en tinta sobre papel, y aplicado a un texto que
 * YA está escrito en tinta lo devuelve a blanco — sobre papel crema, invisible. Estas tres
 * reciben la tinta de la piel y se dibujan sin filtro; el resto son objetos y sí se filtran.
 */
export const esVistaDeTexto = (ve: Ve): boolean => ve.k === "palabra" || ve.k === "dato" || ve.k === "sello";

/**
 * Las tres piezas que YA están dibujadas en otro material: la lista vieja en papel manila
 * (`#e7e0d0`), el pedido escrito a mano (`#efe7d4`) y la foto. Son precisamente las que
 * Raymond señaló que resaltan en los seis reels, y resaltan por esto.
 *
 * Sobre una piel de soporte claro NO se invierten: invertirlas las devuelve a oscuro y se
 * pierde justo lo que las hacía distintas — en la primera hoja de contacto de la piel de
 * bloc, el pedido a mano salía como una losa negra encima del papel amarillo.
 */
const MATERIAL_PROPIO = new Set<PiezaId>([
  "lista",
  "pedido",
  "foto",
  // Las pruebas de `cine.tsx` traen su propio FOTOGRAMA (fondo oscuro con sus bordes), que es
  // justo el mismo caso: invertirlas sobre papel las devolvería a claro y perderían el negro,
  // que es de lo que viven.
  "tazaCine",
  "casaCine",
  "localCine",
  "localCineLleno",
]);

export const tieneMaterialPropio = (ve: Ve): boolean =>
  ve.k === "pieza" && MATERIAL_PROPIO.has(ve.id);

/**
 * `ancho` es el PRESUPUESTO de ancho que tiene la vista, y no un detalle de maquetación: las
 * vistas lo llevaban clavado (900, 920, 960 px) y al meterlas dentro de la plancha de una
 * piel el contenido se salía y `overflow: hidden` lo recortaba — en la primera hoja de
 * contacto del cartel impreso, "Carpintero A" aparecía cortado por la izquierda. Quien
 * dibuja la plancha sabe cuánto espacio queda dentro; la vista solo lo obedece.
 */
export const Vista: React.FC<{
  ve: Ve; acento: string; revelado: number; trazo: number; piel: Piel; tinta: string; ancho: number;
}> = ({ ve, acento, revelado, trazo, piel, tinta, ancho }) => {
  switch (ve.k) {
    case "palabra":
      return <PalabraGigante texto={ve.texto} sub={ve.sub} tachado={ve.tachado} acento={acento} trazo={trazo} piel={piel} tinta={tinta} ancho={ancho} />;
    case "dato":
      return <DatoGrande valor={ve.valor} pie={ve.pie} desde={ve.desde} acento={acento} revelado={revelado} piel={piel} tinta={tinta} ancho={ancho} />;
    case "barras":
      return <Barras items={ve.items} pie={ve.pie} acento={acento} revelado={revelado} ancho={ancho} />;
    case "chat":
      return <ChatVivo contacto={ve.contacto} estado={ve.estado} mensajes={ve.mensajes} escribiendo={ve.escribiendo} acento={acento} revelado={revelado} ancho={ancho} />;
    case "bandeja":
      return <Bandeja filas={ve.filas} sinLeer={ve.sinLeer} acento={acento} ancho={ancho} />;
    case "agenda":
      return <AgendaViva ocupados={ve.ocupados} nuevos={ve.nuevos} acento={acento} revelado={revelado} />;
    case "partido":
      return <Partido a={ve.a} b={ve.b} gana={ve.gana} acento={acento} revelado={revelado} ancho={ancho} />;
    case "lista":
      return <ListaNumerada titulo={ve.titulo} items={ve.items} marcado={ve.marcado} acento={acento} revelado={revelado} ancho={ancho} />;
    case "sello":
      return <Sello texto={ve.texto} pie={ve.pie} acento={acento} piel={piel} tinta={tinta} ancho={ancho} />;
    default:
      return <>{PIEZA[ve.id](acento, ancho)}</>;
  }
};

/** La etiqueta en monoespaciada bajo la vista, si el bloque la pidió. */
export const etiquetaDe = (ve: Ve): string | undefined =>
  "etiqueta" in ve ? ve.etiqueta : undefined;
