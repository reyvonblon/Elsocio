---
name: traduccion-libros-kdp
description: >-
  Pipeline editorial completo para traducir, humanizar y localizar libros en español
  a múltiples idiomas (Inglés, Portugués, Alemán, Francés e Italiano) listos para
  Amazon KDP (Kindle + Tapa blanda) pasando detectores de IA (ZeroGPT / GPTZero) y
  auditoría editorial. Activar SIEMPRE que un cliente pida traducir o actualizar un
  libro en Word (.docx), Google Docs o PDF para publicarlo en otros idiomas.
---

# Traducción y Localización Editorial de Libros para Amazon KDP

Skill estándar de **El Socio** para transformar cualquier manuscrito en español (`.docx`) en ediciones internacionales listas para **Amazon KDP (Kindle eBook + Tapa blanda)** con calidad editorial humana, `0` errores de formato y validación anti-detector de IA.

> **Benchmark probado (caso real *Auto Sanación*, 83 págs., 366 párrafos):**
> - Inglés: **0% IA** en ZeroGPT · Portugués: **0% IA** · Alemán: **3.1% IA** · Francés: **25.3% (`Likely Human written`)**.

---

## 1. Idiomas soportados en KDP (Kindle + Tapa blanda)
- **Prioridad comercial (soporte completo Kindle + Tapa blanda):** Inglés (`en-US`), Portugués Brasil (`pt-BR`), Alemán (`de-DE`), Francés (`fr-FR`), Italiano (`it-IT`).
- **Nota sobre Chino:** KDP **no** soporta chino en Tapa blanda y Amazon cerró Kindle China; solo ofrecerlo para eBook (Taiwán/diáspora) si el cliente lo pide explícitamente.

---

## 2. Flujo obligatorio paso a paso

### Paso 1 — Inspección y respaldo
1. Respalda el archivo original del cliente en `<proyecto>/manuscritos/originales/`.
2. Ejecuta `scripts/kdp_book_pipeline.py inspect <archivo_es.docx>` para extraer:
   - Todos los párrafos numerados (`es_extracted.txt`).
   - Encabezados (`word/header*.xml`) y pies de página (`word/footer*.xml`) ocultos.
   - Tamaño de página (ej. `6" × 9"`), márgenes e imágenes (`word/media/*`).
3. **Revisa visualmente todas las imágenes internas** del `.docx`:
   - Identifica gráficas, tablas como imagen o citas con texto en español (y elimina cualquier imagen con marca de agua de stock como Shutterstock).
   - Recrea esas gráficas limpias en cada idioma destino en alta resolución.
4. **Revisa párrafos partidos por error en el original** (oraciones cortadas con Enter a mitad de frase) y correos con mayúscula inicial en la página de derechos (`Nombre@...` → minúscula).

### Paso 2 — Traducción y humanización (reglas anti-detector)
0. **REGLA DE ORO — CERO SUAVIZADO (fidelidad total al impacto del autor):**
   - **NUNCA suavices, atenúes ni autocensures** afirmaciones médicas, espirituales, testimonios o datos escritos por el autor en el original (por ejemplo, nunca cambiar *"está comprobado que cualquier enfermedad puede ser sanada"* por *"puede apoyar procesos de sanación"*, ni *"enfermos terminales"* por *"casos graves"*, ni *"exactamente igual"* por *"muy parecida"*, ni *"medicina alternativa"* por *"enfoque integrativo"*).
   - El criterio debe ser **100% idéntico en todos los idiomas**: el lector en inglés, portugués, alemán, francés o italiano debe recibir exactamente la misma fuerza y convicción que el autor puso en español.
1. **Si el cliente ya tiene una traducción humana previa (actualización):**
   - **NUNCA reescribas todo desde cero.** Conserva la traducción humana original como base en los párrafos sin cambios y haz solo **correcciones quirúrgicas** de errores reales + traducción de los párrafos nuevos del español. Esto preserva la perplejidad humana real (0% IA en ZeroGPT).
2. **Si es traducción nueva desde español (PT, DE, FR, IT, EN):**
   - Usa subagentes paralelos por idioma dividiendo el manuscrito en bloques manejables (~70–140 párrafos por JSON).
   - **Tono por idioma:**
     - **PT (Brasil):** `você` cálido y natural (nunca portugués europeo rígido).
     - **DE:** `du` cercano moderno (estándar actual en bienestar/no ficción; nunca `Sie` frío), comillas `„…“`.
     - **FR:** `tu` cálido y directo (evitar estilo de ensayo académico universitario), comillas `« … »`.
     - **IT:** `tu` cercano y fluido.
     - **EN:** inglés americano natural, directo y conversacional.
3. **Reglas estrictas anti-IA (OBLIGATORIAS en todos los idiomas):**
   - **`0` guiones largos (`—`)** y **`0` guiones medios (`–`)** — es la señal #1 de los detectores. Usar comas, puntos o paréntesis cortos.
   - **`0` puntos y coma (`;`)** — reemplazar por puntos seguidos cortos o comas.
   - **Mínimo de dos puntos (`:`) explicativos en mitad de frase** (especialmente en francés). Solo usar `:` en etiquetas, URLs, ISBN o introducciones de lista.
   - **Prohibido envolver múltiples oraciones dentro de paréntesis `( ... )`** al limpiar puntuación. Ningún paréntesis debe contener `. `, `? ` o `! `.
   - **Cero clichés de LLM por idioma:**
     - EN: `delve`, `tapestry`, `paramount`, `pivotal`, `beacon`, `testament`, `embark on a`, `navigate`, `uncover`, `shift`, `reclaim`, `foster`, `cultivate`, `yet`, `truly`, `simply`, `deeply`, `not just X, it's Y`.
     - PT: `mergulhar profundamente`, `jornada transformadora`, `tapeçaria`, `de suma importância`, `medicina química` (usar `remédios sintéticos`).
     - DE: `tief eintauchen`, `transformative Reise`, `von größter Bedeutung`, `dein volles Potenzial entfalten`.
     - FR: `notamment`, `en effet`, `c'est ainsi que`, `bel et bien`, `véritable`, `mettre en lumière`, `ouvrir la porte à`, `non seulement`, `dès lors`, `par ricochet`, `doctoresse` (usar `médecin`), `médecine chimique` (usar `médicaments de synthèse`).
   - **Coherencia editorial entre idiomas:**
     - Unificar **títulos académicos** de la biografía del autor exactamente iguales en todos los idiomas.
     - Mantener los términos propios/espirituales del autor (ej. *"El Creador"*, nombres propios, correos, URLs).
     - En **ISBN** (página de derechos): conservar el ISBN existente si es actualización de un idioma ya publicado; para **idiomas nuevos**, colocar marcador `[ISBN asignado por Amazon KDP]` en ese idioma (cada edición/idioma en KDP lleva ISBN nuevo propio).

### Paso 3 — Ensamblaje XML limpio + Localización invisible
Usa `scripts/kdp_book_pipeline.py build` sobre el `.docx` original en español para preservar 100% de estilos, fuentes, saltos de página, códigos QR y tamaño de página KDP:
1. Reemplazar textos de cuerpo (`word/document.xml`) preservando `w:rPr`, `w:br[@w:type="page"]` y `w:drawing`.
2. **Traducir `word/header*.xml`** (título y subtítulo de encabezado en cada hoja).
3. **Traducir `word/footer*.xml`** (`pág.` → `Page` en EN/FR, `Pág.` en PT, `Seite` en DE, `Pag.` en IT).
4. **Cambiar el idioma del corrector de Word (`w:lang`)** en `document.xml`, `styles.xml`, `header*.xml` y `footer*.xml` al idioma destino (`en-US`, `pt-BR`, `de-DE`, `fr-FR`, `it-IT`) para que Word no subraye todo el libro en azul/rojo al abrirlo el cliente.

### Paso 4 — Portadas (Kindle + Tapa blanda PDF 300 DPI)
1. **Portada Kindle (`1600 × 2560 px`):** editar directo sobre la portada maestra del cliente interpolando el fondo de manera bidimensional (`top`/`bottom`) sin deformar ilustraciones, sellos ni nombre del autor. Traducir solo título, subtítulo y línea de credenciales.
2. **Pliego Tapa blanda PDF (`300 DPI`):** respetar exactamente el `/MediaBox` oficial de KDP (ej. `12.43" × 9.25"` para `6" × 9"` de ~83 páginas con sangrado `0.125"`):
   - Derecha: portada traducida.
   - Centro: lomo con título + autor rotados `-90°`.
   - Izquierda: contraportada traducida + bio corta + recuadro libre (`2.0" × 1.2"`) abajo a la derecha para el código de barras de KDP.
3. **Inspección visual obligatoria** con `view_file` de cada portada y pliego (especialmente en alemán, que suele ser el idioma más largo) para confirmar `0` choques de texto y degradados sin costuras.

### Paso 5 — Estrategia de subida y lanzamiento en KDP (nuevos idiomas)
1. **Guardar como Borrador:** subir manuscritos (PDF 300 DPI con fuentes incrustadas para tapa blanda; EPUB/KPF para Kindle), portadas, HTML de descripción y las 7 casillas de palabras clave (≤50 bytes) en borrador hasta publicar sincronizado.
2. **Categorías (3 casillas KDP):** 1 categoría principal + 1 subcategoría afín + 1 subcategoría ultra-nicho real (baja competencia y 100% relevante) para apuntar al sello **#1 Best Seller**.
3. **Ventana de lanzamiento (`$0.99 USD`):** abrir el eBook a `$0.99` (regalía 35%) las primeras 48–72 h mientras se activa la **Tribu Propia** (contactos del autor en los países destino para compras y reseñas verificadas). Al Día 4 subir al tramo de **70% regalías** (`$2.99`–`$9.99`) y encender Amazon Ads.
4. **KDP Select (Kindle Unlimited):** activar solo si el eBook será **exclusivo de Amazon** por 90 días (habilita KENP y *Countdown Deals*).
5. **Libro Inteligente (embudo):** incluir QR limpio (en papel) y enlace clicable (en Kindle) hacia el servicio, mentoría o WhatsApp del autor.
6. **Prácticas viejas prohibidas:** nunca repetir palabras a la fuerza en la descripción (*keyword stuffing*), nunca subir `.docx` directo a tapa blanda ni quemar pauta en likes de Fan Page.

---

## 3. Checklist obligatorio antes de entregar al cliente
- [ ] `100%` de párrafos traducidos (`0` texto en español residual).
- [ ] `0` guiones largos (`—`), `0` guiones medios (`–`), `0` puntos y coma (`;`).
- [ ] `0` paréntesis desbalanceados o que envuelvan múltiples oraciones.
- [ ] Párrafos partidos en el original unidos limpiamente.
- [ ] Correos en minúscula y títulos académicos unificados entre todos los idiomas.
- [ ] `word/header*.xml`, `word/footer*.xml` y `w:lang` localizados al idioma destino.
- [ ] Imágenes internas sin texto en español ni marcas de agua.
- [ ] Portadas Kindle y pliegos PDF verificados visualmente.

## 4. Script reutilizable conectado
- Pipeline de extracción, ensamblaje y auditoría: [kdp_book_pipeline.py](./scripts/kdp_book_pipeline.py)
