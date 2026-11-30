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

export type Cromo = {
  /** Dónde va el subtítulo: arriba (editorial), abajo (sobre interfaz) o ninguno (la tipografía ES el visual). */
  subtitulo: "arriba" | "abajo" | "ninguno";
  tamSubtitulo: number;
  /** Centro vertical del contenido, en px del lienzo de 1920. */
  centroY: number;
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
      return { subtitulo: "ninguno", tamSubtitulo: 0, centroY: 900, fondo: <FondoPleno acento={acento} />, rotulo: ROTULO.tipografia };
    case "interfaz":
      return { subtitulo: "abajo", tamSubtitulo: 46, centroY: 840, fondo: <FondoPantalla acento={acento} />, rotulo: ROTULO.interfaz };
    case "datos":
      return { subtitulo: "arriba", tamSubtitulo: 44, centroY: 940, fondo: <FondoPautado acento={acento} />, rotulo: ROTULO.datos };
    case "partido":
      return { subtitulo: "arriba", tamSubtitulo: 46, centroY: 1000, fondo: <FondoPartido acento={acento} />, rotulo: ROTULO.partido };
    case "zoom":
      return { subtitulo: "abajo", tamSubtitulo: 48, centroY: 900, fondo: <FondoPantalla acento={acento} />, rotulo: ROTULO.zoom };
    default:
      return { subtitulo: "arriba", tamSubtitulo: 52, centroY: 1010, fondo: <FondoRejilla acento={acento} />, rotulo: ROTULO.objeto };
  }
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
