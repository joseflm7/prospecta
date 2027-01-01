import io

from openpyxl import load_workbook

from app import correos
from app.db import bd


def configura(api, **extra):
    datos = {"mi_nombre": "José López", "google_clave": "clave-de-prueba-1234", "google_tipo": "demo", **extra}
    return api.put("/api/ajustes", json=datos)


# ------------------------------------------------------------------ seguridad local
def test_rechaza_cambios_sin_cabecera(api):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as sin:
        assert sin.put("/api/ajustes", json={"mi_nombre": "x"}).status_code == 403
        assert sin.get("/api/salud").status_code == 200


def test_rechaza_otro_host(api):
    r = api.get("/api/salud", headers={"Host": "malicioso.com"})
    assert r.status_code == 403


def test_las_claves_no_se_devuelven(api):
    r = configura(api, smtp_clave="contraseña-secreta")
    a = r.json()
    assert "google_clave" not in a and "smtp_clave" not in a
    assert a["google_clave_guardada"] and a["google_clave_final"] == "1234"
    assert "clave-de-prueba" not in r.text and "secreta" not in r.text


# ------------------------------------------------------------------ búsqueda con Google
def test_busqueda_google_demo(api, falso_google):
    configura(api)
    r = api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["encontrados"] == 3 and res["nuevos"] == 3 and res["sin_telefono"] == 1 and res["solicitudes"] == 2
    # Con la clave demo no se piden fotos ni reseñas
    assert "places.photos" not in falso_google.llamadas[0]["campos"]
    assert falso_google.llamadas[0]["cuerpo"]["textQuery"] == "restaurantes en Tuxtepec"
    lista = api.get("/api/prospectos").json()["prospectos"]
    n1 = next(p for p in lista if p["nombre"] == "Negocio 1")
    assert n1["telefono"] == "2871000001" and n1["num_fotos"] is None and n1["num_resenas"] is None
    assert [f["clave"] for f in n1["faltantes"]] == ["sin_web", "sin_horario"]
    n2 = next(p for p in lista if p["nombre"] == "Negocio 2")
    assert n2["puntaje"] == 0
    assert lista[0]["puntaje"] >= lista[-1]["puntaje"]      # ordenados por oportunidad


def test_busqueda_google_completa_detecta_fotos_y_resenas(api, falso_google):
    from tests.conftest import lugar
    falso_google.paginas = [[lugar(1, websiteUri="https://a.mx", rating=4.8, userRatingCount=3,
                                   photos=[{}, {}], regularOpeningHours={"x": 1}),
                             lugar(2, websiteUri="https://b.mx", regularOpeningHours={"x": 1})]]
    configura(api, google_tipo="completa")
    api.post("/api/buscar", json={"giro": "dentistas", "ciudad": "Tuxtepec", "fuente": "google"})
    assert "places.photos" in falso_google.llamadas[0]["campos"]
    lista = {p["nombre"]: p for p in api.get("/api/prospectos").json()["prospectos"]}
    assert {f["clave"] for f in lista["Negocio 1"]["faltantes"]} == {"pocas_fotos", "pocas_resenas"}
    # Con la clave completa, si Google no manda fotos ni reseñas es porque no tiene
    assert lista["Negocio 2"]["num_fotos"] == 0 and lista["Negocio 2"]["num_resenas"] == 0
    assert {f["clave"] for f in lista["Negocio 2"]["faltantes"]} == {"sin_fotos", "sin_resenas"}


def test_buscar_dos_veces_no_duplica(api, falso_google):
    configura(api)
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    r = api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"}).json()
    assert r["nuevos"] == 0 and r["repetidos"] == 3
    assert api.get("/api/prospectos").json()["total"] == 3


def test_negocios_cerrados_se_ignoran(api, falso_google):
    from tests.conftest import lugar
    falso_google.paginas = [[lugar(1, businessStatus="CLOSED_PERMANENTLY"), lugar(2)]]
    configura(api)
    r = api.post("/api/buscar", json={"giro": "bares", "ciudad": "Tuxtepec", "fuente": "google"}).json()
    assert r["cerrados"] == 1 and r["nuevos"] == 1


def test_errores_de_google_claros(api, falso_google):
    configura(api)
    falso_google.estado, falso_google.error = 403, {"status": "PERMISSION_DENIED", "message": "API not enabled"}
    r = api.post("/api/buscar", json={"giro": "bares", "ciudad": "Tuxtepec", "fuente": "google"})
    assert r.status_code == 400 and "Places API (New)" in r.json()["detail"]
    falso_google.estado, falso_google.error = 429, {"status": "RESOURCE_EXHAUSTED"}
    r = api.post("/api/buscar", json={"giro": "bares", "ciudad": "Tuxtepec", "fuente": "google"})
    assert r.status_code == 400 and "consultas" in r.json()["detail"]


def test_sin_clave_de_google(api, falso_google):
    r = api.post("/api/buscar", json={"giro": "bares", "ciudad": "Tuxtepec", "fuente": "google"})
    assert r.status_code == 400 and "Ajustes" in r.json()["detail"]


# ------------------------------------------------------------------ OpenStreetMap
def test_busqueda_osm(api, falso_osm):
    r = api.post("/api/buscar", json={"giro": "ferreterías", "ciudad": "Tuxtepec", "fuente": "osm"})
    assert r.status_code == 200, r.text
    assert r.json()["nuevos"] == 2
    consulta = falso_osm[1].content.decode()
    assert "area%28id%3A3602416343%29" in consulta or "3602416343" in consulta
    lista = {p["nombre"]: p for p in api.get("/api/prospectos").json()["prospectos"]}
    lupita = lista["Ferretería Lupita"]
    assert lupita["telefono"] == "2878751234" and lupita["correo"] == "ventas@lupita.mx"
    assert [f["clave"] for f in lista["Tlapalería Central"]["faltantes"]] == ["web_red_social"]
    # La ciudad se recuerda para la próxima vez
    assert api.get("/api/ajustes").json()["ciudad"] == "Tuxtepec"


def test_mismo_telefono_desde_otra_fuente_no_se_duplica(api, falso_osm, falso_google):
    from tests.conftest import lugar
    falso_google.paginas = [[lugar(1, nationalPhoneNumber="287 875 1234")]]
    configura(api)
    api.post("/api/buscar", json={"giro": "ferreterías", "ciudad": "Tuxtepec", "fuente": "osm"})
    r = api.post("/api/buscar", json={"giro": "ferreterías", "ciudad": "Tuxtepec", "fuente": "google"}).json()
    assert r["nuevos"] == 0 and r["repetidos"] == 1


# ------------------------------------------------------------------ fila de WhatsApp
def test_fila_whatsapp_flujo_completo(api, falso_google):
    configura(api)
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    f = api.get("/api/fila").json()
    assert f["pendientes"] == 2              # el que no tiene teléfono no entra
    t = f["tarjetas"][0]
    assert t["nombre"] == "Negocio 1"        # el de mayor puntaje primero
    assert t["whatsapp"].startswith("https://wa.me/522871000001?text=")
    assert "José López" in t["mensaje"] and "Google Maps" in t["mensaje"]
    assert "no aparece una página web" in t["mensaje"]

    r = api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "whatsapp_enviado"}).json()
    assert r["estado"] == "contactado" and r["intentos"] == 1
    f2 = api.get("/api/fila").json()
    assert f2["enviados_hoy"] == 1 and f2["pendientes"] == 1
    # Saltar lo pospone hasta mañana
    t2 = f2["tarjetas"][0]
    api.post(f"/api/prospectos/{t2['id']}/accion", json={"accion": "saltar"})
    assert api.get("/api/fila").json()["pendientes"] == 0


def test_sin_whatsapp_y_no_contactar(api, falso_google):
    configura(api)
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    t = api.get("/api/fila").json()["tarjetas"][0]
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "no_contactar"})
    assert any(b["valor"] == t["telefono"] for b in api.get("/api/no-contactar").json())
    # Aunque vuelva a aparecer en otra búsqueda, queda bloqueado
    with bd().tx() as c:
        c.ejecuta("DELETE FROM prospectos")
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    estados = {p["telefono"]: p["estado"] for p in api.get("/api/prospectos?vista=todos").json()["prospectos"]}
    assert estados[t["telefono"]] == "no_contactar"
    assert all(x["telefono"] != t["telefono"] for x in api.get("/api/fila").json()["tarjetas"])


def test_seguimiento_despues_de_unos_dias(api, falso_google):
    configura(api, dias_seguimiento=3)
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    t = api.get("/api/fila").json()["tarjetas"][0]
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "whatsapp_enviado"})
    assert api.get("/api/fila", params={"modo": "seguimiento"}).json()["pendientes"] == 0
    with bd().tx() as c:
        c.ejecuta("UPDATE prospectos SET ultimo_contacto = '2020-01-01T10:00:00' WHERE id = ?", (t["id"],))
    s = api.get("/api/fila", params={"modo": "seguimiento"}).json()
    assert s["pendientes"] == 1 and "de nuevo" in s["tarjetas"][0]["mensaje"]
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "whatsapp_enviado"})
    with bd().tx() as c:
        c.ejecuta("UPDATE prospectos SET ultimo_contacto = '2020-01-01T10:00:00' WHERE id = ?", (t["id"],))
    # Segundo seguimiento (tercer mensaje): usa la plantilla "Último mensaje"
    s = api.get("/api/fila", params={"modo": "seguimiento"}).json()
    assert s["pendientes"] == 1 and s["tarjetas"][0]["plantilla"] == "Último mensaje"
    assert "última vez" in s["tarjetas"][0]["mensaje"]
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "whatsapp_enviado"})
    with bd().tx() as c:
        c.ejecuta("UPDATE prospectos SET ultimo_contacto = '2020-01-01T10:00:00' WHERE id = ?", (t["id"],))
    # Máximo tres mensajes por negocio (se puede bajar a dos en Ajustes)
    assert api.get("/api/fila", params={"modo": "seguimiento"}).json()["pendientes"] == 0


def test_estados_notas_y_resumen(api, falso_google):
    configura(api)
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    t = api.get("/api/fila").json()["tarjetas"][0]
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "whatsapp_enviado"})
    r = api.patch(f"/api/prospectos/{t['id']}", json={"estado": "interesado", "notas": "Quiere página con menú"})
    assert r.json()["estado"] == "interesado" and r.json()["notas"] == "Quiere página con menú"
    assert api.patch(f"/api/prospectos/{t['id']}", json={"correo": "no-es-correo"}).status_code == 422
    d = api.get(f"/api/prospectos/{t['id']}").json()
    assert [a["tipo"] for a in d["actividad"]] == ["estado", "whatsapp_enviado"]
    s = api.get("/api/resumen").json()
    assert s["total"] == 3 and s["contactados"] == 1 and s["respondieron"] == 1 and s["tasa_respuesta"] == 100
    assert s["google_hoy"] == 2


def test_borrar_busqueda_conserva_los_contactados(api, falso_google):
    configura(api)
    b = api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"}).json()
    t = api.get("/api/fila").json()["tarjetas"][0]
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "whatsapp_enviado"})
    assert api.delete(f"/api/busquedas/{b['id']}").json()["borrados"] == 2
    assert api.get("/api/prospectos").json()["total"] == 1


# ------------------------------------------------------------------ plantillas
def test_plantillas(api):
    pls = api.get("/api/plantillas").json()
    assert {p["canal"] for p in pls} == {"whatsapp", "seguimiento", "correo", "respuesta"}
    assert all("video" in p["cuerpo"] for p in pls if p["canal"] == "whatsapp")
    nueva = api.post("/api/plantillas", json={"canal": "whatsapp", "nombre": "Mía",
                                              "cuerpo": "Hola {nombre}, soy {mi_nombre}."}).json()
    v = api.post("/api/plantillas/vista", json={"cuerpo": nueva["cuerpo"]}).json()
    assert v["texto"] == "Hola Taquería El Güero, soy ."
    api.put(f"/api/plantillas/{nueva['id']}", json={**nueva, "activa": False})
    assert not next(p for p in api.get("/api/plantillas").json() if p["id"] == nueva["id"])["activa"]
    api.delete(f"/api/plantillas/{nueva['id']}")
    assert len(api.get("/api/plantillas").json()) == len(pls)


# ------------------------------------------------------------------ correos
class SMTPFalso:
    enviados: list = []

    def __init__(self, *a, **k):
        pass

    def starttls(self, **k):
        pass

    def login(self, u, c):
        if c != "buena":
            import smtplib
            raise smtplib.SMTPAuthenticationError(535, b"no")

    def send_message(self, m):
        SMTPFalso.enviados.append(m)

    def quit(self):
        pass


def _espera_trabajo():
    import time
    for _ in range(200):
        if not correos.trabajo.estado["activo"]:
            return
        time.sleep(0.02)


def test_envio_de_correos(api, falso_osm, monkeypatch):
    monkeypatch.setattr(correos.smtplib, "SMTP", SMTPFalso)
    monkeypatch.setattr(correos.config, "PAUSA_CORREOS", (0, 0))
    SMTPFalso.enviados = []
    api.post("/api/buscar", json={"giro": "ferreterías", "ciudad": "Tuxtepec", "fuente": "osm"})
    r = api.post("/api/correos/enviar", json={"cuantos": 5})
    assert r.status_code == 400 and "Ajustes" in r.json()["detail"]
    configura(api, smtp_usuario="jose@gmail.com", smtp_clave="buena", limite_correos=10)
    assert api.get("/api/correos/estado").json()["listos"] == 1
    r = api.post("/api/correos/enviar", json={"cuantos": 5})
    assert r.status_code == 200, r.text
    _espera_trabajo()
    assert len(SMTPFalso.enviados) == 1
    m = SMTPFalso.enviados[0]
    assert m["To"] == "ventas@lupita.mx" and "Ferretería Lupita" in m["Subject"]
    assert "BAJA" in m.get_content() and "José López" in m.get_content() and m["List-Unsubscribe"]
    lupita = next(p for p in api.get("/api/prospectos").json()["prospectos"] if p["correo"])
    assert lupita["estado"] == "contactado"
    # No se vuelve a mandar al mismo negocio
    assert api.post("/api/correos/enviar", json={"cuantos": 5}).status_code == 400


def test_correo_con_contrasena_mala(api, falso_osm, monkeypatch):
    monkeypatch.setattr(correos.smtplib, "SMTP", SMTPFalso)
    api.post("/api/buscar", json={"giro": "ferreterías", "ciudad": "Tuxtepec", "fuente": "osm"})
    configura(api, smtp_usuario="jose@gmail.com", smtp_clave="mala")
    assert "contraseña de aplicación" in api.post("/api/ajustes/probar-correo").json()["detail"]
    api.post("/api/correos/enviar", json={"cuantos": 5})
    _espera_trabajo()
    assert "contraseña de aplicación" in correos.trabajo.estado["mensaje"]


def test_correos_en_html():
    html = ('<a href="mailto:Contacto@MiNegocio.mx">x</a> info@gmail.com logo@2x.png '
            'user@example.com ventas@minegocio.mx')
    assert correos.correos_en_html(html, "www.minegocio.mx") == ["contacto@minegocio.mx", "ventas@minegocio.mx",
                                                                  "info@gmail.com"]


def test_no_contactar_manual(api, falso_osm):
    api.post("/api/buscar", json={"giro": "ferreterías", "ciudad": "Tuxtepec", "fuente": "osm"})
    assert api.post("/api/no-contactar", json={"valor": "+52 287 875 1234"}).json()["valor"] == "2878751234"
    lupita = next(p for p in api.get("/api/prospectos?vista=archivados").json()["prospectos"] if p["telefono"] == "2878751234")
    assert lupita["estado"] == "no_contactar"
    assert api.post("/api/no-contactar", json={"valor": "12345"}).status_code == 422


# ------------------------------------------------------------------ Excel
def test_exportar_excel(api, falso_google):
    configura(api)
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    r = api.get("/api/exportar.xlsx")
    assert r.status_code == 200
    h = load_workbook(io.BytesIO(r.content)).active
    assert h["A1"].value == "Negocio" and h.max_row == 4
    assert h["F2"].value == "287 100 0001"


# ------------------------------------------------------------------ cuando contestan (v1.1)
def test_fila_de_los_que_contestaron(api, falso_google):
    configura(api, mi_video="https://youtu.be/abc123")
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    t = api.get("/api/fila").json()["tarjetas"][0]
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "whatsapp_enviado"})
    assert api.get("/api/fila", params={"modo": "respuesta"}).json()["pendientes"] == 0
    api.patch(f"/api/prospectos/{t['id']}", json={"estado": "respondio"})
    r = api.get("/api/fila", params={"modo": "respuesta"}).json()
    assert r["pendientes"] == 1 and r["tiene_video"]
    msj = r["tarjetas"][0]["mensaje"]
    assert "https://youtu.be/abc123" in msj and "Negocio 1" in msj
    assert api.get(f"/api/prospectos/{t['id']}").json()["canal_mensaje"] == "respuesta"
    assert api.get("/api/resumen").json()["contestaron_sin_video"] == 1
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "respuesta_enviada"})
    assert api.get("/api/fila", params={"modo": "respuesta"}).json()["pendientes"] == 0
    assert api.get("/api/prospectos/" + t["id"]).json()["estado"] == "respondio"


def test_enlace_de_video_valido_y_frase_en_correo(api):
    assert api.put("/api/ajustes", json={"mi_video": "mi video"}).status_code == 422
    api.put("/api/ajustes", json={"mi_video": "https://drive.google.com/x"})
    correo = next(p for p in api.get("/api/plantillas").json() if p["canal"] == "correo")
    v = api.post("/api/plantillas/vista", json={"cuerpo": correo["cuerpo"]}).json()["texto"]
    assert "video de 1 minuto donde le explico cómo funciona: https://drive.google.com/x" in v
    api.put("/api/ajustes", json={"mi_video": ""})
    v = api.post("/api/plantillas/vista", json={"cuerpo": correo["cuerpo"]}).json()["texto"]
    assert "video" not in v and "\n\n\n" not in v


# ------------------------------------------------------------------ archivados (v1.2)
def _contacta_dos_veces(api, pid):
    for _ in range(3):
        api.post(f"/api/prospectos/{pid}/accion", json={"accion": "whatsapp_enviado"})
        with bd().tx() as c:
            c.ejecuta("UPDATE prospectos SET ultimo_contacto = '2020-01-01T10:00:00' WHERE id = ?", (pid,))


def test_los_que_no_contestan_se_archivan_solos(api, falso_google):
    configura(api)
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    t = api.get("/api/fila").json()["tarjetas"][0]
    _contacta_dos_veces(api, t["id"])
    activos = api.get("/api/prospectos").json()
    assert t["id"] not in [p["id"] for p in activos["prospectos"]] and activos["archivados"] == 1
    arch = api.get("/api/prospectos?vista=archivados").json()["prospectos"]
    assert [(p["id"], p["estado"]) for p in arch] == [(t["id"], "sin_respuesta")]
    assert api.get("/api/fila", params={"modo": "seguimiento"}).json()["pendientes"] == 0
    # Si contesta tarde, se le encuentra igual
    tarde = api.get("/api/prospectos", params={"estado": "contactado,sin_respuesta", "q": "Negocio 1"}).json()
    assert tarde["total"] == 1
    # Una nueva búsqueda no lo regresa a la fila
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    assert all(x["id"] != t["id"] for x in api.get("/api/fila").json()["tarjetas"])


def test_archivar_a_mano_y_reactivar(api, falso_google):
    configura(api)
    api.post("/api/buscar", json={"giro": "restaurantes", "ciudad": "Tuxtepec", "fuente": "google"})
    t = api.get("/api/fila").json()["tarjetas"][0]
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "whatsapp_enviado"})
    r = api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "no_contesto"}).json()
    assert r["estado"] == "sin_respuesta"
    api.patch(f"/api/prospectos/{t['id']}", json={"estado": "no_interesado"})
    assert api.get("/api/prospectos").json()["archivados"] == 1
    r = api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "reactivar"}).json()
    assert r["estado"] == "nuevo" and r["intentos"] == 0
    assert api.get("/api/fila").json()["tarjetas"][0]["id"] == t["id"]
    api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "no_contactar"})
    assert api.post(f"/api/prospectos/{t['id']}/accion", json={"accion": "reactivar"}).status_code == 400
