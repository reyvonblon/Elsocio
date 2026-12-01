import React from "react";
import { AbsoluteFill } from "remotion";
import { CasaCine, TazaCine } from "./socio/cine";

/**
 * PRUEBA DE MOVIMIENTO del modo cine. No es un reel: es el banco de pruebas para mirar el
 * dolly, la deriva del estabilizador y el parallax sin pagar los 25-35 min de un render
 * completo.
 *
 * Va a 60 fps a propósito, que es lo que Raymond pidió. Lo que hay que mirar al verlo:
 *
 *   - Si el movimiento se nota COMO movimiento, está mal. Tiene que notarse que la imagen
 *     no está quieta, no hacia dónde va.
 *   - Si la rama de delante y la casa se mueven a la misma velocidad, el parallax no está
 *     haciendo nada y la escena es una postal deslizándose.
 *   - Si a los pocos segundos se "oye" el bucle, hay que separar más los dos periodos de la
 *     deriva.
 */
export const PruebaCine: React.FC<{ pieza?: string }> = ({ pieza = "casa" }) => (
  <AbsoluteFill style={{ backgroundColor: "#05070A", justifyContent: "center", alignItems: "center" }}>
    {pieza === "taza" ? <TazaCine ancho={1080} /> : <CasaCine ancho={1080} />}
  </AbsoluteFill>
);
