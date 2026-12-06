/**
 * EL CONTRATO DEL REEL: [voz] -> [qué se ve] -> [animación].
 *
 * Por qué existe este archivo (2026-11-28, tercera pasada). Raymond: "todos los reels salen
 * iguales (solo cambia el nicho) y la animación no coincide con lo que dice la voz". Las dos
 * cosas tenían la misma causa y estaban en `objetos/elector.tsx`:
 *
 *   1. TODA la variación estaba indexada por nicho (`APERTURA_NICHO`, `REPERTORIO_NICHO`,
 *      `DISPOSICION_NICHO`, `ACENTO_NICHO`). Es decir: el único eje que podía cambiar entre
 *      dos reels era justo el que la regla dice que NO cuenta. Dos reels del mismo nicho eran
 *      idénticos; dos de nichos distintos eran el mismo video con otro color.
 *   2. El visual se ADIVINABA con expresiones regulares sobre la frase ya escrita. Por eso la
 *      frase "el pedido se cae ahí, no en el precio" sacaba una lista de precios: la palabra
 *      estaba, el sentido era el contrario. Y cuando no había coincidencia, el elector rotaba
 *      por el repertorio del nicho — un objeto elegido al azar sobre una frase cualquiera.
 *
 * Aquí la relación voz-imagen deja de ser una adivinanza: cada frase viaja con lo que se ve y
 * con cómo se mueve, escritas juntas. Si un bloque no tiene qué mostrar, no hay nada que
 * adivinar: hay que reescribir la frase. Y la variación deja de colgar del nicho — cuelga del
 * PLAN (`Plan`), que son los seis ejes de la skill `reel-del-socio`.
 */

// ------------------------------------------------------------------ los seis ejes + formato

/** Paso 1 de la skill: la biblioteca de formatos. El nicho NO es un formato. */
export const FORMATOS = [
  "comparativo",   // A vs B: dos negocios, un resultado distinto
  "primera",       // "yo": confesional, cercano
  "b2b",           // dueño/gerente, números y proceso, sobrio
  "caso",          // antes-después con métrica
  "mito",          // rompe una creencia y la reemplaza
  "demo",          // se ve El Socio trabajando
  "errores",       // lista rápida
  "pregunta",      // interpela directo, cierre abierto
] as const;

export const PUBLICOS = ["local", "empresa", "independiente"] as const;
export const ESTRUCTURAS = ["problema-solucion", "cronologica", "resultado-primero", "pregunta-respuesta", "comparacion"] as const;
export const NARRADORES = ["tercera", "primera", "segunda"] as const;
export const GANCHOS = ["numero", "pregunta", "confesion", "polemica", "en-accion"] as const;
/** Visual dominante: además de decidir qué se ve, decide el CROMO (marco, tipografía, dónde va el subtítulo). */
export const VISUALES = ["tipografia", "interfaz", "datos", "objeto", "partido", "zoom"] as const;
export const RITMOS = ["rapido", "medio", "pausado"] as const;
export const CIERRES = ["marca", "pregunta-flotando", "giro", "contraste", "resumen"] as const;

export type Formato = (typeof FORMATOS)[number];
export type Publico = (typeof PUBLICOS)[number];
export type Estructura = (typeof ESTRUCTURAS)[number];
export type Narrador = (typeof NARRADORES)[number];
export type TipoGancho = (typeof GANCHOS)[number];
export type Visual = (typeof VISUALES)[number];
export type Ritmo = (typeof RITMOS)[number];
export type TipoCierre = (typeof CIERRES)[number];

export type Plan = {
  formato: Formato;
  publico: Publico;
  estructura: Estructura;
  narrador: Narrador;
  gancho: TipoGancho;
  visual: Visual;
  ritmo: Ritmo;
  cierre: TipoCierre;
};

export const PLAN_POR_DEFECTO: Plan = {
  formato: "b2b",
  publico: "empresa",
  estructura: "problema-solucion",
  narrador: "tercera",
  gancho: "numero",
  visual: "datos",
  ritmo: "medio",
  cierre: "resumen",
};

/** Los seis ejes que cuentan para la regla "mínimo 3 cambian". El formato y el público no son ejes. */
export const EJES = ["estructura", "narrador", "gancho", "visual", "ritmo", "cierre"] as const;

/** Cuántos de los seis ejes cambian entre dos planes. La regla pide >= 3. */
export const ejesQueCambian = (a: Plan, b: Plan): number =>
  EJES.filter((e) => a[e] !== b[e]).length;

/** Firma del plan para `reels_log.md`. El nicho no entra: no es un eje. */
export const firmaPlan = (p: Plan): string =>
  [p.formato, p.publico, p.estructura, p.narrador, p.gancho, p.visual, p.ritmo, p.cierre].join("/");

// ------------------------------------------------------------------ qué se ve

/** Las piezas de `objetos/piezas.tsx` que se pueden pedir por nombre. */
export type PiezaId =
  | "ficha" | "agenda" | "plano" | "cuarto" | "cuartoOk" | "grid" | "gridMal"
  | "lista" | "regla" | "boton" | "ventana" | "foto" | "bandeja"
  /** La galería del celular: las fotos que el negocio ya tiene, cada una por su lado. */
  | "galeria" | "galeriaOk"
  /** El pedido escrito a mano, con una referencia tachada. */
  | "pedido"
  /**
   * LA MISMA COCINA, dibujada de dos maneras (`socio/croquis.tsx`). No son dos muebles
   * distintos: es el mismo alzado, uno tanteado a pulso (línea temblorosa, esquinas pasadas,
   * "más o menos así") y otro medido (cotas, ejes, cajetín). Es lo que hace visible la
   * diferencia entre los dos carpinteros, en vez de prometerla con la voz.
   */
  | "bocetoCocina" | "planoCocina"
  /**
   * Los objetos de los dos mejores casos del banco (`socio/producto.tsx`): el libro
   * publicado y la prenda de la que habla una ficha técnica. `libro` es uno; `libroSerie`
   * es EL MISMO cuatro veces —la misma faja y el mismo alto— que es como se cuenta "el
   * mismo libro en cuatro idiomas" sin decir que son cuatro libros distintos.
   *
   * La gorra y la camiseta van LISAS a propósito: el caso de VBLON puede decir su nombre y
   * tiene el diseño en su lista `prohibido`, así que el reel cuenta que la ficha existe,
   * nunca qué dice ni cómo es la prenda.
   */
  | "libro" | "libroSerie" | "gorra" | "prenda"
  /**
   * El nicho de video (`socio/rodaje.tsx`), que no tenía un solo objeto propio. `montaje` y
   * `montajeOk` son LA MISMA línea de tiempo —los mismos cinco clips, con los mismos
   * anchos— tirada y cuadrada: dos líneas distintas dirían "dos proyectos".
   */
  | "camara" | "claqueta" | "montaje" | "montajeOk" | "pantallaReel"
  /**
   * El nicho de restaurantes y bares (`socio/mesa.tsx`). `plato` y `platoOk` son EL MISMO
   * plato con LOS MISMOS tres elementos, servido a lo que salga y emplatado: lo que hace
   * ver por qué una foto se ve cara y la otra no, sin tener que decirlo.
   */
  | "plato" | "platoOk" | "mesaPuesta" | "taza" | "barra"
  /**
   * Los papeles de una pyme (`socio/oficina.tsx`). `carpetas` y `carpetasOk` son LAS MISMAS
   * cinco carpetas tiradas en un montón y puestas de pie con las pestañas escalonadas: no
   * son cinco malas y cinco buenas, son las que la empresa ya tiene.
   */
  | "carpetas" | "carpetasOk" | "archivador" | "tablero" | "caja"
  /**
   * Fondo de armario de sitios (`socio/lugares.tsx`), que no son de ningún nicho y sirven
   * para cualquiera. `local` y `localLleno` son EL MISMO local —mismo toldo, mismo
   * escaparate— un día sin nadie y un día con cola: "tu local, un martes".
   */
  | "casa" | "edificio" | "local" | "localLleno" | "mapaPunto"
  /**
   * El resto del fondo de armario (`socio/cosas.tsx`). `persona` es una figura que ESTÁ, sin
   * cara ni gesto: lo descartado en §20 fue el personaje que ACTÚA.
   */
  | "carro" | "perro" | "gato" | "telefono" | "reloj" | "persona"
  /**
   * PRUEBA DE ACABADO (`socio/acabado.tsx`), a propósito fuera de `scripts/reel_visual.py`:
   * existen para poder compararlas con la taza y la casa planas, el cerebro todavía no las
   * puede pedir.
   */
  | "tazaReal" | "casaReal"
  /** PRUEBA DE ILUSTRACIÓN A COLOR (`socio/color.tsx`), también fuera del cerebro. */
  | "tazaColor" | "casaColor"
  /** PRUEBA "CINE" (`socio/cine.tsx`): alto contraste, una luz y un solo cálido. Fuera del cerebro. */
  | "tazaCine" | "casaCine" | "localCine" | "localCineLleno";

export type MensajeChat = {
  de: "ellos" | "tu" | "socio";
  texto?: string;
  /** Nota de voz: duración visible, p.ej. "1:12". */
  audio?: string;
  foto?: boolean;
  /** Marca de hora pequeña bajo la burbuja. */
  hora?: string;
};

/**
 * Lo que se ve en pantalla durante una frase. Es una unión cerrada a propósito: si una frase
 * necesita algo que no está aquí, se agrega la vista — no se "aproxima" con otra.
 */
export type Ve =
  /** Tipografía cinética: la palabra ES la imagen. */
  | { k: "palabra"; texto: string; sub?: string; tachado?: string }
  /** Un número grande con su pie. `desde` lo hace contar hacia `valor`. */
  | { k: "dato"; valor: string; pie: string; desde?: string }
  /** Barras comparadas. `v` es 0..1. */
  | { k: "barras"; items: { et: string; v: number; marcado?: boolean; valor?: string }[]; pie?: string }
  /** Conversación real, con quién escribe y qué contesta. */
  | { k: "chat"; contacto: string; estado: string; mensajes: MensajeChat[]; escribiendo?: boolean }
  /** Bandeja de mensajes sin responder. */
  | { k: "bandeja"; filas: number; sinLeer: number; etiqueta?: string }
  /** Semana con huecos: `nuevos` son las casillas que se encienden en esta frase. */
  | { k: "agenda"; ocupados: number[]; nuevos?: number[]; etiqueta?: string }
  /**
   * Pantalla partida A | B. Cada lado puede llevar un OBJETO además del título: sin eso el
   * formato era dos columnas de texto, y Raymond lo dijo —"aparecen las cosas en palabras,
   * no en objetos; sería más dinámica la animación con los objetos".
   */
  | {
      k: "partido";
      a: { titulo: string; pie?: string; pieza?: PiezaId };
      b: { titulo: string; pie?: string; pieza?: PiezaId };
      gana?: "a" | "b";
    }
  /** Lista numerada que se va marcando. */
  | { k: "lista"; titulo?: string; items: string[]; marcado?: number }
  /** Una de las piezas dibujadas que ya existen. */
  | { k: "pieza"; id: PiezaId; etiqueta?: string }
  /** Sello/estampa de cierre. */
  | { k: "sello"; texto: string; pie?: string };

/**
 * Cómo entra y se comporta lo que se ve. Un verbo, no un efecto decorativo: `cuenta` solo
 * tiene sentido sobre un número, `tacha` sobre algo que se desmiente, `apila` sobre algo que
 * se acumula. Elegirlo es parte de escribir el bloque.
 */
export type Anim =
  | "entra"    // sube y aparece
  | "golpe"    // entra de un golpe, con impacto
  | "apila"    // los elementos aparecen uno a uno
  | "cuenta"   // el número sube hasta su valor
  | "barre"    // se descubre de izquierda a derecha
  | "tacha"    // se dibuja una línea encima
  | "empuja"   // acercamiento lento y continuo
  | "cae"      // entra desde arriba
  | "late"     // pulso sostenido
  | "escribe"  // se teclea letra a letra
  | "parte";   // se abre en dos

/** Un bloque del guion: exactamente lo que pide el Paso 4 de la skill. */
export type Bloque = {
  /** Lo que dice la voz. Es también lo que se locuta y lo que mide el tiempo del bloque. */
  voz: string;
  /** Qué se ve exactamente mientras suena esa frase. */
  ve: Ve;
  /** Cómo se mueve. */
  anim: Anim;
  /**
   * Palabra o trozo del subtítulo que va resaltado. Escrita a mano a propósito: el karaoke
   * anterior repartía el tiempo entre palabras por igual y acababa resaltando "en", "por",
   * "la" — se veía como un error, no como un énfasis.
   */
  marca?: string;
};

/** El guion completo tal como viaja en los props de Remotion. */
export type GuionReel = {
  plan: Plan;
  bloques: Bloque[];
  /** Lo que queda escrito en la tarjeta final. Nunca "link en bio". */
  remate: string;
  nicho?: string;
  numero?: number;
};
