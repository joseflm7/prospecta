import datetime as dt
import json

import pytest

from app.analisis import analiza, enlace_whatsapp, sin_web_real, telefono_mx, une
from app.mensajes import rellena, saludo, variables


@pytest.mark.parametrize("entrada, esperado", [
    ("287 123 4567", "2871234567"),
    ("+52 1 287 123 4567", "2871234567"),
    ("+52 (287) 123-45-67", "2871234567"),
    ("044 287 123 4567", "2871234567"),
    ("01 287 123 4567", "2871234567"),
    ("0052 2871234567", "2871234567"),
    ("123 4567", ""),                              # incompleto
    ("0123456789", ""),                            # no puede empezar con 0
    ("", ""),
    (None, ""),
    ("287 123; 287 555 1234", "2875551234"),       # varios: toma el primero válido
    ("287 111 2222 / 287 333 4444", "2871112222"),
])
def test_telefonos(entrada, esperado):
    assert telefono_mx(entrada) == esperado


def test_enlace_whatsapp_codifica_el_texto():
    url = enlace_whatsapp("2871234567", "Hola, ¿qué tal? & más")
    assert url.startswith("https://wa.me/522871234567?text=")
    assert " " not in url and "&" not in url.split("?text=")[1]


def test_redes_sociales_no_cuentan_como_pagina():
    assert sin_web_real("https://www.facebook.com/minegocio")
    assert sin_web_real("instagram.com/x")
    assert not sin_web_real("https://minegocio.mx")


def test_analisis_solo_cuenta_lo_que_la_fuente_informa():
    # Sin datos de fotos ni reseñas (clave demo u OpenStreetMap): no se asume que falten
    faltan, puntos = analiza({"sitio_web": "", "num_fotos": None, "num_resenas": None, "tiene_horario": None})
    assert [f["clave"] for f in faltan] == ["sin_web"]
    assert puntos == 35


def test_analisis_completo_ordena_por_importancia():
    faltan, puntos = analiza({"sitio_web": "https://facebook.com/x", "num_fotos": 2, "num_resenas": 4,
                              "calificacion": 3.5, "tiene_horario": 0})
    claves = [f["clave"] for f in faltan]
    assert claves == ["web_red_social", "pocas_fotos", "pocas_resenas", "calificacion_baja", "sin_horario"]
    assert puntos == min(100, 25 + 18 + 15 + 8 + 8)


def test_perfil_completo_tiene_puntaje_cero():
    faltan, puntos = analiza({"sitio_web": "https://x.mx", "num_fotos": 40, "num_resenas": 120,
                              "calificacion": 4.7, "tiene_horario": 1})
    assert faltan == [] and puntos == 0


def test_une():
    assert une([]) == "" and une(["a"]) == "a" and une(["a", "b"]) == "a y b" and une(["a", "b", "c"]) == "a, b y c"


def test_saludo_por_hora():
    assert saludo(dt.datetime(2026, 1, 1, 9)) == "Buenos días"
    assert saludo(dt.datetime(2026, 1, 1, 15)) == "Buenas tardes"
    assert saludo(dt.datetime(2026, 1, 1, 21)) == "Buenas noches"


def test_plantilla_con_variables_y_errores():
    p = {"id": "1", "nombre": "Taquería Paco", "fuente": "google", "ciudad": "Tuxtepec",
         "faltantes": json.dumps([{"texto": "no aparece una página web del negocio"},
                                  {"texto": "el perfil tiene pocas reseñas (3)"}])}
    v = variables(p, {"mi_nombre": "José", "mi_negocio": ""}, dt.datetime(2026, 1, 1, 10))
    texto = rellena("{saludo}. Soy {mi_nombre}{de_mi_negocio}. En {donde} noté que {observaciones}. {desconocida}", v)
    assert texto == ("Buenos días. Soy José. En Google Maps noté que no aparece una página web del negocio y el "
                     "perfil tiene pocas reseñas (3). {desconocida}")
    assert rellena("Llave suelta { aquí", v) == "Llave suelta { aquí"


def test_consultas_overpass():
    from app.fuentes import osm
    q = osm._consulta('area(id:3602416343)->.a;', osm._filtros("taquerías"))
    assert q == ('[out:json][timeout:90];area(id:3602416343)->.a;(nwr(area.a)[amenity~"^(restaurant|fast_food)$"]'
                 '[cuisine~"taco|mexican"][name];);out tags center 600;')
    libre = osm._consulta("around:6000,18.1,-96.1", osm._filtros('Talleres "de" costura (y más)'))
    assert 'nwr(around:6000,18.1,-96.1)[name~"talleres de costura y más",i]' in libre
    assert '[name~"taller",i]' in osm._consulta("x", osm._filtros("talleres"))
    assert '[name~"tortería",i]' in osm._consulta("x", osm._filtros("torterías"))
