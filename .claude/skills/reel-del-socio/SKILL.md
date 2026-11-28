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
- **Ritmo y duración**: rápido y cortado (15-20 s) vs. pausado y narrativo (35-45 s); cantidad de cortes distinta.
- **Tipo de cierre**: frase de marca, pregunta flotando, giro final, contraste, resumen de una línea.

## Paso 3: Registro anti-repetición
Mantén `reels_log.md` en la carpeta del proyecto. Antes de crear un reel:
1. Lee las últimas entradas.
2. Escribe la combinación nueva: formato + público + estructura + narrador + gancho + visual dominante + ritmo + cierre.
3. Si coincide en 6 o más campos con alguno de los últimos 10 reels, descártala y elige otra.
4. Tras terminar, añade la entrada con fecha, tema y gancho usado.

## Paso 4: Guion pensado para animar
Escribe el guion en bloques: [frase de voz] → [qué se ve exactamente] → [animación/transición]. Si un bloque no tiene qué mostrar, reescribe la frase o añade el visual antes de renderizar.

## Paso 5: Revisión antes de entregar
- ¿El gancho es distinto a los últimos reels?
- ¿Alguien que viera este y el anterior notaría que son el mismo video con otro nicho? Si sí, rehacer.
- ¿Cada escena coincide con la voz?
- ¿El cierre vende sin "link en bio"?
- ¿Respeta la estética de marca (oscuro, editorial)?
- Regístralo en `reels_log.md`.

## Nota
Si Rey sube videos de referencia nuevos, extrae de cada uno: formato, gancho, ritmo, visual y cierre, y añade ese formato a la biblioteca del Paso 1.
