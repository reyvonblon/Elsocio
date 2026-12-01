import React from "react";
import { AbsoluteFill, Sequence } from "remotion";
import { CasaCine, LocalCine, TazaCine } from "./socio/cine";

/**
 * BANCO DE PRUEBAS DEL MODO CINE. No es un reel: sirve para mirar el movimiento sin pagar
 * los 25-35 min de un render completo.
 *
 * El modo `comparar` pone tres velocidades seguidas, cada una en su propia `Sequence` para
 * que el reloj de la cámara arranque de cero en las tres — si compartieran el tiempo, al
 * cambiar de vigor el encuadre daría un salto y no se podrían comparar.
 *
 * Qué mirar:
 *   - Si la capa de delante y el tema se mueven igual, el parallax no está haciendo nada.
 *   - Si se ve el hueco detrás de la capa de delante, el vigor se pasó: el parallax 2D se
 *     destapa por arriba de 9.
 *   - Si el movimiento se ve a saltos, falta motion blur (o sobra velocidad para los fps).
 */

const PIEZAS: Record<string, (vigor: number) => React.ReactNode> = {
  casa: (v) => <CasaCine ancho={1080} vigor={v} />,
  taza: (v) => <TazaCine ancho={1080} vigor={v} />,
  local: (v) => <LocalCine lleno ancho={1080} vigor={v} />,
};

const Rotulo: React.FC<{ texto: string }> = ({ texto }) => (
  <div
    style={{
      position: "absolute",
      top: 96,
      left: 0,
      right: 0,
      textAlign: "center",
      color: "#E8EEF5",
      fontFamily: "ui-monospace, Menlo, monospace",
      fontSize: 46,
      letterSpacing: "0.18em",
      textShadow: "0 4px 24px rgba(0,0,0,0.9)",
    }}
  >
    {texto}
  </div>
);

export const PruebaCine: React.FC<{ pieza?: string; vigor?: number; comparar?: boolean }> = ({
  pieza = "casa",
  vigor = 7,
  comparar = false,
}) => {
  const dibujo = PIEZAS[pieza] ?? PIEZAS.casa;
  const fondo = { backgroundColor: "#05070A", justifyContent: "center", alignItems: "center" } as const;
  if (!comparar) {
    return <AbsoluteFill style={fondo}>{dibujo(vigor)}</AbsoluteFill>;
  }
  // 90 frames = 1,5 s a 60 fps por cada velocidad
  return (
    <AbsoluteFill style={{ backgroundColor: "#05070A" }}>
      {[4, 7, 10].map((v, i) => (
        <Sequence key={v} from={i * 90} durationInFrames={90}>
          <AbsoluteFill style={fondo}>
            {dibujo(v)}
            <Rotulo texto={`VIGOR ${v}`} />
          </AbsoluteFill>
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
