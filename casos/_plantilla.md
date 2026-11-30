# Caso: [nombre]

Copia este archivo, renómbralo (ej. `tienda-de-barrio.md`) y llena cada sección. Los dos bloques
cerrados (` ```caso ``` ` y ` ```angulos ``` `) son lo único que lee el código: no borres sus
claves ni cambies el formato.

**Regla que manda sobre todo lo demás:** aquí solo va trabajo que SE HIZO DE VERDAD. Un caso
inventado o adornado se descubre en la primera conversación de venta y vale más caro que no
haber publicado nada. Si un dato no se puede señalar en un archivo, una captura o la base de
datos, no se escribe.

## Qué pedía
- El problema con el que llegó, en sus palabras.

## Qué se hizo
- Lo que se entregó. Concreto, verificable, sin adjetivos.

## Qué cambió
- El antes y el después. Si no hay número medido, se dice el cambio de estado sin inventar cifras.

## Lo que NO se puede decir
- Nombres, cifras privadas, lo que el cliente no autorizó.
- **Y el trabajo en sí, si es confidencial.** `permiso` solo tapa el NOMBRE. Un diseño privado se
  tapa con la lista `prohibido`, que bloquea igual aunque haya permiso: ahí van las palabras de
  las piezas, los materiales y los mecanismos. El reel puede contar *que la ficha existe y para
  qué sirve*; nunca *qué dice la ficha*. Si el proyecto entero es privado, ponle un archivo
  `.sin-casos` en su carpeta y Lui no lo mirará nunca.

```caso
clave: nombre-corto-con-guiones
permiso: no
nombre_real: Nombre del cliente o del proyecto (uso interno, NUNCA sale en pantalla si permiso=no)
como_se_dice: la forma anónima de presentarlo ("un autor que vende en Amazon")
nicho: etiqueta-de-nicho-para-el-antirrepeticion
que_cambio: una frase con el cambio de estado, sin cifras inventadas
ve: ficha, galeria, lista
prohibido: palabra, otra palabra
```

```angulos
clave-del-angulo | La tensión concreta que abre este ángulo, en una frase.
otro-angulo | Otra tensión DISTINTA del mismo caso (no la misma con otras palabras).
```
