"""Guardar resultados de búsqueda, la fila de WhatsApp, acciones y resumen."""
from __future__ import annotations

import datetime as dt
import json

from . import mensajes, probabilidad
from .analisis import analiza, enlace_whatsapp, telefono_mx
from .db import Con, ahora, ajustes, hoy, nuevo_id

ESTADOS = ("nuevo", "contactado", "respondio", "interesado", "cliente", "no_interesado", "sin_respuesta", "sin_whatsapp",
           "no_contactar")
# Ya no aparecen en la lista principal ni en la fila; se ven en "Archivados"
ARCHIVADOS = ("no_interesado", "sin_respuesta", "sin_whatsapp", "no_contactar")
CAMPOS_DATOS = ("nombre", "giro", "direccion", "telefono_original", "sitio_web", "maps_url", "calificacion",
                "num_resenas", "num_fotos", "tiene_horario")


def bloqueados(c: Con) -> set[str]:
    return {f["valor"] for f in c.todos("SELECT valor FROM no_contactar")}


def guarda_busqueda(c: Con, giro: str, ciudad: str, fuente: str, negocios: list[dict], solicitudes: int) -> dict:
    bid = nuevo_id()
    momento = ahora()
    c.ejecuta("INSERT INTO busquedas (id, giro, ciudad, fuente, solicitudes, creada) VALUES (?, ?, ?, ?, ?, ?)",
              (bid, giro, ciudad, fuente, solicitudes, momento))
    nuevos = repetidos = cerrados = sin_tel = 0
    bloq = bloqueados(c)
    for n in negocios:
        if n.get("cerrado"):
            cerrados += 1
            continue
        tel = telefono_mx(n.get("telefono_original"))
        if not tel:
            sin_tel += 1
        correo = (n.get("correo") or "").strip().lower()
        faltan, puntaje = analiza(n)
        datos = {k: n.get(k) for k in CAMPOS_DATOS}
        previo = c.uno("SELECT id, telefono, correo FROM prospectos WHERE fuente = ? AND fuente_id = ?",
                       (n["fuente"], n["fuente_id"]))
        if previo is None and tel:
            previo = c.uno("SELECT id, telefono, correo FROM prospectos WHERE telefono = ?", (tel,))
            if previo:   # mismo negocio desde otra fuente: solo se completan los datos que falten
                c.ejecuta("UPDATE prospectos SET correo = CASE WHEN correo = '' THEN ? ELSE correo END, "
                          "sitio_web = CASE WHEN sitio_web = '' THEN ? ELSE sitio_web END, actualizado = ? "
                          "WHERE id = ?", (correo, n.get("sitio_web") or "", momento, previo["id"]))
                repetidos += 1
                continue
        if previo:
            sets = ", ".join(f"{k} = ?" for k in datos)
            c.ejecuta(f"UPDATE prospectos SET {sets}, telefono = ?, correo = CASE WHEN ? <> '' THEN ? ELSE correo END, "
                      "faltantes = ?, puntaje = ?, actualizado = ? WHERE id = ?",
                      (*datos.values(), tel, correo, correo, json.dumps(faltan, ensure_ascii=False), puntaje,
                       momento, previo["id"]))
            repetidos += 1
            continue
        estado = "no_contactar" if (tel and tel in bloq) or (correo and correo in bloq) else "nuevo"
        c.ejecuta(
            "INSERT INTO prospectos (id, fuente, fuente_id, busqueda_id, ciudad, telefono, correo, faltantes, puntaje, "
            f"estado, creado, actualizado, {', '.join(datos)}) VALUES ({', '.join('?' * (12 + len(datos)))})",
            (nuevo_id(), n["fuente"], n["fuente_id"], bid, ciudad, tel, correo,
             json.dumps(faltan, ensure_ascii=False), puntaje, estado, momento, momento, *datos.values()))
        nuevos += 1
    c.ejecuta("UPDATE busquedas SET encontrados = ?, nuevos = ? WHERE id = ?", (len(negocios), nuevos, bid))
    return {"id": bid, "encontrados": len(negocios), "nuevos": nuevos, "repetidos": repetidos,
            "cerrados": cerrados, "sin_telefono": sin_tel, "solicitudes": solicitudes}


def registra(c: Con, pid: str, tipo: str, detalle: str = "") -> None:
    c.ejecuta("INSERT INTO actividad (id, prospecto_id, tipo, detalle, creada) VALUES (?, ?, ?, ?, ?)",
              (nuevo_id(), pid, tipo, detalle, ahora()))


def presenta(p: dict) -> dict:
    p = dict(p)
    p["faltantes"] = json.loads(p.get("faltantes") or "[]")
    return p


def enviados_hoy(c: Con, tipo: str) -> int:
    return c.valor("SELECT COUNT(*) FROM actividad WHERE tipo = ? AND creada >= ?", (tipo, hoy())) or 0


def _limite_seguimiento(aj: dict) -> str:
    dias = max(1, int(aj.get("dias_seguimiento") or 4))
    return (dt.date.fromisoformat(hoy()) - dt.timedelta(days=dias)).isoformat() + "T23:59:59"


def max_intentos(aj: dict) -> int:
    """Primer mensaje más los seguimientos (1 a 3)."""
    try:
        seg = int(aj.get("seguimientos") or 2)
    except ValueError:
        seg = 2
    return 1 + max(1, min(3, seg))


AUTO_ARCHIVO = "No contestó después de "


def archiva_sin_respuesta(c: Con) -> int:
    """Los que no contestaron después del primer mensaje y de todos los seguimientos pasan a "No contestó"."""
    aj = ajustes(c)
    tope = max_intentos(aj)
    ids = [f["id"] for f in c.todos("SELECT id FROM prospectos WHERE estado = 'contactado' AND intentos >= ? "
                                    "AND ultimo_contacto <= ?", (tope, _limite_seguimiento(aj)))]
    momento = ahora()
    for pid in ids:
        c.ejecuta("UPDATE prospectos SET estado = 'sin_respuesta', actualizado = ? WHERE id = ?", (momento, pid))
        registra(c, pid, "estado", f"{AUTO_ARCHIVO}{tope} mensajes")
    return len(ids)


def recupera_para_seguimiento(c: Con) -> int:
    """Regresa a la fila de seguimiento a los que se archivaron solos antes de tener todos sus seguimientos.

    Solo toca a los que archivó Prospecta (no a los que tú archivaste) y que no cambiaron de estado después.
    """
    tope = max_intentos(ajustes(c))
    n = 0
    for f in c.todos("SELECT id FROM prospectos WHERE estado = 'sin_respuesta' AND intentos < ? AND telefono <> ''",
                     (tope,)):
        ult = c.uno("SELECT detalle FROM actividad WHERE prospecto_id = ? AND tipo = 'estado' ORDER BY creada DESC, "
                    "rowid DESC LIMIT 1", (f["id"],))
        if ult and ult["detalle"].startswith(AUTO_ARCHIVO):
            c.ejecuta("UPDATE prospectos SET estado = 'contactado', actualizado = ? WHERE id = ?", (ahora(), f["id"]))
            registra(c, f["id"], "estado", "Regresó a seguimiento: ahora se manda un mensaje más")
            n += 1
    return n


def _condicion(modo: str, aj: dict, busqueda_id: str, puntaje_min: int) -> tuple[str, list]:
    cond = ["telefono <> ''", "(pospuesto_hasta IS NULL OR pospuesto_hasta <= ?)", "puntaje >= ?"]
    params: list = [hoy(), puntaje_min]
    if modo == "seguimiento":
        cond += ["estado = 'contactado'", "intentos < ?", "ultimo_contacto <= ?"]
        params += [max_intentos(aj), _limite_seguimiento(aj)]
    elif modo == "respuesta":       # contestaron y falta mandarles el video y la propuesta
        cond = ["telefono <> ''", "estado IN ('respondio', 'interesado')",
                "NOT EXISTS (SELECT 1 FROM actividad a WHERE a.prospecto_id = prospectos.id "
                "AND a.tipo = 'respuesta_enviada')"]
        params = []
    else:
        cond.append("estado = 'nuevo'")
    if busqueda_id and modo != "respuesta":
        cond.append("busqueda_id = ?")
        params.append(busqueda_id)
    return " AND ".join(cond), params


def _candidatos(c: Con, modo: str, aj: dict, busqueda_id: str, puntaje_min: int, orden: str,
                m: dict) -> list[dict]:
    donde, params = _condicion(modo, aj, busqueda_id, puntaje_min)
    bloq = bloqueados(c)
    filas = [f for f in c.todos(f"SELECT * FROM prospectos WHERE {donde}", params) if f["telefono"] not in bloq]
    probabilidad.agrega(filas, m)
    if modo == "respuesta":
        filas.sort(key=lambda f: f["actualizado"], reverse=True)
    elif orden == "puntaje" or m["n"] < probabilidad.MINIMO_CONFIABLE:   # sin datos suficientes, por necesidad
        filas.sort(key=lambda f: (-f["puntaje"], f["creado"], f["nombre"]))
    else:                           # primero los que más probablemente contestan; a la par, el que más lo necesita
        filas.sort(key=lambda f: (-round(f["prob"], 3), -f["puntaje"], f["creado"], f["nombre"]))
    return filas


def fila(c: Con, modo: str = "nuevos", busqueda_id: str = "", puntaje_min: int = 0, cuantos: int = 1,
         orden: str = "probable") -> dict:
    """La fila de WhatsApp. En modo "ronda" van primero los seguimientos del día y después los nuevos."""
    aj = ajustes(c)
    m = probabilidad.modelo(c)
    if modo == "ronda":
        seg = _candidatos(c, "seguimiento", aj, busqueda_id, puntaje_min, orden, m)
        nuevos = _candidatos(c, "nuevos", aj, busqueda_id, puntaje_min, orden, m)
        filas = seg + nuevos
        desglose = {"seguimiento": len(seg), "nuevos": len(nuevos)}
    else:
        filas = _candidatos(c, modo, aj, busqueda_id, puntaje_min, orden, m)
        desglose = {}
    aviso = "" if aj.get("mi_nombre") else "Escribe tu nombre en Ajustes para que aparezca en los mensajes."
    tarjetas = []
    for f in filas[:cuantos]:
        canal = ("respuesta" if modo == "respuesta" else "seguimiento" if f["intentos"] else "whatsapp")
        msj = mensajes.arma(c, f, aj, canal)
        tarjetas.append({**presenta(f), "mensaje": msj["texto"], "plantilla": msj["plantilla"], "canal": canal,
                         "whatsapp": enlace_whatsapp(f["telefono"], msj["texto"])})
    return {"tarjetas": tarjetas, "pendientes": len(filas), "desglose": desglose,
            "enviados_hoy": enviados_hoy(c, "whatsapp_enviado"), "limite": int(aj.get("limite_whatsapp") or 30),
            "aviso": aviso, "tiene_video": bool(aj.get("mi_video")), "max_intentos": max_intentos(aj),
            "datos_probabilidad": m["n"] >= probabilidad.MINIMO_CONFIABLE}


def accion(c: Con, pid: str, que: str, plantilla: str = "") -> dict:
    p = c.uno("SELECT * FROM prospectos WHERE id = ?", (pid,))
    if not p:
        raise KeyError(pid)
    momento = ahora()
    if que == "respuesta_enviada":
        c.ejecuta("UPDATE prospectos SET ultimo_contacto = ?, actualizado = ? WHERE id = ?", (momento, momento, pid))
        registra(c, pid, "respuesta_enviada", "Video y propuesta")
    elif que == "whatsapp_enviado":
        nuevo = "contactado" if p["estado"] in ("nuevo", "contactado") else p["estado"]
        c.ejecuta("UPDATE prospectos SET estado = ?, intentos = intentos + 1, ultimo_contacto = ?, "
                  "pospuesto_hasta = NULL, actualizado = ? WHERE id = ?", (nuevo, momento, momento, pid))
        detalle = f"Seguimiento {p['intentos']}" if p["intentos"] else "Primer mensaje"
        registra(c, pid, "whatsapp_enviado", f"{detalle} · plantilla {plantilla}" if plantilla else detalle)
    elif que == "no_contesto":
        c.ejecuta("UPDATE prospectos SET estado = 'sin_respuesta', actualizado = ? WHERE id = ?", (momento, pid))
        registra(c, pid, "estado", "Archivado: no contestó")
    elif que == "reactivar":
        if p["estado"] == "no_contactar":
            raise ValueError("Pidió no ser contactado")
        c.ejecuta("UPDATE prospectos SET estado = 'nuevo', intentos = 0, pospuesto_hasta = NULL, actualizado = ? "
                  "WHERE id = ?", (momento, pid))
        registra(c, pid, "estado", "Se volvió a poner en la fila")
    elif que == "sin_whatsapp":
        c.ejecuta("UPDATE prospectos SET estado = 'sin_whatsapp', actualizado = ? WHERE id = ?", (momento, pid))
        registra(c, pid, "estado", "El número no tiene WhatsApp")
    elif que == "saltar":
        manana = (dt.date.fromisoformat(hoy()) + dt.timedelta(days=1)).isoformat()
        c.ejecuta("UPDATE prospectos SET pospuesto_hasta = ?, actualizado = ? WHERE id = ?", (manana, momento, pid))
    elif que == "no_contactar":
        c.ejecuta("UPDATE prospectos SET estado = 'no_contactar', actualizado = ? WHERE id = ?", (momento, pid))
        for v in (p["telefono"], p["correo"]):
            if v:
                c.ejecuta("INSERT INTO no_contactar (valor, motivo, creado) VALUES (?, ?, ?) "
                          "ON CONFLICT (valor) DO NOTHING", (v, f"Pidió no ser contactado ({p['nombre']})", momento))
        registra(c, pid, "estado", "Pidió no ser contactado")
    else:
        raise ValueError(que)
    return presenta(c.uno("SELECT * FROM prospectos WHERE id = ?", (pid,)))


def cambia(c: Con, pid: str, estado: str | None = None, notas: str | None = None, correo: str | None = None) -> dict:
    p = c.uno("SELECT * FROM prospectos WHERE id = ?", (pid,))
    if not p:
        raise KeyError(pid)
    momento = ahora()
    if estado is not None and estado != p["estado"]:
        if estado == "no_contactar":
            return accion(c, pid, "no_contactar")
        c.ejecuta("UPDATE prospectos SET estado = ?, actualizado = ? WHERE id = ?", (estado, momento, pid))
        registra(c, pid, "estado", f"{p['estado']} → {estado}")
    if notas is not None:
        c.ejecuta("UPDATE prospectos SET notas = ?, actualizado = ? WHERE id = ?", (notas, momento, pid))
    if correo is not None:
        c.ejecuta("UPDATE prospectos SET correo = ?, actualizado = ? WHERE id = ?", (correo.strip().lower(), momento, pid))
    return presenta(c.uno("SELECT * FROM prospectos WHERE id = ?", (pid,)))


def lista(c: Con, estado: str = "", texto: str = "", busqueda_id: str = "", con: str = "", orden: str = "puntaje",
          limite: int = 200, desde: int = 0, vista: str = "activos") -> dict:
    cond, params = ["1 = 1"], []
    estados = [e for e in estado.split(",") if e in ESTADOS]
    if estados:
        cond.append(f"estado IN ({', '.join('?' * len(estados))})")
        params += estados
    elif vista == "archivados":
        cond.append(f"estado IN ({', '.join('?' * len(ARCHIVADOS))})")
        params += list(ARCHIVADOS)
    elif vista == "activos":
        cond.append(f"estado NOT IN ({', '.join('?' * len(ARCHIVADOS))})")
        params += list(ARCHIVADOS)
    if busqueda_id:
        cond.append("busqueda_id = ?")
        params.append(busqueda_id)
    if texto:
        cond.append("(LOWER(nombre) LIKE ? OR LOWER(giro) LIKE ? OR telefono LIKE ? OR LOWER(notas) LIKE ?)")
        t = f"%{texto.strip().lower()}%"
        params += [t, t, t, t]
    if con == "telefono":
        cond.append("telefono <> ''")
    elif con == "correo":
        cond.append("correo <> ''")
    elif con == "sin_web":
        cond.append("faltantes LIKE '%\"sin_web\"%'")
    ordenes = {"puntaje": "puntaje DESC, nombre", "nombre": "nombre", "reciente": "actualizado DESC",
               "contacto": "ultimo_contacto DESC"}
    donde = " AND ".join(cond)
    total = c.valor(f"SELECT COUNT(*) FROM prospectos WHERE {donde}", params)
    m = probabilidad.modelo(c)
    if orden == "probable":
        filas = probabilidad.agrega(c.todos(f"SELECT * FROM prospectos WHERE {donde}", params), m)
        filas.sort(key=lambda f: (-f["prob"], -f["puntaje"], f["nombre"]))
        filas = filas[desde:desde + limite]
    else:
        filas = probabilidad.agrega(c.todos(f"SELECT * FROM prospectos WHERE {donde} ORDER BY "
                                            f"{ordenes.get(orden, ordenes['puntaje'])} LIMIT ? OFFSET ?",
                                            (*params, limite, desde)), m)
    archivados = c.valor(f"SELECT COUNT(*) FROM prospectos WHERE estado IN ({', '.join('?' * len(ARCHIVADOS))})",
                         ARCHIVADOS)
    return {"total": total, "archivados": archivados, "prospectos": [presenta(f) for f in filas]}


def detalle(c: Con, pid: str) -> dict:
    p = c.uno("SELECT * FROM prospectos WHERE id = ?", (pid,))
    if not p:
        raise KeyError(pid)
    aj = ajustes(c)
    act = c.todos("SELECT tipo, detalle, creada FROM actividad WHERE prospecto_id = ? ORDER BY creada DESC", (pid,))
    canal = ("respuesta" if p["estado"] in ("respondio", "interesado")
             else "seguimiento" if p["intentos"] else "whatsapp")
    w = mensajes.arma(c, p, aj, canal)
    m = mensajes.arma(c, p, aj, "correo")
    e = probabilidad.estima(p, probabilidad.modelo(c))
    return {**presenta(p), "actividad": act, "canal_mensaje": canal, "plantilla": w["plantilla"],
            "prob": e["prob"], "nivel_prob": e["nivel"], "motivos_prob": e["motivos"],
            "whatsapp": enlace_whatsapp(p["telefono"], w["texto"]) if p["telefono"] else "",
            "mensaje": w["texto"], "correo_asunto": m["asunto"], "correo_texto": m["texto"],
            "tiene_video": bool(aj.get("mi_video"))}


def resumen(c: Con) -> dict:
    por_estado = {e: 0 for e in ESTADOS}
    for f in c.todos("SELECT estado, COUNT(*) n FROM prospectos GROUP BY estado"):
        por_estado[f["estado"]] = f["n"]
    total = sum(por_estado.values())
    contactados = sum(por_estado[e] for e in ("contactado", "respondio", "interesado", "cliente", "no_interesado",
                                               "sin_respuesta"))
    respondieron = sum(por_estado[e] for e in ("respondio", "interesado", "cliente", "no_interesado"))
    aj = ajustes(c)
    seguimiento = c.valor("SELECT COUNT(*) FROM prospectos WHERE estado = 'contactado' AND intentos < ? AND "
                          "ultimo_contacto <= ? AND telefono <> '' AND (pospuesto_hasta IS NULL OR pospuesto_hasta <= ?)",
                          (max_intentos(aj), _limite_seguimiento(aj), hoy())) or 0
    busquedas = c.todos("SELECT * FROM busquedas ORDER BY creada DESC LIMIT 12")
    return {
        "total": total, "por_estado": por_estado, "contactados": contactados, "respondieron": respondieron,
        "tasa_respuesta": round(100 * respondieron / contactados) if contactados else None,
        "listos_whatsapp": c.valor("SELECT COUNT(*) FROM prospectos WHERE estado = 'nuevo' AND telefono <> ''") or 0,
        "listos_correo": c.valor("SELECT COUNT(*) FROM prospectos WHERE estado = 'nuevo' AND correo <> ''") or 0,
        "por_dar_seguimiento": seguimiento,
        "contestaron_sin_video": c.valor("SELECT COUNT(*) FROM prospectos p WHERE estado IN ('respondio', 'interesado') "
                                         "AND telefono <> '' AND NOT EXISTS (SELECT 1 FROM actividad a WHERE "
                                         "a.prospecto_id = p.id AND a.tipo = 'respuesta_enviada')") or 0,
        "whatsapp_hoy": enviados_hoy(c, "whatsapp_enviado"), "correos_hoy": enviados_hoy(c, "correo_enviado"),
        "limite_whatsapp": int(aj.get("limite_whatsapp") or 30), "limite_correos": int(aj.get("limite_correos") or 40),
        "google_hoy": c.valor("SELECT COALESCE(SUM(solicitudes), 0) FROM busquedas WHERE fuente = 'google' "
                              "AND creada >= ?", (hoy(),)),
        "busquedas": busquedas,
    }
