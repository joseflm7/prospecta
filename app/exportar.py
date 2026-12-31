"""Exportar los prospectos a Excel."""
from __future__ import annotations

import io
import json

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .analisis import telefono_bonito
from .db import Con

ESTADOS_TEXTO = {"nuevo": "Nuevo", "contactado": "Contactado", "respondio": "Respondió", "interesado": "Interesado",
                 "cliente": "Cliente", "no_interesado": "No le interesó", "sin_respuesta": "No contestó", "sin_whatsapp": "Sin WhatsApp",
                 "no_contactar": "No contactar"}

COLUMNAS = [("Negocio", 34), ("Giro", 20), ("Estado", 14), ("Puntaje", 9), ("Le falta", 48), ("Teléfono", 15),
            ("Correo", 30), ("Sitio web", 34), ("Calificación", 12), ("Reseñas", 9), ("Fotos", 8), ("Dirección", 40),
            ("Ciudad", 16), ("Intentos", 9), ("Último contacto", 18), ("Notas", 40), ("Fuente", 10), ("Google Maps", 30)]


def excel(c: Con) -> bytes:
    libro = Workbook()
    h = libro.active
    h.title = "Prospectos"
    h.append([n for n, _ in COLUMNAS])
    for i, (_, ancho) in enumerate(COLUMNAS, start=1):
        h.column_dimensions[get_column_letter(i)].width = ancho
        celda = h.cell(row=1, column=i)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F3A5F")
        celda.alignment = Alignment(vertical="center")
    for p in c.todos("SELECT * FROM prospectos ORDER BY puntaje DESC, nombre"):
        faltan = "; ".join(f["texto"] for f in json.loads(p["faltantes"] or "[]"))
        h.append([p["nombre"], p["giro"], ESTADOS_TEXTO.get(p["estado"], p["estado"]), p["puntaje"], faltan,
                  telefono_bonito(p["telefono"]) or p["telefono_original"], p["correo"], p["sitio_web"],
                  p["calificacion"], p["num_resenas"], p["num_fotos"], p["direccion"], p["ciudad"], p["intentos"],
                  (p["ultimo_contacto"] or "").replace("T", " ")[:16], p["notas"],
                  "Google" if p["fuente"] == "google" else "OpenStreetMap", p["maps_url"]])
    h.freeze_panes = "B2"
    h.auto_filter.ref = h.dimensions
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
