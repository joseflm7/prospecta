"""OpenStreetMap: gratis y sin cuenta. Nominatim ubica la ciudad y Overpass trae los negocios con nombre.

OSM no tiene fotos, reseñas ni calificaciones; y que no tenga registrado un sitio web no prueba que el negocio
no lo tenga, por eso los mensajes dicen "no encontré", nunca "no tiene".
"""
from __future__ import annotations

import re

import httpx

from .. import config
from . import ErrorFuente, cliente

ETIQUETAS: dict[str, list[str]] = {
    "restaurantes": ['amenity~"^(restaurant|fast_food|food_court)$"'],
    "taquerías": ['amenity~"^(restaurant|fast_food)$"][cuisine~"taco|mexican"'],
    "cafeterías": ['amenity="cafe"'],
    "bares": ['amenity~"^(bar|pub|biergarten)$"'],
    "dentistas": ['amenity="dentist"', 'healthcare="dentist"'],
    "consultorios médicos": ['amenity~"^(doctors|clinic)$"', 'healthcare~"^(doctor|clinic|physiotherapist)$"'],
    "farmacias": ['amenity="pharmacy"'],
    "estéticas y barberías": ['shop~"^(hairdresser|beauty|cosmetics)$"'],
    "talleres mecánicos": ['shop~"^(car_repair|tyres|car_parts|motorcycle)$"'],
    "ferreterías": ['shop~"^(hardware|doityourself|paint)$"'],
    "tiendas de ropa": ['shop~"^(clothes|shoes|boutique|fashion_accessories)$"'],
    "abarrotes": ['shop~"^(convenience|supermarket|general|greengrocer)$"'],
    "panaderías y pastelerías": ['shop~"^(bakery|pastry|confectionery)$"'],
    "gimnasios": ['leisure="fitness_centre"', 'leisure="sports_centre"'],
    "hoteles": ['tourism~"^(hotel|motel|guest_house|hostel)$"'],
    "veterinarias": ['amenity="veterinary"', 'shop="pet"'],
    "escuelas particulares": ['amenity~"^(school|kindergarten|language_school|driving_school|music_school)$"'],
    "despachos de abogados y contadores": ['office~"^(lawyer|accountant|notary|tax_advisor)$"'],
    "todos los negocios": ["shop", "office", "craft",
                           'amenity~"^(restaurant|fast_food|cafe|bar|pub|dentist|doctors|clinic|pharmacy|veterinary)$"',
                           'tourism~"^(hotel|motel|guest_house)$"', 'leisure="fitness_centre"', "healthcare"],
}

_TIPOS_NEGOCIO = "^(shop|amenity|office|craft|healthcare|tourism|leisure)$"


def _filtros(giro: str) -> list[str]:
    g = giro.strip().lower()
    if g in ETIQUETAS:
        return ETIQUETAS[g]
    # Giro libre: se busca en el nombre del negocio
    texto = re.sub(r'[.^$*+?()\[\]{}|\\"]', "", g)[:60].strip()
    # Una sola palabra en plural ("talleres") también debe encontrar el singular ("taller")
    raiz = texto[:-2] if " " not in texto and texto.endswith("es") and len(texto) > 6 else (
        texto[:-1] if " " not in texto and texto.endswith("s") and len(texto) > 4 else texto)
    return [f'name~"{raiz}",i][~"{_TIPOS_NEGOCIO}"~"."']


def ubica_ciudad(ciudad: str, http: httpx.Client) -> tuple[str, str]:
    """Devuelve (selector de área para Overpass, nombre encontrado)."""
    r = http.get(config.NOMINATIM_URL, params={"q": ciudad, "countrycodes": "mx", "format": "jsonv2", "limit": 5,
                                               "accept-language": "es"})
    if r.status_code != 200:
        raise ErrorFuente(f"No se pudo ubicar la ciudad (OpenStreetMap respondió {r.status_code}). Intenta en un rato.")
    lugares = r.json()
    if not lugares:
        raise ErrorFuente(f"No encontré \"{ciudad}\" en México. Prueba con el nombre completo y el estado, "
                          "por ejemplo \"San Juan Bautista Tuxtepec, Oaxaca\".")
    for l in lugares:
        if l.get("osm_type") == "relation":
            return f"area(id:{3600000000 + int(l['osm_id'])})->.a;", l.get("display_name", ciudad)
    l = lugares[0]
    return f"around:6000,{float(l['lat'])},{float(l['lon'])}", l.get("display_name", ciudad)


def _consulta(selector: str, filtros: list[str]) -> str:
    if selector.startswith("area"):
        partes = "".join(f"nwr(area.a)[{f}][name];" for f in filtros)
        return f"[out:json][timeout:90];{selector}({partes});out tags center 600;"
    partes = "".join(f"nwr({selector})[{f}][name];" for f in filtros)   # sin límite oficial: radio de 6 km
    return f"[out:json][timeout:90];({partes});out tags center 600;"


def _primero(tags: dict, *claves: str) -> str:
    for k in claves:
        if tags.get(k):
            return str(tags[k]).strip()
    return ""


def _convierte(e: dict, giro: str) -> dict:
    t = e.get("tags", {})
    calle = " ".join(x for x in (t.get("addr:street", ""), t.get("addr:housenumber", "")) if x)
    direccion = ", ".join(x for x in (calle, t.get("addr:suburb", ""), t.get("addr:city", "")) if x)
    lat = e.get("lat") or (e.get("center") or {}).get("lat")
    lon = e.get("lon") or (e.get("center") or {}).get("lon")
    return {
        "fuente": "osm",
        "fuente_id": f"{e['type']}/{e['id']}",
        "nombre": t.get("name", "").strip(),
        "giro": giro if giro != "todos los negocios" else _primero(t, "shop", "amenity", "office", "craft",
                                                                   "healthcare", "tourism", "leisure"),
        "direccion": direccion,
        "telefono_original": _primero(t, "phone", "contact:phone", "mobile", "contact:mobile", "contact:whatsapp"),
        "correo": _primero(t, "email", "contact:email").lower(),
        "sitio_web": _primero(t, "website", "contact:website", "url", "contact:facebook", "contact:instagram"),
        "maps_url": (f"https://www.google.com/maps/search/?api=1&query={lat},{lon}" if lat and lon else ""),
        "calificacion": None,
        "num_resenas": None,
        "num_fotos": None,
        "tiene_horario": None,
        "cerrado": bool(t.get("disused:shop") or t.get("disused:amenity")),
    }


def busca(giro: str, ciudad: str, transporte: httpx.BaseTransport | None = None) -> tuple[list[dict], int]:
    with cliente(transporte, timeout=120) as http:
        selector, _ = ubica_ciudad(ciudad, http)
        r = http.post(config.OVERPASS_URL, data={"data": _consulta(selector, _filtros(giro))})
        if r.status_code == 429:
            raise ErrorFuente("OpenStreetMap está saturado en este momento. Espera un minuto e intenta otra vez.")
        if r.status_code != 200:
            raise ErrorFuente(f"OpenStreetMap respondió con un error ({r.status_code}). Intenta en un rato.")
        elementos = r.json().get("elements", [])
    vistos: dict[str, dict] = {}
    for e in elementos:
        n = _convierte(e, giro)
        if n["nombre"] and n["fuente_id"] not in vistos:
            vistos[n["fuente_id"]] = n
    return list(vistos.values()), 2
