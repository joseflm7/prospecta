import datetime as dt
import json

import httpx
import pytest

from app import estadisticas
from app.db import bd, hoy
from tests.test_api import configura


def _proyecto(api, **extra):
    r = api.post("/api/proyectos", json={"cliente": "Mas Energy Green", "telefono": "287 118 2231", "precio": 4900, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_crear_proyecto_con_pendientes(api):
    p = _proyecto(api)
    assert p["etapa"] == "propuesta" and p["telefono"] == "2871182231"
    assert p["pendientes_total"] == len(p["pendientes"]) > 10
    assert p["saldo"] == 4900 and p["pagado"] == 0
    assert len(p["visitas_dias"]) == 30
    assert api.post("/api/proyectos", json={"cliente": " "}).status_code == 422


def test_pagos_saldo_y_etapa(api):
    p = _proyecto(api)
    r = api.post(f"/api/proyectos/{p['id']}/pagos", json={"monto": 1950, "concepto": "Anticipo"}).json()
    assert r["pagado"] == 1950 and r["saldo"] == 2950
    assert r["etapa"] == "aceptado"            # el anticipo confirma la propuesta
    r = api.post(f"/api/proyectos/{p['id']}/pagos", json={"monto": 2950, "fecha": "2027-01-20"}).json()
    assert r["saldo"] == 0
    r = api.delete(f"/api/proyectos/{p['id']}/pagos/{r['pagos'][0]['id']}").json()
    assert r["saldo"] == 2950
    assert api.post(f"/api/proyectos/{p['id']}/pagos", json={"monto": -5}).status_code == 422
    resumen = api.get("/api/proyectos").json()["resumen"]
    assert resumen["por_cobrar"] == 2950 and resumen["activos"] == 1


def test_pendientes(api):
    p = _proyecto(api)
    pend = p["pendientes"][0]
    r = api.patch(f"/api/proyectos/{p['id']}/pendientes/{pend['id']}", json={"hecho": True}).json()
    assert r["pendientes_hechos"] == 1
    r = api.post(f"/api/proyectos/{p['id']}/pendientes", json={"texto": "Calculadora con su precio por kW"}).json()
    assert r["pendientes"][-1]["texto"] == "Calculadora con su precio por kW"
    r = api.delete(f"/api/proyectos/{p['id']}/pendientes/{r['pendientes'][-1]['id']}").json()
    assert all(x["texto"] != "Calculadora con su precio por kW" for x in r["pendientes"])


def test_alertas_y_soporte_al_publicar(api):
    manana = (dt.date.fromisoformat(hoy()) + dt.timedelta(days=10)).isoformat()
    p = _proyecto(api, proxima_accion="Escribirle para saber si decidió", proxima_fecha=hoy(), dominio_vence=manana)
    assert any("Toca: Escribirle" in a for a in p["alertas"])
    assert any("dominio vence en 10 días" in a for a in p["alertas"])
    r = api.patch(f"/api/proyectos/{p['id']}", json={"etapa": "publicado", "proxima_fecha": ""}).json()
    assert r["soporte_hasta"] and r["proxima_fecha"] is None
    assert any("saldo pendiente" in a for a in r["alertas"])
    assert api.get("/api/proyectos").json()["resumen"]["publicados"] == 1


def test_convertir_prospecto_en_proyecto(api, falso_google):
    configura(api)
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    t = api.get("/api/fila").json()["tarjetas"][0]
    p = api.post("/api/proyectos", json={"prospecto_id": t["id"], "precio": 3900}).json()
    assert p["cliente"] == t["nombre"] and p["telefono"] == t["telefono"]
    assert api.get(f"/api/prospectos/{t['id']}").json()["estado"] == "interesado"
    assert api.post("/api/proyectos", json={"prospecto_id": t["id"]}).status_code == 409
    api.post(f"/api/proyectos/{p['id']}/pagos", json={"monto": 1950})
    assert api.get(f"/api/prospectos/{t['id']}").json()["estado"] == "cliente"


# ------------------------------------------------------------------ Cloudflare simulado
class FalsoCloudflare:
    def __init__(self, sin_visits=False, estado=200):
        self.sin_visits, self.estado, self.consultas = sin_visits, estado, []

    def __call__(self, req: httpx.Request):
        assert req.headers["Authorization"] == "Bearer token-cf-123"
        if self.estado != 200:
            return httpx.Response(self.estado, json={"success": False})
        if req.url.path.endswith("/rum/site_info/list"):
            return httpx.Response(200, json={"success": True, "result": [
                {"site_tag": "sitio1", "site_token": "tok1", "host": "joseflm7.github.io"}]})
        cuerpo = json.loads(req.content)
        self.consultas.append(cuerpo)
        if self.sin_visits and "visits" in cuerpo["query"]:
            return httpx.Response(200, json={"errors": [{"message": "unknown field \"visits\""}]})
        hoy_ = dt.date.fromisoformat(hoy())
        dias = [{"count": 10 + i, "dimensions": {"date": (hoy_ - dt.timedelta(days=i)).isoformat()},
                 **({} if self.sin_visits else {"sum": {"visits": 5 + i}})} for i in range(3)]
        return httpx.Response(200, json={"data": {"viewer": {"accounts": [{
            "dias": dias,
            "paginas": [{"count": 30, "dimensions": {"requestPath": "/muestras/mas-energy-green/"}}],
            "origenes": [{"count": 20, "dimensions": {"refererHost": "www.google.com"}},
                         {"count": 9, "dimensions": {"refererHost": ""}},
                         {"count": 3, "dimensions": {"refererHost": "l.facebook.com"}},
                         {"count": 2, "dimensions": {"refererHost": "m.facebook.com"}}],
            "dispositivos": [{"count": 25, "dimensions": {"deviceType": "mobile"}},
                             {"count": 8, "dimensions": {"deviceType": "desktop"}}],
            "paises": [{"count": 33, "dimensions": {"countryName": "Mexico"}}]}]}}})


@pytest.fixture
def falso_cf(monkeypatch):
    f = FalsoCloudflare()
    monkeypatch.setattr(estadisticas, "cliente", lambda transporte=None, timeout=30: httpx.Client(transport=httpx.MockTransport(f)))
    return f


def test_visitas_desde_cloudflare(api, falso_cf):
    configura(api, cf_cuenta="cuenta1", cf_token="token-cf-123")
    assert "token-cf-123" not in api.get("/api/ajustes").text
    r = api.post("/api/ajustes/probar-cloudflare").json()
    assert r["sitios"] == [{"sitio": "sitio1", "host": "joseflm7.github.io", "token_sitio": "tok1"}]
    p = _proyecto(api, url_publica="https://masenergygreen.mx")
    assert api.post(f"/api/proyectos/{p['id']}/visitas").status_code == 400   # aún sin sitio
    api.patch(f"/api/proyectos/{p['id']}", json={"cf_sitio": "sitio1"})
    d = api.post(f"/api/proyectos/{p['id']}/visitas").json()
    assert d["visitas_30"] == 5 + 6 + 7
    assert d["visitas_dias"][-1]["vistas"] == 10
    det = d["visitas_detalle"]
    assert det["origenes"][0] == {"nombre": "Google", "vistas": 20}
    assert {"nombre": "Facebook", "vistas": 5} in det["origenes"]
    assert det["dispositivos"][0]["nombre"] == "Celular" and det["paises"][0]["nombre"] == "México"
    v = falso_cf.consultas[0]["variables"]
    assert v["sitio"] == "sitio1" and v["hasta"] == hoy()
    # Actualizar otra vez no duplica días
    d = api.post(f"/api/proyectos/{p['id']}/visitas").json()
    assert d["visitas_30"] == 18
    rep = api.get(f"/api/proyectos/{p['id']}/reporte").json()["texto"]
    assert "18 visitas" in rep and "76% la vio desde el celular" in rep and "Google" in rep


def test_cloudflare_sin_campo_visits(api, falso_cf):
    falso_cf.sin_visits = True
    configura(api, cf_cuenta="cuenta1", cf_token="token-cf-123")
    p = _proyecto(api, cf_sitio="sitio1")
    d = api.post(f"/api/proyectos/{p['id']}/visitas").json()
    assert d["visitas_30"] == 10 + 11 + 12          # cae en contar vistas
    assert len(falso_cf.consultas) == 2


def test_cloudflare_token_malo(api, falso_cf):
    falso_cf.estado = 403
    configura(api, cf_cuenta="cuenta1", cf_token="token-cf-123")
    r = api.post("/api/ajustes/probar-cloudflare")
    assert r.status_code == 400 and "Account Analytics" in r.json()["detail"]


def test_reporte_sin_visitas(api):
    p = _proyecto(api, url_muestra="https://joseflm7.github.io/muestras/x/")
    assert "todavía no registra visitas" in api.get(f"/api/proyectos/{p['id']}/reporte").json()["texto"]


def test_codigo_de_seguimiento():
    assert estadisticas.codigo("abc") == ('<script defer src="https://static.cloudflareinsights.com/beacon.min.js" '
                                          'data-cf-beacon=\'{"token": "abc"}\'></script>')


def test_migracion_agrega_tablas_nuevas(tmp_path):
    import sqlite3
    from app import db
    from tests.test_migracion import ESQUEMA_V1
    ruta = str(tmp_path / "v12.sqlite3")
    c = sqlite3.connect(ruta)
    c.executescript(ESQUEMA_V1.split("CREATE TABLE IF NOT EXISTS proyectos")[0])
    c.close()
    b = db.usa(ruta)
    b.crea_esquema()
    with b.tx(escritura=False) as con:
        nombres = {f["name"] for f in con.todos("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"proyectos", "pagos", "pendientes", "visitas", "visitas_detalle"} <= nombres
