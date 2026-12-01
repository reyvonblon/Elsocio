import React, { useLayoutEffect, useRef, useState } from "react";

/**
 * QUE NADA SE SALGA DE SU CAJA, SIN QUE NADIE TENGA QUE ACORDARSE.
 *
 * Historia del problema, porque se ha arreglado a mano tres veces y siempre vuelve:
 *
 *   - §18, trampa 2: las vistas llevaban el ancho clavado (900 / 920 / 960) y dentro de una
 *     plancha se salían; `overflow: hidden` las recortaba y "Carpintero A" aparecía cortado.
 *     Se arregló pasándoles `ancho`.
 *   - §18 ter: el objeto no sabía cuánto hueco tenía y debajo sobraban seiscientos píxeles de
 *     negro. Se arregló con una `escala` por composición.
 *   - §20: con `visual: objeto` el objeto crecía hacia abajo hasta pisar el subtítulo, que no
 *     se puede bajar porque a 400 px está la botonera de Instagram. Se arregló subiendo el
 *     objeto 218 px **a ojo**, mirando la hoja de contacto.
 *
 * Los tres son el mismo fallo: la vista no sabe cuánto sitio tiene. Y el tercer arreglo es el
 * peor de todos porque es un número elegido a mano contra las piezas que existían ESE día: la
 * siguiente pieza más alta vuelve a pisar el texto y solo se descubre mirando una hoja.
 *
 * Esto lo cierra. `Encaja` MIDE lo que lleva dentro (`offsetWidth`/`offsetHeight`, que no se
 * enteran de los `transform` de los padres, así que la medida es el tamaño natural aunque
 * encima haya una composición escalada 1,24 y una hoja de contacto escalada 0,25) y lo encoge
 * lo justo para que quepa. Nunca lo agranda: una pieza pequeña se queda pequeña.
 *
 * Por qué `useLayoutEffect` y no una tabla de tamaños escrita a mano: una tabla hay que
 * mantenerla, y la pieza nueva que alguien dibuje dentro de seis semanas no va a estar en
 * ella. `useLayoutEffect` corre ANTES de que el navegador pinte, así que Remotion captura el
 * frame ya encajado y el render es determinista — el mismo frame da el mismo PNG siempre.
 */
export const Encaja: React.FC<{
  /** El sitio que hay, en píxeles de la vista (antes de la escala de la composición). */
  caja: { w: number; h: number };
  children: React.ReactNode;
}> = ({ caja, children }) => {
  const ref = useRef<HTMLDivElement>(null);
  const [nat, setNat] = useState<{ w: number; h: number } | null>(null);

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    let w = Math.max(el.offsetWidth, el.scrollWidth);
    let h = Math.max(el.offsetHeight, el.scrollHeight);
    el.querySelectorAll("*").forEach((node) => {
      const html = node as HTMLElement;
      if (html.scrollWidth > w) w = html.scrollWidth;
    });
    if (!w || !h) return;
    // El umbral de 1 px evita el bucle de re-render por redondeos del navegador.
    if (!nat || Math.abs(nat.w - w) > 1 || Math.abs(nat.h - h) > 1) setNat({ w, h });
  });

  const k = nat ? Math.min(1, caja.w / nat.w, caja.h / nat.h) : 1;

  return (
    <div
      style={{
        // Hasta la primera medida el envoltorio no impone tamaño: deja que el contenido se
        // dibuje a su aire para poder medirlo. Después ocupa exactamente lo que ocupa el
        // contenido ya encogido, para que el flujo de arriba (la plancha, la etiqueta) se
        // ajuste a la pieza de verdad y no al hueco entero.
        width: nat ? nat.w * k : undefined,
        height: nat ? nat.h * k : undefined,
        position: "relative",
      }}
    >
      <div
        ref={ref}
        style={{
          position: nat ? "absolute" : "relative",
          left: 0,
          top: 0,
          transform: `scale(${k})`,
          transformOrigin: "top left",
        }}
      >
        {children}
      </div>
    </div>
  );
};
