import React from "react";
import {
  Agenda,
  AntesDespues,
  Bandeja,
  BotonGrande,
  Chat,
  Cuadricula,
  FichaTecnica,
  FotoBorrosa,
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
 * Cómo funciona y por qué así:
 *  - Cada frase se mira contra una tabla de PISTAS y gana el objeto que más señales tiene.
 *    Es el mismo mecanismo que el campo `foco` de `ReelMundo`, pero apuntando a objetos de
 *    interfaz en vez de a muebles de una escena.
 *  - La última frase recibe el objeto de la SOLUCIÓN (la ficha, el catálogo al día, el botón),
 *    porque el cierre del guion siempre es lo que queda resuelto.
 *  - Nunca se repite el mismo objeto en dos frases seguidas, salvo que la frase pida
 *    explícitamente el mismo (ahí se muestra en otro estado: la cuadrícula con fallas, la
 *    agenda llena, el cuarto amoblado). Ese cambio de estado ES el relato.
 *  - Si una frase no engancha con nada, cae en la ventana genérica: no es lo ideal, pero nunca
 *    deja un cuadro vacío, que es lo que el checklist de `director-de-video.md` prohíbe.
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
};

export const ACENTO_POR_DEFECTO = "#e8c33a";

/**
 * Quién está del otro lado de la conversación, por nicho. Sin esto, las notas de voz eran
 * tres barras flotando en negro: no se sabía quién le escribe a quién, y Raymond lo señaló
 * en el primer reel publicado. El remitente es la mitad de la escena.
 */
const CONTACTO_NICHO: Record<string, { contacto: string; estado: string }> = {
  "fichas-tecnicas-ropa": { contacto: "Taller de confección", estado: "3 notas sin escuchar" },
  "modelado-3d-espacios": { contacto: "Maestro de obra", estado: "en línea" },
  "ecommerce-catalogo-visual": { contacto: "Fotógrafo", estado: "visto ayer" },
  "automatizacion-agencias-estudios": { contacto: "Equipo · operaciones", estado: "4 sin responder" },
  "home-staging-inmobiliario": { contacto: "Interesado en el apto", estado: "escribiendo…" },
  "cocinas-closets-render": { contacto: "Cliente · cocina", estado: "aprobó por audio" },
  "agente-whatsapp-citas": { contacto: "Paciente nuevo", estado: "sábado, 9:41 p. m." },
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

const elegirClave = (frase: string, previa: Clave | null, esUltima: boolean, nicho: string): Clave => {
  if (esUltima) return SOLUCION_NICHO[nicho] ?? "boton";
  const puntajes = new Map<Clave, number>();
  for (const [re, clave] of PISTAS) {
    const m = frase.match(new RegExp(re.source, "gi"));
    if (m) puntajes.set(clave, (puntajes.get(clave) ?? 0) + m.length);
  }
  if (puntajes.size === 0) return previa === "ventana" ? "bandeja" : "ventana";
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

const construir = (clave: Clave, acento: string, i: number, nicho: string): ObjetoEnPantalla => {
  const quien = CONTACTO_NICHO[nicho] ?? { contacto: "Cliente", estado: "en línea" };
  const base = { id: clave, x: 540, y: 1020, etiqueta: ETIQUETA[clave] };
  switch (clave) {
    case "voz":
      return {
        ...base,
        y: 970,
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
        y: 970,
        etiqueta: "LA ÚNICA QUE HAY",
        nodo: <Chat contacto={quien.contacto} estado="envió una foto" acento={acento} texto="Así quedó, ¿lo mando?" foto />,
      };
    case "ficha":
      return { ...base, y: 1000, nodo: <FichaTecnica campos={["MEDIDAS", "TELAS", "COSTURAS", "AVÍOS"]} acento={acento} sello="EXACTO" /> };
    case "agenda":
      return { ...base, nodo: <Agenda ocupados={[1, 4, 9, 13, 18, 21]} acento={acento} /> };
    case "plano":
      return { ...base, y: 1000, nodo: <Plano resaltado={(i % 4) + 1} acento={acento} /> };
    case "cuarto":
      return { ...base, y: 1000, nodo: <AntesDespues acento={acento} /> };
    case "cuartoOk":
      return { ...base, y: 1000, nodo: <AntesDespues amoblado acento={acento} /> };
    case "grid":
      return { ...base, nodo: <Cuadricula filas={5} cols={6} /> };
    case "gridMal":
      return { ...base, nodo: <Cuadricula filas={5} cols={6} falladas={[2, 7, 11, 14, 19, 23, 26]} /> };
    case "lista":
      return { ...base, y: 1000, nodo: <ListaVieja lineas={7} /> };
    case "regla":
      return { ...base, nodo: <Regla ancho={920} marcaEn={0.74} acento={acento} /> };
    case "boton":
      return { ...base, etiqueta: undefined, nodo: <BotonGrande texto="RESUELTO" color={acento} /> };
    default:
      return { ...base, y: 1000, nodo: <Ventana ancho={860} lineas={6} acento={acento} /> };
  }
};




/**
 * Convierte las frases de un guion en escenas. Los objetos se ACUMULAN mientras el guion
 * sigue en el mismo bloque, y la pantalla se limpia cuando cambia de objeto principal: así
 * la composición crece con el relato en vez de parpadear en cada frase.
 */
export const escenasDesdeGuion = (frases: string[], nicho: string): EscenaAuto[] => {
  const acento = ACENTO_NICHO[nicho] ?? ACENTO_POR_DEFECTO;
  const escenas: EscenaAuto[] = [];
  let previa: Clave | null = null;
  frases.forEach((texto, i) => {
    const clave = elegirClave(texto, previa, i === frases.length - 1, nicho);
    const principal = construir(clave, acento, i, nicho);
    const objetos: ObjetoEnPantalla[] = [principal];
    // la frase anterior deja su píldora como rastro, que es lo que hace que se acumule
    const anterior = escenas[escenas.length - 1];
    if (anterior && clave === previa) {
      objetos.unshift(...anterior.objetos.filter((o) => o.id !== clave));
    }
    if (i === frases.length - 1) {
      objetos.push({
        id: "cierre",
        x: 540,
        y: 1440,
        nodo: <Pildora texto="CON EL SOCIO" color={acento} />,
      });
    }
    escenas.push({ texto, objetos });
    previa = clave;
  });
  return escenas;
};
