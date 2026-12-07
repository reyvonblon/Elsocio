import React from "react";
import {
  AbsoluteFill,
  Easing,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

/**
 * SERIE ANIMADA DE EL SOCIO v2 (`SerieSocio.tsx`) — Caricatura Noir Rápida (CERO slides/SaaS).
 *
 * Estándar visual fijo:
 *   - Canvas 9:16 (1080×1920), 30 fps, ~25.5–26.5 s.
 *   - Paleta oficial inalterable:
 *       #0B0B0D carbón · #F4F2EC hueso editorial · #C5C9CE plata · #9E1B24 rojo vino.
 *   - Personajes 2D vectoriales articulados:
 *       * `SocioRig`: cabeza inclinable, sombrero que salta, parpadeo/entrecerrado/guiño,
 *         bigote plateado sincronizado al habla, brazos con codo articulado (trago/café,
 *         cigarrillo con humo, auricular rojo, corbata, palanca) y piernas con ciclo de carrera.
 *       * `ClienteRig`: personaje en pánico en escritorio caótico con sudor, laptop humeante
 *         y hojas volando.
 *   - 3 escenarios dibujados (cero fondos negros vacíos):
 *       (A) Terraza nocturna con skyline, baranda y mesa con teléfono rojo retro.
 *       (B) Escritorio caótico nocturno del cliente.
 *       (C) Máquina física retro-táctica de El Socio con tolva, engranajes, manómetro y palanca.
 *   - Reglas críticas:
 *       * Frame 0 = portada viva con `opacity: 1` (cero fade-in desde negro).
 *       * Cero subtítulos duplicando el titular de portada.
 *       * Corte o cambio visual cada 2–3 s (cero planos congelados).
 *       * Outro final 1.5 s con `og-logo.png` GRANDE directo sobre `#0B0B0D` (cero recuadro gris).
 */

export const PALETA_SERIE = {
  carbon: "#0B0B0D",
  carbonPanel: "#141418",
  carbonBorde: "#26262E",
  hueso: "#F4F2EC",
  plata: "#C5C9CE",
  plataDim: "#8B9099",
  vino: "#9E1B24",
  vinoBrillo: "#C82330",
  vinoOscuro: "#5E0F16",
} as const;

const SERIF = 'Georgia, "Times New Roman", serif';
const SANS = '-apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif';
const MONO = 'ui-monospace, "SF Mono", Menlo, Consolas, monospace';

// Zonas seguras de Instagram Reels (1080×1920)
const SAFE = {
  top: 210,
  left: 72,
  right: 120,
  bottom: 360,
} as const;

export type Hablante = "socio" | "cliente";

export type SubtituloLinea = {
  texto: string;
  resaltar?: string;
  hablante: Hablante;
  inicio_s: number;
  fin_s: number;
};

export type PropsSerieSocio = {
  episodio_id?: string;
  caso_id?: string;
  nicho?: string;
  escenario?: string;
  color_fondo?: "carbon" | "hueso";
  modo_anuncio?: boolean;
  duracionFrames?: number;

  // Escena 1 (Portada viva en Frame 0)
  titular_portada: string;
  palabra_resaltada: string;

  // Escena 2 (Llamada y golpe visual del problema)
  sello_problema: string; // ej. "94% IA"
  sello_problema_sub: string; // ej. "RECHAZADO"

  // Escena 3 (Máquina física de El Socio)
  libros_etiquetas: string[]; // ej. ["EN", "FR", "PT", "DE"]
  sello_resultado: string; // ej. "4 IDIOMAS · 3% IA"

  // Escena 4 + Outro limpio
  handle?: string;

  // Cortes exactos de escenas en segundos: [finEscena1, finEscena2, finEscena3, inicioOutro]
  cortes_actos_s: [number, number, number, number];
  // Momento exacto en segundos en que El Socio descuelga el teléfono dentro de Escena 1
  descolgar_s?: number;
  // Subtítulos cortos (máx. 3–4 palabras por golpe) SOLO para diálogos
  subtitulos: SubtituloLinea[];
};

export const EPISODIO_PILOTO_01_PROPS: PropsSerieSocio = {
  episodio_id: "piloto-01-v2",
  caso_id: "libro-4-idiomas",
  nicho: "editorial-libros-kdp",
  escenario: "terraza-nocturna",
  color_fondo: "carbon",
  modo_anuncio: false,
  duracionFrames: 780, // 26.0s @ 30fps

  titular_portada: "Me llamaron a medianoche",
  palabra_resaltada: "medianoche",

  sello_problema: "94% IA",
  sello_problema_sub: "RECHAZADO",

  libros_etiquetas: ["EN", "FR", "PT", "DE"],
  sello_resultado: "4 IDIOMAS · 3% IA",
  handle: "@elsociotuia",

  descolgar_s: 1.55,
  cortes_actos_s: [4.6, 10.6, 20.2, 24.5],
  subtitulos: [
    { texto: "¿Aló?", resaltar: "¿Aló?", hablante: "socio", inicio_s: 1.65, fin_s: 2.35 },
    { texto: "Espero que valga", resaltar: "valga", hablante: "socio", inicio_s: 2.38, fin_s: 3.45 },
    { texto: "interrumpirme el trago.", resaltar: "el trago.", hablante: "socio", inicio_s: 3.48, fin_s: 4.5 },

    { texto: "¡Socio, ayúdame!", resaltar: "ayúdame!", hablante: "cliente", inicio_s: 4.85, fin_s: 6.0 },
    { texto: "Traduje mi libro con IA", resaltar: "con IA", hablante: "cliente", inicio_s: 6.05, fin_s: 7.5 },
    { texto: "y parece manual de microondas.", resaltar: "microondas.", hablante: "cliente", inicio_s: 7.55, fin_s: 9.2 },
    { texto: "¡Me lo rechazaron!", resaltar: "rechazaron!", hablante: "cliente", inicio_s: 9.25, fin_s: 10.45 },

    { texto: "Qué ternura.", resaltar: "ternura.", hablante: "socio", inicio_s: 10.75, fin_s: 11.75 },
    { texto: "Sostén mi vaso.", resaltar: "mi vaso.", hablante: "socio", inicio_s: 11.8, fin_s: 12.9 },
    { texto: "Usar IA a lo bruto", resaltar: "a lo bruto", hablante: "socio", inicio_s: 14.2, fin_s: 15.65 },
    { texto: "es de novatos.", resaltar: "novatos.", hablante: "socio", inicio_s: 15.7, fin_s: 16.95 },
    { texto: "El chiste es saber", resaltar: "saber", hablante: "socio", inicio_s: 17.0, fin_s: 18.35 },
    { texto: "armar la máquina.", resaltar: "la máquina.", hablante: "socio", inicio_s: 18.4, fin_s: 20.05 },

    { texto: "Otro incendio apagado", resaltar: "incendio", hablante: "socio", inicio_s: 20.4, fin_s: 21.8 },
    { texto: "antes de la segunda ronda.", resaltar: "segunda ronda.", hablante: "socio", inicio_s: 21.85, fin_s: 23.2 },
    { texto: "¿Cuál te apago hoy?", resaltar: "apago hoy?", hablante: "socio", inicio_s: 23.25, fin_s: 24.4 },
  ],
};

export function duracionSerieSocio(props: PropsSerieSocio): number {
  if (props.duracionFrames && props.duracionFrames >= 360) {
    return Math.round(props.duracionFrames);
  }
  const tOutro = props.cortes_actos_s?.[3] ?? 24.5;
  return Math.round((tOutro + 1.5) * 30);
}

// ============================================================================
// UTILIDADES VISUALES
// ============================================================================

const TextoResaltado: React.FC<{
  texto: string;
  resaltar?: string;
  colorResalte?: string;
}> = ({ texto, resaltar, colorResalte = PALETA_SERIE.vinoBrillo }) => {
  if (!resaltar) return <>{texto}</>;
  const idx = texto.toLowerCase().indexOf(resaltar.toLowerCase());
  if (idx < 0) return <>{texto}</>;
  const antes = texto.slice(0, idx);
  const centro = texto.slice(idx, idx + resaltar.length);
  const despues = texto.slice(idx + resaltar.length);
  return (
    <>
      {antes}
      <span style={{ color: colorResalte }}>{centro}</span>
      {despues}
    </>
  );
};

// ============================================================================
// 1. SOCIO RIG — PERSONAJE 2D VECTORIAL ARTICULADO (TERRRAZA S5 + CARICATURA)
// ============================================================================

type PoseSocio =
  | "terraza_sorpresa"
  | "telefono"
  | "sobrado_vaso"
  | "corriendo"
  | "palanca"
  | "brindis_guino";

type SocioRigProps = {
  pose: PoseSocio;
  modoAnuncio: boolean;
  hablando: boolean;
  hatJumpY?: number;
  hatTiltDeg?: number;
  headTiltDeg?: number;
  squint?: number; // 0..1
  winkRight?: boolean;
  leverProgress?: number; // 0..1 (palanca arriba -> abajo)
  glassDropProgress?: number; // 0..1 (vaso en mano -> apoyado en mesa)
  tieAdjustProgress?: number; // 0..1
  runPhase?: number; // radianes del ciclo de carrera
  scale?: number;
  flipX?: boolean;
};

const SocioRig: React.FC<SocioRigProps> = ({
  pose,
  modoAnuncio,
  hablando,
  hatJumpY = 0,
  hatTiltDeg = 0,
  headTiltDeg = 0,
  squint = 0,
  winkRight = false,
  leverProgress = 0,
  glassDropProgress = 0,
  tieAdjustProgress = 0,
  runPhase = 0,
  scale = 1,
  flipX = false,
}) => {
  const frame = useCurrentFrame();
  const uid = React.useId().replace(/:/g, "");

  // Parpadeo natural automático cada ~86 frames (si no está guiñando)
  const blinkMod = frame % 86;
  const blink = !winkRight && blinkMod >= 80 && blinkMod <= 83 ? 1 : 0;

  // Bigote plateado sincronizado al habla (baila arriba/abajo y vibra sutilmente)
  const talkWave = hablando
    ? Math.sin(frame * 1.15) * 4.5 + Math.cos(frame * 1.9) * 2.2
    : Math.sin(frame * 0.14) * 0.7;

  // Respiración y rebote corporal
  const isRunning = pose === "corriendo";
  const bodyBobY = isRunning
    ? -Math.abs(Math.sin(runPhase)) * 18
    : Math.sin(frame * 0.11) * 2.8;
  const bodyLeanDeg = isRunning ? 16 : pose === "palanca" ? -8 + leverProgress * 14 : 0;

  // Ciclo de piernas articuladas
  const legLRot = isRunning ? Math.sin(runPhase) * 44 : 0;
  const legRRot = isRunning ? Math.sin(runPhase + Math.PI) * 44 : 0;
  const kneeLRot = isRunning ? Math.max(0, Math.cos(runPhase) * 42) : 0;
  const kneeRRot = isRunning ? Math.max(0, Math.cos(runPhase + Math.PI) * 42) : 0;

  // Corbata con física secundaria al correr
  const tieSwing = isRunning ? -22 + Math.sin(runPhase * 2) * 9 : Math.sin(frame * 0.08) * 1.5;

  // Ángulos de brazos articulados (hombro + codo) según pose
  // Brazo izquierdo (en SVG, lado izquierdo del dibujo = mano que sostiene trago/café)
  let shL = 18;
  let elbL = -26;
  let showDrinkLeft = true;
  // Brazo derecho (lado derecho del dibujo = cigarrillo / teléfono / palanca / corbata)
  let shR = -24;
  let elbR = 24;
  let showCigRight = !modoAnuncio;
  let showPhoneRight = false;

  if (pose === "terraza_sorpresa") {
    shL = 14 - hatJumpY * 0.15;
    elbL = -30;
    shR = -22 + hatJumpY * 0.25;
    elbR = 18;
  } else if (pose === "telefono") {
    shL = 22;
    elbL = -34;
    shR = -115;
    elbR = -48; // Sube el auricular rojo exactamente hasta la oreja
    showCigRight = false;
    showPhoneRight = true;
  } else if (pose === "sobrado_vaso") {
    // Baja el vaso hacia la mesa y luego acomoda la corbata con la mano derecha
    shL = 18 + glassDropProgress * 36;
    elbL = -30 + glassDropProgress * 45;
    showDrinkLeft = glassDropProgress < 0.78;
    shR = -22 - tieAdjustProgress * 62;
    elbR = 16 - tieAdjustProgress * 92;
    showCigRight = !modoAnuncio && tieAdjustProgress < 0.25;
  } else if (pose === "corriendo") {
    shL = Math.sin(runPhase + Math.PI) * 52;
    elbL = -58;
    shR = Math.sin(runPhase) * 52;
    elbR = -52;
    showDrinkLeft = false;
    showCigRight = false;
  } else if (pose === "palanca") {
    shL = 24;
    elbL = -22;
    shR = -95 + leverProgress * 62;
    elbR = -24 + leverProgress * 30;
    showDrinkLeft = false;
    showCigRight = false;
  } else if (pose === "brindis_guino") {
    // Levanta el trago / café claramente hacia afuera en brindis hacia cámara
    shL = 56 + Math.sin(frame * 0.15) * 4;
    elbL = 68;
    shR = -16;
    elbR = 20;
    showDrinkLeft = true;
    showCigRight = !modoAnuncio;
  }

  // Humo de cigarrillo o vapor de café animado
  const smokePhase = (frame * 0.08) % 1;
  const smokeDriftX = Math.sin(frame * 0.16) * 7;

  return (
    <div
      style={{
        width: 340 * scale,
        height: 490 * scale,
        transform: `scaleX(${flipX ? -1 : 1})`,
        transformOrigin: "center bottom",
        position: "relative",
        pointerEvents: "none",
      }}
    >
      <svg
        viewBox="0 0 340 490"
        width="100%"
        height="100%"
        style={{ overflow: "visible" }}
      >
        <defs>
          <radialGradient id={`headGrad_${uid}`} cx="36%" cy="28%" r="72%">
            <stop offset="0%" stopColor="#353742" />
            <stop offset="52%" stopColor="#14151A" />
            <stop offset="100%" stopColor="#070709" />
          </radialGradient>
          <linearGradient id={`suitGrad_${uid}`} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#262830" />
            <stop offset="48%" stopColor="#121318" />
            <stop offset="100%" stopColor="#08080B" />
          </linearGradient>
          <linearGradient id={`tieGrad_${uid}`} x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor={PALETA_SERIE.vinoBrillo} />
            <stop offset="100%" stopColor={PALETA_SERIE.vinoOscuro} />
          </linearGradient>
          <linearGradient id={`hatCrown_${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#2A2C34" />
            <stop offset="45%" stopColor="#101116" />
            <stop offset="100%" stopColor="#060608" />
          </linearGradient>
        </defs>

        {/* Sombra en el suelo */}
        <ellipse
          cx="170"
          cy="468"
          rx={isRunning ? 74 : 62}
          ry="12"
          fill="rgba(0,0,0,0.55)"
        />

        {/* Grupo corporal principal con rebote e inclinación */}
        <g transform={`translate(170, ${280 + bodyBobY}) rotate(${bodyLeanDeg}) translate(-170, -280)`}>
          {/* === PIERNAS ARTICULADAS === */}
          {/* Pierna Izquierda */}
          <g transform={`translate(148, 354) rotate(${legLRot})`}>
            <rect x="-13" y="0" width="26" height="58" rx="12" fill="#111217" stroke="#2D303A" strokeWidth="1.5" />
            <g transform={`translate(0, 50) rotate(${kneeLRot})`}>
              <rect x="-11" y="0" width="22" height="52" rx="10" fill="#0D0E12" stroke="#272A33" strokeWidth="1.5" />
              {/* Zapato Oxford negro brillante */}
              <path d="M -12 46 L 16 46 Q 26 48 25 58 L -14 58 Z" fill="#08080A" stroke={PALETA_SERIE.plata} strokeWidth="1.2" />
            </g>
          </g>
          {/* Pierna Derecha */}
          <g transform={`translate(192, 354) rotate(${legRRot})`}>
            <rect x="-13" y="0" width="26" height="58" rx="12" fill="#14151B" stroke="#2D303A" strokeWidth="1.5" />
            <g transform={`translate(0, 50) rotate(${kneeRRot})`}>
              <rect x="-11" y="0" width="22" height="52" rx="10" fill="#101116" stroke="#272A33" strokeWidth="1.5" />
              <path d="M -12 46 L 18 46 Q 28 48 27 58 L -14 58 Z" fill="#0A0A0D" stroke={PALETA_SERIE.plata} strokeWidth="1.2" />
            </g>
          </g>

          {/* === BRAZO IZQUIERDO ARTICULADO (TRAGO / CAFÉ) === */}
          <g transform={`translate(116, 250) rotate(${shL})`}>
            <rect x="-12" y="0" width="24" height="58" rx="11" fill="#13141A" stroke="#2F323D" strokeWidth="1.5" />
            <g transform={`translate(0, 52) rotate(${elbL})`}>
              <rect x="-10" y="0" width="20" height="50" rx="9" fill="#16171E" stroke="#353844" strokeWidth="1.5" />
              {/* Puño blanco de camisa */}
              <rect x="-10" y="42" width="20" height="8" rx="3" fill={PALETA_SERIE.hueso} />
              {/* Mano */}
              <circle cx="0" cy="56" r="11" fill="#E8C9AE" stroke="#1E1E24" strokeWidth="1.5" />
              {/* Prop en mano izquierda: vaso de whisky o taza de café (siempre nivelado por gravedad) */}
              {showDrinkLeft && !modoAnuncio && (
                <g transform={`translate(-10, 50) rotate(${-(shL + elbL)}) translate(0, -18)`}>
                  {/* Vaso corto de whisky */}
                  <path
                    d="M -14 0 L 14 0 L 11 32 L -11 32 Z"
                    fill="rgba(244,242,236,0.16)"
                    stroke={PALETA_SERIE.plata}
                    strokeWidth="2.2"
                  />
                  {/* Whisky ámbar */}
                  <path d="M -11 13 L 11 13 L 9.5 30 L -9.5 30 Z" fill="#C26A27" opacity="0.92" />
                  {/* Dos cubos de hielo */}
                  <rect x="-8" y="14" width="9" height="9" rx="2" fill="#F4F2EC" opacity="0.65" transform="rotate(-12 -4 18)" />
                  <rect x="0" y="16" width="8" height="8" rx="2" fill="#F4F2EC" opacity="0.55" transform="rotate(14 4 20)" />
                  {/* Brillo del vaso */}
                  <line x1="-8" y1="4" x2="-6.5" y2="27" stroke="#FFFFFF" strokeWidth="1.8" opacity="0.45" />
                </g>
              )}
              {showDrinkLeft && modoAnuncio && (
                <g transform={`translate(-10, 50) rotate(${-(shL + elbL)}) translate(0, -16)`}>
                  {/* Taza de café negro elegante */}
                  <rect x="-13" y="4" width="26" height="24" rx="4" fill="#16161C" stroke={PALETA_SERIE.plata} strokeWidth="2.2" />
                  <path d="M 13 9 Q 22 9 22 16 Q 22 23 13 23" fill="none" stroke={PALETA_SERIE.plata} strokeWidth="2.5" />
                  <ellipse cx="0" cy="5" rx="11" ry="3.5" fill="#4A2E1B" />
                  {/* Vapor sutil */}
                  <path
                    d={`M -4 0 Q ${-8 + smokeDriftX * 0.4} -12 -2 -22`}
                    fill="none"
                    stroke={PALETA_SERIE.plata}
                    strokeWidth="2"
                    strokeLinecap="round"
                    opacity={0.55}
                  />
                  <path
                    d={`M 4 -2 Q ${8 - smokeDriftX * 0.4} -14 3 -25`}
                    fill="none"
                    stroke={PALETA_SERIE.plata}
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    opacity={0.42}
                  />
                </g>
              )}
            </g>
          </g>

          {/* === TORSO / TRAJE SASTRE === */}
          <path
            d="M 112 242 Q 170 228 228 242 L 222 364 Q 170 374 118 364 Z"
            fill={`url(#suitGrad_${uid})`}
            stroke="#343744"
            strokeWidth="2"
          />
          {/* Camisa blanca V */}
          <polygon points="150,236 190,236 170,295" fill={PALETA_SERIE.hueso} />
          {/* Solapas del saco */}
          <polygon points="146,236 170,298 134,292 128,244" fill="#191B22" stroke="#3B3E4C" strokeWidth="1.4" />
          <polygon points="194,236 170,298 206,292 212,244" fill="#191B22" stroke="#3B3E4C" strokeWidth="1.4" />
          {/* Pañuelo de bolsillo blanco con acento vino */}
          <polygon points="194,274 210,271 206,283 192,282" fill={PALETA_SERIE.hueso} />
          <polygon points="198,274 205,268 206,274" fill={PALETA_SERIE.vinoBrillo} />

          {/* Corbata rojo vino con balanceo */}
          <g transform={`translate(170, 240) rotate(${tieSwing})`}>
            <polygon points="-7,0 7,0 5,13 -5,13" fill={PALETA_SERIE.vinoBrillo} />
            <polygon points="-5,13 5,13 11,94 0,110 -11,94" fill={`url(#tieGrad_${uid})`} stroke="#5E0F16" strokeWidth="1" />
          </g>
          {/* Botones sastre */}
          <circle cx="170" cy="318" r="3.2" fill="#3B3E4A" />
          <circle cx="170" cy="340" r="3.2" fill="#3B3E4A" />

          {/* === BRAZO DERECHO ARTICULADO (CIGARRILLO / TELÉFONO / PALANCA) === */}
          <g transform={`translate(224, 250) rotate(${shR})`}>
            <rect x="-12" y="0" width="24" height="58" rx="11" fill="#161820" stroke="#343744" strokeWidth="1.5" />
            <g transform={`translate(0, 52) rotate(${elbR})`}>
              <rect x="-10" y="0" width="20" height="50" rx="9" fill="#1A1C24" stroke="#3B3E4C" strokeWidth="1.5" />
              <rect x="-10" y="42" width="20" height="8" rx="3" fill={PALETA_SERIE.hueso} />
              <circle cx="0" cy="56" r="11" fill="#E8C9AE" stroke="#1E1E24" strokeWidth="1.5" />

              {/* Cigarrillo con brasa roja y humo plateado animado */}
              {showCigRight && (
                <g transform="translate(8, 56) rotate(-14)">
                  <rect x="0" y="-3" width="38" height="6" rx="2" fill={PALETA_SERIE.hueso} />
                  <rect x="0" y="-3" width="11" height="6" rx="2" fill="#C99663" />
                  <rect x="35" y="-3" width="5" height="6" rx="1.5" fill={PALETA_SERIE.vinoBrillo} />
                  {/* Volutas de humo plateado */}
                  <path
                    d={`M 39 -6 Q ${46 + smokeDriftX} -24 ${36 - smokeDriftX * 0.6} -42 T ${44 + smokeDriftX * 0.8} -68`}
                    fill="none"
                    stroke={PALETA_SERIE.plata}
                    strokeWidth="2.4"
                    strokeLinecap="round"
                    opacity={0.55 - smokePhase * 0.2}
                  />
                  <circle
                    cx={42 + smokeDriftX * 0.6}
                    cy={-26 - smokePhase * 34}
                    r={4 + smokePhase * 7}
                    fill={PALETA_SERIE.plata}
                    opacity={Math.max(0, 0.34 - smokePhase * 0.34)}
                  />
                </g>
              )}

              {/* Auricular rojo retro pegado a la oreja */}
              {showPhoneRight && (
                <g transform="translate(4, 48) rotate(26)">
                  <path
                    d="M -14 -36 Q 8 -18 8 0 Q 8 18 -14 36 L -24 28 Q -6 14 -6 0 Q -6 -14 -24 -28 Z"
                    fill={PALETA_SERIE.vinoBrillo}
                    stroke="#5E0F16"
                    strokeWidth="2"
                  />
                  <ellipse cx="-20" cy="-32" rx="10" ry="7" fill={PALETA_SERIE.vino} />
                  <ellipse cx="-20" cy="32" rx="10" ry="7" fill={PALETA_SERIE.vino} />
                </g>
              )}
            </g>
          </g>

          {/* === CABEZA ARTICULADA + GAFAS + BIGOTE + SOMBRERO === */}
          <g transform={`translate(170, 224) rotate(${headTiltDeg}) translate(-170, -224)`}>
            {/* Cabeza negra redonda icónica */}
            <circle
              cx="170"
              cy="170"
              r="68"
              fill={`url(#headGrad_${uid})`}
              stroke="#3A3D4A"
              strokeWidth="2"
            />
            {/* Luz de canto editorial */}
            <path
              d="M 118 138 A 62 62 0 0 1 170 106"
              fill="none"
              stroke={PALETA_SERIE.plata}
              strokeWidth="2.4"
              strokeLinecap="round"
              opacity="0.32"
            />

            {/* Gafas redondas blancas de doble contorno */}
            <g transform="translate(170, 168)">
              {/* Puente */}
              <path d="M -9 -2 Q 0 -8 9 -2" fill="none" stroke={PALETA_SERIE.hueso} strokeWidth="5" strokeLinecap="round" />
              {/* Patillas */}
              <line x1="-54" y1="-4" x2="-66" y2="-10" stroke={PALETA_SERIE.hueso} strokeWidth="4.5" strokeLinecap="round" />
              <line x1="54" y1="-4" x2="66" y2="-10" stroke={PALETA_SERIE.hueso} strokeWidth="4.5" strokeLinecap="round" />

              {/* Lente Izquierdo */}
              <g transform="translate(-31, 0)">
                <circle cx="0" cy="0" r="24" fill="#0B0B0F" stroke={PALETA_SERIE.hueso} strokeWidth="5.5" />
                <circle cx="0" cy="0" r="19" fill="none" stroke={PALETA_SERIE.plata} strokeWidth="1.4" opacity="0.55" />
                {/* Reflejo diagonal blanco */}
                <path d="M -11 -11 L -3 -15" stroke="#FFFFFF" strokeWidth="3.2" strokeLinecap="round" opacity="0.7" />
                {/* Párpado superior para fastidio/entrecerrado o parpadeo */}
                {(squint > 0.05 || blink > 0) && (
                  <rect
                    x="-22"
                    y="-24"
                    width="44"
                    height={blink > 0 ? 48 : 8 + squint * 16}
                    rx="6"
                    fill="#14151B"
                  />
                )}
              </g>

              {/* Lente Derecho (soporta guiño Lucifer) */}
              <g transform="translate(31, 0)">
                <circle cx="0" cy="0" r="24" fill="#0B0B0F" stroke={PALETA_SERIE.hueso} strokeWidth="5.5" />
                <circle cx="0" cy="0" r="19" fill="none" stroke={PALETA_SERIE.plata} strokeWidth="1.4" opacity="0.55" />
                {winkRight ? (
                  /* Guiño elegante curvo por encima/dentro de la gafa */
                  <path
                    d="M -13 2 Q 0 -10 13 2"
                    fill="none"
                    stroke={PALETA_SERIE.hueso}
                    strokeWidth="4.5"
                    strokeLinecap="round"
                  />
                ) : (
                  <>
                    <path d="M -11 -11 L -3 -15" stroke="#FFFFFF" strokeWidth="3.2" strokeLinecap="round" opacity="0.7" />
                    {(squint > 0.05 || blink > 0) && (
                      <rect
                        x="-22"
                        y="-24"
                        width="44"
                        height={blink > 0 ? 48 : 8 + squint * 16}
                        rx="6"
                        fill="#14151B"
                      />
                    )}
                  </>
                )}
              </g>
            </g>

            {/* Bigote plateado expresivo (habla con el bigote, SIN boca) */}
            <g transform={`translate(170, ${204 + talkWave * 0.55})`}>
              {/* Mitad izquierda */}
              <path
                d={`M 0 -2 C -14 -14, -36 -8, -42 ${2 - talkWave * 0.65} C -30 ${14 + talkWave * 0.4}, -12 10, 0 4 Z`}
                fill={PALETA_SERIE.hueso}
                stroke={PALETA_SERIE.plataDim}
                strokeWidth="1.4"
              />
              {/* Mitad derecha */}
              <path
                d={`M 0 -2 C 14 -14, 36 -8, 42 ${2 - talkWave * 0.65} C 30 ${14 + talkWave * 0.4}, 12 10, 0 4 Z`}
                fill={PALETA_SERIE.hueso}
                stroke={PALETA_SERIE.plataDim}
                strokeWidth="1.4"
              />
            </g>

            {/* Sombrero de copa con ala blanca (brinca con `hatJumpY`!) */}
            <g transform={`translate(170, ${108 - hatJumpY}) rotate(${hatTiltDeg}) translate(-170, -108)`}>
              {/* Copa negra con cinta rojo vino */}
              <path
                d="M 122 106 L 128 36 Q 170 28 212 36 L 218 106 Z"
                fill={`url(#hatCrown_${uid})`}
                stroke="#3A3D4A"
                strokeWidth="2"
              />
              {/* Cinta rojo vino */}
              <path d="M 123 90 Q 170 96 217 90 L 218 104 Q 170 110 122 104 Z" fill={PALETA_SERIE.vino} />
              {/* Ala blanca icónica */}
              <ellipse
                cx="170"
                cy="108"
                rx="86"
                ry="15"
                fill={PALETA_SERIE.hueso}
                stroke={PALETA_SERIE.plata}
                strokeWidth="2"
              />
              {/* Sombra bajo copa */}
              <ellipse cx="170" cy="106" rx="48" ry="6" fill="#0B0B0D" opacity="0.55" />
            </g>
          </g>
        </g>
      </svg>
    </div>
  );
};

// ============================================================================
// 2. CLIENTE RIG — PERSONAJE EN PÁNICO EN ESCRITORIO DESORDENADO
// ============================================================================

const ClienteRig: React.FC<{ hablando: boolean; panico: number }> = ({ hablando, panico }) => {
  const frame = useCurrentFrame();
  const shakeX = Math.sin(frame * 1.6) * 3.5 * panico;
  const shakeY = Math.cos(frame * 1.9) * 2.5 * panico;
  const armFlail = Math.sin(frame * 0.95) * 28 * panico;
  const mouthOpen = hablando ? 6 + Math.abs(Math.sin(frame * 1.15)) * 12 : 4;
  const sweatY = (frame * 3.4) % 58;
  const sweatY2 = ((frame * 3.4) + 28) % 58;

  return (
    <svg viewBox="0 0 320 340" width="320" height="340" style={{ overflow: "visible" }}>
      <g transform={`translate(${shakeX}, ${shakeY})`}>
        {/* Brazo derecho agitándose en pánico */}
        <g transform={`translate(212, 200) rotate(${-45 + armFlail})`}>
          <rect x="-10" y="0" width="20" height="62" rx="10" fill="#2A2B36" stroke="#454858" strokeWidth="1.5" />
          <g transform={`translate(0, 56) rotate(${-55 - armFlail * 0.6})`}>
            <rect x="-9" y="0" width="18" height="48" rx="9" fill="#2A2B36" stroke="#454858" strokeWidth="1.5" />
            <circle cx="0" cy="52" r="11" fill="#F0C7A8" stroke="#1E1E24" strokeWidth="1.5" />
          </g>
        </g>

        {/* Torso suéter editorial claro */}
        <path
          d="M 104 196 Q 160 182 216 196 L 228 320 L 92 320 Z"
          fill="#262833"
          stroke="#46495A"
          strokeWidth="2"
        />
        <polygon points="142,190 178,190 160,224" fill={PALETA_SERIE.hueso} />

        {/* Brazo izquierdo sosteniendo celular/teléfono a la oreja */}
        <g transform="translate(108, 204) rotate(132)">
          <rect x="-10" y="0" width="20" height="58" rx="10" fill="#2D2F3B" stroke="#46495A" strokeWidth="1.5" />
          <g transform="translate(0, 52) rotate(42)">
            <rect x="-9" y="0" width="18" height="48" rx="9" fill="#2D2F3B" stroke="#46495A" strokeWidth="1.5" />
            <circle cx="0" cy="50" r="10" fill="#F0C7A8" />
            {/* Celular iluminado */}
            <rect x="-14" y="28" width="14" height="30" rx="3" fill={PALETA_SERIE.vinoBrillo} stroke={PALETA_SERIE.hueso} strokeWidth="1.8" />
          </g>
        </g>

        {/* Cabello alborotado + coleta */}
        <circle cx="116" cy="112" r="24" fill="#1A1820" stroke="#363240" strokeWidth="1.8" />
        <path
          d="M 104 128 Q 98 62 162 56 Q 222 62 216 130 Q 200 94 160 94 Q 120 94 104 128 Z"
          fill="#1A1820"
          stroke="#363240"
          strokeWidth="1.8"
        />

        {/* Cabeza */}
        <circle cx="160" cy="134" r="52" fill="#F0C7A8" stroke="#1E1E24" strokeWidth="2.2" />

        {/* Ojos grandes de pánico + pupilas temblorosas */}
        <g transform="translate(160, 128)">
          <circle cx="-18" cy="0" r="13" fill="#FFFFFF" stroke="#1A1820" strokeWidth="2.4" />
          <circle cx="18" cy="0" r="13" fill="#FFFFFF" stroke="#1A1820" strokeWidth="2.4" />
          <circle cx={-18 + Math.sin(frame * 2.1) * 2.5} cy={Math.cos(frame * 2.4) * 2} r="4.5" fill="#0B0B0D" />
          <circle cx={18 + Math.sin(frame * 2.1) * 2.5} cy={Math.cos(frame * 2.4) * 2} r="4.5" fill="#0B0B0D" />
          {/* Cejas angustiadas */}
          <line x1="-30" y1="-16" x2="-8" y2="-22" stroke="#1A1820" strokeWidth="4" strokeLinecap="round" />
          <line x1="30" y1="-16" x2="8" y2="-22" stroke="#1A1820" strokeWidth="4" strokeLinecap="round" />
        </g>

        {/* Boca abierta gritando / hablando por teléfono */}
        <ellipse cx="160" cy="162" rx="14" ry={mouthOpen} fill="#4A1219" stroke="#1A1820" strokeWidth="2" />

        {/* Gotas de sudor volando */}
        <path
          d={`M 218 ${88 + sweatY} Q 226 ${100 + sweatY} 218 ${108 + sweatY} Q 210 ${100 + sweatY} 218 ${88 + sweatY} Z`}
          fill="#8ECAE6"
          opacity={1 - sweatY / 62}
        />
        <path
          d={`M 236 ${104 + sweatY2} Q 243 ${114 + sweatY2} 236 ${121 + sweatY2} Q 229 ${114 + sweatY2} 236 ${104 + sweatY2} Z`}
          fill="#8ECAE6"
          opacity={1 - sweatY2 / 62}
        />
      </g>
    </svg>
  );
};

// ============================================================================
// 3. ESCENARIOS DIBUJADOS (A: TERRAZA · B: ESCRITORIO · C: MÁQUINA FÍSICA)
// ============================================================================

const EscenarioTerraza: React.FC<{
  ringing: boolean;
  handsetOff: boolean;
  glassOnTable?: boolean;
  modoAnuncio?: boolean;
}> = ({ ringing, handsetOff, glassOnTable = false, modoAnuncio = false }) => {
  const frame = useCurrentFrame();
  const phoneShakeX = ringing ? Math.sin(frame * 2.8) * 9 : 0;
  const phoneShakeRot = ringing ? Math.cos(frame * 3.1) * 11 : 0;
  const wavePulse = (frame * 0.14) % 1;

  // Edificios skyline nocturno con ventanas iluminadas
  const edificios = [
    { x: 20, w: 120, h: 660, wins: [1, 0, 1, 1, 0, 1] },
    { x: 155, w: 155, h: 780, wins: [1, 1, 0, 1, 1, 0] },
    { x: 330, w: 110, h: 590, wins: [0, 1, 1, 0, 1, 1] },
    { x: 460, w: 170, h: 830, wins: [1, 0, 1, 0, 1, 1] },
    { x: 650, w: 135, h: 700, wins: [1, 1, 0, 1, 0, 1] },
    { x: 805, w: 145, h: 760, wins: [0, 1, 1, 1, 0, 1] },
    { x: 965, w: 120, h: 640, wins: [1, 0, 1, 0, 1, 0] },
  ];

  return (
    <AbsoluteFill>
      <svg viewBox="0 0 1080 1920" width="1080" height="1920">
        <defs>
          <linearGradient id="nightSky" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#08080C" />
            <stop offset="48%" stopColor="#121018" />
            <stop offset="100%" stopColor="#1B1217" />
          </linearGradient>
          <radialGradient id="crimsonMoon" cx="76%" cy="28%" r="32%">
            <stop offset="0%" stopColor={PALETA_SERIE.vino} stopOpacity="0.28" />
            <stop offset="60%" stopColor={PALETA_SERIE.vinoOscuro} stopOpacity="0.09" />
            <stop offset="100%" stopColor="#0B0B0D" stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* Cielo nocturno + halo lunar rojo vino */}
        <rect x="0" y="0" width="1080" height="1920" fill="url(#nightSky)" />
        <rect x="0" y="0" width="1080" height="1920" fill="url(#crimsonMoon)" />
        {/* Luna creciente editorial */}
        <circle cx="888" cy="390" r="46" fill={PALETA_SERIE.hueso} opacity="0.16" />
        <circle cx="906" cy="380" r="42" fill="#0F0E15" />

        {/* Skyline urbano nocturno */}
        {edificios.map((ed, i) => {
          const topY = 1480 - ed.h;
          return (
            <g key={i}>
              <rect
                x={ed.x}
                y={topY}
                width={ed.w}
                height={ed.h}
                fill="#111118"
                stroke="#1F202A"
                strokeWidth="2"
              />
              {ed.wins.map((on, wIdx) => {
                if (!on) return null;
                const wx = ed.x + 22 + (wIdx % 2) * (ed.w - 64);
                const wy = topY + 48 + Math.floor(wIdx / 2) * 95;
                const flicker = (frame + i * 17 + wIdx * 11) % 90 < 4 ? 0.15 : 0.42;
                return (
                  <rect
                    key={wIdx}
                    x={wx}
                    y={wy}
                    width="22"
                    height="32"
                    rx="2"
                    fill={wIdx % 3 === 0 ? PALETA_SERIE.hueso : "#D9A86C"}
                    opacity={flicker}
                  />
                );
              })}
            </g>
          );
        })}

        {/* Baranda metálica de terraza nocturna */}
        <rect x="0" y="1380" width="1080" height="540" fill="#0A0A0E" />
        <line x1="0" y1="1380" x2="1080" y2="1380" stroke={PALETA_SERIE.plata} strokeWidth="6" opacity="0.45" />
        <line x1="0" y1="1396" x2="1080" y2="1396" stroke={PALETA_SERIE.vino} strokeWidth="2.5" opacity="0.55" />
        {[80, 250, 420, 590, 760, 930].map((px) => (
          <rect key={px} x={px} y="1382" width="10" height="290" fill="#1D1E26" />
        ))}
        {/* Piso editorial de la terraza */}
        <rect x="0" y="1645" width="1080" height="275" fill="#111116" />
        <line x1="0" y1="1645" x2="1080" y2="1645" stroke="#282A35" strokeWidth="3" />

        {/* Mesa auxiliar de madera oscura a la izquierda con TELÉFONO ROJO RETRO */}
        <g transform="translate(88, 1280)">
          {/* Pata y tablero de mesa */}
          <rect x="132" y="100" width="22" height="310" fill="#1C181C" />
          <ellipse cx="143" cy="406" rx="78" ry="16" fill="#151216" stroke="#2B252C" strokeWidth="2" />
          <rect x="0" y="76" width="290" height="28" rx="10" fill="#241B1E" stroke="#45333A" strokeWidth="2.5" />

          {/* Vaso dejado sobre la mesa en Cut 3A */}
          {glassOnTable && (
            <g transform="translate(232, 34)">
              {modoAnuncio ? (
                <>
                  <rect x="-14" y="10" width="28" height="28" rx="4" fill="#16161C" stroke={PALETA_SERIE.plata} strokeWidth="2.2" />
                  <path d="M 14 15 Q 23 15 23 24 Q 23 32 14 32" fill="none" stroke={PALETA_SERIE.plata} strokeWidth="2.2" />
                </>
              ) : (
                <>
                  <path d="M -14 8 L 14 8 L 11 40 L -11 40 Z" fill="rgba(244,242,236,0.18)" stroke={PALETA_SERIE.plata} strokeWidth="2.2" />
                  <path d="M -11 22 L 11 22 L 9.5 38 L -9.5 38 Z" fill="#C26A27" />
                </>
              )}
            </g>
          )}

          {/* Teléfono Rojo Retro */}
          <g transform={`translate(${128 + phoneShakeX}, 44) rotate(${phoneShakeRot})`}>
            {/* Base del teléfono rojo */}
            <path
              d="M -68 32 L -52 -16 L 52 -16 L 68 32 Z"
              fill={PALETA_SERIE.vino}
              stroke="#5E0F16"
              strokeWidth="3"
            />
            {/* Disco rotatorio clásico */}
            <circle cx="0" cy="8" r="24" fill={PALETA_SERIE.hueso} stroke="#141418" strokeWidth="3" />
            <circle cx="0" cy="8" r="10" fill="#141418" />
            {[0, 45, 90, 135, 180, 225, 270, 315].map((ang) => {
              const rad = (ang * Math.PI) / 180;
              return (
                <circle
                  key={ang}
                  cx={Math.cos(rad) * 17}
                  cy={8 + Math.sin(rad) * 17}
                  r="3"
                  fill="#141418"
                />
              );
            })}
            {/* Horquillas */}
            <rect x="-38" y="-26" width="10" height="14" rx="3" fill={PALETA_SERIE.plata} />
            <rect x="28" y="-26" width="10" height="14" rx="3" fill={PALETA_SERIE.plata} />

            {/* Auricular sobre la base (solo cuando NO está descolgado) */}
            {!handsetOff && (
              <g transform={`translate(0, ${ringing ? -28 - Math.abs(Math.sin(frame * 2.8)) * 12 : -28})`}>
                <path
                  d="M -78 4 Q 0 -22 78 4 L 68 20 Q 0 0 -68 20 Z"
                  fill={PALETA_SERIE.vinoBrillo}
                  stroke="#5E0F16"
                  strokeWidth="3"
                />
                <ellipse cx="-68" cy="14" rx="18" ry="12" fill={PALETA_SERIE.vinoBrillo} stroke="#5E0F16" strokeWidth="2.5" />
                <ellipse cx="68" cy="14" rx="18" ry="12" fill={PALETA_SERIE.vinoBrillo} stroke="#5E0F16" strokeWidth="2.5" />
              </g>
            )}

            {/* Ondas sonoras + cartel cómic RING-RING! */}
            {ringing && (
              <>
                <path
                  d="M -98 -32 Q -122 -56 -96 -84"
                  fill="none"
                  stroke={PALETA_SERIE.vinoBrillo}
                  strokeWidth="6"
                  strokeLinecap="round"
                  opacity={1 - wavePulse * 0.5}
                />
                <path
                  d="M 98 -32 Q 122 -56 96 -84"
                  fill="none"
                  stroke={PALETA_SERIE.vinoBrillo}
                  strokeWidth="6"
                  strokeLinecap="round"
                  opacity={1 - wavePulse * 0.5}
                />
                <path
                  d="M -124 -24 Q -156 -56 -122 -98"
                  fill="none"
                  stroke={PALETA_SERIE.hueso}
                  strokeWidth="4"
                  strokeLinecap="round"
                  opacity={0.75 - wavePulse * 0.55}
                />
                <path
                  d="M 124 -24 Q 156 -56 122 -98"
                  fill="none"
                  stroke={PALETA_SERIE.hueso}
                  strokeWidth="4"
                  strokeLinecap="round"
                  opacity={0.75 - wavePulse * 0.55}
                />
              </>
            )}
          </g>
        </g>

        {/* Burbuja cómic RING-RING! grande y legible arriba del teléfono */}
        {ringing && (
          <g transform={`translate(216, ${1140 + Math.sin(frame * 1.9) * 8}) rotate(-7)`}>
            <rect
              x="-145"
              y="-46"
              width="290"
              height="82"
              rx="18"
              fill={PALETA_SERIE.vinoBrillo}
              stroke={PALETA_SERIE.hueso}
              strokeWidth="4"
            />
            <polygon points="-20,36 16,36 -6,62" fill={PALETA_SERIE.vinoBrillo} />
            <text
              x="0"
              y="10"
              textAnchor="middle"
              fill={PALETA_SERIE.hueso}
              fontFamily={SANS}
              fontWeight="900"
              fontSize="40"
              letterSpacing="2"
            >
              RING-RING!
            </text>
          </g>
        )}
      </svg>
    </AbsoluteFill>
  );
};

// --- Escenario B: Escritorio Caótico del Cliente ---

const EscenarioEscritorioCaos: React.FC<{
  hablando: boolean;
  selloProgreso: number;
  selloTexto: string;
  selloSub: string;
}> = ({ hablando, selloProgreso, selloTexto, selloSub }) => {
  const frame = useCurrentFrame();

  // Hojas volando en arcos dinámicos
  const hojas = [
    { x0: 140, y0: 660, dx: 24, dy: -16, rot: -18, phase: 0 },
    { x0: 820, y0: 540, dx: -26, dy: 14, rot: 24, phase: 1.4 },
    { x0: 210, y0: 470, dx: 20, dy: 22, rot: 12, phase: 2.7 },
    { x0: 760, y0: 780, dx: -18, dy: -20, rot: -28, phase: 4.1 },
    { x0: 490, y0: 410, dx: 18, dy: 18, rot: 8, phase: 5.2 },
  ];

  // Humo de la laptop
  const smoke1 = (frame * 0.06) % 1;
  const smoke2 = ((frame * 0.06) + 0.5) % 1;

  return (
    <AbsoluteFill>
      <svg viewBox="0 0 1080 1920" width="1080" height="1920">
        <defs>
          <linearGradient id="roomWall" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor="#161116" />
            <stop offset="65%" stopColor="#1E151B" />
            <stop offset="100%" stopColor="#0E0B0F" />
          </linearGradient>
        </defs>

        {/* Pared estudio nocturno */}
        <rect x="0" y="0" width="1080" height="1920" fill="url(#roomWall)" />
        {/* Halo rojo de alarma ambiental */}
        <circle cx="540" cy="820" r="480" fill={PALETA_SERIE.vino} opacity="0.14" />

        {/* Reloj de pared marcando medianoche 12:00 */}
        <g transform="translate(860, 410)">
          <circle cx="0" cy="0" r="76" fill={PALETA_SERIE.hueso} stroke="#2B262E" strokeWidth="10" />
          <line x1="0" y1="0" x2="0" y2="-48" stroke={PALETA_SERIE.carbon} strokeWidth="7" strokeLinecap="round" />
          <line x1="0" y1="0" x2="4" y2="-36" stroke={PALETA_SERIE.vinoBrillo} strokeWidth="5" strokeLinecap="round" />
          <circle cx="0" cy="0" r="7" fill={PALETA_SERIE.carbon} />
        </g>

        {/* Estantería torcida con libros desordenados */}
        <g transform="translate(85, 420) rotate(-3)">
          <rect x="0" y="130" width="320" height="18" rx="4" fill="#2A2025" />
          <rect x="20" y="34" width="34" height="96" rx="4" fill="#3B2B32" />
          <rect x="62" y="20" width="40" height="110" rx="4" fill={PALETA_SERIE.vinoOscuro} />
          <rect x="112" y="42" width="32" height="88" rx="4" fill="#323442" transform="rotate(14 128 130)" />
          <rect x="175" y="28" width="36" height="102" rx="4" fill="#463E44" />
        </g>

        {/* Hojas de manuscrito volando */}
        {hojas.map((h, i) => {
          const x = h.x0 + Math.sin(frame * 0.14 + h.phase) * h.dx;
          const y = h.y0 + Math.cos(frame * 0.12 + h.phase) * h.dy;
          const r = h.rot + Math.sin(frame * 0.18 + h.phase) * 14;
          return (
            <g key={i} transform={`translate(${x}, ${y}) rotate(${r})`}>
              <rect x="-42" y="-56" width="84" height="112" rx="4" fill={PALETA_SERIE.hueso} stroke="#B9B5AC" strokeWidth="2" />
              <line x1="-26" y1="-34" x2="26" y2="-34" stroke="#8B9099" strokeWidth="4" />
              <line x1="-26" y1="-16" x2="22" y2="-16" stroke="#8B9099" strokeWidth="4" />
              <line x1="-26" y1="2" x2="28" y2="2" stroke="#8B9099" strokeWidth="4" />
              <line x1="-26" y1="20" x2="12" y2="20" stroke={PALETA_SERIE.vinoBrillo} strokeWidth="5" />
            </g>
          );
        })}

        {/* Cliente en pánico detrás del escritorio */}
        <g transform="translate(150, 740) scale(1.42)">
          <ClienteRig hablando={hablando} panico={1} />
        </g>

        {/* Escritorio de madera en primer plano */}
        <rect x="0" y="1148" width="1080" height="44" fill="#322327" stroke="#533940" strokeWidth="3" />
        <rect x="0" y="1192" width="1080" height="728" fill="#140F12" />

        {/* Pila caótica de papeles a la izquierda del escritorio */}
        <g transform="translate(80, 1082)">
          <rect x="0" y="34" width="150" height="32" rx="4" fill={PALETA_SERIE.hueso} transform="rotate(-4)" />
          <rect x="10" y="12" width="142" height="28" rx="4" fill="#E3DFD7" transform="rotate(5)" />
          <rect x="6" y="-8" width="136" height="24" rx="4" fill={PALETA_SERIE.hueso} transform="rotate(-7)" />
        </g>

        {/* Laptop echando humo a la derecha */}
        <g transform="translate(620, 998)">
          {/* Humo saliendo de la laptop */}
          <circle
            cx={120 + Math.sin(frame * 0.2) * 18}
            cy={-20 - smoke1 * 180}
            r={28 + smoke1 * 42}
            fill={PALETA_SERIE.plata}
            opacity={0.34 * (1 - smoke1)}
          />
          <circle
            cx={155 + Math.cos(frame * 0.23) * 22}
            cy={-10 - smoke2 * 195}
            r={24 + smoke2 * 48}
            fill={PALETA_SERIE.vinoBrillo}
            opacity={0.28 * (1 - smoke2)}
          />
          {/* Pantalla abierta con alerta roja */}
          <rect x="26" y="0" width="248" height="148" rx="12" fill="#17171F" stroke={PALETA_SERIE.plata} strokeWidth="4" />
          <rect x="40" y="14" width="220" height="118" rx="6" fill={frame % 12 < 6 ? "#3A0D13" : "#56121B"} />
          <text
            x="150"
            y="84"
            textAnchor="middle"
            fill={PALETA_SERIE.hueso}
            fontFamily={MONO}
            fontWeight="900"
            fontSize="44"
          >
            ERROR IA
          </text>
          {/* Base teclado */}
          <polygon points="0,148 300,148 326,174 -24,174" fill="#2A2C36" stroke={PALETA_SERIE.plataDim} strokeWidth="2.5" />
        </g>

        {/* SELLO GIGANTE 94% IA golpeando en diagonal arriba del cliente sin taparle la cara */}
        {selloProgreso > 0.01 && (
          <g
            transform={`translate(540, 565) scale(${interpolate(selloProgreso, [0, 1], [2.4, 1])}) rotate(-9)`}
            opacity={Math.min(1, selloProgreso * 1.6)}
          >
            <rect
              x="-330"
              y="-128"
              width="660"
              height="256"
              rx="24"
              fill="rgba(11,11,13,0.9)"
              stroke={PALETA_SERIE.vinoBrillo}
              strokeWidth="14"
            />
            <rect
              x="-310"
              y="-108"
              width="620"
              height="216"
              rx="14"
              fill="none"
              stroke={PALETA_SERIE.vinoBrillo}
              strokeWidth="4"
              strokeDasharray="16 10"
            />
            <text
              x="0"
              y="18"
              textAnchor="middle"
              fill={PALETA_SERIE.vinoBrillo}
              fontFamily={SANS}
              fontWeight="900"
              fontSize="124"
              letterSpacing="-2"
            >
              {selloTexto}
            </text>
            <text
              x="0"
              y="84"
              textAnchor="middle"
              fill={PALETA_SERIE.hueso}
              fontFamily={MONO}
              fontWeight="800"
              fontSize="38"
              letterSpacing="10"
            >
              {selloSub}
            </text>
          </g>
        )}
      </svg>
    </AbsoluteFill>
  );
};

// --- Escenario C: Máquina Física Retro-Táctica de El Socio (CERO menú web) ---

const EscenarioMaquinaSocio: React.FC<{
  faseMaquina: number; // 0..1 progreso dentro de la máquina
  palancaAbajo: number; // 0..1
  libros: string[];
  selloResultado: string;
  mostrarSelloFinal: number; // 0..1 spring
}> = ({ faseMaquina, palancaAbajo, libros, selloResultado, mostrarSelloFinal }) => {
  const frame = useCurrentFrame();
  const gearRot = frame * 4.5 * (0.3 + palancaAbajo * 1.4);
  const pulseScale = 1 + Math.sin(frame * 0.75) * 0.022 * palancaAbajo;
  const gaugeAngle = -110 + palancaAbajo * 185 + Math.sin(frame * 0.45) * 6;
  const steamPhase = (frame * 0.07) % 1;

  // Dibujar un engranaje mecánico limpio
  const Gear: React.FC<{ cx: number; cy: number; r: number; rot: number; color: string }> = ({
    cx,
    cy,
    r,
    rot,
    color,
  }) => (
    <g transform={`translate(${cx}, ${cy}) rotate(${rot})`}>
      {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
        <rect
          key={a}
          x={-11}
          y={-r - 14}
          width="22"
          height="24"
          rx="4"
          fill={color}
          transform={`rotate(${a})`}
        />
      ))}
      <circle cx="0" cy="0" r={r} fill={color} stroke="#0B0B0D" strokeWidth="4" />
      <circle cx="0" cy="0" r={r * 0.42} fill="#14141A" stroke={PALETA_SERIE.plata} strokeWidth="3" />
    </g>
  );

  // Dibujar libro físico grande y 100% legible en celular
  const LibroFisico: React.FC<{ label: string; x: number; y: number; rot: number; listo: boolean }> = ({
    label,
    x,
    y,
    rot,
    listo,
  }) => (
    <g transform={`translate(${x}, ${y}) rotate(${rot})`}>
      <rect
        x="-56"
        y="-70"
        width="112"
        height="140"
        rx="10"
        fill={listo ? PALETA_SERIE.hueso : "#2C2E38"}
        stroke={listo ? PALETA_SERIE.vinoBrillo : PALETA_SERIE.plataDim}
        strokeWidth="4.5"
      />
      {/* Lomo del libro */}
      <rect
        x="-56"
        y="-70"
        width="20"
        height="140"
        rx="6"
        fill={listo ? PALETA_SERIE.vino : "#1D1E26"}
      />
      <text
        x="8"
        y="12"
        textAnchor="middle"
        fill={listo ? PALETA_SERIE.carbon : PALETA_SERIE.hueso}
        fontFamily={SANS}
        fontWeight="900"
        fontSize="48"
      >
        {label}
      </text>
      {listo && (
        <circle cx="38" cy="-46" r="16" fill={PALETA_SERIE.vinoBrillo} />
      )}
      {listo && (
        <text x="38" y="-40" textAnchor="middle" fill={PALETA_SERIE.hueso} fontFamily={SANS} fontWeight="900" fontSize="22">
          ✓
        </text>
      )}
    </g>
  );

  return (
    <AbsoluteFill>
      <svg viewBox="0 0 1080 1920" width="1080" height="1920">
        <defs>
          <radialGradient id="workshopBg" cx="50%" cy="46%" r="60%">
            <stop offset="0%" stopColor="#1D171C" />
            <stop offset="65%" stopColor="#101015" />
            <stop offset="100%" stopColor="#09090C" />
          </radialGradient>
        </defs>

        {/* Taller noir con arcos arquitectónicos sutiles */}
        <rect x="0" y="0" width="1080" height="1920" fill="url(#workshopBg)" />
        <path d="M 80 1440 L 80 420 Q 540 160 1000 420 L 1000 1440" fill="none" stroke="#22232D" strokeWidth="6" />
        <rect x="0" y="1370" width="1080" height="550" fill="#0C0C10" />
        <line x1="0" y1="1370" x2="1080" y2="1370" stroke="#2D2F3B" strokeWidth="4" />

        {/* Libros ENTRANDO por la tolva superior (primera mitad de la máquina) */}
        {libros.map((lbl, i) => {
          const p = interpolate(faseMaquina, [i * 0.12, i * 0.12 + 0.24], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          });
          if (p <= 0 || p >= 0.99) return null;
          const bx = interpolate(p, [0, 1], [160 + i * 55, 420]);
          const by = interpolate(p, [0, 1], [230, 620]);
          const rot = interpolate(p, [0, 1], [-22 + i * 10, 18]);
          return <LibroFisico key={`in_${lbl}`} label={lbl} x={bx} y={by} rot={rot} listo={false} />;
        })}

        {/* === MÁQUINA FÍSICA RETRO-TÁCTICA DE EL SOCIO === */}
        <g transform={`translate(540, 960) scale(${pulseScale}) translate(-540, -960)`}>
          {/* Chimenea de vapor trasera */}
          <rect x="650" y="490" width="54" height="160" rx="8" fill="#1F212A" stroke={PALETA_SERIE.plataDim} strokeWidth="3" />
          <rect x="638" y="476" width="78" height="22" rx="6" fill={PALETA_SERIE.vino} />
          {/* Vapor y chispas sutiles */}
          {palancaAbajo > 0.3 && (
            <>
              <circle
                cx={677 + Math.sin(frame * 0.25) * 20}
                cy={450 - steamPhase * 170}
                r={20 + steamPhase * 34}
                fill={PALETA_SERIE.plata}
                opacity={0.35 * (1 - steamPhase)}
              />
              <circle
                cx={700 + Math.cos(frame * 0.4) * 35}
                cy={440 - ((steamPhase + 0.45) % 1) * 140}
                r="6"
                fill={PALETA_SERIE.vinoBrillo}
                opacity={0.85}
              />
            </>
          )}

          {/* Tolva superior de entrada */}
          <polygon
            points="310,550 530,550 480,665 360,665"
            fill="#242630"
            stroke={PALETA_SERIE.plata}
            strokeWidth="4"
          />
          <rect x="300" y="534" width="240" height="22" rx="6" fill={PALETA_SERIE.vino} />

          {/* Rampa de salida derecha */}
          <polygon
            points="780,920 960,965 944,1040 780,1030"
            fill="#1D1F28"
            stroke={PALETA_SERIE.plata}
            strokeWidth="4"
          />

          {/* Cuerpo principal de acero remachado */}
          <rect
            x="240"
            y="660"
            width="560"
            height="580"
            rx="28"
            fill="#16171F"
            stroke={PALETA_SERIE.plata}
            strokeWidth="5"
          />
          {/* Placa frontal remachada */}
          <rect
            x="270"
            y="690"
            width="500"
            height="520"
            rx="18"
            fill="#111218"
            stroke="#2F3240"
            strokeWidth="3"
          />
          {/* Remaches metálicos en las 4 esquinas */}
          {[
            [290, 710],
            [750, 710],
            [290, 1190],
            [750, 1190],
          ].map(([rx, ry], idx) => (
            <circle key={idx} cx={rx} cy={ry} r="8" fill={PALETA_SERIE.plataDim} />
          ))}

          {/* Placa grabada EL SOCIO */}
          <rect x="380" y="714" width="280" height="50" rx="8" fill={PALETA_SERIE.vino} />
          <text
            x="520"
            y="749"
            textAnchor="middle"
            fill={PALETA_SERIE.hueso}
            fontFamily={SERIF}
            fontWeight="700"
            fontSize="30"
            letterSpacing="4"
          >
            EL SOCIO
          </text>

          {/* Ventana de engranajes mecánicos girando */}
          <rect x="304" y="794" width="270" height="230" rx="16" fill="#0A0A0E" stroke="#363948" strokeWidth="3.5" />
          <Gear cx={392} cy={882} r={54} rot={gearRot} color={PALETA_SERIE.plata} />
          <Gear cx={496} cy={948} r={42} rot={-gearRot * 1.28} color={PALETA_SERIE.vinoBrillo} />

          {/* Manómetro analógico de presión */}
          <g transform="translate(670, 894)">
            <circle cx="0" cy="0" r="72" fill={PALETA_SERIE.hueso} stroke={PALETA_SERIE.plataDim} strokeWidth="8" />
            <path d="M -46 28 A 54 54 0 1 1 46 28" fill="none" stroke={PALETA_SERIE.carbon} strokeWidth="6" />
            <path d="M 16 -52 A 54 54 0 0 1 46 28" fill="none" stroke={PALETA_SERIE.vinoBrillo} strokeWidth="9" />
            <g transform={`rotate(${gaugeAngle})`}>
              <line x1="0" y1="8" x2="0" y2="-48" stroke={PALETA_SERIE.vinoBrillo} strokeWidth="6" strokeLinecap="round" />
            </g>
            <circle cx="0" cy="0" r="10" fill={PALETA_SERIE.carbon} />
          </g>

          {/* Palanca mecánica lateral izquierda que jala El Socio */}
          <g transform={`translate(240, 960) rotate(${-50 + palancaAbajo * 95})`}>
            <rect x="-110" y="-8" width="110" height="16" rx="6" fill={PALETA_SERIE.plata} stroke="#141418" strokeWidth="2" />
            <circle cx="-114" cy="0" r="22" fill={PALETA_SERIE.vinoBrillo} stroke={PALETA_SERIE.hueso} strokeWidth="3" />
          </g>

          {/* Patas pesadas industriales */}
          <rect x="290" y="1240" width="54" height="130" rx="8" fill="#1D1F28" />
          <rect x="696" y="1240" width="54" height="130" rx="8" fill="#1D1F28" />
        </g>

        {/* Libros SALIENDO disparados y limpios con ✓ */}
        {libros.map((lbl, i) => {
          const p = interpolate(faseMaquina, [0.46 + i * 0.08, 0.62 + i * 0.08], [0, 1], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          });
          if (p <= 0) return null;
          const destX = 190 + i * 230;
          const destY = 1190 + (i % 2 === 0 ? -18 : 20);
          const bx = interpolate(p, [0, 1], [860, destX], { easing: Easing.out(Easing.cubic) });
          const by = interpolate(p, [0, 1], [980, destY], { easing: Easing.out(Easing.back(1.25)) });
          const rot = interpolate(p, [0, 1], [30, -6 + i * 4]);
          return <LibroFisico key={`out_${lbl}`} label={lbl} x={bx} y={by} rot={rot} listo={true} />;
        })}

        {/* SELLO LIMPIO FINAL: 4 IDIOMAS · 3% IA */}
        {mostrarSelloFinal > 0.01 && (
          <g
            transform={`translate(540, 520) scale(${interpolate(mostrarSelloFinal, [0, 1], [1.7, 1])})`}
            opacity={Math.min(1, mostrarSelloFinal * 1.6)}
          >
            <rect
              x="-420"
              y="-92"
              width="840"
              height="184"
              rx="22"
              fill={PALETA_SERIE.hueso}
              stroke={PALETA_SERIE.vinoBrillo}
              strokeWidth="10"
            />
            <text
              x="0"
              y="24"
              textAnchor="middle"
              fill={PALETA_SERIE.carbon}
              fontFamily={SANS}
              fontWeight="900"
              fontSize="74"
              letterSpacing="-1"
            >
              {selloResultado}
            </text>
          </g>
        )}
      </svg>
    </AbsoluteFill>
  );
};

// ============================================================================
// 4. SUBTÍTULOS CINÉTICOS LIMPIOS (DIFERENCIADOS: SOCIO vs CLIENTE TELÉFONO)
// ============================================================================

const SubtituloDialogo: React.FC<{ sub: SubtituloLinea; tActual: number }> = ({ sub, tActual }) => {
  const { fps } = useVideoConfig();
  const localF = Math.max(0, Math.round((tActual - sub.inicio_s) * fps));
  const pop = spring({ frame: localF, fps, config: { damping: 14, stiffness: 260, mass: 0.5 } });
  const esCliente = sub.hablante === "cliente";

  return (
    <div
      style={{
        position: "absolute",
        left: 68,
        right: 68,
        bottom: SAFE.bottom - 14,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        transform: `translateY(${interpolate(pop, [0, 1], [18, 0])}px) scale(${interpolate(pop, [0, 1], [0.94, 1])})`,
        opacity: Math.min(1, pop * 1.4),
      }}
    >
      {/* Distintivo visual claro: CLIENTE POR TELÉFONO vs EL SOCIO */}
      {esCliente && (
        <div
          style={{
            marginBottom: 10,
            padding: "6px 18px",
            borderRadius: 999,
            backgroundColor: PALETA_SERIE.vinoBrillo,
            color: PALETA_SERIE.hueso,
            fontFamily: MONO,
            fontSize: 22,
            fontWeight: 800,
            letterSpacing: "0.14em",
            boxShadow: "0 6px 18px rgba(0,0,0,0.45)",
          }}
        >
          ☎ LLAMADA ENTRANTE
        </div>
      )}
      <div
        style={{
          padding: "20px 30px",
          borderRadius: 20,
          backgroundColor: esCliente ? PALETA_SERIE.hueso : "rgba(11, 11, 13, 0.92)",
          border: esCliente
            ? `4px solid ${PALETA_SERIE.vinoBrillo}`
            : `3px solid ${PALETA_SERIE.vino}`,
          boxShadow: "0 14px 36px rgba(0,0,0,0.62)",
          textAlign: "center",
          maxWidth: 920,
        }}
      >
        <span
          style={{
            fontFamily: SANS,
            fontSize: 48,
            fontWeight: 900,
            lineHeight: 1.15,
            color: esCliente ? PALETA_SERIE.carbon : PALETA_SERIE.hueso,
            letterSpacing: "-0.015em",
          }}
        >
          <TextoResaltado
            texto={sub.texto}
            resaltar={sub.resaltar}
            colorResalte={esCliente ? PALETA_SERIE.vino : PALETA_SERIE.vinoBrillo}
          />
        </span>
      </div>
    </div>
  );
};

// ============================================================================
// 5. COMPOSICIÓN PRINCIPAL — 4 ESCENAS DE ACCIÓN + OUTRO LIMPIO
// ============================================================================

export const SerieSocio: React.FC<PropsSerieSocio> = (rawProps) => {
  const props: PropsSerieSocio = { ...EPISODIO_PILOTO_01_PROPS, ...rawProps };
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const [t1, t2, t3, tOutro] = props.cortes_actos_s || [4.6, 10.6, 20.2, 24.5];
  const tDescolgar = props.descolgar_s ?? Math.min(1.6, t1 * 0.38);
  const modoAnuncio = Boolean(props.modo_anuncio);

  // Subtítulo activo actual (solo diálogos)
  const subActivo = (props.subtitulos || []).find((s) => t >= s.inicio_s && t <= s.fin_s);
  const socioHablando = subActivo?.hablante === "socio";
  const clienteHablando = subActivo?.hablante === "cliente";

  // Fronteras internas de Escena 3 (4 cortes rápidos ~2.2s cada uno)
  const durE3 = Math.max(4.0, t3 - t2);
  const t3b = t2 + durE3 * 0.24; // Sprint corriendo
  const t3c = t2 + durE3 * 0.44; // Máquina tragando libros
  const t3d = t2 + durE3 * 0.74; // Salida + sello 4 IDIOMAS · 3% IA

  // --- ESCENA 1: TERRAZA + RING-RING + DESCOLGAR ---
  const renderEscena1 = () => {
    const ringing = t < tDescolgar;
    const descolgo = t >= tDescolgar;
    const punchIn = descolgo ? 1.18 : interpolate(t, [0, tDescolgar], [1.0, 1.06], { extrapolateRight: "clamp" });
    const panX = descolgo ? -78 : 0;
    const panY = descolgo ? -95 : 0;

    // El sombrero brinca con el timbre al inicio (y ya está vivo en Frame 0)
    const ringBeat = ringing ? Math.abs(Math.sin((t + 0.12) * Math.PI * 3.1)) : 0;
    const hatJump = ringing ? 18 + ringBeat * 24 : 0;
    const hatTilt = ringing ? -9 - ringBeat * 7 : -3;

    return (
      <AbsoluteFill
        style={{
          transform: `translate(${panX}px, ${panY}px) scale(${punchIn})`,
          transformOrigin: "62% 58%",
        }}
      >
        <EscenarioTerraza ringing={ringing} handsetOff={descolgo} modoAnuncio={modoAnuncio} />

        {/* SocioRig articulado en la terraza (visible al 100% desde Frame 0) */}
        <div
          style={{
            position: "absolute",
            right: 48,
            top: 945,
          }}
        >
          <SocioRig
            pose={descolgo ? "telefono" : "terraza_sorpresa"}
            modoAnuncio={modoAnuncio}
            hablando={socioHablando}
            hatJumpY={hatJump}
            hatTiltDeg={hatTilt}
            headTiltDeg={descolgo ? -8 : -6}
            squint={descolgo ? 0.65 : 0.45}
            scale={1.48}
          />
        </div>

        {/* TITULAR PORTADA SERIF GIGANTE — FRAME 0 A OPACITY 1 (CERO FADE-IN, CERO DUPLICADO ABAJO) */}
        {!descolgo && (
          <div
            style={{
              position: "absolute",
              top: SAFE.top,
              left: SAFE.left,
              right: SAFE.left,
              opacity: 1,
            }}
          >
            <div
              style={{
                fontFamily: SERIF,
                fontSize: 94,
                fontWeight: 700,
                lineHeight: 1.02,
                color: PALETA_SERIE.hueso,
                letterSpacing: "-0.025em",
                textShadow: "0 10px 30px rgba(0,0,0,0.85)",
              }}
            >
              <TextoResaltado
                texto={props.titular_portada}
                resaltar={props.palabra_resaltada}
                colorResalte={PALETA_SERIE.vinoBrillo}
              />
            </div>
          </div>
        )}
      </AbsoluteFill>
    );
  };

  // --- ESCENA 2: WHIP-PAN A ESCRITORIO DEL CLIENTE + SELLO 94% IA ---
  const renderEscena2 = () => {
    const localT = t - t1;
    const localF = Math.round(localT * fps);
    const whipProgress = interpolate(localT, [0, 0.22], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.cubic),
    });
    const whipX = interpolate(whipProgress, [0, 1], [1080, 0]);

    const tSello = (t2 - t1) * 0.45;
    const selloF = Math.max(0, Math.round((localT - tSello) * fps));
    const selloProgreso =
      localT >= tSello
        ? spring({ frame: selloF, fps, config: { damping: 11, stiffness: 280, mass: 0.7 } })
        : 0;

    // Golpe de cámara justo cuando cae el sello 94% IA
    const impactDecay = localT >= tSello ? Math.max(0, 1 - (localT - tSello) * 4.5) : 0;
    const shakeX = Math.sin(localF * 2.7) * 18 * impactDecay;
    const shakeY = Math.cos(localF * 3.1) * 14 * impactDecay;
    const punchScale = localT >= tSello ? 1.08 : interpolate(localT, [0, tSello], [1.0, 1.04], { extrapolateRight: "clamp" });

    return (
      <AbsoluteFill
        style={{
          transform: `translate(${whipX + shakeX}px, ${shakeY}px) scale(${punchScale})`,
        }}
      >
        <EscenarioEscritorioCaos
          hablando={clienteHablando}
          selloProgreso={selloProgreso}
          selloTexto={props.sello_problema}
          selloSub={props.sello_problema_sub}
        />

        {/* Pill superior limpia de llamada activa */}
        <div
          style={{
            position: "absolute",
            top: SAFE.top,
            left: SAFE.left,
            display: "flex",
            alignItems: "center",
            gap: 14,
            padding: "12px 24px",
            borderRadius: 999,
            backgroundColor: "rgba(11,11,13,0.88)",
            border: `3px solid ${PALETA_SERIE.vinoBrillo}`,
          }}
        >
          <div
            style={{
              width: 14,
              height: 14,
              borderRadius: "50%",
              backgroundColor: PALETA_SERIE.vinoBrillo,
              opacity: frame % 14 < 7 ? 1 : 0.35,
            }}
          />
          <span
            style={{
              fontFamily: MONO,
              fontSize: 26,
              fontWeight: 800,
              color: PALETA_SERIE.hueso,
              letterSpacing: "0.08em",
            }}
          >
            EN LLAMADA · 00:0{Math.min(9, Math.max(1, Math.floor(localT + 1)))}
          </span>
        </div>
      </AbsoluteFill>
    );
  };

  // --- ESCENA 3: ACCIÓN FÍSICA (SOSTÉN MI VASO -> SPRINT -> MÁQUINA -> 4 IDIOMAS · 3% IA) ---
  const renderEscena3 = () => {
    // Cut 3A: El Socio sonriendo sobrado, deja el vaso y acomoda su corbata
    if (t < t3b) {
      const localT = t - t2;
      const durA = Math.max(0.5, t3b - t2);
      const glassDrop = interpolate(localT, [durA * 0.35, durA * 0.65], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
      const tieAdj = interpolate(localT, [durA * 0.65, durA * 0.95], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
      const zoom = interpolate(localT, [0, durA], [1.18, 1.28], { extrapolateRight: "clamp" });

      return (
        <AbsoluteFill style={{ transform: `scale(${zoom}) translate(-55px, -85px)` }}>
          <EscenarioTerraza
            ringing={false}
            handsetOff={false}
            glassOnTable={glassDrop >= 0.72}
            modoAnuncio={modoAnuncio}
          />
          <div style={{ position: "absolute", right: 70, top: 925 }}>
            <SocioRig
              pose="sobrado_vaso"
              modoAnuncio={modoAnuncio}
              hablando={socioHablando}
              headTiltDeg={6}
              squint={0.55}
              glassDropProgress={glassDrop}
              tieAdjustProgress={tieAdj}
              scale={1.5}
            />
          </div>
        </AbsoluteFill>
      );
    }

    // Cut 3B: SPRINT CORRIENDO CON LÍNEAS DE VELOCIDAD Y POLVO
    if (t < t3c) {
      const localT = t - t3b;
      const durB = Math.max(0.5, t3c - t3b);
      const runP = localT / durB;
      const runnerX = interpolate(runP, [0, 1], [-220, 1020]);
      const runPhase = localT * Math.PI * 7.5;

      return (
        <AbsoluteFill style={{ backgroundColor: PALETA_SERIE.carbon }}>
          {/* Fondo dinámico de líneas de velocidad + piso */}
          <svg viewBox="0 0 1080 1920" width="1080" height="1920">
            <rect x="0" y="0" width="1080" height="1920" fill="#0F0E13" />
            <rect x="0" y="1350" width="1080" height="570" fill="#17171F" />
            <line x1="0" y1="1350" x2="1080" y2="1350" stroke={PALETA_SERIE.vinoBrillo} strokeWidth="6" />
            {/* Líneas de velocidad horizontales pasando rápido */}
            {[280, 440, 610, 770, 940, 1110, 1260].map((ly, idx) => {
              const lx = 1080 - (((frame * (46 + idx * 7)) + idx * 190) % 1500);
              return (
                <rect
                  key={idx}
                  x={lx}
                  y={ly}
                  width={260 + idx * 24}
                  height={idx % 2 === 0 ? 7 : 4}
                  rx="4"
                  fill={idx % 3 === 0 ? PALETA_SERIE.vinoBrillo : PALETA_SERIE.plata}
                  opacity={idx % 3 === 0 ? 0.65 : 0.35}
                />
              );
            })}
            {/* Nubes de polvo detrás de las pisadas */}
            {[0, 1, 2].map((d) => {
              const puffX = runnerX - 40 - d * 88;
              const puffR = 26 + ((frame * 3 + d * 17) % 30);
              return (
                <circle
                  key={d}
                  cx={puffX}
                  cy={1310 - d * 12}
                  r={puffR}
                  fill={PALETA_SERIE.plata}
                  opacity={0.32 - d * 0.08}
                />
              );
            })}
          </svg>

          {/* SocioRig corriendo a toda velocidad */}
          <div
            style={{
              position: "absolute",
              left: runnerX - 180,
              top: 760,
            }}
          >
            <SocioRig
              pose="corriendo"
              modoAnuncio={modoAnuncio}
              hablando={socioHablando}
              hatTiltDeg={-12}
              headTiltDeg={6}
              runPhase={runPhase}
              scale={1.36}
            />
          </div>
        </AbsoluteFill>
      );
    }

    // Cuts 3C y 3D: MÁQUINA FÍSICA -> PALANCA -> 4 LIBROS -> SELLO 4 IDIOMAS · 3% IA
    const localT = t - t3c;
    const durCD = Math.max(1.0, t3 - t3c);
    const faseMaquina = Math.min(1, localT / durCD);
    const palancaAbajo = interpolate(localT, [0.15, 0.75], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.back(1.3)),
    });
    const esCut3D = t >= t3d;
    const selloF = esCut3D ? Math.max(0, Math.round((t - t3d) * fps)) : 0;
    const selloFinal = esCut3D
      ? spring({ frame: selloF, fps, config: { damping: 12, stiffness: 260, mass: 0.7 } })
      : 0;

    const zoomMaquina = esCut3D
      ? interpolate(t - t3d, [0, 0.25], [1.02, 1.07], { extrapolateRight: "clamp" })
      : interpolate(localT, [0, t3d - t3c], [1.0, 1.04], { extrapolateRight: "clamp" });

    return (
      <AbsoluteFill style={{ transform: `scale(${zoomMaquina})`, transformOrigin: "52% 52%" }}>
        <EscenarioMaquinaSocio
          faseMaquina={faseMaquina}
          palancaAbajo={palancaAbajo}
          libros={props.libros_etiquetas}
          selloResultado={props.sello_resultado}
          mostrarSelloFinal={selloFinal}
        />

        {/* SocioRig operando la palanca izquierda de la máquina */}
        {!esCut3D && (
          <div style={{ position: "absolute", left: -24, top: 820 }}>
            <SocioRig
              pose="palanca"
              modoAnuncio={modoAnuncio}
              hablando={socioHablando}
              leverProgress={palancaAbajo}
              headTiltDeg={5}
              squint={0.35}
              scale={1.18}
            />
          </div>
        )}
      </AbsoluteFill>
    );
  };

  // --- ESCENA 4: REMATE LUCIFER EN TERRAZA + BRINDIS + GUIÑO ---
  const renderEscena4 = () => {
    const localT = t - t3;
    const dur4 = Math.max(1.0, tOutro - t3);
    const zoom = interpolate(localT, [0, dur4], [1.06, 1.15], { extrapolateRight: "clamp" });
    const winkNow = localT >= dur4 * 0.45 && localT <= dur4 * 0.88;

    return (
      <AbsoluteFill style={{ transform: `scale(${zoom})`, transformOrigin: "54% 54%" }}>
        <EscenarioTerraza ringing={false} handsetOff={false} modoAnuncio={modoAnuncio} />
        <div style={{ position: "absolute", left: 265, top: 865 }}>
          <SocioRig
            pose="brindis_guino"
            modoAnuncio={modoAnuncio}
            hablando={socioHablando}
            headTiltDeg={-5}
            hatTiltDeg={3}
            winkRight={winkNow}
            squint={winkNow ? 0.3 : 0.25}
            scale={1.62}
          />
        </div>
      </AbsoluteFill>
    );
  };

  // --- OUTRO 1.5s LIMPIO: og-logo.png GRANDE DIRECTO SOBRE #0B0B0D PURO (CERO RECUADRO GRIS) ---
  const renderOutro = () => {
    const localF = Math.max(0, Math.round((t - tOutro) * fps));
    const pop = spring({ frame: localF, fps, config: { damping: 14, stiffness: 180, mass: 0.7 } });

    return (
      <AbsoluteFill
        style={{
          backgroundColor: PALETA_SERIE.carbon,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 34,
        }}
      >
        <Img
          src={staticFile("og-logo.png")}
          style={{
            width: 880,
            height: "auto",
            objectFit: "contain",
            mixBlendMode: "lighten",
            transform: `scale(${interpolate(pop, [0, 1], [0.88, 1])})`,
            opacity: Math.min(1, pop * 1.5),
          }}
        />
        {props.handle && (
          <div
            style={{
              fontFamily: MONO,
              fontSize: 34,
              fontWeight: 700,
              letterSpacing: "0.18em",
              color: PALETA_SERIE.plata,
              opacity: Math.min(1, pop * 1.3),
            }}
          >
            {props.handle}
          </div>
        )}
      </AbsoluteFill>
    );
  };

  return (
    <AbsoluteFill style={{ backgroundColor: PALETA_SERIE.carbon, overflow: "hidden" }}>
      {t < t1
        ? renderEscena1()
        : t < t2
        ? renderEscena2()
        : t < t3
        ? renderEscena3()
        : t < tOutro
        ? renderEscena4()
        : renderOutro()}

      {/* Subtítulos limpios SOLO para diálogos (nunca en Frame 0 ni en el Outro) */}
      {subActivo && t < tOutro && t >= tDescolgar && (
        <SubtituloDialogo sub={subActivo} tActual={t} />
      )}
    </AbsoluteFill>
  );
};
