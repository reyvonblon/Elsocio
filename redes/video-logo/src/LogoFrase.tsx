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

export const logoFraseSchema = z.object({
  frase: z.string(),
  subtexto: z.string().optional(),
  badge: z.string().optional(),
  tema: z.enum(["oscuro", "crema"]).optional(),
  nicho: z.string().optional(),
  variante: z.number().optional(),
});

type Props = z.infer<typeof logoFraseSchema>;

export const LogoFrase: React.FC<Props> = ({
  frase,
  subtexto = "",
  badge = "",
  tema = "crema",
  nicho = "",
  variante = 0,
}) => {
  const acentoBruto = acentoParaNicho(nicho, badge);
  const s = superficieEditorial(tema, variante, acentoBruto);

  const fraseLimpia = limpiarTextoEditorial(frase);
  const subLimpio = limpiarTextoEditorial(subtexto);
  const badgeLimpio =
    limpiarTextoEditorial((badge || "EL SOCIO").replace(/[0-9$%]/g, "")).toUpperCase() || "EL SOCIO";

  const largo = fraseLimpia.length;
  const tamFrase = largo <= 38 ? 64 : largo <= 62 ? 54 : largo <= 90 ? 46 : 40;
  const indiceEscena = Math.abs(Math.trunc(variante ?? 0)) % 3;

  return (
    <AbsoluteFill
      style={{
        background: s.fondo,
        padding: "78px 80px 72px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        boxSizing: "border-box",
        overflow: "hidden",
      }}
    >
      <CapaFondoEditorial s={s} />

      {/* Cabecera editorial */}
      <div
        style={{
          position: "relative",
          zIndex: 2,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          borderBottom: `1.5px solid ${s.linea}`,
          paddingBottom: 20,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div style={{ width: 26, height: 4, backgroundColor: s.acentoTexto }} />
          <span
            style={{
              fontFamily: FUENTE_UI,
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: "0.14em",
              color: s.tintaSuave,
            }}
          >
            {badgeLimpio}
          </span>
        </div>
        <span
          style={{
            fontFamily: FUENTE_UI,
            fontSize: 21,
            letterSpacing: "0.08em",
            color: s.tintaSuave,
          }}
        >
          @elsociotuia
        </span>
      </div>

      {/* Cuerpo: titular editorial + escena del nicho + línea explicativa */}
      <div
        style={{
          position: "relative",
          zIndex: 2,
          flex: 1,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          gap: 34,
          padding: "26px 0",
        }}
      >
        <TitularEditorial texto={fraseLimpia} s={s} fontSize={tamFrase} />

        <MarcoEscena
          nicho={nicho}
          badge={badgeLimpio}
          indiceEscena={indiceEscena}
          acentoBruto={acentoBruto}
          s={s}
          alto={430}
        />

        {subLimpio && (
          <div
            style={{
              fontFamily: s.fuenteCuerpo,
              fontSize: 30,
              lineHeight: 1.38,
              color: s.tintaSuave,
              maxWidth: 880,
              borderLeft: `4px solid ${s.acentoTexto}`,
              paddingLeft: 24,
            }}
          >
            {subLimpio}
          </div>
        )}
      </div>

      {/* Pie de marca */}
      <div
        style={{
          position: "relative",
          zIndex: 2,
          borderTop: `1.5px solid ${s.linea}`,
          paddingTop: 22,
        }}
      >
        <FirmaSocio s={s} />
      </div>
    </AbsoluteFill>
  );
};
