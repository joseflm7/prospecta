"""Configuración. Prospecta corre en tu computadora: los datos y las claves se guardan en un archivo local."""
from __future__ import annotations

import os
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent

# Archivo de la base de datos (la versión de escritorio lo pone en la carpeta de datos del usuario)
RUTA_BD = os.environ.get("PROSPECTA_DB", str(RAIZ / "prospecta.sqlite3"))

ZONA = ZoneInfo(os.environ.get("ZONA_HORARIA", "America/Mexico_City"))

# Servicios externos (se pueden cambiar en pruebas)
GOOGLE_URL = "https://places.googleapis.com/v1/places:searchText"
NOMINATIM_URL = os.environ.get("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search")
OVERPASS_URL = os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter")
AGENTE = "Prospecta/1.0 (buscador de clientes; https://github.com/joseflm7/prospecta)"

# Pausa entre correos para no parecer envío masivo (segundos, mínimo y máximo)
PAUSA_CORREOS = (float(os.environ.get("PAUSA_CORREOS_MIN", "25")), float(os.environ.get("PAUSA_CORREOS_MAX", "50")))
