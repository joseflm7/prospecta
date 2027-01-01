"""Plantillas y armado de mensajes personalizados para cada negocio."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import string

from . import config
from .analisis import une
from .db import Con, nuevo_id

VARIABLES = {
    "saludo": "Buenos días / Buenas tardes, según la hora",
    "nombre": "Nombre del negocio",
    "observaciones": "Lo que le falta a su perfil, en una frase",
    "giro": "Giro del negocio",
    "ciudad": "Ciudad que buscaste",
    "donde": "\"Google Maps\" o \"internet\", según la fuente",
    "mi_nombre": "Tu nombre (Ajustes)",
    "de_mi_negocio": "\", de Tu Negocio\" si lo escribiste en Ajustes",
    "mi_sitio": "Tu página o portafolio (Ajustes)",
    "mi_telefono": "Tu teléfono (Ajustes)",
    "mi_video": "Enlace a tu video (Ajustes)",
    "frase_video": "\"Le comparto un video de 1 minuto: …\" si guardaste el enlace de tu video",
}

V1_DIRECTO = ("{saludo}. Soy {mi_nombre}{de_mi_negocio}. Estuve revisando negocios de {ciudad} en {donde} y noté que "
              "{observaciones}.\n\nAyudo a negocios locales con su página web y su perfil de Google (fotos, horarios, datos "
              "y reseñas) para que más clientes los encuentren.\n\n¿Le puedo mandar una propuesta sin compromiso? Si no le "
              "interesa, dígamelo y no le vuelvo a escribir.")
V1_BREVE = ("{saludo}, ¿es {nombre}? Le escribe {mi_nombre}. Vi su negocio en {donde} y noté que {observaciones}. "
            "Me dedico a mejorar perfiles de Google y hacer páginas web para negocios de {ciudad}. ¿Le interesaría que le "
            "comparta una idea de cómo quedaría el suyo? Si no, no hay problema y no le molesto más.")
V1_CORREO = ("{saludo}:\n\nMi nombre es {mi_nombre}{de_mi_negocio}. Estuve revisando negocios de {ciudad} en {donde} y "
             "noté que {observaciones}.\n\nAyudo a negocios locales a tener una página web sencilla y un perfil de Google "
             "completo (fotos, horarios, datos y reseñas de sus clientes) para que más personas los encuentren y los "
             "contacten.\n\nSi le interesa, le preparo sin compromiso una propuesta para {nombre}.\n\nSaludos,\n{mi_nombre}\n"
             "{mi_telefono}\n{mi_sitio}\n\n—\nSi prefiere no recibir más correos míos, responda \"BAJA\" y no le vuelvo a "
             "escribir.")

DIRECTO = ("{saludo}. Soy {mi_nombre}{de_mi_negocio}. Estuve revisando negocios de {ciudad} en {donde} y noté que "
           "{observaciones}.\n\nAyudo a negocios locales con su página web y su perfil de Google (fotos, horarios, datos "
           "y reseñas) para que más clientes los encuentren.\n\n¿Le mando un video de 1 minuto donde le explico cómo "
           "quedaría su perfil? Si no le interesa, dígamelo y no le vuelvo a escribir.")
BREVE = ("{saludo}, ¿es {nombre}? Le escribe {mi_nombre}. Vi su negocio en {donde} y noté que {observaciones}. "
         "Me dedico a mejorar perfiles de Google y hacer páginas web para negocios de {ciudad}. ¿Le mando un video corto "
         "donde le explico cómo quedaría el suyo? Si no, no hay problema y no le molesto más.")
CORREO = V1_CORREO.replace("contacten.\n\nSi le interesa", "contacten.\n\n{frase_video}\n\nSi le interesa")
RESPUESTA = ("¡Gracias por contestar! Le comparto el video de 1 minuto donde le explico cómo funciona. {mi_video}\n\n"
             "Si le interesa, con gusto reviso el perfil de {nombre} sin costo y le digo exactamente qué le mejoraría. "
             "¿Le parece bien?")

ULTIMO_NOMBRE = "Último mensaje"
ULTIMO = ("{saludo}. Le escribo por última vez para no quitarle más tiempo. Si más adelante quiere que más clientes "
          "encuentren a {nombre} en Google, con gusto le ayudo; solo respóndame este mensaje. ¡Que le vaya muy bien!")

INICIALES = [
    ("whatsapp", "Directo", "", DIRECTO),
    ("whatsapp", "Breve", "", BREVE),
    ("seguimiento", "Seguimiento", "",
     "{saludo}, le escribo de nuevo por si no vio mi mensaje. Con gusto le muestro sin costo cómo podría verse su "
     "perfil de Google y su página web. Si no le interesa, no se preocupe: ya no le vuelvo a escribir."),
    ("seguimiento", ULTIMO_NOMBRE, "", ULTIMO),
    ("respuesta", "Video y propuesta", "", RESPUESTA),
    ("correo", "Correo de presentación", "Una idea para {nombre}", CORREO),
]
VERSION_PLANTILLAS = 3


def siembra_plantillas(c: Con) -> None:
    """Crea las plantillas iniciales y, en bases de versiones anteriores, agrega las nuevas.

    Solo se actualizan las plantillas que siguen exactamente como venían de fábrica: lo que tú editaste no se toca.
    """
    version = int(c.valor("SELECT valor FROM ajustes WHERE clave = 'plantillas_version'") or 0)
    nueva = not c.valor("SELECT COUNT(*) FROM plantillas")
    if nueva:
        for i, (canal, nombre, asunto, cuerpo) in enumerate(INICIALES):
            c.ejecuta("INSERT INTO plantillas (id, canal, nombre, asunto, cuerpo, activa, orden) VALUES (?, ?, ?, ?, ?, 1, ?)",
                      (nuevo_id(), canal, nombre, asunto, cuerpo, i))
    elif version < 2:
        for viejo, nuevo in ((V1_DIRECTO, DIRECTO), (V1_BREVE, BREVE), (V1_CORREO, CORREO)):
            c.ejecuta("UPDATE plantillas SET cuerpo = ? WHERE cuerpo = ?", (nuevo, viejo))
        if not c.valor("SELECT COUNT(*) FROM plantillas WHERE canal = 'respuesta'"):
            c.ejecuta("INSERT INTO plantillas (id, canal, nombre, asunto, cuerpo, activa, orden) VALUES (?, 'respuesta', "
                      "'Video y propuesta', '', ?, 1, 3)", (nuevo_id(), RESPUESTA))
    if not nueva and version < 3 and not c.valor("SELECT COUNT(*) FROM plantillas WHERE canal = 'seguimiento' AND nombre = ?",
                                                (ULTIMO_NOMBRE,)):
        c.ejecuta("INSERT INTO plantillas (id, canal, nombre, asunto, cuerpo, activa, orden) VALUES (?, 'seguimiento', ?, '', "
                  "?, 1, 2)", (nuevo_id(), ULTIMO_NOMBRE, ULTIMO))
    if version < VERSION_PLANTILLAS:
        c.ejecuta("INSERT INTO ajustes (clave, valor) VALUES ('plantillas_version', ?) ON CONFLICT (clave) DO UPDATE "
                  "SET valor = excluded.valor", (str(VERSION_PLANTILLAS),))


def saludo(momento: dt.datetime | None = None) -> str:
    h = (momento or dt.datetime.now(config.ZONA)).hour
    return "Buenos días" if 5 <= h < 12 else ("Buenas tardes" if h < 19 else "Buenas noches")


class _Seguro(dict):
    def __missing__(self, clave):          # variables desconocidas o mal escritas quedan como estaban
        return "{" + clave + "}"


def variables(p: dict, aj: dict, momento: dt.datetime | None = None) -> dict:
    faltan = json.loads(p.get("faltantes") or "[]")
    textos = [f["texto"] for f in faltan[:3]]
    return {
        "saludo": saludo(momento),
        "nombre": p.get("nombre", ""),
        "observaciones": une(textos) or "su perfil de Google podría atraer más clientes",
        "giro": p.get("giro", ""),
        "ciudad": p.get("ciudad", "") or aj.get("ciudad", ""),
        "donde": "Google Maps" if p.get("fuente") == "google" else "internet",
        "mi_nombre": aj.get("mi_nombre", "").strip(),
        "de_mi_negocio": f", de {aj['mi_negocio'].strip()}" if aj.get("mi_negocio", "").strip() else "",
        "mi_sitio": aj.get("mi_sitio", "").strip(),
        "mi_telefono": aj.get("mi_telefono", "").strip(),
        "mi_video": aj.get("mi_video", "").strip(),
        "frase_video": (f"Le comparto un video de 1 minuto donde le explico cómo funciona: {aj['mi_video'].strip()}"
                        if aj.get("mi_video", "").strip() else ""),
    }


def rellena(texto: str, valores: dict) -> str:
    try:
        r = string.Formatter().vformat(texto, (), _Seguro(valores))
    except (ValueError, IndexError):        # llaves sueltas en la plantilla: se deja el texto tal cual
        r = texto
    r = re.sub(r"[ \t]+\n", "\n", r)
    r = re.sub(r"\n{3,}", "\n\n", r)
    return re.sub(r"[ \t]{2,}", " ", r).strip()


def elige(plantillas: list[dict], prospecto_id: str) -> dict | None:
    """Reparte las plantillas activas entre los negocios (siempre la misma para el mismo negocio)."""
    activas = [p for p in plantillas if p["activa"]]
    if not activas:
        return None
    i = int(hashlib.sha1(prospecto_id.encode()).hexdigest(), 16) % len(activas)
    return activas[i]


def es_ultimo(pl: dict) -> bool:
    return pl["nombre"].strip().lower().startswith("último") or pl["nombre"].strip().lower().startswith("ultimo")


def arma(c: Con, p: dict, aj: dict, canal: str, momento: dt.datetime | None = None) -> dict:
    plantillas = c.todos("SELECT * FROM plantillas WHERE canal = ? ORDER BY orden, nombre", (canal,))
    if canal == "seguimiento":
        # El último seguimiento usa la plantilla "Último mensaje"; los anteriores, las demás
        from .prospectos import max_intentos
        ultimo = (p.get("intentos") or 0) >= max_intentos(aj) - 1
        ultimas = [x for x in plantillas if es_ultimo(x) and x["activa"]]
        otras = [x for x in plantillas if not es_ultimo(x) and x["activa"]]
        if ultimo and ultimas:
            plantillas = ultimas
        elif otras:
            plantillas = otras
    pl = elige(plantillas, p["id"])
    if not pl:
        return {"plantilla": None, "asunto": "", "texto": ""}
    v = variables(p, aj, momento)
    return {"plantilla": pl["nombre"], "asunto": rellena(pl["asunto"], v), "texto": rellena(pl["cuerpo"], v)}
