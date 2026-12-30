import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import db
from app.fuentes import google, osm

CABECERAS = {"X-Prospecta": "1"}


def lugar(i, **extra):
    base = {"id": f"g{i}", "displayName": {"text": f"Negocio {i}"}, "formattedAddress": f"Calle {i}, Tuxtepec",
            "nationalPhoneNumber": f"287 100 {i:04d}", "googleMapsUri": f"https://maps.google.com/?cid={i}",
            "businessStatus": "OPERATIONAL", "primaryTypeDisplayName": {"text": "Restaurante"}}
    base.update(extra)
    return base


class FalsoGoogle:
    """Simula Places API (New): dos páginas de resultados."""

    def __init__(self, paginas=None, estado=200, error=None):
        self.paginas = paginas or [[lugar(1), lugar(2, websiteUri="https://negocio2.mx",
                                                       regularOpeningHours={"weekdayDescriptions": ["x"]})],
                                   [lugar(3, nationalPhoneNumber="")]]
        self.estado, self.error, self.llamadas = estado, error, []

    def __call__(self, req: httpx.Request):
        cuerpo = json.loads(req.content)
        self.llamadas.append({"cuerpo": cuerpo, "campos": req.headers["X-Goog-FieldMask"],
                              "clave": req.headers["X-Goog-Api-Key"]})
        if self.estado != 200:
            return httpx.Response(self.estado, json={"error": self.error or {}})
        i = int(cuerpo.get("pageToken", "0"))
        datos = {"places": self.paginas[i]}
        if i + 1 < len(self.paginas):
            datos["nextPageToken"] = str(i + 1)
        return httpx.Response(200, json=datos)


@pytest.fixture
def base(tmp_path):
    b = db.usa(str(tmp_path / "prueba.sqlite3"))
    b.crea_esquema()
    return b


@pytest.fixture
def api(base):
    from app.main import app
    with TestClient(app, headers=CABECERAS) as c:
        yield c


@pytest.fixture
def falso_google(monkeypatch):
    f = FalsoGoogle()
    monkeypatch.setattr(google, "cliente", lambda transporte=None, timeout=45: httpx.Client(transport=httpx.MockTransport(f)))
    return f


@pytest.fixture
def falso_osm(monkeypatch):
    llamadas = []

    def responde(req: httpx.Request):
        llamadas.append(req)
        if "nominatim" in str(req.url):
            return httpx.Response(200, json=[{"osm_type": "relation", "osm_id": 2416343, "lat": "18.08", "lon": "-96.12",
                                              "display_name": "San Juan Bautista Tuxtepec, Oaxaca"}])
        return httpx.Response(200, json={"elements": [
            {"type": "node", "id": 1, "lat": 18.08, "lon": -96.12,
             "tags": {"name": "Ferretería Lupita", "shop": "hardware", "phone": "+52 287 875 1234",
                      "email": "Ventas@Lupita.mx"}},
            {"type": "way", "id": 2, "center": {"lat": 18.09, "lon": -96.13},
             "tags": {"name": "Tlapalería Central", "shop": "hardware", "website": "https://facebook.com/tlapaleria"}},
            {"type": "node", "id": 3, "tags": {"shop": "hardware"}},                      # sin nombre: se ignora
        ]})

    monkeypatch.setattr(osm, "cliente", lambda transporte=None, timeout=120: httpx.Client(transport=httpx.MockTransport(responde)))
    return llamadas
