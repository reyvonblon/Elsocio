import { Composition } from "remotion";
import { PruebaSocio } from "./PruebaSocio";
import { PruebaPixel } from "./PruebaPixel";
import { ReelPixel, duracionCapitulo } from "./ReelPixel";
import { ReelLateral, duracionLateral } from "./ReelLateral";
import { ContactoLateral } from "./ContactoLateral";
import { ReelObjetos, ContactoObjetos, duracionObjetos } from "./ReelObjetos";
import { ReelSocio, ContactoSocio, duracionSocio, altoContacto } from "./ReelSocio";
import { PruebaCine } from "./PruebaCine";
import { GUION_DEMO } from "./socio/guiones";
import { ReelEscenaReal } from "./ReelEscenaReal";
import { HistoriaVertical, historiaVerticalSchema } from "./HistoriaVertical";
import { CarruselLaminas, carruselLaminasSchema, duracionCarrusel } from "./CarruselLaminas";
import { LogoFrase, logoFraseSchema } from "./LogoFrase";
import { LogoSaludo } from "./LogoSaludo";
import { ReelVertical, duracionEnFrames, reelVerticalSchema } from "./ReelVertical";
import { ReelMundo, duracionReelMundo, reelMundoSchema } from "./ReelMundo";
import { ReelAuto } from "./ReelAuto";
import { ReelSuspenso, duracionSuspenso } from "./ReelSuspenso";
import { SerieSocio, duracionSerieSocio, EPISODIO_PILOTO_01_PROPS } from "./SerieSocio";
import { duracionReel, reelSchema } from "./comun";

export const MyComposition = () => {
  return (
    <>
      <Composition
        id="SerieSocio"
        component={SerieSocio}
        durationInFrames={duracionSerieSocio(EPISODIO_PILOTO_01_PROPS)}
        fps={30}
        calculateMetadata={({ props }) => ({ durationInFrames: duracionSerieSocio(props) })}
        width={1080}
        height={1920}
        defaultProps={EPISODIO_PILOTO_01_PROPS}
      />
      <Composition
        id="LogoFrase"
        component={LogoFrase}
        durationInFrames={120}
        fps={30}
        width={1080}
        height={1350}
        schema={logoFraseSchema}
        defaultProps={{
          frase: "El taller te entregó algo distinto a lo que pediste. Otra vez.",
        }}
      />
      <Composition
        id="HistoriaVertical"
        component={HistoriaVertical}
        durationInFrames={30}
        fps={30}
        width={1080}
        height={1920}
        schema={historiaVerticalSchema}
        defaultProps={{
          gancho: "Tu inventario lleva semanas esperando una foto decente.",
          subtexto: "Cada lanzamiento se frena por coordinar estudio y modelos.",
          cierre: "Responde esta historia con tu caso",
          badge: "CATÁLOGO",
          tema: "oscuro" as const,
        }}
      />
      {/* Carrusel de Instagram: un frame = una lámina (generar_carrusel.sh). */}
      <Composition
        id="CarruselLaminas"
        component={CarruselLaminas}
        durationInFrames={duracionCarrusel({ laminas: new Array(5).fill("") })}
        fps={30}
        calculateMetadata={({ props }) => ({ durationInFrames: duracionCarrusel(props) })}
        width={1080}
        height={1350}
        schema={carruselLaminasSchema}
        defaultProps={{
          laminas: [
            "Tu taller no se equivoca. Le estás mandando audios.",
            "Cada colección arranca con notas de voz, fotos borrosas y medidas al ojo.",
            "El patronista adivina, la muestra sale mal y toca repetirla.",
            "Una ficha técnica clara cambia eso: medidas, materiales y costuras en un solo plano.",
            "Escríbenos tu caso por mensaje directo",
          ],
          badge: "CONFECCIÓN",
          tema: "oscuro" as const,
        }}
      />
      <Composition
        id="ReelVertical"
        component={ReelVertical}
        durationInFrames={duracionEnFrames(6)}
        fps={30}
        calculateMetadata={({ props }) => ({
          durationInFrames:
            props.duracionFrames && props.duracionFrames > 0
              ? props.duracionFrames
              : duracionEnFrames(props.bloques?.length ?? 6),
        })}
        width={1080}
        height={1920}
        schema={reelVerticalSchema}
        defaultProps={{
          gancho: "Dos talleres reciben la misma colección de ropa.",
          bloques: [
            "Uno recibe audios sueltos y fotos borrosas.",
            "El patronista adivina medidas y repite muestras.",
            "El otro recibe una ficha técnica exacta.",
            "Primero entregas tu idea y tus referencias.",
            "Nosotros armamos el plano técnico listo para corte.",
            "La producción sale bien desde la primera muestra.",
          ],
          nicho: "fichas-tecnicas-ropa",
          escena: "contraste" as const,
          etiquetas: ["A CIEGAS", "FICHA EXACTA", "ENTREGA CLARA", "APROBADO"],
          cierre: "Cuéntanos tu problema · link en bio",
        }}
      />
      {/* Composición que usa generar_video.sh: elige el formato (mundo / collage / duelo) por props.formato. */}
      <Composition
        id="EscenaReal"
        component={ReelEscenaReal}
        durationInFrames={duracionReel({ bloques: new Array(6).fill("") })}
        fps={30}
        width={1080}
        height={1920}
        calculateMetadata={({ props }) => ({ durationInFrames: duracionReel(props) })}
        defaultProps={{ gancho: "", bloques: [], cierre: "" } as never}
      />
      <Composition
        id="PruebaSocio"
        component={PruebaSocio}
        durationInFrames={300}
        fps={30}
        width={1080}
        height={1920}
      />
      {/* Reel en pixel art, formato capítulo. Capítulos: taller | obra | azotea. */}
      <Composition
        id="ReelPixel"
        component={ReelPixel}
        durationInFrames={duracionCapitulo({ capitulo: "taller" })}
        fps={30}
        calculateMetadata={({ props }) => ({ durationInFrames: duracionCapitulo(props) })}
        width={1080}
        height={1920}
        defaultProps={{ capitulo: "taller" }}
      />
      {/* EL FORMATO: pixel art de vista lateral por capas. Reemplaza al isométrico. */}
      <Composition
        id="ReelLateral"
        component={ReelLateral}
        durationInFrames={duracionLateral({ capitulo: "taller" })}
        fps={30}
        calculateMetadata={({ props }) => ({ durationInFrames: duracionLateral(props) })}
        width={1080}
        height={1920}
        defaultProps={{ capitulo: "taller" }}
      />
      {/* FORMATO "objeto en pantalla" (@algoncyx.labs). Sin personajes. */}
      {/*
        EL MOTOR NUEVO (2026-11-28). `ReelSocio` recibe el guion ya escrito en bloques
        [voz] -> [qué se ve] -> [animación] y un `plan` de seis ejes. Es lo que impide que
        dos reels sean el mismo video con otro nicho. `ReelObjetos` queda de referencia.
      */}
      <Composition
        id="ReelSocio"
        component={ReelSocio}
        durationInFrames={duracionSocio(GUION_DEMO)}
        fps={30}
        calculateMetadata={({ props }) => ({ durationInFrames: duracionSocio(props) })}
        width={1080}
        height={1920}
        defaultProps={GUION_DEMO}
      />
      {/*
        Banco de pruebas del modo cine: una sola pieza a pantalla completa, a 60 fps. Sirve
        para mirar el movimiento de camara sin renderizar un reel entero.
      */}
      <Composition
        id="PruebaCine"
        component={PruebaCine}
        durationInFrames={270}
        fps={60}
        width={1080}
        height={1920}
        defaultProps={{ pieza: "casa", vigor: 7, comparar: true }}
      />
      {/* Hoja de contacto del motor nuevo: todas las escenas en una imagen, 25 s en vez de 15 min. */}
      <Composition
        id="ContactoSocio"
        component={ContactoSocio}
        durationInFrames={1}
        fps={30}
        calculateMetadata={({ props }) => ({ height: altoContacto(props) })}
        width={1080}
        height={altoContacto({ clave: "b2b" })}
        defaultProps={{ clave: "b2b" }}
      />
      <Composition
        id="ReelObjetos"
        component={ReelObjetos}
        durationInFrames={duracionObjetos({ capitulo: "taller" })}
        fps={30}
        calculateMetadata={({ props }) => ({ durationInFrames: duracionObjetos(props) })}
        width={1080}
        height={1920}
        defaultProps={{ capitulo: "taller" }}
      />
      <Composition
        id="ContactoObjetos"
        component={ContactoObjetos}
        durationInFrames={1}
        fps={30}
        width={1080}
        height={1440}
        defaultProps={{ capitulo: "taller" }}
      />
      {/* Hoja de contacto: los 6 planos del capítulo en una imagen, para iterar sin renderizar. */}
      <Composition
        id="ContactoLateral"
        component={ContactoLateral}
        durationInFrames={1}
        fps={30}
        width={1080}
        height={1280}
        defaultProps={{ capitulo: "taller" }}
      />
      {/* Banco de pruebas del pixel art isométrico. Vistas: taller | cerca | parque. */}
      <Composition
        id="PruebaPixel"
        component={PruebaPixel}
        durationInFrames={1}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{ vista: "taller" as const, capitulo: 7 }}
      />
      <Composition
        id="Reel"
        component={ReelAuto}
        durationInFrames={duracionReel({ bloques: new Array(6).fill("") })}
        fps={30}
        calculateMetadata={({ props }) => ({ durationInFrames: duracionReel(props) })}
        width={1080}
        height={1920}
        schema={reelSchema}
        defaultProps={{
          formato: "collage",
          gancho: "Uno de estos dos talleres te va a arruinar la colección.",
          bloques: [
            "Uno recibe audios sueltos y fotos borrosas.",
            "El patronista adivina medidas y repite muestras.",
            "El lote llega y no es lo que pediste.",
            "El otro recibe una ficha técnica exacta.",
            "Las máquinas cosen sin adivinar nada.",
            "El lote sale igual a lo que pediste.",
          ],
          cierre: "No seas el Taller A. Sé el Taller B. Con El Socio, te lo solucionamos.",
          nicho: "fichas-tecnicas-ropa",
        }}
      />
      {/* Motor Mundo directo: mundo isométrico continuo + cámara que muestra lo que dice la voz. */}
      <Composition
        id="ReelMundo"
        component={ReelMundo}
        durationInFrames={duracionReelMundo({ bloques: new Array(6).fill("") })}
        fps={30}
        calculateMetadata={({ props }) => ({ durationInFrames: duracionReelMundo(props) })}
        width={1080}
        height={1920}
        schema={reelMundoSchema}
        defaultProps={{
          gancho: "Dos talleres reciben la misma colección.",
          bloques: [
            "Uno recibe audios sueltos y fotos borrosas.",
            "El patronista adivina medidas y repite muestras.",
            "El lote llega y no es lo que pediste.",
            "El otro recibe una ficha técnica exacta.",
            "Las máquinas cosen sin adivinar nada.",
            "El lote sale igual a lo que pediste.",
          ],
          cierre: "Cuéntanos tu problema",
          nicho: "fichas-tecnicas-ropa",
          etiquetas: ["A CIEGAS", "Ficha exacta", "Aprobado"],
        }}
      />
      <Composition
        id="LogoSaludo"
        component={LogoSaludo}
        durationInFrames={96}
        fps={30}
        width={1080}
        height={1080}
      />
      <Composition
        id="ReelSuspenso"
        component={ReelSuspenso}
        durationInFrames={duracionSuspenso({ capitulo: "cap02" })}
        fps={30}
        calculateMetadata={({ props }) => ({ durationInFrames: duracionSuspenso(props) })}
        width={1080}
        height={1920}
        defaultProps={{
          capitulo: "cap02",
          arroba: "@808.flix",
        }}
      />
    </>
  );
};
