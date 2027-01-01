"""Versión 1.5: más seguimientos, probabilidad de respuesta, aprendizaje, ronda y búsqueda en varias ciudades."""
import time

from app import correos, db, varias
from app.db import bd, nuevo_id


def configura(api, **extra):
    return api.put("/api/ajustes", json={"mi_nombre": "José López", "google_clave": "clave-de-prueba-1234",
                                         "google_tipo": "demo", **extra})


def mete(c, nombre, giro="Gimnasio", ciudad="Tuxtepec", estado="nuevo", intentos=0, resenas=None, sitio="",
         telefono=None, puntaje=40):
    pid = nuevo_id()
    tel = telefono or f"287{abs(hash(pid)) % 10_000_000:07d}"
    c.ejecuta("INSERT INTO prospectos (id, fuente, fuente_id, nombre, giro, ciudad, telefono, estado, intentos, "
              "num_resenas, sitio_web, puntaje, ultimo_contacto, creado, actualizado) VALUES "
              "(?, 'google', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '2020-01-01T10:00:00', '2020-01-01T10:00:00')",
              (pid, pid, nombre, giro, ciudad, tel, estado, intentos, resenas, sitio, puntaje,
               '2020-01-01T10:00:00' if intentos else None))
    return pid


def historial(c, giro, contactados, respondieron, interesados=0, ciudad="Tuxtepec"):
    for i in range(contactados):
        estado = "interesado" if i < interesados else "respondio" if i < respondieron else "sin_respuesta"
        mete(c, f"{giro} {i}", giro=giro, ciudad=ciudad, estado=estado, intentos=1)


# ------------------------------------------------------------------ seguimientos
def test_los_archivados_solos_regresan_a_seguimiento(api):
    configura(api)
    with bd().tx() as c:
        auto = mete(c, "Archivado solo", estado="sin_respuesta", intentos=2)
        c.ejecuta("INSERT INTO actividad (id, prospecto_id, tipo, detalle, creada) VALUES (?, ?, 'estado', "
                  "'No contestó después de 2 mensajes', '2020-01-02T10:00:00')", (nuevo_id(), auto))
        mano = mete(c, "Archivado a mano", estado="sin_respuesta", intentos=1)
        c.ejecuta("INSERT INTO actividad (id, prospecto_id, tipo, detalle, creada) VALUES (?, ?, 'estado', "
                  "'Archivado: no contestó', '2020-01-02T10:00:00')", (nuevo_id(), mano))
    bd().crea_esquema()                  # al abrir la versión nueva
    estados = {p["nombre"]: p["estado"] for p in api.get("/api/prospectos?vista=todos").json()["prospectos"]}
    assert estados == {"Archivado solo": "contactado", "Archivado a mano": "sin_respuesta"}
    s = api.get("/api/fila", params={"modo": "seguimiento"}).json()
    assert s["pendientes"] == 1 and s["tarjetas"][0]["plantilla"] == "Último mensaje"
    assert api.get("/api/resumen").json()["por_dar_seguimiento"] == 1


def test_un_solo_seguimiento_si_lo_pides(api):
    configura(api, seguimientos=1)
    with bd().tx() as c:
        pid = mete(c, "Uno", estado="contactado", intentos=1)
    t = api.get("/api/fila", params={"modo": "seguimiento"}).json()["tarjetas"][0]
    assert t["id"] == pid and t["plantilla"] == "Último mensaje"     # con un seguimiento, ese es el último
    api.post(f"/api/prospectos/{pid}/accion", json={"accion": "whatsapp_enviado", "plantilla": t["plantilla"]})
    with bd().tx() as c:
        c.ejecuta("UPDATE prospectos SET ultimo_contacto = '2020-01-01T10:00:00' WHERE id = ?", (pid,))
    assert api.get("/api/fila", params={"modo": "seguimiento"}).json()["pendientes"] == 0
    assert api.get("/api/prospectos?vista=archivados").json()["prospectos"][0]["id"] == pid


def test_la_plantilla_ultimo_mensaje_llega_a_bases_viejas(base):
    with base.tx() as c:
        c.ejecuta("DELETE FROM plantillas WHERE nombre = 'Último mensaje'")
        c.ejecuta("UPDATE ajustes SET valor = '2' WHERE clave = 'plantillas_version'")
    base.crea_esquema()
    with base.tx() as c:
        assert c.valor("SELECT COUNT(*) FROM plantillas WHERE nombre = 'Último mensaje'") == 1
    base.crea_esquema()                  # no se duplica
    with base.tx() as c:
        assert c.valor("SELECT COUNT(*) FROM plantillas WHERE nombre = 'Último mensaje'") == 1


# ------------------------------------------------------------------ probabilidad y aprendizaje
def test_primero_los_que_se_parecen_a_los_que_contestan(api):
    configura(api)
    with bd().tx() as c:
        historial(c, "Empresa de energía solar", 8, respondieron=4, interesados=2)
        historial(c, "Tienda de ropa", 20, respondieron=0)
        ropa = mete(c, "Boutique nueva", giro="Tienda de ropa", puntaje=90)
        solar = mete(c, "Solar nueva", giro="Empresa de energía solar", puntaje=10)
    f = api.get("/api/fila").json()
    assert f["datos_probabilidad"] and f["tarjetas"][0]["id"] == solar
    assert f["tarjetas"][0]["nivel_prob"] == "alta"
    # El orden por necesidad sigue disponible
    assert api.get("/api/fila", params={"orden": "puntaje"}).json()["tarjetas"][0]["id"] == ropa
    lista = api.get("/api/prospectos", params={"orden": "probable", "estado": "nuevo"}).json()["prospectos"]
    assert [p["id"] for p in lista] == [solar, ropa]
    d = api.get(f"/api/prospectos/{ropa}").json()
    assert d["nivel_prob"] == "baja" and any(m["factor"] == "Giro" and not m["sube"] for m in d["motivos_prob"])


def test_sin_datos_no_inventa_niveles(api):
    configura(api)
    with bd().tx() as c:
        historial(c, "Gimnasio", 3, respondieron=1)
        mete(c, "Nuevo")
    t = api.get("/api/fila").json()
    assert not t["datos_probabilidad"] and t["tarjetas"][0]["nivel_prob"] == "sin datos"


def test_aprendizaje_por_giro_plantilla_y_sugerencias(api):
    configura(api)
    with bd().tx() as c:
        historial(c, "Empresa de energía solar", 5, respondieron=3, interesados=2)
        historial(c, "Tienda de ropa", 12, respondieron=1, ciudad="Loma Bonita")
        pid = mete(c, "Gym Uno")
    t = api.get("/api/fila").json()["tarjetas"][0]
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "whatsapp_enviado", "plantilla": t["plantilla"]})
    act = api.get(f"/api/prospectos/{pid}").json()["actividad"]
    assert act[0]["detalle"] == f"Primer mensaje · plantilla {t['plantilla']}"
    a = api.get("/api/aprendizaje").json()
    assert a["contactados"] == 18 and a["respondieron"] == 4 and a["interesados"] == 2 and a["confiable"]
    solar = a["giros"][0]
    assert solar["nombre"] == "Empresa de energía solar" and solar["tasa"] == 60 and solar["tasa_interes"] == 40
    assert {x["nombre"] for x in a["ciudades"]} == {"Tuxtepec", "Loma Bonita"}
    assert any(p["nombre"] == t["plantilla"] and p["contactados"] == 1 for p in a["plantillas"])
    sug = a["sugerencias"][0]
    assert sug["grupo"] == "energía y construcción" and "electricistas" in sug["giros"]


# ------------------------------------------------------------------ ronda
def test_ronda_primero_seguimientos_y_luego_nuevos(api):
    configura(api)
    with bd().tx() as c:
        nuevo = mete(c, "Nuevo", puntaje=99)
        seg = mete(c, "Para seguimiento", estado="contactado", intentos=1, puntaje=5)
    r = api.get("/api/fila", params={"modo": "ronda"}).json()
    assert r["pendientes"] == 2 and r["desglose"] == {"seguimiento": 1, "nuevos": 1}
    t = r["tarjetas"][0]
    assert t["id"] == seg and t["canal"] == "seguimiento"
    api.post(f"/api/prospectos/{seg}/accion", json={"accion": "whatsapp_enviado"})
    t = api.get("/api/fila", params={"modo": "ronda"}).json()["tarjetas"][0]
    assert t["id"] == nuevo and t["canal"] == "whatsapp" and "José López" in t["mensaje"]


# ------------------------------------------------------------------ varias ciudades
def _espera_trabajo(api):
    for _ in range(200):
        e = api.get("/api/trabajo").json()
        if not e["activo"]:
            return e
        time.sleep(0.02)
    raise AssertionError("El trabajo no terminó")


def test_buscar_varios_giros_y_ciudades(api, falso_osm, monkeypatch):
    monkeypatch.setattr(varias, "PAUSA_OSM", 0)
    configura(api)
    r = api.post("/api/buscar-varios", json={"giros": "ferreterías, tlapalerías", "ciudades": "Tuxtepec\nLoma Bonita, Oaxaca",
                                              "fuente": "osm"})
    assert r.status_code == 200, r.text
    e = _espera_trabajo(api)
    res = e["resultado"]
    assert e["hechos"] == 4 and len(res["por_busqueda"]) == 4 and not res["fallidas"]
    assert res["nuevos"] == 2                 # los mismos negocios no se repiten entre búsquedas
    assert "Listo" in e["mensaje"]
    assert len(api.get("/api/busquedas").json()) == 4


def test_buscar_varios_limites(api, falso_google):
    configura(api)
    muchos = ",".join(f"giro {i}" for i in range(9))
    r = api.post("/api/buscar-varios", json={"giros": muchos, "ciudades": "Aa, Bb, Cc, Dd, Ee", "fuente": "osm"})
    assert r.status_code == 422 and "máximo" in r.json()["detail"]
    with bd().tx() as c:
        c.ejecuta("INSERT INTO busquedas (id, giro, ciudad, fuente, solicitudes, creada) VALUES "
                  "('x', 'a', 'b', 'google', 98, ?)", (db.ahora(),))
    r = api.post("/api/buscar-varios", json={"giros": "aa, bb, cc", "ciudades": "Tuxtepec", "fuente": "google"})
    assert r.status_code == 400 and "te quedan 2 consultas" in r.json()["detail"]
    assert api.post("/api/buscar-varios", json={"giros": "", "ciudades": "x", "fuente": "osm"}).status_code == 422


def test_buscar_varios_con_google_demo_usa_una_pagina(api, falso_google):
    configura(api)
    r = api.post("/api/buscar-varios", json={"giros": ["restaurantes"], "ciudades": ["Tuxtepec", "Tierra Blanca"],
                                              "fuente": "google"}).json()
    assert r["paginas"] == 1
    e = _espera_trabajo(api)
    assert e["resultado"]["solicitudes"] == 2 and e["resultado"]["nuevos"] == 2
    assert [x["cuerpo"]["textQuery"] for x in falso_google.llamadas] == ["restaurantes en Tuxtepec",
                                                                          "restaurantes en Tierra Blanca"]


def test_lista_de_giros_y_ciudades():
    assert varias.lista("gimnasios, dentistas,gimnasios") == ["gimnasios", "dentistas"]
    assert varias.lista("Tuxtepec, Oaxaca\nCórdoba, Veracruz\n") == ["Tuxtepec, Oaxaca", "Córdoba, Veracruz"]
    assert varias.lista("Tuxtepec, Oaxaca; Córdoba, Veracruz") == ["Tuxtepec, Oaxaca", "Córdoba, Veracruz"]


def test_trabajo_ocupado(api, monkeypatch):
    configura(api)
    monkeypatch.setitem(correos.trabajo.estado, "activo", True)
    r = api.post("/api/buscar-varios", json={"giros": "gimnasios", "ciudades": "Tuxtepec", "fuente": "osm"})
    assert r.status_code == 409
