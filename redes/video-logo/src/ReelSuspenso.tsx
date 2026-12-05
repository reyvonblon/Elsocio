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
import { FUENTE } from "./comun";

/**
 * Motor de historias interactivas de suspenso (estilo Reddit + @elige.tu.miedo).
 * Soporta múltiples capítulos vía `props.capitulo` ("cap01" | "cap02").
 */

export type TipoEscenaSuspenso =
  | "cabina"
  | "monitor_postit"
  | "postit_reglas"
  | "pasillo_apagon"
  | "puerta_golpes"
  | "telefono_regla"
  | "cabina_oscura"
  | "reloj_0217"
  | "cam4_static"
  | "cam4_abierta"
  | "telefono_timbre_1"
  | "telefono_timbre_3"
  | "pasillo_decision"
  // Cap 02: El depósito de $42,000 a las 2:14 AM
  | "iphone_deposito"
  | "reloj_0214"
  | "mensaje_oculto"
  | "mensaje_error"
  | "mensaje_amenaza"
  | "puerta_estafa"
  | "app_banco"
  | "timer_0900"
  | "ventana_mira"
  | "cam_carro_cctv"
  | "cam_carro_zoom"
  | "iphone_vibra"
  | "timer_0060"
  | "puerta_dilema"
  // Cap 02 Parte 2 (Opción B)
  | "b_apagon"
  | "b_captura_prueba"
  | "b_puerta_bajan"
  | "b_pasos_porche"
  | "b_911_responde"
  | "b_perilla_gira"
  | "b_mensaje_saben"
  | "b_sirenas_luces"
  | "b_corren_carro"
  | "b_policia_explica"
  | "b_trampa_revelada"
  | "b_cuenta_congelada"
  | "b_cierre_p2"
  // Cap 03: La caja oxidada del abuelo millonario
  | "caja_hook"
  | "cuidado_anos"
  | "burla_navidad"
  | "lectura_escrituras"
  | "entrega_caja"
  | "risas_salon"
  | "clausula_deuda"
  | "trampa_terreno"
  | "giro_llave"
  | "acciones_empresa"
  | "silencio_manejo"
  | "silencio_sala"
  | "dilema_contrato"
  // Cap 04: El despido del viernes y el contrato directo (historia cerrada)
  | "despido_hook"
  | "tres_anos_trabajo"
  | "jefe_roba_credito"
  | "salida_lluvia"
  | "secreto_confianza"
  | "llamada_cliente"
  | "verdad_directa"
  | "lunes_cancelacion"
  | "propuesta_agencia"
  | "decision_tomada"
  | "exjefe_rogando"
  | "bloqueo_final"
  | "remate_final"
  // Cap 05: Las dos velas (Birthday Girl)
  | "v_despertar"
  | "v_pastel_velas"
  | "v_guardar_dato"
  | "v_manos_raras"
  | "v_enfermera_calla"
  | "v_estallido"
  | "v_velas_71"
  | "v_remate_71"
  // Cap 06: La chaqueta de Bill (Confession)
  | "c_interrogatorio"
  | "c_guardar_bill"
  | "c_acusacion_bosque"
  | "c_chaqueta_sangre"
  | "c_confesion_roy"
  | "c_debajo_cama"
  | "c_grito_error"
  | "c_revelacion_bill"
  // Cap 07: El retraso de 15 minutos (Read The Reviews)
  | "r_camara_gato"
  | "r_guardar_resenas"
  | "r_alerta_noche"
  | "r_intruso_lente"
  | "r_cuarto_vacio"
  | "r_lee_resena"
  | "r_debajo_cama"
  | "r_yo_entrando"
  // Compartidos
  | "opcion_a"
  | "opcion_b"
  | "cierre_voto";

export type EscenaSuspenso = {
  texto: string;
  voz?: string;
  tipo: TipoEscenaSuspenso;
  imagen: string;
  zoom?: [number, number];
  origenZoom?: string;
};

export type PropsSuspenso = {
  capitulo?: string;
  arroba?: string;
  tituloPostIt?: string;
  reglasPostIt?: string[];
  opcionA?: string;
  opcionB?: string;
  tiempos?: number[];
};

const CAP_TURNO_NOCTURNO: EscenaSuspenso[] = [
  {
    texto: "Acepté cuidar una bodega de noche porque pagaban tres veces más de lo normal.",
    tipo: "cabina",
    imagen: "suspenso/cap01/cabina.jpg",
    zoom: [1.03, 1.11],
  },
  {
    texto: "El guardia anterior solo me dejó una nota amarilla en el monitor...",
    voz: "El guardia anterior solo me dejó una nota amarilla en el monitor.",
    tipo: "monitor_postit",
    imagen: "suspenso/cap01/monitor_postit.jpg",
    zoom: [1.02, 1.14],
  },
  {
    texto: "con tres reglas.",
    tipo: "postit_reglas",
    imagen: "suspenso/cap01/monitor_postit.jpg",
    zoom: [1.14, 1.18],
  },
  {
    texto: "Regla 1: a las 2:00 AM, apaga las luces del pasillo B y no mires la cámara cuatro.",
    voz: "Regla uno: a las dos de la mañana, apaga las luces del pasillo B y no mires la cámara cuatro.",
    tipo: "pasillo_apagon",
    imagen: "suspenso/cap01/pasillo.jpg",
    zoom: [1.04, 1.12],
  },
  {
    texto: "Regla 2: si tocan la puerta de carga después de las 3:00, no preguntes quién es.",
    voz: "Regla dos: si tocan la puerta de carga después de las tres, no preguntes quién es.",
    tipo: "puerta_golpes",
    imagen: "suspenso/cap01/puerta_cerrada.jpg",
    zoom: [1.03, 1.11],
  },
  {
    texto: "Regla 3: si el teléfono de recepción suena más de tres veces, desconéctalo.",
    tipo: "telefono_regla",
    imagen: "suspenso/cap01/telefono.jpg",
    zoom: [1.04, 1.12],
  },
  {
    texto: "Pensé que era una broma para asustar al nuevo.",
    tipo: "cabina_oscura",
    imagen: "suspenso/cap01/cabina.jpg",
    zoom: [1.1, 1.03],
  },
  {
    texto: "Hasta que dieron las 02:17 de la madrugada.",
    voz: "Hasta que dieron las dos y diecisiete de la madrugada.",
    tipo: "reloj_0217",
    imagen: "suspenso/cap01/cabina.jpg",
    zoom: [1.04, 1.09],
  },
  {
    texto: "La cámara cuatro se encendió sola.",
    tipo: "cam4_static",
    imagen: "suspenso/cap01/cam4.jpg",
    zoom: [1.02, 1.07],
  },
  {
    texto: "En el pasillo B no había nadie... pero la puerta de carga estaba abierta.",
    voz: "En el pasillo B no había nadie, pero la puerta de carga estaba abierta.",
    tipo: "cam4_abierta",
    imagen: "suspenso/cap01/cam4.jpg",
    zoom: [1.07, 1.18],
  },
  {
    texto: "Y justo en ese momento, el teléfono empezó a sonar.",
    tipo: "telefono_timbre_1",
    imagen: "suspenso/cap01/telefono.jpg",
    zoom: [1.03, 1.1],
  },
  {
    texto: "Uno... dos... tres timbres... y no paró.",
    voz: "Uno, dos, tres timbres, y no paró.",
    tipo: "telefono_timbre_3",
    imagen: "suspenso/cap01/telefono.jpg",
    zoom: [1.1, 1.19],
  },
  {
    texto: "Tengo el cable en la mano, pero escucho pasos en el pasillo B. ¿Qué hago?",
    voz: "Tengo el cable en la mano, pero escucho pasos en el pasillo B, qué hago?",
    tipo: "pasillo_decision",
    imagen: "suspenso/cap01/pasillo.jpg",
    zoom: [1.04, 1.11],
  },
  {
    texto: "Opción A: Desconecto el teléfono y me encierro en la cabina.",
    tipo: "opcion_a",
    imagen: "suspenso/cap01/pasillo.jpg",
    zoom: [1.11, 1.14],
  },
  {
    texto: "Opción B: Contesto la llamada para saber quién está afuera.",
    tipo: "opcion_b",
    imagen: "suspenso/cap01/pasillo.jpg",
    zoom: [1.14, 1.17],
  },
  {
    texto: "Comenta A o B. Lo que más se vote pasa en la parte dos.",
    voz: "Comenta A o B, lo que más se vote pasa en la parte dos.",
    tipo: "cierre_voto",
    imagen: "suspenso/cap01/pasillo.jpg",
    zoom: [1.17, 1.2],
  },
];

const CAP_DEPOSITO_42K: EscenaSuspenso[] = [
  {
    texto: "+$42,000 dólares en tu cuenta.",
    voz: "Cuarenta y dos mil dólares en tu cuenta.",
    tipo: "iphone_deposito",
    imagen: "suspenso/cap02/cama_alerta.jpg",
    zoom: [1.0, 1.18],
    origenZoom: "48% 62%",
  },
  {
    texto: "Son las 02:14 de la madrugada.",
    voz: "Son las dos y catorce de la madrugada.",
    tipo: "reloj_0214",
    imagen: "suspenso/cap02/reloj_mesa.jpg",
    zoom: [1.03, 1.22],
    origenZoom: "45% 58%",
  },
  {
    texto: "Tres minutos después, te llega un mensaje de un número oculto.",
    tipo: "mensaje_oculto",
    imagen: "suspenso/cap02/cama_susto.jpg",
    zoom: [1.03, 1.16],
    origenZoom: "44% 44%",
  },
  {
    texto: "Fue un error. Tienes diez minutos.",
    voz: "Fue un error, tienes diez minutos.",
    tipo: "mensaje_error",
    imagen: "suspenso/cap02/cama_susto.jpg",
    zoom: [1.06, 1.14],
    origenZoom: "45% 48%",
  },
  {
    texto: "Devuelve todo el dinero ya... o entramos por ti.",
    voz: "Devuelve todo el dinero ya, o entramos por ti.",
    tipo: "mensaje_amenaza",
    imagen: "suspenso/cap02/puerta_sombra.jpg",
    zoom: [1.03, 1.18],
    origenZoom: "50% 42%",
  },
  {
    texto: "Piensas que es una estafa.",
    tipo: "puerta_estafa",
    imagen: "suspenso/cap02/puerta.jpg",
    zoom: [1.03, 1.13],
    origenZoom: "50% 45%",
  },
  {
    texto: "Hasta que abres el banco... y el dinero es real.",
    voz: "Hasta que abres el banco, y el dinero es real.",
    tipo: "app_banco",
    imagen: "suspenso/cap02/cama_alerta.jpg",
    zoom: [1.04, 1.12],
    origenZoom: "48% 60%",
  },
  {
    texto: "Nueve minutos.",
    tipo: "timer_0900",
    imagen: "suspenso/cap02/cama_susto.jpg",
    zoom: [1.06, 1.16],
    origenZoom: "44% 42%",
  },
  {
    texto: "Miras por la ventana de tu sala.",
    tipo: "ventana_mira",
    imagen: "suspenso/cap02/ventana.jpg",
    zoom: [1.04, 1.24],
    origenZoom: "50% 46%",
  },
  {
    texto: "Y en la cámara de la puerta ves un carro negro apagado.",
    tipo: "cam_carro_cctv",
    imagen: "suspenso/cap02/cam_carro.jpg",
    zoom: [1.02, 1.12],
    origenZoom: "66% 49%",
  },
  {
    texto: "Con dos personas adentro mirando hacia tu casa.",
    tipo: "cam_carro_zoom",
    imagen: "suspenso/cap02/cam_carro.jpg",
    zoom: [1.38, 2.15],
    origenZoom: "67% 49%",
  },
  {
    texto: "Tu celular vuelve a vibrar.",
    tipo: "iphone_vibra",
    imagen: "suspenso/cap02/cama_susto.jpg",
    zoom: [1.05, 1.14],
    origenZoom: "45% 44%",
  },
  {
    texto: "Quedan 60 segundos.",
    voz: "Quedan sesenta segundos.",
    tipo: "timer_0060",
    imagen: "suspenso/cap02/puerta_sombra.jpg",
    zoom: [1.08, 1.2],
    origenZoom: "50% 42%",
  },
  {
    texto: "Tienes el botón de transferir listo. ¿Qué haces?",
    voz: "Tienes el botón de transferir listo, qué haces?",
    tipo: "puerta_dilema",
    imagen: "suspenso/cap02/puerta_sombra.jpg",
    zoom: [1.05, 1.16],
    origenZoom: "50% 42%",
  },
  {
    texto: "Opción A: Devuelves los $42,000 ya mismo para que se vayan.",
    voz: "Opción A: devuelves los cuarenta y dos mil ya mismo para que se vayan.",
    tipo: "opcion_a",
    imagen: "suspenso/cap02/puerta_sombra.jpg",
    zoom: [1.12, 1.16],
    origenZoom: "50% 42%",
  },
  {
    texto: "Opción B: Apagas todo, llamas al 911 y guardas la prueba.",
    voz: "Opción B: apagas todo, llamas al nueve once y guardas la prueba.",
    tipo: "opcion_b",
    imagen: "suspenso/cap02/puerta_sombra.jpg",
    zoom: [1.16, 1.2],
    origenZoom: "50% 42%",
  },
  {
    texto: "Comenta A o B. Lo que más se vote pasa en la parte dos.",
    voz: "Comenta A o B, lo que más se vote pasa en la parte dos.",
    tipo: "cierre_voto",
    imagen: "suspenso/cap02/puerta_sombra.jpg",
    zoom: [1.2, 1.24],
    origenZoom: "50% 42%",
  },
];

const CAP_DEPOSITO_42K_P2: EscenaSuspenso[] = [
  {
    texto: "Elegiste la B. Apagas todo y llamas al 911 en silencio.",
    voz: "Elegiste la B, apagas todo y llamas al nueve once en silencio.",
    tipo: "b_apagon",
    imagen: "suspenso/cap02/cama_susto.jpg",
    zoom: [1.03, 1.15],
    origenZoom: "44% 44%",
  },
  {
    texto: "Mientras esperas en línea, guardas captura del depósito y del número oculto.",
    voz: "Mientras esperas en línea, guardas captura del depósito y del número oculto.",
    tipo: "b_captura_prueba",
    imagen: "suspenso/cap02/cama_alerta.jpg",
    zoom: [1.04, 1.16],
    origenZoom: "48% 60%",
  },
  {
    texto: "Por la cámara ves que las dos puertas del carro negro se abren.",
    voz: "Por la cámara ves que las dos puertas del carro negro se abren.",
    tipo: "b_puerta_bajan",
    imagen: "suspenso/cap02/cam_carro.jpg",
    zoom: [1.25, 1.75],
    origenZoom: "67% 49%",
  },
  {
    texto: "Caminan directo hacia tu puerta... sin linternas.",
    voz: "Caminan directo hacia tu puerta, sin linternas.",
    tipo: "b_pasos_porche",
    imagen: "suspenso/cap02/puerta_sombra.jpg",
    zoom: [1.03, 1.18],
    origenZoom: "50% 42%",
  },
  {
    texto: "La operadora te susurra: no te muevas, hay una patrulla a dos cuadras.",
    voz: "La operadora te susurra: no te muevas, hay una patrulla a dos cuadras.",
    tipo: "b_911_responde",
    imagen: "suspenso/cap02/cama_susto.jpg",
    zoom: [1.05, 1.15],
    origenZoom: "45% 44%",
  },
  {
    texto: "En ese segundo, alguien gira la perilla de tu entrada.",
    voz: "En ese segundo, alguien gira la perilla de tu entrada.",
    tipo: "b_perilla_gira",
    imagen: "suspenso/cap02/puerta.jpg",
    zoom: [1.05, 1.22],
    origenZoom: "72% 55%",
  },
  {
    texto: "Tu pantalla se enciende sola: Sabemos que llamaste. Ya es tarde.",
    voz: "Tu pantalla se enciende sola: sabemos que llamaste, ya es tarde.",
    tipo: "b_mensaje_saben",
    imagen: "suspenso/cap02/puerta_sombra.jpg",
    zoom: [1.08, 1.2],
    origenZoom: "50% 42%",
  },
  {
    texto: "Cinco segundos después, luces azules y rojas iluminan toda la calle.",
    voz: "Cinco segundos después, luces azules y rojas iluminan toda la calle.",
    tipo: "b_sirenas_luces",
    imagen: "suspenso/cap02/ventana.jpg",
    zoom: [1.04, 1.18],
    origenZoom: "50% 46%",
  },
  {
    texto: "Los dos tipos corren al carro, pero la patrulla les cierra el paso.",
    voz: "Los dos tipos corren al carro, pero la patrulla les cierra el paso.",
    tipo: "b_corren_carro",
    imagen: "suspenso/cap02/cam_carro.jpg",
    zoom: [1.14, 1.03],
    origenZoom: "60% 50%",
  },
  {
    texto: "El oficial revisa tus capturas y te revela algo que te hiela la sangre.",
    voz: "El oficial revisa tus capturas y te revela algo que te hiela la sangre.",
    tipo: "b_policia_explica",
    imagen: "suspenso/cap02/puerta.jpg",
    zoom: [1.02, 1.12],
    origenZoom: "50% 45%",
  },
  {
    texto: "No era un error. Te usaron de cuenta puente para lavar dinero robado.",
    voz: "No era un error, te usaron de cuenta puente para lavar dinero robado.",
    tipo: "b_trampa_revelada",
    imagen: "suspenso/cap02/cama_alerta.jpg",
    zoom: [1.04, 1.16],
    origenZoom: "48% 60%",
  },
  {
    texto: "Si hubieras elegido la A y transferido, hoy estarías detenido como cómplice.",
    voz: "Si hubieras elegido la A y transferido, hoy estarías detenido como cómplice.",
    tipo: "b_cuenta_congelada",
    imagen: "suspenso/cap02/cama_susto.jpg",
    zoom: [1.06, 1.16],
    origenZoom: "45% 44%",
  },
  {
    texto: "La prueba que guardaste los delató. A veces no ceder al miedo te salva.",
    voz: "La prueba que guardaste los delató, a veces no ceder al miedo te salva.",
    tipo: "b_cierre_p2",
    imagen: "suspenso/cap02/ventana.jpg",
    zoom: [1.02, 1.14],
    origenZoom: "50% 48%",
  },
];

const CAP_HERENCIA_CAJA: EscenaSuspenso[] = [
  {
    texto: "Mis tíos se rieron cuando mi abuelo millonario solo me dejó una caja oxidada.",
    voz: "Mis tíos se rieron cuando mi abuelo millonario solo me dejó una caja oxidada.",
    tipo: "caja_hook",
    imagen: "suspenso/cap03/caja_oxidada_llave.jpg",
    zoom: [1.24, 1.36],
    origenZoom: "50% 50%",
  },
  {
    texto: "Por 4 años solo yo lo cuidé y viví con él.",
    voz: "Por cuatro años solo yo lo cuidé y viví con él.",
    tipo: "cuidado_anos",
    imagen: "suspenso/cap03/hospital_cuidado.jpg",
    zoom: [1.03, 1.15],
    origenZoom: "55% 52%",
  },
  {
    texto: "Ellos solo iban por plata y se burlaban de mi ropa.",
    voz: "Ellos solo iban por plata y se burlaban de mi ropa.",
    tipo: "burla_navidad",
    imagen: "suspenso/cap03/tios_burla.jpg",
    zoom: [1.04, 1.17],
    origenZoom: "50% 56%",
  },
  {
    texto: "Al morir, les dejaron la mansión y los locales.",
    voz: "Al morir, les dejaron la mansión y los locales.",
    tipo: "lectura_escrituras",
    imagen: "suspenso/cap03/lectura_testamento.jpg",
    zoom: [1.02, 1.15],
    origenZoom: "54% 52%",
  },
  {
    texto: "A mí me dieron esa caja con un llavero y un sobre.",
    voz: "A mí me dieron esa caja con un llavero y un sobre.",
    tipo: "entrega_caja",
    imagen: "suspenso/cap03/caja_oxidada_llave.jpg",
    zoom: [1.26, 1.4],
    origenZoom: "50% 50%",
  },
  {
    texto: "Frente a sus burlas, abrí el sobre.",
    voz: "Frente a sus burlas, abrí el sobre.",
    tipo: "risas_salon",
    imagen: "suspenso/cap03/tios_burla.jpg",
    zoom: [1.14, 1.26],
    origenZoom: "50% 55%",
  },
  {
    texto: "Sus propiedades tenían deuda fiscal impagable y embargo.",
    voz: "Sus propiedades tenían deuda fiscal impagable y embargo.",
    tipo: "clausula_deuda",
    imagen: "suspenso/cap03/escritura_embargo.jpg",
    zoom: [1.03, 1.17],
    origenZoom: "46% 54%",
  },
  {
    texto: "Sin mi terreno central sus locales no valían nada.",
    voz: "Sin mi terreno central sus locales no valían nada.",
    tipo: "trampa_terreno",
    imagen: "suspenso/cap03/escritura_embargo.jpg",
    zoom: [1.15, 1.27],
    origenZoom: "42% 60%",
  },
  {
    texto: "Pero mi llave abría la bóveda privada del banco.",
    voz: "Pero mi llave abría la bóveda privada del banco.",
    tipo: "giro_llave",
    imagen: "suspenso/cap03/caja_oxidada_llave.jpg",
    zoom: [1.3, 1.46],
    origenZoom: "43% 51%",
  },
  {
    texto: "Adentro estaba el terreno y el 80% del negocio.",
    voz: "Adentro estaba el terreno y el ochenta por ciento del negocio.",
    tipo: "acciones_empresa",
    imagen: "suspenso/cap03/boveda_acciones.jpg",
    zoom: [1.03, 1.18],
    origenZoom: "48% 54%",
  },
  {
    texto: "Además, yo ya manejaba la empresa en silencio.",
    voz: "Además, yo ya manejaba la empresa en silencio.",
    tipo: "silencio_manejo",
    imagen: "suspenso/cap03/boveda_acciones.jpg",
    zoom: [1.18, 1.07],
    origenZoom: "50% 54%",
  },
  {
    texto: "Las risas murieron en seco y me rogaron un rescate.",
    voz: "Las risas murieron en seco y me rogaron un rescate.",
    tipo: "silencio_sala",
    imagen: "suspenso/cap03/mansion_noche.jpg",
    zoom: [1.02, 1.14],
    origenZoom: "50% 50%",
  },
  {
    texto: "Tengo la orden lista. ¿Qué hago?",
    voz: "Tengo la orden lista, qué hago?",
    tipo: "dilema_contrato",
    imagen: "suspenso/cap03/mansion_noche.jpg",
    zoom: [1.14, 1.22],
    origenZoom: "50% 48%",
  },
  {
    texto: "Opción A: Ejecuto el embargo hoy y pierden todo.",
    voz: "Opción A: ejecuto el embargo hoy y pierden todo.",
    tipo: "opcion_a",
    imagen: "suspenso/cap03/mansion_noche.jpg",
    zoom: [1.22, 1.25],
    origenZoom: "50% 48%",
  },
  {
    texto: "Opción B: Me pagan alquiler y trabajan para mí.",
    voz: "Opción B: me pagan alquiler y trabajan para mí.",
    tipo: "opcion_b",
    imagen: "suspenso/cap03/mansion_noche.jpg",
    zoom: [1.25, 1.28],
    origenZoom: "50% 48%",
  },
  {
    texto: "Comenta A o B. Lo que más se vote pasa en la parte dos.",
    voz: "Comenta A o B, lo que más se vote pasa en la parte dos.",
    tipo: "cierre_voto",
    imagen: "suspenso/cap03/mansion_noche.jpg",
    zoom: [1.28, 1.32],
    origenZoom: "50% 48%",
  },
];

const CAP_DESPIDO_CONTRATO: EscenaSuspenso[] = [
  {
    texto: "Mi jefe me despidió el viernes frente a todos para quedarse con mi comisión.",
    voz: "Mi jefe me despidió el viernes frente a todos para quedarse con mi comisión.",
    tipo: "despido_hook",
    imagen: "suspenso/cap04/caja_oficina.jpg",
    zoom: [1.03, 1.16],
    origenZoom: "52% 62%",
  },
  {
    texto: "Llevaba 3 años levantando la cuenta más grande hasta medianoche.",
    voz: "Llevaba tres años levantando la cuenta más grande hasta medianoche.",
    tipo: "tres_anos_trabajo",
    imagen: "suspenso/cap04/caja_oficina.jpg",
    zoom: [1.26, 1.38],
    origenZoom: "34% 52%",
  },
  {
    texto: "Presentó mi trabajo como suyo y me dijo que yo sobraba.",
    voz: "Presentó mi trabajo como suyo y me dijo que yo sobraba.",
    tipo: "jefe_roba_credito",
    imagen: "suspenso/cap04/jefe_arrogante.jpg",
    zoom: [1.03, 1.16],
    origenZoom: "50% 42%",
  },
  {
    texto: "No peleé, agarré mi caja y salí bajo la lluvia.",
    voz: "No peleé, agarré mi caja y salí bajo la lluvia.",
    tipo: "salida_lluvia",
    imagen: "suspenso/cap04/salida_lluvia.jpg",
    zoom: [1.02, 1.14],
    origenZoom: "50% 56%",
  },
  {
    texto: "Pero él olvidó que el cliente estrella solo confiaba en mí.",
    voz: "Pero él olvidó que el cliente estrella solo confiaba en mí.",
    tipo: "secreto_confianza",
    imagen: "suspenso/cap04/salida_lluvia.jpg",
    zoom: [1.14, 1.26],
    origenZoom: "54% 48%",
  },
  {
    texto: "Esa noche me llamó el director preguntando por qué no estaba.",
    voz: "Esa noche me llamó el director preguntando por qué no estaba.",
    tipo: "llamada_cliente",
    imagen: "suspenso/cap04/celular_llamada.jpg",
    zoom: [1.04, 1.17],
    origenZoom: "46% 56%",
  },
  {
    texto: "Le conté la verdad sin filtros y colgué.",
    voz: "Le conté la verdad sin filtros y colgué.",
    tipo: "verdad_directa",
    imagen: "suspenso/cap04/celular_llamada.jpg",
    zoom: [1.17, 1.28],
    origenZoom: "46% 54%",
  },
  {
    texto: "El lunes a primera hora cancelaron el contrato de millones con él.",
    voz: "El lunes a primera hora cancelaron el contrato de millones con él.",
    tipo: "lunes_cancelacion",
    imagen: "suspenso/cap04/jefe_arrogante.jpg",
    zoom: [1.16, 1.3],
    origenZoom: "50% 40%",
  },
  {
    texto: "Y me llamaron a mí para firmar directo con mi propia empresa.",
    voz: "Y me llamaron a mí para firmar directo con mi propia empresa.",
    tipo: "propuesta_agencia",
    imagen: "suspenso/cap04/contrato_dorado.jpg",
    zoom: [1.02, 1.16],
    origenZoom: "46% 54%",
  },
  {
    texto: "Firmé sin pensarlo esa misma tarde.",
    voz: "Firmé sin pensarlo esa misma tarde.",
    tipo: "decision_tomada",
    imagen: "suspenso/cap04/contrato_dorado.jpg",
    zoom: [1.16, 1.28],
    origenZoom: "52% 58%",
  },
  {
    texto: "Cuando mi exjefe me llamó rogando que volviera, le mandé la foto del contrato.",
    voz: "Cuando mi exjefe me llamó rogando que volviera, le mandé la foto del contrato.",
    tipo: "exjefe_rogando",
    imagen: "suspenso/cap04/celular_llamada.jpg",
    zoom: [1.18, 1.3],
    origenZoom: "46% 52%",
  },
  {
    texto: "Y bloqueé su número para siempre.",
    voz: "Y bloqueé su número para siempre.",
    tipo: "bloqueo_final",
    imagen: "suspenso/cap04/celular_llamada.jpg",
    zoom: [1.3, 1.4],
    origenZoom: "46% 50%",
  },
  {
    texto: "Cuando el que produce se va, el que gritaba se queda solo.",
    voz: "Cuando el que produce se va, el que gritaba se queda solo.",
    tipo: "remate_final",
    imagen: "suspenso/cap04/nueva_oficina.jpg",
    zoom: [1.02, 1.14],
    origenZoom: "52% 48%",
  },
];

const CAP_LAS_DOS_VELAS: EscenaSuspenso[] = [
  {
    texto: "Desperté en una clínica pensando que mis papás me habían internado.",
    voz: "Desperté en una clínica pensando que mis papás me habían internado.",
    tipo: "v_despertar",
    imagen: "suspenso/cap05/habitacion_blanca.jpg",
    zoom: [1.02, 1.12],
    origenZoom: "50% 45%",
  },
  {
    texto: "La enfermera me llevó al comedor y me sacó un pastel con dos velas: un 1 y un 7.",
    voz: "La enfermera me llevó al comedor y me sacó un pastel con dos velas, un uno y un siete.",
    tipo: "v_pastel_velas",
    imagen: "suspenso/cap05/pastel_velas.jpg",
    zoom: [1.04, 1.16],
    origenZoom: "50% 52%",
  },
  {
    texto: "Guárdate esos dos números en la cabeza, porque ahorita cobran sentido.",
    voz: "Guárdate esos dos números en la cabeza, porque ahorita cobran sentido.",
    tipo: "v_guardar_dato",
    imagen: "suspenso/cap05/pastel_velas.jpg",
    zoom: [1.16, 1.28],
    origenZoom: "50% 42%",
  },
  {
    texto: "Me las guardé en el bolsillo, y le pregunté cuándo vendrían mis papás a verme.",
    voz: "Me las guardé en el bolsillo, y le pregunté cuándo vendrían mis papás a verme.",
    tipo: "v_enfermera_calla",
    imagen: "suspenso/cap05/enfermera_mirada.jpg",
    zoom: [1.03, 1.14],
    origenZoom: "50% 45%",
  },
  {
    texto: "No me contestó, solo bajó la mirada y siguió caminando.",
    voz: "No me contestó, solo bajó la mirada y siguió caminando.",
    tipo: "v_enfermera_calla",
    imagen: "suspenso/cap05/enfermera_mirada.jpg",
    zoom: [1.14, 1.24],
    origenZoom: "50% 42%",
  },
  {
    texto: "Ya en mi cama me miré las manos y noté la piel arrugada, como si las pastillas me estuvieran dañando.",
    voz: "Ya en mi cama me miré las manos y noté la piel arrugada, como si las pastillas me estuvieran dañando.",
    tipo: "v_manos_raras",
    imagen: "suspenso/cap05/manos_arrugadas.jpg",
    zoom: [1.04, 1.18],
    origenZoom: "50% 55%",
  },
  {
    texto: "Cuando volvió la enfermera exploté, saqué las velas y se las puse en la cara.",
    voz: "Cuando volvió la enfermera exploté, saqué las velas y se las puse en la cara.",
    tipo: "v_estallido",
    imagen: "suspenso/cap05/enfermera_mirada.jpg",
    zoom: [1.12, 1.25],
    origenZoom: "48% 46%",
  },
  {
    texto: "¡Mire, un 1 y un 7! Tengo 17 años, ¿por qué tengo estas manos?",
    voz: "Mire, un uno y un siete, tengo diecisiete años, por qué tengo estas manos?",
    tipo: "v_estallido",
    imagen: "suspenso/cap05/manos_arrugadas.jpg",
    zoom: [1.18, 1.3],
    origenZoom: "50% 52%",
  },
  {
    texto: "Ella me tomó las velas con calma, las cambió de orden y me dijo la verdad.",
    voz: "Ella me tomó las velas con calma, las cambió de orden, y me dijo la verdad.",
    tipo: "v_velas_71",
    imagen: "suspenso/cap05/velas_71.jpg",
    zoom: [1.05, 1.18],
    origenZoom: "50% 48%",
  },
  {
    texto: "Robin, no es 17. Es 7 y 1: tienes 71 años.",
    voz: "Robin, no es diecisiete, es siete y uno, tienes setenta y un años.",
    tipo: "v_remate_71",
    imagen: "suspenso/cap05/velas_71.jpg",
    zoom: [1.18, 1.3],
    origenZoom: "50% 45%",
  },
];

const CAP_CHAQUETA_BILL: EscenaSuspenso[] = [
  {
    texto: "Estás nervioso, Roy. Respira, esto va a ser rápido.",
    voz: "Estás nervioso, Roy, respira, esto va a ser rápido.",
    tipo: "c_interrogatorio",
    imagen: "suspenso/cap06/sala_mesa.jpg",
    zoom: [1.03, 1.13],
    origenZoom: "50% 46%",
  },
  {
    texto: "Vives con tu mamá y con tu hermano mayor, Bill. Guárdate ese nombre.",
    voz: "Vives con tu mamá y con tu hermano mayor, Bill, guárdate ese nombre.",
    tipo: "c_guardar_bill",
    imagen: "suspenso/cap06/sala_mesa.jpg",
    zoom: [1.13, 1.24],
    origenZoom: "50% 44%",
  },
  {
    texto: "A Bill lo acusan de algo grave con esa niña en el bosque.",
    voz: "A Bill lo acusan de algo grave con esa niña en el bosque.",
    tipo: "c_acusacion_bosque",
    imagen: "suspenso/cap06/bosque_noche.jpg",
    zoom: [1.03, 1.14],
    origenZoom: "50% 50%",
  },
  {
    texto: "Encontramos la chaqueta de Bill empapada en sangre, y varios testigos lo vieron salir con ella.",
    voz: "Encontramos la chaqueta de Bill empapada en sangre, y varios testigos lo vieron salir con ella.",
    tipo: "c_chaqueta_sangre",
    imagen: "suspenso/cap06/chaqueta_sangre.jpg",
    zoom: [1.05, 1.18],
    origenZoom: "50% 52%",
  },
  {
    texto: "Roy se quiebra: Bill estaba en casa, yo me puse su chaqueta porque hacía frío.",
    voz: "Roy se quiebra, Bill estaba en casa, yo me puse su chaqueta porque hacía frío.",
    tipo: "c_confesion_roy",
    imagen: "suspenso/cap06/sala_mesa.jpg",
    zoom: [1.14, 1.26],
    origenZoom: "46% 50%",
  },
  {
    texto: "La llevé al bosque, se puso a gritar y la golpeé para que se callara.",
    voz: "La llevé al bosque, se puso a gritar, y la golpeé para que se callara.",
    tipo: "c_confesion_roy",
    imagen: "suspenso/cap06/bosque_noche.jpg",
    zoom: [1.16, 1.28],
    origenZoom: "52% 48%",
  },
  {
    texto: "Y la chaqueta manchada la escondí debajo de mi cama.",
    voz: "Y la chaqueta manchada, la escondí debajo de mi cama.",
    tipo: "c_debajo_cama",
    imagen: "suspenso/cap06/debajo_cama.jpg",
    zoom: [1.06, 1.2],
    origenZoom: "50% 62%",
  },
  {
    texto: "¡Maldita sea, no debajo de tu cama! Piensa, la escondiste en el bosque.",
    voz: "Maldita sea, no debajo de tu cama, piensa, la escondiste en el bosque.",
    tipo: "c_grito_error",
    imagen: "suspenso/cap06/silueta_hermano.jpg",
    zoom: [1.08, 1.22],
    origenZoom: "50% 42%",
  },
  {
    texto: "Cuando te pregunten de verdad, tienes que recordarlo.",
    voz: "Cuando te pregunten de verdad, tienes que recordarlo.",
    tipo: "c_grito_error",
    imagen: "suspenso/cap06/silueta_hermano.jpg",
    zoom: [1.18, 1.26],
    origenZoom: "50% 44%",
  },
  {
    texto: "Perdón... ya lo sé, Bill.",
    voz: "Perdón, ya lo sé, Bill.",
    tipo: "c_revelacion_bill",
    imagen: "suspenso/cap06/silueta_hermano.jpg",
    zoom: [1.26, 1.38],
    origenZoom: "50% 46%",
  },
];

const CAP_RETRASO_15MIN: EscenaSuspenso[] = [
  {
    texto: "Compré una cámara barata por internet para vigilar a mi gato cuando salgo.",
    voz: "Compré una cámara barata por internet para vigilar a mi gato cuando salgo.",
    tipo: "r_camara_gato",
    imagen: "suspenso/cap07/camara_gato.jpg",
    zoom: [1.02, 1.12],
    origenZoom: "50% 48%",
  },
  {
    texto: "La puse frente a mi cama, pero guárdate este dato: nunca leí las reseñas.",
    voz: "La puse frente a mi cama, pero guárdate este dato, nunca leí las reseñas.",
    tipo: "r_guardar_resenas",
    imagen: "suspenso/cap07/camara_gato.jpg",
    zoom: [1.12, 1.24],
    origenZoom: "48% 54%",
  },
  {
    texto: "Esa noche me acosté a dormir y a los treinta minutos vibró el celular.",
    voz: "Esa noche me acosté a dormir y a los treinta minutos vibró el celular.",
    tipo: "r_alerta_noche",
    imagen: "suspenso/cap07/celular_cama.jpg",
    zoom: [1.03, 1.15],
    origenZoom: "50% 52%",
  },
  {
    texto: "Abrí el video de la cámara y vi a un tipo pálido entrando en puntillas a mi cuarto.",
    voz: "Abrí el video de la cámara y vi a un tipo pálido entrando en puntillas a mi cuarto.",
    tipo: "r_intruso_lente",
    imagen: "suspenso/cap07/intruso_cctv.jpg",
    zoom: [1.04, 1.16],
    origenZoom: "50% 48%",
  },
  {
    texto: "Se acercó al lente y sonrió. Pausé el video, miré el cuarto y no había nadie.",
    voz: "Se acercó al lente y sonrió, pausé el video, miré el cuarto, y no había nadie.",
    tipo: "r_cuarto_vacio",
    imagen: "suspenso/cap07/cuarto_vacio.jpg",
    zoom: [1.05, 1.18],
    origenZoom: "50% 50%",
  },
  {
    texto: "Asustado, entré a la tienda a leer las reseñas de una estrella.",
    voz: "Asustado, entré a la tienda a leer las reseñas de una estrella.",
    tipo: "r_lee_resena",
    imagen: "suspenso/cap07/resena_celular.jpg",
    zoom: [1.04, 1.16],
    origenZoom: "48% 52%",
  },
  {
    texto: "La última decía: cuidado, esta cámara tiene un retraso de quince minutos.",
    voz: "La última decía, cuidado, esta cámara tiene un retraso de quince minutos.",
    tipo: "r_lee_resena",
    imagen: "suspenso/cap07/resena_celular.jpg",
    zoom: [1.16, 1.28],
    origenZoom: "50% 50%",
  },
  {
    texto: "Volví al video y le di play: vi al hombre meterse debajo de mi cama guiñando un ojo.",
    voz: "Volví al video y le di play, vi al hombre meterse debajo de mi cama guiñando un ojo.",
    tipo: "r_debajo_cama",
    imagen: "suspenso/cap07/hombre_debajo_cama.jpg",
    zoom: [1.06, 1.2],
    origenZoom: "50% 58%",
  },
  {
    texto: "Y segundos después me vi a mí mismo entrando al cuarto y acostándome encima de él.",
    voz: "Y segundos después, me vi a mí mismo entrando al cuarto y acostándome encima de él.",
    tipo: "r_yo_entrando",
    imagen: "suspenso/cap07/celular_cama.jpg",
    zoom: [1.18, 1.34],
    origenZoom: "50% 62%",
  },
];

export const CAPITULOS_SUSPENSO: Record<string, EscenaSuspenso[]> = {
  cap01: CAP_TURNO_NOCTURNO,
  cap02: CAP_DEPOSITO_42K,
  cap02_p2: CAP_DEPOSITO_42K_P2,
  cap03: CAP_HERENCIA_CAJA,
  cap04: CAP_DESPIDO_CONTRATO,
  cap05: CAP_LAS_DOS_VELAS,
  cap06: CAP_CHAQUETA_BILL,
  cap07: CAP_RETRASO_15MIN,
};

export const ESCENAS_CAP01 = CAP_TURNO_NOCTURNO;

const OPCIONES_POR_CAP: Record<string, { a: string; b: string }> = {
  cap01: {
    a: "Desconecto el teléfono y me encierro en la cabina",
    b: "Contesto la llamada para saber quién está afuera",
  },
  cap02: {
    a: "Devuelves los $42,000 ya mismo para que se vayan",
    b: "Apagas todo, llamas al 911 y guardas la prueba",
  },
  cap02_p2: {
    a: "",
    b: "",
  },
  cap03: {
    a: "Ejecuto el embargo hoy y pierden todo",
    b: "Me pagan alquiler y trabajan para mí",
  },
  cap04: {
    a: "",
    b: "",
  },
  cap05: {
    a: "",
    b: "",
  },
  cap06: {
    a: "",
    b: "",
  },
  cap07: {
    a: "",
    b: "",
  },
};

const DURACION_POR_DEFECTO = (texto: string) => {
  const palabras = texto.trim().split(/\s+/).length;
  return Math.max(1.7, Number((palabras * 0.31 + 0.35).toFixed(2)));
};

export const duracionSuspenso = (props: PropsSuspenso): number => {
  const escenas = CAPITULOS_SUSPENSO[props.capitulo ?? "cap02"] ?? CAP_DEPOSITO_42K;
  const tiempos =
    props.tiempos && props.tiempos.length === escenas.length
      ? props.tiempos
      : escenas.map((e) => DURACION_POR_DEFECTO(e.voz ?? e.texto));
  const totalSeg = tiempos.reduce((acc, t) => acc + t, 0) + 0.4;
  return Math.max(90, Math.round(totalSeg * 30));
};

// ------------------------------------------------------------------ Subcomponentes

const expandirParaPeso = (palabra: string): number => {
  const limpia = palabra
    .replace(/[«»"“”()]/g, "")
    .replace(/\+\$?42,?000/g, "cuarentaydosmil")
    .replace(/\$42,?000/g, "cuarentaydosmil")
    .replace(/80%/g, "ochentaporciento")
    .replace(/^4$/g, "cuatro")
    .replace(/^3$/g, "tres")
    .replace(/02:14/g, "dosycatorce")
    .replace(/02:17/g, "dosydiecisiete")
    .replace(/2:00/g, "dos")
    .replace(/3:00/g, "tres")
    .replace(/911/g, "nueveonce")
    .replace(/60/g, "sesenta")
    .replace(/10/g, "diez");
  const letras = limpia.replace(/[^a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ]/g, "").length;
  const pausaFinal = /\.\.\.$|[.?!]$/.test(palabra) ? 6.5 : /[,;:]$/.test(palabra) ? 3.2 : 0;
  return Math.max(2, letras) + 1.8 + pausaFinal;
};

type ChunkSubtitulo = {
  palabras: { texto: string; inicio: number; fin: number; idx: number }[];
  inicio: number;
  fin: number;
};

const construirChunks = (textoCrudo: string, duracionSeg: number): ChunkSubtitulo[] => {
  const limpio = textoCrudo.replace(/[«»]/g, "").replace(/\s+/g, " ").trim();
  const tokens = limpio.split(" ").filter(Boolean);
  if (tokens.length === 0) return [];

  const pesos = tokens.map(expandirParaPeso);
  const totalPeso = pesos.reduce((a, b) => a + b, 0);
  const hablaSeg = Math.max(0.45, duracionSeg - Math.min(0.42, duracionSeg * 0.14));

  let acum = 0;
  const cron = tokens.map((t, idx) => {
    const ini = (acum / totalPeso) * hablaSeg;
    acum += pesos[idx];
    const fin = idx === tokens.length - 1 ? duracionSeg : (acum / totalPeso) * hablaSeg;
    return { texto: t, inicio: ini, fin, idx };
  });

  const chunks: ChunkSubtitulo[] = [];
  let actual: typeof cron = [];
  let chars = 0;

  for (let i = 0; i < cron.length; i++) {
    const item = cron[i];
    actual.push(item);
    chars += item.texto.length + 1;
    const terminaFrase = /[.?!,:…]$|\.\.\.$/.test(item.texto);
    const esUltimo = i === cron.length - 1;
    const debeCortar =
      esUltimo ||
      actual.length >= 4 ||
      (actual.length >= 2 && (terminaFrase || chars >= 22));

    if (debeCortar) {
      chunks.push({
        palabras: actual,
        inicio: actual[0].inicio,
        fin: actual[actual.length - 1].fin,
      });
      actual = [];
      chars = 0;
    }
  }
  return chunks;
};

const SubtituloSuperior: React.FC<{
  texto: string;
  progreso: number;
  duracionSeg: number;
  frameLocal: number;
}> = ({ texto, progreso, duracionSeg, frameLocal }) => {
  const { fps } = useVideoConfig();
  const segLocal = progreso * duracionSeg;
  const chunks = construirChunks(texto, duracionSeg);
  if (chunks.length === 0) return null;

  let chunkIdx = chunks.findIndex((c) => segLocal >= c.inicio && segLocal < c.fin);
  if (chunkIdx < 0) chunkIdx = segLocal >= chunks[chunks.length - 1].inicio ? chunks.length - 1 : 0;
  const chunk = chunks[chunkIdx];

  const inicioChunkFrame = Math.round(chunk.inicio * fps);
  const entradaChunk = spring({
    frame: Math.max(0, frameLocal - inicioChunkFrame),
    fps,
    config: { damping: 14, stiffness: 220, mass: 0.45 },
  });

  let idxActivo = 0;
  for (let i = 0; i < chunk.palabras.length; i++) {
    if (segLocal >= chunk.palabras[i].inicio) idxActivo = i;
  }

  const fontSize = chunk.palabras.join(" ").length > 22 ? 56 : 64;

  return (
    <div
      style={{
        position: "absolute",
        top: 235,
        left: 72,
        right: 72,
        display: "flex",
        flexWrap: "wrap",
        justifyContent: "center",
        alignItems: "center",
        gap: "10px 8px",
        zIndex: 32,
        transform: `translateY(${interpolate(entradaChunk, [0, 1], [10, 0]).toFixed(1)}px) scale(${interpolate(entradaChunk, [0, 1], [0.94, 1]).toFixed(3)})`,
      }}
    >
      {chunk.palabras.map((p, i) => {
        const activa = i === idxActivo;
        const pasada = i < idxActivo;
        const popPalabra = activa
          ? spring({
              frame: Math.max(0, frameLocal - Math.round(p.inicio * fps)),
              fps,
              config: { damping: 12, stiffness: 240, mass: 0.4 },
            })
          : 1;

        return (
          <span
            key={`${chunkIdx}-${p.idx}-${p.texto}`}
            style={{
              position: "relative",
              display: "inline-block",
              fontFamily: FUENTE,
              fontSize,
              fontWeight: 900,
              lineHeight: 1.16,
              letterSpacing: "-0.025em",
              color: activa ? "#ffffff" : pasada ? "rgba(255,255,255,0.9)" : "rgba(218,226,238,0.56)",
              backgroundColor: activa ? "rgba(37, 99, 235, 0.36)" : "transparent",
              border: activa ? "2.5px solid #3b82f6" : "2.5px solid transparent",
              borderRadius: 12,
              padding: "3px 12px",
              boxShadow: activa ? "0 0 26px rgba(59, 130, 246, 0.42)" : "none",
              textShadow: "0 4px 20px rgba(0,0,0,0.95), 0 2px 6px rgba(0,0,0,0.9)",
              transform: activa ? `scale(${(0.95 + popPalabra * 0.09).toFixed(3)})` : "scale(1)",
            }}
          >
            {p.texto}
            {activa && (
              <>
                {[
                  { top: -5, left: -5 },
                  { top: -5, right: -5 },
                  { bottom: -5, left: -5 },
                  { bottom: -5, right: -5 },
                ].map((pos, cornerIdx) => (
                  <span
                    key={cornerIdx}
                    style={{
                      position: "absolute",
                      width: 9,
                      height: 9,
                      borderRadius: 2,
                      backgroundColor: "#ffffff",
                      border: "1.5px solid #2563eb",
                      ...pos,
                    }}
                  />
                ))}
              </>
            )}
          </span>
        );
      })}
    </div>
  );
};

const PostItReglas: React.FC<{
  titulo: string;
  reglas: string[];
  frameLocal: number;
}> = ({ titulo, reglas, frameLocal }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 16, stiffness: 130 } });

  return (
    <div style={{ position: "absolute", inset: 0, display: "flex", justifyContent: "center", alignItems: "center", zIndex: 20 }}>
      <div
        style={{
          width: 780,
          backgroundColor: "#f3de72",
          color: "#1a1812",
          borderRadius: 8,
          padding: "46px 52px",
          boxShadow: "0 30px 80px rgba(0,0,0,0.85), inset 0 -18px 36px rgba(180,140,20,0.18)",
          scale: `${interpolate(entrada, [0, 1], [0.84, 1])}`,
          rotate: "-1.5deg",
          opacity: interpolate(entrada, [0, 0.4], [0, 1], { extrapolateRight: "clamp" }),
          position: "relative",
        }}
      >
        <div
          style={{
            position: "absolute",
            top: -18,
            left: "50%",
            translate: "-50% 0",
            width: 190,
            height: 42,
            backgroundColor: "rgba(235,235,220,0.58)",
            borderRadius: 3,
          }}
        />
        <div
          style={{
            fontFamily: "'Courier New', monospace",
            fontSize: 32,
            fontWeight: 900,
            letterSpacing: "0.08em",
            borderBottom: "3px solid rgba(26,24,18,0.28)",
            paddingBottom: 14,
            marginBottom: 24,
          }}
        >
          {titulo}
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          {reglas.map((r, idx) => (
            <div key={idx} style={{ fontFamily: FUENTE, fontSize: 34, fontWeight: 700, lineHeight: 1.3 }}>
              {r}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

const RelojDigital: React.FC<{ texto: string; frameLocal: number; subtexto?: string; latido?: boolean }> = ({
  texto,
  frameLocal,
  subtexto,
  latido,
}) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 180 } });
  const ciclo = (frameLocal % Math.round(fps * 0.85)) / Math.round(fps * 0.85);
  const pulsoLatido = latido
    ? 1 + (ciclo < 0.16 ? Math.sin((ciclo / 0.16) * Math.PI) * 0.055 : ciclo > 0.22 && ciclo < 0.38 ? Math.sin(((ciclo - 0.22) / 0.16) * Math.PI) * 0.035 : 0)
    : 1;

  return (
    <div style={{ position: "absolute", inset: 0, display: "flex", justifyContent: "center", alignItems: "center", zIndex: 20 }}>
      <div
        style={{
          backgroundColor: "#0c0d10",
          border: "4px solid rgba(239, 68, 68, 0.55)",
          borderRadius: 28,
          padding: "44px 72px",
          textAlign: "center",
          boxShadow: "0 32px 90px rgba(0,0,0,0.95), 0 0 110px rgba(239, 68, 68, 0.38)",
          transform: `scale(${(interpolate(entrada, [0, 1], [0.85, 1.04]) * pulsoLatido).toFixed(3)})`,
        }}
      >
        <div
          style={{
            fontFamily: "'Courier New', monospace",
            fontSize: 170,
            fontWeight: 900,
            letterSpacing: "0.06em",
            color: "#ff3b30",
            textShadow: "0 0 42px rgba(255, 59, 48, 0.92), 0 0 12px rgba(255, 140, 120, 0.95)",
            lineHeight: 1,
          }}
        >
          {texto}
        </div>
        {subtexto && (
          <div
            style={{
              marginTop: 18,
              fontFamily: "'Courier New', monospace",
              fontSize: 28,
              fontWeight: 800,
              letterSpacing: "0.18em",
              color: "rgba(255,175,165,0.9)",
            }}
          >
            {subtexto}
          </div>
        )}
      </div>
    </div>
  );
};

const NotificacionHook: React.FC<{ frameLocal: number }> = ({ frameLocal }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 13, stiffness: 210, mass: 0.55 } });
  const vibraX = frameLocal < 14 ? Math.sin(frameLocal * 2.8) * 6 * (1 - frameLocal / 14) : 0;

  return (
    <div
      style={{
        position: "absolute",
        left: 72,
        right: 72,
        bottom: 490,
        zIndex: 24,
        transform: `translate3d(${vibraX.toFixed(1)}px, ${interpolate(entrada, [0, 1], [48, 0]).toFixed(1)}px, 0) scale(${interpolate(entrada, [0, 1], [0.9, 1]).toFixed(3)})`,
        opacity: interpolate(entrada, [0, 0.3], [0, 1], { extrapolateRight: "clamp" }),
      }}
    >
      <div
        style={{
          backgroundColor: "rgba(10, 26, 20, 0.92)",
          border: "2.5px solid rgba(52, 211, 153, 0.85)",
          borderRadius: 28,
          padding: "24px 30px",
          boxShadow: "0 24px 60px rgba(0,0,0,0.85), 0 0 65px rgba(16, 185, 129, 0.38)",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
          <span style={{ fontSize: 21, fontWeight: 800, letterSpacing: "0.08em", color: "#6ee7b7" }}>
            BANCO NACIONAL · 02:14 AM
          </span>
          <span style={{ fontSize: 20, color: "rgba(255,255,255,0.65)", fontWeight: 600 }}>ahora</span>
        </div>
        <div style={{ fontSize: 46, fontWeight: 900, color: "#ffffff", letterSpacing: "-0.02em", marginBottom: 4 }}>
          +$42,000.00 USD
        </div>
        <div style={{ fontSize: 24, color: "rgba(220, 252, 231, 0.85)", fontWeight: 500 }}>
          Transferencia recibida · Cuenta ***4819
        </div>
      </div>
    </div>
  );
};

const BannerAmenaza: React.FC<{ frameLocal: number; mensaje?: string }> = ({
  frameLocal,
  mensaje = "Devuelve todo el dinero ya... o entramos por ti.",
}) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 190, mass: 0.6 } });
  const pulso = 0.86 + Math.sin(frameLocal * 0.24) * 0.14;
  const vibraX = frameLocal < 10 ? Math.sin(frameLocal * 3.1) * 5 : 0;

  return (
    <div
      style={{
        position: "absolute",
        left: 72,
        right: 72,
        bottom: 480,
        zIndex: 25,
        transform: `translate3d(${vibraX.toFixed(1)}px, ${interpolate(entrada, [0, 1], [50, 0]).toFixed(1)}px, 0) scale(${interpolate(entrada, [0, 1], [0.92, 1]).toFixed(3)})`,
      }}
    >
      <div
        style={{
          backgroundColor: "rgba(48, 10, 14, 0.93)",
          border: "2.5px solid rgba(239, 68, 68, 0.92)",
          borderRadius: 28,
          padding: "24px 30px",
          boxShadow: `0 24px 65px rgba(0,0,0,0.9), 0 0 ${Math.round(70 * pulso)}px rgba(239, 68, 68, 0.55)`,
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
          <span style={{ fontSize: 22, fontWeight: 900, letterSpacing: "0.1em", color: "#fca5a5" }}>
            ● NÚMERO OCULTO
          </span>
          <span style={{ fontSize: 20, fontWeight: 700, color: "#f87171" }}>URGENTE</span>
        </div>
        <div style={{ fontSize: 34, fontWeight: 800, color: "#ffffff", lineHeight: 1.28 }}>
          {mensaje}
        </div>
      </div>
    </div>
  );
};

const BotonTransferirDilema: React.FC<{ frameLocal: number }> = ({ frameLocal }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 170 } });
  const pulso = 1 + Math.sin(frameLocal * 0.22) * 0.035;
  const onda = (frameLocal % 36) / 36;

  return (
    <div
      style={{
        position: "absolute",
        left: 110,
        right: 110,
        bottom: 495,
        zIndex: 25,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 14,
        transform: `translateY(${interpolate(entrada, [0, 1], [44, 0]).toFixed(1)}px) scale(${(interpolate(entrada, [0, 1], [0.9, 1]) * pulso).toFixed(3)})`,
      }}
    >
      <div
        style={{
          position: "relative",
          width: "100%",
          background: "linear-gradient(135deg, #ef4444 0%, #b91c1c 100%)",
          border: "2px solid rgba(254, 202, 202, 0.7)",
          borderRadius: 24,
          padding: "26px 32px",
          textAlign: "center",
          boxShadow: "0 20px 55px rgba(0,0,0,0.85), 0 0 65px rgba(239, 68, 68, 0.52)",
        }}
      >
        <div style={{ fontSize: 20, fontWeight: 700, letterSpacing: "0.14em", color: "rgba(255,255,255,0.82)", marginBottom: 6 }}>
          DEVOLVER SALDO COMPLETO
        </div>
        <div style={{ fontSize: 38, fontWeight: 900, color: "#ffffff", letterSpacing: "-0.01em" }}>
          TRANSFERIR $42,000.00
        </div>
        <div
          style={{
            position: "absolute",
            right: 36,
            bottom: -16,
            width: 44,
            height: 44,
            borderRadius: "50%",
            border: "3px solid rgba(255,255,255,0.85)",
            transform: `scale(${interpolate(onda, [0, 1], [0.6, 1.8]).toFixed(2)})`,
            opacity: interpolate(onda, [0, 0.25, 1], [0, 0.9, 0]),
          }}
        />
      </div>
    </div>
  );
};

const ReticleCCTV: React.FC<{ frameLocal: number; etiqueta?: string }> = ({
  frameLocal,
  etiqueta = "2 SILUETAS DETECTADAS",
}) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 16, stiffness: 180 } });
  const parpadeo = Math.floor(frameLocal / (fps * 0.35)) % 2 === 0;

  return (
    <div
      style={{
        position: "absolute",
        left: "50%",
        top: "50%",
        width: 340,
        height: 240,
        transform: `translate(-50%, -50%) scale(${interpolate(entrada, [0, 1], [1.35, 1]).toFixed(3)})`,
        zIndex: 23,
        pointerEvents: "none",
      }}
    >
      {[
        { top: 0, left: 0, borderTop: "4px solid #ef4444", borderLeft: "4px solid #ef4444" },
        { top: 0, right: 0, borderTop: "4px solid #ef4444", borderRight: "4px solid #ef4444" },
        { bottom: 0, left: 0, borderBottom: "4px solid #ef4444", borderLeft: "4px solid #ef4444" },
        { bottom: 0, right: 0, borderBottom: "4px solid #ef4444", borderRight: "4px solid #ef4444" },
      ].map((pos, idx) => (
        <div key={idx} style={{ position: "absolute", width: 34, height: 34, ...pos }} />
      ))}
      <div
        style={{
          position: "absolute",
          top: -38,
          left: 0,
          backgroundColor: "rgba(185, 28, 28, 0.88)",
          color: "#ffffff",
          fontFamily: "'Courier New', monospace",
          fontSize: 20,
          fontWeight: 900,
          letterSpacing: "0.08em",
          padding: "4px 12px",
          borderRadius: 6,
          opacity: parpadeo ? 1 : 0.45,
        }}
      >
        {etiqueta}
      </div>
    </div>
  );
};

const IphonePantalla: React.FC<{
  modo: "deposito" | "reloj" | "mensaje_1" | "mensaje_2" | "mensaje_3" | "banco" | "vibra";
  frameLocal: number;
  progreso?: number;
}> = ({ modo, frameLocal, progreso = 0 }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 170 } });
  const vibraX =
    modo === "vibra"
      ? Math.sin(frameLocal * 2.9) * 10
      : modo === "mensaje_2"
        ? Math.sin(frameLocal * 1.4) * 2.5
        : modo === "deposito" && frameLocal < 12
          ? Math.sin(frameLocal * 2.6) * 6
          : 0;

  const rotY =
    modo === "deposito"
      ? interpolate(progreso, [0, 1], [-12, 4])
      : modo === "mensaje_1"
        ? interpolate(progreso, [0, 1], [13, 3])
        : modo === "mensaje_2"
          ? interpolate(progreso, [0, 1], [-5, 4])
          : modo === "banco"
            ? interpolate(progreso, [0, 1], [-10, 2])
            : Math.sin(frameLocal * 0.06) * 4;
  const rotX = modo === "mensaje_2" ? 4 : 7;

  const esVerde = modo === "deposito" || modo === "banco";
  const colorAura = esVerde ? "rgba(16, 185, 129, 0.42)" : "rgba(239, 68, 68, 0.42)";
  const bordeColor = esVerde ? "rgba(52, 211, 153, 0.45)" : "rgba(248, 113, 113, 0.35)";

  // Animación de saldo subiendo en app_banco ($410 -> $42,410.00)
  const saldoAnimado =
    modo === "banco"
      ? Math.round(
          interpolate(progreso, [0.05, 0.52], [410, 42410], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.out(Easing.cubic),
          }),
        )
      : 42410;
  const saldoTexto = `$${saldoAnimado.toLocaleString("en-US")}.00`;
  const brilloSheen = interpolate(progreso, [0, 1], [-120, 220]);

  return (
    <div style={{ position: "absolute", inset: 0, display: "flex", justifyContent: "center", alignItems: "center", zIndex: 21 }}>
      {/* Aura luminosa ambiental detrás del teléfono 3D */}
      <div
        style={{
          position: "absolute",
          width: 700,
          height: 900,
          marginTop: 40,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${colorAura} 0%, transparent 68%)`,
          pointerEvents: "none",
        }}
      />

      {/* Ondas de vibración cuando vibra */}
      {modo === "vibra" &&
        [0, 0.45].map((off, idx) => {
          const p = ((frameLocal / 28 + off) % 1);
          return (
            <div
              key={idx}
              style={{
                position: "absolute",
                width: 630,
                height: 840,
                marginTop: 40,
                borderRadius: 64,
                border: "4px solid rgba(239, 68, 68, 0.72)",
                transform: `scale(${interpolate(p, [0, 1], [0.98, 1.24]).toFixed(3)})`,
                opacity: interpolate(p, [0, 0.2, 1], [0, 0.85, 0]),
                pointerEvents: "none",
              }}
            />
          );
        })}

      <div
        style={{
          position: "relative",
          overflow: "hidden",
          width: 620,
          height: 830,
          marginTop: 40,
          borderRadius: 54,
          background: "linear-gradient(175deg, #131c2b 0%, #070a10 100%)",
          border: `7px solid ${bordeColor}`,
          boxShadow: `0 42px 100px rgba(0,0,0,0.95), 0 0 80px ${colorAura}`,
          padding: "28px 34px 24px",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          transform: `perspective(1200px) translate3d(${vibraX.toFixed(1)}px, 0px, 0px) rotateY(${rotY.toFixed(2)}deg) rotateX(${rotX}deg) scale(${(modo === "mensaje_2" ? interpolate(progreso, [0, 1], [1.03, 1.1]) : interpolate(entrada, [0, 1], [0.9, 1])).toFixed(3)})`,
        }}
      >
        {/* Reflejo diagonal especular sobre el cristal */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "linear-gradient(115deg, transparent 35%, rgba(255,255,255,0.08) 50%, transparent 65%)",
            transform: `translateX(${brilloSheen.toFixed(0)}%)`,
            pointerEvents: "none",
          }}
        />

        {/* Dynamic Island */}
        <div style={{ width: 164, height: 32, borderRadius: 20, backgroundColor: "#000", marginBottom: 30 }} />

        {/* Hora grande de pantalla de bloqueo */}
        {(modo === "deposito" || modo === "reloj" || modo === "vibra") && (
          <div style={{ textAlign: "center", marginBottom: 30 }}>
            <div style={{ fontSize: 23, fontWeight: 600, color: "rgba(255,255,255,0.65)", marginBottom: 4 }}>
              Miércoles, 2 de diciembre
            </div>
            <div
              style={{
                fontSize: 122,
                fontWeight: 800,
                letterSpacing: "-0.03em",
                color: modo === "reloj" || modo === "vibra" ? "#ff554a" : "#ffffff",
                lineHeight: 1,
                textShadow: modo === "reloj" || modo === "vibra" ? "0 0 34px rgba(255,85,74,0.72)" : "none",
              }}
            >
              02:14
            </div>
          </div>
        )}

        {/* Notificación bancaria */}
        {modo === "deposito" && (
          <>
            <div
              style={{
                width: "100%",
                backgroundColor: "rgba(22, 38, 30, 0.96)",
                border: "2.5px solid rgba(52, 211, 153, 0.8)",
                borderRadius: 26,
                padding: "24px 26px",
                boxShadow: "0 18px 45px rgba(16, 185, 129, 0.35)",
                transform: `scale(${interpolate(entrada, [0, 1], [0.92, 1]).toFixed(3)})`,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 21, color: "#6ee7b7", fontWeight: 700, marginBottom: 10 }}>
                <span>BANCO NACIONAL</span>
                <span>ahora</span>
              </div>
              <div style={{ fontSize: 40, fontWeight: 900, color: "#ffffff", marginBottom: 6 }}>
                +$42,000.00 USD
              </div>
              <div style={{ fontSize: 24, color: "rgba(255,255,255,0.85)", fontWeight: 500 }}>
                Transferencia recibida · Cuenta ***4819
              </div>
            </div>
            <div style={{ marginTop: "auto", width: "100%", display: "flex", justifyContent: "space-between", alignItems: "center", padding: "0 12px" }}>
              <div style={{ width: 54, height: 54, borderRadius: "50%", backgroundColor: "rgba(255,255,255,0.1)", display: "flex", alignItems: "center", justifyContent: "center", color: "rgba(255,255,255,0.75)", fontSize: 22, fontWeight: 700 }}>
                ✦
              </div>
              <div style={{ width: 170, height: 6, borderRadius: 4, backgroundColor: "rgba(255,255,255,0.42)" }} />
              <div style={{ width: 54, height: 54, borderRadius: "50%", backgroundColor: "rgba(255,255,255,0.1)", display: "flex", alignItems: "center", justifyContent: "center", color: "rgba(255,255,255,0.75)", fontSize: 22, fontWeight: 700 }}>
                ◉
              </div>
            </div>
          </>
        )}

        {/* Mensajes de número oculto */}
        {(modo === "mensaje_1" || modo === "mensaje_2" || modo === "mensaje_3" || modo === "vibra") && (
          <div style={{ width: "100%", flex: 1, display: "flex", flexDirection: "column", gap: 18 }}>
            <div
              style={{
                textAlign: "center",
                fontSize: 23,
                fontWeight: 800,
                letterSpacing: "0.08em",
                color: "#f87171",
                paddingBottom: 12,
                borderBottom: "1px solid rgba(255,255,255,0.12)",
              }}
            >
              NÚMERO OCULTO
            </div>
            <div style={{ textAlign: "center", fontSize: 18, color: "rgba(255,255,255,0.42)", fontWeight: 600 }}>
              Hoy 02:17 AM · SMS cifrado
            </div>
            <div
              style={{
                backgroundColor: modo === "vibra" ? "rgba(127, 29, 29, 0.9)" : "rgba(38, 43, 54, 0.95)",
                border: modo === "vibra" ? "2px solid #ef4444" : "1px solid rgba(255,255,255,0.1)",
                borderRadius: 22,
                padding: "24px 26px",
                fontSize: 31,
                fontWeight: 700,
                color: "#f9fafb",
                lineHeight: 1.3,
              }}
            >
              {modo === "mensaje_1" ? (
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                  <span>Nuevo mensaje entrante</span>
                  <span style={{ display: "inline-flex", gap: 8 }}>
                    {[0, 1, 2].map((dot) => (
                      <span
                        key={dot}
                        style={{
                          width: 11,
                          height: 11,
                          borderRadius: "50%",
                          backgroundColor: "#f87171",
                          opacity: 0.35 + 0.65 * Math.max(0, Math.sin(frameLocal * 0.32 - dot * 1.1)),
                        }}
                      />
                    ))}
                  </span>
                </div>
              ) : modo === "vibra" ? (
                "Quedan 60 segundos."
              ) : (
                "Fue un error. Tienes 10 minutos."
              )}
            </div>
            {modo === "mensaje_3" && (
              <div
                style={{
                  backgroundColor: "rgba(127, 29, 29, 0.92)",
                  border: "2px solid #ef4444",
                  borderRadius: 22,
                  padding: "24px 26px",
                  fontSize: 32,
                  fontWeight: 800,
                  color: "#ffffff",
                  lineHeight: 1.28,
                  boxShadow: "0 0 36px rgba(239,68,68,0.45)",
                }}
              >
                Devuelve todo el dinero ya... o entramos por ti.
              </div>
            )}
            <div
              style={{
                marginTop: "auto",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                border: "1.5px solid rgba(255,255,255,0.14)",
                backgroundColor: "rgba(255,255,255,0.04)",
                borderRadius: 28,
                padding: "14px 20px",
                color: "rgba(255,255,255,0.38)",
                fontSize: 21,
                fontWeight: 600,
              }}
            >
              <span>No es posible responder...</span>
              <span style={{ color: "#f87171", fontWeight: 800 }}>BLOQUEADO</span>
            </div>
          </div>
        )}

        {/* App de banco confirmando dinero real */}
        {modo === "banco" && (
          <div style={{ width: "100%", flex: 1, display: "flex", flexDirection: "column", gap: 20 }}>
            <div style={{ fontSize: 22, letterSpacing: "0.1em", color: "rgba(255,255,255,0.58)", fontWeight: 700 }}>
              SALDO DISPONIBLE
            </div>
            <div style={{ fontSize: 64, fontWeight: 900, color: "#34d399", letterSpacing: "-0.02em", textShadow: "0 0 28px rgba(52,211,153,0.45)" }}>
              {saldoTexto}
            </div>
            <div
              style={{
                backgroundColor: "rgba(16, 185, 129, 0.14)",
                border: "1.5px solid rgba(52, 211, 153, 0.45)",
                borderRadius: 20,
                padding: "20px 22px",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
              }}
            >
              <div>
                <div style={{ fontSize: 25, fontWeight: 700, color: "#fff" }}>Depósito entrante</div>
                <div style={{ fontSize: 19, color: "rgba(255,255,255,0.62)" }}>02:14 AM · Confirmado</div>
              </div>
              <div style={{ fontSize: 29, fontWeight: 900, color: "#34d399" }}>+$42,000</div>
            </div>
            <div
              style={{
                marginTop: 10,
                backgroundColor: "#ef4444",
                borderRadius: 18,
                padding: "18px",
                textAlign: "center",
                fontSize: 27,
                fontWeight: 800,
                color: "#fff",
                boxShadow: "0 12px 35px rgba(239,68,68,0.35)",
              }}
            >
              DEVOLVER TRANSFERENCIA
            </div>
            <div style={{ marginTop: "auto", textAlign: "center", fontSize: 19, color: "rgba(255,255,255,0.38)", fontWeight: 600 }}>
              Sesión verificada · Banco Nacional
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

const OverlayCCTV: React.FC<{
  frameLocal: number;
  conEstatica: boolean;
  etiqueta: string;
}> = ({ frameLocal, conEstatica, etiqueta }) => {
  const { fps } = useVideoConfig();
  const recVisible = Math.floor(frameLocal / (fps * 0.42)) % 2 === 0;
  const estaticaOpacidad = conEstatica
    ? interpolate(frameLocal, [0, 6, 12], [0.75, 0.25, 0.06], { extrapolateRight: "clamp" })
    : 0.05;

  return (
    <AbsoluteFill style={{ pointerEvents: "none", zIndex: 22 }}>
      <AbsoluteFill
        style={{
          backgroundImage:
            "repeating-linear-gradient(0deg, rgba(255,255,255,0.04) 0px, rgba(255,255,255,0.04) 2px, transparent 2px, transparent 6px)",
          opacity: 0.7,
        }}
      />
      <AbsoluteFill style={{ backgroundColor: "#b8d0e8", opacity: estaticaOpacidad }} />
      {[
        { top: 580, left: 72, borderTop: "6px solid #fff", borderLeft: "6px solid #fff" },
        { top: 580, right: 72, borderTop: "6px solid #fff", borderRight: "6px solid #fff" },
        { bottom: 420, left: 72, borderBottom: "6px solid #fff", borderLeft: "6px solid #fff" },
        { bottom: 420, right: 72, borderBottom: "6px solid #fff", borderRight: "6px solid #fff" },
      ].map((pos, idx) => (
        <div key={idx} style={{ position: "absolute", width: 68, height: 68, ...pos }} />
      ))}
      <div
        style={{
          position: "absolute",
          top: 615,
          left: 110,
          display: "flex",
          alignItems: "center",
          gap: 14,
          fontFamily: "'Courier New', monospace",
          fontSize: 38,
          fontWeight: 900,
          color: "#ffffff",
          textShadow: "0 2px 10px rgba(0,0,0,0.9)",
        }}
      >
        <span
          style={{
            width: 24,
            height: 24,
            borderRadius: "50%",
            backgroundColor: "#ef4444",
            opacity: recVisible ? 1 : 0.15,
            boxShadow: "0 0 18px #ef4444",
          }}
        />
        REC
      </div>
      <div
        style={{
          position: "absolute",
          bottom: 455,
          left: 110,
          right: 110,
          textAlign: "center",
          fontFamily: "'Courier New', monospace",
          fontSize: 30,
          fontWeight: 700,
          letterSpacing: "0.1em",
          color: "rgba(255,255,255,0.92)",
          textShadow: "0 2px 12px rgba(0,0,0,0.95)",
        }}
      >
        {etiqueta}
      </div>
    </AbsoluteFill>
  );
};

const OndasTimbre: React.FC<{ frameLocal: number; intenso: boolean }> = ({ frameLocal, intenso }) => {
  const { fps } = useVideoConfig();
  const periodo = intenso ? fps * 0.72 : fps * 1.1;
  const fase = (frameLocal % periodo) / periodo;

  return (
    <AbsoluteFill style={{ pointerEvents: "none", zIndex: 18 }}>
      {[0, 0.35].map((offset, idx) => {
        const p = (fase + offset) % 1;
        return (
          <div
            key={idx}
            style={{
              position: "absolute",
              left: "50%",
              top: "52%",
              width: 260,
              height: 260,
              translate: "-50% -50%",
              borderRadius: "50%",
              border: "4px solid rgba(239, 68, 68, 0.75)",
              scale: `${interpolate(p, [0, 1], [0.6, 2.7])}`,
              opacity: interpolate(p, [0, 0.2, 1], [0, 0.75, 0]),
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

const TarjetaDecision: React.FC<{
  letra: "A" | "B";
  texto: string;
  color: string;
  frameEntrada: number;
  top: number;
  pulso?: boolean;
}> = ({ letra, texto, color, frameEntrada, top, pulso }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const local = Math.max(0, frame - frameEntrada);
  const s = spring({ frame: local, fps, config: { damping: 15, stiffness: 150 } });
  const extraPulso = pulso ? 1 + Math.sin(frame * 0.14) * 0.015 : 1;

  return (
    <div
      style={{
        position: "absolute",
        top,
        left: 76,
        right: 76,
        backgroundColor: "rgba(18, 22, 29, 0.92)",
        border: "2px solid rgba(255,255,255,0.18)",
        borderRadius: 28,
        padding: "28px 34px",
        display: "flex",
        alignItems: "center",
        gap: 28,
        boxShadow: "0 20px 55px rgba(0,0,0,0.75)",
        opacity: interpolate(s, [0, 0.35], [0, 1], { extrapolateRight: "clamp" }),
        translate: `0px ${interpolate(s, [0, 1], [44, 0])}px`,
        scale: `${interpolate(s, [0, 1], [0.94, 1]) * extraPulso}`,
        zIndex: 25,
      }}
    >
      <div
        style={{
          width: 78,
          height: 78,
          minWidth: 78,
          borderRadius: "50%",
          backgroundColor: color,
          color: "#ffffff",
          fontFamily: FUENTE,
          fontSize: 40,
          fontWeight: 900,
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
          boxShadow: `0 0 24px ${color}88`,
        }}
      >
        {letra}
      </div>
      <div style={{ fontFamily: FUENTE, fontSize: 36, fontWeight: 700, lineHeight: 1.28, color: "#ffffff" }}>
        {texto}
      </div>
    </div>
  );
};

// ------------------------------------------------------------------ Subcomponentes Cap 03

const TarjetaContextoCap03: React.FC<{
  etiqueta: string;
  titulo: string;
  detalle: string;
  tono: "frio" | "dorado" | "rojo";
  frameLocal: number;
  progreso?: number;
}> = ({ etiqueta, titulo, detalle, tono, frameLocal, progreso = 0 }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 185, mass: 0.55 } });
  const brilloSheen = interpolate(progreso, [0, 1], [-120, 220]);

  const paleta =
    tono === "dorado"
      ? {
          bg: "rgba(24, 17, 6, 0.92)",
          borde: "rgba(251, 191, 36, 0.82)",
          tag: "#fcd34d",
          aura: "rgba(245, 158, 11, 0.36)",
        }
      : tono === "rojo"
        ? {
            bg: "rgba(38, 10, 14, 0.92)",
            borde: "rgba(248, 113, 113, 0.85)",
            tag: "#fca5a5",
            aura: "rgba(239, 68, 68, 0.4)",
          }
        : {
            bg: "rgba(11, 22, 38, 0.92)",
            borde: "rgba(96, 165, 250, 0.72)",
            tag: "#93c5fd",
            aura: "rgba(59, 130, 246, 0.34)",
          };

  return (
    <div
      style={{
        position: "absolute",
        left: 84,
        right: 84,
        bottom: 505,
        zIndex: 24,
        transform: `translateY(${interpolate(entrada, [0, 1], [42, 0]).toFixed(1)}px) scale(${interpolate(entrada, [0, 1], [0.92, 1]).toFixed(3)})`,
        opacity: interpolate(entrada, [0, 0.3], [0, 1], { extrapolateRight: "clamp" }),
      }}
    >
      <div
        style={{
          position: "relative",
          overflow: "hidden",
          backgroundColor: paleta.bg,
          border: `2.5px solid ${paleta.borde}`,
          borderRadius: 26,
          padding: "22px 28px",
          boxShadow: `0 24px 60px rgba(0,0,0,0.88), 0 0 55px ${paleta.aura}`,
        }}
      >
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "linear-gradient(115deg, transparent 35%, rgba(255,255,255,0.09) 50%, transparent 65%)",
            transform: `translateX(${brilloSheen.toFixed(0)}%)`,
            pointerEvents: "none",
          }}
        />
        <div style={{ fontSize: 20, fontWeight: 800, letterSpacing: "0.1em", color: paleta.tag, marginBottom: 6 }}>
          {etiqueta}
        </div>
        <div style={{ fontSize: 38, fontWeight: 900, color: "#ffffff", letterSpacing: "-0.015em", marginBottom: 4 }}>
          {titulo}
        </div>
        <div style={{ fontSize: 23, color: "rgba(255,255,255,0.82)", fontWeight: 500 }}>{detalle}</div>
      </div>
    </div>
  );
};

const SobreAbriendose3D: React.FC<{
  modo: "cerrado" | "abriendo";
  frameLocal: number;
  progreso: number;
}> = ({ modo, frameLocal, progreso }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 165 } });
  const rotY = interpolate(progreso, [0, 1], [-8, 6]);

  const abrirP =
    modo === "abriendo"
      ? interpolate(progreso, [0.16, 0.58], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
          easing: Easing.out(Easing.cubic),
        })
      : 0;
  const hojaY = interpolate(abrirP, [0.2, 1], [35, -135], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const flapDeg = interpolate(abrirP, [0, 0.75], [0, -155], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const selloEscala = interpolate(abrirP, [0, 0.25], [1, 1.35], { extrapolateRight: "clamp" });
  const selloOpacidad = interpolate(abrirP, [0, 0.25], [1, 0], { extrapolateRight: "clamp" });

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        zIndex: 24,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          position: "relative",
          width: 640,
          height: 410,
          marginTop: 70,
          transform: `perspective(1200px) rotateY(${rotY.toFixed(2)}deg) rotateX(6deg) scale(${interpolate(entrada, [0, 1], [0.86, 1]).toFixed(3)})`,
          opacity: interpolate(entrada, [0, 0.3], [0, 1], { extrapolateRight: "clamp" }),
        }}
      >
        {/* Resplandor dorado interior al abrirse */}
        {abrirP > 0.1 && (
          <div
            style={{
              position: "absolute",
              left: "50%",
              top: 20,
              width: 540,
              height: 360,
              transform: "translate(-50%, -40%)",
              borderRadius: "50%",
              background: "radial-gradient(circle, rgba(251, 191, 36, 0.65) 0%, transparent 68%)",
              opacity: abrirP * 0.85,
            }}
          />
        )}

        {/* Solapa superior 3D (pasa detrás de la hoja al abrirse >90°) */}
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: 0,
            height: 205,
            zIndex: flapDeg < -90 ? 1 : 4,
            borderTopLeftRadius: 24,
            borderTopRightRadius: 24,
            borderBottomLeftRadius: 110,
            borderBottomRightRadius: 110,
            background:
              flapDeg < -90
                ? "linear-gradient(180deg, #c6b695 0%, #b5a380 100%)"
                : "linear-gradient(180deg, #ede4d0 0%, #d5c8aa 100%)",
            borderBottom: "3px solid rgba(120, 95, 60, 0.35)",
            transformOrigin: "top center",
            transform: `rotateX(${flapDeg.toFixed(1)}deg)`,
            boxShadow: "0 12px 26px rgba(0,0,0,0.28)",
          }}
        />

        {/* Hoja legal emergiendo del sobre */}
        {modo === "abriendo" && (
          <div
            style={{
              position: "absolute",
              left: 38,
              right: 38,
              top: 24,
              height: 300,
              zIndex: 2,
              borderRadius: 14,
              background: "linear-gradient(180deg, #fffbeb 0%, #fef3c7 100%)",
              border: "2.5px solid #d97706",
              boxShadow: "0 18px 45px rgba(0,0,0,0.65)",
              padding: "26px 32px",
              transform: `translateY(${hojaY.toFixed(1)}px)`,
              opacity: interpolate(abrirP, [0.15, 0.45], [0, 1], { extrapolateRight: "clamp" }),
            }}
          >
            <div style={{ fontSize: 18, fontWeight: 900, letterSpacing: "0.14em", color: "#991b1b", marginBottom: 8 }}>
              NOTARÍA PRINCIPAL · ANEXO CONFIDENCIAL
            </div>
            <div style={{ fontSize: 32, fontWeight: 900, color: "#1c1917", lineHeight: 1.15, marginBottom: 12 }}>
              CLÁUSULA DE EMBARGO Y BÓVEDA
            </div>
            <div style={{ height: 6, width: "86%", borderRadius: 3, backgroundColor: "rgba(28,25,23,0.18)", marginBottom: 10 }} />
            <div style={{ height: 6, width: "68%", borderRadius: 3, backgroundColor: "rgba(28,25,23,0.14)" }} />
          </div>
        )}

        {/* Cuerpo frontal del sobre */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            zIndex: 3,
            borderRadius: 24,
            background: "linear-gradient(160deg, #e7dec8 0%, #cfc1a3 100%)",
            border: "3px solid rgba(180, 150, 95, 0.7)",
            boxShadow: "0 36px 85px rgba(0,0,0,0.9)",
            display: "flex",
            flexDirection: "column",
            justifyContent: "flex-end",
            padding: "28px 34px",
          }}
        >
          <div style={{ fontFamily: "'Courier New', monospace", fontSize: 22, fontWeight: 800, color: "#443828", letterSpacing: "0.08em" }}>
            PARA: MI NIETO · ABRIR EN PÚBLICO
          </div>
          <div style={{ fontSize: 18, fontWeight: 600, color: "#6b5a42", marginTop: 4 }}>
            Caja fuerte #01 · Llave maestra adjunta
          </div>
        </div>

        {/* Sello de lacre rojo */}
        <div
          style={{
            position: "absolute",
            left: "50%",
            top: 162,
            width: 92,
            height: 92,
            zIndex: 5,
            borderRadius: "50%",
            background: "radial-gradient(circle at 35% 35%, #dc2626 0%, #7f1d1d 100%)",
            border: "4px solid rgba(254, 202, 202, 0.45)",
            boxShadow: "0 10px 28px rgba(0,0,0,0.6)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            color: "#fef2f2",
            fontSize: 18,
            fontWeight: 900,
            letterSpacing: "0.08em",
            transform: `translate(-50%, -50%) scale(${selloEscala.toFixed(2)})`,
            opacity: selloOpacidad,
          }}
        >
          SELLO
        </div>
      </div>
    </div>
  );
};

const SelloEmbargoDocumento: React.FC<{
  modo: "embargo" | "terreno";
  frameLocal: number;
  progreso: number;
}> = ({ modo, frameLocal, progreso }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 15, stiffness: 170 } });
  const frameSello = Math.max(0, frameLocal - Math.round(fps * 0.75));
  const selloSpring = spring({ frame: frameSello, fps, config: { damping: 10, stiffness: 260, mass: 0.55 } });
  const mostrarSello = modo === "embargo" ? progreso >= 0.28 : true;
  const barraTerreno =
    modo === "terreno"
      ? interpolate(progreso, [0.22, 0.72], [0, 100], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
      : 100;

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        zIndex: 24,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          position: "relative",
          width: 680,
          marginTop: 70,
          borderRadius: 24,
          background: "linear-gradient(170deg, #1b1815 0%, #0d0c0b 100%)",
          border: "2.5px solid rgba(239, 68, 68, 0.65)",
          boxShadow: "0 36px 90px rgba(0,0,0,0.92), 0 0 70px rgba(220, 38, 38, 0.32)",
          padding: "30px 36px",
          transform: `perspective(1100px) rotateX(5deg) scale(${interpolate(entrada, [0, 1], [0.88, 1]).toFixed(3)})`,
          opacity: interpolate(entrada, [0, 0.25], [0, 1], { extrapolateRight: "clamp" }),
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
          <span style={{ fontFamily: "'Courier New', monospace", fontSize: 20, fontWeight: 800, color: "#fca5a5", letterSpacing: "0.1em" }}>
            {modo === "embargo" ? "ACTA FISCAL #884-B" : "CLÁUSULA 4 · TERRENO MATRIZ"}
          </span>
          <span style={{ fontSize: 19, fontWeight: 800, color: "#f87171" }}>CRÍTICO</span>
        </div>

        <div style={{ fontSize: 38, fontWeight: 900, color: "#ffffff", lineHeight: 1.2, marginBottom: 14 }}>
          {modo === "embargo" ? "Mansión + Locales Comerciales" : "Locales sin Acceso ni Terreno"}
        </div>

        <div
          style={{
            backgroundColor: "rgba(239, 68, 68, 0.14)",
            border: "1.5px solid rgba(248, 113, 113, 0.45)",
            borderRadius: 16,
            padding: "16px 20px",
            marginBottom: 12,
          }}
        >
          <div style={{ fontSize: 22, fontWeight: 700, color: "rgba(255,255,255,0.88)" }}>
            {modo === "embargo" ? "Deuda tributaria acumulada + orden de remate" : "Valor comercial real sin el terreno central:"}
          </div>
          {modo === "terreno" && (
            <div style={{ position: "relative", marginTop: 10 }}>
              <div style={{ fontSize: 42, fontWeight: 900, color: "#f87171" }}>$0.00 · SIN VALOR</div>
              <div
                style={{
                  height: 5,
                  width: `${barraTerreno.toFixed(0)}%`,
                  backgroundColor: "#ef4444",
                  borderRadius: 3,
                  marginTop: 6,
                }}
              />
            </div>
          )}
        </div>

        {mostrarSello && modo === "embargo" && (
          <div
            style={{
              position: "absolute",
              right: 34,
              bottom: 24,
              border: "5px solid #ef4444",
              borderRadius: 12,
              padding: "8px 20px",
              color: "#ef4444",
              fontSize: 30,
              fontWeight: 900,
              letterSpacing: "0.1em",
              backgroundColor: "rgba(127, 29, 29, 0.35)",
              boxShadow: "0 0 30px rgba(239, 68, 68, 0.55)",
              transform: `rotate(-8deg) scale(${interpolate(selloSpring, [0, 1], [1.9, 1]).toFixed(3)})`,
              opacity: interpolate(selloSpring, [0, 0.25], [0, 1], { extrapolateRight: "clamp" }),
            }}
          >
            EMBARGADO
          </div>
        )}
      </div>
    </div>
  );
};

const TarjetaBovedaAcciones: React.FC<{
  modo: "acciones" | "directorio";
  frameLocal: number;
  progreso: number;
}> = ({ modo, frameLocal, progreso }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 170 } });
  const rotY = interpolate(progreso, [0, 1], [-10, 5]);
  const pct =
    modo === "acciones"
      ? Math.round(
          interpolate(progreso, [0.06, 0.58], [0, 80], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.out(Easing.cubic),
          }),
        )
      : 80;
  const brilloSheen = interpolate(progreso, [0, 1], [-120, 220]);

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        zIndex: 24,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          position: "relative",
          overflow: "hidden",
          width: 680,
          marginTop: 70,
          borderRadius: 28,
          background: "linear-gradient(155deg, #271b07 0%, #0d0a04 100%)",
          border: "3px solid rgba(251, 191, 36, 0.78)",
          boxShadow: "0 38px 95px rgba(0,0,0,0.95), 0 0 85px rgba(245, 158, 11, 0.42)",
          padding: "32px 38px",
          transform: `perspective(1200px) rotateY(${rotY.toFixed(2)}deg) rotateX(5deg) scale(${interpolate(entrada, [0, 1], [0.88, 1]).toFixed(3)})`,
          opacity: interpolate(entrada, [0, 0.25], [0, 1], { extrapolateRight: "clamp" }),
        }}
      >
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "linear-gradient(115deg, transparent 35%, rgba(254, 243, 199, 0.14) 50%, transparent 65%)",
            transform: `translateX(${brilloSheen.toFixed(0)}%)`,
            pointerEvents: "none",
          }}
        />
        <div style={{ fontSize: 21, fontWeight: 800, letterSpacing: "0.14em", color: "#fcd34d", marginBottom: 10 }}>
          {modo === "acciones" ? "BÓVEDA PRIVADA · TÍTULO MAYORITARIO" : "ACTA DE DIRECTORIO · HACE 2 AÑOS"}
        </div>
        {modo === "acciones" ? (
          <>
            <div style={{ fontSize: 96, fontWeight: 900, color: "#fbbf24", lineHeight: 1, textShadow: "0 0 38px rgba(251,191,36,0.55)" }}>
              {pct}%
            </div>
            <div style={{ fontSize: 31, fontWeight: 800, color: "#ffffff", marginTop: 10 }}>
              Acciones del Negocio Real + Terreno Central
            </div>
          </>
        ) : (
          <>
            <div style={{ fontSize: 44, fontWeight: 900, color: "#ffffff", lineHeight: 1.15, marginBottom: 14 }}>
              DIRECCIÓN GENERAL EN SILENCIO
            </div>
            <div
              style={{
                backgroundColor: "rgba(251, 191, 36, 0.14)",
                border: "1.5px solid rgba(251, 191, 36, 0.48)",
                borderRadius: 16,
                padding: "16px 20px",
                fontSize: 24,
                fontWeight: 700,
                color: "#fef3c7",
              }}
            >
              Firma autorizada y control total del grupo
            </div>
          </>
        )}
      </div>
    </div>
  );
};

const BotonEmbargoDilema: React.FC<{ frameLocal: number }> = ({ frameLocal }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 170 } });
  const pulso = 1 + Math.sin(frameLocal * 0.22) * 0.035;
  const onda = (frameLocal % 36) / 36;

  return (
    <div
      style={{
        position: "absolute",
        left: 100,
        right: 100,
        bottom: 505,
        zIndex: 25,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        transform: `translateY(${interpolate(entrada, [0, 1], [44, 0]).toFixed(1)}px) scale(${(interpolate(entrada, [0, 1], [0.9, 1]) * pulso).toFixed(3)})`,
      }}
    >
      <div
        style={{
          position: "relative",
          width: "100%",
          background: "linear-gradient(135deg, #d97706 0%, #991b1b 100%)",
          border: "2.5px solid rgba(253, 230, 138, 0.78)",
          borderRadius: 24,
          padding: "24px 32px",
          textAlign: "center",
          boxShadow: "0 20px 55px rgba(0,0,0,0.88), 0 0 65px rgba(245, 158, 11, 0.45)",
        }}
      >
        <div style={{ fontSize: 20, fontWeight: 800, letterSpacing: "0.14em", color: "rgba(254,243,199,0.9)", marginBottom: 6 }}>
          ORDEN JUDICIAL LISTA
        </div>
        <div style={{ fontSize: 37, fontWeight: 900, color: "#ffffff", letterSpacing: "-0.01em" }}>
          EJECUTAR CLÁUSULA DE EMBARGO
        </div>
        <div
          style={{
            position: "absolute",
            right: 36,
            bottom: -16,
            width: 44,
            height: 44,
            borderRadius: "50%",
            border: "3px solid rgba(254, 243, 199, 0.9)",
            transform: `scale(${interpolate(onda, [0, 1], [0.6, 1.8]).toFixed(2)})`,
            opacity: interpolate(onda, [0, 0.25, 1], [0, 0.9, 0]),
          }}
        />
      </div>
    </div>
  );
};

// ------------------------------------------------------------------ Subcomponentes Cap 04

const LlamadaDirector3D: React.FC<{
  modo: "entrante" | "colgada";
  frameLocal: number;
  progreso: number;
}> = ({ modo, frameLocal, progreso }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 180 } });
  const rotY = interpolate(progreso, [0, 1], [-8, 5]);
  const pulsoVerde = 1 + Math.sin(frameLocal * 0.26) * 0.08;
  const onda = (frameLocal % 30) / 30;

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        zIndex: 24,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          position: "relative",
          width: 680,
          marginTop: 70,
          borderRadius: 28,
          background: "linear-gradient(160deg, #0d1d17 0%, #070b0a 100%)",
          border: `2.5px solid ${modo === "entrante" ? "rgba(52, 211, 153, 0.8)" : "rgba(251, 191, 36, 0.72)"}`,
          boxShadow: "0 36px 90px rgba(0,0,0,0.92), 0 0 75px rgba(16, 185, 129, 0.34)",
          padding: "30px 36px",
          transform: `perspective(1100px) rotateY(${rotY.toFixed(2)}deg) rotateX(5deg) scale(${interpolate(entrada, [0, 1], [0.88, 1]).toFixed(3)})`,
          opacity: interpolate(entrada, [0, 0.25], [0, 1], { extrapolateRight: "clamp" }),
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
          <span
            style={{
              fontSize: 20,
              fontWeight: 800,
              letterSpacing: "0.12em",
              color: modo === "entrante" ? "#6ee7b7" : "#fcd34d",
            }}
          >
            {modo === "entrante" ? "● LLAMADA ENTRANTE · 10:14 PM" : "LLAMADA FINALIZADA · 04:18"}
          </span>
          <span style={{ fontSize: 19, fontWeight: 700, color: "rgba(255,255,255,0.6)" }}>PRIVADO</span>
        </div>

        <div style={{ fontSize: 40, fontWeight: 900, color: "#ffffff", lineHeight: 1.18, marginBottom: 8 }}>
          Director General · Cliente Estrella
        </div>
        <div style={{ fontSize: 24, color: "rgba(255,255,255,0.78)", fontWeight: 500, marginBottom: 20 }}>
          {modo === "entrante" ? "¿Por qué ya no estás en la cuenta?" : "El lunes a primera hora cancelamos con él."}
        </div>

        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "flex", gap: 8, alignItems: "flex-end", height: 32 }}>
            {[0, 1, 2, 3, 4, 5].map((bar) => {
              const h = modo === "entrante" ? 12 + Math.abs(Math.sin(frameLocal * 0.28 + bar * 0.9)) * 20 : 10;
              return (
                <div
                  key={bar}
                  style={{
                    width: 7,
                    height: h,
                    borderRadius: 4,
                    backgroundColor: modo === "entrante" ? "#34d399" : "#fbbf24",
                  }}
                />
              );
            })}
          </div>
          <div style={{ position: "relative", width: 64, height: 64 }}>
            {modo === "entrante" && (
              <div
                style={{
                  position: "absolute",
                  inset: -8,
                  borderRadius: "50%",
                  border: "2.5px solid #34d399",
                  transform: `scale(${interpolate(onda, [0, 1], [0.9, 1.55]).toFixed(2)})`,
                  opacity: interpolate(onda, [0, 0.2, 1], [0, 0.85, 0]),
                }}
              />
            )}
            <div
              style={{
                width: 64,
                height: 64,
                borderRadius: "50%",
                backgroundColor: modo === "entrante" ? "#10b981" : "#ef4444",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                color: "#ffffff",
                fontSize: 28,
                fontWeight: 900,
                transform: modo === "entrante" ? `scale(${pulsoVerde.toFixed(3)})` : "scale(1)",
              }}
            >
              {modo === "entrante" ? "✓" : "✕"}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

const ContratoCancelado3D: React.FC<{ frameLocal: number; progreso: number }> = ({ frameLocal, progreso }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 15, stiffness: 175 } });
  const frameSello = Math.max(0, frameLocal - Math.round(fps * 0.65));
  const selloSpring = spring({ frame: frameSello, fps, config: { damping: 10, stiffness: 250, mass: 0.55 } });

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        zIndex: 24,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          position: "relative",
          width: 680,
          marginTop: 70,
          borderRadius: 26,
          background: "linear-gradient(170deg, #240c10 0%, #0e0608 100%)",
          border: "2.5px solid rgba(239, 68, 68, 0.78)",
          boxShadow: "0 36px 90px rgba(0,0,0,0.92), 0 0 80px rgba(239, 68, 68, 0.38)",
          padding: "30px 36px",
          transform: `perspective(1100px) rotateX(5deg) scale(${interpolate(entrada, [0, 1], [0.88, 1]).toFixed(3)})`,
          opacity: interpolate(entrada, [0, 0.25], [0, 1], { extrapolateRight: "clamp" }),
        }}
      >
        <div style={{ fontFamily: "'Courier New', monospace", fontSize: 20, fontWeight: 800, color: "#fca5a5", letterSpacing: "0.1em", marginBottom: 10 }}>
          LUNES · 08:00 AM · RESCISIÓN INMEDIATA
        </div>
        <div style={{ fontSize: 38, fontWeight: 900, color: "#ffffff", lineHeight: 1.2, marginBottom: 12 }}>
          Contrato Anual de la Firma
        </div>
        <div style={{ fontSize: 48, fontWeight: 900, color: "#f87171", letterSpacing: "-0.02em", paddingBottom: 14 }}>
          -$2.4M USD
        </div>
        {progreso >= 0.24 && (
          <div
            style={{
              position: "absolute",
              right: 28,
              bottom: 20,
              border: "5px solid #ef4444",
              borderRadius: 12,
              padding: "8px 20px",
              color: "#ef4444",
              fontSize: 30,
              fontWeight: 900,
              letterSpacing: "0.1em",
              backgroundColor: "rgba(127, 29, 29, 0.42)",
              boxShadow: "0 0 32px rgba(239, 68, 68, 0.6)",
              transform: `rotate(-8deg) scale(${interpolate(selloSpring, [0, 1], [1.9, 1]).toFixed(3)})`,
              opacity: interpolate(selloSpring, [0, 0.25], [0, 1], { extrapolateRight: "clamp" }),
            }}
          >
            CANCELADO
          </div>
        )}
      </div>
    </div>
  );
};

const ContratoFirmado3D: React.FC<{
  modo: "propuesta" | "firmado";
  frameLocal: number;
  progreso: number;
}> = ({ modo, frameLocal, progreso }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 170 } });
  const rotY = interpolate(progreso, [0, 1], [-9, 4]);
  const monto =
    modo === "propuesta"
      ? Math.round(
          interpolate(progreso, [0.06, 0.6], [0, 2400000], {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
            easing: Easing.out(Easing.cubic),
          }),
        )
      : 2400000;
  const firmaAncho =
    modo === "firmado"
      ? interpolate(progreso, [0.15, 0.68], [0, 100], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
      : 0;
  const brilloSheen = interpolate(progreso, [0, 1], [-120, 220]);

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        zIndex: 24,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          position: "relative",
          overflow: "hidden",
          width: 680,
          marginTop: 70,
          borderRadius: 28,
          background: "linear-gradient(155deg, #271b07 0%, #0d0a04 100%)",
          border: "3px solid rgba(251, 191, 36, 0.82)",
          boxShadow: "0 38px 95px rgba(0,0,0,0.95), 0 0 85px rgba(245, 158, 11, 0.44)",
          padding: "32px 38px",
          transform: `perspective(1200px) rotateY(${rotY.toFixed(2)}deg) rotateX(5deg) scale(${interpolate(entrada, [0, 1], [0.88, 1]).toFixed(3)})`,
          opacity: interpolate(entrada, [0, 0.25], [0, 1], { extrapolateRight: "clamp" }),
        }}
      >
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "linear-gradient(115deg, transparent 35%, rgba(254, 243, 199, 0.14) 50%, transparent 65%)",
            transform: `translateX(${brilloSheen.toFixed(0)}%)`,
            pointerEvents: "none",
          }}
        />
        <div style={{ fontSize: 21, fontWeight: 800, letterSpacing: "0.14em", color: "#fcd34d", marginBottom: 10 }}>
          {modo === "propuesta" ? "CONTRATO DIRECTO · EMPRESA PROPIA" : "ACUERDO EJECUTIVO · APROBADO"}
        </div>
        <div style={{ fontSize: 56, fontWeight: 900, color: "#fbbf24", lineHeight: 1.05, textShadow: "0 0 32px rgba(251,191,36,0.48)" }}>
          ${monto.toLocaleString("en-US")}
        </div>
        <div style={{ fontSize: 27, fontWeight: 700, color: "#ffffff", marginTop: 10 }}>
          {modo === "propuesta" ? "100% directo sin intermediarios" : "Firmado y sellado esa misma tarde"}
        </div>
        {modo === "firmado" && (
          <div style={{ marginTop: 18 }}>
            <div style={{ height: 6, width: `${firmaAncho.toFixed(0)}%`, borderRadius: 4, backgroundColor: "#34d399" }} />
            <div style={{ marginTop: 10, fontSize: 22, fontWeight: 900, color: "#6ee7b7", letterSpacing: "0.08em" }}>
              ✓ CONTRATO FIRMADO
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

const ChatBloqueo3D: React.FC<{
  modo: "foto" | "bloqueado";
  frameLocal: number;
  progreso: number;
}> = ({ modo, frameLocal, progreso }) => {
  const { fps } = useVideoConfig();
  const entrada = spring({ frame: frameLocal, fps, config: { damping: 14, stiffness: 180 } });
  const rotY = interpolate(progreso, [0, 1], [8, -4]);

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        zIndex: 24,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          width: 660,
          marginTop: 70,
          borderRadius: 28,
          background: "linear-gradient(170deg, #161b26 0%, #090c12 100%)",
          border: `2.5px solid ${modo === "bloqueado" ? "rgba(239, 68, 68, 0.85)" : "rgba(251, 191, 36, 0.72)"}`,
          boxShadow: "0 36px 90px rgba(0,0,0,0.92)",
          padding: "28px 34px",
          transform: `perspective(1100px) rotateY(${rotY.toFixed(2)}deg) rotateX(5deg) scale(${interpolate(entrada, [0, 1], [0.88, 1]).toFixed(3)})`,
          opacity: interpolate(entrada, [0, 0.25], [0, 1], { extrapolateRight: "clamp" }),
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingBottom: 12, borderBottom: "1px solid rgba(255,255,255,0.12)", marginBottom: 16 }}>
          <span style={{ fontSize: 22, fontWeight: 800, color: "#fca5a5" }}>EXJEFE · 7 LLAMADAS PERDIDAS</span>
          <span style={{ fontSize: 19, fontWeight: 700, color: "rgba(255,255,255,0.55)" }}>AHORA</span>
        </div>

        <div style={{ backgroundColor: "rgba(255,255,255,0.08)", borderRadius: 18, padding: "14px 18px", fontSize: 24, fontWeight: 600, color: "rgba(255,255,255,0.88)", marginBottom: 14 }}>
          Por favor vuelve, hablemos de tu comisión...
        </div>

        <div style={{ backgroundColor: "rgba(245, 158, 11, 0.2)", border: "1.5px solid rgba(251, 191, 36, 0.7)", borderRadius: 18, padding: "16px 20px", fontSize: 24, fontWeight: 800, color: "#fef3c7", marginBottom: 16 }}>
          📎 Foto: Contrato_Directo_Firmado.pdf · ✓✓ Leído
        </div>

        {modo === "bloqueado" && (
          <div style={{ backgroundColor: "rgba(185, 28, 28, 0.9)", borderRadius: 16, padding: "14px 18px", textAlign: "center", fontSize: 24, fontWeight: 900, letterSpacing: "0.08em", color: "#ffffff" }}>
            NÚMERO BLOQUEADO PARA SIEMPRE
          </div>
        )}
      </div>
    </div>
  );
};

// ------------------------------------------------------------------ Composición principal

export const ReelSuspenso: React.FC<PropsSuspenso> = (props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const capKey = props.capitulo ?? "cap02";
  const escenas = CAPITULOS_SUSPENSO[capKey] ?? CAP_DEPOSITO_42K;
  const arroba = props.arroba ?? "@808.flix";
  const ops = OPCIONES_POR_CAP[capKey] ?? OPCIONES_POR_CAP.cap02;
  const opcionA = props.opcionA ?? ops.a;
  const opcionB = props.opcionB ?? ops.b;

  const tiempos =
    props.tiempos && props.tiempos.length === escenas.length
      ? props.tiempos
      : escenas.map((e) => DURACION_POR_DEFECTO(e.voz ?? e.texto));

  let cursor = 0;
  const tramos = escenas.map((escena, i) => {
    const inicio = cursor;
    const duracion = tiempos[i];
    cursor += duracion;
    return { i, escena, inicio, fin: cursor, duracion };
  });

  const seg = frame / fps;
  const tramoActual = tramos.find((t) => seg >= t.inicio && seg < t.fin) ?? tramos[tramos.length - 1];
  const frameLocal = Math.max(0, Math.round((seg - tramoActual.inicio) * fps));
  const progreso = Math.min(1, Math.max(0, (seg - tramoActual.inicio) / Math.max(0.1, tramoActual.duracion)));

  const { escena } = tramoActual;
  const [zIni, zFin] = escena.zoom ?? [1.03, 1.12];
  const scaleFondo = interpolate(progreso, [0, 1], [zIni, zFin], {
    easing: Easing.bezier(0.25, 0.1, 0.25, 1),
  });

  const esVibracionHook = escena.tipo === "iphone_deposito" && progreso < 0.18;
  const esVibracionSusto = escena.tipo === "mensaje_oculto" && progreso < 0.24;
  const esImpactoSello =
    (escena.tipo === "clausula_deuda" && Math.abs(progreso - 0.34) < 0.07) ||
    (escena.tipo === "lunes_cancelacion" && Math.abs(progreso - 0.3) < 0.07) ||
    (escena.tipo === "b_perilla_gira" && Math.abs(progreso - 0.32) < 0.09);
  const esImpactoGiro =
    (escena.tipo === "giro_llave" && progreso < 0.16) ||
    (escena.tipo === "llamada_cliente" && progreso < 0.18) ||
    (escena.tipo === "b_mensaje_saben" && progreso < 0.22);
  const shakeX =
    (escena.tipo === "puerta_golpes" && (Math.abs(progreso - 0.35) < 0.08 || Math.abs(progreso - 0.55) < 0.08)) ||
    esImpactoSello
      ? Math.sin(frame * 2.4) * 9
      : escena.tipo === "telefono_timbre_3" ||
          escena.tipo === "iphone_vibra" ||
          esVibracionHook ||
          esVibracionSusto ||
          esImpactoGiro
        ? Math.sin(frame * 2.2) * 4.5
        : Math.sin(frame * 0.045) * 3.5;
  const shakeY = Math.cos(frame * 0.035) * 2.5;

  const cutDeposito = 0.46;
  const cutMensaje = 0.42;
  const enCorte3DDeposito = escena.tipo === "iphone_deposito" && progreso >= cutDeposito;
  const enCorte3DMensaje = escena.tipo === "mensaje_oculto" && progreso >= cutMensaje;

  const oscurecerFondo =
    escena.tipo === "pasillo_apagon"
      ? interpolate(progreso, [0.42, 0.48, 0.54, 0.65, 1], [0.1, 0.65, 0.2, 0.72, 0.78])
      : escena.tipo === "postit_reglas" ||
          escena.tipo === "reloj_0217" ||
          escena.tipo === "timer_0900" ||
          escena.tipo === "timer_0060"
        ? 0.62
        : enCorte3DDeposito ||
            enCorte3DMensaje ||
            escena.tipo === "mensaje_error" ||
            escena.tipo === "app_banco" ||
            escena.tipo === "iphone_vibra" ||
            escena.tipo === "b_apagon" ||
            escena.tipo === "b_captura_prueba" ||
            escena.tipo === "b_911_responde" ||
            escena.tipo === "b_policia_explica" ||
            escena.tipo === "b_trampa_revelada" ||
            escena.tipo === "b_cuenta_congelada" ||
            escena.tipo === "b_cierre_p2" ||
            escena.tipo === "entrega_caja" ||
            escena.tipo === "risas_salon" ||
            escena.tipo === "clausula_deuda" ||
            escena.tipo === "trampa_terreno" ||
            escena.tipo === "acciones_empresa" ||
            escena.tipo === "silencio_manejo" ||
            escena.tipo === "llamada_cliente" ||
            escena.tipo === "verdad_directa" ||
            escena.tipo === "lunes_cancelacion" ||
            escena.tipo === "propuesta_agencia" ||
            escena.tipo === "decision_tomada" ||
            escena.tipo === "exjefe_rogando" ||
            escena.tipo === "bloqueo_final"
          ? 0.44
          : escena.tipo === "opcion_a" || escena.tipo === "opcion_b" || escena.tipo === "cierre_voto"
            ? 0.52
            : 0.1;

  const tramoOpA = tramos.find((t) => t.escena.tipo === "opcion_a");
  const tramoOpB = tramos.find((t) => t.escena.tipo === "opcion_b");
  const mostrarA = tramoOpA ? seg >= tramoOpA.inicio : false;
  const mostrarB = tramoOpB ? seg >= tramoOpB.inicio : false;
  const frameOpA = tramoOpA ? Math.round(tramoOpA.inicio * fps) : 0;
  const frameOpB = tramoOpB ? Math.round(tramoOpB.inicio * fps) : 0;

  const segRegresivo9 = Math.max(0, 59 - Math.floor(frameLocal / fps));
  const segRegresivo60 = Math.max(1, 59 - Math.floor(frameLocal / fps));

  const frameCorteDeposito = Math.max(0, frameLocal - Math.round(tramoActual.duracion * cutDeposito * fps));
  const frameCorteMensaje = Math.max(0, frameLocal - Math.round(tramoActual.duracion * cutMensaje * fps));
  const pulsoVerdeHook =
    escena.tipo === "iphone_deposito" && !enCorte3DDeposito
      ? 0.14 + 0.14 * Math.sin(frameLocal * 0.35)
      : 0;
  const pulsoRojoUrgencia =
    escena.tipo === "timer_0060" ||
    escena.tipo === "mensaje_amenaza" ||
    escena.tipo === "b_pasos_porche" ||
    escena.tipo === "b_perilla_gira" ||
    escena.tipo === "b_mensaje_saben" ||
    escena.tipo === "clausula_deuda" ||
    escena.tipo === "dilema_contrato" ||
    escena.tipo === "lunes_cancelacion"
      ? 0.18 + 0.16 * Math.abs(Math.sin(frameLocal * 0.25))
      : 0;
  const tinteFrioCap03 =
    escena.tipo === "cuidado_anos" ||
    escena.tipo === "burla_navidad" ||
    escena.tipo === "lectura_escrituras" ||
    (escena.tipo === "caja_hook" && progreso < 0.45) ||
    (escena.tipo === "risas_salon" && progreso < 0.35) ||
    escena.tipo === "despido_hook" ||
    escena.tipo === "tres_anos_trabajo" ||
    escena.tipo === "jefe_roba_credito" ||
    escena.tipo === "salida_lluvia"
      ? 0.24
      : 0;
  const pulsoDoradoCap03 =
    (escena.tipo === "caja_hook" && progreso >= 0.45) ||
    (escena.tipo === "risas_salon" && progreso >= 0.35) ||
    escena.tipo === "giro_llave" ||
    escena.tipo === "acciones_empresa" ||
    escena.tipo === "silencio_manejo" ||
    escena.tipo === "silencio_sala" ||
    escena.tipo === "secreto_confianza" ||
    escena.tipo === "propuesta_agencia" ||
    escena.tipo === "decision_tomada" ||
    escena.tipo === "remate_final"
      ? 0.28 + 0.12 * Math.sin(frameLocal * 0.2)
      : capKey === "cap03" && (escena.tipo === "opcion_a" || escena.tipo === "opcion_b" || escena.tipo === "cierre_voto")
        ? 0.2
        : 0;
  const sirenaAzul =
    escena.tipo === "b_sirenas_luces" || escena.tipo === "b_corren_carro"
      ? 0.32 + 0.24 * Math.sin(frame * 0.48)
      : escena.tipo === "opcion_b" || escena.tipo === "cierre_voto"
        ? 0.14 + 0.12 * Math.sin(frame * 0.22)
        : 0;
  const flickerVentana =
    escena.tipo === "ventana_mira" ? 0.94 + 0.08 * Math.sin(frameLocal * 0.45) : 1;

  return (
    <AbsoluteFill style={{ backgroundColor: "#040507", overflow: "hidden", fontFamily: FUENTE }}>
      <AbsoluteFill
        style={{
          transformOrigin: escena.origenZoom ?? "50% 50%",
          transform: `translate3d(${shakeX.toFixed(1)}px, ${shakeY.toFixed(1)}px, 0) scale(${scaleFondo.toFixed(4)})`,
        }}
      >
        <Img
          src={staticFile(escena.imagen)}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            filter:
              escena.tipo === "cam4_static" ||
              escena.tipo === "cam4_abierta" ||
              escena.tipo === "cam_carro_cctv" ||
              escena.tipo === "cam_carro_zoom" ||
              escena.tipo === "b_puerta_bajan" ||
              escena.tipo === "b_corren_carro"
                ? "contrast(1.22) saturate(0.45)"
                : tinteFrioCap03 > 0
                  ? "contrast(1.12) saturate(0.84)"
                  : pulsoDoradoCap03 > 0
                    ? "contrast(1.1) saturate(1.14)"
                    : `contrast(1.08) brightness(${flickerVentana.toFixed(3)})`,
          }}
        />
      </AbsoluteFill>

      <AbsoluteFill style={{ backgroundColor: "#020408", opacity: oscurecerFondo }} />

      {/* Iluminación atmosférica dinámica según escena */}
      {tinteFrioCap03 > 0 && (
        <AbsoluteFill
          style={{
            background: "radial-gradient(circle at 50% 45%, rgba(56, 189, 248, 0.24) 0%, rgba(15, 23, 42, 0.65) 100%)",
            opacity: tinteFrioCap03,
            pointerEvents: "none",
          }}
        />
      )}
      {pulsoDoradoCap03 > 0 && (
        <AbsoluteFill
          style={{
            background: "radial-gradient(circle at 50% 52%, rgba(251, 191, 36, 0.48) 0%, transparent 64%)",
            opacity: pulsoDoradoCap03,
            pointerEvents: "none",
          }}
        />
      )}
      {pulsoVerdeHook > 0 && (
        <AbsoluteFill
          style={{
            background: "radial-gradient(circle at 48% 62%, rgba(16, 185, 129, 0.55) 0%, transparent 55%)",
            opacity: pulsoVerdeHook,
            pointerEvents: "none",
          }}
        />
      )}
      {escena.tipo === "reloj_0214" && (
        <AbsoluteFill
          style={{
            background: "radial-gradient(circle at 42% 58%, rgba(239, 68, 68, 0.45) 0%, transparent 48%)",
            opacity: 0.42 + 0.22 * Math.sin(frameLocal * 0.24),
            pointerEvents: "none",
          }}
        />
      )}
      {pulsoRojoUrgencia > 0 && (
        <AbsoluteFill
          style={{
            background: "radial-gradient(circle at 50% 50%, transparent 42%, rgba(220, 38, 38, 0.55) 100%)",
            opacity: pulsoRojoUrgencia,
            pointerEvents: "none",
          }}
        />
      )}
      {sirenaAzul > 0 && (
        <AbsoluteFill
          style={{
            background:
              "radial-gradient(circle at 12% 45%, rgba(59, 130, 246, 0.45) 0%, transparent 45%), radial-gradient(circle at 88% 45%, rgba(239, 68, 68, 0.35) 0%, transparent 45%)",
            opacity: sirenaAzul,
            pointerEvents: "none",
          }}
        />
      )}

      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(0,0,0,0.85) 0%, rgba(0,0,0,0.16) 28%, rgba(0,0,0,0.08) 62%, rgba(0,0,0,0.86) 100%)",
          pointerEvents: "none",
        }}
      />

      {/* Overlays Cap 01 */}
      {escena.tipo === "postit_reglas" && (
        <PostItReglas
          titulo={props.tituloPostIt ?? "TURNO NOCTURNO · REGLAS"}
          reglas={
            props.reglasPostIt ?? [
              "1. A las 2:00 AM apaga el pasillo B.",
              "2. No preguntes si tocan después de las 3.",
              "3. Si el teléfono suena >3 veces, desconéctalo.",
            ]
          }
          frameLocal={frameLocal}
        />
      )}
      {escena.tipo === "reloj_0217" && <RelojDigital texto="02:17" frameLocal={frameLocal} />}
      {(escena.tipo === "cam4_static" || escena.tipo === "cam4_abierta") && (
        <OverlayCCTV
          frameLocal={frameLocal}
          conEstatica={escena.tipo === "cam4_static"}
          etiqueta={`CAM 4 · PASILLO B · 02:17:${String(14 + Math.floor(frameLocal / fps)).padStart(2, "0")}`}
        />
      )}
      {(escena.tipo === "telefono_timbre_1" || escena.tipo === "telefono_timbre_3") && (
        <OndasTimbre frameLocal={frameLocal} intenso={escena.tipo === "telefono_timbre_3"} />
      )}

      {/* Overlays Cap 02 */}
      {escena.tipo === "iphone_deposito" && !enCorte3DDeposito && (
        <NotificacionHook frameLocal={frameLocal} />
      )}
      {enCorte3DDeposito && (
        <IphonePantalla
          modo="deposito"
          frameLocal={frameCorteDeposito}
          progreso={(progreso - cutDeposito) / (1 - cutDeposito)}
        />
      )}
      {enCorte3DMensaje && (
        <IphonePantalla
          modo="mensaje_1"
          frameLocal={frameCorteMensaje}
          progreso={(progreso - cutMensaje) / (1 - cutMensaje)}
        />
      )}
      {escena.tipo === "mensaje_error" && (
        <IphonePantalla modo="mensaje_2" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "mensaje_amenaza" && <BannerAmenaza frameLocal={frameLocal} />}
      {escena.tipo === "app_banco" && (
        <IphonePantalla modo="banco" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "iphone_vibra" && (
        <IphonePantalla modo="vibra" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "puerta_dilema" && <BotonTransferirDilema frameLocal={frameLocal} />}
      {escena.tipo === "timer_0900" && (
        <RelojDigital
          texto={`08:${String(segRegresivo9).padStart(2, "0")}`}
          frameLocal={frameLocal}
          subtexto="TIEMPO RESTANTE"
        />
      )}
      {escena.tipo === "timer_0060" && (
        <RelojDigital
          texto={`00:${String(segRegresivo60).padStart(2, "0")}`}
          frameLocal={frameLocal}
          subtexto="QUEDAN 60 SEGUNDOS"
          latido
        />
      )}
      {(escena.tipo === "cam_carro_cctv" || escena.tipo === "cam_carro_zoom") && (
        <OverlayCCTV
          frameLocal={frameLocal}
          conEstatica={escena.tipo === "cam_carro_cctv"}
          etiqueta={`CAM 1 · ENTRADA · 02:19:${String(44 + Math.floor(frameLocal / fps)).padStart(2, "0")}`}
        />
      )}
      {escena.tipo === "cam_carro_zoom" && <ReticleCCTV frameLocal={frameLocal} />}

      {/* Overlays Cap 02 Parte 2 (Opción B) */}
      {escena.tipo === "b_apagon" && progreso >= 0.25 && (
        <TarjetaContextoCap03
          etiqueta="OPCIÓN B · 02:20 AM"
          titulo="Llamando al 911"
          detalle="Luces apagadas · Volumen al mínimo"
          tono="frio"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.25 * fps))}
          progreso={(progreso - 0.25) / 0.75}
        />
      )}
      {escena.tipo === "b_captura_prueba" && progreso >= 0.28 && (
        <TarjetaContextoCap03
          etiqueta="EVIDENCIA GUARDADA"
          titulo="+$42,000 · Cuenta ***4819"
          detalle="Captura de pantalla y chat respaldados"
          tono="dorado"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.28 * fps))}
          progreso={(progreso - 0.28) / 0.72}
        />
      )}
      {(escena.tipo === "b_puerta_bajan" || escena.tipo === "b_corren_carro") && (
        <OverlayCCTV
          frameLocal={frameLocal}
          conEstatica={escena.tipo === "b_puerta_bajan"}
          etiqueta={
            escena.tipo === "b_puerta_bajan"
              ? `CAM 1 · ENTRADA · 02:21:${String(12 + Math.floor(frameLocal / fps)).padStart(2, "0")}`
              : `CAM 1 · PATRULLA EN ESCENA · 02:23:${String(18 + Math.floor(frameLocal / fps)).padStart(2, "0")}`
          }
        />
      )}
      {escena.tipo === "b_puerta_bajan" && (
        <ReticleCCTV frameLocal={frameLocal} etiqueta="2 SUJETOS AVANZANDO" />
      )}
      {escena.tipo === "b_911_responde" && progreso >= 0.22 && (
        <TarjetaContextoCap03
          etiqueta="911 · EN LÍNEA"
          titulo="Patrulla a 2 cuadras"
          detalle="No abras la puerta · Mantén la llamada"
          tono="frio"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.22 * fps))}
          progreso={(progreso - 0.22) / 0.78}
        />
      )}
      {escena.tipo === "b_mensaje_saben" && (
        <BannerAmenaza frameLocal={frameLocal} mensaje="Sabemos que llamaste. Ya es tarde." />
      )}
      {escena.tipo === "b_policia_explica" && progreso >= 0.3 && (
        <TarjetaContextoCap03
          etiqueta="REPORTE POLICIAL · 02:26 AM"
          titulo="Banda de lavado interceptada"
          detalle="Mismo patrón en 7 cuentas esta semana"
          tono="frio"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.3 * fps))}
          progreso={(progreso - 0.3) / 0.7}
        />
      )}
      {escena.tipo === "b_trampa_revelada" && progreso >= 0.25 && (
        <TarjetaContextoCap03
          etiqueta="TRAMPA DETECTADA"
          titulo="Operación de lavado"
          detalle="Si devolvías el dinero, el rastro quedaba a tu nombre"
          tono="rojo"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.25 * fps))}
          progreso={(progreso - 0.25) / 0.75}
        />
      )}
      {escena.tipo === "b_cuenta_congelada" && progreso >= 0.25 && (
        <TarjetaContextoCap03
          etiqueta="OPCIÓN A EVITADA"
          titulo="Cuenta protegida"
          detalle="$42,000 congelados como evidencia oficial"
          tono="dorado"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.25 * fps))}
          progreso={(progreso - 0.25) / 0.75}
        />
      )}
      {escena.tipo === "b_cierre_p2" && progreso >= 0.3 && (
        <TarjetaContextoCap03
          etiqueta="CASO CERRADO · OPCIÓN B"
          titulo="La prueba salvó tu nombre"
          detalle="Fin del capítulo 2"
          tono="dorado"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.3 * fps))}
          progreso={(progreso - 0.3) / 0.7}
        />
      )}

      {/* Overlays Cap 03 */}
      {escena.tipo === "caja_hook" && progreso >= 0.42 && (
        <TarjetaContextoCap03
          etiqueta="TESTAMENTO · LEGADO #01"
          titulo="Solo una caja oxidada"
          detalle="Con llave maestra y sobre sellado"
          tono="dorado"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.42 * fps))}
          progreso={(progreso - 0.42) / 0.58}
        />
      )}
      {escena.tipo === "cuidado_anos" && progreso >= 0.4 && (
        <TarjetaContextoCap03
          etiqueta="4 AÑOS SIN FALTAR"
          titulo="El único a su lado"
          detalle="Citas médicas · Noches de hospital"
          tono="frio"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.4 * fps))}
          progreso={(progreso - 0.4) / 0.6}
        />
      )}
      {escena.tipo === "burla_navidad" && progreso >= 0.4 && (
        <TarjetaContextoCap03
          etiqueta="NAVIDAD EN FAMILIA"
          titulo="Solo venían por plata"
          detalle="Ropa sencilla · Carro viejo"
          tono="frio"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.4 * fps))}
          progreso={(progreso - 0.4) / 0.6}
        />
      )}
      {escena.tipo === "lectura_escrituras" && progreso >= 0.38 && (
        <TarjetaContextoCap03
          etiqueta="LECTURA OFICIAL"
          titulo="Mansión + Locales Comerciales"
          detalle="Entregados a los tíos entre risas"
          tono="frio"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.38 * fps))}
          progreso={(progreso - 0.38) / 0.62}
        />
      )}
      {escena.tipo === "entrega_caja" && progreso >= 0.32 && (
        <SobreAbriendose3D
          modo="cerrado"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.32 * fps))}
          progreso={(progreso - 0.32) / 0.68}
        />
      )}
      {escena.tipo === "risas_salon" && (
        <SobreAbriendose3D modo="abriendo" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "clausula_deuda" && (
        <SelloEmbargoDocumento modo="embargo" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "trampa_terreno" && (
        <SelloEmbargoDocumento modo="terreno" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "giro_llave" && (
        <TarjetaContextoCap03
          etiqueta="ACCESO AUTORIZADO · BÓVEDA #142B"
          titulo="La llave abría la bóveda real"
          detalle="Caja privada del banco central"
          tono="dorado"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "acciones_empresa" && (
        <TarjetaBovedaAcciones modo="acciones" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "silencio_manejo" && (
        <TarjetaBovedaAcciones modo="directorio" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "silencio_sala" && progreso >= 0.38 && (
        <TarjetaContextoCap03
          etiqueta="SILENCIO ABSOLUTO EN LA SALA"
          titulo="Ahora me rogaban un rescate"
          detalle="3 llamadas entrantes · Sin respuesta"
          tono="rojo"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.38 * fps))}
          progreso={(progreso - 0.38) / 0.62}
        />
      )}
      {escena.tipo === "dilema_contrato" && <BotonEmbargoDilema frameLocal={frameLocal} />}

      {/* Overlays Cap 04 (historia cerrada sin pregunta final) */}
      {escena.tipo === "despido_hook" && progreso >= 0.4 && (
        <TarjetaContextoCap03
          etiqueta="VIERNES · 5:45 PM"
          titulo="Despedido frente a todos"
          detalle="Para quedarse con mi comisión"
          tono="frio"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.4 * fps))}
          progreso={(progreso - 0.4) / 0.6}
        />
      )}
      {escena.tipo === "tres_anos_trabajo" && progreso >= 0.38 && (
        <TarjetaContextoCap03
          etiqueta="3 AÑOS SIN FALTAR"
          titulo="La cuenta más grande"
          detalle="Sostenida por mí hasta medianoche"
          tono="frio"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.38 * fps))}
          progreso={(progreso - 0.38) / 0.62}
        />
      )}
      {escena.tipo === "jefe_roba_credito" && progreso >= 0.38 && (
        <TarjetaContextoCap03
          etiqueta="JUNTA DIRECTIVA"
          titulo="Nadie aquí te va a extrañar"
          detalle="Mi proyecto presentado como suyo"
          tono="frio"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.38 * fps))}
          progreso={(progreso - 0.38) / 0.62}
        />
      )}
      {escena.tipo === "secreto_confianza" && progreso >= 0.25 && (
        <TarjetaContextoCap03
          etiqueta="CUENTA ESTRELLA · $2.4M/AÑO"
          titulo="Solo confiaba en mí"
          detalle="Trato directo desde el primer día"
          tono="dorado"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.25 * fps))}
          progreso={(progreso - 0.25) / 0.75}
        />
      )}
      {escena.tipo === "llamada_cliente" && (
        <LlamadaDirector3D modo="entrante" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "verdad_directa" && (
        <LlamadaDirector3D modo="colgada" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "lunes_cancelacion" && (
        <ContratoCancelado3D frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "propuesta_agencia" && (
        <ContratoFirmado3D modo="propuesta" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "decision_tomada" && (
        <ContratoFirmado3D modo="firmado" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "exjefe_rogando" && (
        <ChatBloqueo3D modo="foto" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "bloqueo_final" && (
        <ChatBloqueo3D modo="bloqueado" frameLocal={frameLocal} progreso={progreso} />
      )}
      {escena.tipo === "remate_final" && progreso >= 0.38 && (
        <TarjetaContextoCap03
          etiqueta="EMPRESA PROPIA · DÍA 1"
          titulo="El que gritaba se quedó solo"
          detalle="Contrato directo firmado"
          tono="dorado"
          frameLocal={Math.max(0, frameLocal - Math.round(tramoActual.duracion * 0.38 * fps))}
          progreso={(progreso - 0.38) / 0.62}
        />
      )}

      {/* Overlays Cap 05: Las dos velas */}
      {escena.tipo === "v_pastel_velas" && (
        <TarjetaContextoCap03
          etiqueta="COMEDOR · CUMPLEAÑOS"
          titulo="Dos velas: un 1 y un 7"
          detalle="Feliz cumpleaños, Robin"
          tono="frio"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "v_guardar_dato" && (
        <TarjetaContextoCap03
          etiqueta="GUÁRDATE ESTE DATO"
          titulo="1  ·  7"
          detalle="Recuerda el orden de las velas"
          tono="dorado"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "v_manos_raras" && (
        <TarjetaContextoCap03
          etiqueta="EFECTO SECUNDARIO"
          titulo="Piel arrugada en las manos"
          detalle="¿Por qué se ven así a los 17?"
          tono="frio"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "v_velas_71" && (
        <TarjetaContextoCap03
          etiqueta="CAMBIO DE ORDEN"
          titulo="1 · 7  →  7 · 1"
          detalle="Las velas estaban al revés"
          tono="rojo"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "v_remate_71" && (
        <TarjetaContextoCap03
          etiqueta="LA VERDAD"
          titulo="Tienes 71 años, Robin"
          detalle="No estás en un psiquiátrico"
          tono="rojo"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}

      {/* Overlays Cap 06: La chaqueta de Bill */}
      {escena.tipo === "c_guardar_bill" && (
        <TarjetaContextoCap03
          etiqueta="GUÁRDATE ESTE NOMBRE"
          titulo="BILL"
          detalle="Su hermano mayor"
          tono="dorado"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "c_chaqueta_sangre" && (
        <TarjetaContextoCap03
          etiqueta="EVIDENCIA #01"
          titulo="Chaqueta de Bill con sangre"
          detalle="Encontrada en el bosque"
          tono="rojo"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "c_debajo_cama" && (
        <TarjetaContextoCap03
          etiqueta="CONFESIÓN DE ROY"
          titulo="La escondí debajo de mi cama"
          detalle="Declaración grabada"
          tono="frio"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "c_grito_error" && (
        <TarjetaContextoCap03
          etiqueta="ERROR EN EL GUIÓN"
          titulo="No debajo de tu cama"
          detalle="En el bosque. Piensa."
          tono="rojo"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "c_revelacion_bill" && (
        <TarjetaContextoCap03
          etiqueta="NO ERA LA POLICÍA"
          titulo="Era Bill ensayando con él"
          detalle="Para que Roy cargue con el crimen"
          tono="rojo"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}

      {/* Overlays Cap 07: El retraso de 15 minutos */}
      {escena.tipo === "r_guardar_resenas" && (
        <TarjetaContextoCap03
          etiqueta="GUÁRDATE ESTE DATO"
          titulo="Nunca leyó las reseñas"
          detalle="Cámara barata frente a su cama"
          tono="dorado"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "r_alerta_noche" && (
        <TarjetaContextoCap03
          etiqueta="REC ● CÁMARA CUARTO"
          titulo="Movimiento detectado"
          detalle="Hace un momento"
          tono="frio"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "r_intruso_lente" && (
        <TarjetaContextoCap03
          etiqueta="EN PANTALLA"
          titulo="Un hombre sonriendo al lente"
          detalle="Pero el cuarto está vacío"
          tono="rojo"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "r_lee_resena" && (
        <TarjetaContextoCap03
          etiqueta="RESEÑA ★☆☆☆☆"
          titulo="Retraso de 15 minutos"
          detalle="Lo que ves ya pasó hace rato"
          tono="dorado"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "r_debajo_cama" && (
        <TarjetaContextoCap03
          etiqueta="HACE 15 MINUTOS"
          titulo="Se metió debajo de tu cama"
          detalle="Guiñando un ojo al lente"
          tono="rojo"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}
      {escena.tipo === "r_yo_entrando" && (
        <TarjetaContextoCap03
          etiqueta="TIEMPO REAL"
          titulo="Está debajo de ti ahora mismo"
          detalle="Lee siempre las reseñas"
          tono="rojo"
          frameLocal={frameLocal}
          progreso={progreso}
        />
      )}

      {/* Tarjetas A vs B */}
      {mostrarA && (
        <TarjetaDecision
          letra="A"
          texto={opcionA}
          color="#ef4444"
          frameEntrada={frameOpA}
          top={760}
          pulso={escena.tipo === "cierre_voto"}
        />
      )}
      {mostrarB && (
        <TarjetaDecision
          letra="B"
          texto={opcionB}
          color="#3b82f6"
          frameEntrada={frameOpB}
          top={1030}
          pulso={escena.tipo === "cierre_voto"}
        />
      )}

      <SubtituloSuperior
        texto={escena.texto}
        progreso={progreso}
        duracionSeg={tramoActual.duracion}
        frameLocal={frameLocal}
      />

      <div
        style={{
          position: "absolute",
          bottom: 405,
          left: 0,
          right: 0,
          textAlign: "center",
          fontFamily: FUENTE,
          fontSize: 28,
          fontWeight: 600,
          letterSpacing: "0.03em",
          color: "rgba(255,255,255,0.48)",
          textShadow: "0 2px 10px rgba(0,0,0,0.9)",
          zIndex: 28,
        }}
      >
        {arroba}
      </div>
    </AbsoluteFill>
  );
};
