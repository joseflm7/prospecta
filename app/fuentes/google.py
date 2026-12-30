"""Google Places API (New): Text Search.

- Clave demo: datos básicos (teléfono, sitio web, horario). Google no entrega fotos ni reseñas con ella,
  así que esos datos quedan como "no informados".
- Clave completa (con facturación): además, número de fotos, reseñas y calificación.

Cada página de resultados (hasta 20 negocios) cuenta como una solicitud.
"""
from __future__ import annotations

import httpx

from .. import config
from . import ErrorFuente, cliente

BASICOS = ["places.id", "places.displayName", "places.formattedAddress", "places.nationalPhoneNumber",
           "places.internationalPhoneNumber", "places.websiteUri", "places.googleMapsUri", "places.businessStatus",
           "places.regularOpeningHours", "places.primaryTypeDisplayName"]
COMPLETOS = BASICOS + ["places.rating", "places.userRatingCount", "places.photos"]


def _error(r: httpx.Response) -> ErrorFuente:
    try:
        e = r.json().get("error", {})
        estado, msj = e.get("status", ""), e.get("message", "")
    except ValueError:
        estado, msj = "", r.text[:200]
    if r.status_code == 429 or estado == "RESOURCE_EXHAUSTED":
        return ErrorFuente("Se acabaron las consultas de Google por hoy (o llegaste al tope que pusiste). "
                           "Intenta mañana o usa OpenStreetMap.")
    if r.status_code in (401, 403) or estado in ("PERMISSION_DENIED", "UNAUTHENTICATED"):
        return ErrorFuente("Google rechazó la clave. Revisa en Ajustes que esté bien copiada y que "
                           "\"Places API (New)\" esté habilitada en tu proyecto. "
                           f"Detalle: {msj[:160]}")
    return ErrorFuente(f"Google respondió con un error ({r.status_code}): {msj[:200]}")


def _convierte(p: dict, giro: str, completa: bool) -> dict:
    def num(campo: str):
        if campo in p:
            return p[campo]
        return 0 if completa else None     # con la clave completa, si no viene es porque no hay

    fotos = len(p["photos"]) if "photos" in p else (0 if completa else None)
    return {
        "fuente": "google",
        "fuente_id": p["id"],
        "nombre": (p.get("displayName") or {}).get("text", "").strip(),
        "giro": (p.get("primaryTypeDisplayName") or {}).get("text") or giro,
        "direccion": p.get("formattedAddress", ""),
        "telefono_original": p.get("nationalPhoneNumber") or p.get("internationalPhoneNumber") or "",
        "correo": "",
        "sitio_web": p.get("websiteUri", ""),
        "maps_url": p.get("googleMapsUri", ""),
        "calificacion": p.get("rating"),
        "num_resenas": num("userRatingCount") if ("userRatingCount" in p or completa) else None,
        "num_fotos": fotos,
        "tiene_horario": 1 if p.get("regularOpeningHours") else 0,
        "cerrado": p.get("businessStatus") in ("CLOSED_PERMANENTLY", "CLOSED_TEMPORARILY"),
    }


def busca(giro: str, ciudad: str, clave: str, tipo: str = "demo", paginas: int = 3,
          transporte: httpx.BaseTransport | None = None) -> tuple[list[dict], int]:
    """Devuelve (negocios, solicitudes usadas)."""
    if not clave:
        raise ErrorFuente("Falta tu clave de Google. Escríbela en Ajustes o usa OpenStreetMap.")
    completa = tipo == "completa"
    campos = COMPLETOS if completa else BASICOS
    cuerpo = {"textQuery": f"{giro} en {ciudad}", "languageCode": "es", "regionCode": "MX", "pageSize": 20}
    vistos: dict[str, dict] = {}
    usadas = 0
    with cliente(transporte) as http:
        for _ in range(max(1, min(paginas, 3))):
            r = http.post(config.GOOGLE_URL, json=cuerpo, headers={
                "X-Goog-Api-Key": clave, "X-Goog-FieldMask": ",".join(campos + ["nextPageToken"])})
            usadas += 1
            if r.status_code != 200:
                if vistos:          # ya hay resultados: se devuelven los que hay
                    break
                raise _error(r)
            datos = r.json()
            for p in datos.get("places", []):
                if p.get("id") and p["id"] not in vistos:
                    vistos[p["id"]] = _convierte(p, giro, completa)
            token = datos.get("nextPageToken")
            if not token:
                break
            cuerpo = {**cuerpo, "pageToken": token}
    return list(vistos.values()), usadas
