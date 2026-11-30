import React from "react";
import { Img, staticFile } from "remotion";

/**
 * PIEZAS del formato "objeto en pantalla" — aprendido de @algoncyx.labs (EP.x/56), que es el
 * estilo que más se repite en los reels que Raymond guardó (`contexto/referencias_video`,
 * grabación de las 1.03 p.m., tramo 150-200 s).
 *
 * Por qué este formato y no otro, después de seis intentos:
 *  - **No tiene personajes.** Ese fue el techo de los seis formatos anteriores: dibujar gente
 *    con código no alcanza la calidad de una referencia dibujada a mano, y ya lo probamos
 *    cinco veces. Aquí el protagonista es un objeto, y un objeto SÍ se dibuja con geometría.
 *  - **Es lo que vende El Socio.** Fichas, pantallas, correos, agendas, catálogos: el objeto
 *    que resuelve el problema del cliente ES una interfaz o un documento.
 *  - **La coherencia es por construcción.** Zonas seguras, badge, paleta, posición del
 *    subtítulo y tamaño de los objetos salen de estas constantes, no del pulso de nadie.
 *
 * Regla de composición que copia la referencia: UN objeto por frase, y los objetos se
 * ACUMULAN en pantalla mientras la frase avanza, en vez de reemplazarse.
 */

// ---------------------------------------------------------------- constantes del formato

export const LIENZO = { w: 1080, h: 1920 };

/** Zona segura de Reels: la interfaz de Instagram tapa 220 arriba y 380 abajo. */
export const SEGURO = { arriba: 230, abajo: 400 };

export const PALETA = {
  fondo: "#08080b",
  fondoAlto: "#101016",
  texto: "#f4f1ea",
  textoApagado: "#7d7a74",
  linea: "#2a2a33",
  /** Acento único por capítulo. La referencia nunca mezcla dos. */
  acento: "#e8c33a",
  acentoOscuro: "#8a7312",
  marca: "#9c1c2e",
};

export const FUENTE_UI = "'SF Mono', 'Menlo', 'Consolas', monospace";

// ---------------------------------------------------------------- piezas

/** Píldora con borde y texto en monoespaciada: la etiqueta que nombra lo que se ve. */
export const Pildora: React.FC<{ texto: string; color?: string; relleno?: string; fuente?: string }> = ({
  texto,
  color = PALETA.texto,
  relleno = "transparent",
  // La familia la puede mandar la piel del formato (`socio/piel.tsx`): con la monoespaciada
  // fija, la etiqueta era idéntica en los ocho formatos y delataba el molde.
  fuente = FUENTE_UI,
}) => (
  <div
    style={{
      display: "inline-block",
      padding: "14px 28px",
      border: `4px solid ${color}`,
      borderRadius: 10,
      backgroundColor: relleno,
      color,
      fontFamily: fuente,
      fontSize: 38,
      fontWeight: 700,
      letterSpacing: "0.1em",
      whiteSpace: "nowrap",
    }}
  >
    {texto}
  </div>
);

/** Botón grande con relieve: el objeto-protagonista cuando la frase habla de una acción. */
export const BotonGrande: React.FC<{ texto: string; color?: string; apagado?: boolean }> = ({
  texto,
  color = PALETA.acento,
  apagado = false,
}) => (
  <div
    style={{
      padding: "44px 88px",
      borderRadius: 26,
      background: apagado ? "linear-gradient(#3a3a42,#24242b)" : `linear-gradient(${color}, ${PALETA.acentoOscuro})`,
      boxShadow: apagado
        ? "0 12px 0 #15151a, 0 18px 34px rgba(0,0,0,0.6)"
        : `0 12px 0 ${PALETA.acentoOscuro}, 0 0 60px ${color}44, 0 18px 40px rgba(0,0,0,0.7)`,
      color: apagado ? "#8d8d96" : "#1a1505",
      fontFamily: FUENTE_UI,
      fontSize: 92,
      fontWeight: 800,
      letterSpacing: "0.04em",
    }}
  >
    {texto}
  </div>
);

/**
 * Ventana de aplicación: el recurso que la referencia usa todo el tiempo. Las líneas de texto
 * son barras de colores, no texto real — se lee como una captura sin inventar contenido.
 */
export const Ventana: React.FC<{ titulo?: string; ancho?: number; lineas?: number; acento?: string }> = ({
  titulo,
  ancho = 840,
  lineas = 7,
  acento = PALETA.acento,
}) => (
  <div
    style={{
      width: ancho,
      backgroundColor: "#15151c",
      border: `2px solid ${PALETA.linea}`,
      borderRadius: 16,
      overflow: "hidden",
      boxShadow: "0 26px 60px rgba(0,0,0,0.75)",
    }}
  >
    <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "14px 18px", backgroundColor: "#1d1d26" }}>
      {["#e05b4b", "#e0b94b", "#5bc46b"].map((c) => (
        <div key={c} style={{ width: 20, height: 20, borderRadius: 10, backgroundColor: c }} />
      ))}
      {titulo && (
        <div style={{ marginLeft: 16, color: PALETA.textoApagado, fontFamily: FUENTE_UI, fontSize: 30 }}>{titulo}</div>
      )}
    </div>
    <div style={{ padding: "30px 34px", display: "flex", flexDirection: "column", gap: 20 }}>
      {Array.from({ length: lineas }).map((_, i) => (
        <div
          key={i}
          style={{
            height: 20,
            borderRadius: 7,
            width: `${[86, 64, 92, 48, 76, 58, 70][i % 7]}%`,
            backgroundColor: i % 3 === 1 ? acento : "#32323d",
            opacity: i % 3 === 1 ? 0.85 : 1,
          }}
        />
      ))}
    </div>
  </div>
);

/** Burbuja de chat con nota de voz: el objeto del dolor en el nicho de confección. */
export const NotaDeVoz: React.FC<{ segundos: string; acento?: string; semilla?: number }> = ({
  segundos,
  acento = PALETA.acento,
  semilla = 1,
}) => (
  <div
    style={{
      display: "flex",
      alignItems: "center",
      gap: 18,
      padding: "30px 38px",
      borderRadius: 26,
      backgroundColor: "#1b1b24",
      border: `3px solid ${PALETA.linea}`,
      width: "100%",
      maxWidth: 820,
    }}
  >
    <div
      style={{
        width: 76,
        height: 76,
        borderRadius: 38,
        backgroundColor: acento,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        color: "#14110a",
        fontSize: 40,
      }}
    >
      ▶
    </div>
    <div style={{ display: "flex", alignItems: "center", gap: 6, height: 78, flex: 1 }}>
      {Array.from({ length: 30 }).map((_, i) => (
        <div
          key={i}
          style={{
            width: 7,
            borderRadius: 4,
            height: 14 + ((i * 37 + semilla * 13) % 58),
            backgroundColor: i < 9 ? acento : "#4a4a56",
          }}
        />
      ))}
    </div>
    <div style={{ color: PALETA.textoApagado, fontFamily: FUENTE_UI, fontSize: 32 }}>{segundos}</div>
  </div>
);

/** Foto borrosa: un cuadro con un degradado y grano. Sin stock, sin licencias. */
/**
 * Una foto de producto hecha con el celular. Antes esto era un rectángulo con un degradado
 * gris: Raymond lo dijo claro —"cuando dice 'tu catálogo no necesita más fotos' solo aparece
 * una cosa borrosa"—. Una escena que habla de fotos tiene que enseñar una foto, y para que se
 * lea como foto hace falta que se vea un SUJETO: aquí hay producto, sombra, mesa y pared.
 */
export const FotoBorrosa: React.FC<{
  ancho?: number;
  /** 0..5: cambia el objeto y el fondo, para que dos fotos nunca sean la misma. */
  semilla?: number;
  /** Desenfoca y desatura, que es como salen de verdad las fotos de inventario. */
  mala?: boolean;
}> = ({ ancho = 470, semilla = 0, mala = true }) => {
  const alto = Math.round(ancho * 1.25);
  const paredes = ["#4b4038", "#3c4348", "#4a4440", "#39414a", "#4e4538", "#3f3f46"];
  const productos = ["#c9c2b4", "#a8b0b6", "#cbb79a", "#9fb0a6", "#d0c4b0", "#b6b0bd"];
  const pared = paredes[semilla % paredes.length];
  const producto = productos[semilla % productos.length];
  const ladeado = (semilla % 3) - 1;
  return (
    <div
      style={{
        width: ancho, height: alto, borderRadius: 14, overflow: "hidden",
        border: "3px solid #e8e3d8", boxShadow: "0 18px 46px rgba(0,0,0,0.65)",
        rotate: `${ladeado * 1.6}deg`, position: "relative",
        filter: mala ? "blur(3px) saturate(0.7)" : "none",
      }}
    >
      {/* pared y mesa: sin horizonte, cualquier recorte se lee como una mancha */}
      <div style={{ position: "absolute", inset: 0, background: `linear-gradient(180deg, ${pared} 0%, ${pared}cc 58%, #241f1b 58.5%, #2e2721 100%)` }} />
      {/* el reflejo de la ventana, que es lo que delata una foto de celular */}
      <div style={{ position: "absolute", left: "-20%", top: "-30%", width: "70%", height: "120%", background: "linear-gradient(120deg, #ffffff22, transparent 60%)", rotate: "18deg" }} />
      {/* sombra del producto sobre la mesa */}
      <div style={{ position: "absolute", left: "50%", top: "72%", width: ancho * 0.52, height: alto * 0.05, translate: "-50% 0", borderRadius: "50%", background: "#0008", filter: "blur(6px)" }} />
      {/* el producto */}
      <div
        style={{
          position: "absolute", left: "50%", top: "41%", translate: "-50% -50%",
          width: ancho * 0.52, height: alto * 0.56, borderRadius: 12,
          background: `linear-gradient(135deg, ${producto} 0%, ${producto}aa 55%, #00000033 100%)`,
          boxShadow: "inset -10px 0 18px rgba(0,0,0,0.25)",
        }}
      />
      {/* la etiqueta colgando: el detalle que hace que se lea como producto y no como caja */}
      <div style={{ position: "absolute", left: "50%", top: "26%", translate: `${ancho * 0.19}px 0`, width: ancho * 0.12, height: alto * 0.085, borderRadius: 4, backgroundColor: "#efe9dc" }} />
    </div>
  );
};

/**
 * NUEVE PRODUCTOS, no nueve rectángulos.
 *
 * La galería ya tenía bien la idea (cada foto sobre un fondo distinto contra todas iguales),
 * pero el "producto" era un rectángulo redondeado. En pantalla, la voz decía "los puse todos
 * en el mismo plano, con la misma luz" y se veían **nueve cuadrados blancos**. Raymond lo
 * resumió el 2026-11-29: *"¿se le podría agregar aún más detalle?"*.
 *
 * Siluetas simples a propósito: a 60 px de lado, una silla con detalle es una mancha. Lo que
 * tiene que leerse es "son cosas distintas y están fotografiadas distinto", no qué cosa es
 * cada una.
 */
export const SiluetaProducto: React.FC<{ i: number; color: string }> = ({ i, color }) => {
  const f = { fill: color } as const;
  const cuerpos = [
    // silla
    <g key="a" {...f}><rect x={28} y={20} width={9} height={42} /><rect x={28} y={20} width={32} height={8} /><rect x={28} y={54} width={46} height={9} /><rect x={31} y={63} width={7} height={17} /><rect x={66} y={63} width={7} height={17} /></g>,
    // lámpara
    <g key="b" {...f}><path d="M30 44 L42 22 L58 22 L70 44 Z" /><rect x={47} y={44} width={6} height={28} /><rect x={36} y={72} width={28} height={6} rx={3} /></g>,
    // taza
    <g key="c" {...f}><path d="M30 34 h34 v26 a17 17 0 0 1 -34 0 Z" /><path d="M64 40 a12 12 0 0 1 0 18" fill="none" stroke={color} strokeWidth={6} /></g>,
    // bolso
    <g key="d" {...f}><path d="M28 44 h44 l5 34 h-54 Z" /><path d="M40 44 a10 12 0 0 1 20 0" fill="none" stroke={color} strokeWidth={5} /></g>,
    // zapato
    <g key="e" {...f}><path d="M24 62 q4 -18 16 -18 q6 0 9 8 q14 4 26 10 q4 2 4 8 h-55 Z" /></g>,
    // botella
    <g key="f" {...f}><rect x={45} y={20} width={10} height={16} /><path d="M38 36 h24 v38 a6 6 0 0 1 -6 6 h-12 a6 6 0 0 1 -6 -6 Z" /></g>,
    // maceta con planta
    <g key="g" {...f}><path d="M36 56 h28 l-5 24 h-18 Z" /><circle cx={50} cy={40} r={13} /><rect x={47} y={40} width={6} height={18} /></g>,
    // marco
    <g key="h"><rect x={28} y={26} width={44} height={50} fill="none" stroke={color} strokeWidth={7} /><rect x={38} y={36} width={24} height={30} {...f} opacity={0.5} /></g>,
    // cojín
    <g key="i" {...f}><path d="M30 32 q20 -5 40 0 q5 20 0 40 q-20 5 -40 0 q-5 -20 0 -40 Z" /></g>,
  ];
  return (
    <svg viewBox="0 0 100 100" width="100%" height="100%" style={{ display: "block" }}>
      {cuerpos[i % cuerpos.length]}
    </svg>
  );
};

/**
 * La galería del celular: las fotos que el negocio YA tiene, cada una sobre un fondo distinto.
 * Es lo que hacía falta para la frase "tu catálogo no necesita más fotos" — una sola foto
 * borrosa no decía nada, seis desparejas lo dicen solas.
 */
export const Galeria: React.FC<{ filas?: number; cols?: number; ordenada?: boolean; acento?: string; ancho?: number }> = ({
  filas = 3, cols = 3, ordenada = false, acento = PALETA.acento, ancho = 720,
}) => (
  <div style={{ display: "grid", gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: 14, width: ancho }}>
    {Array.from({ length: filas * cols }).map((_, i) => (
      <div
        key={i}
        style={{
          aspectRatio: "1 / 1", borderRadius: 10, overflow: "hidden",
          border: `2px solid ${ordenada ? acento + "66" : PALETA.linea}`,
          position: "relative",
        }}
      >
        <div
          style={{
            position: "absolute", inset: 0,
            // Ordenada = el mismo fondo en todas. Desordenada = cada una por su lado, que es
            // exactamente el problema del que habla el reel.
            background: ordenada
              ? "linear-gradient(180deg,#3a3a42 0%,#3a3a42 60%,#2a2a31 60.5%,#2a2a31 100%)"
              : `linear-gradient(${150 + (i % 4) * 20}deg,${["#6b5a46", "#39434c", "#7a6246", "#232a33", "#5c544a", "#2b333e", "#6e5b44", "#303a46", "#514a40"][i % 9]} 0%,${["#2a241d", "#161c22", "#332a20", "#11151a", "#262219", "#141922", "#2e2518", "#171d24", "#232019"][i % 9]} 70%)`,
            filter: ordenada ? "none" : `blur(${(i % 3) * 0.9}px)`,
          }}
        />
        {/*
          Ordenada: todas al mismo tamaño, derechas, con la sombra cayendo para el mismo lado
          y la misma luz. Desordenada: cada una a su tamaño, torcida y con la sombra por donde
          le dio. La diferencia entre un catálogo y una carpeta de fotos no es la calidad de
          cada foto — es que se parezcan entre ellas, que es justo lo que dice la voz.
        */}
        <div
          style={{
            position: "absolute", left: "50%", top: ordenada ? "46%" : `${44 + (i % 3) * 5}%`,
            translate: "-50% -50%",
            width: ordenada ? "58%" : `${44 + (i % 4) * 9}%`,
            height: ordenada ? "58%" : `${44 + (i % 3) * 11}%`,
            rotate: ordenada ? "0deg" : `${((i % 5) - 2) * 7 + (i % 2 ? 2 : -3)}deg`,
            filter: ordenada
              ? "drop-shadow(0 4px 3px rgba(0,0,0,0.55))"
              : `drop-shadow(${((i % 3) - 1) * 5}px ${2 + (i % 4) * 2}px 4px rgba(0,0,0,0.5))`,
          }}
        >
          <SiluetaProducto i={i} color={ordenada ? "#d6cfc0" : ["#c9c2b4", "#a8b0b6", "#cbb79a", "#9fb0a6"][i % 4]} />
        </div>
      </div>
    ))}
  </div>
);

/**
 * El pedido escrito a mano, con una referencia tachada y corregida encima. Existe para no
 * tener que volver a sacar la cuadrícula de celdas rojas cada vez que algo sale mal: Raymond
 * la vio repetida entre reels ("los mismos folderes rojos").
 */
export const PedidoAMano: React.FC<{ lineas?: number; errorEn?: number; acento?: string; ancho?: number }> = ({
  lineas = 6, errorEn = 3, acento = PALETA.acento, ancho = 760,
}) => (
  <div
    style={{
      width: ancho, padding: "30px 34px", borderRadius: 6,
      background: "linear-gradient(180deg,#efe7d4 0%,#e4dac3 100%)",
      boxShadow: "0 20px 50px rgba(0,0,0,0.6)", rotate: "-1.2deg",
    }}
  >
    <div style={{ fontFamily: FUENTE_UI, fontSize: 26, letterSpacing: "0.12em", color: "#6b6152", marginBottom: 22 }}>
      PEDIDO · A MANO
    </div>
    {Array.from({ length: lineas }).map((_, i) => (
      <div key={i} style={{ position: "relative", display: "flex", alignItems: "center", gap: 18, padding: "13px 0", borderBottom: "2px solid #d3c7ab" }}>
        <div style={{ width: 92, height: 15, borderRadius: 3, backgroundColor: i === errorEn ? "#8a2b2b" : "#5d5446", opacity: i === errorEn ? 1 : 0.8 }} />
        <div style={{ flex: 1, height: 13, borderRadius: 3, backgroundColor: "#6d6355", opacity: 0.5, width: `${54 + (i % 4) * 11}%` }} />
        {i === errorEn && (
          <>
            {/* el tachón y la corrección encima: es la escena, no un adorno */}
            {/* el tachón cruza la fila entera: antes era una marca suelta a la izquierda */}
            <div style={{ position: "absolute", left: 0, right: 150, top: "50%", height: 4, backgroundColor: PALETA.marca, rotate: "-1deg" }} />
            <div style={{ fontFamily: FUENTE_UI, fontSize: 24, fontWeight: 800, color: PALETA.marca }}>OTRA REF.</div>
          </>
        )}
      </div>
    ))}
    <div style={{ marginTop: 20, display: "flex", justifyContent: "flex-end" }}>
      <div style={{ fontFamily: FUENTE_UI, fontSize: 24, color: acento, backgroundColor: "#2a2419", padding: "6px 14px", borderRadius: 4 }}>
        SALIÓ ASÍ
      </div>
    </div>
  </div>
);

export const Regla: React.FC<{ ancho?: number; marcaEn?: number; acento?: string }> = ({
  ancho = 900,
  marcaEn = 0.72,
  acento = PALETA.acento,
}) => (
  // `paddingBottom` para que la etiqueta FALTA entre en la caja del componente: sin él la
  // etiqueta se salía por abajo y chocaba con la píldora que va debajo de la pieza.
  <div style={{ width: ancho, position: "relative", paddingBottom: 64 }}>
    <div style={{ height: 104, backgroundColor: "#d9d2c2", borderRadius: 8, position: "relative", overflow: "hidden" }}>
      {Array.from({ length: 24 }).map((_, i) => (
        <div
          key={i}
          style={{
            position: "absolute",
            left: `${(i / 24) * 100}%`,
            top: 0,
            width: 4,
            height: i % 5 === 0 ? 48 : 28,
            backgroundColor: "#2a2520",
          }}
        />
      ))}
    </div>
    <div style={{ position: "absolute", left: `${marcaEn * 100}%`, top: -18, bottom: -18, width: 6, backgroundColor: PALETA.marca }} />
    <div
      style={{
        position: "absolute",
        left: `${marcaEn * 100}%`,
        top: 118,
        transform: "translateX(-50%)",
        color: acento,
        fontFamily: FUENTE_UI,
        fontSize: 34,
        fontWeight: 700,
        whiteSpace: "nowrap",
      }}
    >
      FALTA
    </div>
  </div>
);

/** Cuadrícula de prendas: sirve para "sesenta prendas" sin decir un número en pantalla. */
export const Cuadricula: React.FC<{ filas?: number; cols?: number; falladas?: number[]; acento?: string }> = ({
  filas = 5,
  cols = 6,
  falladas = [],
  acento = PALETA.marca,
}) => (
  <div style={{ display: "grid", gridTemplateColumns: `repeat(${cols}, 1fr)`, gap: 18 }}>
    {Array.from({ length: filas * cols }).map((_, i) => (
      <div
        key={i}
        style={{
          width: 118,
          height: 138,
          borderRadius: 12,
          backgroundColor: falladas.includes(i) ? acento : "#242430",
          border: `2px solid ${falladas.includes(i) ? acento : "#32323d"}`,
          display: "flex",
          alignItems: "flex-start",
          justifyContent: "center",
        }}
      >
        <div style={{ width: 52, height: 16, borderRadius: 8, marginTop: 14, backgroundColor: "#13131a" }} />
      </div>
    ))}
  </div>
);

/** La ficha técnica: el objeto que resuelve el capítulo. Campos, no párrafos. */
export const FichaTecnica: React.FC<{ campos: string[]; acento?: string; sello?: string; ancho?: number }> = ({
  campos,
  acento = PALETA.acento,
  sello,
  ancho = 840,
}) => (
  <div
    style={{
      width: ancho,
      backgroundColor: "#f4f1ea",
      borderRadius: 18,
      padding: "40px 46px",
      boxShadow: `0 0 70px ${acento}33, 0 26px 60px rgba(0,0,0,0.8)`,
      position: "relative",
    }}
  >
    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 22 }}>
      <div style={{ fontFamily: FUENTE_UI, fontSize: 36, fontWeight: 800, color: "#15151a", letterSpacing: "0.08em" }}>
        FICHA TÉCNICA
      </div>
      <div style={{ width: 72, height: 72, borderRadius: 10, backgroundColor: "#15151a" }} />
    </div>
    {campos.map((c, i) => (
      <div
        key={c}
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          padding: "22px 0",
          borderTop: i === 0 ? "none" : "2px solid #ddd6c7",
        }}
      >
        <div style={{ fontFamily: FUENTE_UI, fontSize: 38, color: "#44403a", letterSpacing: "0.06em" }}>{c}</div>
        <div style={{ width: 190, height: 18, borderRadius: 9, backgroundColor: "#15151a" }} />
      </div>
    ))}
    {sello && (
      <div
        style={{
          position: "absolute",
          right: -26,
          bottom: -22,
          transform: "rotate(-8deg)",
          padding: "12px 24px",
          border: `5px solid ${PALETA.marca}`,
          borderRadius: 10,
          color: PALETA.marca,
          backgroundColor: "#f4f1ea",
          fontFamily: FUENTE_UI,
          fontSize: 44,
          fontWeight: 900,
          letterSpacing: "0.1em",
        }}
      >
        {sello}
      </div>
    )}
  </div>
);

/** Bandeja de mensajes sin responder: el objeto del nicho de agendamiento. */
export const Bandeja: React.FC<{ filas?: number; sinLeer?: number; acento?: string; ancho?: number }> = ({
  filas = 5,
  sinLeer = 4,
  acento = PALETA.acento,
  ancho = 840,
}) => (
  <div style={{ width: ancho, display: "flex", flexDirection: "column", gap: 16 }}>
    {Array.from({ length: filas }).map((_, i) => (
      <div
        key={i}
        style={{
          display: "flex",
          alignItems: "center",
          gap: 22,
          padding: "22px 26px",
          borderRadius: 18,
          backgroundColor: i < sinLeer ? "#1e1e28" : "#141419",
          border: `3px solid ${i < sinLeer ? acento + "55" : PALETA.linea}`,
        }}
      >
        <div style={{ width: 62, height: 62, borderRadius: 31, backgroundColor: "#32323d" }} />
        <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 12 }}>
          <div style={{ height: 16, width: `${[46, 38, 54, 42, 50][i % 5]}%`, borderRadius: 8, backgroundColor: "#4a4a56" }} />
          <div style={{ height: 14, width: `${[78, 66, 84, 60, 72][i % 5]}%`, borderRadius: 7, backgroundColor: "#2c2c36" }} />
        </div>
        {i < sinLeer && <div style={{ width: 22, height: 22, borderRadius: 11, backgroundColor: acento }} />}
      </div>
    ))}
  </div>
);

/** Agenda semanal con huecos: se usa para "la agenda vacía" y para "la agenda llena". */
export const Agenda: React.FC<{ ocupados?: number[]; acento?: string; ancho?: number }> = ({ ocupados = [], acento = PALETA.acento, ancho = 820 }) => (
  <div style={{ width: ancho, backgroundColor: "#13131a", border: `3px solid ${PALETA.linea}`, borderRadius: 18, padding: 26 }}>
    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 20 }}>
      {["L", "M", "M", "J", "V", "S"].map((d, i) => (
        <div key={i} style={{ width: 118, textAlign: "center", fontFamily: FUENTE_UI, fontSize: 30, color: PALETA.textoApagado }}>
          {d}
        </div>
      ))}
    </div>
    <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: 12 }}>
      {Array.from({ length: 24 }).map((_, i) => (
        <div
          key={i}
          style={{
            height: 66,
            borderRadius: 10,
            backgroundColor: ocupados.includes(i) ? acento : "#1c1c24",
            border: `2px solid ${ocupados.includes(i) ? acento : "#272730"}`,
          }}
        />
      ))}
    </div>
  </div>
);

/** Planta de un espacio: líneas de plano, con un ambiente resaltado. */
export const Plano: React.FC<{ resaltado?: number; acento?: string }> = ({ resaltado = -1, acento = PALETA.acento }) => {
  const cuartos = [
    { x: 0, y: 0, w: 52, h: 46 },
    { x: 54, y: 0, w: 46, h: 28 },
    { x: 54, y: 30, w: 46, h: 16 },
    { x: 0, y: 48, w: 34, h: 52 },
    { x: 36, y: 48, w: 64, h: 52 },
  ];
  return (
    <div style={{ width: 820, height: 620, position: "relative", border: `5px solid #cfc7b4`, borderRadius: 8, backgroundColor: "#15151c" }}>
      {cuartos.map((c, i) => (
        <div
          key={i}
          style={{
            position: "absolute",
            left: `${c.x}%`,
            top: `${c.y}%`,
            width: `${c.w}%`,
            height: `${c.h}%`,
            border: `4px solid ${i === resaltado ? acento : "#5e5a52"}`,
            backgroundColor: i === resaltado ? `${acento}22` : "transparent",
          }}
        />
      ))}
    </div>
  );
};

/** Lista de precios vieja: hojas apiladas con tachones. Sin cifras, solo barras tachadas. */
export const ListaVieja: React.FC<{ lineas?: number; ancho?: number }> = ({ lineas = 8, ancho = 720 }) => (
  <div style={{ position: "relative", width: ancho }}>
    <div style={{ position: "absolute", left: 18, top: 18, width: "100%", height: "100%", backgroundColor: "#cfc7b4", borderRadius: 10, opacity: 0.45 }} />
    <div style={{ position: "relative", backgroundColor: "#e7e0d0", borderRadius: 10, padding: "34px 38px", display: "flex", flexDirection: "column", gap: 20 }}>
      {Array.from({ length: lineas }).map((_, i) => (
        <div key={i} style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <div style={{ flex: 1, height: 16, borderRadius: 8, backgroundColor: "#8e877a" }} />
          <div style={{ position: "relative", width: 150, height: 18 }}>
            <div style={{ position: "absolute", inset: 0, borderRadius: 9, backgroundColor: "#8e877a" }} />
            {i % 2 === 0 && <div style={{ position: "absolute", left: -8, right: -8, top: 7, height: 5, backgroundColor: PALETA.marca, transform: "rotate(-4deg)" }} />}
          </div>
        </div>
      ))}
    </div>
  </div>
);

/** Cuarto vacío contra cuarto amoblado: dos marcos lado a lado. */
export const AntesDespues: React.FC<{ amoblado?: boolean; acento?: string }> = ({ amoblado = false, acento = PALETA.acento }) => (
  <div
    style={{
      width: 820,
      height: 520,
      borderRadius: 16,
      border: `3px solid ${PALETA.linea}`,
      background: amoblado ? "linear-gradient(160deg,#4e4336,#2b2520)" : "linear-gradient(160deg,#3a3a40,#232329)",
      position: "relative",
      overflow: "hidden",
      boxShadow: "0 26px 60px rgba(0,0,0,0.75)",
    }}
  >
    {/* ventana: lo único que tiene un cuarto vacío */}
    <div style={{ position: "absolute", left: 70, top: 70, width: 220, height: 180, backgroundColor: "#8fa6b4", borderRadius: 6, border: "6px solid #585248" }} />
    {amoblado && (
      <>
        <div style={{ position: "absolute", left: 90, bottom: 110, width: 330, height: 120, borderRadius: 14, backgroundColor: acento }} />
        <div style={{ position: "absolute", left: 460, bottom: 110, width: 150, height: 150, borderRadius: 12, backgroundColor: "#6d5a44" }} />
        <div style={{ position: "absolute", left: 640, bottom: 110, width: 90, height: 230, borderRadius: 10, backgroundColor: "#4f6150" }} />
        <div style={{ position: "absolute", left: 120, bottom: 60, width: 520, height: 26, borderRadius: 13, backgroundColor: "#3d332a" }} />
      </>
    )}
    <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 60, backgroundColor: "#1d1a17" }} />
  </div>
);

/**
 * El logotipo REAL de El Socio: `panel/assets/icono-512.png`, copiado a `public/logo-socio.png`.
 *
 * Antes aquí había un logo dibujado a mano con paths, y estaba mal hecho: la marca ya tiene su
 * icono y no se vuelve a dibujar. El PNG trae alfa, así que se monta sobre un disco oscuro —
 * la cabeza del logo es negra y sobre el fondo negro del formato se perdería.
 */
/**
 * `sinDisco` para las pieles de soporte claro (papel, bloc, cartel impreso).
 *
 * El disco oscuro de detrás está pensado para fondo negro, y sobre una hoja crema se veía como
 * un pegote: invertirlo para adaptarlo lo dejaba BLANCO encima del papel amarillo, que es lo
 * que Raymond vio en el reel del bloc. El dibujo en sí —cabeza negra, sombrero y gafas
 * blancos, corbata roja— funciona tal cual sobre papel; lo que sobra es el disco.
 */
export const LogoSocio: React.FC<{ alto?: number; sinDisco?: boolean }> = ({ alto = 300, sinDisco = false }) =>
  sinDisco ? (
    <Img src={staticFile("logo-socio.png")} style={{ width: alto, height: alto, display: "block" }} />
  ) : (
  <div
    style={{
      width: alto * 1.22,
      height: alto * 1.22,
      borderRadius: "50%",
      backgroundColor: "#17171f",
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      boxShadow: "0 0 90px rgba(0,0,0,0.9), inset 0 0 0 2px #23232d",
    }}
  >
    <Img src={staticFile("logo-socio.png")} style={{ width: alto, height: alto, display: "block" }} />
  </div>
);

/**
 * Conversación completa: cabecera con QUIÉN escribe y las burbujas debajo.
 *
 * Nace de una crítica de Raymond al primer reel publicado (2026-11-28): "no es específico,
 * ¿a quién se le envía el audio?". Tenía razón — tres barras de audio flotando en negro no
 * cuentan nada. Una conversación tiene remitente, hora y un chat del que forma parte, y eso
 * es lo que convierte un objeto genérico en una escena concreta.
 */
export const Chat: React.FC<{
  contacto: string;
  estado?: string;
  acento?: string;
  notas?: { segundos: string; semilla: number }[];
  texto?: string;
  foto?: boolean;
}> = ({ contacto, estado = "en línea", acento = PALETA.acento, notas = [], texto, foto }) => (
  <div
    style={{
      width: 880,
      backgroundColor: "#101016",
      border: `3px solid ${PALETA.linea}`,
      borderRadius: 26,
      overflow: "hidden",
      boxShadow: "0 30px 70px rgba(0,0,0,0.8)",
    }}
  >
    <div style={{ display: "flex", alignItems: "center", gap: 20, padding: "24px 28px", backgroundColor: "#1a1a22", borderBottom: `2px solid ${PALETA.linea}` }}>
      <div style={{ width: 70, height: 70, borderRadius: 35, backgroundColor: acento, display: "flex", alignItems: "center", justifyContent: "center", color: "#14110a", fontSize: 34, fontWeight: 900 }}>
        {contacto.trim().charAt(0).toUpperCase()}
      </div>
      <div style={{ flex: 1 }}>
        <div style={{ color: PALETA.texto, fontSize: 38, fontWeight: 800 }}>{contacto}</div>
        <div style={{ color: PALETA.textoApagado, fontFamily: FUENTE_UI, fontSize: 24, marginTop: 4 }}>{estado}</div>
      </div>
      <div style={{ color: PALETA.textoApagado, fontSize: 36, letterSpacing: "0.2em" }}>⋮</div>
    </div>
    <div style={{ padding: "26px 28px", display: "flex", flexDirection: "column", gap: 18, backgroundColor: "#0d0d12" }}>
      {texto && (
        <div style={{ alignSelf: "flex-start", maxWidth: "78%", padding: "20px 26px", borderRadius: "20px 20px 20px 6px", backgroundColor: "#1e1e28", color: PALETA.texto, fontSize: 32 }}>
          {texto}
        </div>
      )}
      {notas.map((n) => (
        <div key={n.semilla} style={{ alignSelf: "flex-start", width: "88%" }}>
          <NotaDeVoz segundos={n.segundos} acento={acento} semilla={n.semilla} />
        </div>
      ))}
      {foto && (
        <div style={{ alignSelf: "flex-start", width: 300, height: 360, borderRadius: 18, border: `2px solid ${PALETA.linea}`, background: "linear-gradient(145deg,#4a4038,#2a2520 46%,#3a3f44)", filter: "blur(4px)" }} />
      )}
    </div>
  </div>
);
