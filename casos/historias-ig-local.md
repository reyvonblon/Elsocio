# Caso: las fotos del negocio convertidas en historias que se ven caras

Proyecto real: `~/Desktop/Proyectos_IA/venta_historias` (motor y reglas) + las piezas entregadas
en `venta_historias/clientes/` y `Proyectos_IA/Amigos con Derechos/`. Tres negocios de Sabaneta y
alrededores: un bar de parche y dos sitios de comida. La marca del bar y de la sanguchería
también se armó entera (logo, mascota, versión oscura y aplicaciones) en
`El Socio/clientes/la_sangucheria/`.

## Qué pedía
Negocios con comida y tragos buenos y fotos tomadas con el celular: el plato queda cortado, la
foto sale diminuta con bordes negros, y la historia parece improvisada. Buen producto con foto
floja parece barato.

## Qué se hizo
- Se usan **las fotos reales del negocio** y los colores sacados de su propio logo. Nada de
  fotos de banco ni de platos que no existen en la carta.
- **Tres composiciones distintas** por negocio: ninguna historia repite la plantilla de la otra.
- Reglas duras aprendidas a golpes: el plato nunca se recorta para que quepa en vertical; la
  tipografía va con el estilo del sitio (serif para el de cocina de autor, cálida para el bar);
  prohibido inventar una promoción, un precio o un horario que no esté en su perfil.
- Entregado a cada negocio como piezas verticales listas para subir, coordinado todo por
  mensaje. **Lo que hay en disco son las tres piezas de muestra de cada uno** (así arranca
  la oferta de `venta_historias`): el reel cuenta el trabajo hecho, nunca que lo pagaron.

## Qué cambió
El mismo plato, la misma foto del celular, pasó de una historia que parecía improvisada a una
que se ve como la de una cadena — sin sesión de fotos y sin tocar la cocina.

## Lo que NO se puede decir
Los nombres de los tres negocios (**no hay permiso escrito**). **Que lo pagaron**: estas
piezas son muestras, y decir o insinuar que fueron un encargo cerrado es mentir. Nada de
precios del pack ni de
plazos de entrega: la guarda de precios bloquea la pieza. Nunca decir que sus fotos eran malas
señalando al negocio: el enemigo es el recorte y la plantilla, no el dueño.

```caso
clave: historias-ig-local
proyectos: venta_historias, Amigos con Derechos, la_sangucheria, jamones SANGUCHERIA
permiso: no
nombre_real: Amigos con Derechos (bar) · D'Gloria · La Matrona · La Sanguchería
como_se_dice: un bar y dos sitios de comida de Sabaneta
nicho: historias-ig-negocio-local
que_cambio: las mismas fotos del celular pasaron de historias improvisadas a piezas que se ven como las de una cadena, sin sesión de fotos
ve: foto, galeria, galeriaOk, grid, gridMal, pieza, bandeja, lista
prohibido: Amigos con Derechos, D'Gloria, DGloria, La Matrona, Sanguchería, Sangucheria
```

```angulos
plato-cortado | La foto del plato entra en vertical cortada por la mitad y nadie la mira dos veces.
buen-producto-foto-floja | Buen producto con foto floja parece barato. Y el precio ya no lo sostiene.
tres-veces-la-misma-plantilla | Diez historias con la misma plantilla son una historia repetida diez veces.
colores-de-su-propio-logo | Los colores no se eligen: se sacan del logo que el negocio ya tiene.
sin-sesion-de-fotos | No hace falta un fotógrafo. Hacen falta las fotos que ya están en el celular, bien puestas.
```
