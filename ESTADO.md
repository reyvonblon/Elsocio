# ESTADO
## Base aprobada
- Orquestador `socio_cerebro.py` (launchd c/15 min): IMAP+landing → `prospect_hunter` → `sales_agent` → SMTP → `content_brain` → `ig_publisher` → panel `8787`. Todo en `data/el_socio.db`. Pruebas en verde (`python3 scripts/test_X.py`).
- **8 nichos**, 201 consultas. Precio y link de pago: solo Raymond. Correo 15/día, c/15-16 min, ventana 8-21. Token IG de página que no vence; app Meta solo desde la cuenta **Rey Vonblon**. Panel PWA `panel/monitor.html` + push ntfy.
- Voz: `voice_engine.py`, Giuseppe multilingüe (= `voz_definitiva_socio.m4a`), gratis, máster a -14 LUFS con diseño sonoro.
- **Motor de video: `src/ReelSocio.tsx`** (2026-11-28). Cada frase trae escrito **qué se ve y cómo se mueve** (`src/socio/guiones.json`, bloques `[voz]→[ve]→[anim]`); un **plan de 6 ejes** decide cromo, ritmo y cierre. La variación ya **no cuelga del nicho**. `scripts/reel_plan.py` elige el plan y lleva `reels_log.md`: mín. 3 ejes cambian, nada de coincidir en 6+ campos con los últimos 10, **cuota por eje** (ningún valor 3 veces en su ventana; el par visual+ritmo no vuelve antes de 6) y **el gancho se compara en palabras** contra los últimos 20. Medido: 100 reels seguidos sin trabarse y el par visual+ritmo aguanta hasta el 14 (antes, 4). Pruebas: `scripts/test_reel_plan.py`. `redes/generar_reel_socio.py` valida + locuta + renderiza.
- Revisar sin quemar 30 min de render: `npx remotion still ContactoSocio hoja.png --props='{"clave":"demo"}' --browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --gl=swiftshader`.

## En prueba / Pendiente
- **6 reels de muestra renderizados**, uno por cromo (b2b/datos, primera/tipografía, demo/interfaz, comparativo/partido, caso/zoom, errores/objeto). **A la espera del visto bueno de Raymond.** `ig_auto_publish` sigue en 0.
- **Pipeline conectado**: el cerebro escribe el storyboard (`ve` + `anim` por frase, vocabulario de `scripts/reel_visual.py`) y el plan se lo da `reel_plan.proponer_varios()`. Si un plano no dice qué se ve, o ignora el `visual` del plan, la pieza se rechaza antes de gastar voz y render. **Falta probarlo contra la API real** (las pruebas usan respuestas sintéticas).
- `ig_auto_publish` está en **0**. Para publicar mañana hay que ponerlo en 1.
- **Aprendizaje: cableado y apagado a propósito.** `scripts/reel_aprendizaje.py` cruza plan ↔ métricas, pero con alcance 3 toda ratio es ruido: no decide nada hasta tener 5 reels a 7 días con alcance ≥150 por valor de eje, y aun así solo desempata (25% de exploración fija). **El techo de originalidad no es el plan (162.000 combinaciones), es el repertorio visual**: 6 cromos. Se amplía con `redes/extraer_formato.py` + `contexto/biblioteca-formatos.md`.
- **1ª venta cerrada (2026-11-28):** *Pago Auto Sanación* (Francis Jaramillo) — **$1,000 USD** cobrados en **$3.300.000 COP** (tasa preferencial $3.300 COP/USD). Registrada en `data/el_socio.db` tabla `ventas` y visible en el monitor móvil (`panel/monitor.html`).
- Cola fría: 244 leads, cero interesados por correo frío todavía. Cuello de botella: la PyME colombiana no publica a su gente en la web.
- Insights contra Meta funcionando (alcance 3, seguidores 2); faltan el puntaje y las 3 guardas, y no archivar un reel antes de 7 días. Contestar DMs/comentarios de IG no existe: el token no trae `instagram_manage_comments`. NZSTUDIO: buscado y no aparece.

## Descartado
- **Todos los formatos con personajes dibujados** (`ReelMundo`, `ReelCollage`, `ReelDuelo`, `ReelEscenaReal`, `ReelPixel`, `ReelLateral`): con código no se llega a una animación dibujada a mano. Siguen en el repo.
- **`objetos/elector.tsx` como forma de decidir el visual**: adivinaba el objeto con expresiones regulares sobre la frase (ponía una lista de precios sobre "no es el precio") y tenía TODA la variación indexada por nicho — la causa raíz de "todos los reels son el mismo con otro nicho". `ReelObjetos` queda solo de referencia.
- Badge del nicho junto al logo; voces robóticas (`say`) y las 5 gratis alternativas; SSML `<lang>`; bots no oficiales de IG; `remotion render` nativo en Monterey; Tailscale; Calendly externo; cambiar de motor a HyperFrames.
