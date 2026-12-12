# Playbook viral — estructura de retención para Reels

> Esto NO reemplaza el plan de 6 ejes (`reel_plan.py`) ni la guía de estilo
> (`guia-estilo-video.md`): es la capa de RITMO DE RETENCIÓN que se le aplica
> por encima a cualquier plan. El plan decide estructura/narrador/visual/cierre;
> este playbook decide CUÁNDO pasa algo nuevo en pantalla para que nadie suelte
> el scroll.

## 1. Gancho (0-1.5s)
Lo visual y lo hablado tienen que golpear juntos, no en secuencia. En el primer
fotograma ya hay una escena reconocible (nunca un logo, nunca una intro) y la
primera palabra hablada es parte de la tensión, no una presentación. Si el
espectador necesita 2 segundos para entender qué está viendo, el gancho falló.

## 2. Corte de patrón cada 3-4s
Cada 3 a 4 segundos tiene que cambiar algo visible: el tipo de plano, el
movimiento de cámara, un elemento que entra o sale, un corte de ritmo en el
subtítulo. No es cambiar de tema — es romper la expectativa de que "esto va a
seguir igual". Un plano estático de más de 4s sin ningún cambio es la señal
más común de abandono.

## 3. Cuerpo directo, sin relleno
Cada frase avanza la historia (dolor → qué hace El Socio → qué gana el dueño).
Ninguna frase existe solo para "llenar tiempo" o sonar bonita. Si una frase se
puede borrar sin que se pierda información, se borra.

## 4. CTA limpio para El Socio
El cierre nunca pide interacción (like/comenta/comparte — ver guía de estilo).
Es una invitación directa y de una sola línea a contar su caso, coherente con
el tipo de cierre que ya trae el plan (pregunta flotando, invitación a
mensaje directo, etc.). Un CTA limpio no acumula frases: una idea, un cierre.

## Cómo se usa
`content_brain.py` manda este archivo completo (es corto) dentro del mismo
bloque de prompt cacheado donde ya viajan `guia-estilo-video.md` y
`FRASES.md`. No sustituye ninguna regla existente — es una capa de ritmo que
el modelo aplica AL ESCRIBIR el storyboard (`planos`), para que los cortes de
plano coincidan con esta cadencia en vez de depender solo del `ritmo` del plan.
