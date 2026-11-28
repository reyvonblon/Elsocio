# Biblioteca de formatos

Una ficha por referencia estudiada. Las fichas las empieza `redes/extraer_formato.py`, que mide lo medible; las casillas sin marcar son lo que hay que mirar con los ojos antes de que el formato entre a la rotación.

El techo de originalidad del motor no es el planificador (hay 162.000 combinaciones): es cuántos cromos y cuántas vistas sabe pintar. Cada ficha que acaba en un cromo nuevo sube ese techo; cada ficha que acaba en 'ya lo teníamos' confirma que no hacía falta.

## MOKO · Made in China

- **Referencia**: `contexto/referencias_video/moko_made_in_china.mov`
- **Analizada**: 2026-11-28 · imágenes en `contexto/referencias_video/analisis/moko_made_in_china_0`

### Lo medido (sale del video, no de la impresión)

| | |
|---|---|
| Duración del tramo | 44.4 s |
| Cortes de plano | 16 (3.6 cada 10 s) |
| Plano medio | 1.66 s |
| Cortes en los 2 primeros segundos | 1 |
| Audio | sí |

**Eje `ritmo` → `rapido`** (por el plano medio). Da para un guion de **8 bloques**.

### Lo que hay que ver (abrir `general.jpg` y los `corte_*.jpg`)

- [ ] **Formato** (Paso 1 de la skill): ¿comparativo, primera persona, B2B, caso, mito, demo,
      errores o pregunta? ¿O es uno que todavía no está en la lista? Si es nuevo, nómbralo.
- [ ] **Gancho**: mira SOLO el primer plano. ¿Abre con un número, una pregunta, una confesión,
      una afirmación polémica o una escena ya empezada?
- [ ] **Narrador**: ¿habla en "yo", en "tú" o en tercera persona?
- [ ] **Visual dominante**: ¿tipografía, interfaz, datos, objeto, pantalla partida o zoom? Si
      es algo que `src/socio/cromo.tsx` no sabe pintar, ESO es lo que hay que construir.
- [ ] **Estructura**: ¿problema→solución, cronológica, resultado primero, pregunta→respuesta
      o comparación?
- [ ] **Cierre**: mira SOLO el último plano. ¿Frase de marca, pregunta flotando, giro,
      contraste o resumen de una línea?
- [ ] **Qué se transfiere y qué no.** Lo que funciona de una referencia es la ESTRUCTURA (qué
      tensión abre en el primer segundo), nunca el contenido: eso funcionó por la audiencia, la
      cara y el momento de ese creador (`ciclo-insights.md` §6).

### Qué hacer con esto

Si el visual dominante ya existe, no hay nada que construir: basta con pedirle ese plan al
planificador (`python3 scripts/reel_plan.py --proponer --fijar visual=<el que sea>`).
Si es uno nuevo, se añade el cromo en `src/socio/cromo.tsx` y la vista en `src/socio/vistas.tsx`,
y ahí el eje `visual` crece — que es lo único que de verdad sube el techo de originalidad.
