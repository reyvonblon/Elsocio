import React from "react";
import { z } from "zod";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { FUENTE_UI, LogoSocio } from "./objetos/piezas";
import {
  acentoParaNicho,
  CapaFondoEditorial,
  FirmaSocio,
  limpiarTextoEditorial,
  MarcoEscena,
  superficieEditorial,
  TitularEditorial,
} from "./socio/editorial";

// Carrusel de Instagram 1080×1350: cada FRAME es una lámina.
// generar_carrusel.sh renderiza todos los frames con --sequence → content_XXXX_01.png, _02...
// Lámina 1 = portada visual con escena del nicho; intermedias = 3 layouts alternados; última = cierre de marca.
export const carruselLaminasSchema = z.object({
  laminas: z.array(z.string()),
  badge: z.string().optional(),
  tema: z.enum(["oscuro", "crema"]).optional(),
  nicho: z.string().optional(),
  variante: z.number().optional(),
});

type Props = z.infer<typeof carruselLaminasSchema>;

export const duracionCarrusel = (props: Partial<Props>): number =>
  Math.max(1, props.laminas?.length ?? 1);

const limpiarSinCifras = (t: string) =>
  limpiarTextoEditorial((t || "").replace(/[0-9$%]/g, ""));

const numDos = (n: number) => String(n).padStart(2, "0");

export const CarruselLaminas: React.FC<Props> = ({
  laminas,
  badge = "EL SOCIO",
  tema = "oscuro",
  nicho = "",
  variante = 0,
}) => {
  const frame = useCurrentFrame();
  const total = Math.max(1, laminas.length);
  const idx = Math.min(total - 1, Math.max(0, frame));
  const texto = limpiarSinCifras(laminas[idx] ?? "");
  const esPortada = idx === 0;
  const esCierre = idx === total - 1 && total > 1;

  const acentoBruto = acentoParaNicho(nicho, badge);
  // El cierre invierte la polaridad del carrusel para dar un remate editorial claro.
  const temaEfectivo: "oscuro" | "crema" = esCierre
    ? tema === "crema" ? "oscuro" : "crema"
    : tema;
  const s = superficieEditorial(temaEfectivo, variante, acentoBruto);

  const badgeLimpio = limpiarSinCifras(badge).toUpperCase() || "EL SOCIO";
  const progreso = ((idx + 1) / total) * 100;
  const largo = texto.length;

  const tamPortada = largo <= 38 ? 72 : largo <= 62 ? 62 : largo <= 88 ? 54 : 46;
  const tamConEscena = largo <= 55 ? 50 : largo <= 95 ? 44 : largo <= 135 ? 39 : 35;
  const tamQuiebre = largo <= 55 ? 66 : largo <= 95 ? 56 : largo <= 135 ? 48 : 42;
  const tamCierre = largo <= 45 ? 66 : largo <= 85 ? 56 : 48;

  const layoutIntermedio = idx % 3; // 1 = escena arriba, 2 = quiebre tipográfico, 0 = texto arriba + escena abajo

  return (
    <AbsoluteFill
      style={{
        background: s.fondo,
        padding: "76px 84px 72px",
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

      {/* Cabecera minimalista + barra de avance fina */}
      <div style={{ position: "relative", zIndex: 2, display: "flex", flexDirection: "column", gap: 18 }}>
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
              fontSize: 20,
              fontWeight: 700,
              letterSpacing: "0.12em",
              color: s.tintaSuave,
            }}
          >
            <span style={{ color: s.tinta }}>{numDos(idx + 1)}</span> / {numDos(total)}
          </span>
        </div>

        <div
          style={{
            width: "100%",
            height: 3,
            backgroundColor: s.linea,
            borderRadius: 999,
            overflow: "hidden",
          }}
        >
          <div
            style={{
              width: `${progreso}%`,
              height: "100%",
              backgroundColor: s.acento,
              borderRadius: 999,
            }}
          />
        </div>
      </div>

      {/* Cuerpo principal — cambia de composición según el papel de la lámina */}
      <div
        style={{
          position: "relative",
          zIndex: 2,
          flex: 1,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          gap: 36,
          padding: "28px 0",
        }}
      >
        {esPortada && (
          <>
            <MarcoEscena
              nicho={nicho}
              badge={badge}
              indiceEscena={0}
              acentoBruto={acentoBruto}
              s={s}
              alto={490}
            />
            <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
              <div style={{ width: 64, height: 4, backgroundColor: s.acento, borderRadius: 2 }} />
              <TitularEditorial texto={texto} s={s} fontSize={tamPortada} lineHeight={1.08} />
            </div>
          </>
        )}

        {!esPortada && !esCierre && layoutIntermedio === 1 && (
          <>
            <div style={{ display: "flex", alignItems: "baseline", gap: 20 }}>
              <span
                style={{
                  fontFamily: s.fuenteTitular,
                  fontSize: 72,
                  fontWeight: 700,
                  lineHeight: 0.9,
                  color: s.acento,
                }}
              >
                {numDos(idx + 1)}
              </span>
              <div style={{ flex: 1, height: 1.5, backgroundColor: s.linea }} />
            </div>
            <MarcoEscena
              nicho={nicho}
              badge={badge}
              indiceEscena={1}
              acentoBruto={acentoBruto}
              s={s}
              alto={420}
            />
            <TitularEditorial texto={texto} s={s} fontSize={tamConEscena} lineHeight={1.18} />
          </>
        )}

        {!esPortada && !esCierre && layoutIntermedio === 2 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 36, padding: "24px 0" }}>
            <span
              style={{
                fontFamily: s.fuenteTitular,
                fontSize: 132,
                fontWeight: 700,
                lineHeight: 0.82,
                color: s.acento,
                opacity: s.clara ? 0.24 : 0.3,
              }}
            >
              {numDos(idx + 1)}
            </span>
            <div
              style={{
                borderLeft: `6px solid ${s.acento}`,
                paddingLeft: 36,
                display: "flex",
                flexDirection: "column",
                gap: 24,
              }}
            >
              <TitularEditorial texto={texto} s={s} fontSize={tamQuiebre} lineHeight={1.15} />
            </div>
          </div>
        )}

        {!esPortada && !esCierre && layoutIntermedio === 0 && (
          <>
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
                <span
                  style={{
                    fontFamily: FUENTE_UI,
                    fontSize: 22,
                    fontWeight: 700,
                    letterSpacing: "0.14em",
                    color: s.acentoTexto,
                  }}
                >
                  PUNTO {numDos(idx + 1)}
                </span>
                <div style={{ flex: 1, height: 1.5, backgroundColor: s.linea }} />
              </div>
              <TitularEditorial texto={texto} s={s} fontSize={tamConEscena} lineHeight={1.16} />
            </div>
            <MarcoEscena
              nicho={nicho}
              badge={badge}
              indiceEscena={2}
              acentoBruto={acentoBruto}
              s={s}
              alto={430}
            />
          </>
        )}

        {esCierre && (
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              alignItems: "flex-start",
              gap: 40,
              padding: "36px 44px",
              borderRadius: s.id === "imprenta" || s.id === "tecnico" ? 6 : 20,
              border: `1.5px solid ${s.linea}`,
              background: s.clara ? "rgba(255,255,255,0.45)" : "rgba(255,255,255,0.03)",
            }}
          >
            <div
              style={{
                width: 96,
                height: 96,
                borderRadius: 20,
                backgroundColor: s.clara ? "#161513" : "rgba(255,255,255,0.07)",
                border: s.clara ? "none" : `1px solid ${s.linea}`,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <LogoSocio alto={74} sinDisco />
            </div>

            <TitularEditorial texto={texto} s={s} fontSize={tamCierre} lineHeight={1.12} />

            <div style={{ width: 92, height: 4, backgroundColor: s.acento, borderRadius: 2 }} />

            <span
              style={{
                fontFamily: FUENTE_UI,
                fontSize: 22,
                fontWeight: 700,
                letterSpacing: "0.12em",
                color: s.tintaSuave,
              }}
            >
              @ELSOCIOTUIA
            </span>
          </div>
        )}
      </div>

      {/* Pie sobrio */}
      <div
        style={{
          position: "relative",
          zIndex: 2,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          paddingTop: 20,
          borderTop: `1px solid ${s.linea}`,
        }}
      >
        <FirmaSocio s={s} tamLogo={42} />

        {esPortada ? (
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 12,
              padding: "12px 22px",
              borderRadius: s.id === "imprenta" || s.id === "tecnico" ? 4 : 999,
              border: `1.5px solid ${s.acento}`,
              color: s.acentoTexto,
              fontFamily: FUENTE_UI,
              fontSize: 20,
              fontWeight: 700,
              letterSpacing: "0.14em",
            }}
          >
            DESLIZA
            <svg width={24} height={14} viewBox="0 0 24 14" fill="none">
              <path
                d="M1 7 H21 M15 1.5 L21 7 L15 12.5"
                stroke={s.acentoTexto}
                strokeWidth={2.4}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>
        ) : !esCierre ? (
          <svg width={34} height={18} viewBox="0 0 34 18" fill="none">
            <path
              d="M2 9 H30 M23 2 L30 9 L23 16"
              stroke={s.tintaSuave}
              strokeWidth={2.4}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        ) : (
          <span
            style={{
              fontFamily: FUENTE_UI,
              fontSize: 18,
              letterSpacing: "0.12em",
              color: s.tintaSuave,
            }}
          >
            EL SOCIO
          </span>
        )}
      </div>
    </AbsoluteFill>
  );
};
