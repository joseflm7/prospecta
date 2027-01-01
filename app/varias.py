"""Buscar varios giros en varias ciudades de una vez, en segundo plano y con progreso."""
from __future__ import annotations

import logging

from . import prospectos as P
from .db import BaseDatos, ajustes
from .fuentes import ErrorFuente, google, osm

log = logging.getLogger("prospecta")
MAXIMO = 40                     # combinaciones giro × ciudad por tanda
PAUSA_OSM = 3.0                 # segundos entre consultas a OpenStreetMap (servicio gratuito: no saturarlo)

# Listas rápidas para la pantalla de búsqueda
REGIONES = {
    "Cerca de Tuxtepec": ["Tuxtepec, Oaxaca", "Loma Bonita, Oaxaca", "Tierra Blanca, Veracruz", "Cosamaloapan, Veracruz",
                          "Tres Valles, Veracruz", "Playa Vicente, Veracruz", "Carlos A. Carrillo, Veracruz"],
    "Ciudades de Veracruz": ["Veracruz, Veracruz", "Boca del Río, Veracruz", "Xalapa, Veracruz", "Córdoba, Veracruz",
                             "Orizaba, Veracruz", "Poza Rica, Veracruz", "Coatzacoalcos, Veracruz",
                             "Minatitlán, Veracruz"],
    "Oaxaca, Puebla y Tabasco": ["Oaxaca de Juárez, Oaxaca", "Juchitán, Oaxaca", "Salina Cruz, Oaxaca",
                                 "Tehuacán, Puebla", "Puebla, Puebla", "Villahermosa, Tabasco"],
}


def lista(texto: str | list[str]) -> list[str]:
    """'gimnasios, dentistas' → ['gimnasios', 'dentistas'] sin repetidos. Una ciudad puede llevar su estado
    separado por coma si se escribe una por renglón."""
    if isinstance(texto, list):
        partes = texto
    elif "\n" in texto:
        partes = texto.split("\n")
    else:
        partes = texto.split(";") if ";" in texto else texto.split(",")
    vistos, out = set(), []
    for p in partes:
        p = " ".join(p.split())
        if len(p) >= 2 and p.lower() not in vistos:
            vistos.add(p.lower())
            out.append(p)
    return out


def combinaciones(giros: list[str], ciudades: list[str]) -> list[tuple[str, str]]:
    return [(g, c) for c in ciudades for g in giros]


def corre(trabajo, base: BaseDatos, combos: list[tuple[str, str]], fuente: str, paginas: int) -> None:
    """Se ejecuta en segundo plano; va dejando el resultado en trabajo.estado."""
    with base.tx(escritura=False) as c:
        aj = ajustes(c)
    res = {"encontrados": 0, "nuevos": 0, "repetidos": 0, "sin_telefono": 0, "solicitudes": 0, "fallidas": [],
           "por_busqueda": []}
    trabajo.estado["resultado"] = res
    for i, (giro, ciudad) in enumerate(combos):
        if trabajo.debe_parar():
            trabajo.estado["mensaje"] = "Detenido. Lo que ya se encontró quedó guardado."
            return
        trabajo.estado["mensaje"] = f"Buscando {giro} en {ciudad} ({i + 1} de {len(combos)})…"
        try:
            if fuente == "google":
                negocios, usadas = google.busca(giro, ciudad, aj["google_clave"], aj["google_tipo"], paginas)
            else:
                if i and trabajo.espera(PAUSA_OSM):
                    trabajo.estado["mensaje"] = "Detenido. Lo que ya se encontró quedó guardado."
                    return
                negocios, usadas = osm.busca(giro, ciudad)
        except ErrorFuente as e:
            res["fallidas"].append({"giro": giro, "ciudad": ciudad, "error": str(e)})
            trabajo.estado["errores"] += 1
            if fuente == "google" and ("clave" in str(e).lower() or "consultas" in str(e).lower()):
                trabajo.estado["mensaje"] = f"Se detuvo: {e}"
                return
            trabajo.estado["hechos"] += 1
            continue
        except Exception as e:  # noqa: BLE001 (sin internet, tiempo agotado…)
            log.exception("Búsqueda fallida")
            res["fallidas"].append({"giro": giro, "ciudad": ciudad, "error": f"No se pudo completar ({type(e).__name__})"})
            trabajo.estado["errores"] += 1
            trabajo.estado["hechos"] += 1
            continue
        with base.tx() as c:
            r = P.guarda_busqueda(c, giro, ciudad, fuente, negocios, usadas)
        for k in ("encontrados", "nuevos", "repetidos", "sin_telefono", "solicitudes"):
            res[k] += r[k]
        res["por_busqueda"].append({"giro": giro, "ciudad": ciudad, "id": r["id"], "nuevos": r["nuevos"],
                                    "encontrados": r["encontrados"]})
        trabajo.estado["hechos"] += 1
    trabajo.estado["mensaje"] = (f"Listo: {res['nuevos']} negocios nuevos en {len(res['por_busqueda'])} búsquedas."
                                 + (f" {len(res['fallidas'])} no se pudieron hacer." if res["fallidas"] else ""))
