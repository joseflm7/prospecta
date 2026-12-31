"""Proyectos: las páginas que haces para tus clientes, con etapas, pagos, pendientes y visitas."""
from __future__ import annotations

import datetime as dt
import json

from . import prospectos as P
from .analisis import telefono_mx
from .db import Con, ahora, hoy, nuevo_id

ETAPAS = ("propuesta", "aceptado", "en_desarrollo", "revision", "publicado", "cancelado")
ACTIVAS = ("propuesta", "aceptado", "en_desarrollo", "revision")
PENDIENTES_INICIALES = [
    "Cobrar anticipo (50%)", "Recibir logo", "Recibir fotos y videos", "Confirmar horario completo",
    "Confirmar servicios y precios", "Primera versión lista", "Ronda de cambios 1", "Ronda de cambios 2",
    "Comprar o conectar el dominio", "Publicar la página", "Agregar código de estadísticas", "QR de reseñas impreso",
    "Revisar y completar el perfil de Google", "Cobrar liquidación (50%)",
]
CAMPOS = ("cliente", "contacto", "telefono", "servicio", "etapa", "precio", "url_muestra", "url_publica", "dominio",
          "dominio_vence", "entrega", "soporte_hasta", "proxima_accion", "proxima_fecha", "cf_sitio", "notas")


def _dias_hasta(fecha: str | None, hoy_: dt.date) -> int | None:
    return (dt.date.fromisoformat(fecha) - hoy_).days if fecha else None


def presenta(c: Con, p: dict) -> dict:
    p = dict(p)
    hoy_ = dt.date.fromisoformat(hoy())
    p["pagado"] = c.valor("SELECT COALESCE(SUM(monto), 0) FROM pagos WHERE proyecto_id = ?", (p["id"],)) or 0
    p["saldo"] = max(0.0, (p["precio"] or 0) - p["pagado"])
    tot = c.uno("SELECT COUNT(*) total, COALESCE(SUM(hecho), 0) hechos FROM pendientes WHERE proyecto_id = ?", (p["id"],))
    p["pendientes_total"], p["pendientes_hechos"] = tot["total"], tot["hechos"]
    desde = (hoy_ - dt.timedelta(days=29)).isoformat()
    p["visitas_30"] = c.valor("SELECT COALESCE(SUM(visitas), 0) FROM visitas WHERE proyecto_id = ? AND fecha >= ?",
                              (p["id"], desde)) or 0
    alertas = []
    d = _dias_hasta(p["proxima_fecha"], hoy_)
    if d is not None and d <= 0 and p["etapa"] not in ("cancelado",):
        alertas.append(f"Toca: {p['proxima_accion'] or 'dar seguimiento'}" + (" (vencido)" if d < 0 else " (hoy)"))
    d = _dias_hasta(p["dominio_vence"], hoy_)
    if d is not None and d <= 30:
        alertas.append("El dominio ya venció" if d < 0 else f"El dominio vence en {d} días")
    d = _dias_hasta(p["soporte_hasta"], hoy_)
    if d is not None and 0 <= d <= 7:
        alertas.append(f"El soporte termina en {d} días: ofrécele mantenimiento mensual")
    if p["etapa"] == "publicado" and p["saldo"] > 0:
        alertas.append("Publicado con saldo pendiente")
    p["alertas"] = alertas
    return p


def crea(c: Con, datos: dict, prospecto_id: str | None = None) -> dict:
    momento = ahora()
    base = {"cliente": "", "contacto": "", "telefono": "", "servicio": "Página web + sistema de reseñas",
            "etapa": "propuesta", "precio": 0}
    if prospecto_id:
        pr = c.uno("SELECT * FROM prospectos WHERE id = ?", (prospecto_id,))
        if not pr:
            raise KeyError(prospecto_id)
        ya = c.valor("SELECT id FROM proyectos WHERE prospecto_id = ? AND etapa <> 'cancelado'", (prospecto_id,))
        if ya:
            raise ValueError(ya)
        base.update({"cliente": pr["nombre"], "telefono": pr["telefono"]})
        if pr["estado"] not in ("cliente", "interesado"):
            P.cambia(c, prospecto_id, "interesado")
    base.update({k: v for k, v in datos.items() if k in CAMPOS and v is not None})
    if not str(base.get("cliente", "")).strip():
        raise ValueError("cliente")
    base["telefono"] = telefono_mx(base.get("telefono")) or str(base.get("telefono") or "")
    pid = nuevo_id()
    campos = {**base, "id": pid, "prospecto_id": prospecto_id, "creado": momento, "actualizado": momento}
    c.ejecuta(f"INSERT INTO proyectos ({', '.join(campos)}) VALUES ({', '.join('?' * len(campos))})", list(campos.values()))
    for i, t in enumerate(PENDIENTES_INICIALES):
        c.ejecuta("INSERT INTO pendientes (id, proyecto_id, texto, orden) VALUES (?, ?, ?, ?)", (nuevo_id(), pid, t, i))
    if prospecto_id:
        P.registra(c, prospecto_id, "estado", "Se creó un proyecto")
        _sincroniza_prospecto(c, pid)
    return detalle(c, pid)


def _sincroniza_prospecto(c: Con, pid: str) -> None:
    p = c.uno("SELECT prospecto_id, etapa FROM proyectos WHERE id = ?", (pid,))
    if p and p["prospecto_id"] and p["etapa"] in ("aceptado", "en_desarrollo", "revision", "publicado"):
        pr = c.uno("SELECT estado FROM prospectos WHERE id = ?", (p["prospecto_id"],))
        if pr and pr["estado"] != "cliente":
            P.cambia(c, p["prospecto_id"], "cliente")


def cambia(c: Con, pid: str, datos: dict) -> dict:
    if not c.uno("SELECT id FROM proyectos WHERE id = ?", (pid,)):
        raise KeyError(pid)
    campos = {k: v for k, v in datos.items() if k in CAMPOS}
    if "telefono" in campos:
        campos["telefono"] = telefono_mx(campos["telefono"]) or campos["telefono"]
    for k in ("dominio_vence", "entrega", "soporte_hasta", "proxima_fecha"):
        if k in campos and not campos[k]:
            campos[k] = None
    if campos:
        sets = ", ".join(f"{k} = ?" for k in campos)
        c.ejecuta(f"UPDATE proyectos SET {sets}, actualizado = ? WHERE id = ?", (*campos.values(), ahora(), pid))
    if campos.get("etapa") == "publicado":
        p = c.uno("SELECT soporte_hasta FROM proyectos WHERE id = ?", (pid,))
        if not p["soporte_hasta"]:   # 1 mes de soporte desde que se publica
            fin = (dt.date.fromisoformat(hoy()) + dt.timedelta(days=30)).isoformat()
            c.ejecuta("UPDATE proyectos SET soporte_hasta = ? WHERE id = ?", (fin, pid))
    _sincroniza_prospecto(c, pid)
    return detalle(c, pid)


def borra(c: Con, pid: str) -> None:
    c.ejecuta("DELETE FROM proyectos WHERE id = ?", (pid,))


def lista(c: Con, incluir_cerrados: bool = True) -> list[dict]:
    orden = "CASE etapa " + " ".join(f"WHEN '{e}' THEN {i}" for i, e in enumerate(ETAPAS)) + " END"
    cond = "" if incluir_cerrados else f"WHERE etapa IN ({', '.join(repr(e) for e in ACTIVAS)})"
    filas = c.todos(f"SELECT * FROM proyectos {cond} ORDER BY {orden}, COALESCE(proxima_fecha, '9999'), cliente")
    return [presenta(c, f) for f in filas]


def detalle(c: Con, pid: str) -> dict:
    p = c.uno("SELECT * FROM proyectos WHERE id = ?", (pid,))
    if not p:
        raise KeyError(pid)
    out = presenta(c, p)
    out["pagos"] = c.todos("SELECT * FROM pagos WHERE proyecto_id = ? ORDER BY fecha DESC", (pid,))
    out["pendientes"] = c.todos("SELECT * FROM pendientes WHERE proyecto_id = ? ORDER BY orden, texto", (pid,))
    hoy_ = dt.date.fromisoformat(hoy())
    desde = (hoy_ - dt.timedelta(days=29))
    guardadas = {f["fecha"]: f for f in c.todos("SELECT fecha, vistas, visitas FROM visitas WHERE proyecto_id = ? "
                                                "AND fecha >= ?", (pid, desde.isoformat()))}
    out["visitas_dias"] = [{"fecha": (desde + dt.timedelta(days=i)).isoformat(),
                            "vistas": guardadas.get((desde + dt.timedelta(days=i)).isoformat(), {}).get("vistas", 0),
                            "visitas": guardadas.get((desde + dt.timedelta(days=i)).isoformat(), {}).get("visitas", 0)}
                           for i in range(30)]
    det = c.uno("SELECT datos, actualizado FROM visitas_detalle WHERE proyecto_id = ?", (pid,))
    out["visitas_detalle"] = json.loads(det["datos"]) if det else None
    out["visitas_actualizado"] = det["actualizado"] if det else None
    return out


# ------------------------------------------------------------------ pagos y pendientes
def agrega_pago(c: Con, pid: str, monto: float, fecha: str | None, concepto: str) -> dict:
    if not c.uno("SELECT id FROM proyectos WHERE id = ?", (pid,)):
        raise KeyError(pid)
    c.ejecuta("INSERT INTO pagos (id, proyecto_id, monto, fecha, concepto) VALUES (?, ?, ?, ?, ?)",
              (nuevo_id(), pid, monto, fecha or hoy(), concepto.strip()))
    # Al registrar el primer pago de una propuesta, pasa a "aceptado"
    if c.valor("SELECT etapa FROM proyectos WHERE id = ?", (pid,)) == "propuesta":
        c.ejecuta("UPDATE proyectos SET etapa = 'aceptado', actualizado = ? WHERE id = ?", (ahora(), pid))
        _sincroniza_prospecto(c, pid)
    return detalle(c, pid)


def borra_pago(c: Con, pid: str, pago_id: str) -> dict:
    c.ejecuta("DELETE FROM pagos WHERE id = ? AND proyecto_id = ?", (pago_id, pid))
    return detalle(c, pid)


def agrega_pendiente(c: Con, pid: str, texto: str) -> dict:
    orden = (c.valor("SELECT MAX(orden) FROM pendientes WHERE proyecto_id = ?", (pid,)) or 0) + 1
    c.ejecuta("INSERT INTO pendientes (id, proyecto_id, texto, orden) VALUES (?, ?, ?, ?)",
              (nuevo_id(), pid, texto.strip(), orden))
    return detalle(c, pid)


def marca_pendiente(c: Con, pid: str, pend_id: str, hecho: bool) -> dict:
    c.ejecuta("UPDATE pendientes SET hecho = ? WHERE id = ? AND proyecto_id = ?", (int(hecho), pend_id, pid))
    return detalle(c, pid)


def borra_pendiente(c: Con, pid: str, pend_id: str) -> dict:
    c.ejecuta("DELETE FROM pendientes WHERE id = ? AND proyecto_id = ?", (pend_id, pid))
    return detalle(c, pid)


def resumen(c: Con) -> dict:
    todos = lista(c)
    activos = [p for p in todos if p["etapa"] in ACTIVAS]
    mes = hoy()[:7]
    return {
        "activos": len(activos),
        "publicados": sum(1 for p in todos if p["etapa"] == "publicado"),
        "por_cobrar": sum(p["saldo"] for p in todos if p["etapa"] != "cancelado" and p["etapa"] != "propuesta"),
        "cobrado_mes": c.valor("SELECT COALESCE(SUM(monto), 0) FROM pagos WHERE fecha LIKE ?", (mes + "%",)) or 0,
        "visitas_30": sum(p["visitas_30"] for p in todos),
        "alertas": [{"proyecto_id": p["id"], "cliente": p["cliente"], "texto": a} for p in todos for a in p["alertas"]],
    }
