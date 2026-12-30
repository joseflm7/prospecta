"""Teléfonos de México, detección de lo que le falta a cada perfil y puntaje de oportunidad."""
from __future__ import annotations

import re
from urllib.parse import quote

_NO_DIGITOS = re.compile(r"\D")
_SEPARADORES = re.compile(r"[;,/|]| y | o |\n")


def telefono_mx(texto: str | None) -> str:
    """Devuelve el número de 10 dígitos (sin lada internacional) o '' si no hay uno válido.

    Acepta formatos como '+52 1 287 123 4567', '(287) 123-45-67', '044 287...', '01 287...'.
    Si el texto trae varios números, usa el primero válido.
    """
    if not texto:
        return ""
    for parte in _SEPARADORES.split(str(texto)):
        d = _NO_DIGITOS.sub("", parte)
        if d.startswith("00"):
            d = d[2:]
        if len(d) == 13 and d.startswith("521"):
            d = d[3:]
        elif len(d) == 12 and d.startswith("52"):
            d = d[2:]
        elif len(d) == 13 and d[:3] in ("044", "045"):
            d = d[3:]
        elif len(d) == 12 and d.startswith("01"):
            d = d[2:]
        if len(d) == 10 and d[0] not in "01":
            return d
    return ""


def telefono_bonito(t: str) -> str:
    return f"{t[:3]} {t[3:6]} {t[6:]}" if len(t) == 10 else t


def enlace_whatsapp(telefono: str, texto: str = "") -> str:
    url = f"https://wa.me/52{telefono}"
    return f"{url}?text={quote(texto)}" if texto else url


def sin_web_real(sitio: str) -> bool:
    """Una página de Facebook o Instagram no cuenta como página web propia."""
    if not sitio:
        return True
    s = sitio.lower()
    return any(red in s for red in ("facebook.com", "fb.com", "instagram.com", "wa.me", "whatsapp.com",
                                     "linktr.ee", "tiktok.com"))


def analiza(p: dict) -> tuple[list[dict], int]:
    """Lista de lo que le falta al perfil (de lo más a lo menos importante) y puntaje de 0 a 100.

    Solo se cuenta lo que la fuente informa: si un dato no viene (por ejemplo, las fotos con la clave demo),
    no se asume que falte.
    """
    faltan: list[dict] = []
    puntos = 0
    sitio = p.get("sitio_web") or ""
    if not sitio:
        faltan.append({"clave": "sin_web", "texto": "no aparece una página web del negocio", "peso": 35})
    elif sin_web_real(sitio):
        faltan.append({"clave": "web_red_social", "texto": "su página en internet es solo una red social", "peso": 25})

    fotos = p.get("num_fotos")
    if fotos is not None:
        if fotos == 0:
            faltan.append({"clave": "sin_fotos", "texto": "el perfil no tiene fotos", "peso": 25})
        elif fotos < 5:
            faltan.append({"clave": "pocas_fotos", "texto": f"el perfil tiene muy pocas fotos ({fotos})", "peso": 18})
        elif fotos < 10:
            faltan.append({"clave": "pocas_fotos", "texto": f"el perfil tiene pocas fotos ({fotos})", "peso": 8})

    resenas = p.get("num_resenas")
    if resenas is not None:
        if resenas == 0:
            faltan.append({"clave": "sin_resenas", "texto": "el perfil todavía no tiene reseñas", "peso": 20})
        elif resenas < 10:
            faltan.append({"clave": "pocas_resenas", "texto": f"el perfil tiene pocas reseñas ({resenas})", "peso": 15})
        elif resenas < 30:
            faltan.append({"clave": "pocas_resenas", "texto": f"el perfil podría tener más reseñas ({resenas})",
                           "peso": 6})

    cal = p.get("calificacion")
    if cal is not None and resenas and cal < 4.0:
        faltan.append({"clave": "calificacion_baja", "texto": f"la calificación está en {cal:.1f}", "peso": 8})

    if p.get("tiene_horario") == 0:
        faltan.append({"clave": "sin_horario", "texto": "el perfil no tiene horario publicado", "peso": 8})

    faltan.sort(key=lambda f: -f["peso"])
    puntos = min(100, sum(f["peso"] for f in faltan))
    return faltan, puntos


def une(textos: list[str]) -> str:
    """['a', 'b', 'c'] → 'a, b y c'."""
    if not textos:
        return ""
    if len(textos) == 1:
        return textos[0]
    return ", ".join(textos[:-1]) + " y " + textos[-1]
