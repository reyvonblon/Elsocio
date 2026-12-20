"""Procedimientos de Lui (Fase 2 — memoria de procedimientos): parser y escritor del
formato .md descrito en el diseño aprobado. Parser simple con regex sobre los bloques
`<!-- lui:procedimiento -->` y `<!-- paso: ... -->` — sin PyYAML ni librerías nuevas.

Reglas duras que este módulo respeta siempre:
  - Los IDs de paso (`p1`, `p2`, ...) son inmutables para siempre. El `orden:` (entero)
    es lo único que determina el orden de lectura/ejecución, nunca el ID.
  - El contenido vigente de cada paso va arriba; el historial de revisiones va siempre
    después de la línea `## Historial de revisiones`.
  - Una revisión nunca sobreescribe el texto del paso in-place sin dejar rastro: primero
    se copia el texto anterior al historial, y solo después se reemplaza el vigente.
  - Escritura SIEMPRE atómica: `<ruta>.tmp` + `os.replace`. Nunca edición in-place.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

_RE_TITULO = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
_RE_HEADER = re.compile(r"<!--\s*lui:procedimiento\s*(.*?)-->", re.DOTALL)
_RE_OBJETIVO = re.compile(r"^\*\*Objetivo:\*\*\s*(.*)$", re.MULTILINE)
_RE_CUANDO = re.compile(r"^\*\*Cuándo se usa:\*\*\s*(.*)$", re.MULTILINE)
_RE_QUE_HACE_FALTA = re.compile(r"^\*\*Qué hace falta antes:\*\*\s*(.*)$", re.MULTILINE)
_RE_CREADO = re.compile(r"^creado:\s*(.+)$", re.MULTILINE)

_RE_PASO = re.compile(
    r"<!--\s*paso:\s*(?P<id>\S+)\s*\|\s*orden:\s*(?P<orden>-?\d+)\s*\|\s*"
    r"herramienta:\s*(?P<herramienta>\S+)\s*\|\s*critico:\s*(?P<critico>si|no)\s*\|\s*"
    r"version:\s*(?P<version>\d+)\s*-->\s*\n"
    r"###\s*(?P=id)\s*·\s*(?P<titulo>.+?)\s*\n"
    r"(?P<texto>.*?)(?=\n+-{3,}\s*(?:\n|$)|\Z)",
    re.DOTALL,
)

_MARCADOR_HISTORIAL = "## Historial de revisiones"


def _ahora_fecha() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


@dataclass(frozen=True)
class Paso:
    id: str
    orden: int
    titulo: str
    texto: str
    herramienta: str
    critico: bool
    version: int


@dataclass(frozen=True)
class Procedimiento:
    slug: str
    negocio: str
    titulo: str
    estado: str
    origen: str
    version: int
    objetivo: str
    cuando_se_usa: str
    que_hace_falta: str
    pasos: list
    ruta: object


def parsear(ruta) -> Procedimiento:
    """Lee el .md completo y lo parsea con regex. Funciona sin el bloque de historial
    (archivo recién creado, solo pasos vigentes) — el historial no forma parte de la
    estructura devuelta, vive en el archivo y se preserva vía `escribir()`."""
    ruta = Path(ruta)
    contenido = ruta.read_text(encoding="utf-8")

    m_titulo = _RE_TITULO.search(contenido)
    titulo = m_titulo.group(1) if m_titulo else ""

    metadatos: dict = {}
    m_header = _RE_HEADER.search(contenido)
    if m_header:
        for linea in m_header.group(1).splitlines():
            linea = linea.strip()
            if not linea or ":" not in linea:
                continue
            clave, _, valor = linea.partition(":")
            metadatos[clave.strip()] = valor.strip()

    m_obj = _RE_OBJETIVO.search(contenido)
    m_cuando = _RE_CUANDO.search(contenido)
    m_que = _RE_QUE_HACE_FALTA.search(contenido)

    pasos = []
    for m in _RE_PASO.finditer(contenido):
        pasos.append(Paso(
            id=m.group("id"),
            orden=int(m.group("orden")),
            titulo=m.group("titulo").strip(),
            texto=m.group("texto").strip(),
            herramienta=m.group("herramienta"),
            critico=(m.group("critico") == "si"),
            version=int(m.group("version")),
        ))
    pasos.sort(key=lambda p: p.orden)

    return Procedimiento(
        slug=metadatos.get("slug", ""),
        negocio=metadatos.get("negocio", ""),
        titulo=titulo,
        estado=metadatos.get("estado", "borrador"),
        origen=metadatos.get("origen", "raymond"),
        version=int(metadatos.get("version", "1") or 1),
        objetivo=(m_obj.group(1).strip() if m_obj else ""),
        cuando_se_usa=(m_cuando.group(1).strip() if m_cuando else ""),
        que_hace_falta=(m_que.group(1).strip() if m_que else ""),
        pasos=pasos,
        ruta=ruta,
    )


def pasos_siguiente_id(procedimiento_o_lista_pasos) -> str:
    """Siguiente ID libre más alto (p7 si el máximo actual es p6, sin importar huecos).
    Si no hay pasos, devuelve 'p1'."""
    pasos = (
        procedimiento_o_lista_pasos.pasos
        if isinstance(procedimiento_o_lista_pasos, Procedimiento)
        else procedimiento_o_lista_pasos
    )
    maximo = 0
    for p in pasos:
        m = re.match(r"^p(\d+)$", p.id)
        if m:
            maximo = max(maximo, int(m.group(1)))
    return f"p{maximo + 1}"


def _texto_historial_existente(ruta: Path) -> tuple:
    """Devuelve (creado_existente_o_None, texto_historial_existente) leyendo el archivo
    actual, si existe."""
    if not ruta.exists():
        return None, ""
    contenido_actual = ruta.read_text(encoding="utf-8")
    m_creado = _RE_CREADO.search(contenido_actual)
    creado = m_creado.group(1).strip() if m_creado else None
    idx = contenido_actual.find(_MARCADOR_HISTORIAL)
    if idx == -1:
        return creado, ""
    resto = contenido_actual[idx + len(_MARCADOR_HISTORIAL):]
    return creado, resto.strip("\n")


def escribir(procedimiento: Procedimiento, historial_extra: str = "") -> None:
    """Serializa `procedimiento` de vuelta al formato .md exacto, escritura atómica.
    `historial_extra` (un bloque de revisión ya formateado) se ANEXA al historial que ya
    existía en el archivo (se lee primero para no perderlo), salvo que sea la primera
    escritura, en cuyo caso no hay historial previo."""
    ruta = Path(procedimiento.ruta)

    creado_existente, historial_existente = _texto_historial_existente(ruta)
    creado = creado_existente or _ahora_fecha()
    actualizado = _ahora_fecha()

    bloques = [b.strip() for b in (historial_existente, historial_extra) if b and b.strip()]
    historial_total = "\n\n---\n".join(bloques)

    partes = [
        f"# {procedimiento.titulo}",
        (
            "<!-- lui:procedimiento\n"
            f"slug: {procedimiento.slug}\n"
            f"negocio: {procedimiento.negocio}\n"
            f"estado: {procedimiento.estado}\n"
            f"origen: {procedimiento.origen}\n"
            f"version: {procedimiento.version}\n"
            f"creado: {creado}\n"
            f"actualizado: {actualizado}\n"
            "-->"
        ),
        "",
        f"**Objetivo:** {procedimiento.objetivo}",
        f"**Cuándo se usa:** {procedimiento.cuando_se_usa}",
        f"**Qué hace falta antes:** {procedimiento.que_hace_falta}",
    ]

    for paso in sorted(procedimiento.pasos, key=lambda p: p.orden):
        critico_str = "si" if paso.critico else "no"
        partes.append("")
        partes.append("---")
        partes.append(
            f"<!-- paso: {paso.id} | orden: {paso.orden} | herramienta: {paso.herramienta} "
            f"| critico: {critico_str} | version: {paso.version} -->"
        )
        partes.append(f"### {paso.id} · {paso.titulo}")
        partes.append(paso.texto)

    if historial_total:
        partes.append("")
        partes.append("---")
        partes.append(_MARCADOR_HISTORIAL)
        partes.append(historial_total)

    contenido_final = "\n".join(partes) + "\n"

    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(ruta.suffix + ".tmp")
    tmp.write_text(contenido_final, encoding="utf-8")
    os.replace(tmp, ruta)


def _formato_bloque_revision(
    *, paso_id: str, de_version: int, a_version: int, ejecucion_id, por: str,
    fecha: str, que_paso: str, texto_anterior: str, por_que: str,
) -> str:
    cabecera = (
        f"<!-- revision: {paso_id} | de_version: {de_version} | a_version: {a_version} "
        f"| fecha: {fecha} | ejecucion: {ejecucion_id if ejecucion_id is not None else ''} "
        f"| por: {por} -->"
    )
    texto_anterior = (texto_anterior or "").strip()
    cita = "\n".join(f"> {linea}" for linea in texto_anterior.splitlines()) or "> (vacío)"
    cuerpo = (
        f"**Qué pasó:** {que_paso}\n"
        f"**Texto anterior del paso {paso_id}:**\n"
        f"{cita}\n"
        f"**Por qué se cambió:** {por_que}"
    )
    return f"{cabecera}\n{cuerpo}"


def agregar_revision(
    ruta, *, paso_id: str, de_version: int, a_version: int, ejecucion_id,
    por: str, que_paso: str, texto_anterior: str, por_que: str,
) -> None:
    """Lee el archivo, arma el bloque de historial con el formato exacto, y lo anexa vía
    `escribir()` (escritura atómica). No toca los pasos vigentes — solo el historial."""
    ruta = Path(ruta)
    procedimiento = parsear(ruta)
    bloque = _formato_bloque_revision(
        paso_id=paso_id, de_version=de_version, a_version=a_version,
        ejecucion_id=ejecucion_id, por=por, fecha=_ahora_fecha(),
        que_paso=que_paso, texto_anterior=texto_anterior, por_que=por_que,
    )
    escribir(procedimiento, historial_extra=bloque)


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        ruta = Path(tmpdir) / "procedimiento-prueba.md"

        # --- (1) crear con 3 pasos, parsear, confirmar campos exactos. ---
        pasos_iniciales = [
            Paso(id="p1", orden=10, titulo="Primer paso", texto="Texto del primer paso.", herramienta="ninguna", critico=True, version=1),
            Paso(id="p2", orden=20, titulo="Segundo paso", texto="Texto del segundo paso.\n- **Verificación:** algo\n- **Si falla:** otra cosa", herramienta="alguna_herramienta", critico=False, version=1),
            Paso(id="p3", orden=30, titulo="Tercer paso", texto="Texto del tercer paso.", herramienta="ninguna", critico=False, version=1),
        ]
        proc1 = Procedimiento(
            slug="prueba-procedimiento", negocio="el_socio", titulo="Procedimiento de prueba",
            estado="vigente", origen="raymond", version=1,
            objetivo="Probar el parser", cuando_se_usa="En los tests", que_hace_falta="Nada especial",
            pasos=pasos_iniciales, ruta=ruta,
        )
        escribir(proc1)
        proc1_leido = parsear(ruta)

        assert proc1_leido.slug == "prueba-procedimiento"
        assert proc1_leido.negocio == "el_socio"
        assert proc1_leido.titulo == "Procedimiento de prueba"
        assert proc1_leido.estado == "vigente"
        assert proc1_leido.origen == "raymond"
        assert proc1_leido.version == 1
        assert proc1_leido.objetivo == "Probar el parser"
        assert proc1_leido.cuando_se_usa == "En los tests"
        assert proc1_leido.que_hace_falta == "Nada especial"
        assert [p.id for p in proc1_leido.pasos] == ["p1", "p2", "p3"]
        assert proc1_leido.pasos[0].critico is True
        assert proc1_leido.pasos[1].herramienta == "alguna_herramienta"
        assert "Verificación" in proc1_leido.pasos[1].texto
        assert proc1_leido.pasos[2].texto == "Texto del tercer paso."
        print("(1) OK: crear/parsear 3 pasos, campos exactos")

        # --- (2) insertar paso "en medio" (entre p1 y p2 en orden) -> toma ID p4. ---
        siguiente_id = pasos_siguiente_id(proc1_leido)
        assert siguiente_id == "p4", siguiente_id
        nuevo_paso = Paso(
            id=siguiente_id, orden=15, titulo="Paso insertado en medio",
            texto="Texto del paso insertado.", herramienta="ninguna", critico=False, version=1,
        )
        proc2 = replace(proc1_leido, pasos=proc1_leido.pasos + [nuevo_paso])
        escribir(proc2)
        proc2_leido = parsear(ruta)
        ids_y_ordenes = [(p.id, p.orden) for p in proc2_leido.pasos]
        assert ids_y_ordenes == [("p1", 10), ("p4", 15), ("p2", 20), ("p3", 30)], ids_y_ordenes
        print("(2) OK: paso insertado en medio toma ID p4 (no renumera), orden intermedio")

        # --- (3) revisión sobre p2: historial cita texto anterior, p2 vigente cambia,
        #     p1 y p3 no se tocan (comparación byte a byte de su representación). ---
        p1_antes = [p for p in proc2_leido.pasos if p.id == "p1"][0]
        p3_antes = [p for p in proc2_leido.pasos if p.id == "p3"][0]
        p2_antes = [p for p in proc2_leido.pasos if p.id == "p2"][0]

        texto_nuevo_p2 = "Texto NUEVO del segundo paso, ya corregido."
        p2_nuevo = replace(p2_antes, texto=texto_nuevo_p2, version=p2_antes.version + 1)
        nuevos_pasos = [p2_nuevo if p.id == "p2" else p for p in proc2_leido.pasos]
        proc3 = replace(proc2_leido, version=proc2_leido.version + 1, pasos=nuevos_pasos)
        escribir(proc3)
        agregar_revision(
            ruta, paso_id="p2", de_version=p2_antes.version, a_version=p2_nuevo.version,
            ejecucion_id=99, por="lui", que_paso="se corrigió el texto",
            texto_anterior=p2_antes.texto, por_que="estaba desactualizado",
        )

        proc3_leido = parsear(ruta)
        contenido_final = ruta.read_text(encoding="utf-8")

        for linea in p2_antes.texto.splitlines():
            assert f"> {linea}" in contenido_final  # (a) texto anterior citado en historial
        assert "## Historial de revisiones" in contenido_final
        p2_final = [p for p in proc3_leido.pasos if p.id == "p2"][0]
        assert p2_final.texto == texto_nuevo_p2  # (b) vigente tiene el texto nuevo
        assert p2_final.version == p2_antes.version + 1

        p1_despues = [p for p in proc3_leido.pasos if p.id == "p1"][0]
        p3_despues = [p for p in proc3_leido.pasos if p.id == "p3"][0]
        assert p1_despues == p1_antes  # (c) p1 intacto, byte a byte (dataclass frozen == )
        assert p3_despues == p3_antes  # (c) p3 intacto
        print("(3) OK: revisión de p2 citada en historial; p1/p3 intactos")

        # --- (4) parsear archivo sin bloque de historial (recién creado), sin tronar. ---
        ruta_sin_historial = Path(tmpdir) / "sin-historial.md"
        proc_sin_historial = Procedimiento(
            slug="sin-historial", negocio="el_socio", titulo="Sin historial",
            estado="borrador", origen="lui_propuesta", version=1,
            objetivo="x", cuando_se_usa="y", que_hace_falta="z",
            pasos=[Paso(id="p1", orden=10, titulo="Único paso", texto="Texto único.", herramienta="ninguna", critico=False, version=1)],
            ruta=ruta_sin_historial,
        )
        escribir(proc_sin_historial)
        assert "Historial de revisiones" not in ruta_sin_historial.read_text(encoding="utf-8")
        parseado = parsear(ruta_sin_historial)
        assert parseado.slug == "sin-historial"
        assert len(parseado.pasos) == 1
        print("(4) OK: parsear archivo sin historial no truena")

        print("TODOS LOS TESTS DE procedimientos.py PASARON")
