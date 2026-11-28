# Registro de reels — El Socio

Lo mantiene `scripts/reel_plan.py` (skill `reel-del-socio`, Paso 3). **No editar a mano la
tabla**: se usa para impedir que dos reels sean el mismo video.

Reglas que se comprueban antes de crear un reel:

1. Entre un reel y el anterior cambian **mínimo 3 de los 6 ejes** (estructura, narrador,
   gancho, visual, ritmo, cierre). **Cambiar el nicho no cuenta** y por eso el nicho va en la
   columna de contexto, no en la combinación.
2. Si la combinación coincide en **6 o más campos** con alguno de los últimos 10 reels, se
   descarta y se elige otra.

| # | Fecha | Formato | Público | Estructura | Narrador | Gancho | Visual | Ritmo | Cierre | Nicho | Gancho usado |
|---|-------|---------|---------|------------|----------|--------|--------|-------|--------|-------|--------------|
