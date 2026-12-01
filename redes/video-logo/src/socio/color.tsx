import React from "react";

/**
 * PRUEBA DE ILUSTRACIÓN A COLOR (tampoco la ve el cerebro: fuera de `scripts/reel_visual.py`).
 *
 * Raymond mandó seis referencias —tres tazas y tres casas— y dijo: *"cuando hablamos de dibujo
 * svg detallado con color yo me refiero a algo así"*. Las seis no piden lo mismo, y la
 * diferencia importa más que el color:
 *
 *   - La taza verde, la taza pop y la casa beige son ILUSTRACIÓN PLANA: dos o tres tonos por
 *     superficie, contorno grueso (o ninguno) y silueta orgánica. Nada de degradados.
 *   - La taza de línea y la casa moderna en negro son ALTO CONTRASTE: exactamente lo que ya
 *     hace el motor, pero con un dibujo mucho mejor. Sin una gota de color.
 *   - La mansión victoriana es una ilustración de catálogo con cientos de horas dentro. No es
 *     un objetivo, es un museo.
 *
 * Lo que sacan las referencias en claro es que lo que les falta a las piezas del motor NO es
 * el color: es el DIBUJO. Cuatro cosas, por orden de cuánto trabajan:
 *
 *   1. CONTORNO GRUESO Y CERRADO. En la taza verde el contorno es ~7 px oscuro. Es la mitad
 *      del look. Las piezas del motor lo llevan a 2,8 y en claro: se difumina.
 *   2. SILUETA ORGÁNICA. La taza de referencia es panzuda, no un tronco de cono; la curva del
 *      cuerpo no es recta en ningún punto. Eso es lo que separa "ilustración" de "diagrama".
 *   3. EL BRILLO ES UNA FORMA RECORTADA, no un degradado. Una mancha con borde propio.
 *   4. DOS TONOS POR SUPERFICIE Y PARAR. El flat no tiene medias tintas: luz y sombra, corte
 *      limpio entre las dos. Un degradado suave aquí lo que hace es ensuciarlo.
 *
 * Y el problema del color, que es real y hay que verlo, no discutirlo: tres de las ocho
 * pieles aplican `filtroObjeto: invert(1) hue-rotate(180deg)` al objeto. Estas dos piezas
 * están renderizadas a propósito en las dos clases de piel para que se vea qué pasa.
 */

const Lienzo: React.FC<{ ancho: number; vista: string; children: React.ReactNode }> = ({
  ancho,
  vista,
  children,
}) => {
  const [, , vw, vh] = vista.split(" ").map(Number);
  return (
    <svg width={ancho} height={(ancho * vh) / vw} viewBox={vista} style={{ display: "block", overflow: "visible" }}>
      {children}
    </svg>
  );
};

// ------------------------------------------------------------------ la taza, a color

const TZ = {
  linea: "#3B2A23",
  cuerpo: "#A8DACB",
  sombra: "#79BCA9",
  borde: "#C9EADF",
  brillo: "#DCF2EB",
  cafe: "#5E3A2A",
  crema: "#8E5B40",
};

/**
 * La taza de la referencia: panzuda, con contorno de 7 px y tres tonos. Ni un degradado.
 */
export const TazaColor: React.FC<{ acento?: string; ancho?: number }> = ({ ancho = 720 }) => {
  // la silueta: ancha en la boca, panza a media altura, base recogida. Sin un solo tramo recto
  const cuerpo =
    "M 192 244 C 186 332 212 408 268 440 C 316 466 440 466 490 438 C 546 406 572 330 566 244 Z";
  return (
    <Lienzo ancho={ancho} vista="110 140 580 390">
      {/* el asa, detrás del cuerpo: así el cuerpo la tapa y no se ve el empalme */}
      <path
        d="M 556 282 C 646 268 672 390 566 408"
        fill="none"
        stroke={TZ.linea}
        strokeWidth={46}
        strokeLinecap="round"
      />
      <path
        d="M 556 282 C 646 268 672 390 566 408"
        fill="none"
        stroke={TZ.cuerpo}
        strokeWidth={32}
        strokeLinecap="round"
      />
      <path d="M 596 300 C 640 300 648 378 586 392" fill="none" stroke={TZ.sombra} strokeWidth={11} strokeLinecap="round" />

      {/* el cuerpo */}
      <path d={cuerpo} fill={TZ.cuerpo} />
      {/* la sombra: UN corte limpio, no un degradado. Es lo que hace que sea flat y no 3D */}
      <path
        d="M 440 250 C 452 330 440 404 380 456 C 430 462 472 452 490 438 C 546 406 572 330 566 244 Z"
        fill={TZ.sombra}
      />
      {/* el brillo, con forma propia y borde recortado */}
      <path d="M 248 282 C 236 336 246 382 268 412 C 300 396 310 318 300 276 Z" fill={TZ.brillo} />

      {/* la boca: el canto de la loza y el café dentro */}
      <ellipse cx={379} cy={244} rx={190} ry={52} fill={TZ.borde} />
      <ellipse cx={379} cy={248} rx={150} ry={38} fill={TZ.cafe} />
      {/* la crema: una mancha irregular, nunca un círculo centrado */}
      <path
        d="M 300 240 C 330 222 420 224 452 238 C 430 252 390 256 356 252 C 330 250 312 248 300 240 Z"
        fill={TZ.crema}
      />
      <circle cx={322} cy={262} r={9} fill={TZ.crema} />
      <circle cx={412} cy={266} r={6} fill={TZ.crema} />

      {/* las rayitas: el detalle mínimo que dice "ilustración" y no "icono" */}
      <g fill="none" stroke={TZ.linea} strokeWidth={5} strokeLinecap="round" opacity={0.75}>
        <path d="M 274 366 C 282 392 294 412 312 426" />
        <path d="M 306 376 C 314 398 326 414 342 424" />
        <path d="M 468 362 C 460 390 448 410 430 424" />
        <path d="M 436 374 C 428 396 418 412 402 422" />
      </g>

      {/* el contorno: lo último y lo más grueso. Es la mitad del look */}
      <g fill="none" stroke={TZ.linea} strokeWidth={7} strokeLinejoin="round">
        <path d={cuerpo} />
        <ellipse cx={379} cy={244} rx={190} ry={52} />
        <ellipse cx={379} cy={248} rx={150} ry={38} />
      </g>
    </Lienzo>
  );
};

// ------------------------------------------------------------------ la casa, a color

const CS = {
  tejado: "#38414F",
  tejadoSombra: "#2A313C",
  fachada: "#DCC6A8",
  fachadaSombra: "#C0A585",
  marco: "#FBF7F0",
  cristal: "#B6D4E6",
  cristalSombra: "#93B9D0",
  puerta: "#8C5A3B",
  puertaSombra: "#73462C",
  cesped: "#6FA76B",
  arbusto: "#4D8A58",
  arbustoSombra: "#3C6E47",
  camino: "#BFBCB4",
  flor: "#D97A8C",
};

/**
 * La casa de la referencia flat: SIN contorno, el volumen lo hace el corte entre dos tonos.
 * Y el detalle es repetido —seis ventanas iguales, cuatro arbustos— que es como una
 * ilustración plana parece trabajada sin dibujar nada complicado.
 */
const Ventana: React.FC<{ x: number; y: number; w: number; h: number; conFlores?: boolean }> = ({
  x,
  y,
  w,
  h,
  conFlores = true,
}) => (
  <g>
    {/* los postigos, a los dos lados */}
    <rect x={x - 15} y={y + 6} width={13} height={h - 6} rx={3} fill={CS.puerta} />
    <rect x={x + w + 2} y={y + 6} width={13} height={h - 6} rx={3} fill={CS.puertaSombra} />
    {/* el marco: arco arriba, que es lo que la saca de ser un rectángulo */}
    <path
      d={`M ${x} ${y + w / 2} A ${w / 2} ${w / 2} 0 0 1 ${x + w} ${y + w / 2} L ${x + w} ${y + h} L ${x} ${y + h} Z`}
      fill={CS.marco}
    />
    <path
      d={`M ${x + 6} ${y + w / 2} A ${w / 2 - 6} ${w / 2 - 6} 0 0 1 ${x + w - 6} ${y + w / 2} L ${x + w - 6} ${y + h - 6} L ${x + 6} ${y + h - 6} Z`}
      fill={CS.cristal}
    />
    {/* el reflejo en diagonal: dos bandas y ya */}
    <path d={`M ${x + 6} ${y + h - 6} L ${x + w - 8} ${y + w / 2 - 2} L ${x + w - 6} ${y + h - 6} Z`} fill={CS.cristalSombra} />
    <g stroke={CS.marco} strokeWidth={4}>
      <line x1={x + w / 2} y1={y + 6} x2={x + w / 2} y2={y + h - 6} />
      <line x1={x + 6} y1={y + h * 0.56} x2={x + w - 6} y2={y + h * 0.56} />
    </g>
    {conFlores && (
      <g>
        <rect x={x - 6} y={y + h - 4} width={w + 12} height={11} rx={3} fill={CS.puerta} />
        {[0, 1, 2, 3].map((i) => (
          <circle key={i} cx={x + 4 + i * ((w + 4) / 4)} cy={y + h - 6} r={5} fill={CS.flor} />
        ))}
      </g>
    )}
  </g>
);

export const CasaColor: React.FC<{ acento?: string; ancho?: number }> = ({ ancho = 720 }) => (
  <Lienzo ancho={ancho} vista="40 40 680 500">
    {/* el césped y el camino: lo que apoya la casa en algún sitio */}
    <rect x={40} y={452} width={680} height={88} fill={CS.cesped} />
    <polygon points="352,452 408,452 428,540 332,540" fill={CS.camino} />

    {/* el cuerpo principal */}
    <rect x={132} y={212} width={430} height={244} fill={CS.fachada} />
    {/* el lado derecho en sombra: un corte vertical limpio */}
    <rect x={434} y={212} width={128} height={244} fill={CS.fachadaSombra} />
    {/* el listón horizontal del entrepiso, que es lo que dice "dos plantas" */}
    <rect x={132} y={334} width={430} height={9} fill={CS.fachadaSombra} />

    {/* el hastial: el pico de delante, con su propia textura de listones */}
    <polygon points="146,212 262,118 378,212" fill={CS.fachada} />
    <g stroke={CS.fachadaSombra} strokeWidth={3}>
      {[0, 1, 2, 3, 4].map((i) => (
        <line key={i} x1={166 + i * 10} y1={212 - i * 17} x2={358 - i * 10} y2={212 - i * 17} />
      ))}
    </g>
    <circle cx={262} cy={172} r={21} fill={CS.marco} />
    <circle cx={262} cy={172} r={14} fill={CS.cristal} />

    {/* los dos faldones del tejado: el de delante más claro que el que vuela */}
    <polygon points="128,224 262,106 396,224 362,224 262,136 162,224" fill={CS.tejado} />
    <polygon points="112,236 262,104 272,104 122,236" fill={CS.tejadoSombra} />
    <polygon points="262,106 600,106 600,142 262,142" fill={CS.tejado} />
    <polygon points="262,106 600,106 616,136 246,136" fill={CS.tejado} />
    <rect x={246} y={130} width={370} height={14} fill={CS.tejadoSombra} />

    {/* las ventanas: el mismo dibujo seis veces. Así se ve trabajada sin dibujar nada nuevo */}
    <Ventana x={172} y={240} w={58} h={78} />
    <Ventana x={262} y={240} w={58} h={78} />
    <Ventana x={400} y={240} w={58} h={78} />
    <Ventana x={490} y={240} w={58} h={78} />
    <Ventana x={172} y={362} w={58} h={78} />
    <Ventana x={262} y={362} w={58} h={78} />

    {/* el porche: tejadillo, columnas y barandilla */}
    <rect x={338} y={344} width={234} height={13} fill={CS.tejado} />
    <polygon points="330,344 580,344 572,357 338,357" fill={CS.tejadoSombra} />
    <rect x={344} y={357} width={14} height={99} fill={CS.marco} />
    <rect x={458} y={357} width={14} height={99} fill={CS.marco} />
    <rect x={556} y={357} width={14} height={99} fill={CS.marco} />
    <g fill={CS.marco}>
      <rect x={472} y={414} width={84} height={8} />
      {[0, 1, 2, 3, 4].map((i) => (
        <rect key={i} x={480 + i * 16} y={422} width={7} height={34} />
      ))}
    </g>

    {/* la puerta */}
    <rect x={376} y={354} width={66} height={102} fill={CS.puertaSombra} />
    <rect x={376} y={354} width={58} height={102} fill={CS.puerta} />
    <rect x={388} y={370} width={34} height={32} rx={3} fill={CS.puertaSombra} />
    <rect x={388} y={412} width={34} height={32} rx={3} fill={CS.puertaSombra} />
    <circle cx={428} cy={410} r={4} fill={CS.marco} />
    <rect x={366} y={450} width={86} height={9} fill={CS.camino} />

    {/* los arbustos: tres bultos por mata, dos tonos. Rellenan la base y cuestan nada */}
    {[
      { x: 96, r: 30 },
      { x: 148, r: 24 },
      { x: 598, r: 32 },
      { x: 650, r: 25 },
    ].map((a) => (
      <g key={a.x}>
        <circle cx={a.x} cy={452 - a.r * 0.5} r={a.r} fill={CS.arbusto} />
        <circle cx={a.x - a.r * 0.7} cy={452 - a.r * 0.2} r={a.r * 0.75} fill={CS.arbustoSombra} />
        <circle cx={a.x + a.r * 0.7} cy={452 - a.r * 0.2} r={a.r * 0.7} fill={CS.arbustoSombra} />
      </g>
    ))}
  </Lienzo>
);
