import React from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame } from "remotion";
import { PALETA, Pildora, SEGURO } from "./objetos/piezas";
import { ACENTO_NICHO, ACENTO_POR_DEFECTO } from "./objetos/elector";
import { animar, ESCALA_MAX_ANIM, salida } from "./socio/anim";
import { Encaja } from "./socio/encaja";
import { cromoDe, LUGAR, TarjetaCierre } from "./socio/cromo";
import { acentoEn, ANCHO_PLANCHA, Esquina, Plancha, pielDe } from "./socio/piel";
import { esVistaDeTexto, tieneMaterialPropio, Vista } from "./socio/vistas";
import { Subtitulo } from "./socio/subtitulo";
import type { Anim, Bloque, Plan, Ve } from "./socio/tipos";
import { PLAN_POR_DEFECTO } from "./socio/tipos";
import { GUIONES } from "./socio/guiones";

/**
 * EL MOTOR DE REELS DE EL SOCIO.
 *
 * Reemplaza a `ReelObjetos` como motor de la vía automática. Dos cosas lo separan de él, y son
 * exactamente las dos quejas de Raymond del 2026-11-28:
 *
 *   «todos los reels salen iguales (solo cambia el nicho)»
 *      -> La variación ya no está indexada por nicho. Está en `plan` (los seis ejes de la
 *         skill `reel-del-socio`), que decide el cromo, el ritmo, dónde va el subtítulo, qué
 *         clase de visual manda y cómo cierra. Dos reels del mismo nicho con planes distintos
 *         no se parecen; dos reels de nichos distintos con el mismo plan SÍ se parecerían, y
 *         por eso `reels_log.md` y el planificador impiden repetir la combinación.
 *
 *   «la animación no coincide con lo que dice la voz»
 *      -> Cada frase viaja con su visual y su verbo de animación escritos a mano junto a ella
 *         (`Bloque = {voz, ve, anim, marca}`). No hay expresiones regulares adivinando el
 *         objeto a partir de las palabras, que era lo que ponía una lista de precios sobre
 *         "el pedido se cae ahí, no en el precio".
 *
 *   «siguen pareciéndose» (2026-11-29, mirando los seis ya aprobados)
 *      -> No era el esqueleto, era la PIEL: los seis compartían tipografía, subtítulo,
 *         esquina, material de los objetos (vector plano, mismo gris, mismo borde), tarjeta
 *         final y velocidad de voz. Eso vive ahora en `socio/piel.tsx`, colgado del eje
 *         `formato` (ocho materiales: papel, foto, técnico, imprenta, pantalla), que es un
 *         campo distinto del que manda el cromo — así los dos ejes se multiplican en vez de
 *         moverse juntos. La velocidad de voz la pone `voice_engine.DELTAS_RATE_RITMO` desde
 *         el eje `ritmo`.
 *
 * El tiempo lo sigue mandando la voz: `voice_engine.py` mide la locución real y devuelve
 * `tiemposBloques` / `tiempoCierre` / `duracionFrames`. Cada bloque dura lo que dura su frase.
 */

const FPS = 30;
const CIERRE_SEG = 2.4;

export type PropsSocio = {
  /**
   * Atajo para probar: el nombre de un guion de `socio/guiones.ts` ("b2b", "primera",
   * "demo"). Evita tener que pasar el guion entero por la línea de comandos cada vez que se
   * revisa una hoja de contacto.
   */
  clave?: string;
  /** El plan: los seis ejes + formato y público. Lo elige `scripts/reel_plan.py`. */
  plan?: Plan;
  /** Las frases, en el orden en que se oyen. `voice_engine` lee estas tres claves. */
  gancho?: string;
  bloques?: string[];
  cierre?: string;
  /** Lo que se ve y cómo se mueve, UNO POR FRASE (gancho + bloques + cierre). */
  visuales?: Ve[];
  animaciones?: Anim[];
  marcas?: (string | undefined)[];
  /** Texto de la tarjeta final. Sin "link en bio". */
  remate?: string;
  nicho?: string;
  numero?: number;
  /** Lo que devuelve `voice_engine.py --reel-props`. */
  tiemposBloques?: number[];
  tiempoCierre?: number;
  duracionFrames?: number;
  /** Duraciones por frase, para pruebas sin voz. */
  tiempos?: number[];
  /**
   * En qué punto de cada bloque se toma la hoja de contacto, de 0 a 1.
   *
   * Por defecto 0,78: el bloque ya asentado, que es donde se revisa si la escena coincide con
   * la frase. Pero a 0,78 la animación YA PASÓ — la entrada del material, la frase entrando
   * palabra por palabra y el trazo de la marca están todos terminados, y no hay forma de
   * revisarlos sin gastar media hora de render. Con `instante: 0.12` se ven las entradas y
   * con `0.5` el latido de en medio.
   */
  instante?: number;
};

// ------------------------------------------------------------------ guion

/** Reconstruye los bloques [voz]->[se ve]->[animación] desde los props planos del pipeline. */
/** Si vino `clave`, se arma el props completo desde el guion guardado. */
export const resolver = (p: PropsSocio): PropsSocio => {
  const g = p.clave ? GUIONES[p.clave] : undefined;
  if (!g) return p;
  // Con `clave` manda el guion ENTERO, no se mezcla con los defaultProps de la composición:
  // Remotion funde `--props` con `defaultProps`, y así el plan del guion de prueba se perdía
  // bajo el plan por defecto — los tres formatos salían con el cromo del primero.
  return {
    ...p,
    plan: g.plan,
    nicho: g.nicho,
    numero: g.numero,
    remate: g.remate,
    gancho: g.bloques[0].voz,
    bloques: g.bloques.slice(1, -1).map((b) => b.voz),
    cierre: g.bloques[g.bloques.length - 1].voz,
    visuales: g.bloques.map((b) => b.ve),
    animaciones: g.bloques.map((b) => b.anim),
    marcas: g.bloques.map((b) => b.marca),
  };
};

export const bloquesDe = (p: PropsSocio): Bloque[] => {
  const frases = [p.gancho ?? "", ...(p.bloques ?? []), p.cierre ?? ""].map((f) => (f ?? "").trim());
  const vivas = frases.filter(Boolean).length ? frases : ["El Socio"];
  return vivas.map((voz, i) => ({
    voz,
    // Sin visual escrito no se inventa uno: se muestra la propia frase en grande. Es honesto
    // y además se nota al revisar, que es justo lo que no pasaba cuando el elector adivinaba.
    ve: p.visuales?.[i] ?? { k: "palabra", texto: voz.replace(/[.,;:]$/, "") },
    anim: p.animaciones?.[i] ?? "entra",
    marca: p.marcas?.[i],
  }));
};

/** Duración estimada de una frase cuando todavía no hay voz medida. */
const duracionFrase = (t: string, ritmo: string): number => {
  const base = t.trim().split(/\s+/).length * 0.34 + 0.45;
  const factor = ritmo === "rapido" ? 0.82 : ritmo === "pausado" ? 1.16 : 1;
  return Math.min(4.2, Math.max(1.3, base * factor));
};

/** La voz manda: inicios medidos sobre el audio real -> duraciones por bloque. */
const tiemposDeVoz = (p: PropsSocio): number[] | undefined => {
  if (p.tiempos?.length) return p.tiempos;
  if (!p.tiemposBloques?.length || p.tiempoCierre === undefined || !p.duracionFrames) return undefined;
  const inicios = [0, ...p.tiemposBloques, p.tiempoCierre];
  const total = p.duracionFrames / FPS;
  return inicios.map((t, i) => Math.max(0.6, (i + 1 < inicios.length ? inicios[i + 1] : total) - t));
};

const linea = (bloques: Bloque[], ritmo: string, tiempos?: number[]) => {
  const tramos: { inicio: number; fin: number; i: number }[] = [];
  let t = 0;
  bloques.forEach((b, k) => {
    const d = tiempos?.[k] ?? duracionFrase(b.voz, ritmo);
    tramos.push({ inicio: t, fin: t + d, i: k });
    t += d;
  });
  return { tramos, fin: t };
};

export const duracionSocio = (crudo: PropsSocio): number => {
  const p = resolver(crudo);
  const plan = p.plan ?? PLAN_POR_DEFECTO;
  return Math.round((linea(bloquesDe(p), plan.ritmo, tiemposDeVoz(p)).fin + CIERRE_SEG) * FPS);
};

// ------------------------------------------------------------------ el cuadro

export const CuadroSocio: React.FC<PropsSocio & { frame: number }> = (crudo) => {
  const { frame } = crudo;
  const props = resolver(crudo);
  const plan = props.plan ?? PLAN_POR_DEFECTO;
  const acento = ACENTO_NICHO[(props.nicho ?? "").trim()] ?? ACENTO_POR_DEFECTO;
  const cromo = cromoDe(plan, acento);
  // La piel (de qué material está hecho) cuelga del FORMATO; el cromo (el marco) cuelga del
  // VISUAL. Dos campos distintos del plan a propósito: si colgaran del mismo, solo habría
  // seis aspectos posibles en total en vez de 8 × 6.
  const piel = pielDe(plan);
  const bloques = bloquesDe(props);
  const { tramos, fin } = linea(bloques, plan.ritmo, tiemposDeVoz(props));

  const seg = frame / FPS;
  const tramo = tramos.find((t) => seg >= t.inicio && seg < t.fin) ?? tramos[tramos.length - 1];
  const bloque = bloques[tramo.i];
  const enCierre = seg >= fin;

  const durBloque = Math.max(0.1, tramo.fin - tramo.inicio);
  const t = (seg - tramo.inicio) / durBloque;
  const { estilo, revelado, trazo } = animar(bloque.anim, t, {
    movimiento: piel.movimiento,
    // la semilla lleva el índice del bloque: dos planos seguidos no derivan hacia el mismo
    // sitio, que si no el reel entero parece irse cayendo hacia un lado
    semilla: tramo.i * 977 + bloque.voz.length,
    duracionSeg: durBloque,
  });
  const vis = interpolate(seg, [fin, fin + 0.45], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  /*
    Qué se dibuja sobre la plancha de material y qué no.

    `piel.plancha === "siempre"` (papel, cartel impreso) pone TODO sobre el soporte: un reel
    que es una hoja de papel lo es también cuando la frase solo enseña una palabra. Las pieles
    con soporte oscuro (foto, técnico, pantalla) solo enplanchan los objetos.

    El filtro va solo sobre los OBJETOS: invierte la luminancia para convertir un vector
    pensado para fondo negro en tinta sobre papel, y sobre un texto ya escrito en tinta lo
    devolvería a blanco (ver `esVistaDeTexto`). Tampoco se filtra lo que ya está dibujado en
    otro material (la lista vieja, el pedido a mano, la foto).
  */
  const esTexto = esVistaDeTexto(bloque.ve);
  const enPlancha = piel.plancha === "siempre" || !esTexto;
  const filtrar = !esTexto && !(piel.soporteClaro && tieneMaterialPropio(bloque.ve));
  const tinta = enPlancha && piel.soporteClaro ? piel.tinta : PALETA.texto;
  const acentoVista = enPlancha && piel.soporteClaro && !filtrar ? acentoEn(piel, acento) : acento;

  const lugar = LUGAR[cromo.composicion];

  /*
    EL SUBTÍTULO VA ESCRITO EN EL SOPORTE, cuando hay soporte.

    Un reel que durante veinte segundos es una hoja de papel no puede tener la frase flotando
    en un rectángulo negro por debajo de la hoja: se lee como una foto de un papel con un pie,
    no como un papel escrito. Y era además de dónde salía el tercio de negro muerto que
    quedaba abajo — la tercera cosa que Raymond señaló.

    Solo para las pieles con soporte propio (papel, bloc, cartel impreso). Las de soporte
    oscuro (foto, técnico, pantalla) no tienen "dentro": ahí el texto vive en el cuadro.
  */
  const subEnSoporte = piel.plancha === "siempre";
  // Con el texto escrito en la hoja manda `soporte`: su sitio y su ancho, sin agrandar (la
  // hoja ya crece con lo que lleva dentro) y sin salirse del cuadro.
  const sitio = subEnSoporte
    ? { ...lugar.soporte.objeto, transform: "none" }
    // Sin plancha la vista es texto escrito en el cuadro, y el texto no se sale ni se estira:
    // la composición que desplaza el objeto le da su propio sitio centrado (`LUGAR.texto`).
    : !enPlancha && lugar.texto
      ? { ...lugar.texto, transform: "none" }
      : { ...lugar.objeto, transform: `scale(${lugar.escala})`, transformOrigin: lugar.origen };
  const anchoPlancha = subEnSoporte
    ? lugar.soporte.ancho
    : lugar.desborda
      ? lugar.plancha
      // El tope cuenta también con el acercamiento del verbo `empuja`, que se monta encima
      // del de la composición: sin eso la plancha se salía del lienzo por los dos lados
      // durante casi todo el bloque, y eso no se lee como un movimiento de cámara sino como
      // un recorte.
      : Math.min(lugar.plancha ?? ANCHO_PLANCHA, Math.floor(1012 / (lugar.escala * ESCALA_MAX_ANIM)));
  const ancho = (subEnSoporte ? lugar.soporte.ancho : anchoPlancha ?? lugar.ancho) - (enPlancha ? 2 * piel.relleno : 0);

  const elSubtitulo = (
    <Subtitulo
      bloque={bloque}
      avance={t}
      tam={Math.round(cromo.tamSubtitulo * piel.escalaTexto)}
      acento={subEnSoporte ? acentoEn(piel, acento) : acento}
      piel={piel}
      indice={tramo.i}
      total={tramos.length}
      duracionSeg={durBloque}
      sobreClaro={subEnSoporte && piel.soporteClaro}
    />
  );

  /*
    El sitio que tiene la vista. El ancho ya lo repartía la plancha; el alto es lo que
    faltaba, y es de donde salían los choques con el subtítulo (§20). Se le descuenta la
    etiqueta cuando la hay, porque va debajo del objeto y dentro de la misma caja.

    Va en píxeles de la VISTA: lo que se dibuja aquí lo escala después la composición
    (`lugar.escala`) y, encima, el acercamiento del verbo de animación. Por eso el alto
    disponible se divide entre los dos, igual que ya se hacía con el ancho.
  */
  const hayEtiqueta = "etiqueta" in bloque.ve && Boolean(bloque.ve.etiqueta);
  const caja = {
    w: ancho,
    h: Math.floor(lugar.alto / (subEnSoporte ? 1 : lugar.escala * ESCALA_MAX_ANIM)) - (hayEtiqueta ? 118 : 0),
  };

  const laVista = (
    <>
      <Encaja caja={caja}>
        <Vista ve={bloque.ve} acento={acentoVista} revelado={revelado} trazo={trazo} piel={piel} tinta={tinta} ancho={ancho} />
      </Encaja>
      {/*
        La etiqueta LLEGA DESPUÉS, no con el objeto.

        Es un segundo latido dentro del bloque, y hace falta de verdad: con bloques de 3,5 a
        4,5 s, un solo cambio visual al principio deja tres segundos de lámina quieta, y la
        guía §1 dice "ningún plano estático más de 90 frames". Además tiene sentido narrativo:
        primero se ve la cosa, después se nombra.
      */}
      {hayEtiqueta && "etiqueta" in bloque.ve && bloque.ve.etiqueta && (
        <div
          style={{
            opacity: interpolate(t, [0.46, 0.58], [0, 1], {
              easing: Easing.bezier(0.16, 1, 0.3, 1),
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            }),
            scale: String(
              interpolate(t, [0.46, 0.62], [0.9, 1], {
                easing: Easing.bezier(0.16, 1, 0.3, 1),
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
              }),
            ),
          }}
        >
          <Pildora texto={bloque.ve.etiqueta} color={acentoVista} fuente={piel.fuenteUI} />
        </div>
      )}
    </>
  );

  const estiloSalida = salida(plan.ritmo, t, durBloque);

  return (
    <AbsoluteFill style={{ backgroundColor: PALETA.fondo, fontFamily: piel.fuente, overflow: "hidden" }}>
      <AbsoluteFill>{cromo.fondo}</AbsoluteFill>

      {!enCierre && (
        <>
          {/*
            La esquina: la FORMA la pone el formato (sello, pie de foto, rótulo o ninguna) y el
            TEXTO lo sigue poniendo el visual. En tres de los ocho formatos no hay esquina.
          */}
          <Esquina
            piel={piel}
            acento={acento}
            arriba={SEGURO.arriba}
            rotulo={cromo.rotulo === "EP" ? `EP.${String(props.numero ?? 1).padStart(2, "0")}/60` : cromo.rotulo}
          />

          {/*
            LO QUE SE VE, en el sitio que le toca según la composición. El contenedor de salida
            va aparte del de `estilo` para que el whip-out no pise `translate`/`filter` de la deriva.
          */}
          <div style={{ position: "absolute", ...sitio }}>
            <div style={estiloSalida}>
              <div
                style={{
                  display: "flex", flexDirection: "column", alignItems: "center", gap: 40,
                  ...estilo,
                }}
              >
                {enPlancha ? (
                  <Plancha piel={piel} acento={acento} filtrar={filtrar} ancho={anchoPlancha} minAlto={subEnSoporte ? 820 : 620}>
                    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 30 }}>{laVista}</div>
                    {/*
                      Fuera del div filtrado: el filtro de material invierte la luminancia para
                      convertir los vectores en tinta, y el subtítulo ya está escrito en tinta.
                    */}
                    {subEnSoporte && (
                      <div style={{ position: "relative", marginTop: 44, width: "100%" }}>{elSubtitulo}</div>
                    )}
                  </Plancha>
                ) : (
                  laVista
                )}
              </div>
            </div>
          </div>

          {/*
            En la composición a sangre el objeto llega hasta donde va el texto, así que el
            subtítulo necesita un velo debajo o se lee sobre la interfaz. En las demás no hace
            falta y meterlo sería ensuciar.
          */}
          {cromo.composicion === "sangre" && (
            <div
              style={{
                position: "absolute", left: 0, right: 0, bottom: 0, height: 760,
                background: "linear-gradient(180deg, transparent 0%, rgba(6,6,9,0.82) 38%, #06060a 72%)",
              }}
            />
          )}

          {!subEnSoporte && (
            <div style={{ position: "absolute", ...lugar.sub }}>
              <div style={estiloSalida}>{elSubtitulo}</div>
            </div>
          )}

          {/*
            El pie de página de la composición apilada: una página maquetada no acaba en nada,
            acaba en un filete. Es además lo que quita el tercio de negro muerto que quedaba
            abajo en todos los reels.
          */}
          {cromo.composicion === "apilado" && (
            <div
              style={{
                position: "absolute", left: 96, right: 180, bottom: 232,
                display: "flex", alignItems: "center", gap: 20,
                fontFamily: piel.fuenteUI, fontSize: 26, color: PALETA.textoApagado,
              }}
            >
              <div style={{ flex: 1, height: 1, backgroundColor: `${PALETA.textoApagado}55` }} />
              <span>{String(tramo.i + 1).padStart(2, "0")}</span>
            </div>
          )}

          {/*
            El suelo. Las escenas flotaban sobre negro y el cuadro se leía como una
            diapositiva; nuestra propia guía (§3.5) dice "un solo mundo, nunca un fondo vacío".
            Una banda baja con el acento muy bajado basta para que el objeto se apoye en algo.
          */}
          <div
            style={{
              position: "absolute", left: 0, right: 0, bottom: 0, height: 620,
              background: `linear-gradient(180deg, transparent 0%, ${acento}07 40%, ${acento}12 78%, ${acento}1a 100%)`,
              pointerEvents: "none",
            }}
          />
        </>
      )}

      {enCierre && (
        <AbsoluteFill style={{ display: "flex", alignItems: "center", justifyContent: "center" }}>
          <TarjetaCierre
            tipo={plan.cierre}
            remate={props.remate ?? "El Socio consigue el cliente. Tú haces el trabajo."}
            acento={acento}
            vis={vis}
            piel={piel}
          />
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};

export const ReelSocio: React.FC<PropsSocio> = (props) => {
  const frame = useCurrentFrame();
  return <CuadroSocio frame={frame} {...props} />;
};

/**
 * Hoja de contacto: todas las escenas del reel en una sola imagen, en 25 s en vez de los
 * 13-20 min que cuesta un render en este Mac. Es donde se ve de un vistazo si una escena no
 * coincide con su frase o si dos reels están saliendo iguales.
 */
export const ContactoSocio: React.FC<PropsSocio> = (crudo) => {
  const props = resolver(crudo);
  const plan = props.plan ?? PLAN_POR_DEFECTO;
  const bloques = bloquesDe(props);
  const { tramos } = linea(bloques, plan.ritmo, tiemposDeVoz(props));
  const esc = 1 / 4;
  return (
    <AbsoluteFill
      style={{
        backgroundColor: "#000",
        display: "grid",
        gridTemplateColumns: "repeat(4, 270px)",
        gridAutoRows: "480px",
        alignContent: "flex-start",
      }}
    >
      {tramos.map((tr) => (
        <div key={tr.i} style={{ position: "relative", overflow: "hidden", outline: "2px solid #22222a" }}>
          {/*
            `transform: scale()` y no la propiedad `scale`: transform crea bloque contenedor
            para los `position: absolute` de dentro. Con la propiedad suelta, los AbsoluteFill
            del cuadro se anclaban a la CELDA (270 px) en vez de al lienzo de 1080, y la hoja
            salía recortada por la derecha.
          */}
          <div style={{ position: "absolute", width: 1080, height: 1920, transform: `scale(${esc})`, transformOrigin: "top left" }}>
            <CuadroSocio frame={Math.round((tr.inicio + (tr.fin - tr.inicio) * (crudo.instante ?? 0.78)) * FPS)} {...props} />
          </div>
        </div>
      ))}
    </AbsoluteFill>
  );
};

/** Alto de la hoja de contacto: solo las filas que hacen falta, sin medio lienzo en negro. */
export const altoContacto = (crudo: PropsSocio): number => {
  const p = resolver(crudo);
  return Math.max(480, Math.ceil(bloquesDe(p).length / 4) * 480);
};
