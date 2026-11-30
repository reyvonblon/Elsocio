import React from "react";
import { PALETA } from "../objetos/piezas";
import { aMano, dosPasadas, rayado, rectAMano, type Punto } from "./trazo";

/**
 * EL MISMO MUEBLE, DIBUJADO DE DOS MANERAS.
 *
 * Esta pieza existe por una frase de Raymond del 2026-11-29: *"en el del carpintero que se vea
 * el dibujo a mano y en el B que se vea como un plano hecho"*. El reel decía "el primero manda
 * un dibujo a mano, el segundo una imagen de la cocina terminada" y en pantalla había dos
 * rectángulos idénticos. La voz prometía una diferencia que el ojo no veía.
 *
 * La clave está en que la GEOMETRÍA ES LA MISMA en los dos acabados. No son dos dibujos
 * distintos: es la misma cocina, una tanteada a pulso y otra medida. Si fueran dos cocinas
 * diferentes, el reel diría "dos cosas distintas", y lo que tiene que decir es "lo mismo,
 * enseñado de dos maneras, y una de las dos te ahorra rehacer la puerta".
 *
 * Se dibuja en CLARO sobre transparente, igual que el resto de piezas del repo: la piel de
 * soporte claro (papel, cartel impreso) le da la vuelta a la luminancia con su `filtroObjeto` y
 * lo convierte en grafito sobre papel sin que esta pieza tenga que saber nada. Sobre una piel
 * oscura se queda en claro, que también es lo correcto.
 */

const W = 760;
const H = 560;

/** La cocina, en coordenadas. Las dos versiones leen de aquí: por eso se reconoce que es la misma. */
const G = {
  suelo: 505,
  bajos: { x: 70, y: 345, w: 430, h: 160, puertas: 3 },
  encimera: { x: 56, y: 328, w: 456, h: 17 },
  altos: { x: 100, y: 120, w: 250, h: 122, puertas: 2 },
  campana: [[392, 185], [420, 104], [500, 104], [528, 185]] as Punto[],
  placa: { x: 404, y: 316, w: 112, h: 13 },
  fregadero: { x: 142, y: 318, w: 108, h: 12 },
  grifo: [[196, 318], [196, 282], [224, 282], [224, 300]] as Punto[],
  ventana: { x: 600, y: 152, w: 116, h: 148 },
};

// ------------------------------------------------------------------ el boceto

const Boceto: React.FC<{ tinta: string; acento: string; compacto: boolean }> = ({ tinta, acento, compacto }) => {
  const lapiz = (d: [string, string], grosor = 2.6, color = tinta) => (
    <>
      <path d={d[0]} fill="none" stroke={color} strokeWidth={grosor} strokeLinecap="round" opacity={0.92} />
      <path d={d[1]} fill="none" stroke={color} strokeWidth={grosor * 0.72} strokeLinecap="round" opacity={0.45} />
    </>
  );
  const b = G.bajos;
  const a = G.altos;
  return (
    <>
      {/* el suelo, de una pasada larga y torcida */}
      {lapiz(dosPasadas([[26, G.suelo], [734, G.suelo]], 11, 3.4), 2.2)}

      {/* muebles bajos + sus puertas, cada una con su propio temblor */}
      {lapiz(rectAMano(b.x, b.y, b.w, b.h, 21, 3), 2.8)}
      {Array.from({ length: b.puertas }, (_, i) => {
        const x = b.x + ((i + 1) * b.w) / b.puertas;
        return i < b.puertas - 1 ? (
          <g key={i}>{lapiz(dosPasadas([[x, b.y + 4], [x, b.y + b.h - 4]], 31 + i * 7, 3), 2)}</g>
        ) : null;
      })}
      {/* el sombreado de una puerta: nadie sombrea el mueble entero */}
      <path d={rayado(b.x + 12, b.y + 22, 120, 110, 77, 15)} fill="none" stroke={tinta} strokeWidth={1.5} opacity={0.3} strokeLinecap="round" />

      {/* encimera */}
      {lapiz(rectAMano(G.encimera.x, G.encimera.y, G.encimera.w, G.encimera.h, 41, 3, 7), 2.6)}

      {/* muebles altos */}
      {lapiz(rectAMano(a.x, a.y, a.w, a.h, 51, 3), 2.6)}
      {lapiz(dosPasadas([[a.x + a.w / 2, a.y + 4], [a.x + a.w / 2, a.y + a.h - 4]], 61, 3), 2)}

      {/* campana: el trapecio es lo que peor sale a pulso, y eso ayuda */}
      {lapiz(dosPasadas(G.campana, 71, 3.6), 2.6)}

      {/* placa y fregadero, apenas insinuados */}
      {lapiz(dosPasadas([[G.placa.x, G.placa.y], [G.placa.x + G.placa.w, G.placa.y]], 81, 3), 2.4)}
      {lapiz(rectAMano(G.fregadero.x, G.fregadero.y - 4, G.fregadero.w, G.fregadero.h, 91, 3, 4), 2)}
      {lapiz(dosPasadas(G.grifo, 101, 3), 2.2)}

      {/* la ventana, dibujada DESPUÉS y por eso torcida respecto a todo lo demás */}
      {!compacto && (
        <g transform="rotate(-1.6 658 226)">{lapiz(rectAMano(G.ventana.x, G.ventana.y, G.ventana.w, G.ventana.h, 111, 3.2), 2.4)}</g>
      )}

      {/* la cota que no es una cota: una flecha y una duda */}
      <path d={aMano([[70, 548], [500, 548]], 121, 2.4)} fill="none" stroke={acento} strokeWidth={2} strokeLinecap="round" opacity={0.85} />
      <path d={aMano([[70, 548], [86, 541]], 131, 1.6)} fill="none" stroke={acento} strokeWidth={2} strokeLinecap="round" />
      <path d={aMano([[70, 548], [86, 555]], 141, 1.6)} fill="none" stroke={acento} strokeWidth={2} strokeLinecap="round" />
      <path d={aMano([[500, 548], [484, 541]], 151, 1.6)} fill="none" stroke={acento} strokeWidth={2} strokeLinecap="round" />
      <path d={aMano([[500, 548], [484, 555]], 161, 1.6)} fill="none" stroke={acento} strokeWidth={2} strokeLinecap="round" />
      <text
        x={285} y={536} textAnchor="middle"
        fontFamily="'Marker Felt','Noteworthy',cursive" fontSize={compacto ? 38 : 30}
        fill={acento} opacity={0.95}
      >
        ¿lo que cabe?
      </text>

      {/* La anotación del que dibuja para sí mismo, no para el cliente. En el encuadre
          compacto se mete DENTRO de la cocina (a la derecha ya no hay sitio) y en una sola
          línea: dos líneas de 27 px a ese tamaño se leen como una mancha. */}
      <text
        x={compacto ? 300 : 600} y={compacto ? 272 : 400} textAnchor="middle"
        fontFamily="'Marker Felt','Noteworthy',cursive" fontSize={compacto ? 40 : 27}
        fill={tinta} opacity={0.75}
        transform={`rotate(-5 ${compacto ? 300 : 600} ${compacto ? 272 : 400})`}
      >
        más o menos así
      </text>
      {!compacto && (
        <text
          x={600} y={434} textAnchor="middle"
          fontFamily="'Marker Felt','Noteworthy',cursive" fontSize={27} fill={tinta} opacity={0.72}
          transform="rotate(-5 600 434)"
        >
          (eso creo)
        </text>
      )}
    </>
  );
};

// ------------------------------------------------------------------ el plano

/** Cota con sus dos topes y sus marcas: lo que convierte un dibujo en un plano. */
const Cota: React.FC<{ x1: number; y1: number; x2: number; y2: number; color: string }> = ({
  x1, y1, x2, y2, color,
}) => {
  const vertical = x1 === x2;
  const t = 7;
  return (
    <g stroke={color} strokeWidth={1.3} opacity={0.72}>
      <line x1={x1} y1={y1} x2={x2} y2={y2} />
      {vertical ? (
        <>
          <line x1={x1 - t} y1={y1} x2={x1 + t} y2={y1} />
          <line x1={x2 - t} y1={y2} x2={x2 + t} y2={y2} />
        </>
      ) : (
        <>
          <line x1={x1} y1={y1 - t} x2={x1} y2={y1 + t} />
          <line x1={x2} y1={y2 - t} x2={x2} y2={y2 + t} />
        </>
      )}
    </g>
  );
};

const Plano: React.FC<{ tinta: string; acento: string; compacto: boolean }> = ({ tinta, acento, compacto }) => {
  const b = G.bajos;
  const a = G.altos;
  // Solo el trazo: el relleno lo pone cada superficie. Cuando `fino` traía `fill: "none"`
  // y se expandía detrás del relleno propio, se lo comía y todo salía hueco.
  const fino = { stroke: tinta, strokeWidth: 1.6 } as const;

  /*
    La diferencia entre el boceto y esto NO puede ser solo "líneas más rectas". La voz dice
    "una imagen de la cocina TERMINADA", y dos dibujos de líneas, por limpio que sea uno,
    se leen igual de lejos: los dos son dibujos.

    Lo que hace que algo se vea terminado es el VALOR, no el color: superficies rellenas en
    cuatro tonos distintos de la misma tinta, sombra proyectada bajo los muebles altos y un
    reflejo en el suelo. Eso da volumen sin meter un solo tono nuevo en la paleta — que es
    importante, porque la piel de cartel impreso le da la vuelta a la luminancia de todo esto
    y un color inventado saldría por donde no se espera.
  */
  const encimera = `${tinta}3d`;
  const hueco = `${tinta}5c`;

  return (
    <>
      <defs>
        <linearGradient id="croquis-puerta" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={tinta} stopOpacity={0.2} />
          <stop offset="100%" stopColor={tinta} stopOpacity={0.1} />
        </linearGradient>
        <linearGradient id="croquis-suelo" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={tinta} stopOpacity={0.26} />
          <stop offset="100%" stopColor={tinta} stopOpacity={0} />
        </linearGradient>
      </defs>

      {/* el reflejo del mueble en el suelo: media docena de píxeles que cambian todo */}
      <rect x={b.x} y={G.suelo} width={b.w} height={40} fill="url(#croquis-suelo)" />
      <line x1={26} y1={G.suelo} x2={734} y2={G.suelo} stroke={tinta} strokeWidth={2.2} />

      {/* muebles bajos: cuerpo, hojas con su veta y tirador */}
      <rect x={b.x} y={b.y} width={b.w} height={b.h} fill={hueco} {...fino} />
      {Array.from({ length: b.puertas }, (_, i) => {
        const w = b.w / b.puertas;
        const x = b.x + i * w;
        return (
          <g key={i}>
            <rect x={x + 6} y={b.y + 6} width={w - 12} height={b.h - 12} fill="url(#croquis-puerta)" {...fino} strokeWidth={1.2} />
            <rect x={x + w - 28} y={b.y + 58} width={7} height={44} rx={3} fill={acento} />
          </g>
        );
      })}

      {/* encimera: una losa con canto, no una línea */}
      <rect x={G.encimera.x} y={G.encimera.y} width={G.encimera.w} height={G.encimera.h} fill={encimera} {...fino} />
      <rect x={G.encimera.x} y={G.encimera.y + G.encimera.h - 5} width={G.encimera.w} height={5} fill={tinta} opacity={0.28} />

      {/* la sombra que los muebles altos proyectan sobre la pared y la encimera */}
      <rect x={a.x + 10} y={a.y + a.h} width={a.w} height={22} fill={tinta} opacity={0.14} />

      <rect x={a.x} y={a.y} width={a.w} height={a.h} fill={hueco} {...fino} />
      {Array.from({ length: a.puertas }, (_, i) => {
        const w = a.w / a.puertas;
        const x = a.x + i * w;
        return (
          <g key={i}>
            <rect x={x + 6} y={a.y + 6} width={w - 12} height={a.h - 12} fill="url(#croquis-puerta)" {...fino} strokeWidth={1.2} />
            <rect x={x + w - 26} y={a.y + a.h - 32} width={7} height={24} rx={3} fill={acento} />
          </g>
        );
      })}

      {/* campana: la pieza más oscura, que es lo que la separa del resto */}
      <path d={`M ${G.campana.map((p) => p.join(" ")).join(" L ")}`} fill={tinta} fillOpacity={0.42} {...fino} />

      {/* placa y fregadero, encastrados */}
      <rect x={G.placa.x} y={G.placa.y - 4} width={G.placa.w} height={G.placa.h + 2} fill={tinta} fillOpacity={0.5} {...fino} strokeWidth={1.2} rx={2} />
      {!compacto && [0, 1, 2, 3].map((i) => (
        <circle key={i} cx={G.placa.x + 22 + (i % 2) * 68} cy={G.placa.y + 1 + Math.floor(i / 2) * 7} r={12} fill="none" stroke={tinta} strokeWidth={1.4} opacity={0.75} />
      ))}
      <rect x={G.fregadero.x} y={G.fregadero.y - 6} width={G.fregadero.w} height={G.fregadero.h + 4} fill={tinta} fillOpacity={0.5} {...fino} strokeWidth={1.2} rx={4} />
      <path d={`M ${G.grifo.map((p) => p.join(" ")).join(" L ")}`} fill="none" {...fino} strokeWidth={2.4} strokeLinecap="round" />

      {/* la ventana, con la luz que entra */}
      {!compacto && (
        <g>
          <rect x={G.ventana.x} y={G.ventana.y} width={G.ventana.w} height={G.ventana.h} fill={tinta} fillOpacity={0.1} {...fino} />
          <line x1={G.ventana.x + G.ventana.w / 2} y1={G.ventana.y} x2={G.ventana.x + G.ventana.w / 2} y2={G.ventana.y + G.ventana.h} stroke={tinta} strokeWidth={1.2} />
          <path d={`M ${G.ventana.x} ${G.ventana.y + G.ventana.h} L ${G.ventana.x - 70} ${G.suelo} L ${G.ventana.x + 40} ${G.suelo} Z`} fill={tinta} opacity={0.07} />
        </g>
      )}

      {/* La cota: una sola, la del frente, y en el acento. Es lo que dice "esto está medido".
          Las sub-cotas de cada módulo se funden en una mancha a tamaño de columna. */}
      <Cota x1={b.x} y1={compacto ? 532 : 534} x2={b.x + b.w} y2={compacto ? 532 : 534} color={acento} />
      {!compacto && Array.from({ length: b.puertas }, (_, i) => (
        <Cota key={i} x1={b.x + (i * b.w) / b.puertas} y1={518} x2={b.x + ((i + 1) * b.w) / b.puertas} y2={518} color={tinta} />
      ))}
      <Cota x1={44} y1={a.y} x2={44} y2={G.suelo} color={tinta} />

      {/* El cajetín: la firma de que esto se dibujó para ENTREGARLO. En columna no cabe un
          cuadro con tres textos, así que queda la línea de pie, fuera del dibujo. */}
      {compacto ? (
        <text x={b.x} y={566} fontFamily="'SF Mono',Menlo,monospace" fontSize={34} fill={acento} letterSpacing="0.06em">
          APROBADO
        </text>
      ) : (
        <g>
          <rect x={540} y={430} width={196} height={78} fill={tinta} fillOpacity={0.08} {...fino} strokeWidth={1.3} />
          <line x1={540} y1={462} x2={736} y2={462} stroke={tinta} strokeWidth={1.1} />
          <line x1={648} y1={462} x2={648} y2={508} stroke={tinta} strokeWidth={1.1} />
          <text x={552} y={453} fontFamily="'SF Mono',Menlo,monospace" fontSize={19} fill={tinta} letterSpacing="0.1em">
            ALZADO · COCINA
          </text>
          <text x={552} y={492} fontFamily="'SF Mono',Menlo,monospace" fontSize={17} fill={tinta} opacity={0.72}>
            ESC. 1:20
          </text>
          <text x={660} y={492} fontFamily="'SF Mono',Menlo,monospace" fontSize={17} fill={acento}>
            APROBADO
          </text>
        </g>
      )}
    </>
  );
};

// ------------------------------------------------------------------ el despachador

/**
 * Un dibujo se diseña para el TAMAÑO EN QUE SE VA A VER, no para el lienzo.
 *
 * Dentro de un `partido` cada columna mide unos 376 px de los 1080 del cuadro: a ese tamaño el
 * cajetín con tres líneas de 17 px, los cuatro fuegos y las sub-cotas de cada módulo se funden
 * en una mancha gris, y el plano deja de distinguirse del boceto — que es LO ÚNICO que este
 * par de piezas tiene que conseguir. Así que por debajo de 480 px el dibujo se recorta sobre
 * la cocina (fuera la ventana y la pared vacía, que no dicen nada) y se queda solo con lo que
 * sí se lee: el temblor y las esquinas pasadas en el boceto; las cotas, los tiradores y el
 * cajetín en el plano.
 */
const ENCUADRE_COMPACTO = "44 92 528 474";

export const Croquis: React.FC<{ acabado: "mano" | "plano"; acento: string; ancho?: number }> = ({
  acabado, acento, ancho = 720,
}) => {
  const compacto = ancho < 480;
  const [, , vw, vh] = (compacto ? ENCUADRE_COMPACTO : `0 0 ${W} ${H}`).split(" ").map(Number);
  return (
    <svg
      width={ancho}
      height={(ancho * vh) / vw}
      viewBox={compacto ? ENCUADRE_COMPACTO : `0 0 ${W} ${H}`}
      style={{ display: "block", overflow: "visible" }}
    >
      {acabado === "mano"
        ? <Boceto tinta={PALETA.texto} acento={acento} compacto={compacto} />
        : <Plano tinta={PALETA.texto} acento={acento} compacto={compacto} />}
    </svg>
  );
};
