#!/usr/bin/env python3
"""El vocabulario visual del reel, compartido entre el cerebro y el motor.

Esto es el puente que faltaba para que la vía automática use `ReelSocio`. El cerebro ya
escribía un storyboard (`planos`), pero era el del motor viejo: toma, foco, lado, tarjeta.
Aquí está el del motor nuevo — **qué se ve** y **cómo se mueve**, una entrada por frase.

Dos cosas que este archivo hace cumplir, y que no se pueden dejar al prompt:

  1. **Nada se adivina.** Si un plano no dice qué se ve, o le falta el campo que esa vista
     necesita, la pieza se rechaza con el motivo exacto. La versión anterior del motor
     adivinaba el objeto con expresiones regulares sobre la frase y por eso ponía una lista
     de precios sobre "no es el precio". Mejor una pieza rechazada que una escena mentirosa.
  2. **El plan manda sobre el cerebro.** El eje `visual` del plan lo elige `reel_plan.py`, no
     el modelo. Si el plan dice `datos` y el cerebro devuelve ocho chats, la pieza se rechaza:
     si no, el plan sería decorativo y volveríamos a que todos los reels se parecen.

El vocabulario es un espejo de `redes/video-logo/src/socio/tipos.ts`. Si se agrega una vista
allá, se agrega aquí (y `test_reel_visual.py` comprueba que no se desincronicen).
"""

from __future__ import annotations

import json
import re
from datetime import date as _date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TIPOS_TS = RAIZ / "redes" / "video-logo" / "src" / "socio" / "tipos.ts"

# ------------------------------------------------------------------ vocabulario

VISTAS = ("palabra", "dato", "barras", "chat", "bandeja", "agenda", "partido", "lista", "pieza", "sello")
ANIMACIONES = ("entra", "golpe", "apila", "cuenta", "barre", "tacha", "empuja", "cae", "late", "escribe", "parte")
PIEZAS = ("ficha", "agenda", "plano", "cuarto", "cuartoOk", "grid", "gridMal",
          "lista", "regla", "boton", "ventana", "foto", "bandeja",
          "galeria", "galeriaOk", "pedido", "bocetoCocina", "planoCocina",
          "libro", "libroSerie", "gorra", "prenda",
          "camara", "claqueta", "montaje", "montajeOk", "pantallaReel",
          "plato", "platoOk", "mesaPuesta", "taza", "barra",
          "carpetas", "carpetasOk", "archivador", "tablero", "caja",
          "casa", "edificio", "local", "localLleno", "mapaPunto",
          "carro", "perro", "gato", "telefono", "reloj", "persona",
          # ESTILO ALTERNATIVO (`socio/cine.tsx`): planos nocturnos con su propio fotograma.
          # No se mezclan con las piezas planas dentro del mismo reel — ver la nota del campo
          # `pieza` más abajo y §21 de la guía de estilo.
          "casaCine", "tazaCine", "localCine", "localCineLleno")


# ------------------------------------------------------------------ el estilo del día
#
# `socio/cine.tsx` es un ESTILO ALTERNATIVO, no el estándar: planos nocturnos con su propio
# fotograma, una sola luz y siluetas a contraluz (§21 de la guía de estilo). Raymond, viendo
# las tres velocidades: *"el 4 y el 7 para videos más movidos no está nada mal, se lo puedes
# enseñar a Lui para que alterne este estilo 1-2 veces a la semana"*.
#
# Se decide POR DÍA DE LA SEMANA y no por cuota en el log, a propósito:
#
#   - No hace falta estado nuevo ni una columna más en `reels_log.md`, que lee media docena
#     de scripts. El día de la semana ya lo sabe todo el mundo.
#   - Si un día salen dos reels, los dos van en el mismo estilo. Eso es lo correcto: lo que
#     se publica junto se ve junto, y medio día en cada estilo se lee como descuido.
PIEZAS_CINE = ("casaCine", "tazaCine", "localCine", "localCineLleno")
DIAS_CINE = (1, 4)   # martes y viernes: dos veces por semana, repartidas

# Cuántas piezas de la familia hacen falta para que el estilo se pueda activar.
#
# ESTA GUARDA ES EL MOTIVO DE QUE HOY NO SE ACTIVE, y no es un detalle: un reel gasta cinco o
# seis vistas, y la regla del estilo es «o todas las piezas son de la familia, o ninguna».
# Con las cuatro que hay dibujadas, un reel en modo cine repetiría objeto dos veces — que es
# exactamente lo que el motor entero existe para evitar. En cuanto haya ocho, se enciende
# solo: no hay que acordarse de nada.
MIN_PIEZAS_CINE = 8


def estilo_del_dia(hoy=None) -> str:
    """"cine" o "plano". Se apaga solo mientras el repertorio de cine no dé para un reel."""
    if len(PIEZAS_CINE) < MIN_PIEZAS_CINE:
        return "plano"
    dia = (hoy or _date.today()).weekday()
    return "cine" if dia in DIAS_CINE else "plano"


def piezas_del_dia(hoy=None) -> tuple[str, ...]:
    """Las piezas que el cerebro puede pedir hoy. Las dos familias NO se mezclan: una pieza
    nocturna con su fotograma entre piezas planas no se lee como variedad, se lee como un
    error de montaje."""
    if estilo_del_dia(hoy) == "cine":
        return PIEZAS_CINE
    return tuple(p for p in PIEZAS if p not in PIEZAS_CINE)


# Qué vistas pertenecen a cada visual dominante del plan. Al menos la mitad de los bloques
# tiene que salir de la familia que pidió el plan; el resto puede respirar.
FAMILIA_VISUAL: dict[str, tuple[str, ...]] = {
    "tipografia": ("palabra", "sello"),
    "datos": ("dato", "barras"),
    "interfaz": ("chat", "bandeja", "agenda"),
    "partido": ("partido",),
    "objeto": ("pieza", "lista"),
    "zoom": ("pieza", "palabra"),
}

def texto_familias() -> str:
    """La tabla `FAMILIA_VISUAL` escrita para el prompt del cerebro.

    Se genera y no se escribe a mano por lo mismo que `reel_plan.texto_presupuesto()`: estaba
    copiada en el prompt, y una copia se desincroniza del código en la primera familia nueva
    — entonces el modelo escribe contra una tabla y la guarda rechaza contra otra.
    """
    return " · ".join(f"{visual} -> {'/'.join(vistas)}" for visual, vistas in FAMILIA_VISUAL.items())


# Campos que cada vista NECESITA. Lo que no está aquí es opcional.
OBLIGATORIOS: dict[str, tuple[str, ...]] = {
    "palabra": ("texto",),
    "dato": ("valor", "pie"),
    "barras": ("items",),
    "chat": ("contacto", "mensajes"),
    "bandeja": (),
    "agenda": (),
    "partido": ("a_titulo", "b_titulo"),
    "lista": ("puntos",),
    "pieza": ("pieza",),
    "sello": ("texto",),
}

# Lo mismo que `OBLIGATORIOS`, pero para la vista YA ARMADA (la forma que viaja en
# `guiones.json` y que lee el motor, que no es la del esquema del cerebro: ahí `pieza` es
# `pieza` y aquí es `id`, ahí `puntos` y aquí `items`). Hace falta por separado porque un
# guion escrito a mano entra por esa rama y hasta el 30-nov nadie le miraba los campos: un
# `{"k": "dato"}` sin valor ni pie pasaba la revisión y el motor dibujaba un número vacío.
OBLIGATORIOS_ARMADA: dict[str, tuple[str, ...]] = {
    "palabra": ("texto",),
    "dato": ("valor", "pie"),
    "barras": ("items",),
    "chat": ("contacto", "mensajes"),
    "bandeja": (),
    "agenda": (),
    "partido": ("a", "b"),
    "lista": ("items",),
    "pieza": ("id",),
    "sello": ("texto",),
}

def _texto_campos_obligatorios() -> str:
    """La regla "cada vista exige SUS campos", escrita desde `OBLIGATORIOS`.

    Estaba solo en el validador: el modelo elegía `chat` sin `mensajes` o `barras` sin
    `items`, la pieza se rechazaba y la llamada —0,11-0,15 USD— se tiraba entera. Copiarla
    a mano al esquema sería dejar que se desincronicen; se genera del mismo diccionario.
    """
    partes = [f"{v} exige {' y '.join(repr(c) for c in campos)}"
              for v, campos in OBLIGATORIOS.items() if campos]
    return ("OBLIGATORIO: cada vista pide SUS campos y sin ellos la pieza entera se rechaza — "
            + " · ".join(partes)
            + ". Si no tienes con qué llenarlos, elige otra vista en vez de dejarlos vacíos.")


MAX_TEXTO = 46        # la palabra gigante no puede ser una frase
MAX_ETIQUETA = 22
MAX_PIE = 90


class VisualInvalido(ValueError):
    """El storyboard no se puede renderizar. Lleva los motivos exactos."""


# ------------------------------------------------------------------ esquema para el cerebro

def esquema_plano() -> dict:
    """El esquema JSON de UN plano, tal como lo pide la herramienta del cerebro.

    Es plano (sin uniones) a propósito: la API exige `additionalProperties: false` en cada
    objeto anidado, y una unión discriminada ahí dentro es una fuente de HTTP 400. El
    discriminador es `ve`, y `normalizar_plano` comprueba que vengan los campos de esa vista.
    """
    txt = {"type": "string"}
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "ve": {"type": "string", "enum": list(VISTAS),
                   "description": (
                       "QUÉ SE VE mientras suena esta frase. palabra = la frase en tipografía gigante · "
                       "dato = un número grande con su pie · barras = dos o tres barras comparadas · "
                       "chat = una conversación real con quien escribe y qué se contesta · "
                       "bandeja = mensajes sin responder · agenda = la semana con sus huecos · "
                       "partido = pantalla partida A contra B · lista = puntos numerados · "
                       "pieza = uno de los objetos ya dibujados · sello = una estampa de cierre.\n"
                       + _texto_campos_obligatorios())},
            "anim": {"type": "string", "enum": list(ANIMACIONES),
                     "description": (
                         "CÓMO SE MUEVE. Un verbo con intención, no un efecto: cuenta (solo sobre un "
                         "número) · tacha (sobre algo que se desmiente) · apila (sobre algo que se "
                         "acumula: mensajes que llegan, puntos de una lista) · barre (se descubre de "
                         "izquierda a derecha) · empuja (acercamiento lento) · parte (se abre en dos) · "
                         "cae · golpe · late · entra · escribe.")},
            "marca": {**txt, "description": (
                "El trozo EXACTO y SEGUIDO de la frase que va resaltado en el subtítulo "
                "(cópialo literal de la frase, 1 a 5 palabras). Si no copias literal, no se resalta nada.")},
            "texto": {**txt, "description": f"palabra/sello: la palabra o frase corta en grande (máx {MAX_TEXTO} caracteres)."},
            "sub": {**txt, "description": "palabra: línea pequeña debajo, en mayúsculas cortas."},
            "tachado": {"type": "boolean", "description": "palabra: la frase se tacha (úsalo con anim 'tacha')."},
            "valor": {**txt, "description": "dato: el número tal como se lee ('48 h', '3 de cada 4'). Sin moneda ni porcentajes."},
            "desde": {**txt, "description": "dato: desde qué número sube la cuenta (con anim 'cuenta')."},
            "pie": {**txt, "description": f"dato/barras/sello: la línea explicativa de abajo (máx {MAX_PIE})."},
            "etiqueta": {**txt, "description": f"pieza/bandeja/agenda: la píldora bajo el objeto, mayúsculas, máx {MAX_ETIQUETA}."},
            "pieza": {"type": "string", "enum": list(piezas_del_dia()),
                      "description": (
                          "pieza: cuál. ficha = ficha técnica · agenda = semana · plano = planta · "
                          "cuarto = espacio vacío · cuartoOk = espacio amoblado · grid = lote correcto · "
                          "gridMal = lote con fallas · lista = archivo viejo · regla = medida mal marcada · "
                          "boton = resuelto · ventana = una aplicación · foto = una foto de producto de verdad · "
                          "bandeja = bandeja · galeria = las fotos que el negocio ya tiene, cada una sobre otro "
                          "fondo · galeriaOk = esas mismas fotos ya parejas · pedido = pedido escrito a mano con "
                          "una referencia tachada · bocetoCocina = un alzado de cocina tanteado a pulso "
                          "(línea temblorosa, esquinas pasadas, «más o menos así») · planoCocina = ESE MISMO "
                          "alzado ya medido (cotas, ejes, cajetín). Los dos juntos en un `partido` son lo que "
                          "hace VER la diferencia entre adivinar y enseñar, en vez de contarla · "
                          "libro = un libro publicado, de pie · libroSerie = ESE MISMO libro cuatro "
                          "veces, que es como se cuenta una edición en varios idiomas · gorra y "
                          "prenda = la ropa de la que habla una ficha técnica, siempre LISAS: nunca "
                          "el diseño de un cliente · camara = una cámara de video sobre trípode · "
                          "claqueta = una claqueta de rodaje · montaje = una línea de tiempo con el "
                          "material tirado (clips sueltos, desalineados, el audio por su cuenta) · "
                          "montajeOk = ESA MISMA línea de tiempo ya montada (clips pegados, "
                          "transiciones, el audio debajo y el cabezal corriendo). Los dos juntos en "
                          "un `partido` enseñan la diferencia entre tener material y tener una pieza · "
                          "pantallaReel = la pieza terminada reproduciéndose en un celular · "
                          "plato = un plato servido a lo que salga (todo amontonado, la salsa "
                          "derramada) · platoOk = ESE MISMO plato con LOS MISMOS elementos ya "
                          "emplatado. Los dos juntos en un `partido` enseñan por qué una foto se ve "
                          "cara y la otra no · mesaPuesta = un puesto de mesa desde arriba · "
                          "taza = un café recién servido · barra = la barra de un bar · "
                          "carpetas = las carpetas de la empresa tiradas en un montón, con los "
                          "papeles saliéndose · carpetasOk = ESAS MISMAS carpetas de pie y con las "
                          "pestañas escalonadas. Los dos juntos en un `partido` enseñan qué cuesta "
                          "encontrar una cosa · archivador = un archivador con un cajón abierto · "
                          "tablero = un tablero de tareas en tres columnas · caja = una caja de "
                          "cartón abierta (un pedido, un envío, una entrega) · casa = una casa · "
                          "edificio = un bloque de oficinas · local = un local con toldo, sin nadie "
                          "delante · localLleno = ESE MISMO local con cola en la puerta. Los dos "
                          "juntos en un `partido` dicen «tu local, un martes» · mapaPunto = un mapa "
                          "con un punto marcado · carro = un carro · perro y gato = la mascota de "
                          "un cliente · telefono = un teléfono con un aviso entrando · reloj = el "
                          "tiempo que pasa · persona = una figura de pie, sin cara ni gesto: "
                          "«alguien», el dueño, el que contesta. "
                          "— ESTILO ALTERNATIVO, plano de película (fondo nocturno propio, una "
                          "sola luz, siluetas a contraluz): casaCine · tazaCine · localCine = un "
                          "local cerrado de noche · localCineLleno = ESE MISMO local con cola en "
                          "la puerta, recortada contra la luz del escaparate. REGLA: si un reel "
                          "usa una de estas, TODAS sus piezas tienen que ser de esta familia — una "
                          "pieza nocturna entre piezas planas se lee como un error de montaje.")},
            "items": {"type": "array",
                      "description": ("barras: OBLIGATORIO si `ve` es 'barras', y van 2 o 3, cada "
                                      "una con su `et` (nombre). Una barra sola, o sin nombre, "
                                      "TUMBA la pieza entera: no hay comparación que mostrar. Si "
                                      "no tienes dos cosas que comparar, usa otro `ve`."),
                      "items": {"type": "object", "additionalProperties": False, "properties": {
                          "et": {**txt, "description": "Nombre de la barra, corto."},
                          "valor": {**txt, "description": "Lo que se lee a la derecha ('2 días'). Sin moneda."},
                          "v": {"type": "number", "description": "Largo de la barra, de 0 a 1."},
                          "marcado": {"type": "boolean", "description": "true = va en el color de acento."},
                      }}},
            "puntos": {"type": "array", "items": txt, "description": "lista: los puntos, de 2 a 4, cortos."},
            "marcado": {"type": "integer", "description": "lista: cuál punto está encendido (empezando en 0)."},
            "contacto": {**txt, "description": "chat: quién está del otro lado ('Taller de confección', 'Número nuevo')."},
            "estado": {**txt, "description": "chat: la línea bajo el nombre ('en línea', 'sábado · 11:47 p. m.')."},
            "mensajes": {"type": "array", "description": "chat: de 1 a 4 mensajes, en orden.",
                         "items": {"type": "object", "additionalProperties": False, "properties": {
                             "de": {"type": "string", "enum": ["ellos", "tu", "socio"],
                                    "description": "ellos = el cliente · tu = el dueño · socio = El Socio contestando."},
                             "texto": {**txt, "description": "Lo que dice la burbuja."},
                             "audio": {**txt, "description": "Si es nota de voz, su duración ('1:12') en vez de texto."},
                             "hora": {**txt, "description": "Marca de hora pequeña."},
                         }}},
            "escribiendo": {"type": "boolean", "description": "chat: se ven los tres puntos de 'escribiendo'."},
            "filas": {"type": "integer", "description": "bandeja: cuántas filas (3 a 6)."},
            "sinLeer": {"type": "integer", "description": "bandeja: cuántas sin responder."},
            "ocupados": {"type": "array", "items": {"type": "integer"}, "description": "agenda: casillas ya ocupadas (0 a 23)."},
            "nuevos": {"type": "array", "items": {"type": "integer"}, "description": "agenda: casillas que se encienden en esta frase."},
            "a_titulo": {**txt, "description": "partido: título del lado A (el negocio sin resolver)."},
            "a_pie": {**txt, "description": "partido: línea pequeña del lado A."},
            "a_pieza": {"type": "string", "enum": list(piezas_del_dia()),
                        "description": "partido: el objeto que se ve en el lado A. Úsalo casi siempre: "
                                       "dos columnas de texto se leen como una diapositiva, no como una comparación."},
            "b_pieza": {"type": "string", "enum": list(piezas_del_dia()),
                        "description": "partido: el objeto que se ve en el lado B."},
            "b_titulo": {**txt, "description": "partido: título del lado B (el que sí lo resolvió)."},
            "b_pie": {**txt, "description": "partido: línea pequeña del lado B."},
            "gana": {"type": "string", "enum": ["a", "b"], "description": "partido: qué lado se resalta."},
        },
    }


def guia_plano_texto() -> str:
    """El esquema de UN plano, escrito para el prompt en vez de como casillas de la herramienta.

    Por qué existe (2026-11-30): el storyboard viajaba como un array de objetos tipados, con
    un campo por cada cosa que puede verse en cualquier vista. Eran 37 campos opcionales, y la
    API los cuenta todos: `Schemas contains too many optional parameters (40), limit: 24` —
    HTTP 400 en cada intento. El pipeline automático no habría escrito una sola pieza, y se
    habría descubierto con un día entero sin contenido.

    La salida no es recortar el vocabulario (el vocabulario es lo que impide las escenas
    vacías): es que el storyboard viaje como TEXTO JSON en un solo campo. Lo que se pierde del
    tipado lo pone `normalizar_plano`, que ya era estricto y ahora además es el único portero.
    La tabla de campos se genera de `esquema_plano()`, así que sigue habiendo una sola fuente
    de verdad y no dos que se desincronizan.
    """
    esq = esquema_plano()
    lineas = []
    for campo, d in esq["properties"].items():
        tipo = d.get("type", "")
        if d.get("enum"):
            tipo = "uno de: " + " / ".join(str(x) for x in d["enum"])
        elif tipo == "array":
            tipo = "lista"
        lineas.append(f"  · {campo} ({tipo}): {d.get('description', '')}")
    return "\n".join(lineas)


def leer_planos(valor) -> list[dict]:
    """El storyboard venga como lista (vía antigua) o como texto JSON (la de ahora)."""
    if isinstance(valor, list):
        return [p for p in valor if isinstance(p, dict)]
    if not isinstance(valor, str) or not valor.strip():
        return []
    try:
        datos = json.loads(valor)
    except json.JSONDecodeError as e:
        raise VisualInvalido(
            f"`planos` no es JSON válido ({e.msg}, línea {e.lineno}). Tiene que ser un ARRAY "
            "de objetos, uno por frase, sin texto alrededor ni ```json.") from e
    if not isinstance(datos, list):
        raise VisualInvalido("`planos` tiene que ser un ARRAY JSON, uno por frase.")
    return [p for p in datos if isinstance(p, dict)]


# ------------------------------------------------------------------ normalización

def _texto(v, limite: int) -> str:
    return " ".join(str(v or "").split())[:limite]


def normalizar_plano(bruto: dict, i: int) -> tuple[dict, str, str]:
    """Un plano del cerebro -> (ve, anim, marca). Lanza `VisualInvalido` si no se puede pintar."""
    if not isinstance(bruto, dict):
        raise VisualInvalido(f"bloque {i}: el plano no es un objeto")
    # Un guion escrito a mano en `guiones.json` ya trae la vista armada (`ve` es el objeto, no
    # el nombre). Se acepta tal cual: así el mismo storyboard sirve para el render directo y
    # para el pipeline, y no hay dos formatos que mantener sincronizados.
    if isinstance(bruto.get("ve"), dict):
        armada = dict(bruto["ve"])
        vista_armada = str(armada.get("k"))
        if vista_armada not in VISTAS:
            raise VisualInvalido(f"bloque {i}: vista desconocida {armada.get('k')!r}")
        for campo in OBLIGATORIOS_ARMADA[vista_armada]:
            if not armada.get(campo):
                raise VisualInvalido(
                    f"bloque {i}: la vista {vista_armada!r} necesita {campo!r} y vino vacío")
        if vista_armada == "pieza" and str(armada.get("id")) not in piezas_del_dia():
            raise VisualInvalido(
                f"bloque {i}: pieza {armada.get('id')!r} no es de la familia de hoy "
                f"({estilo_del_dia()}). Las dos familias no se mezclan dentro de un reel.")
        anim_ya = str(bruto.get("anim") or "").strip()
        if anim_ya not in ANIMACIONES:
            raise VisualInvalido(f"bloque {i}: 'anim' es {anim_ya!r} y tiene que ser una de {', '.join(ANIMACIONES)}")
        return armada, anim_ya, _texto(bruto.get("marca"), 60)
    vista = str(bruto.get("ve") or "").strip()
    if vista not in VISTAS:
        raise VisualInvalido(f"bloque {i}: ESCENA VACÍA — 've' es {vista!r} y tiene que ser una de {', '.join(VISTAS)}")
    anim = str(bruto.get("anim") or "").strip()
    if anim not in ANIMACIONES:
        raise VisualInvalido(f"bloque {i}: 'anim' es {anim!r} y tiene que ser una de {', '.join(ANIMACIONES)}")
    for campo in OBLIGATORIOS[vista]:
        if not bruto.get(campo):
            raise VisualInvalido(f"bloque {i}: la vista {vista!r} necesita {campo!r} y vino vacío")

    ve: dict = {"k": vista}
    if vista == "palabra":
        ve["texto"] = _texto(bruto["texto"], MAX_TEXTO)
        if bruto.get("sub"):
            ve["sub"] = _texto(bruto["sub"], MAX_ETIQUETA * 2)
        if bruto.get("tachado"):
            ve["tachado"] = "si"
    elif vista == "sello":
        ve["texto"] = _texto(bruto["texto"], MAX_ETIQUETA)
        if bruto.get("pie"):
            ve["pie"] = _texto(bruto["pie"], MAX_PIE)
    elif vista == "dato":
        ve["valor"] = _texto(bruto["valor"], 14)
        ve["pie"] = _texto(bruto["pie"], MAX_PIE)
        if bruto.get("desde"):
            ve["desde"] = _texto(bruto["desde"], 14)
    elif vista == "barras":
        items = []
        for it in list(bruto["items"])[:3]:
            if not isinstance(it, dict) or not it.get("et"):
                continue
            fila = {"et": _texto(it["et"], 24), "v": max(0.0, min(1.0, float(it.get("v") or 0.5)))}
            if it.get("valor"):
                fila["valor"] = _texto(it["valor"], 12)
            if it.get("marcado"):
                fila["marcado"] = True
            items.append(fila)
        if len(items) < 2:
            raise VisualInvalido(f"bloque {i}: 'barras' necesita al menos dos barras con nombre")
        ve["items"] = items
        if bruto.get("pie"):
            ve["pie"] = _texto(bruto["pie"], MAX_PIE)
    elif vista == "chat":
        mensajes = []
        for m in list(bruto["mensajes"])[:4]:
            if not isinstance(m, dict):
                continue
            quien = str(m.get("de") or "ellos").strip()
            burbuja: dict = {"de": quien if quien in ("ellos", "tu", "socio") else "ellos"}
            if m.get("audio"):
                burbuja["audio"] = _texto(m["audio"], 6)
            elif m.get("texto"):
                burbuja["texto"] = _texto(m["texto"], 120)
            else:
                continue
            if m.get("hora"):
                burbuja["hora"] = _texto(m["hora"], 14)
            mensajes.append(burbuja)
        if not mensajes:
            raise VisualInvalido(f"bloque {i}: 'chat' sin ningún mensaje que mostrar")
        ve["contacto"] = _texto(bruto["contacto"], 28)
        ve["estado"] = _texto(bruto.get("estado") or "en línea", 28)
        ve["mensajes"] = mensajes
        if bruto.get("escribiendo"):
            ve["escribiendo"] = True
    elif vista == "bandeja":
        ve["filas"] = max(3, min(6, int(bruto.get("filas") or 5)))
        ve["sinLeer"] = max(0, min(ve["filas"], int(bruto.get("sinLeer") or ve["filas"] - 1)))
    elif vista == "agenda":
        ve["ocupados"] = [int(x) for x in (bruto.get("ocupados") or []) if 0 <= int(x) <= 23][:14]
        nuevos = [int(x) for x in (bruto.get("nuevos") or []) if 0 <= int(x) <= 23][:10]
        if nuevos:
            ve["nuevos"] = nuevos
    elif vista == "partido":
        ve["a"] = {"titulo": _texto(bruto["a_titulo"], 40)}
        ve["b"] = {"titulo": _texto(bruto["b_titulo"], 40)}
        if bruto.get("a_pie"):
            ve["a"]["pie"] = _texto(bruto["a_pie"], 48)
        if bruto.get("b_pie"):
            ve["b"]["pie"] = _texto(bruto["b_pie"], 48)
        for lado, campo in (("a", "a_pieza"), ("b", "b_pieza")):
            if str(bruto.get(campo) or "") in piezas_del_dia():
                ve[lado]["pieza"] = str(bruto[campo])
        if bruto.get("gana") in ("a", "b"):
            ve["gana"] = bruto["gana"]
    elif vista == "lista":
        puntos = [_texto(x, 36) for x in list(bruto["puntos"])[:4] if str(x).strip()]
        if len(puntos) < 2:
            raise VisualInvalido(f"bloque {i}: 'lista' necesita al menos dos puntos")
        ve["items"] = puntos
        if bruto.get("marcado") is not None and 0 <= int(bruto["marcado"]) < len(puntos):
            ve["marcado"] = int(bruto["marcado"])
    else:  # pieza
        if str(bruto["pieza"]) not in piezas_del_dia():
            raise VisualInvalido(
                f"bloque {i}: pieza {bruto['pieza']!r} no es de la familia de hoy "
                f"({estilo_del_dia()}). Las dos familias no se mezclan dentro de un reel.")
        ve["id"] = str(bruto["pieza"])

    if bruto.get("etiqueta") and vista in ("pieza", "bandeja", "agenda"):
        ve["etiqueta"] = _texto(bruto["etiqueta"], MAX_ETIQUETA).upper()
    return ve, anim, _texto(bruto.get("marca"), 60)


def _marca_literal(frase: str, marca: str) -> str:
    """La marca solo vale si aparece LITERAL y seguida en la frase; si no, se cae sola.

    El subtítulo resalta un tramo contiguo. Una marca inventada no resaltaría nada y se vería
    como un fallo, así que es mejor quedarse sin énfasis que con un énfasis fantasma.
    """
    def pelar(s: str) -> str:
        s = s.lower().translate(str.maketrans("áéíóúüñ", "aeiouun"))
        return " ".join(re.findall(r"[a-z0-9]+", s))
    return marca if marca and pelar(marca) and pelar(marca) in pelar(frase) else ""


def construir_visuales(frases: list[str], planos: list[dict], plan: dict) -> dict:
    """Convierte el storyboard del cerebro en los props de `ReelSocio`.

    `frases` son gancho + bloques + cierre, en orden. Tiene que haber un plano por frase: si
    sobra o falta uno, el guion y la imagen van desalineados y eso es exactamente la queja de
    'la animación no coincide con lo que dice la voz'.
    """
    if len(planos) != len(frases):
        raise VisualInvalido(
            f"hay {len(frases)} frases y {len(planos)} planos: tiene que haber uno por frase")

    visuales, animaciones, marcas = [], [], []
    for i, (frase, bruto) in enumerate(zip(frases, planos)):
        ve, anim, marca = normalizar_plano(bruto, i)
        visuales.append(ve)
        animaciones.append(anim)
        marcas.append(_marca_literal(frase, marca) or None)

    familia = FAMILIA_VISUAL.get(plan.get("visual", ""), ())
    if familia:
        dentro = sum(1 for v in visuales if v["k"] in familia)
        if dentro * 2 < len(visuales):
            raise VisualInvalido(
                f"el plan pide visual {plan['visual']!r} ({', '.join(familia)}) y solo "
                f"{dentro} de {len(visuales)} bloques lo usan: el plan quedaría de adorno")
    return {"visuales": visuales, "animaciones": animaciones, "marcas": marcas}


def textos_en_pantalla(visuales: list[dict]) -> list[str]:
    """Todo lo que se LEE en el reel. La guarda de precios lo revisa igual que la voz."""
    salida: list[str] = []
    for ve in visuales:
        for clave in ("texto", "sub", "pie", "valor", "desde", "etiqueta", "contacto", "estado"):
            if isinstance(ve.get(clave), str):
                salida.append(ve[clave])
        for it in ve.get("items", []) or []:
            salida += [str(it.get("et", "")), str(it.get("valor", ""))] if isinstance(it, dict) else [str(it)]
        for m in ve.get("mensajes", []) or []:
            salida += [str(m.get("texto", "")), str(m.get("hora", ""))]
        for lado in ("a", "b"):
            if isinstance(ve.get(lado), dict):
                salida += [str(ve[lado].get("titulo", "")), str(ve[lado].get("pie", ""))]
    return [t for t in salida if t]


def vocabulario_del_motor() -> dict[str, list[str]]:
    """Lee el vocabulario de `tipos.ts`. Sirve para que la prueba detecte si se desincronizan."""
    src = TIPOS_TS.read_text(encoding="utf-8")
    def lista(nombre: str) -> list[str]:
        bloque = re.search(rf"export const {nombre} = \[(.*?)\] as const;", src, re.S)
        return re.findall(r'"([^"]+)"', bloque.group(1)) if bloque else []
    anims = re.findall(r'^\s*\|\s*"([a-z]+)"', src[src.index("export type Anim ="):src.index("/** Un bloque del guion")], re.M)
    vistas = re.findall(r'\{ k: "([a-z]+)"', src)
    piezas = re.findall(r'"([a-zA-Z]+)"', src[src.index("export type PiezaId ="):src.index("export type MensajeChat")])
    return {"vistas": sorted(set(vistas)), "anims": sorted(set(anims)),
            "piezas": sorted(set(piezas)), "visuales": lista("VISUALES")}
