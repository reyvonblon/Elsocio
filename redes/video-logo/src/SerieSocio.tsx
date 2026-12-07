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
 * SERIE ANIMADA DE EL SOCIO (`SerieSocio.tsx`) — Motor de Reels v2.
 *
 * Estándar visual fijo:
 *   - Canvas 9:16 (1080×1920), 30 fps, 25–28 segundos (default 27s = 810 frames).
 *   - Paleta oficial inalterable:
 *       #0B0B0D carbón · #F4F2EC hueso editorial · #C5C9CE plata · #9E1B24 rojo vino.
 *   - Personaje calcado de `Socio.tsx` y `redes/avatar_personaje.html`:
 *       cabeza negra redonda, sombrero de copa de ala blanca, gafas redondas blancas de doble
 *       contorno, bigote plateado expresivo (habla con el bigote, sin boca), traje negro sastre
 *       con luz de canto y corbata rojo vino.
 *   - `modo_anuncio`:
 *       false -> cigarrillo con humo plateado + vaso corto de trago en la terraza nocturna.
 *       true  -> taza de café negro con vapor sutil (políticas de pauta Meta Ads).
 *   - Regla crítica de portada:
 *       FRAME 0 TIENE `opacity: 1` EN TODOS LOS ELEMENTOS DE PORTADA. PROHIBIDO FADE-IN DESDE NEGRO.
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
  top: 225,
  left: 74,
  right: 130,
  bottom: 375,
} as const;

export type SubtituloLinea = {
  texto: string;
  resaltar?: string;
  inicio_s: number;
  fin_s: number;
};

export type NodoPlataforma = {
  id: string;
  etiqueta: string;
  detalle: string;
  activo_en_s: number;
};

export type PropsSerieSocio = {
  episodio_id?: string;
  caso_id?: string;
  nicho?: string;
  escenario?: string;
  color_fondo?: "carbon" | "hueso";
  modo_anuncio?: boolean;
  duracionFrames?: number;

  // Acto 1 (0–3s): Portada obligatoria en Frame 0
  badge_alerta: string;
  titular_portada: string;
  palabra_resaltada: string;
  subtitulo_portada?: string;
  alerta_titulo: string;
  alerta_detalle: string;

  // Acto 2 (3–8s): Caos del cliente anonimizado
  caos_etiqueta: string;
  caos_metrica: string;
  caos_sello: string;
  caos_detalle: string;
  caos_chips: string[];

  // Acto 3 (8–21s): Consola dinámica de El Socio + resultado medible
  plataforma_titulo: string;
  nodos: NodoPlataforma[];
  resultado_eyebrow: string;
  resultado_grande: string;
  resultado_secundario: string;
  resultado_chips: string[];

  // Acto 4 (21–27s): Remate ácido + CTA corto + cierre limpio 1.5s con og-logo.png
  remate_texto: string;
  remate_resaltado?: string;
  cta_corto: string;
  handle?: string;

  // Subtítulos cinéticos sincronizados por tiempo real (segundos)
  subtitulos: SubtituloLinea[];
  // Fronteras de actos opcionales en segundos (ajustadas automáticamente por la voz real)
  cortes_actos_s?: [number, number, number, number];
};

export const EPISODIO_PILOTO_01_PROPS: PropsSerieSocio = {
  episodio_id: "piloto-01",
  caso_id: "libro-4-idiomas",
  nicho: "editorial-libros-kdp",
  escenario: "terraza-nocturna",
  color_fondo: "carbon",
  modo_anuncio: false,
  duracionFrames: 810,

  badge_alerta: "CASO #01 · 00:00",
  titular_portada: "Me llamaron a medianoche por un libro",
  palabra_resaltada: "medianoche",
  subtitulo_portada: "Cuatro idiomas. Una sola oportunidad.",
  alerta_titulo: "ALERTA ROJA",
  alerta_detalle: "Manuscrito rechazado · 94% IA",

  caos_etiqueta: "EL DESASTRE DEL CLIENTE",
  caos_metrica: "94% IA",
  caos_sello: "RECHAZADO",
  caos_detalle: "Traducción genérica, sin alma y bloqueada antes de salir.",
  caos_chips: ["INGLÉS?", "FRANCÉS?", "PORTUGUÉS?", "ALEMÁN?"],

  plataforma_titulo: "EL SOCIO · MOTOR EDITORIAL",
  nodos: [
    { id: "01", etiqueta: "ORIGINAL ES", detalle: "Estructura y tono preservados", activo_en_s: 8.6 },
    { id: "02", etiqueta: "4 IDIOMAS", detalle: "EN · FR · PT · DE en paralelo", activo_en_s: 10.6 },
    { id: "03", etiqueta: "HUMANIZACIÓN", detalle: "Cadencia editorial sin huella de IA", activo_en_s: 12.6 },
    { id: "04", etiqueta: "AUDITORÍA", detalle: "Validación ZeroGPT y GPTZero", activo_en_s: 14.5 },
  ],
  resultado_eyebrow: "ENTREGA VERIFICADA",
  resultado_grande: "4 IDIOMAS",
  resultado_secundario: "MÁX. 3% IA",
  resultado_chips: ["EN ✓", "FR ✓", "PT ✓", "DE ✓"],

  remate_texto: "Seguir improvisando sale más caro que llamar a quien sí sabe.",
  remate_resaltado: "quien sí sabe",
  cta_corto: "Escríbenos tu caso por DM",
  handle: "@elsociotuia",

  cortes_actos_s: [3.0, 8.0, 21.0, 25.5],
  subtitulos: [
    { texto: "Me llamaron a medianoche por un libro en 4 idiomas.", resaltar: "medianoche", inicio_s: 0.15, fin_s: 3.0 },
    { texto: "Ya les habían entregado un desastre marcado 94% IA.", resaltar: "94% IA", inicio_s: 3.1, fin_s: 6.2 },
    { texto: "Texto robótico, meses perdidos y lanzamiento frenado.", resaltar: "robótico", inicio_s: 6.3, fin_s: 8.0 },
    { texto: "En El Socio encendimos el motor editorial completo.", resaltar: "El Socio", inicio_s: 8.2, fin_s: 11.4 },
    { texto: "Inglés, francés, portugués y alemán con pulso humano real.", resaltar: "pulso humano", inicio_s: 11.5, fin_s: 15.2 },
    { texto: "Auditado capítulo por capítulo hasta quedar bajo 3% IA.", resaltar: "3% IA", inicio_s: 15.3, fin_s: 20.8 },
    { texto: "Seguir improvisando sale más caro que llamar a quien sí sabe.", resaltar: "quien sí sabe", inicio_s: 21.1, fin_s: 24.4 },
    { texto: "Escríbenos tu caso por DM.", resaltar: "DM", inicio_s: 24.45, fin_s: 25.5 },
  ],
};

export const duracionSerieSocio = (props: Partial<PropsSerieSocio>): number => {
  if (props.duracionFrames && props.duracionFrames >= 600 && props.duracionFrames <= 960) {
    return Math.round(props.duracionFrames);
  }
  return 810; // 27.0 s @ 30 fps
};

// ------------------------------------------------------------------ Personaje El Socio
// Estilo exacto del panel y de `Socio.tsx` + `redes/avatar_personaje.html`:
// cabeza negra redonda, sombrero de copa de ala blanca, gafas blancas de doble contorno,
// bigote plateado expresivo, traje negro con luz de canto, corbata rojo vino (#9E1B24).

type PoseSerie = "terraza" | "alerta" | "opera" | "remate";

const PersonajeElSocio: React.FC<{
  alto?: number;
  pose?: PoseSerie;
  modoAnuncio?: boolean;
  hablando?: boolean;
  mira?: 1 | -1;
}> = ({ alto = 760, pose = "terraza", modoAnuncio = false, hablando = true, mira = 1 }) => {
  const frame = useCurrentFrame();

  const bigote = hablando ? (Math.sin(frame * 0.78) > 0.05 ? 1 : 0) : 0;
  const respira = Math.sin(frame * 0.14) * 2.2;
  const ladea = pose === "remate" ? 3.5 + Math.sin(frame * 0.1) * 1.4 : Math.sin(frame * 0.11) * 1.8;
  const asiente = hablando ? Math.sin(frame * 0.34) * 2.1 : 0;
  const corbata = Math.sin(frame * 0.18) * 1.8;

  // Posición de brazos según pose y prop (trago/cigarrillo vs taza de café)
  const brazoIzqRot = pose === "opera" ? 38 + Math.sin(frame * 0.25) * 6 : pose === "remate" ? 28 : 22;
  const brazoDerRot =
    pose === "opera"
      ? -62 + Math.sin(frame * 0.32) * 8
      : pose === "alerta"
        ? -48 + Math.sin(frame * 0.28) * 3
        : pose === "remate"
          ? -38 + Math.sin(frame * 0.15) * 3
          : -30 + Math.sin(frame * 0.12) * 2.5;

  // Bigote plateado en forma rellena (curvatura oficial del logo)
  const alaBigote = (lado: 1 | -1) => {
    const b = bigote;
    const x = (v: number) => 120 + lado * v;
    return `M 120 ${122 + b * 5.5}
      C ${x(11)} ${132 + b * 3.8} ${x(25)} ${135 + b * 1.8} ${x(35)} ${130 - b * 2.5}
      C ${x(42)} ${126 - b * 3.5} ${x(42)} ${117 - b * 2.5} ${x(34)} ${115 - b * 2.5}
      C ${x(29)} ${114 - b * 2.5} ${x(27)} ${119 - b * 2.5} ${x(30)} ${121 - b * 2.5}
      C ${x(23)} ${123 - b * 1.5} ${x(13)} ${118 + b} 120 ${111 + b * 5.5} Z`;
  };

  // Humo plateado sutil para cigarrillo o vapor para taza de café
  const humoPhase = (frame % 75) / 75;
  const humoY1 = -12 - humoPhase * 34;
  const humoX1 = Math.sin(frame * 0.12) * 5;
  const humoOp1 = interpolate(humoPhase, [0, 0.25, 0.85, 1], [0.0, 0.42, 0.22, 0.0]);
  const humoPhase2 = ((frame + 36) % 75) / 75;
  const humoY2 = -10 - humoPhase2 * 38;
  const humoX2 = Math.cos(frame * 0.1) * 6;
  const humoOp2 = interpolate(humoPhase2, [0, 0.25, 0.85, 1], [0.0, 0.34, 0.15, 0.0]);

  const ancho = (alto * 240) / 420;
  return (
    <svg
      width={ancho}
      height={alto}
      viewBox="0 0 240 420"
      style={{ overflow: "visible", transform: `scaleX(${mira})` }}
    >
      <defs>
        <radialGradient id="ssCabeza" cx="35%" cy="26%" r="78%">
          <stop offset="0%" stopColor="#3f3f4c" />
          <stop offset="52%" stopColor="#1c1c24" />
          <stop offset="100%" stopColor="#08080b" />
        </radialGradient>
        <linearGradient id="ssSeda" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#17171f" />
          <stop offset="22%" stopColor="#393946" />
          <stop offset="52%" stopColor="#14141b" />
          <stop offset="100%" stopColor="#08080c" />
        </linearGradient>
        <radialGradient id="ssCristal" cx="34%" cy="28%" r="80%">
          <stop offset="0%" stopColor="#4f5261" />
          <stop offset="60%" stopColor="#20212a" />
          <stop offset="100%" stopColor="#0c0c10" />
        </radialGradient>
        <linearGradient id="ssMarco" x1="0" y1="0" x2="0.4" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="55%" stopColor={PALETA_SERIE.hueso} />
          <stop offset="100%" stopColor={PALETA_SERIE.plata} />
        </linearGradient>
        <linearGradient id="ssBigote" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" />
          <stop offset="48%" stopColor={PALETA_SERIE.plata} />
          <stop offset="100%" stopColor="#8F949C" />
        </linearGradient>
        <linearGradient id="ssSaco" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#292935" />
          <stop offset="55%" stopColor="#15151c" />
          <stop offset="100%" stopColor="#0B0B0D" />
        </linearGradient>
        <linearGradient id="ssSolapa" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#323240" />
          <stop offset="100%" stopColor="#101016" />
        </linearGradient>
        <linearGradient id="ssCorbata" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor={PALETA_SERIE.vinoBrillo} />
          <stop offset="50%" stopColor={PALETA_SERIE.vino} />
          <stop offset="100%" stopColor={PALETA_SERIE.vinoOscuro} />
        </linearGradient>
        <linearGradient id="ssTrago" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#D67C32" stopOpacity="0.88" />
          <stop offset="100%" stopColor="#7C2D12" stopOpacity="0.95" />
        </linearGradient>
      </defs>

      {/* Halo sutil de recorte para separar el traje negro del fondo carbón */}
      <ellipse cx={120} cy={175} rx={98} ry={138} fill="#FFFFFF" opacity={0.04} />

      {/* ---------------- BRAZO IZQUIERDO (sostiene trago o nada si opera) ---------------- */}
      <g transform={`rotate(${brazoIzqRot} 78 176)`}>
        <rect x={64} y={168} width={22} height={126} rx={10} fill="url(#ssSaco)" />
        <rect x={64.5} y={172} width={2.6} height={116} rx={1.3} fill={PALETA_SERIE.plata} opacity={0.28} />
        <rect x={64} y={280} width={22} height={9} rx={3} fill={PALETA_SERIE.hueso} />
        <circle cx={75} cy={296} r={9} fill="#E5C09D" />

        {/* Vaso corto de trago (modo_anuncio === false, en terraza o remate) */}
        {!modoAnuncio && (pose === "terraza" || pose === "remate" || pose === "alerta") && (
          <g transform={`translate(56 276) rotate(${-brazoIzqRot})`}>
            <rect
              x={0}
              y={0}
              width={24}
              height={28}
              rx={3}
              fill="rgba(244,242,236,0.14)"
              stroke={PALETA_SERIE.plata}
              strokeWidth={1.6}
            />
            <rect x={2} y={11} width={20} height={15} rx={2} fill="url(#ssTrago)" />
            {/* Cubo de hielo */}
            <rect
              x={6}
              y={13}
              width={8}
              height={8}
              rx={1.5}
              fill={PALETA_SERIE.hueso}
              opacity={0.45}
              transform="rotate(-12 10 17)"
            />
            <line x1={5} y1={3} x2={5} y2={24} stroke="#FFFFFF" strokeWidth={1.3} opacity={0.35} />
          </g>
        )}
      </g>

      {/* ---------------- BRAZO DERECHO (cigarrillo irreverente o taza de café en modo_anuncio) ---------------- */}
      <g transform={`rotate(${brazoDerRot} 162 176)`}>
        <rect x={154} y={168} width={22} height={126} rx={10} fill="url(#ssSaco)" />
        <rect x={154.5} y={172} width={2.4} height={116} rx={1.2} fill={PALETA_SERIE.plata} opacity={0.2} />
        <rect x={154} y={280} width={22} height={9} rx={3} fill={PALETA_SERIE.hueso} />
        <circle cx={165} cy={296} r={9} fill="#E5C09D" />

        {pose !== "opera" && !modoAnuncio && (
          <g transform={`translate(172 292) rotate(${-brazoDerRot - 14})`}>
            {/* Cigarrillo elegante con filtro y brasa rojo vino */}
            <rect x={0} y={-2.5} width={10} height={5} rx={1.5} fill="#B8875B" />
            <rect x={10} y={-2.5} width={24} height={5} rx={1.2} fill={PALETA_SERIE.hueso} />
            <rect x={33} y={-2.5} width={4.5} height={5} rx={1} fill={PALETA_SERIE.vinoBrillo} />
            <circle cx={36.5} cy={0} r={5} fill={PALETA_SERIE.vinoBrillo} opacity={0.35} />
            {/* Volutas suaves de humo plateado */}
            <path
              d={`M ${35 + humoX1} ${humoY1 + 12} Q ${40 + humoX1} ${humoY1 + 2} ${33 + humoX1} ${humoY1 - 8}`}
              stroke={PALETA_SERIE.plata}
              strokeWidth={2.4}
              fill="none"
              strokeLinecap="round"
              opacity={humoOp1}
            />
            <path
              d={`M ${36 + humoX2} ${humoY2 + 12} Q ${29 + humoX2} ${humoY2} ${38 + humoX2} ${humoY2 - 10}`}
              stroke={PALETA_SERIE.hueso}
              strokeWidth={1.8}
              fill="none"
              strokeLinecap="round"
              opacity={humoOp2}
            />
          </g>
        )}

        {pose !== "opera" && modoAnuncio && (
          <g transform={`translate(158 278) rotate(${-brazoDerRot})`}>
            {/* Taza de café editorial (modo_anuncio === true) */}
            <rect
              x={0}
              y={4}
              width={26}
              height={22}
              rx={4}
              fill={PALETA_SERIE.hueso}
              stroke={PALETA_SERIE.plata}
              strokeWidth={1.2}
            />
            <path
              d="M 26 9 C 34 9, 34 21, 26 21"
              fill="none"
              stroke={PALETA_SERIE.hueso}
              strokeWidth={3.2}
              strokeLinecap="round"
            />
            <rect x={4} y={11} width={18} height={4} rx={1} fill={PALETA_SERIE.vino} />
            {/* Vapor sutil */}
            <path
              d={`M ${9 + humoX1 * 0.5} ${humoY1 + 14} Q ${13 + humoX1 * 0.5} ${humoY1 + 6} ${9 + humoX1 * 0.5} ${humoY1 - 2}`}
              stroke={PALETA_SERIE.plata}
              strokeWidth={2}
              fill="none"
              strokeLinecap="round"
              opacity={humoOp1}
            />
            <path
              d={`M ${17 + humoX2 * 0.5} ${humoY2 + 14} Q ${13 + humoX2 * 0.5} ${humoY2 + 5} ${18 + humoX2 * 0.5} ${humoY2 - 3}`}
              stroke={PALETA_SERIE.hueso}
              strokeWidth={1.6}
              fill="none"
              strokeLinecap="round"
              opacity={humoOp2}
            />
          </g>
        )}
      </g>

      {/* ---------------- TORSO: TRAJE NEGRO SASTRE + CORBATA ROJO VINO ---------------- */}
      <g transform={`translate(0 ${respira * 0.4})`}>
        {/* Camisa hueso */}
        <rect x={95} y={162} width={50} height={128} fill={PALETA_SERIE.hueso} />
        {/* Saco izquierdo y derecho */}
        <path
          d="M 80 164 Q 66 172 66 214 L 66 362 Q 66 372 78 372 L 106 372 L 106 232 Z"
          fill="url(#ssSaco)"
        />
        <path
          d="M 160 164 Q 174 172 174 214 L 174 362 Q 174 372 162 372 L 134 372 L 134 232 Z"
          fill="url(#ssSaco)"
        />
        {/* Solapas */}
        <path d="M 80 164 L 120 162 L 106 232 L 80 222 Z" fill="url(#ssSolapa)" />
        <path d="M 160 164 L 120 162 L 134 232 L 160 222 Z" fill="url(#ssSolapa)" />
        {/* Luz de canto en hombros y mangas */}
        <path
          d="M 80 164 Q 66 172 66 214 L 66 355"
          stroke={PALETA_SERIE.plata}
          strokeWidth={2.5}
          fill="none"
          opacity={0.38}
          strokeLinecap="round"
        />
        <path
          d="M 160 164 Q 174 172 174 214 L 174 355"
          stroke={PALETA_SERIE.plata}
          strokeWidth={1.8}
          fill="none"
          opacity={0.22}
          strokeLinecap="round"
        />
        {/* Pañuelo en bolsillo */}
        <path d="M 140 212 L 157 209 L 156 217 L 141 219 Z" fill={PALETA_SERIE.hueso} opacity={0.92} />
        <path d="M 143 212 L 148 205 L 153 212 Z" fill={PALETA_SERIE.vino} />
        {/* Botones */}
        <circle cx={106} cy={258} r={3.6} fill="#3d3d4a" stroke="#08080b" strokeWidth={1} />
        <circle cx={106} cy={286} r={3.6} fill="#3d3d4a" stroke="#08080b" strokeWidth={1} />
        {/* Corbata rojo vino */}
        <g transform={`rotate(${corbata} 120 172)`}>
          <path d="M 113 162 L 127 162 L 130 180 L 120 189 L 110 180 Z" fill="url(#ssCorbata)" />
          <path d="M 112 184 L 128 184 L 133 276 L 120 292 L 107 276 Z" fill="url(#ssCorbata)" />
          <path d="M 115 188 L 120 188 L 120 285 L 116 278 Z" fill="#FFFFFF" opacity={0.16} />
        </g>
      </g>

      {/* ---------------- CABEZA: LOGO EXACTO (SOMBRERO + GAFAS BLANCAS + BIGOTE PLATEADO) ---------------- */}
      <g transform={`translate(${ladea} ${-respira + asiente}) rotate(${ladea * 0.45} 120 96)`}>
        {/* Cabeza negra redonda */}
        <circle cx={120} cy={96} r={66} fill="url(#ssCabeza)" />
        <circle cx={120} cy={96} r={66} fill="none" stroke={PALETA_SERIE.plata} strokeWidth={1.3} opacity={0.22} />
        <ellipse
          cx={95}
          cy={66}
          rx={28}
          ry={18}
          fill="#FFFFFF"
          opacity={0.08}
          transform="rotate(-28 95 66)"
        />

        {/* Sombrero de copa de seda negra + cinta + ala blanca ancha */}
        <rect x={92} y={-18} width={56} height={50} rx={3} fill="url(#ssSeda)" />
        <rect
          x={92}
          y={-18}
          width={56}
          height={50}
          rx={3}
          fill="none"
          stroke={PALETA_SERIE.plata}
          strokeWidth={1.2}
          opacity={0.4}
        />
        <rect x={98} y={-12} width={4.2} height={30} rx={2} fill="#FFFFFF" opacity={0.34} />
        <rect x={92} y={26} width={56} height={6.5} fill={PALETA_SERIE.hueso} />
        {/* Sombra del ala sobre la frente */}
        <path d="M 64 40 Q 120 64 176 40 L 176 50 Q 120 75 64 50 Z" fill="#000000" opacity={0.34} />
        {/* Ala blanca ancha */}
        <ellipse cx={120} cy={34} rx={82} ry={11.5} fill="#FFFFFF" />
        <ellipse cx={120} cy={36} rx={82} ry={10} fill={PALETA_SERIE.hueso} opacity={0.82} />

        {/* Gafas blancas redondas de doble contorno */}
        {[92, 148].map((cx) => (
          <g key={cx}>
            <circle cx={cx} cy={88} r={20} fill="url(#ssCristal)" />
            <circle cx={cx} cy={88} r={22} fill="none" stroke="url(#ssMarco)" strokeWidth={7} />
            <circle cx={cx} cy={88} r={25.8} fill="none" stroke="#07070a" strokeWidth={2.2} />
            <circle cx={cx} cy={88} r={18.4} fill="none" stroke="#07070a" strokeWidth={1.8} />
          </g>
        ))}
        {/* Puente y patillas */}
        <g fill="none" strokeLinecap="round">
          <path d="M 114 84 Q 120 77 126 84" stroke="#07070a" strokeWidth={9} />
          <path d="M 114 84 Q 120 77 126 84" stroke="url(#ssMarco)" strokeWidth={5.5} />
          <line x1={68} y1={84} x2={55} y2={80} stroke="#07070a" strokeWidth={9} />
          <line x1={68} y1={84} x2={55} y2={80} stroke="url(#ssMarco)" strokeWidth={5.5} />
          <line x1={172} y1={84} x2={185} y2={80} stroke="#07070a" strokeWidth={9} />
          <line x1={172} y1={84} x2={185} y2={80} stroke="url(#ssMarco)" strokeWidth={5.5} />
        </g>
        {/* Reflejos en los cristales */}
        <path
          d="M 80 80 Q 88 72 98 76"
          stroke="#FFFFFF"
          strokeWidth={3.4}
          fill="none"
          opacity={0.55}
          strokeLinecap="round"
        />
        <path
          d="M 136 80 Q 144 72 154 76"
          stroke="#FFFFFF"
          strokeWidth={3.4}
          fill="none"
          opacity={0.38}
          strokeLinecap="round"
        />

        {/* Bigote plateado expresivo (habla sin boca) */}
        <g stroke="#07070a" strokeWidth={3} strokeLinejoin="round">
          <path d={alaBigote(-1)} fill="url(#ssBigote)" />
          <path d={alaBigote(1)} fill="url(#ssBigote)" />
        </g>
      </g>
    </svg>
  );
};

// ------------------------------------------------------------------ Fondo: Terraza / Oficina Nocturna

const EscenarioTerraza: React.FC<{ alertaRoja?: boolean; claro?: boolean }> = ({
  alertaRoja = false,
  claro = false,
}) => {
  const frame = useCurrentFrame();
  const pulsoRojo = alertaRoja ? 0.22 + Math.sin(frame * 0.28) * 0.1 : 0.08;

  if (claro) {
    return (
      <AbsoluteFill style={{ backgroundColor: PALETA_SERIE.hueso }}>
        <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: "absolute", inset: 0 }}>
          {/* Grid arquitectónico sutil */}
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <line
              key={i}
              x1={74 + i * 186}
              y1={0}
              x2={74 + i * 186}
              y2={1920}
              stroke={PALETA_SERIE.carbon}
              strokeWidth={1}
              opacity={0.05}
            />
          ))}
          <rect x={0} y={1280} width={1080} height={640} fill={PALETA_SERIE.carbon} opacity={0.06} />
          <line x1={0} y1={1280} x2={1080} y2={1280} stroke={PALETA_SERIE.carbon} strokeWidth={3} opacity={0.18} />
        </svg>
      </AbsoluteFill>
    );
  }

  // Horizonte urbano nocturno estilizado + baranda de terraza de piso alto
  const torres = [
    { x: 40, w: 92, h: 420 },
    { x: 155, w: 120, h: 520 },
    { x: 295, w: 86, h: 380 },
    { x: 410, w: 140, h: 590 },
    { x: 585, w: 110, h: 470 },
    { x: 720, w: 150, h: 560 },
    { x: 895, w: 135, h: 440 },
  ];

  return (
    <AbsoluteFill
      style={{
        background: `radial-gradient(circle at 75% 24%, rgba(158, 27, 36, ${pulsoRojo}) 0%, rgba(11, 11, 13, 0.96) 56%, ${PALETA_SERIE.carbon} 100%)`,
      }}
    >
      <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: "absolute", inset: 0 }}>
        {/* Halo lunar / ciudad detrás */}
        <circle cx={820} cy={430} r={280} fill={PALETA_SERIE.vino} opacity={pulsoRojo * 0.45} />
        <circle cx={210} cy={1040} r={220} fill={PALETA_SERIE.plata} opacity={0.035} />

        {/* Siluetas de rascacielos + ventanas discretas */}
        {torres.map((t, idx) => {
          const topY = 1400 - t.h;
          return (
            <g key={idx}>
              <rect
                x={t.x}
                y={topY}
                width={t.w}
                height={t.h + 140}
                fill="#111116"
                stroke="#1E1E26"
                strokeWidth={1.5}
              />
              {Array.from({ length: 7 }).map((_, row) =>
                Array.from({ length: 3 }).map((__, col) => {
                  const encendida = (idx * 7 + row * 3 + col) % 4 === 0;
                  if (!encendida) return null;
                  return (
                    <rect
                      key={`${row}-${col}`}
                      x={t.x + 16 + col * ((t.w - 36) / 3)}
                      y={topY + 26 + row * 48}
                      width={12}
                      height={18}
                      rx={1.5}
                      fill={row % 3 === 0 ? PALETA_SERIE.hueso : PALETA_SERIE.plata}
                      opacity={0.14 + ((idx + row) % 3) * 0.05}
                    />
                  );
                })
              )}
            </g>
          );
        })}

        {/* Baranda de vidrio y acero de la terraza */}
        <rect x={0} y={1360} width={1080} height={560} fill="#09090B" opacity={0.86} />
        <line x1={0} y1={1360} x2={1080} y2={1360} stroke={PALETA_SERIE.plata} strokeWidth={4} opacity={0.35} />
        <line x1={0} y1={1366} x2={1080} y2={1366} stroke={PALETA_SERIE.vino} strokeWidth={2} opacity={0.45} />
        {[120, 380, 640, 900].map((px) => (
          <rect key={px} x={px} y={1360} width={8} height={240} fill="#1B1B22" />
        ))}
      </svg>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ Subtítulos Cinéticos (Zona Segura IG)

const SubtituloCinetico: React.FC<{
  subtitulos: SubtituloLinea[];
  seg: number;
  sobreClaro?: boolean;
}> = ({ subtitulos, seg, sobreClaro = false }) => {
  const { fps } = useVideoConfig();
  const actual = subtitulos.find((s) => seg >= s.inicio_s && seg < s.fin_s);
  if (!actual) return null;

  const localFrame = Math.max(0, Math.round((seg - actual.inicio_s) * fps));
  const entrada = spring({
    frame: localFrame,
    fps,
    config: { damping: 18, stiffness: 220, mass: 0.7 },
  });
  const ty = interpolate(entrada, [0, 1], [14, 0]);
  const escala = interpolate(entrada, [0, 1], [0.96, 1]);

  const resaltar = (actual.resaltar ?? "").trim();
  const partes =
    resaltar && actual.texto.toLowerCase().includes(resaltar.toLowerCase())
      ? (() => {
          const idx = actual.texto.toLowerCase().indexOf(resaltar.toLowerCase());
          return [
            actual.texto.slice(0, idx),
            actual.texto.slice(idx, idx + resaltar.length),
            actual.texto.slice(idx + resaltar.length),
          ];
        })()
      : [actual.texto, "", ""];

  return (
    <div
      style={{
        position: "absolute",
        left: SAFE.left,
        right: SAFE.right,
        bottom: SAFE.bottom + 24,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          backgroundColor: sobreClaro ? "rgba(11, 11, 13, 0.92)" : "rgba(11, 11, 13, 0.84)",
          border: `1.5px solid rgba(197, 201, 206, 0.24)`,
          borderLeft: `6px solid ${PALETA_SERIE.vino}`,
          borderRadius: 16,
          padding: "20px 28px",
          transform: `translateY(${ty}px) scale(${escala})`,
          boxShadow: "0 16px 42px rgba(0,0,0,0.55)",
          maxWidth: 876,
        }}
      >
        <div
          style={{
            fontFamily: SANS,
            fontSize: 40,
            fontWeight: 700,
            lineHeight: 1.24,
            letterSpacing: "-0.015em",
            color: PALETA_SERIE.hueso,
            textAlign: "left",
          }}
        >
          <span>{partes[0]}</span>
          {partes[1] && (
            <span
              style={{
                color: "#FFFFFF",
                backgroundColor: PALETA_SERIE.vino,
                padding: "2px 10px",
                borderRadius: 8,
                marginLeft: 2,
                marginRight: 2,
                display: "inline-block",
              }}
            >
              {partes[1]}
            </span>
          )}
          <span>{partes[2]}</span>
        </div>
      </div>
    </div>
  );
};

// ------------------------------------------------------------------ ACTO 1 (0–3s): PORTADA FRAME 0 (OPACITY: 1)

const Acto1Portada: React.FC<{ props: PropsSerieSocio; frameLocal: number }> = ({ props, frameLocal }) => {
  const { fps } = useVideoConfig();
  const claro = props.color_fondo === "hueso";
  const textoPrincipal = claro ? PALETA_SERIE.carbon : PALETA_SERIE.hueso;
  const textoSecundario = claro ? "#3A3A44" : PALETA_SERIE.plata;

  // Resaltar exactamente 1 palabra en rojo vino (#9E1B24)
  const palabras = props.titular_portada.trim().split(/\s+/);
  const objetivo = props.palabra_resaltada.trim().toLowerCase();

  // Pulso sutil de la alerta roja (en frame 0 ya está 100% visible a opacity: 1)
  const alertaPulso = 1 + Math.sin(frameLocal * 0.35) * 0.025;
  const pushIn = interpolate(frameLocal, [0, 3 * fps], [1, 1.04], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ opacity: 1 }}>
      <EscenarioTerraza alertaRoja claro={claro} />

      {/* Contenedor principal — Frame 0 garantizado a opacity: 1, cero fade-in */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          transform: `scale(${pushIn})`,
          transformOrigin: "50% 42%",
        }}
      >
        {/* Eyebrow + Badge Alerta Roja (dentro de zona segura top >= 225px) */}
        <div
          style={{
            position: "absolute",
            top: SAFE.top,
            left: SAFE.left,
            right: SAFE.right,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 12,
              backgroundColor: PALETA_SERIE.vino,
              color: PALETA_SERIE.hueso,
              padding: "10px 22px",
              borderRadius: 999,
              fontFamily: MONO,
              fontSize: 25,
              fontWeight: 700,
              letterSpacing: "0.08em",
            }}
          >
            <span
              style={{
                width: 12,
                height: 12,
                borderRadius: "50%",
                backgroundColor: PALETA_SERIE.hueso,
                display: "inline-block",
              }}
            />
            {props.badge_alerta}
          </div>
          <div
            style={{
              fontFamily: MONO,
              fontSize: 24,
              fontWeight: 700,
              letterSpacing: "0.14em",
              color: textoSecundario,
            }}
          >
            EL SOCIO
          </div>
        </div>

        {/* Titular Serif gigante de alto contraste (4-6 palabras, 1 palabra en #9E1B24) */}
        <div
          style={{
            position: "absolute",
            top: SAFE.top + 86,
            left: SAFE.left,
            right: SAFE.right,
          }}
        >
          <div
            style={{
              fontFamily: SERIF,
              fontSize: 92,
              fontWeight: 700,
              lineHeight: 1.04,
              letterSpacing: "-0.025em",
              color: textoPrincipal,
              textShadow: claro ? "none" : "0 10px 34px rgba(0,0,0,0.72)",
            }}
          >
            {palabras.map((w, idx) => {
              const limpia = w.toLowerCase().replace(/[^a-záéíóúñü0-9]/gi, "");
              const esResaltada = objetivo.length > 0 && limpia === objetivo;
              return (
                <React.Fragment key={idx}>
                  <span style={{ color: esResaltada ? PALETA_SERIE.vino : textoPrincipal }}>{w}</span>
                  {idx < palabras.length - 1 ? " " : ""}
                </React.Fragment>
              );
            })}
          </div>
          {props.subtitulo_portada && (
            <div
              style={{
                marginTop: 22,
                fontFamily: SANS,
                fontSize: 34,
                fontWeight: 500,
                color: textoSecundario,
                letterSpacing: "-0.01em",
              }}
            >
              {props.subtitulo_portada}
            </div>
          )}
        </div>

        {/* Tarjeta de Alerta Roja en la terraza (una línea limpia sin corte de '94% IA') */}
        <div
          style={{
            position: "absolute",
            top: 830,
            left: SAFE.left,
            width: 510,
            backgroundColor: "rgba(20, 20, 24, 0.94)",
            border: `2px solid ${PALETA_SERIE.vino}`,
            borderRadius: 20,
            padding: "22px 26px",
            transform: `scale(${alertaPulso})`,
            boxShadow: "0 18px 46px rgba(158, 27, 36, 0.35)",
          }}
        >
          <div
            style={{
              fontFamily: MONO,
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: "0.12em",
              color: PALETA_SERIE.vinoBrillo,
              marginBottom: 8,
            }}
          >
            ● {props.alerta_titulo}
          </div>
          <div
            style={{
              fontFamily: SANS,
              fontSize: 28,
              fontWeight: 700,
              color: PALETA_SERIE.hueso,
              lineHeight: 1.24,
              whiteSpace: "nowrap",
            }}
          >
            {props.alerta_detalle}
          </div>
        </div>

        {/* El Socio en primer plano derecho de la terraza (visible desde Frame 0) */}
        <div
          style={{
            position: "absolute",
            right: 68,
            bottom: 430,
          }}
        >
          <PersonajeElSocio
            alto={710}
            pose={frameLocal > 45 ? "alerta" : "terraza"}
            modoAnuncio={Boolean(props.modo_anuncio)}
            hablando
          />
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ ACTO 2 (3–8s): CAOS DEL CLIENTE

const Acto2Caos: React.FC<{ props: PropsSerieSocio; frameLocal: number }> = ({ props, frameLocal }) => {
  const { fps } = useVideoConfig();

  // Whip-pan de entrada (primeros 10 frames) + micro camera shake amortiguado
  const whipX = interpolate(frameLocal, [0, 9], [960, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
  const shakeDecay = Math.exp(-frameLocal * 0.14);
  const shakeX = Math.sin(frameLocal * 2.1) * 14 * shakeDecay;
  const shakeY = Math.cos(frameLocal * 2.7) * 10 * shakeDecay;

  const gaugeSpring = spring({
    frame: Math.max(0, frameLocal - 6),
    fps,
    config: { damping: 14, stiffness: 160 },
  });
  const selloSpring = spring({
    frame: Math.max(0, frameLocal - 16),
    fps,
    config: { damping: 11, stiffness: 210 },
  });
  const selloScale = interpolate(selloSpring, [0, 1], [1.9, 1]);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: PALETA_SERIE.carbon,
        transform: `translate(${whipX + shakeX}px, ${shakeY}px)`,
      }}
    >
      {/* Fondo tenso con viñeta carmesí */}
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 50% 44%, rgba(158, 27, 36, 0.28) 0%, rgba(11, 11, 13, 0.98) 65%)`,
        }}
      />

      {/* Hojas / manuscritos desordenados flotando atrás (silueta limpia anonimizada) */}
      <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: "absolute", inset: 0 }}>
        {[
          { x: 110, y: 310, r: -14 },
          { x: 760, y: 270, r: 16 },
          { x: 150, y: 1090, r: 11 },
          { x: 720, y: 1060, r: -18 },
        ].map((h, i) => {
          const dy = Math.sin(frameLocal * 0.12 + i * 1.4) * 12;
          return (
            <g key={i} transform={`translate(${h.x} ${h.y + dy}) rotate(${h.r})`} opacity={0.22}>
              <rect
                x={0}
                y={0}
                width={150}
                height={196}
                rx={10}
                fill={PALETA_SERIE.carbonPanel}
                stroke={PALETA_SERIE.plata}
                strokeWidth={2}
              />
              <rect x={20} y={32} width={96} height={10} rx={3} fill={PALETA_SERIE.plata} opacity={0.5} />
              <rect x={20} y={56} width={110} height={8} rx={3} fill={PALETA_SERIE.plata} opacity={0.35} />
              <rect x={20} y={76} width={82} height={8} rx={3} fill={PALETA_SERIE.vino} opacity={0.75} />
              <rect x={20} y={102} width={104} height={8} rx={3} fill={PALETA_SERIE.plata} opacity={0.3} />
            </g>
          );
        })}

        {/* Silueta limpia de cliente estresado frente a laptop (100% anónima) */}
        <g transform="translate(360 1130)" opacity={0.34}>
          <ellipse cx={170} cy={148} rx={170} ry={22} fill="#000000" />
          <rect x={40} y={118} width={260} height={14} rx={4} fill={PALETA_SERIE.plata} opacity={0.4} />
          {/* Laptop */}
          <polygon points="105,118 225,118 242,46 122,46" fill="#1E1E26" stroke={PALETA_SERIE.vino} strokeWidth={3} />
          {/* Silueta de persona con manos a la cabeza */}
          <circle cx={68} cy={46} r={24} fill={PALETA_SERIE.plata} opacity={0.6} />
          <path d="M 32 118 Q 36 74 68 74 Q 100 74 104 118 Z" fill={PALETA_SERIE.plata} opacity={0.5} />
        </g>
      </svg>

      {/* Tarjeta central de CAOS: 94% IA · RECHAZADO */}
      <div
        style={{
          position: "absolute",
          top: SAFE.top + 40,
          left: SAFE.left,
          right: SAFE.right,
        }}
      >
        <div
          style={{
            fontFamily: MONO,
            fontSize: 24,
            fontWeight: 700,
            letterSpacing: "0.14em",
            color: PALETA_SERIE.vinoBrillo,
            marginBottom: 22,
          }}
        >
          ▲ {props.caos_etiqueta}
        </div>

        <div
          style={{
            backgroundColor: PALETA_SERIE.carbonPanel,
            border: `2.5px solid ${PALETA_SERIE.vino}`,
            borderRadius: 28,
            padding: "46px 40px",
            boxShadow: "0 28px 70px rgba(158, 27, 36, 0.32)",
            transform: `scale(${interpolate(gaugeSpring, [0, 1], [0.92, 1])})`,
          }}
        >
          {/* Medidor rojo al 94% */}
          <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
            <div
              style={{
                fontFamily: SERIF,
                fontSize: 136,
                fontWeight: 700,
                lineHeight: 0.95,
                letterSpacing: "-0.03em",
                color: PALETA_SERIE.hueso,
              }}
            >
              {props.caos_metrica}
            </div>
            <div
              style={{
                fontFamily: MONO,
                fontSize: 28,
                fontWeight: 800,
                letterSpacing: "0.1em",
                color: PALETA_SERIE.hueso,
                backgroundColor: PALETA_SERIE.vino,
                padding: "12px 22px",
                borderRadius: 12,
                transform: `rotate(-5deg) scale(${selloScale})`,
                border: `2px solid ${PALETA_SERIE.hueso}`,
              }}
            >
              {props.caos_sello}
            </div>
          </div>

          {/* Barra de detector saturada */}
          <div
            style={{
              marginTop: 32,
              height: 20,
              borderRadius: 999,
              backgroundColor: "#24242C",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                width: `${interpolate(gaugeSpring, [0, 1], [15, 94])}%`,
                height: "100%",
                background: `linear-gradient(90deg, ${PALETA_SERIE.vinoOscuro}, ${PALETA_SERIE.vinoBrillo})`,
                borderRadius: 999,
              }}
            />
          </div>

          <div
            style={{
              marginTop: 30,
              fontFamily: SANS,
              fontSize: 34,
              fontWeight: 500,
              lineHeight: 1.32,
              color: PALETA_SERIE.plata,
            }}
          >
            {props.caos_detalle}
          </div>

          {/* Chips de idiomas en caos */}
          <div style={{ display: "flex", flexWrap: "wrap", gap: 14, marginTop: 30 }}>
            {props.caos_chips.map((chip, idx) => (
              <div
                key={idx}
                style={{
                  fontFamily: MONO,
                  fontSize: 24,
                  fontWeight: 700,
                  color: PALETA_SERIE.vinoBrillo,
                  backgroundColor: "rgba(158, 27, 36, 0.16)",
                  border: `1.5px solid rgba(158, 27, 36, 0.6)`,
                  borderRadius: 10,
                  padding: "10px 18px",
                }}
              >
                ✕ {chip}
              </div>
            ))}
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ ACTO 3 (8–21s): CONSOLA EL SOCIO + RESULTADO

const Acto3Plataforma: React.FC<{ props: PropsSerieSocio; seg: number; frameLocal: number }> = ({
  props,
  seg,
  frameLocal,
}) => {
  const { fps } = useVideoConfig();

  // Entrada limpia tipo barrido rápido
  const slideIn = interpolate(frameLocal, [0, 8], [-220, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });

  // El resultado medible entra con golpe spring en la segunda mitad del Acto 3 (~14.2s)
  const muestraResultado = seg >= 14.2;
  const resFrame = Math.max(0, Math.round((seg - 14.2) * fps));
  const resSpring = spring({
    frame: resFrame,
    fps,
    config: { damping: 14, stiffness: 185 },
  });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: PALETA_SERIE.carbon,
        transform: `translateX(${slideIn}px)`,
      }}
    >
      {/* Fondo de consola editorial */}
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 25% 22%, rgba(197, 201, 206, 0.09) 0%, ${PALETA_SERIE.carbon} 55%)`,
        }}
      />

      {/* Cabecera + Nodos + Resultado (cero solapamiento con personaje ni subtítulos) */}
      <div
        style={{
          position: "absolute",
          top: SAFE.top,
          left: SAFE.left,
          right: SAFE.right,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            paddingBottom: 14,
            borderBottom: `1.5px solid ${PALETA_SERIE.carbonBorde}`,
          }}
        >
          <div
            style={{
              fontFamily: MONO,
              fontSize: 24,
              fontWeight: 700,
              letterSpacing: "0.12em",
              color: PALETA_SERIE.hueso,
            }}
          >
            ■ {props.plataforma_titulo}
          </div>
          <div
            style={{
              fontFamily: MONO,
              fontSize: 21,
              fontWeight: 700,
              color: PALETA_SERIE.vinoBrillo,
            }}
          >
            EN OPERACIÓN
          </div>
        </div>

        {/* Nodos del pipeline iluminándose secuencialmente */}
        <div style={{ marginTop: 20, display: "flex", flexDirection: "column", gap: 13 }}>
          {props.nodos.map((nodo, idx) => {
            const activo = seg >= nodo.activo_en_s;
            const localN = Math.max(0, Math.round((seg - nodo.activo_en_s) * fps));
            const pop = activo
              ? spring({ frame: localN, fps, config: { damping: 16, stiffness: 200 } })
              : 0;
            return (
              <div
                key={nodo.id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 18,
                  backgroundColor: activo ? PALETA_SERIE.carbonPanel : "rgba(20,20,24,0.45)",
                  border: `2px solid ${activo ? PALETA_SERIE.vino : PALETA_SERIE.carbonBorde}`,
                  borderRadius: 16,
                  padding: "15px 22px",
                  transform: `translateX(${interpolate(pop, [0, 1], [16, 0])}px)`,
                  opacity: activo ? 1 : 0.48,
                }}
              >
                <div
                  style={{
                    width: 52,
                    height: 52,
                    borderRadius: 12,
                    backgroundColor: activo ? PALETA_SERIE.vino : "#1D1D24",
                    color: PALETA_SERIE.hueso,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontFamily: MONO,
                    fontSize: 22,
                    fontWeight: 800,
                    flexShrink: 0,
                  }}
                >
                  {activo ? "✓" : nodo.id}
                </div>
                <div style={{ flex: 1 }}>
                  <div
                    style={{
                      fontFamily: MONO,
                      fontSize: 22,
                      fontWeight: 700,
                      letterSpacing: "0.08em",
                      color: activo ? PALETA_SERIE.hueso : PALETA_SERIE.plataDim,
                    }}
                  >
                    {nodo.etiqueta}
                  </div>
                  <div
                    style={{
                      fontFamily: SANS,
                      fontSize: 25,
                      fontWeight: 500,
                      color: PALETA_SERIE.plata,
                      marginTop: 2,
                    }}
                  >
                    {nodo.detalle}
                  </div>
                </div>
                <div
                  style={{
                    fontFamily: MONO,
                    fontSize: 19,
                    color: activo ? PALETA_SERIE.hueso : PALETA_SERIE.plataDim,
                  }}
                >
                  {activo ? `OK · 0${idx + 1}` : "..."}
                </div>
              </div>
            );
          })}
        </div>

        {/* Fila inferior del Acto 3: Tarjeta de resultado a la izquierda + El Socio limpio a la derecha (0% solapamiento) */}
        <div
          style={{
            marginTop: 24,
            display: "flex",
            alignItems: "flex-end",
            justifyContent: "space-between",
            gap: 20,
          }}
        >
          <div style={{ flex: 1, minWidth: 0 }}>
            {muestraResultado && (
              <div
                style={{
                  backgroundColor: PALETA_SERIE.hueso,
                  borderRadius: 22,
                  padding: "26px 28px",
                  borderLeft: `10px solid ${PALETA_SERIE.vino}`,
                  boxShadow: "0 24px 60px rgba(0,0,0,0.65)",
                  transform: `scale(${interpolate(resSpring, [0, 1], [0.9, 1])})`,
                  transformOrigin: "left center",
                }}
              >
                <div
                  style={{
                    fontFamily: MONO,
                    fontSize: 20,
                    fontWeight: 800,
                    letterSpacing: "0.14em",
                    color: PALETA_SERIE.vino,
                  }}
                >
                  {props.resultado_eyebrow}
                </div>
                <div
                  style={{
                    marginTop: 8,
                    fontFamily: SERIF,
                    fontSize: 64,
                    fontWeight: 700,
                    letterSpacing: "-0.025em",
                    color: PALETA_SERIE.carbon,
                    lineHeight: 1.0,
                  }}
                >
                  {props.resultado_grande}
                </div>
                <div
                  style={{
                    marginTop: 6,
                    fontFamily: SERIF,
                    fontSize: 54,
                    fontWeight: 700,
                    color: PALETA_SERIE.vino,
                    lineHeight: 1.02,
                  }}
                >
                  {props.resultado_secundario}
                </div>
                <div style={{ display: "flex", gap: 10, marginTop: 18, flexWrap: "wrap" }}>
                  {props.resultado_chips.map((ch, idx) => (
                    <span
                      key={idx}
                      style={{
                        fontFamily: MONO,
                        fontSize: 22,
                        fontWeight: 800,
                        backgroundColor: PALETA_SERIE.carbon,
                        color: PALETA_SERIE.hueso,
                        padding: "7px 14px",
                        borderRadius: 9,
                      }}
                    >
                      {ch}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div style={{ flexShrink: 0, marginBottom: -12 }}>
            <PersonajeElSocio
              alto={355}
              pose="opera"
              modoAnuncio={Boolean(props.modo_anuncio)}
              hablando
              mira={-1}
            />
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ ACTO 4 (21–27s): REMATE + CTA + CIERRE 1.5s

const Acto4RemateYCierre: React.FC<{
  props: PropsSerieSocio;
  seg: number;
  inicioCierreLogoS: number;
  frameLocal: number;
}> = ({ props, seg, inicioCierreLogoS, frameLocal }) => {
  const { fps } = useVideoConfig();
  const enLogoFinal = seg >= inicioCierreLogoS;

  if (enLogoFinal) {
    const fLogo = Math.max(0, Math.round((seg - inicioCierreLogoS) * fps));
    const popLogo = spring({
      frame: fLogo,
      fps,
      config: { damping: 18, stiffness: 170 },
    });
    const escalaLogo = interpolate(popLogo, [0, 1], [0.92, 1]);

    return (
      <AbsoluteFill
        style={{
          backgroundColor: PALETA_SERIE.carbon,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          padding: `0 ${SAFE.left}px`,
        }}
      >
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            transform: `scale(${escalaLogo})`,
          }}
        >
          <Img
            src={staticFile("og-logo.png")}
            style={{
              width: 560,
              height: "auto",
              borderRadius: 24,
              border: `2px solid rgba(197, 201, 206, 0.22)`,
              boxShadow: "0 24px 70px rgba(0, 0, 0, 0.75)",
            }}
          />
          <div
            style={{
              width: 120,
              height: 4,
              backgroundColor: PALETA_SERIE.vino,
              marginTop: 42,
              marginBottom: 28,
              borderRadius: 999,
            }}
          />
          <div
            style={{
              fontFamily: SERIF,
              fontSize: 64,
              fontWeight: 700,
              letterSpacing: "0.06em",
              color: PALETA_SERIE.hueso,
            }}
          >
            EL SOCIO
          </div>
          <div
            style={{
              marginTop: 14,
              fontFamily: MONO,
              fontSize: 32,
              fontWeight: 700,
              color: PALETA_SERIE.plata,
              letterSpacing: "0.04em",
            }}
          >
            {props.handle || "@elsociotuia"}
          </div>
        </div>
      </AbsoluteFill>
    );
  }

  // Remate ácido estilo Lucifer + CTA corto
  const popRemate = spring({
    frame: frameLocal,
    fps,
    config: { damping: 16, stiffness: 190 },
  });

  const resaltar = (props.remate_resaltado ?? "").trim();
  const partes =
    resaltar && props.remate_texto.toLowerCase().includes(resaltar.toLowerCase())
      ? (() => {
          const i = props.remate_texto.toLowerCase().indexOf(resaltar.toLowerCase());
          return [
            props.remate_texto.slice(0, i),
            props.remate_texto.slice(i, i + resaltar.length),
            props.remate_texto.slice(i + resaltar.length),
          ];
        })()
      : [props.remate_texto, "", ""];

  return (
    <AbsoluteFill>
      <EscenarioTerraza alertaRoja={false} claro={false} />

      <div
        style={{
          position: "absolute",
          top: SAFE.top + 30,
          left: SAFE.left,
          right: SAFE.right,
          transform: `translateY(${interpolate(popRemate, [0, 1], [18, 0])}px)`,
        }}
      >
        <div
          style={{
            fontFamily: MONO,
            fontSize: 24,
            fontWeight: 700,
            letterSpacing: "0.14em",
            color: PALETA_SERIE.vinoBrillo,
            marginBottom: 22,
          }}
        >
          EL SOCIO · VEREDICTO
        </div>
        <div
          style={{
            fontFamily: SERIF,
            fontSize: 74,
            fontWeight: 700,
            lineHeight: 1.08,
            letterSpacing: "-0.02em",
            color: PALETA_SERIE.hueso,
            textShadow: "0 12px 34px rgba(0,0,0,0.75)",
          }}
        >
          <span>{partes[0]}</span>
          {partes[1] && <span style={{ color: PALETA_SERIE.vinoBrillo }}>{partes[1]}</span>}
          <span>{partes[2]}</span>
        </div>

        {/* CTA corto sin 'link en bio' */}
        <div
          style={{
            marginTop: 42,
            display: "inline-flex",
            alignItems: "center",
            gap: 14,
            backgroundColor: PALETA_SERIE.vino,
            color: PALETA_SERIE.hueso,
            padding: "18px 34px",
            borderRadius: 14,
            fontFamily: SANS,
            fontSize: 34,
            fontWeight: 700,
            boxShadow: "0 16px 38px rgba(158, 27, 36, 0.45)",
          }}
        >
          <span>{props.cta_corto}</span>
          <span>→</span>
        </div>
      </div>

      {/* El Socio relajado en terraza dando el remate */}
      <div
        style={{
          position: "absolute",
          right: 95,
          bottom: 390,
        }}
      >
        <PersonajeElSocio
          alto={700}
          pose="remate"
          modoAnuncio={Boolean(props.modo_anuncio)}
          hablando
        />
      </div>
    </AbsoluteFill>
  );
};

// ------------------------------------------------------------------ Composición Principal

export const SerieSocio: React.FC<PropsSerieSocio> = (props) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const seg = frame / fps;
  const durTotalS = durationInFrames / fps;

  // 4 actos con cierre limpio de 1.5s garantizado al final
  const [fin1, fin2, fin3, fin4] = props.cortes_actos_s ?? [
    3.0,
    8.0,
    Math.max(18.0, durTotalS - 6.0),
    Math.max(20.0, durTotalS - 1.5),
  ];

  const inicioActo2F = Math.round(fin1 * fps);
  const inicioActo3F = Math.round(fin2 * fps);
  const inicioActo4F = Math.round(fin3 * fps);

  return (
    <AbsoluteFill style={{ backgroundColor: PALETA_SERIE.carbon }}>
      {seg < fin1 && <Acto1Portada props={props} frameLocal={frame} />}
      {seg >= fin1 && seg < fin2 && <Acto2Caos props={props} frameLocal={frame - inicioActo2F} />}
      {seg >= fin2 && seg < fin3 && (
        <Acto3Plataforma props={props} seg={seg} frameLocal={frame - inicioActo3F} />
      )}
      {seg >= fin3 && (
        <Acto4RemateYCierre
          props={props}
          seg={seg}
          inicioCierreLogoS={fin4}
          frameLocal={frame - inicioActo4F}
        />
      )}

      {/* Subtítulos cinéticos visibles durante los actos narrados (se ocultan en la placa final de logo) */}
      {seg < fin4 && (
        <SubtituloCinetico
          subtitulos={props.subtitulos}
          seg={seg}
          sobreClaro={seg < fin1 && props.color_fondo === "hueso"}
        />
      )}
    </AbsoluteFill>
  );
};
