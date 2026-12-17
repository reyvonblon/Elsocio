---
name: auditoria-legal-ejecutivos
description: >-
  Protocolo de auditoría adversarial en 3 fases para procesos ejecutivos, títulos
  valores (pagarés, letras, facturas), prescripción cambiaria, notificaciones
  electrónicas y defensa patrimonial en Colombia (CGP, Código de Comercio y Ley
  2213 de 2022). Activar cuando El Socio audite un expediente judicial, revise una
  tesis de defensa de un abogado o prepare insumos técnicos para litigio ejecutivo.
---

# Auditoría Legal Adversarial de Procesos Ejecutivos (Colombia)

Skill fundacional del **Área Legal de El Socio** para ejecutar auditorías técnicas adversariales sobre demandas ejecutivas, títulos valores y borradores de defensa antes de radicar memoriales en juzgados civiles colombianos.

> **Aviso de alcance profesional:** El Socio entrega **auditoría documental, verificación jurisprudencial/aritmética e insumos técnicos para abogado titulado** (o memoriales de solicitud directa permitidos por la ley sin derecho de postulación, como el amparo de pobreza del art. 152 CGP). No sustituye la representación judicial por abogado inscrito cuando el proceso supera la mínima cuantía (art. 73 CGP).

---

## 1. Reglas de confidencialidad y OPSEC (obligatorias)

1. **Aislamiento de expedientes reales:** Todo expediente de un cliente o socio debe vivir en su propia carpeta con un archivo `.sin-casos` adentro (para que el motor de contenidos de El Socio jamás filtre datos privados en Reels) y estar excluido en el `.gitignore` del repositorio principal conectado a GitHub (si se versiona, debe ser en un repo Git **local sin remoto público**).
2. **Prohibición de actos de renuncia tácita a la prescripción (art. 2514 C.C.):** Cuando exista posibilidad de prescripción consumada, **prohibir de inmediato** cualquier abono parcial, llamada de negociación, solicitud de plazo, acuerdo de pago o inclusión juramentada de la deuda en solicitudes de insolvencia (art. 539 num. 3 CGP).

---

## 2. Método obligatorio en 3 fases (anti-sesgo de confirmación)

### FASE 1 — Dictamen primario e inspección visual (sin leer la tesis previa)
1. **Separar hechos de opinión:** Construir `HECHOS_NEUTRALES.md` con cronología exacta, partes, cuantía, juzgado y citas textuales.
2. **Inspeccionar SIEMPRE las imágenes escaneadas reales del PDF, NUNCA confiar solo en el OCR:**
   - Verificar con lupa espacios manuscritos en el título valor (tasas de interés, número de cuotas, fechas de primera y última cuota, tachaduras, tintas distintas entre texto impreso y manuscrito).
   - Hacer la **prueba aritmética completa**:
     - ¿El número de meses calendario entre la 1ª cuota y la última cuota coincide con el número de cuotas escritas?
     - ¿`número_cuotas × valor_cuota` cuadra con `capital + intereses_pactados` según la carta de instrucciones (art. 622 C.Co.)?
     - ¿La cuota pactada alcanza siquiera a cubrir el interés remuneratorio del mes 1 sobre el saldo insoluto? (Si `capital × tasa_mensual > cuota`, hay amortización negativa imposible y falta de claridad del título, art. 422 CGP).
   - Inspeccionar visualmente el **sello o nota de endoso**: si el endosante es persona jurídica, verificar si el sello en el título identifica **nombre, cédula y cargo del representante legal firmante** (**art. 663 C.Co.**) y cruzarlo con el Certificado de Cámara de Comercio (facultades y límites cuantitativos).
3. **Auditar cada comprobante de pago uno por uno:** Verificar número de aprobación/comprobante, fecha, hora, cuenta origen y destino para detectar recibos duplicados/reenviados antes de proponer una excepción temeraria de pago parcial.

### FASE 2 — Contraste y verificación contra fuente oficial
1. **Verificación de toda sentencia citada:** Confirmar existencia, año exacto, Magistrado Ponente, tipo de proceso (no confundir reglas exclusivas de vivienda —art. 19 Ley 546/1999— con obligaciones mercantiles ordinarias —art. 69 Ley 45/1990—) y sentido real en `cortesuprema.gov.co`, `corteconstitucional.gov.co` o PDF oficial con código de firma electrónica de la Rama Judicial. **Marcar y descartar toda cita no verificable.**
2. **Verificación de tasas e indicadores oficiales:**
   - Tasa de IBC y Usura de la Superintendencia Financiera (**certificación mensual** en consumo y ordinario, verificando resolución exacta de cada mes; distinguir usura en intereses remuneratorios vs. moratorios para la sanción del **art. 72 de la Ley 45 de 1990**).
   - SMLMV del año de radicación de la demanda para validar cuantía (**mínima ≤ 40 SMLMV = única instancia sin derecho de postulación obligatorio; menor > 40 y ≤ 150 SMLMV = primera instancia con apelación y abogado obligatorio**, arts. 17, 18, 25, 26 y 73 CGP; competencia de consultorios jurídicos limitada en civil a única instancia por **art. 9 num. 4 Ley 2113 de 2021**).
   - Tope vigente de **inembargabilidad de cuentas de ahorro y depósitos de bajo monto** (Carta Circular anual de octubre de la Superfinanciera) y personería jurídica independiente de entidades financieras escindidas (p. ej. **Nequi S.A. Compañía de Financiamiento** frente a oficios dirigidos solo a Bancolombia S.A.).

### FASE 3 — Redacción de la refutación de la contraparte y caza ofensiva
1. **Escribir el mejor memorial posible del acreedor** antes de cerrar la estrategia, identificando cómo atacará nuestra defensa principal.
2. **Lista de chequeo de caza ofensiva en ejecutivos colombianos:**
   - **Prescripción cambiaria (art. 789 C.Co. — 3 años) + interrupción ineficaz (art. 94 CGP — 1 año desde estado al demandante; CSJ `SC712-2022`):**
     - Verificar si la cláusula aceleratoria es automática o facultativa.
     - Revisar la fecha precisada por el demandante bajo el **art. 431 inc. final CGP** y la tensión entre vinculación a la fecha declarada en la demanda (p. ej. Tribunal Superior de Medellín rad. `05001310301620210024003` del 16-dic-2025, avalado en `CSJ STC1357-2026`, `STC6059-2022`, `STC5179-2023`) vs. irretroactividad de aceleración no comunicada (Tribunales de Bogotá `2003-00287-02` y Buga `Auto 085-2018`).
     - **Regla táctica de oro:** No aportar desde la defensa pruebas extrajudiciales que desmientan la aceleración confesada por el demandante cuando la defensa principal es la prescripción total; estructurar la defensa subsidiaria sobre intereses (art. 69 Ley 45/1990) apoyándose en la orfandad probatoria del expediente.
     - Invocar el **art. 882 inc. 2 C.Co.**: prescrito el título valor, **se extingue también la obligación originaria o fundamental** (contractual o extracontractual).
   - **Notificaciones híbridas (art. 8 Ley 2213 de 2022 vs. arts. 291–292 CGP):**
     - Detectar mezcla prohibida de regímenes (`CSJ STC7684-2021`, `STC16733-2022`), pero **computar siempre los términos defensivos bajo la hipótesis más estricta** (2 días hábiles tras acuse + vacancia judicial del art. 118 CGP + festivos Ley Emiliani).
     - No pedir nulidad de notificación tardía (art. 133.8 CGP) si para la fecha del acto tardío la prescripción ya estaba consumada (solo regalaría conducta concluyente sin beneficio); reservarla para tumbar notificaciones previas ocultas bajo el **art. 95 num. 5 CGP**.
   - **Los tres relojes del demandado y la suspensión por Amparo de Pobreza:**
     - Controlar los **3 días** de reposición contra el mandamiento (**art. 430 inc. 2 CGP**, preclusivo para requisitos formales del título y del endoso), **5 días** para pagar (art. 431) y **10 días** para excepciones de mérito (art. 442).
     - Si el demandado en menor/mayor cuantía no tiene abogado ni recursos, radicar en el **Día 1** solicitud pura de **Amparo de Pobreza con designación de apoderado (arts. 151, 152 inc. 3 y 154 CGP)** para congelar simultáneamente el término restante de reposición y de excepciones, advirtiendo el riesgo de multa de 1 SMLMV si se deniega (art. 153 inc. 2 CGP) o incidente del art. 158 CGP.
   - **Pruebas ofensivas obligatorias al contestar:**
     - Exigir **exhibición y depósito físico del título valor original** bajo el art. 624 C.Co. y el apercibimiento de terminación del mandamiento de pago.
     - Exigir desglose contable de la obligación causal cuando hubo espacios en blanco (art. 622 C.Co. — especialmente inclusión indebida de lucro cesante donde solo se autorizaron daños materiales).
     - En cobros por daños a activos asegurados, exigir certificación contable/juramentada de **indemnizaciones pagadas por aseguradoras (subrogación del art. 1096 C.Co. / prohibición de doble cobro)**.

---

## 3. Formato estándar del entregable de auditoría

1. **Veredicto en 5 líneas** (¿se sostiene la tesis?, probabilidad real y acción inmediata).
2. **Errores encontrados** en el análisis o borrador previo (qué dice, por qué está mal, posición correcta).
3. **Tabla de verificación de citas y cifras** en fuente oficial.
4. **La refutación de la contraparte** (redactada como si representáramos al ejecutante).
5. **Huecos nuevos** ordenados por fuerza litigiosa.
6. **Probabilidad numérica de éxito** (total vs. reducción parcial).
7. **Plan de acción con fechas hábiles exactas**.
8. **Incógnitas del expediente** que cambiarían el dictamen.
