#!/usr/bin/env python3
"""Cambia un token corto de Meta (EAA.../EAG..., Facebook Login) por uno que no vence.

El renovador que ya existía (`ig_publisher.renovar_token_ig_si_toca`) solo sirve para tokens
`IGA...` de Instagram Login. El token de esta cuenta es `EAGh...` (Facebook Login), así que
nunca le aplicó: por eso venció sin que nadie lo renovara.

La cadena correcta tiene TRES pasos, no uno:

  1. token de usuario CORTO   (1-2 h)   ← lo generas tú en la consola de Meta
  2. token de usuario LARGO   (60 días) ← `grant_type=fb_exchange_token`
  3. token de PÁGINA          (no vence) ← derivado del largo, vía `/me/accounts`

El paso 3 es el premio: un token de página derivado de un token de usuario de larga vida
NO tiene fecha de vencimiento. Se publica con ese, no con el de usuario.

    python3 scripts/renovar_token_ig.py --token "EAA...el-corto-recien-generado"
    python3 scripts/renovar_token_ig.py --token "EAA..." --dry-run   # no guarda nada

App ID y App Secret se leen de `.env` (`IG_APP_ID`, `IG_APP_SECRET`). El token nunca se
imprime: solo su prefijo, su largo y su vencimiento.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import database
import ig_publisher
import notificar

GRAPH = "https://graph.facebook.com/v21.0"


def _pista(token: str) -> str:
    """Lo único que se puede mostrar de un token: prefijo y largo."""
    t = (token or "").strip()
    return f"{t[:4]}…({len(t)} car.)" if t else "(vacío)"


def _vencimiento(token: str, app_id: str, app_secret: str) -> dict:
    """`debug_token` oficial: `expires_at == 0` significa que NO vence."""
    datos = ig_publisher._graph_get(
        f"{GRAPH}/debug_token", {"input_token": token}, f"{app_id}|{app_secret}",
    ).get("data", {})
    exp = int(datos.get("expires_at") or 0)
    return {
        "tipo": str(datos.get("type") or ""),
        "vence_en": "nunca" if exp == 0 else datetime.fromtimestamp(exp, timezone.utc).isoformat(),
        "dias": None if exp == 0 else round((exp - datetime.now(timezone.utc).timestamp()) / 86400, 1),
        "permisos": sorted(datos.get("scopes") or []),
        "valido": bool(datos.get("is_valid")),
        # De QUIÉN cuelga el token. Un token de página derivado de una persona hereda su
        # sesión de Facebook y muere con ella (error 190 subcode 460), aunque `expires_at`
        # sea 0 y Meta diga "no vence". Por eso esto se guarda y se vigila.
        "user_id": str(datos.get("user_id") or ""),
        "profile_id": str(datos.get("profile_id") or ""),
        "subcode": int((datos.get("error") or {}).get("subcode") or 0),
    }


def intercambiar_por_largo(token_corto: str, app_id: str, app_secret: str) -> str:
    """Paso 2: corto (1-2 h) → largo (60 días)."""
    datos = ig_publisher._graph_get(
        f"{GRAPH}/oauth/access_token",
        {"grant_type": "fb_exchange_token", "client_id": app_id,
         "client_secret": app_secret, "fb_exchange_token": token_corto},
        token_corto,
    )
    largo = str(datos.get("access_token") or "").strip()
    if not largo:
        raise ig_publisher.ErrorIG("Meta no devolvió `access_token` en el intercambio.")
    return largo


def token_de_pagina(token_largo: str, ig_user_id: str) -> tuple[str, dict]:
    """Paso 3: el token de la página dueña de ESA cuenta de Instagram. No vence.

    Se elige por `instagram_business_account.id`, no por nombre: si hay varias páginas,
    escoger por nombre es como adivinar.
    """
    datos = ig_publisher._graph_get(
        f"{GRAPH}/me/accounts",
        {"fields": "id,name,access_token,instagram_business_account{id,username}"},
        token_largo,
    )
    paginas = datos.get("data") or []
    if not paginas:
        raise ig_publisher.ErrorIG(
            "El token no administra ninguna página de Facebook. Falta el permiso "
            "`pages_show_list` o la cuenta de Instagram no está conectada a una página.")
    for pag in paginas:
        cuenta = pag.get("instagram_business_account") or {}
        if ig_user_id and str(cuenta.get("id") or "") == str(ig_user_id):
            return str(pag.get("access_token") or ""), {
                "pagina": pag.get("name"), "ig_username": cuenta.get("username")}
    disponibles = [
        f"{p.get('name')} → IG {((p.get('instagram_business_account') or {}).get('id')) or 'sin conectar'}"
        for p in paginas
    ]
    raise ig_publisher.ErrorIG(
        f"Ninguna página administra la cuenta IG_USER_ID={ig_user_id}. Páginas vistas: "
        + " | ".join(disponibles))


# Un token de USUARIO DEL SISTEMA (Meta Business) no tiene una persona detrás, así que no hay
# sesión que invalidar: sobrevive a cambios de contraseña, a entrar desde otro equipo y a las
# rotaciones de seguridad de Meta. Es el único camino que NO se cae.
#
# Esto se añadió el 2026-11-29 después de que el token muriera por sexta vez con subcode 460
# habiendo hecho todo bien: la cadena de 3 pasos daba un token con `expires_at: 0`, el código
# anotaba "no vence" y se callaba — pero colgaba de la sesión personal de Raymond.
TIPOS_SOLIDOS = ("SYSTEM_USER",)


def es_token_solido(estado: dict) -> bool:
    """¿El token aguanta sin una sesión humana detrás?"""
    return str(estado.get("tipo") or "").upper() in TIPOS_SOLIDOS


def renovar(token_corto: str, *, dry_run: bool = False) -> dict:
    cfg = ig_publisher.cargar_config_ig()
    app_id = (cfg.get("IG_APP_ID") or "").strip()
    app_secret = (cfg.get("IG_APP_SECRET") or "").strip()
    ig_user_id = (cfg.get("IG_USER_ID") or "").strip()
    if not app_id or not app_secret:
        return {"ok": False, "paso": 0,
                "error": "Faltan IG_APP_ID e IG_APP_SECRET en `.env` (los da la consola de Meta, "
                         "en Configuración de la app → Básica)."}
    if not token_corto:
        return {"ok": False, "paso": 0, "error": "Falta --token con el token corto recién generado."}
    if token_corto.startswith("IGA"):
        return {"ok": False, "paso": 0,
                "error": "Ese es un token de Instagram Login (IGA...). Esa ruta la renueva "
                         "`ig_publisher.renovar_token_ig_si_toca`, no este script."}

    pasos = []
    try:
        estado_corto = _vencimiento(token_corto, app_id, app_secret)
        if not estado_corto["valido"]:
            return {"ok": False, "paso": 1,
                    "error": "El token corto ya está vencido o es inválido. Genera uno nuevo en la "
                             "consola de Meta y córrelo de una: duran 1-2 horas.",
                    "detalle": estado_corto}
        tipo_entrada = str(estado_corto.get("tipo") or "").upper()
        pasos.append({"paso": 1, "que": f"token recibido (tipo {tipo_entrada or 'desconocido'})",
                      "token": _pista(token_corto), "vence_en": estado_corto["vence_en"],
                      "permisos": estado_corto["permisos"]})

        if es_token_solido(estado_corto):
            # Un usuario del sistema NO se intercambia: no tiene sesión corta que alargar.
            # Se le deriva el token de página directamente, y ese sí es permanente de verdad.
            origen = "sistema"
            pasos.append({"paso": 2, "que": "usuario del sistema: no hace falta intercambiar",
                          "nota": "no cuelga de la sesión de ninguna persona"})
            try:
                pagina, info = token_de_pagina(token_corto, ig_user_id)
            except ig_publisher.ErrorIG as exc:
                # Algunos usuarios del sistema no ven `/me/accounts` pero sí publican directo.
                prueba_directa = ig_publisher.verificar_acceso_ig(
                    {**cfg, "IG_ACCESS_TOKEN": token_corto})
                if not prueba_directa.get("puede_publicar"):
                    raise ig_publisher.ErrorIG(
                        f"{exc} Y tampoco publica directo: {prueba_directa.get('detalle', '')[:160]}"
                    ) from None
                pagina, info = token_corto, {"pagina": "(se usa el token del usuario del sistema)"}
        else:
            origen = "usuario"
            largo = intercambiar_por_largo(token_corto, app_id, app_secret)
            estado_largo = _vencimiento(largo, app_id, app_secret)
            pasos.append({"paso": 2, "que": "token de usuario de larga vida",
                          "token": _pista(largo), "vence_en": estado_largo["vence_en"],
                          "dias": estado_largo["dias"]})
            pagina, info = token_de_pagina(largo, ig_user_id)

        estado_pagina = _vencimiento(pagina, app_id, app_secret)
        pasos.append({"paso": 3, "que": "token de página", "token": _pista(pagina),
                      "vence_en": estado_pagina["vence_en"], "origen": origen, **info})
        if origen == "usuario":
            pasos.append({
                "paso": 3, "que": "ADVERTENCIA",
                "nota": "Este token dice 'no vence', pero cuelga de tu sesión de Facebook "
                        f"(user_id {estado_pagina.get('user_id') or '?'}): se va a invalidar solo "
                        "(error 190 subcode 460) cuando esa sesión se rompa — otro equipo, otra "
                        "red, o una rotación de seguridad de Meta. Para que no vuelva a pasar, "
                        "genera el token desde un USUARIO DEL SISTEMA en Meta Business."})
    except ig_publisher.ErrorIG as exc:
        return {"ok": False, "paso": len(pasos) + 1, "error": str(exc), "pasos": pasos}

    # Igual que el resto del motor: no se guarda nada que Meta no haya confirmado que sirve.
    prueba = ig_publisher.verificar_acceso_ig({**cfg, "IG_ACCESS_TOKEN": pagina})
    if not prueba.get("puede_publicar"):
        return {"ok": False, "paso": 4, "pasos": pasos,
                "error": "Meta no confirma que el token nuevo pueda publicar; no se guardó nada.",
                "detalle": prueba}

    if dry_run:
        return {"ok": True, "dry_run": True, "pasos": pasos, "guardado": False,
                "verificado": True, "vence_en": estado_pagina["vence_en"]}

    database.update_settings({
        "ig_access_token": pagina,
        "ig_token_refreshed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ig_token_tipo": "usuario_del_sistema" if origen == "sistema" else "pagina",
        "ig_token_vence": estado_pagina["vence_en"],
        "ig_token_origen": origen,
        "ig_token_estado": "no_vence" if estado_pagina["vence_en"] == "nunca" else "vigente",
    })
    return {"ok": True, "pasos": pasos, "guardado": True, "verificado": True,
            "vence_en": estado_pagina["vence_en"], "origen": origen,
            "fragil": origen == "usuario"}


# ------------------------------------------------------------------ el vigilante

# Esto existe porque el token ya se murió en silencio varias veces y Raymond se enteraba
# tarde, cuando el motor llevaba horas sin publicar. El renovador viejo
# (`ig_publisher.renovar_token_ig_si_toca`) solo cubre tokens `IGA...`, así que para un token
# `EAG...` de Facebook Login no hacía NADA y además no avisaba: daba falsa tranquilidad.
#
# El vigilante corre en cada latido (cada 15 min) y hace tres cosas:
#   - si el token está muerto  -> suena el celular, no se descubre por casualidad
#   - si es de usuario y le quedan pocos días -> lo cambia SOLO por uno de página (no vence)
#   - si ya es de página sin vencimiento -> no hace nada y lo deja anotado
DIAS_ALERTA_VENCIMIENTO = 10


def estado_token(cfg: dict[str, str] | None = None) -> dict:
    """Qué token hay, si sirve y cuándo vence. Nunca expone el token."""
    cfg = ig_publisher.cargar_config_ig() if cfg is None else cfg
    token = (cfg.get("IG_ACCESS_TOKEN") or "").strip()
    app_id = (cfg.get("IG_APP_ID") or "").strip()
    app_secret = (cfg.get("IG_APP_SECRET") or "").strip()
    if not token:
        return {"hay_token": False, "valido": False, "motivo": "no hay IG_ACCESS_TOKEN"}
    if not app_id or not app_secret:
        # Sin credenciales de app no se puede preguntar el vencimiento: al menos se comprueba
        # si sirve. Mejor saber "sirve/no sirve" que no saber nada.
        prueba = ig_publisher.verificar_acceso_ig(cfg)
        return {"hay_token": True, "valido": bool(prueba.get("puede_publicar")),
                "vence_en": "desconocido", "dias": None,
                "motivo": "sin IG_APP_ID/IG_APP_SECRET no se puede leer el vencimiento"}
    try:
        est = _vencimiento(token, app_id, app_secret)
    except ig_publisher.ErrorIG as exc:
        return {"hay_token": True, "valido": False, "motivo": str(exc)}
    return {"hay_token": True, **est}


def vigilar_token(cfg: dict[str, str] | None = None, *, avisar: bool = True) -> dict:
    """Revisa el token en cada latido. Avisa si murió y lo mejora solo si le queda poco."""
    cfg = ig_publisher.cargar_config_ig() if cfg is None else cfg
    est = estado_token(cfg)
    sello = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if not est.get("valido"):
        # El subcode 460 no es un vencimiento: es que la sesión de Facebook detrás del token
        # se invalidó. Decir solo "no sirve, renuévalo" hizo que Raymond lo regenerara seis
        # veces por el mismo camino frágil. El aviso ahora dice la causa y la salida.
        if est.get("subcode") == 460:
            razon = ("Meta invalidó la sesión de Facebook detrás del token (subcode 460). No es "
                     "vencimiento y no hiciste nada mal: un token de página derivado de tu "
                     "usuario muere cuando esa sesión se rompe. La salida definitiva es un "
                     "token de USUARIO DEL SISTEMA en Meta Business, que no tiene sesión.")
        else:
            razon = f"Meta lo rechaza ({est.get('motivo', 'sin detalle')})."
        if avisar:
            notificar.notificar_fallo(
                f"El token de Instagram no sirve. {razon} El motor no puede publicar hasta cambiarlo.",
                titulo="El Socio — token de Instagram caído")
        database.update_settings({"ig_token_estado": "invalido", "ig_token_revisado_at": sello,
                                  "ig_token_motivo": razon[:300]})
        return {"ok": False, "accion": "alerta", "estado": est}

    dias = est.get("dias")
    if dias is None:  # expires_at == 0: Meta dice "no vence"...
        ajustes = database.get_settings()
        origen = (ajustes.get("ig_token_origen") or "").strip()
        # ...pero "no vence" NO es "no se invalida". Si cuelga de una persona, se va a caer:
        # eso ya pasó seis veces. Se anota como frágil y se avisa UNA vez, no cada latido.
        fragil = origen == "usuario" or (est.get("tipo", "").upper() == "PAGE"
                                         and not origen and est.get("user_id"))
        if fragil:
            if avisar and ajustes.get("ig_token_aviso_fragil") != "1":
                notificar.notificar_fallo(
                    "El token de Instagram sirve, pero cuelga de tu sesión de Facebook: va a "
                    "caerse solo otra vez. Cámbialo por uno de usuario del sistema (Meta Business).",
                    titulo="El Socio — el token de IG es frágil")
            database.update_settings({"ig_token_estado": "no_vence_fragil",
                                      "ig_token_vence": "nunca", "ig_token_revisado_at": sello,
                                      "ig_token_aviso_fragil": "1"})
            return {"ok": True, "accion": "aviso_fragil", "estado": est}
        database.update_settings({"ig_token_estado": "no_vence", "ig_token_vence": "nunca",
                                  "ig_token_revisado_at": sello, "ig_token_aviso_fragil": ""})
        return {"ok": True, "accion": "ninguna", "estado": est}

    if dias > DIAS_ALERTA_VENCIMIENTO:
        database.update_settings({"ig_token_estado": "vigente",
                                  "ig_token_vence": str(est.get("vence_en")),
                                  "ig_token_revisado_at": sello})
        return {"ok": True, "accion": "ninguna", "estado": est}

    # Le queda poco y TODAVÍA sirve: es la única ventana para mejorarlo sin intervención.
    # Un token de página derivado de este no vence, así que esto se hace una sola vez.
    try:
        pagina, info = token_de_pagina((cfg.get("IG_ACCESS_TOKEN") or "").strip(),
                                       (cfg.get("IG_USER_ID") or "").strip())
        prueba = ig_publisher.verificar_acceso_ig({**cfg, "IG_ACCESS_TOKEN": pagina})
        if not prueba.get("puede_publicar"):
            raise ig_publisher.ErrorIG("Meta no confirma el token de página derivado.")
    except ig_publisher.ErrorIG as exc:
        if avisar:
            notificar.notificar_fallo(
                f"Al token de Instagram le quedan {dias} días y no se pudo cambiar solo "
                f"por uno de página ({exc}). Hay que renovarlo a mano antes de que venza.",
                titulo="El Socio — token de Instagram por vencer")
        database.update_settings({"ig_token_estado": "por_vencer",
                                  "ig_token_vence": str(est.get("vence_en")),
                                  "ig_token_revisado_at": sello})
        return {"ok": False, "accion": "alerta_vencimiento", "estado": est, "error": str(exc)}

    database.update_settings({"ig_access_token": pagina, "ig_token_tipo": "pagina",
                              "ig_token_estado": "no_vence", "ig_token_vence": "nunca",
                              "ig_token_refreshed_at": sello, "ig_token_revisado_at": sello})
    return {"ok": True, "accion": "cambiado_a_token_de_pagina", "pagina": info.get("pagina")}


def _despegar_repetido(token: str) -> tuple[str, int]:
    """Un token pegado N veces seguidas se recorta a uno solo.

    `getpass` no muestra nada mientras se pega, así que no hay forma de notar que ya
    estaba pegado. El 04-dic-2026 pasó: tres copias seguidas y Meta respondió "Malformed
    access token", un error que no dice en absoluto lo que de verdad ocurrió.
    """
    tk = (token or "").strip()
    for veces in range(4, 1, -1):
        if len(tk) % veces == 0:
            trozo = len(tk) // veces
            if trozo >= 20 and tk == tk[:trozo] * veces:
                return tk[:trozo], veces
    return tk, 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Cambia el token corto de Meta por un token de página que no vence.")
    ap.add_argument("--token", default="", help="El token CORTO recién generado en la consola de Meta.")
    ap.add_argument("--dry-run", action="store_true", help="Verifica contra Meta pero no guarda.")
    ap.add_argument("--estado", action="store_true",
                    help="Solo dice qué token hay y cuándo vence. No cambia nada.")
    args = ap.parse_args(argv)
    database.init_db()
    if args.estado:
        print(json.dumps(estado_token(), ensure_ascii=False, indent=2))
        return 0
    token = args.token.strip()
    if not token:
        # Sin --token se pide oculto: pasarlo por la línea de comandos lo deja escrito en
        # el historial del shell, y un token de Instagram es una llave viva.
        import getpass  # noqa: PLC0415

        print("Pega el token CORTO recién generado en la consola de Meta.")
        print("(No se va a ver mientras lo pegas. Enter cuando termines.)\n")
        token = getpass.getpass("Token: ").strip()
        if not token:
            print("\nNo pegaste nada. No toqué nada.")
            return 1

    token, veces = _despegar_repetido(token)
    if veces > 1:
        print(f"(Venía pegado {veces} veces seguidas; uso una sola copia.)")

    res = renovar(token, dry_run=args.dry_run)
    salida = json.dumps(res, ensure_ascii=False, indent=2)
    # Meta devuelve el token dentro de sus mensajes de error. Nunca se imprime entero:
    # un secreto que aparece en pantalla hay que rotarlo, y eso cuesta otra vuelta.
    salida = re.sub(r"\b(?:EAA|EAG|IGA)[A-Za-z0-9_\-]{20,}", "<token oculto>", salida)
    print(salida)
    if res.get("ok"):
        print("\nListo. El motor ya usa el token nuevo (vive en `settings`, no en `.env`).",
              file=sys.stderr)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
