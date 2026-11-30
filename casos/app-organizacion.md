# Caso: la app que ordena los archivos sola

Proyecto propio de Raymond: `~/Downloads/Proyectos/downloads-organizer`. **No se publica para que
nadie la descargue** — se enseña como prueba de lo que se puede construir. Es el caso que
responde "¿y tú puedes hacerme una app?" sin decir una palabra de más.

## Qué pedía
La carpeta de Descargas y las capturas de pantalla: cientos de archivos con nombres que no dicen
nada, duplicados del mismo documento, capturas de códigos de un solo uso que ya no sirven.

## Qué se hizo
Una app propia (Flutter) para Mac, iPhone y Android, construida en seis fases:
- Clasifica por el **contenido real** del archivo, no por el nombre: lee el texto de una imagen o
  de un PDF **sin salir del teléfono** y sin mandar nada a ningún servidor.
- Encuentra los duplicados por la huella del archivo, no por el nombre, así que caza la copia
  renombrada.
- Reconoce la captura desechable (un código de un solo uso, una pantalla de error) y la aparta.
- Tres modos: solo canasta, automático, o mixto; vigila las carpetas en segundo plano.
- Todo lo que mueve se puede **deshacer**.

## Qué cambió
De una carpeta que había que ordenar a mano cada semana a una que se ordena mientras el dueño
trabaja, con marcha atrás si se equivoca.

## Lo que NO se puede decir
No se invita a descargarla ni se promete una fecha de lanzamiento: no está en ninguna tienda y
prometerlo deja trabajo manual contestando "¿dónde la bajo?". El reel enseña lo que se puede
construir, y el paso siguiente es escribir por mensaje directo.

```caso
clave: app-organizacion
proyectos: downloads-organizer
permiso: si
nombre_real: downloads-organizer (proyecto propio)
como_se_dice: una app que ordena archivos sola
nicho: app-a-medida-organizacion
que_cambio: una carpeta que se ordenaba a mano cada semana ahora se ordena sola, y todo se puede deshacer
ve: galeria, galeriaOk, grid, gridMal, lista, bandeja, ventana, boton, foto
prohibido: descárgala, descargar la app, App Store, Google Play, próximamente
```

```angulos
el-nombre-no-dice-nada | El archivo se llama captura cuatro mil doce y adentro está la factura que buscas.
duplicado-renombrado | La misma foto guardada tres veces con tres nombres distintos ocupa el triple.
sin-salir-del-telefono | Lee lo que dice la imagen sin mandarla a ningún servidor de nadie.
marcha-atras | Ordenar da miedo porque no se puede deshacer. Esta sí.
ordena-mientras-trabajas | Nadie va a sentarse un domingo a ordenar seiscientos archivos. Y por eso nunca se ordenan.
```
