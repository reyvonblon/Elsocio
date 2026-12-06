import React from "react";
import { z } from "zod";
import { AbsoluteFill } from "remotion";
import { FUENTE_UI } from "./objetos/piezas";
import {
  acentoParaNicho,
  CapaFondoEditorial,
  FirmaSocio,
  limpiarTextoEditorial,
  MarcoEscena,
  superficieEditorial,
  TitularEditorial,
} from "./socio/editorial";

export const historiaVerticalSchema = z.object({
  gancho: z.string(),
  subtexto: z.string().optional(),
  cierre: z.string().optional(),
  badge: z.string().optional(),
  tema: z.enum(["oscuro", "crema"]).optional(),
  nicho: z.string().optional(),
  variante: z.number().optional(),
});

type Props = z.infer<typeof historiaVerticalSchema>;

export const HistoriaVertical: React.FC<Props> = ({
  gancho,
  subtexto = "",
  cierre = "",
  badge = "HISTORIA",
  tema = "oscuro",
  nicho = "",
  variante = 0,
}) => {
  const acentoBruto = acentoParaNicho(nicho, badge);
  const s = superficieEditorial(tema, variante, acentoBruto);

  const ganchoLimpio = limpiarTextoEditorial(gancho);
  const subLimpio = limpiarTextoEditorial(subtexto);
  const cierreLimpio = limpiarTextoEditorial(cierre);
  const badgeLimpio =
    limpiarTextoEditorial((badge || "EL SOCIO").replace(/[0-9$%]/g, "")).toUpperCase() || "EL SOCIO";

  const largo = ganchoLimpio.length;
  const tamGancho = largo <= 34 ? 68 : largo <= 56 ? 58 : largo <= 82 ? 50 : 44;
  const tamSub = subLimpio.length <= 95 ? 34 : 30;

  // Alterna la escena del repertorio del nicho para que dos historias seguidas del mismo nicho no repitan dibujo.
  const indiceEscena = Math.abs(Math.trunc(variante ?? 0)) % 3;

  return (
    <AbsoluteFill
      style={{
        background: s.fondo,
        // Zonas seguras reales de Instagram Stories: 220px arriba (avatar/barras), 310px abajo (caja de respuesta).
        padding: "224px 80px 300px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        fontFamily: s.fuenteCuerpo,
        color: s.tinta,
        position: "relative",
        overflow: "hidden",
      }}
    >
      <CapaFondoEditorial s={s} />

      {/* Cabecera limpia dentro de la zona segura */}
      <div
        style={{
          position: "relative",
          zIndex: 2,
          display: "flex",
          flexDirection: "column",
          gap: 16,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div style={{ display: "inline-flex", alignItems: "center", gap: 12 }}>
            <span
              style={{
                width: 10,
                height: 10,
                borderRadius: "50%",
                backgroundColor: s.acento,
                display: "inline-block",
              }}
            />
            <span
              style={{
                fontFamily: FUENTE_UI,
                fontSize: 20,
                fontWeight: 700,
                letterSpacing: "0.15em",
                color: s.tinta,
              }}
            >
              {badgeLimpio}
            </span>
          </div>

          <span
            style={{
              fontFamily: FUENTE_UI,
              fontSize: 18,
              fontWeight: 700,
              letterSpacing: "0.14em",
              color: s.tintaSuave,
            }}
          >
            @ELSOCIOTUIA
          </span>
        </div>
        <div style={{ width: "100%", height: 1.5, backgroundColor: s.linea }} />
      </div>

      {/* Centro: escena visual protagonista + titular + subtexto editorial */}
      <div
        style={{
          position: "relative",
          zIndex: 2,
          flex: 1,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          gap: 44,
          padding: "24px 0",
        }}
      >
        <MarcoEscena
          nicho={nicho}
          badge={badge}
          indiceEscena={indiceEscena}
          acentoBruto={acentoBruto}
          s={s}
          alto={540}
        />

        <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
          <div style={{ width: 72, height: 4, backgroundColor: s.acento, borderRadius: 2 }} />

          <TitularEditorial texto={ganchoLimpio} s={s} fontSize={tamGancho} lineHeight={1.1} />

          {subLimpio ? (
            <div
              style={{
                fontFamily: s.fuenteCuerpo,
                fontSize: tamSub,
                fontWeight: 400,
                lineHeight: 1.4,
                letterSpacing: "-0.005em",
                color: s.tintaSuave,
                maxWidth: 880,
              }}
            >
              {subLimpio}
            </div>
          ) : null}
        </div>
      </div>

      {/* Pie honesto: firma real + indicación sutil hacia la caja nativa de respuesta (sin botón falso) */}
      <div
        style={{
          position: "relative",
          zIndex: 2,
          display: "flex",
          flexDirection: "column",
          gap: 20,
          paddingTop: 22,
          borderTop: `1px solid ${s.linea}`,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 20 }}>
          <FirmaSocio s={s} tamLogo={44} />

          {cierreLimpio ? (
            <div
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 10,
                maxWidth: 500,
                justifyContent: "flex-end",
              }}
            >
              <span
                style={{
                  fontFamily: FUENTE_UI,
                  fontSize: 18,
                  fontWeight: 700,
                  letterSpacing: "0.06em",
                  color: s.acentoTexto,
                  textAlign: "right",
                  lineHeight: 1.3,
                }}
              >
                {cierreLimpio}
              </span>
              <svg width={18} height={22} viewBox="0 0 18 22" fill="none" style={{ flexShrink: 0 }}>
                <path
                  d="M9 2 V19 M3 13 L9 19 L15 13"
                  stroke={s.acentoTexto}
                  strokeWidth={2.4}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </div>
          ) : null}
        </div>
      </div>
    </AbsoluteFill>
  );
};
