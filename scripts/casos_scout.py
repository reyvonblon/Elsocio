#!/usr/bin/env python3
"""Lui busca solo los trabajos nuevos y los convierte en casos del banco.

El banco de `casos/` no se llena a mano. Este script mira lo que Raymond realmente hizo —las
carpetas de proyecto de `~/Desktop/Proyectos_IA`, los clientes de `El Socio/clientes/` y la
tabla `ventas`— y escribe la ficha del caso: cómo se presenta, qué cambió, qué objetos puede
dibujar el motor y cinco ángulos distintos para contarlo. De ahí lo toma `casos.py` y sale en
los reels sin repetir ángulo.

## La prueba de entregable (lo único que impide publicar una mentira)

Un README no es un trabajo. Hay carpetas en el disco que describen un proyecto **planeado**, y
un reel que cuente eso como caso de éxito se cae en la primera conversación de venta — y ahí se
pierde el cliente, no el reel. Así que antes de redactar nada se exige **prueba en disco**:

  - archivos entregables de verdad (`.mp4`, `.png`, `.pdf`, `.html`, `.csv`, `.wav`…) dentro de
    las carpetas donde un proyecto deja lo que entregó (`out/`, `outputs/`, `clientes/`,
    `docs/`, `assets/`, `public/`, `episodios/`…), **o**
  - una fila en la tabla `ventas` (si alguien pagó, el trabajo existió).

Un proyecto con documentación y sin entregables **no entra**: queda en la lista de "todavía no
es un caso" y se vuelve a mirar en el siguiente ciclo. Nada se inventa y nada se adorna: lo que
el modelo escribe sale de los propios documentos del proyecto.

## Lo que nunca hace solo

**Nombrar al cliente.** Todo caso descubierto entra con `permiso: no`, así que sale anónimo. El
permiso escrito es una conversación con una persona y eso no lo decide un script. Cambiar un
caso a `permiso: si` es una línea en su archivo, y la decide Raymond.

## Cómo dejar un proyecto fuera para siempre

Un archivo vacío llamado `.sin-casos` (o `NO_CASOS.md`) en la raíz del proyecto y Lui no lo
vuelve a mirar. Es para el trabajo real que no se puede contar: diseños privados, material de un
cliente bajo acuerdo, cualquier cosa cuyo secreto no esté escrito en el README — porque lo que no
está escrito, el modelo no lo puede respetar.

Uso:
    python3 scripts/casos_scout.py --escanear          # qué hay, qué entra y qué no (sin API)
    python3 scripts/casos_scout.py --incorporar        # redacta el siguiente caso nuevo
    python3 scripts/casos_scout.py --incorporar 808    # uno concreto
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ / "scripts") not in sys.path:
    sys.path.insert(0, str(RAIZ / "scripts"))

import casos  # noqa: E402
import content_manager  # noqa: E402
import llm_router  # noqa: E402
import reel_plan  # noqa: E402
import reel_visual  # noqa: E402
import sales_agent  # noqa: E402

# Dónde vive el trabajo de Raymond.
RAICES = (Path.home() / "Desktop" / "Proyectos_IA", RAIZ / "clientes")

# Carpetas que no son proyectos (o que son este mismo).
IGNORAR = {"El Socio", "_plantillas", "Contexto", "node_modules", ".git", "__pycache__"}

# El freno de mano para un proyecto privado. Un archivo con cualquiera de estos nombres en la
# raíz del proyecto y Lui no lo mira nunca más.
#
# Por qué hace falta: hay trabajo real que NO se puede contar. Los diseños de VBLON son el
# ejemplo — las fichas técnicas existen, están entregadas y son un caso excelente, pero las
# piezas, las medidas y los mecanismos son privados. La guarda `prohibido` de un caso escrito a
# mano tapa eso; un caso redactado solo por el modelo no sabe qué es secreto, porque el secreto
# no está marcado en ninguna parte del README. Ante la duda, el proyecto se marca y no entra.
MARCAS_PRIVADO = (".sin-casos", "NO_CASOS.md", "NO_CASOS.txt")

# Donde un proyecto deja lo que entregó.
DIRS_ENTREGABLE = ("out", "outputs", "clientes", "docs", "assets", "renders", "public",
                   "episodios", "exports", "entregables", "redes", "data")
EXT_ENTREGABLE = (".mp4", ".mov", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".pdf", ".html",
                  ".csv", ".wav", ".mp3", ".xlsx", ".docx")
MIN_ENTREGABLES = 3

# De dónde sale lo que el modelo lee del proyecto.
DOCS = ("README.md", "ESTADO.md", "AGENTS.md", "CLAUDE.md", "HANDOFF.md", "PROGRESO.md", "LEEME.md")
MAX_DOC_CHARS = 7000

MODELO_DEFECTO = "claude-sonnet-5"
MAX_TOKENS = 2000

# El vocabulario que el motor sabe dibujar. Un `ve` fuera de esto tumba el borrador: una ficha
# que pide un objeto que no existe produce un reel con una escena vacía, y eso ya está prohibido.
VOCABULARIO_VE = frozenset(reel_visual.VISTAS) | frozenset(reel_visual.PIEZAS)

MAX_PARECIDO_ANGULO = 0.5

# Un reintento con el motivo del rechazo de vuelta (igual que hace el cerebro de contenido).
MAX_INTENTOS = 2

# Y memoria de lo que no se pudo redactar, para no pagar la misma llamada todos los días. Vive
# en `data/` (que no se sube a Git) porque es estado de ejecución, no documentación. Un proyecto
# descartado se vuelve a intentar cuando pasen DIAS_REINTENTO: sus documentos pueden cambiar.
DESCARTES = RAIZ / "data" / "casos_descartados.json"
DIAS_REINTENTO = 30


# ------------------------------------------------------------------ escanear el disco

def _slug(nombre: str) -> str:
    sin = unicodedata.normalize("NFD", nombre.lower())
    sin = "".join(c for c in sin if unicodedata.category(c) != "Mn")
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", sin)).strip("-")


def _entregables(ruta: Path) -> list[str]:
    """Archivos que parecen algo entregado. Se mira poco y en sitios concretos: recorrer un
    proyecto entero en un Mac con cientos de miles de archivos cuesta minutos."""
    hallados: list[str] = []
    candidatas = [ruta] + [ruta / d for d in DIRS_ENTREGABLE]
    for carpeta in candidatas:
        if not carpeta.is_dir():
            continue
        try:
            hijos = list(carpeta.iterdir())
        except OSError:
            continue
        for hijo in hijos:
            if hijo.is_file() and hijo.suffix.lower() in EXT_ENTREGABLE:
                hallados.append(str(hijo.relative_to(ruta)))
            elif hijo.is_dir() and hijo.name not in IGNORAR and carpeta != ruta:
                try:
                    hallados += [str(n.relative_to(ruta)) for n in hijo.iterdir()
                                 if n.is_file() and n.suffix.lower() in EXT_ENTREGABLE]
                except OSError:
                    continue
            if len(hallados) > 60:
                return hallados
    return hallados


def _docs(ruta: Path) -> str:
    partes: list[str] = []
    nombres = list(DOCS)
    # Un proyecto puede llamar a su documentación como quiera (`CONTEXTO_Y_PROSPECTOS.md`), así
    # que después de los nombres conocidos entra cualquier .md de la raíz.
    try:
        nombres += sorted(h.name for h in ruta.iterdir()
                          if h.is_file() and h.suffix == ".md" and h.name not in DOCS)
    except OSError:
        pass
    for nombre in nombres:
        archivo = ruta / nombre
        if archivo.is_file():
            try:
                texto = archivo.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if texto.strip() and not texto.strip().startswith("@"):
                partes.append(f"--- {nombre}\n{texto.strip()}")
    return "\n\n".join(partes)[:MAX_DOC_CHARS]


def _ventas_por_proyecto() -> dict[str, dict]:
    """Las ventas cerradas, indexadas por slug del proyecto. Una venta prueba el trabajo."""
    try:
        import database  # noqa: PLC0415 — no se exige la BD para un --escanear en seco
        if not database.DB_PATH.exists():
            return {}
        with database._conn() as con:
            filas = con.execute(
                "select cliente, proyecto, concepto, notas, fecha from ventas").fetchall()
    except Exception:  # noqa: BLE001 — sin BD el escaneo sigue valiendo
        return {}
    ventas: dict[str, dict] = {}
    for fila in filas:
        d = dict(fila)
        for campo in ("proyecto", "cliente"):
            if d.get(campo):
                ventas[_slug(str(d[campo]))] = d
    return ventas


def _cubiertos() -> set[str]:
    """Los slugs de proyecto que algún caso del banco ya cuenta.

    Un caso escrito a mano puede cubrir VARIAS carpetas (las historias del bar salen de
    `venta_historias`, `Amigos con Derechos` y `clientes/la_sangucheria`), así que el archivo
    del caso lo declara en su campo `proyectos`. Sin esto el scout escribiría una ficha nueva
    para una carpeta que ya tiene la suya y el mismo trabajo saldría dos veces en el feed.
    """
    cubiertos: set[str] = set()
    for clave, caso in casos.cargar().items():
        cubiertos.add(clave)
        for nombre in str(caso.get("proyectos", "")).split(","):
            if nombre.strip():
                cubiertos.add(_slug(nombre))
        cubiertos.add(_slug(caso.get("nombre_real", "")))
    return cubiertos


def escanear() -> list[dict]:
    """Los proyectos del disco con su veredicto. No llama a ninguna API."""
    ya = _cubiertos()
    ventas = _ventas_por_proyecto()
    vistos: set[str] = set()
    candidatos: list[dict] = []
    for raiz in RAICES:
        if not raiz.is_dir():
            continue
        for ruta in sorted(p for p in raiz.iterdir() if p.is_dir()):
            if ruta.name in IGNORAR or ruta.name.startswith("."):
                continue
            slug = _slug(ruta.name)
            if slug in vistos:
                continue
            vistos.add(slug)
            if any((ruta / m).exists() for m in MARCAS_PRIVADO):
                candidatos.append({
                    "slug": slug, "nombre": ruta.name, "ruta": str(ruta),
                    "veredicto": "privado", "motivo": "marcado como privado por Raymond",
                    "entregables": [], "n_entregables": 0, "venta": False, "docs": "",
                })
                continue
            docs = _docs(ruta)
            entregables = _entregables(ruta)
            venta = ventas.get(slug)
            if slug in ya:
                veredicto, motivo = "ya_en_el_banco", "ya tiene ficha en `casos/`"
            elif not docs:
                veredicto, motivo = "no", "la carpeta no dice qué es (sin README ni ESTADO)"
            elif len(entregables) < MIN_ENTREGABLES and not venta:
                veredicto = "todavia_no"
                motivo = (f"solo {len(entregables)} archivos entregables y ninguna venta: "
                          "parece un proyecto planeado, no un trabajo hecho")
            elif _descartado(slug):
                veredicto, motivo = "descartado", f"en cuarentena: {_descartado(slug)}"
            else:
                veredicto = "si"
                motivo = (f"{len(entregables)} entregables en disco"
                          + (f" + venta cerrada el {venta['fecha']}" if venta else ""))
            candidatos.append({
                "slug": slug, "nombre": ruta.name, "ruta": str(ruta),
                "veredicto": veredicto, "motivo": motivo,
                "entregables": entregables[:12], "n_entregables": len(entregables),
                "venta": bool(venta), "docs": docs,
            })
    return candidatos


def _leer_descartes() -> dict:
    try:
        return json.loads(DESCARTES.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — un archivo corrupto no puede frenar el escaneo
        return {}


def _anotar_descarte(slug: str, motivo: str) -> None:
    datos = _leer_descartes()
    previo = datos.get(slug, {})
    datos[slug] = {"fecha": date.today().isoformat(), "motivo": motivo[:300],
                   "intentos": int(previo.get("intentos", 0)) + 1}
    DESCARTES.parent.mkdir(parents=True, exist_ok=True)
    DESCARTES.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def _descartado(slug: str) -> str:
    """El motivo por el que este proyecto está en cuarentena, o '' si se puede intentar."""
    d = _leer_descartes().get(slug)
    if not d:
        return ""
    try:
        dias = (date.today() - date.fromisoformat(d["fecha"])).days
    except Exception:  # noqa: BLE001
        return ""
    if dias >= DIAS_REINTENTO:
        return ""
    return d.get("motivo", "descartado antes")


# ------------------------------------------------------------------ revisar el borrador

def _parecido(a: str, b: str) -> float:
    pa, pb = reel_plan._palabras(a), reel_plan._palabras(b)
    if not pa or not pb:
        return 0.0
    return len(pa & pb) / len(pa | pb)


def _lista(valor) -> list[str]:
    """Una lista, venga como lista o como cadena separada por comas.

    El esquema pide un array y el modelo a veces manda `"lista, agenda, chat"`. Sin esto el
    código iteraba la cadena letra por letra y el borrador se rechazaba con un error ilegible.
    """
    if isinstance(valor, str):
        return [p.strip() for p in valor.split(",") if p.strip()]
    return [str(v).strip() for v in (valor or []) if str(v).strip()]


def revisar_borrador(campos: dict) -> list[str]:
    """Las comprobaciones duras del borrador. Vacío = se puede guardar."""
    campos["ve"] = _lista(campos.get("ve"))
    campos["prohibido"] = _lista(campos.get("prohibido"))
    fallos: list[str] = []
    for clave in ("como_se_dice", "que_cambio"):
        if not str(campos.get(clave, "")).strip():
            fallos.append(f"falta `{clave}`")
    ve = campos["ve"]
    fuera = [v for v in ve if v not in VOCABULARIO_VE]
    if fuera:
        fallos.append(f"objetos que el motor no sabe dibujar: {', '.join(fuera[:8])}")
    if len(ve) < 3:
        fallos.append("menos de 3 objetos en `ve`: el reel se quedaría sin qué enseñar")
    angulos = campos.get("angulos") or []
    if len(angulos) < 3:
        fallos.append("menos de 3 ángulos: el caso se agota en dos reels")
    # Los ángulos tienen que ser distintos ENTRE SÍ y distintos de todo lo que ya hay en el
    # banco: un ángulo repetido con otras palabras es el mismo reel otra vez.
    frases = [str(a.get("tension", "")) for a in angulos if isinstance(a, dict)]
    for i, uno in enumerate(frases):
        for otro in frases[i + 1:]:
            if _parecido(uno, otro) > MAX_PARECIDO_ANGULO:
                fallos.append(f"dos ángulos son el mismo: {uno[:40]!r} / {otro[:40]!r}")
    for caso in casos.cargar().values():
        for vieja in caso["angulos"].values():
            for nueva in frases:
                if _parecido(nueva, vieja) > MAX_PARECIDO_ANGULO:
                    fallos.append(
                        f"el ángulo {nueva[:40]!r} ya existe en el caso {caso['clave']}")
    # Y las mismas guardas que cualquier texto que acabe en pantalla: cero cifras, cero precios,
    # cero carnada de interacción.
    texto = " ".join([str(campos.get("como_se_dice", "")), str(campos.get("que_cambio", "")), *frases])
    fallos += [f"guarda de contenido: {m}" for m in content_manager.revisar_pieza("", texto, "")]
    return sorted(set(fallos))


# ------------------------------------------------------------------ redactar con el modelo

_ESQUEMA = {
    "name": "proponer_caso",
    "description": ("Convierte un trabajo YA HECHO en la ficha de un caso para los reels. "
                    "Todo sale de los documentos del proyecto que vienen en el mensaje: si algo "
                    "no está escrito ahí, no se escribe."),
    "input_schema": {
        "type": "object",
        "properties": {
            "como_se_dice": {
                "type": "string",
                "description": ("Cómo se presenta el cliente SIN nombrarlo, en una frase corta "
                                "('una autora que vende su libro en Amazon', 'un bar de barrio'). "
                                "Nunca el nombre, la marca ni el título de su producto."),
            },
            "que_cambio": {
                "type": "string",
                "description": ("El antes y el después en una frase, sin cifras y sin adornos. "
                                "Si los documentos no dicen un resultado medido, se describe el "
                                "cambio de estado y nada más. Prohibido inventar un número."),
            },
            "nicho": {
                "type": "string",
                "description": "Etiqueta corta con guiones para el antirrepetición (ej. 'libro-amazon-kdp').",
            },
            "ve": {
                "type": "array",
                "items": {"type": "string", "enum": sorted(VOCABULARIO_VE)},
                "description": ("De 3 a 7 objetos de ESTA lista que el motor puede dibujar para "
                                "contar este caso. Solo los que la historia realmente necesita."),
            },
            "prohibido": {
                "type": "array",
                "items": {"type": "string"},
                "description": ("Palabras que NO pueden aparecer en un reel de este caso: el "
                                "nombre del cliente y su marca, y los datos privados (regalías, "
                                "unidades vendidas). Sin cifras."),
            },
            "angulos": {
                "type": "array",
                "description": ("CINCO ángulos DISTINTOS de contar este mismo caso. Cada uno abre "
                                "una tensión diferente, no es la misma frase con otras palabras. "
                                "El enemigo es siempre el problema, nunca la persona."),
                "items": {
                    "type": "object",
                    "properties": {
                        "clave": {"type": "string", "description": "nombre-corto-con-guiones"},
                        "tension": {"type": "string",
                                    "description": "La tensión en una frase hablada, sin cifras ni dígitos."},
                    },
                    "required": ["clave", "tension"],
                },
            },
            "que_pedia": {"type": "string", "description": "El problema con el que llegó, 1-2 frases."},
            "que_se_hizo": {"type": "string", "description": "Lo que se entregó, en 3 a 6 líneas separadas por '\\n- '."},
        },
        "required": ["como_se_dice", "que_cambio", "nicho", "ve", "angulos", "que_pedia", "que_se_hizo"],
    },
}

_INSTRUCCIONES = (
    "Eres Lui, el motor de El Socio. Conviertes un trabajo que YA SE HIZO en la ficha de un caso "
    "para los reels de Instagram.\n\n"
    "REGLAS QUE NO SE NEGOCIAN:\n"
    "- Todo lo que escribas sale de los documentos del proyecto que te paso. Si un dato no está "
    "ahí, NO EXISTE: no lo supongas, no lo redondees y no lo adornes. Un caso adornado se cae en "
    "la primera conversación de venta.\n"
    "- PROHIBIDO nombrar al cliente, su marca o el título de su producto. No hay permiso escrito. "
    "Se habla de él por lo que es, no por cómo se llama.\n"
    "- PROHIBIDO escribir dígitos o cifras de cualquier tipo (ni precios, ni porcentajes, ni "
    "plazos, ni resultados). Si hace falta una cantidad, va en palabras ('cuatro idiomas').\n"
    "- PROHIBIDO pedir like, comentario, guardado, seguimiento o 'link en bio'.\n"
    "- El enemigo del reel es el problema, nunca la persona: jamás insinúes que el cliente lo "
    "hacía mal.\n"
    "- Los cinco ángulos tienen que abrir cinco tensiones DISTINTAS. Si dos se parecen, el caso "
    "se agota en dos reels y el feed empieza a repetirse.\n"
    "- PALABRAS QUE LA GUARDA BLOQUEA y que no puedes usar en `como_se_dice`, `que_cambio` ni en "
    "los ángulos: precio, vale, cuesta, costo, tarifa, cobro, anticipo, presupuesto, cotización, "
    "descuento, promoción, gratis, y cualquier moneda. Si el proyecto es justo de precios o de "
    "cotizar, cuenta el PROBLEMA sin nombrar el dinero: 'la cuenta que se arma a mano cada vez', "
    "'el número que se le dice distinto a cada cliente'."
)


# Instrucciones de formato para la cascada gratis (claude -p / agy -p / Qwen HP): esos motores
# no tienen `tool_use` forzado, así que hay que pedirles el JSON por prompt y validarlo a mano
# con las MISMAS guardas (`revisar_borrador`) que el camino de la API paga.
_FORMATO_JSON_CASCADA = (
    "\n\nRESPONDE ÚNICAMENTE con un objeto JSON válido (sin \\`\\`\\`, sin texto antes ni "
    "después) con EXACTAMENTE estas claves:\n"
    '{"como_se_dice": "...", "que_cambio": "...", "nicho": "...", '
    '"ve": ["..."], "prohibido": ["..."], '
    '"angulos": [{"clave": "...", "tension": "..."}, ...], '
    '"que_pedia": "...", "que_se_hizo": "..."}\n'
    f"`ve` SOLO puede contener palabras de esta lista: {', '.join(sorted(VOCABULARIO_VE))}.\n"
    "`angulos` debe tener de 3 a 5 objetos con tensiones distintas entre sí."
)

MAX_INTENTOS_CASCADA_GRATIS = 2


def _parsear_json_caso(texto: str) -> dict | None:
    """Extrae y valida el JSON de la cascada gratis. None si no es un dict parseable."""
    limpio = re.sub(r"^```(?:json)?\s*|\s*```\s*$", "", (texto or "").strip(), flags=re.IGNORECASE)
    try:
        dato = json.loads(limpio)
    except Exception:
        return None
    return dato if isinstance(dato, dict) else None


def _redactar_con_cascada_gratis(mensaje: str) -> dict | None:
    """Intenta la ficha del caso con la cascada $0 (perfil creativo). None si se agotan los intentos.

    Usa la MISMA `revisar_borrador` que el camino de API paga: ninguna guarda se relaja por
    venir de un motor gratis.
    """
    prompt = mensaje + _FORMATO_JSON_CASCADA
    error = ""
    for intento in range(MAX_INTENTOS_CASCADA_GRATIS):
        try:
            texto = llm_router.generar(prompt, system=_INSTRUCCIONES, perfil=llm_router.PERFIL_CREATIVO,
                                        max_tokens=MAX_TOKENS)
        except llm_router.ErrorMotorCascada as exc:
            error = f"cascada_gratis_sin_motor: {exc}"
            break
        campos = _parsear_json_caso(texto)
        if campos is None:
            error = "json_invalido_de_cascada_gratis"
        else:
            fallos = revisar_borrador(campos)
            if not fallos:
                return {"ok": True, "campos": campos, "costo_usd": 0.0, "intentos": intento + 1,
                        "motor": "cascada_gratis"}
            error = "; ".join(fallos[:4])
        if intento + 1 < MAX_INTENTOS_CASCADA_GRATIS:
            prompt = (
                mensaje + _FORMATO_JSON_CASCADA + "\n\n"
                f"Tu borrador anterior NO pasó la revisión: {error}\n"
                "Corrígelo EXACTAMENTE en eso y responde de nuevo SOLO con el JSON."
            )
    llm_router._alertar_api_paga("creativo", f"casos_scout.redactar agotó cascada gratis: {error}")
    return None


def redactar(candidato: dict, cfg: dict | None = None) -> dict:
    """Le pide al modelo la ficha del caso: primero la cascada $0, y solo si falla el `tool_use`
    de la API paga (con el mismo reintento llevándole el motivo del rechazo).

    El reintento no es un lujo: la guarda de precios bloquea palabras que en algunos proyectos
    son el tema (un cotizador habla de precios por definición), y la primera redacción cae ahí.
    Devuelve {'ok':bool, 'campos'|'error', 'costo_usd'}.
    """
    cfg = cfg or {}
    pruebas = "\n".join(f"  - {e}" for e in candidato["entregables"])
    # Lo más fácil de mentir sin querer: contar como encargo de cliente algo que Raymond
    # construyó para sí mismo. La prueba no es el texto del README, es si hay una venta.
    encuadre = (
        "ES TRABAJO DE CLIENTE: hay una venta cerrada de este proyecto. Cuéntalo como trabajo "
        "hecho para un negocio, sin nombrarlo nunca."
        if candidato.get("venta") else
        "ES OBRA PROPIA de Raymond, no un encargo pagado por nadie. PROHIBIDO escribir o "
        "insinuar que un cliente lo pidió, que llegó con un problema o que se le entregó. "
        "`como_se_dice` describe LA COSA que se construyó ('una herramienta que…', 'una serie "
        "que…'), nunca a un cliente. `que_pedia` dice qué problema resuelve, no quién lo pidió."
    )
    mensaje = (
        f"PROYECTO: {candidato['nombre']}\n"
        f"ENCUADRE OBLIGATORIO: {encuadre}\n"
        f"PRUEBA DE QUE SE HIZO: {candidato['motivo']}\n"
        f"ARCHIVOS ENTREGADOS (muestra):\n{pruebas}\n\n"
        f"DOCUMENTOS DEL PROYECTO:\n{candidato['docs']}"
    )

    resultado_gratis = _redactar_con_cascada_gratis(mensaje)
    if resultado_gratis is not None:
        return resultado_gratis

    api_key = (cfg.get("ANTHROPIC_API_KEY") or "").strip()
    if not api_key:
        return {"ok": False, "error": "cascada_gratis_fallo_y_sin_api_key"}
    cuerpo = {
        "model": (cfg.get("SALES_AGENT_MODEL") or MODELO_DEFECTO).strip(),
        "max_tokens": MAX_TOKENS,
        "system": _INSTRUCCIONES,
        "tools": [_ESQUEMA],
        "tool_choice": {"type": "tool", "name": "proponer_caso"},
        "messages": [{"role": "user", "content": mensaje}],
    }
    costo = 0.0
    error = ""
    for intento in range(MAX_INTENTOS):
        respuesta = sales_agent.llamar_api(api_key, cuerpo)
        uso = respuesta.get("usage") or {}
        costo += sales_agent.calcular_costo_usd(cuerpo["model"], uso)
        bloques = [b for b in (respuesta.get("content") or [])
                   if b.get("type") == "tool_use" and b.get("name") == "proponer_caso"]
        if not bloques:
            error = "el modelo no llamó a proponer_caso"
        else:
            campos = bloques[0].get("input") or {}
            fallos = revisar_borrador(campos)
            if not fallos:
                return {"ok": True, "campos": campos, "costo_usd": round(costo, 6),
                        "intentos": intento + 1}
            error = "; ".join(fallos[:4])
        if intento + 1 < MAX_INTENTOS:
            cuerpo["messages"] = [
                {"role": "user", "content": mensaje},
                {"role": "assistant", "content": "(borrador rechazado)"},
                {"role": "user", "content": (
                    f"Ese borrador NO pasó la revisión: {error}\n\n"
                    "Vuelve a escribirlo arreglando EXACTAMENTE eso. Si el problema es una "
                    "palabra de dinero, cuenta el mismo problema sin nombrar el dinero. Si el "
                    "problema son objetos que el motor no dibuja, usa solo los del enum. Si dos "
                    "ángulos se parecían, cámbialos por tensiones distintas de verdad.")},
            ]
    return {"ok": False, "error": error, "costo_usd": round(costo, 6), "intentos": MAX_INTENTOS}


# ------------------------------------------------------------------ escribir la ficha

def _ficha(candidato: dict, campos: dict) -> str:
    angulos = "\n".join(f"{_slug(a['clave'])} | {a['tension']}" for a in campos["angulos"])
    # El modelo manda a veces la barra y la ene en vez de un salto de línea de verdad.
    hecho = str(campos["que_se_hizo"]).replace("\\n", "\n").lstrip("- ")
    propio = not candidato.get("venta")
    prohibido = ", ".join(campos.get("prohibido") or []) or candidato["nombre"]
    return f"""# Caso: {campos['como_se_dice']}

**Ficha escrita sola por Lui** el {date.today().isoformat()} (`scripts/casos_scout.py`) desde el
proyecto `{candidato['ruta']}`. Prueba de que el trabajo existe: {candidato['motivo']}.

**Tipo: {'obra propia (herramienta o proyecto de Raymond)' if propio else 'trabajo de cliente (hay venta cerrada en la tabla `ventas`)'}.**
{'No hay venta cerrada de este proyecto, así que NO se puede contar como un encargo de cliente: se cuenta como algo que El Socio construyó, que es prueba de capacidad igual.' if propio else 'Alguien pagó por esto: se puede contar como trabajo hecho para un negocio, siempre sin nombrarlo.'}

Si algo de aquí no es exacto, córrigelo en este archivo: el motor lee este texto, no el proyecto.

## Qué pedía
{campos['que_pedia']}

## Qué se hizo
- {hecho}

## Qué cambió
{campos['que_cambio']}

## Lo que NO se puede decir
El nombre del cliente y su marca: **no hay permiso escrito**, así que el caso sale anónimo.
{'Y nunca presentarlo como un encargo que alguien pagó: no lo fue.' if propio else ''}
Nada de cifras privadas. Para nombrarlo, pon `permiso: si` en el bloque de abajo — y eso solo
después de tener el permiso por escrito.

```caso
clave: {candidato['slug']}
permiso: no
nombre_real: {candidato['nombre']}
como_se_dice: {campos['como_se_dice']}
nicho: {campos['nicho']}
que_cambio: {campos['que_cambio']}
ve: {', '.join(campos['ve'])}
prohibido: {prohibido}
```

```angulos
{angulos}
```
"""


def incorporar(slug: str | None = None, cfg: dict | None = None, *, seco: bool = False) -> dict:
    """Redacta y guarda la ficha del siguiente proyecto que pase la prueba de entregable."""
    # La cuarentena frena el ciclo automático, no a Raymond: si pide un proyecto por su nombre,
    # se intenta igual. Lo que NUNCA se salta es la marca de privado.
    admitidos = ("si", "descartado") if slug else ("si",)
    candidatos = [c for c in escanear() if c["veredicto"] in admitidos]
    if slug:
        candidatos = [c for c in candidatos if c["slug"] == slug or _slug(c["nombre"]) == _slug(slug)]
    if not candidatos:
        return {"ok": True, "nuevos": 0, "motivo": "ningún proyecto nuevo pasa la prueba de entregable"}
    candidato = candidatos[0]
    if seco:
        return {"ok": True, "nuevos": 0, "seco": True, "elegido": candidato["slug"],
                "motivo": candidato["motivo"]}
    res = redactar(candidato, cfg)
    if not res.get("ok"):
        _anotar_descarte(candidato["slug"], str(res.get("error")))
        return {"ok": False, "slug": candidato["slug"], "error": res.get("error"),
                "costo_usd": res.get("costo_usd", 0.0),
                "nota": f"en cuarentena {DIAS_REINTENTO} días: no se vuelve a pagar esta llamada"}
    destino = casos.CASOS_DIR / f"{candidato['slug']}.md"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(_ficha(candidato, res["campos"]), encoding="utf-8")
    # Si la ficha no se puede volver a leer, se borra: un archivo roto en `casos/` dejaría a
    # `casos.elegir()` creyendo que hay material donde no hay.
    if candidato["slug"] not in casos.cargar():
        destino.unlink(missing_ok=True)
        return {"ok": False, "slug": candidato["slug"],
                "error": "la ficha escrita no se pudo releer; se descartó"}
    return {"ok": True, "nuevos": 1, "slug": candidato["slug"], "archivo": str(destino),
            "angulos": len(res["campos"]["angulos"]), "costo_usd": res.get("costo_usd", 0.0)}


# ------------------------------------------------------------------ línea de comandos

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Lui descubre casos nuevos del trabajo real.")
    ap.add_argument("--escanear", action="store_true", help="Qué proyectos hay y qué entra (sin API).")
    ap.add_argument("--incorporar", nargs="?", const="", metavar="SLUG",
                    help="Redacta y guarda la ficha del siguiente caso nuevo (o del slug dado).")
    ap.add_argument("--seco", action="store_true", help="Con --incorporar: dice a quién elegiría y no llama a la API.")
    args = ap.parse_args(argv)

    if args.escanear:
        etiqueta = {"si": "✓ ENTRA", "todavia_no": "· todavía no", "no": "· no",
                    "descartado": "· cuarentena", "privado": "· privado",
                    "ya_en_el_banco": "• ya está"}
        for c in sorted(escanear(), key=lambda x: x["veredicto"]):
            print(f"{etiqueta[c['veredicto']]:14} {c['nombre']:38} {c['motivo']}")
        return 0

    if args.incorporar is not None:
        import autopilot_dispatcher  # noqa: PLC0415
        cfg = autopilot_dispatcher.load_env_file()
        res = incorporar(args.incorporar or None, cfg, seco=args.seco)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("ok") else 1

    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
