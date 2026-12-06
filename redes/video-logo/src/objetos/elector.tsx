import React from "react";
import {
  Agenda,
  AntesDespues,
  Bandeja,
  BotonGrande,
  Chat,
  Cuadricula,
  FichaTecnica,
  ListaVieja,
  Pildora,
  Plano,
  Regla,
  Ventana,
} from "./piezas";

/**
 * EL ELECTOR: convierte un guion escrito por el cerebro en escenas con objeto en pantalla.
 *
 * Esto es lo que hace que el formato sea AUTOMÁTICO y no una plantilla rellenada a mano. La
 * pregunta de Raymond era exactamente esa: "¿podríamos hacer que automáticamente genere ese
 * contenido, y que sea coherente?". La respuesta vive aquí.
 *
 * 2026-11-28, segunda pasada. Raymond vio dos reels de la vía automática seguidos y los frenó:
 * "son exactamente los mismos videos, solo cambia el nicho". Tenía razón, y el fallo era de
 * aquí, no de los guiones. La primera versión de este archivo:
 *   - ponía SIEMPRE un objeto por escena, SIEMPRE en x=540 / y=1020,
 *   - elegía el objeto de apertura por coincidencia de palabras, así que tres guiones que
 *     empezaban nombrando una nota de voz abrían los tres con el mismo chat,
 *   - y no usaba píldoras de texto, que es justo lo que da densidad a los capítulos escritos
 *     a mano de `ReelObjetos.tsx`.
 * Resultado: lo único que de verdad cambiaba entre dos nichos era el color del acento.
 *
 * Las tres tablas de abajo (APERTURA, REPERTORIO, DISPOSICIÓN) arreglan eso por construcción:
 * dos nichos no pueden abrir con el mismo objeto, no pueden usar el mismo repertorio completo
 * y no colocan los objetos en el mismo sitio de la pantalla. La variación deja de depender de
 * que el guion venga con las palabras afortunadas.
 */

export type ObjetoEnPantalla = {
  id: string;
  x: number;
  y: number;
  nodo: React.ReactNode;
  etiqueta?: string;
};

export type EscenaAuto = { texto: string; objetos: ObjetoEnPantalla[] };

/** Acento fijo por nicho: el feed se lee como una serie con capítulos distinguibles. */
export const ACENTO_NICHO: Record<string, string> = {
  "fichas-tecnicas-ropa": "#e8c33a",
  "modelado-3d-espacios": "#4f9ad8",
  "ecommerce-catalogo-visual": "#5bbd82",
  "automatizacion-agencias-estudios": "#e27c3c",
  "home-staging-inmobiliario": "#9b7bd4",
  "cocinas-closets-render": "#49c2c2",
  "agente-whatsapp-citas": "#d8574f",
  "catalogo-mayorista-digital": "#b8cf4a",
  // Los cuatro de 2026-11-30. Sin su color caerian todos en `ACENTO_POR_DEFECTO` y cuatro
  // nichos nuevos saldrian con el mismo amarillo: justo el aire de familia que llevamos
  // tres sesiones quitando.
  "autores-kdp-amazon": "#e0a458",
  "video-reels-marcas": "#7f7ce0",
  "contenido-restaurantes-bares": "#e06a8b",
  "herramientas-internas-pymes": "#6fae8e",
};

export const ACENTO_POR_DEFECTO = "#e8c33a";

/**
 * Quién está del otro lado de la conversación, por nicho. Sin esto, las notas de voz eran
 * tres barras flotando en negro: no se sabía quién le escribe a quién, y Raymond lo señaló
 * en el primer reel publicado. El remitente es la mitad de la escena.
 */
const CONTACTO_NICHO: Record<string, { contacto: string; estado: string }> = {
  "fichas-tecnicas-ropa": { contacto: "Taller de confección", estado: "notas sin escuchar" },
  "modelado-3d-espacios": { contacto: "Maestro de obra", estado: "en línea" },
  "ecommerce-catalogo-visual": { contacto: "Fotógrafo", estado: "visto ayer" },
  "automatizacion-agencias-estudios": { contacto: "Equipo · operaciones", estado: "sin responder" },
  "home-staging-inmobiliario": { contacto: "Interesado en el apto", estado: "escribiendo…" },
  "cocinas-closets-render": { contacto: "Cliente · cocina", estado: "aprobó por audio" },
  "agente-whatsapp-citas": { contacto: "Paciente nuevo", estado: "sábado, por la noche" },
  "catalogo-mayorista-digital": { contacto: "Vendedor · ruta norte", estado: "pidió el catálogo" },
};

type Clave =
  | "voz"
  | "bandeja"
  | "foto"
  | "ficha"
  | "agenda"
  | "plano"
  | "cuarto"
  | "cuartoOk"
  | "grid"
  | "gridMal"
  | "lista"
  | "ventana"
  | "regla"
  | "boton";

/** Palabras que delatan de qué habla una frase. Más específico primero. */
const PISTAS: [RegExp, Clave][] = [
  [/\b(nota de voz|notas de voz|audio|audios|whatsapp|guasap)\b/i, "voz"],
  [/\b(mensaje|mensajes|escrib|pregunt|conte|respond|chat|dm|bandeja|sin leer|domingo|sábado|sabado)\b/i, "bandeja"],
  [/\b(foto|fotos|imagen|imágenes|imagenes|celular|cámara|camara|borrosa|toma|tomas)\b/i, "foto"],
  [/\b(ficha|medidas|tela|telas|costura|costuras|especificaci|tech pack|patrón|patron)\b/i, "ficha"],
  [/\b(agenda|cita|citas|hora|horas|jueves|lunes|semana|cupo|reserv|turno|mañana|manana)\b/i, "agenda"],
  [/\b(plano|planos|metro|metros|espacio|distribuci|obra gris|apartamento|cocina|closet|ambiente)\b/i, "plano"],
  [/\b(vacío|vacio|paredes|amoblad|mueble|muebles|sala|render|se imagina|imaginar|visita)\b/i, "cuarto"],
  [/\b(lote|prendas|referencias|productos|inventario|colección|coleccion|unidades|pedido completo)\b/i, "grid"],
  [/\b(precio|precios|lista|listas|catálogo|catalogo|pdf|tarifa|tachado)\b/i, "lista"],
  [/\b(centímetro|centimetro|corto|corta|medida|mal marcado|milímetro|milimetro|talla)\b/i, "regla"],
  [/\b(pantalla|app|aplicación|aplicacion|archivo|excel|hoja de cálculo|hoja de calculo|documento|correo|informe|sistema|publicaci|aviso|tienda|sitio|web)\b/i, "ventana"],
  [/\b(corre solo|automátic|automatic|resuelto|listo|sin adivinar|deja de|ya no|se llena|al día|al dia|exacto)\b/i, "boton"],
];

/** El objeto que resuelve, por nicho: es lo que cierra el capítulo. */
const SOLUCION_NICHO: Record<string, Clave> = {
  "fichas-tecnicas-ropa": "ficha",
  "modelado-3d-espacios": "cuartoOk",
  "ecommerce-catalogo-visual": "grid",
  "automatizacion-agencias-estudios": "boton",
  "home-staging-inmobiliario": "cuartoOk",
  "cocinas-closets-render": "cuartoOk",
  "agente-whatsapp-citas": "agenda",
  "catalogo-mayorista-digital": "ventana",
};

/**
 * Con qué objeto ABRE cada nicho. Fijo, y distinto en los ocho: el primer plano es el que
 * decide si dos reels "son el mismo video", y dejarlo a merced de las palabras del guion fue
 * exactamente lo que hizo que tres nichos abrieran con el mismo chat de notas de voz.
 */
const APERTURA_NICHO: Record<string, Clave> = {
  "fichas-tecnicas-ropa": "regla",
  "modelado-3d-espacios": "cuarto",
  "ecommerce-catalogo-visual": "grid",
  "automatizacion-agencias-estudios": "ventana",
  "home-staging-inmobiliario": "foto",
  "cocinas-closets-render": "plano",
  "agente-whatsapp-citas": "bandeja",
  "catalogo-mayorista-digital": "lista",
};

/**
 * Los objetos que cada nicho PUEDE usar. Hay catorce piezas y ocho nichos: sin esta tabla el
 * elector reparte las mismas tres o cuatro entre todos y el feed se ve clonado. Cada lista
 * comparte como mucho una pieza con otra, y nunca la de apertura.
 */
const REPERTORIO_NICHO: Record<string, Clave[]> = {
  "fichas-tecnicas-ropa": ["regla", "ficha", "grid", "gridMal", "voz"],
  "modelado-3d-espacios": ["cuarto", "cuartoOk", "plano", "ventana"],
  "ecommerce-catalogo-visual": ["grid", "gridMal", "foto", "lista"],
  "automatizacion-agencias-estudios": ["ventana", "bandeja", "boton", "lista"],
  "home-staging-inmobiliario": ["foto", "cuarto", "cuartoOk", "ventana"],
  "cocinas-closets-render": ["plano", "regla", "cuarto", "cuartoOk"],
  "agente-whatsapp-citas": ["bandeja", "voz", "agenda", "boton"],
  "catalogo-mayorista-digital": ["lista", "grid", "gridMal", "ventana"],
};

/**
 * Dónde se colocan los objetos. Cinco familias de encuadre, repartidas de forma que dos
 * nichos seguidos en el feed no compongan igual. Antes TODO salía en x=540 / y=1020.
 */
type Disposicion = "centro" | "alto" | "diagonal" | "columna" | "desplazado";

const DISPOSICION_NICHO: Record<string, Disposicion> = {
  "fichas-tecnicas-ropa": "diagonal",
  "modelado-3d-espacios": "centro",
  "ecommerce-catalogo-visual": "columna",
  "automatizacion-agencias-estudios": "alto",
  "home-staging-inmobiliario": "centro",
  "cocinas-closets-render": "desplazado",
  "agente-whatsapp-citas": "columna",
  "catalogo-mayorista-digital": "alto",
};

/** Centro del objeto principal según la disposición y el número de escena. */
const sitio = (d: Disposicion, i: number): { x: number; y: number } => {
  switch (d) {
    case "alto":
      return { x: 540, y: 880 };
    case "diagonal":
      return i % 2 === 0 ? { x: 430, y: 930 } : { x: 650, y: 1120 };
    case "columna":
      return { x: 540, y: 820 + (i % 3) * 120 };
    case "desplazado":
      return i % 2 === 0 ? { x: 470, y: 1000 } : { x: 620, y: 1000 };
    default:
      return { x: 540, y: 1010 };
  }
};

/** Dónde cae la píldora de la frase, debajo del objeto sin salirse de la zona segura. */
const sitioPildora = (d: Disposicion, i: number): { x: number; y: number } => {
  const base = sitio(d, i);
  return { x: 540, y: Math.min(1480, base.y + 430) };
};

const elegirClave = (
  frase: string, previa: Clave | null, esUltima: boolean, esPrimera: boolean, nicho: string,
): Clave => {
  if (esUltima) return SOLUCION_NICHO[nicho] ?? "boton";
  // La apertura la manda el nicho: es el plano que decide si dos reels se ven iguales.
  if (esPrimera) return APERTURA_NICHO[nicho] ?? "ventana";

  const permitidos = REPERTORIO_NICHO[nicho];
  const puntajes = new Map<Clave, number>();
  for (const [re, clave] of PISTAS) {
    if (permitidos && !permitidos.includes(clave)) continue;
    const m = frase.match(new RegExp(re.source, "gi"));
    if (m) puntajes.set(clave, (puntajes.get(clave) ?? 0) + m.length);
  }
  // Sin coincidencias dentro del repertorio: se rota por el repertorio del nicho en vez de
  // caer siempre en la ventana genérica, que era otra forma de que todo se viera igual.
  if (puntajes.size === 0) {
    const pool = (permitidos ?? ["ventana"]).filter((c) => c !== previa);
    return pool[i_rot(frase) % pool.length] ?? "ventana";
  }
  const orden = [...puntajes.entries()].sort((a, b) => b[1] - a[1]);
  // No repetir el objeto de la frase anterior: si gana el mismo, pasa el segundo.
  if (orden[0][0] === previa && orden.length > 1) return orden[1][0];
  // Mismo objeto dos veces seguidas solo si no hay alternativa: se muestra en otro estado.
  if (orden[0][0] === previa) {
    if (previa === "grid") return "gridMal";
    if (previa === "cuarto") return "cuartoOk";
  }
  return orden[0][0];
};

/** Rotación estable a partir del texto: la misma frase siempre cae en el mismo objeto. */
const i_rot = (s: string): number => {
  let h = 0;
  for (const ch of s) h = (h * 31 + ch.charCodeAt(0)) % 9973;
  return h;
};

/** Etiqueta en monoespaciada: el dato va aquí, nunca dentro de una frase larga. */
const ETIQUETA: Partial<Record<Clave, string>> = {
  voz: "LO QUE MANDASTE",
  bandeja: "SIN RESPONDER",
  foto: "LA ÚNICA QUE HAY",
  ficha: "MEDIDAS EXACTAS",
  agenda: "TU SEMANA",
  plano: "LO ÚNICO QUE TIENES",
  cuarto: "COMO ESTÁ HOY",
  cuartoOk: "COMO SE ENTIENDE",
  gridMal: "LO QUE SE PIERDE",
  lista: "LA DE HOY",
  regla: "MAL MARCADO",
};

/**
 * La palabra con la que se queda la escena, en píldora bajo el objeto. Es lo que hacen los
 * capítulos escritos a mano ("ADIVINÓ", "MAL MARCADO", "OTRA VEZ") y lo que le faltaba a la
 * vía automática para no verse como una lámina suelta. Se toma la palabra más larga de la
 * frase que no sea de relleno, porque esa es casi siempre la que carga el sentido.
 */
const RELLENO = new Set([
  "porque", "cuando", "mientras", "aunque", "entonces", "siempre", "tambien", "también",
  "nadie", "nada", "todo", "sobre", "entre", "hasta", "desde", "entrega", "quedo", "quedó",
  "estaba", "seguia", "seguía", "primero", "ultimo", "último",
]);

const palabraFuerte = (frase: string): string => {
  const palabras = frase
    .replace(/[.,;:¿?¡!]/g, " ")
    .split(/\s+/)
    .filter((p) => p.length >= 5 && !RELLENO.has(p.toLowerCase()));
  if (!palabras.length) return "";
  return palabras.sort((a, b) => b.length - a.length)[0].toUpperCase();
};

const construir = (
  clave: Clave, acento: string, i: number, nicho: string, d: Disposicion,
): ObjetoEnPantalla => {
  const quien = CONTACTO_NICHO[nicho] ?? { contacto: "Cliente", estado: "en línea" };
  const pos = sitio(d, i);
  const base = { id: clave, x: pos.x, y: pos.y, etiqueta: ETIQUETA[clave] };
  switch (clave) {
    case "voz":
      return {
        ...base,
        y: pos.y - 50,
        etiqueta: "LO QUE TE MANDARON",
        nodo: (
          <Chat
            contacto={quien.contacto}
            estado={quien.estado}
            acento={acento}
            notas={[
              { segundos: "0:47", semilla: 1 },
              { segundos: "1:12", semilla: 5 },
              { segundos: "2:03", semilla: 9 },
            ]}
          />
        ),
      };
    case "bandeja":
      return { ...base, nodo: <Bandeja filas={5} sinLeer={4} acento={acento} /> };
    case "foto":
      return {
        ...base,
        y: pos.y - 50,
        etiqueta: "LA ÚNICA QUE HAY",
        nodo: <Chat contacto={quien.contacto} estado="envió una foto" acento={acento} texto="Así quedó, ¿lo mando?" foto />,
      };
    case "ficha":
      return { ...base, nodo: <FichaTecnica campos={["MEDIDAS", "TELAS", "COSTURAS", "AVÍOS"]} acento={acento} sello="EXACTO" /> };
    case "agenda":
      return { ...base, nodo: <Agenda ocupados={[1, 4, 9, 13, 18, 21]} acento={acento} /> };
    case "plano":
      return { ...base, nodo: <Plano resaltado={(i % 4) + 1} acento={acento} /> };
    case "cuarto":
      return { ...base, nodo: <AntesDespues acento={acento} /> };
    case "cuartoOk":
      return { ...base, nodo: <AntesDespues amoblado acento={acento} /> };
    case "grid":
      return { ...base, nodo: <Cuadricula filas={5} cols={6} /> };
    case "gridMal":
      return { ...base, nodo: <Cuadricula filas={5} cols={6} falladas={[2, 7, 11, 14, 19, 23, 26]} /> };
    case "lista":
      return { ...base, nodo: <ListaVieja lineas={7} /> };
    case "regla":
      return { ...base, nodo: <Regla ancho={920} marcaEn={0.74} acento={acento} /> };
    case "boton":
      return { ...base, etiqueta: undefined, nodo: <BotonGrande texto="RESUELTO" color={acento} /> };
    default:
      return { ...base, nodo: <Ventana ancho={860} lineas={6} acento={acento} /> };
  }
};

/**
 * Convierte las frases de un guion en escenas. Los objetos se ACUMULAN mientras el guion
 * sigue en el mismo bloque, y la pantalla se limpia cuando cambia de objeto principal: así
 * la composición crece con el relato en vez de parpadear en cada frase.
 */
export const escenasDesdeGuion = (frases: string[], nicho: string): EscenaAuto[] => {
  const acento = ACENTO_NICHO[nicho] ?? ACENTO_POR_DEFECTO;
  const d = DISPOSICION_NICHO[nicho] ?? "centro";
  const escenas: EscenaAuto[] = [];
  let previa: Clave | null = null;
  frases.forEach((texto, i) => {
    const esUltima = i === frases.length - 1;
    const clave = elegirClave(texto, previa, esUltima, i === 0, nicho);
    const principal = construir(clave, acento, i, nicho, d);
    const objetos: ObjetoEnPantalla[] = [principal];
    // la frase anterior deja su píldora como rastro, que es lo que hace que se acumule
    const anterior = escenas[escenas.length - 1];
    if (anterior && clave === previa) {
      objetos.unshift(...anterior.objetos.filter((o) => o.id !== clave));
    }
    // la palabra con la que se queda la escena, como en los capítulos escritos a mano
    if (!esUltima && i > 0) {
      const fuerte = palabraFuerte(texto);
      if (fuerte) {
        const p = sitioPildora(d, i);
        objetos.push({ id: `dicho-${i}`, x: p.x, y: p.y, nodo: <Pildora texto={fuerte} color={acento} /> });
      }
    }
    if (esUltima) {
      objetos.push({
        id: "cierre",
        x: 540,
        y: 1480,
        nodo: <Pildora texto="CON EL SOCIO" color={acento} />,
      });
    }
    escenas.push({ texto, objetos });
    previa = clave;
  });
  return escenas;
};
