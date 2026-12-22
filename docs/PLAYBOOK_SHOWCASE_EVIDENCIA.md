# Playbook — Rama de Formato: Showcase de Evidencia (iPhone Studio)

Esta es la **nueva rama de formato de Reels** de El Socio, complementaria al motor 3D Noir (`PLAYBOOK_BLENDER_NOIR_PRO.md`).

## Cuándo usar esta rama
Usar **siempre** que tengamos **evidencia visual real** que el cliente deba ver funcionando con sus propios ojos:
- Lanzamiento o actualización de una **página web** (propia o de cliente).
- **Demos interactivas / apps / paneles** (ej. Platea, bots de WhatsApp, CRM, dashboards).
- **Antes y después visual** (fotografía de producto, fichas técnicas, carruseles, reels).
- **Casos de éxito con prueba en pantalla** (métricas reales, flujos automatizados).

> **Regla de oro:** No mezclar forzadamente el personaje 3D encima de capturas de pantalla si no comparten narrativa. En esta rama, el protagonista absoluto es la **evidencia real dentro del iPhone 16 Pro de titanio** sobre estudio obsidiana limpio.

## Estándares aprobados (No negociables)
1. **Audio-first bloqueado al frame:** cada frase de voz PRO (`voz_socio_s5`) se escribe para lo que ocurre exactamente en esa escena.
2. **Velocidad real 1x:** cada sección se graba en su propio clip nativo `430×860` sin CSS zoom y sin scroll acelerado.
3. **Estética limpia aprobada:**
   - Fondo obsidiana `#070709` con halo carmesí sutil (**sin rayas de cuadrícula**).
   - **Sin burbuja / píldora superior** arriba del iPhone.
   - Marco Titanium iPhone 16 Pro con Dynamic Island, esquinas OLED redondeadas y sombra suave.
   - Subtítulos cinéticos de 2–3 palabras (`Plus Jakarta Sans` ExtraBold, acento carmesí `#E12D3F`) **siempre debajo del teléfono** (zona segura IG).
   - Cierre editorial limpio (`Tu problema, resuelto.` + `LINK EN EL PERFIL`).
4. **Diseño sonoro (-14 LUFS):** cama jazz-noir con sidechain ducking + whooshes graves en cada `xfade` + sub-bass impact y flare carmesí en la escena marcada con `"climax": true`.

## Cómo generar un nuevo Reel de Evidencia
1. Crea un JSON siguiendo la plantilla [showcase_spec_web_launch.json](./showcase_spec_web_launch.json).
2. Ejecuta:
```bash
/Users/raymondvonblon/Desktop/Proyectos_IA/VideoStudio/.venv/bin/python \
  scripts/render_reel_showcase_evidencia.py \
  --spec docs/showcase_spec_web_launch.json \
  --out redes/previews/mi_caso/reel_evidencia.mp4
```
3. **QA visual obligatorio:** extrae frames clave con `ffmpeg` e inspecciona antes de publicar.

## Pieza de referencia aprobada
- Video master: `docs/ig-media/el_socio_web_launch_pro.mp4`
- Spec plantilla: `docs/showcase_spec_web_launch.json`
