"""Fuentes de negocios. Cada una devuelve una lista de dicts con el mismo formato:

fuente, fuente_id, nombre, giro, direccion, telefono_original, correo, sitio_web, maps_url,
calificacion, num_resenas, num_fotos, tiene_horario, cerrado

Un dato en None significa que la fuente no lo informa (no que falte).
"""
from __future__ import annotations

import httpx

from .. import config


class ErrorFuente(Exception):
    """Mensaje claro para mostrar en pantalla."""


# Giros sugeridos (para OpenStreetMap se traducen a etiquetas; en Google se buscan como texto)
GIROS = [
    "restaurantes", "taquerías", "cafeterías", "bares", "dentistas", "consultorios médicos", "farmacias",
    "estéticas y barberías", "talleres mecánicos", "ferreterías", "tiendas de ropa", "abarrotes",
    "panaderías y pastelerías", "gimnasios", "hoteles", "veterinarias", "escuelas particulares",
    "despachos de abogados y contadores", "todos los negocios",
]


def cliente(transporte: httpx.BaseTransport | None = None, timeout: float = 45) -> httpx.Client:
    return httpx.Client(transport=transporte, timeout=timeout, headers={"User-Agent": config.AGENTE},
                        follow_redirects=True)
