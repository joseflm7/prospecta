"""Visitas de las páginas de tus clientes con Cloudflare Web Analytics (gratis, sin cookies).

Cada página lleva el código de Cloudflare; Prospecta lee las cifras con un token de solo lectura.
"""
from __future__ import annotations

import datetime as dt
import json
from collections import defaultdict

import httpx

from .db import Con, ahora
from .fuentes import ErrorFuente, cliente

API = "https://api.cloudflare.com/client/v4"

CONSULTA = """
query ($cuenta: string!, $sitio: string!, $desde: Date!, $hasta: Date!) {
  viewer {
    accounts(filter: {accountTag: $cuenta}) {
      dias: rumPageloadEventsAdaptiveGroups(limit: 400, orderBy: [date_ASC],
            filter: {siteTag: $sitio, date_geq: $desde, date_leq: $hasta}) {
        count %(suma)s dimensions { date }
      }
      paginas: rumPageloadEventsAdaptiveGroups(limit: 10, orderBy: [count_DESC],
            filter: {siteTag: $sitio, date_geq: $desde, date_leq: $hasta}) {
        count dimensions { requestPath }
      }
      origenes: rumPageloadEventsAdaptiveGroups(limit: 25, orderBy: [count_DESC],
            filter: {siteTag: $sitio, date_geq: $desde, date_leq: $hasta}) {
        count dimensions { refererHost }
      }
      dispositivos: rumPageloadEventsAdaptiveGroups(limit: 5, orderBy: [count_DESC],
            filter: {siteTag: $sitio, date_geq: $desde, date_leq: $hasta}) {
        count dimensions { deviceType }
      }
      paises: rumPageloadEventsAdaptiveGroups(limit: 5, orderBy: [count_DESC],
            filter: {siteTag: $sitio, date_geq: $desde, date_leq: $hasta}) {
        count dimensions { countryName }
      }
    }
  }
}
"""

DISPOSITIVOS = {"mobile": "Celular", "desktop": "Computadora", "tablet": "Tableta"}
PAISES = {"Mexico": "México", "United States": "Estados Unidos"}


def _cabeceras(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _falla(r: httpx.Response) -> ErrorFuente:
    if r.status_code in (401, 403):
        return ErrorFuente("Cloudflare rechazó el token. Revisa en Ajustes que esté bien copiado y que tenga los "
                           "permisos \"Account Analytics: Read\" y \"Account Settings: Read\".")
    if r.status_code == 429:
        return ErrorFuente("Cloudflare pidió esperar un momento. Intenta de nuevo en un minuto.")
    return ErrorFuente(f"Cloudflare respondió con un error ({r.status_code}).")


def sitios(cuenta: str, token: str, transporte: httpx.BaseTransport | None = None) -> list[dict]:
    """Las páginas registradas en Web Analytics: [{sitio, host, token_sitio}]."""
    if not cuenta or not token:
        raise ErrorFuente("Escribe tu ID de cuenta y tu token de Cloudflare en Ajustes.")
    with cliente(transporte, timeout=30) as http:
        r = http.get(f"{API}/accounts/{cuenta}/rum/site_info/list", params={"per_page": 100},
                     headers=_cabeceras(token))
    if r.status_code != 200:
        raise _falla(r)
    datos = r.json()
    if not datos.get("success", True):
        raise ErrorFuente("Cloudflare no aceptó la consulta: " + "; ".join(e.get("message", "") for e in datos.get("errors", [])))
    return [{"sitio": s.get("site_tag", ""), "host": (s.get("host") or (s.get("ruleset") or {}).get("zone_name") or ""),
             "token_sitio": s.get("site_token", "")} for s in datos.get("result") or []]


def origen(host: str | None) -> str:
    h = (host or "").lower().removeprefix("www.")
    if not h:
        return "Directo o WhatsApp"
    for clave, nombre in (("google", "Google"), ("facebook", "Facebook"), ("fb.", "Facebook"), ("instagram", "Instagram"),
                          ("whatsapp", "WhatsApp"), ("wa.me", "WhatsApp"), ("tiktok", "TikTok"), ("bing", "Bing"),
                          ("youtube", "YouTube"), ("t.co", "X (Twitter)"), ("x.com", "X (Twitter)")):
        if clave in h:
            return nombre
    return h


def consulta(cuenta: str, token: str, sitio: str, desde: dt.date, hasta: dt.date,
             transporte: httpx.BaseTransport | None = None) -> dict:
    variables = {"cuenta": cuenta, "sitio": sitio, "desde": desde.isoformat(), "hasta": hasta.isoformat()}
    with cliente(transporte, timeout=40) as http:
        for suma in ("sum { visits }", ""):           # si la cuenta no expone "visits", se cuentan solo vistas
            r = http.post(f"{API}/graphql", headers=_cabeceras(token),
                          json={"query": CONSULTA % {"suma": suma}, "variables": variables})
            if r.status_code != 200:
                raise _falla(r)
            datos = r.json()
            errores = datos.get("errors") or []
            if errores and suma and any("visits" in (e.get("message") or "") for e in errores):
                continue
            if errores:
                raise ErrorFuente("Cloudflare no aceptó la consulta: " + "; ".join(e.get("message", "") for e in errores)[:300])
            break
    cuentas = ((datos.get("data") or {}).get("viewer") or {}).get("accounts") or []
    if not cuentas:
        raise ErrorFuente("No encontré esa cuenta de Cloudflare. Revisa el ID de cuenta en Ajustes.")
    a = cuentas[0]

    dias = [{"fecha": g["dimensions"]["date"], "vistas": g.get("count", 0),
             "visitas": (g.get("sum") or {}).get("visits", g.get("count", 0))} for g in a.get("dias") or []]
    origenes: dict[str, int] = defaultdict(int)
    for g in a.get("origenes") or []:
        origenes[origen(g["dimensions"].get("refererHost"))] += g.get("count", 0)
    return {
        "dias": dias,
        "paginas": [{"nombre": g["dimensions"].get("requestPath") or "/", "vistas": g.get("count", 0)}
                    for g in a.get("paginas") or []],
        "origenes": sorted(({"nombre": k, "vistas": v} for k, v in origenes.items()), key=lambda x: -x["vistas"])[:6],
        "dispositivos": [{"nombre": DISPOSITIVOS.get((g["dimensions"].get("deviceType") or "").lower(),
                                                     g["dimensions"].get("deviceType") or "Otro"), "vistas": g.get("count", 0)}
                         for g in a.get("dispositivos") or []],
        "paises": [{"nombre": PAISES.get(g["dimensions"].get("countryName") or "", g["dimensions"].get("countryName") or "?"),
                    "vistas": g.get("count", 0)} for g in a.get("paises") or []],
    }


def guarda(c: Con, proyecto_id: str, datos: dict) -> None:
    for d in datos["dias"]:
        c.ejecuta("INSERT INTO visitas (proyecto_id, fecha, vistas, visitas) VALUES (?, ?, ?, ?) "
                  "ON CONFLICT (proyecto_id, fecha) DO UPDATE SET vistas = excluded.vistas, visitas = excluded.visitas",
                  (proyecto_id, d["fecha"], d["vistas"], d["visitas"]))
    detalle = {k: datos[k] for k in ("paginas", "origenes", "dispositivos", "paises")}
    c.ejecuta("INSERT INTO visitas_detalle (proyecto_id, datos, actualizado) VALUES (?, ?, ?) "
              "ON CONFLICT (proyecto_id) DO UPDATE SET datos = excluded.datos, actualizado = excluded.actualizado",
              (proyecto_id, json.dumps(detalle, ensure_ascii=False), ahora()))


def codigo(token_sitio: str) -> str:
    """El código que se pega antes de </body> en la página del cliente."""
    return ("<script defer src=\"https://static.cloudflareinsights.com/beacon.min.js\" "
            f"data-cf-beacon='{{\"token\": \"{token_sitio}\"}}'></script>")


def reporte(cliente_: str, url: str, dias: list[dict], detalle: dict, hoy: dt.date) -> str:
    """Resumen de 30 días listo para mandar al cliente por WhatsApp."""
    desde = (hoy - dt.timedelta(days=29)).isoformat()
    ult = [d for d in dias if d["fecha"] >= desde]
    vistas = sum(d["vistas"] for d in ult)
    visitas = sum(d["visitas"] for d in ult)
    if not ult or vistas == 0:
        return (f"Hola, le comparto el reporte de su página {url}: en los últimos 30 días todavía no registra visitas. "
                "Si quiere, le ayudo a compartirla en sus redes y en su perfil de Google.")
    mejor = max(ult, key=lambda d: d["vistas"])
    lineas = [f"Hola, le comparto el reporte de su página de los últimos 30 días ({url}):", "",
              f"• {visitas:,} visitas y {vistas:,} páginas vistas",
              f"• Su mejor día: {_fecha_larga(mejor['fecha'])} con {mejor['vistas']:,} vistas"]
    total_disp = sum(x["vistas"] for x in detalle.get("dispositivos", [])) or 0
    cel = next((x["vistas"] for x in detalle.get("dispositivos", []) if x["nombre"] == "Celular"), 0)
    if total_disp:
        lineas.append(f"• {round(cel * 100 / total_disp)}% la vio desde el celular")
    if detalle.get("origenes"):
        o = detalle["origenes"][0]
        lineas.append(f"• Llegaron sobre todo desde: {o['nombre']}")
    lineas += ["", "Cualquier cambio que quiera hacerle a su página, con gusto lo vemos."]
    return "\n".join(lineas)


MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def _fecha_larga(iso: str) -> str:
    f = dt.date.fromisoformat(iso)
    return f"{f.day} de {MESES[f.month - 1]}"
