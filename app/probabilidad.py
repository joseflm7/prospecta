"""Qué tan probable es que un negocio conteste, aprendido de tus propios resultados.

Se agrupa a los negocios que ya contactaste por giro, ciudad, tamaño (número de reseñas) y si tienen página web,
y se compara la tasa de respuesta de cada grupo con tu tasa general. Los grupos con pocos contactos se acercan a
la tasa general (suavizado), para que dos o tres casos no cambien demasiado el resultado.

No es una predicción exacta: es una forma ordenada de escribirle primero a los que se parecen a los que sí te
contestaron. Mejora sola conforme marcas quién respondió.
"""
from __future__ import annotations

import unicodedata

from .analisis import sin_web_real
from .db import Con

SUAVIZADO = 8                 # contactos "imaginarios" con la tasa general que se suman a cada grupo
BASE_SIN_DATOS = 0.05         # tasa supuesta mientras no hay suficientes contactos
MINIMO_CONFIABLE = 15         # contactos a partir de los que se muestran porcentajes
RESPONDIERON = ("respondio", "interesado", "cliente", "no_interesado")
INTERESADOS = ("interesado", "cliente")
FACTORES = ("giro", "ciudad", "tamano", "web")
NOMBRE_FACTOR = {"giro": "Giro", "ciudad": "Ciudad", "tamano": "Tamaño", "web": "Página web"}

# Giros parecidos: si uno contesta bien, conviene buscar los de su mismo grupo
GRUPOS = {
    "energía y construcción": ["paneles solares", "energía solar", "calentadores solares", "electricistas",
                               "aire acondicionado", "constructoras", "arquitectos", "impermeabilizantes",
                               "materiales para construcción", "herrerías", "carpinterías", "vidrierías",
                               "plomeros", "pisos y azulejos", "ferreterías"],
    "salud": ["dentistas", "consultorios médicos", "ópticas", "laboratorios clínicos", "fisioterapeutas",
              "psicólogos", "nutriólogos", "veterinarias", "farmacias"],
    "belleza y deporte": ["estéticas y barberías", "spas", "uñas", "gimnasios", "estudios de yoga", "tatuajes"],
    "comida": ["restaurantes", "taquerías", "cafeterías", "panaderías y pastelerías", "bares", "pizzerías",
               "banquetes", "mariscos"],
    "automotriz": ["talleres mecánicos", "refaccionarias", "llanteras", "autolavados", "agencias de autos",
                   "hojalatería y pintura"],
    "educación": ["escuelas particulares", "guarderías", "escuelas de idiomas", "academias de baile",
                  "escuelas de manejo"],
    "servicios profesionales": ["despachos de abogados y contadores", "notarías", "agencias de seguros",
                                "inmobiliarias", "agencias de viajes", "fotógrafos", "imprentas",
                                "salones de eventos"],
    "comercio": ["tiendas de ropa", "zapaterías", "mueblerías", "papelerías", "florerías", "joyerías",
                 "tiendas de celulares", "abarrotes"],
}
# Palabras con las que se reconoce a qué grupo pertenece un giro (como lo escribe Google o como lo buscaste)
CLAVES = {
    "energía y construcción": ["solar", "electric", "constru", "arquitect", "impermeab", "herrer", "carpinter", "vidri",
                               "plomer", "piso", "ferret", "aire acondicionado", "climas", "material"],
    "salud": ["dent", "medic", "clinic", "doctor", "optic", "laborator", "fisio", "psicolog", "nutri", "veterin",
              "farmac", "hospital"],
    "belleza y deporte": ["estetic", "barber", "salon de belleza", "spa", "unas", "gimnasio", "gym", "yoga", "tatuaj",
                          "fitness", "crossfit"],
    "comida": ["restaur", "taque", "cafe", "panad", "pastel", "bar", "pizz", "banquet", "marisc", "comida"],
    "automotriz": ["taller", "mecanic", "refaccion", "llant", "autolav", "auto", "hojalat"],
    "educación": ["escuela", "colegio", "guarder", "idioma", "academia", "manejo", "kinder"],
    "servicios profesionales": ["abogad", "contad", "notari", "seguro", "inmobil", "viaje", "fotograf", "imprent",
                                "evento"],
    "comercio": ["ropa", "zapat", "muebl", "papeler", "flor", "joyer", "celular", "abarrot", "tienda"],
}


def grupo_de(giro: str | None) -> str:
    g = plano(giro)
    for grupo, claves in CLAVES.items():
        if any(k in g for k in claves):
            return grupo
    return ""


def plano(texto: str | None) -> str:
    t = unicodedata.normalize("NFD", (texto or "").strip().lower())
    return "".join(ch for ch in t if unicodedata.category(ch) != "Mn")


def tamano(num_resenas) -> str:
    if num_resenas is None:
        return "sin dato"
    if num_resenas < 10:
        return "chico (menos de 10 reseñas)"
    if num_resenas < 100:
        return "mediano (10 a 99 reseñas)"
    return "grande (100 reseñas o más)"


def web(sitio: str | None) -> str:
    if not sitio:
        return "sin página"
    return "solo red social" if sin_web_real(sitio) else "con página propia"


def rasgos(p: dict) -> dict[str, str]:
    return {"giro": plano(p.get("giro")) or "sin giro", "ciudad": plano(p.get("ciudad")) or "sin ciudad",
            "tamano": tamano(p.get("num_resenas")), "web": web(p.get("sitio_web"))}


def _contactados(c: Con) -> list[dict]:
    """Negocios a los que ya les escribiste (por WhatsApp o correo) y si contestaron."""
    filas = c.todos(
        "SELECT p.id, p.giro, p.ciudad, p.num_resenas, p.sitio_web, p.estado FROM prospectos p "
        "WHERE p.intentos > 0 OR EXISTS (SELECT 1 FROM actividad a WHERE a.prospecto_id = p.id "
        "AND a.tipo IN ('whatsapp_enviado', 'correo_enviado'))")
    for f in filas:
        f["respondio"] = f["estado"] in RESPONDIERON or f["estado"] == "no_contactar"
        f["interesado"] = f["estado"] in INTERESADOS
    return filas


def modelo(c: Con) -> dict:
    filas = _contactados(c)
    n = len(filas)
    r = sum(f["respondio"] for f in filas)
    base = (r + SUAVIZADO * BASE_SIN_DATOS) / (n + SUAVIZADO) if n else BASE_SIN_DATOS
    grupos: dict[tuple[str, str], list[int]] = {}
    for f in filas:
        for k, v in rasgos(f).items():
            g = grupos.setdefault((k, v), [0, 0])
            g[0] += 1
            g[1] += f["respondio"]
    return {"n": n, "respondieron": r, "base": base, "grupos": grupos}


def tasa_grupo(m: dict, factor: str, valor: str) -> float:
    n, r = m["grupos"].get((factor, valor), (0, 0))
    return (r + SUAVIZADO * m["base"]) / (n + SUAVIZADO)


def estima(p: dict, m: dict) -> dict:
    """Probabilidad estimada de que conteste y su nivel (alta, media o baja)."""
    prob = m["base"]
    motivos = []
    for k, v in rasgos(p).items():
        tasa = tasa_grupo(m, k, v)
        efecto = tasa / m["base"]
        prob *= efecto
        n = m["grupos"].get((k, v), (0, 0))[0]
        if n >= 3 and (efecto >= 1.25 or efecto <= 0.8):
            motivos.append({"factor": NOMBRE_FACTOR[k], "valor": v, "sube": efecto > 1})
    prob = max(0.005, min(0.9, prob))
    if m["n"] < MINIMO_CONFIABLE:
        nivel = "sin datos"
    elif prob >= m["base"] * 1.4:
        nivel = "alta"
    elif prob <= m["base"] * 0.7:
        nivel = "baja"
    else:
        nivel = "media"
    return {"prob": round(prob, 4), "nivel": nivel, "motivos": motivos}


def agrega(filas: list[dict], m: dict) -> list[dict]:
    for f in filas:
        e = estima(f, m)
        f["prob"], f["nivel_prob"], f["motivos_prob"] = e["prob"], e["nivel"], e["motivos"]
    return filas


def _plantilla_primer_mensaje(c: Con) -> dict[str, str]:
    """Qué plantilla se usó en el primer WhatsApp de cada negocio (desde la versión 1.5 se registra)."""
    out: dict[str, str] = {}
    for f in c.todos("SELECT prospecto_id, detalle FROM actividad WHERE tipo = 'whatsapp_enviado' ORDER BY creada"):
        if f["prospecto_id"] in out:
            continue
        partes = (f["detalle"] or "").split(" · plantilla ", 1)
        out[f["prospecto_id"]] = partes[1] if len(partes) == 2 else ""
    return out


def _tabla(filas: list[dict], clave, minimo: int = 1) -> list[dict]:
    t: dict[str, dict] = {}
    for f in filas:
        k = clave(f)
        if not k:
            continue
        g = t.setdefault(k, {"nombre": k, "contactados": 0, "respondieron": 0, "interesados": 0})
        g["contactados"] += 1
        g["respondieron"] += f["respondio"]
        g["interesados"] += f["interesado"]
    out = []
    for g in t.values():
        if g["contactados"] < minimo:
            continue
        g["tasa"] = round(100 * g["respondieron"] / g["contactados"])
        g["tasa_interes"] = round(100 * g["interesados"] / g["contactados"])
        out.append(g)
    return sorted(out, key=lambda g: (-g["interesados"], -g["tasa"], -g["contactados"]))


def _busquedas_hechas(c: Con) -> set[str]:
    return {plano(f["giro"]) for f in c.todos("SELECT DISTINCT giro FROM busquedas")}


def sugerencias(c: Con, giros: list[dict], m: dict) -> list[dict]:
    """Giros que conviene buscar: los del mismo grupo que los que mejor te contestan."""
    hechas = _busquedas_hechas(c) | {plano(g["nombre"]) for g in giros}
    buenos = [g for g in giros if g["interesados"] > 0 or (g["contactados"] >= 3 and g["respondieron"] / g["contactados"]
                                                           >= 1.3 * m["base"])]
    out, vistos = [], set()
    for g in buenos[:4]:
        grupo = grupo_de(g["nombre"])
        if not grupo or grupo in vistos:
            continue
        vistos.add(grupo)
        otros = [x for x in GRUPOS[grupo] if plano(x) not in hechas][:6]
        if otros:
            out.append({"porque": g["nombre"], "grupo": grupo, "giros": otros})
    return out


def aprendizaje(c: Con) -> dict:
    filas = _contactados(c)
    m = modelo(c)
    plantillas = _plantilla_primer_mensaje(c)
    for f in filas:
        f["plantilla"] = plantillas.get(f["id"], "")
        f.update({f"r_{k}": v for k, v in rasgos(f).items()})
    giros = _tabla(filas, lambda f: (f["giro"] or "sin giro").strip())
    return {
        "contactados": m["n"], "respondieron": m["respondieron"],
        "interesados": sum(f["interesado"] for f in filas),
        "tasa": round(100 * m["respondieron"] / m["n"]) if m["n"] else None,
        "confiable": m["n"] >= MINIMO_CONFIABLE,
        "giros": giros,
        "ciudades": _tabla(filas, lambda f: (f["ciudad"] or "").strip()),
        "tamanos": _tabla(filas, lambda f: f["r_tamano"]),
        "web": _tabla(filas, lambda f: f["r_web"]),
        "plantillas": _tabla(filas, lambda f: f["plantilla"]),
        "sugerencias": sugerencias(c, giros, m),
    }

