# Pedir permiso para nombrar un caso (y sacar un referido en el mismo mensaje)

Raymond eligió el 30-nov-2026 que los casos salgan **anónimos hasta tener permiso por escrito**.
`scripts/casos.py` lo obliga: con `permiso: no` el nombre del cliente no puede aparecer ni en la
voz ni quemado en pantalla. Para nombrar a alguien hay que cambiar esa línea a `permiso: si`, y
antes hay que tener el sí **escrito** (un mensaje de WhatsApp sirve: queda registro).

**Por qué vale la pena pedirlo igual:** el mensaje de permiso es la mejor excusa que existe para
volver a hablar con un cliente que ya pagó y pedirle un referido. Los dos pedidos van juntos.

**Regla:** si no contesta, no se insiste y el caso se queda anónimo. El caso funciona sin el
nombre; la relación con el cliente no se recupera igual.

---

## Para el cliente del libro en Amazon (hay venta cerrada)

> Hola [nombre], ¿cómo va todo con el libro?
>
> Te escribo por dos cosas rápidas.
>
> La primera: estoy armando el portafolio de El Socio y quería preguntarte si te parece bien que
> cuente tu caso **con tu nombre y el del libro**. Lo que contaría es el trabajo —la ficha, las
> portadas, los cuatro idiomas— nunca tus ventas ni tus números, que son tuyos. Si prefieres que
> no, lo cuento sin nombrar a nadie y listo, no hay problema.
>
> La segunda, y la que de verdad me ayudaría: ¿conoces a otro autor al que le esté pasando lo
> mismo, que tenga el libro publicado y no aparezca en las búsquedas? Si me lo presentas, yo me
> encargo del resto.

## Para los negocios de comida y el bar (fueron piezas de muestra, no un encargo pagado)

> Hola [nombre], soy Raymond, de El Socio.
>
> Te mando esto porque estoy armando el portafolio y las piezas que les hice quedaron muy bien.
> ¿Te parece bien que las muestre **con el nombre del negocio**? Se vería la pieza y el nombre,
> nada más. Si prefieres que no, las muestro sin nombre.
>
> Y de paso: ¿seguimos con el resto del pack? Las tres que les mandé eran la muestra.

## Cómo queda registrado

1. El sí llega por escrito → se cambia `permiso: no` a `permiso: si` en `casos/<caso>.md`.
2. Se quitan de la lista `prohibido` las palabras del nombre que ya se pueden decir.
3. A partir de ahí los reels de ese caso pueden nombrarlo. Lo anterior ya publicado no se toca.
