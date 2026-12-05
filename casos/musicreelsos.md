# Caso: un sistema que convierte canciones propias en reels de ventas automáticos

**Ficha escrita sola por Lui** el 2026-12-02 (`scripts/casos_scout.py`) desde el
proyecto `/Users/raymondvonblon/Desktop/Proyectos_IA/MusicReelsOS`. Prueba de que el trabajo existe: 31 entregables en disco.

**Tipo: obra propia (herramienta o proyecto de Raymond).**
No hay venta cerrada de este proyecto, así que NO se puede contar como un encargo de cliente: se cuenta como algo que El Socio construyó, que es prueba de capacidad igual.

Si algo de aquí no es exacto, córrigelo en este archivo: el motor lee este texto, no el proyecto.

## Qué pedía
un músico que graba y escribe sus propias canciones no tiene forma de convertir ese catálogo en una máquina que capte interesados mientras duerme

## Qué se hizo
- se indexó el catálogo de canciones detectando beats y ventana óptima de cada una
- se generaron guiones A/B pensados para abrir conversación, no solo para sumar vistas
- se renderizaron los reels en formato vertical con subtítulos sincronizados a la voz
- se montó un tablero donde cada reel se aprueba antes de salir
- se conectó un aviso automático que llega apenas alguien muestra interés
- se dejó corriendo un ciclo continuo que repite el proceso solo

## Qué cambió
de tener canciones guardadas sin más destino que el perfil, a tener un sistema que las convierte en reels con guion, corte al beat y aviso automático cuando alguien se interesa

## Lo que NO se puede decir
El nombre del cliente y su marca: **no hay permiso escrito**, así que el caso sale anónimo.
Y nunca presentarlo como un encargo que alguien pagó: no lo fue.
Nada de cifras privadas. Para nombrarlo, pon `permiso: si` en el bloque de abajo — y eso solo
después de tener el permiso por escrito.

```caso
clave: musicreelsos
permiso: no
nombre_real: MusicReelsOS
como_se_dice: un sistema que convierte canciones propias en reels de ventas automáticos
nicho: musico-reels-leads
que_cambio: de tener canciones guardadas sin más destino que el perfil, a tener un sistema que las convierte en reels con guion, corte al beat y aviso automático cuando alguien se interesa
ve: pantallaReel, chat, grid, boton, reloj, carpetas, montaje
prohibido: MusicReelsOS
```

```angulos
cancion-dormida | una cancion terminada que nadie mas que tu habia escuchado
aviso-automatico | el telefono avisando solo cuando alguien se interesa, sin que nadie este mirando la pantalla
aprobar-no-fabricar | el trabajo que cambia de crear cada video a solo decir si o no antes de que salga
ciclo-que-no-duerme | un proceso que sigue trabajando aunque el musico este dormido o en otra cosa
de-vista-a-interesado | la diferencia entre que te vean y que alguien escriba queriendo mas
```
