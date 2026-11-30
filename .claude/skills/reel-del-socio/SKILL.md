---
name: reel-del-socio
description: Crear reels de Instagram variados para El Socio con Remotion: distintos formatos (B2B, primera persona, etc.), nunca el mismo video con otro nicho.
---

# Reel del Socio

El Socio es el agente de IA de Rey que consigue clientes para negocios. Esta skill genera reels (y luego historias y carruseles) que se sienten distintos entre sí. Problema principal a resolver: **cambiar solo el nicho no es variar**. Dos reels que comparten estructura, ritmo, gancho y cierre son el mismo video.

## Reglas fijas (siempre)
- Voz: `redes/voz/voz_definitiva_socio.m4a`.
- Cada escena ilustra lo que la voz dice en ese momento. Cero escenas vacías o de relleno; si la voz habla de un número, se ve el número; si habla de un cliente que no contesta, se ve ese momento.
- Nada de "link en bio" ni cierres tipo video viejo de Facebook.
- El cierre vende con elegancia, en la voz del formato elegido (no siempre la misma frase).
- Ganchos fuertes en los primeros 2 segundos: tensión, número concreto, pregunta incómoda o afirmación contraria a lo que el espectador cree.
- Se ve editorial y con carácter, no genérico ni "hecho por IA".
- Usa las skills `remotion-best-practices` y `frontend-design` al construir.

## Paso 1: Elegir formato (rotar, no repetir)
Antes de escribir el guion, escoge UN formato. Amplía la biblioteca con los videos de referencia que Rey suba.

1. **Comparativo A vs B** (ej. "Taller A vs Taller B"): dos negocios, un resultado distinto. Negocio local.
2. **Primera persona**: El Socio (o Rey) habla en "yo": "Esto me pasó", "Hice esto con un negocio". Confesional, cercano, sin slides corporativas.
3. **B2B directo**: habla a dueños de empresa/gerentes sobre un problema de operación o ventas, con números y proceso. Tono más sobrio, más datos.
4. **Caso / antes-después**: un negocio real o ejemplo creíble, métrica antes y después.
5. **Mito vs realidad**: rompe una creencia común del sector y la reemplaza.
6. **Mini-demo**: se ve El Socio trabajando (mensaje entra, respuesta, cita agendada).
7. **Lista rápida / errores**: "3 errores que hacen que tu negocio pierda clientes".
8. **Pregunta al espectador**: interpela directo, ritmo conversacional, cierre abierto.

Público: dueño de negocio local, empresa B2B, o profesional independiente. No usar siempre el mismo.

## Paso 2: Variar en 6 ejes (mínimo 3 deben cambiar vs. el reel anterior)
Elegir el nicho NO cuenta como eje.

- **Estructura narrativa**: problema→solución, historia cronológica, resultado primero y luego cómo, pregunta→respuesta, comparación.
- **Persona del narrador**: tercera, primera, segunda ("tú").
- **Tipo de gancho**: número, pregunta, confesión, afirmación polémica, escena en media acción.
- **Visual dominante**: tipografía cinética, UI/chat simulado, gráficos de datos, escenas ilustradas, split screen, zoom sobre objetos.
- **Ritmo (densidad, NO duración)**: rápido = muchas frases cortas apretadas · pausado = pocas
  frases con aire y más peso cada una. **Ningún reel pasa de 22 s, salga el ritmo que salga**: el
  presupuesto de bloques y palabras lo pone `reel_plan.PRESUPUESTO_RITMO` y el código rechaza el
  guion que se pase. El dato detrás: 16 s retuvo el 53 % y 23,5 s el 27 %.
- **Tipo de cierre**: frase de marca, pregunta flotando, giro final, contraste, resumen de una línea.

## Paso 3: Registro anti-repetición
Mantén `reels_log.md` en la carpeta del proyecto. Antes de crear un reel:
1. Lee las últimas entradas.
2. Escribe la combinación nueva: formato + público + estructura + narrador + gancho + visual dominante + ritmo + cierre.
3. Si coincide en 6 o más campos con alguno de los últimos 10 reels, descártala y elige otra.
4. **Cuota (añadida el 2026-11-28, medida, no supuesta).** Las dos reglas de arriba impiden la
   combinación repetida pero no el aire de familia: en 20 reels simulados con solo esas dos, el
   narrador salía en tercera persona 13 veces y el par *visual + ritmo* —lo que el ojo reconoce
   antes de leer— se repetía ya en el reel 4. Así que además: ningún valor de un eje puede salir
   más de **2 veces** en una ventana de vez y media la vuelta a ese eje, y el par *visual+ritmo*
   no se repite dentro de los últimos **6** reels. Con esto el par aguanta hasta el reel 14 y
   100 reels seguidos salen sin trabarse.
5. **El gancho también se compara en palabras**, no solo el plan: ocho nichos duelen por lo
   mismo, así que las frases se repiten antes que los formatos. Si el gancho nuevo se parece más
   de un 50% (palabras con contenido) a uno de los últimos 20, se reescribe.
6. Tras terminar, añade la entrada con fecha, tema y gancho usado.

Todo esto está en `scripts/reel_plan.py` y se prueba con `scripts/test_reel_plan.py`. Si algún
día se traba, **no se baja la regla: se amplían los ejes** (más cromos en `src/socio/cromo.tsx`,
más vistas en `src/socio/vistas.tsx`). El límite real no es el plan — es el repertorio visual.

## Paso 3 bis: la PIEL (añadido el 2026-11-29, tras la tercera queja)

Los seis ejes varían el **esqueleto**. Con los seis variando, Raymond seguía viendo el mismo
video — porque los seis reels compartían *cuerpo*: una tipografía, un subtítulo, la esquina
`● RÓTULO … @elsociotuia`, todos los objetos del mismo material (vector plano, mismo gris,
mismo borde), la misma tarjeta final y la misma voz a la misma velocidad.

**Cada formato del Paso 1 es un objeto físico distinto**, y eso decide material, tipografía,
esquina y tarjeta final. Está en código (`src/socio/piel.tsx`), no hace falta elegirlo:

| Formato | Es, literalmente | Tipografía | Esquina |
|---|---|---|---|
| `primera` | una nota escrita a máquina | American Typewriter | sello |
| `errores` | un bloc de taller amarillo | Marker Felt | ninguna |
| `caso` | una copia de laboratorio | Didot | pie de foto |
| `pregunta` | un retrato a contraluz | Baskerville cursiva | ninguna |
| `b2b` | una hoja de especificación | Helvetica Neue | rótulo |
| `mito` | una corrección en tinta roja | Gill Sans | sello |
| `comparativo` | un cartel de imprenta | Futura | rótulo |
| `demo` | una pantalla encendida | del sistema | rótulo |

La piel cuelga del **formato** y el cromo del eje **visual**: dos campos distintos del plan, a
propósito, para que se multipliquen (8 × 6 = 48 aspectos) en vez de moverse juntos.

Y el eje `ritmo` **ya suena**: cambia la tasa de palabra y la respiración de la voz
(`voice_engine.DELTAS_RATE_RITMO`), no solo el cromo. Un reel `rapido` dura de verdad menos.

Si se añade un formato nuevo al Paso 1, **hay que darle piel**: `pielDe` cae en la del `b2b`
sin avisar, y el fallo volvería con la cara del problema original. Lo vigila
`scripts/test_reel_plan.py::PielPorFormato`.

## Paso 4: Guion pensado para animar
Escribe el guion en bloques: [frase de voz] → [qué se ve exactamente] → [animación/transición]. Si un bloque no tiene qué mostrar, reescribe la frase o añade el visual antes de renderizar.

## Paso 5: Revisión antes de entregar
- **Mira la hoja de contacto antes de renderizar** (25 s contra 30 min):
  `cd redes/video-logo && npx remotion still ContactoSocio ../hojas/piel_<clave>.png --props='{"clave":"<clave>"}' --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --gl=swiftshader`
- Si el reel YA está en la cola de publicación, re-renderizar solo con `scripts/repiel_reels.py`
  (nunca `generar_reel_socio.py`: duplicaría la entrada del log y pisaría el mp4 que el
  orquestador está a punto de publicar).
- ¿El gancho es distinto a los últimos reels?
- ¿Alguien que viera este y el anterior notaría que son el mismo video con otro nicho? Si sí, rehacer.
- ¿Cada escena coincide con la voz?
- ¿El cierre vende sin "link en bio"?
- ¿Respeta la estética de marca (oscuro, editorial)?
- Regístralo en `reels_log.md`.

## Nota
Si Rey sube videos de referencia nuevos, extrae de cada uno: formato, gancho, ritmo, visual y cierre, y añade ese formato a la biblioteca del Paso 1.
