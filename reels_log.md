# Registro de reels — El Socio

Lo mantiene `scripts/reel_plan.py` (skill `reel-del-socio`, Paso 3). **No editar a mano la
tabla**: se usa para impedir que dos reels sean el mismo video.

Reglas que se comprueban antes de crear un reel:

1. Entre un reel y el anterior cambian **mínimo 3 de los 6 ejes** (estructura, narrador,
   gancho, visual, ritmo, cierre). **Cambiar el nicho no cuenta** y por eso el nicho va en la
   columna de contexto, no en la combinación.
2. Si la combinación coincide en **6 o más campos** con alguno de los últimos 10 reels, se
   descarta y se elige otra.

| # | Fecha | Formato | Público | Estructura | Narrador | Gancho | Visual | Ritmo | Cierre | Nicho | Pieza | Gancho usado |
|---|-------|---------|---------|------------|----------|--------|--------|-------|--------|-------|-------|--------------|
| 1 | 2026-11-28 | b2b | empresa | resultado-primero | tercera | numero | datos | pausado | resumen | automatizacion-agencias-estudios | 23 | Cuarenta y ocho horas. |
| 2 | 2026-11-28 | primera | local | cronologica | primera | confesion | tipografia | rapido | giro | fichas-tecnicas-ropa | 24 | Le mandé catorce notas de voz a un taller. |
| 3 | 2026-11-28 | demo | independiente | pregunta-respuesta | segunda | en-accion | interfaz | medio | pregunta-flotando | agente-whatsapp-citas | 25 | Once y media de la noche. A tu consultorio le acaba de entrar esto. |
| 4 | 2026-11-28 | comparativo | independiente | comparacion | tercera | pregunta | partido | pausado | pregunta-flotando | cocinas-closets-render | 27 | ¿Por qué dos carpinteros con la misma madera y el mismo taller termina |
| 5 | 2026-11-28 | caso | empresa | problema-solucion | primera | polemica | zoom | rapido | marca | ecommerce-catalogo-visual | 28 | Tu catálogo no necesita más fotos. |
| 6 | 2026-11-28 | errores | local | problema-solucion | segunda | numero | objeto | medio | marca | catalogo-mayorista-digital | 29 | Tres cosas hacen que pierdas el pedido en el mensaje, no en la visita. |
| 7 | 2026-12-01 | primera | empresa | cronologica | tercera | en-accion | zoom | pausado | contraste | autores-autopublicados-amazon | 34 | Publica su libro a medianoche y nadie lo encuentra. |
| 8 | 2026-12-03 | pregunta | local | resultado-primero | primera | polemica | datos | rapido | giro | herramientas-internas-pymes | 41 | No creo que tu empresa necesite un sistema. |
| 9 | 2026-12-04 | b2b | independiente | pregunta-respuesta | segunda | pregunta | partido | medio | resumen | contenido-reels-marcas | 42 | ¿Por qué tus últimos reels no se parecen entre ellos? |
| 10 | 2026-12-13 | comparativo | independiente | comparacion | tercera | confesion | tipografia | pausado | resumen | diseno-grafico-independiente | 81 | Un diseñador entrega el logo y se desaparece del proyecto |
