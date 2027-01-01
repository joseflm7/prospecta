"""API de Prospecta. Corre solo en tu computadora (127.0.0.1)."""
from __future__ import annotations

import contextlib
import os

import httpx
import logging
import re
import smtplib
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import datetime as dt

from . import actualizacion, correos, estadisticas, mensajes, probabilidad, varias
from . import proyectos as PR
from . import prospectos as P
from .analisis import telefono_mx
from .db import PREDETERMINADOS, SECRETOS, ahora, ajustes, bd, guarda_ajuste, hoy, nuevo_id
from .exportar import excel
from .fuentes import GIROS, ErrorFuente, google, osm

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("prospecta")
WEB = Path(__file__).resolve().parent.parent / "web" / "dist"
VERSION = "1.5.1"


@contextlib.asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    bd().crea_esquema()
    yield
    correos.trabajo.para()


app = FastAPI(title="Prospecta", version=VERSION, lifespan=ciclo_de_vida,
              description="Encuentra negocios a los que les falta página web o un buen perfil de Google y contáctalos.")

HOSTS_LOCALES = re.compile(r"^(127\.0\.0\.1|localhost|\[::1\]|testserver)(:\d+)?$")


@app.middleware("http")
async def protege(request: Request, call_next):
    # Solo responde a esta computadora (evita que una página web maliciosa use la app por "DNS rebinding")
    if not HOSTS_LOCALES.match(request.headers.get("host", "")):
        return JSONResponse({"detail": "Acceso no permitido."}, status_code=403)
    # Toda modificación debe venir de la propia interfaz (protección contra CSRF)
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-prospecta") != "1":
        return JSONResponse({"detail": "Solicitud no permitida."}, status_code=403)
    r = await call_next(request)
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("X-Frame-Options", "DENY")
    r.headers.setdefault("Referrer-Policy", "no-referrer")
    return r


def _no_existe(e: KeyError):
    raise HTTPException(404, "Ese negocio ya no existe.") from e


# ------------------------------------------------------------------ general
@app.get("/api/salud")
def salud():
    return {"ok": True, "version": VERSION, "pid": os.getpid()}


@app.get("/api/giros")
def giros():
    return {"giros": GIROS, "variables": mensajes.VARIABLES, "regiones": varias.REGIONES,
            "grupos": probabilidad.GRUPOS}


# ------------------------------------------------------------------ ajustes
def _publicos(aj: dict) -> dict:
    out = {k: v for k, v in aj.items() if k not in SECRETOS}
    for s in SECRETOS:
        out[f"{s}_guardada"] = bool(aj.get(s))
        out[f"{s}_final"] = aj[s][-4:] if len(aj.get(s, "")) >= 8 else ""
    return out


class Ajustes(BaseModel):
    google_clave: str | None = Field(None, max_length=200)
    google_tipo: Literal["demo", "completa"] | None = None
    mi_nombre: str | None = Field(None, max_length=80)
    mi_negocio: str | None = Field(None, max_length=80)
    mi_telefono: str | None = Field(None, max_length=30)
    mi_sitio: str | None = Field(None, max_length=200)
    mi_video: str | None = Field(None, max_length=300)
    ciudad: str | None = Field(None, max_length=120)
    limite_whatsapp: int | None = Field(None, ge=1, le=200)
    limite_correos: int | None = Field(None, ge=1, le=300)
    dias_seguimiento: int | None = Field(None, ge=1, le=60)
    seguimientos: int | None = Field(None, ge=1, le=3)
    smtp_host: str | None = Field(None, max_length=120)
    smtp_puerto: int | None = Field(None, ge=1, le=65535)
    smtp_usuario: str | None = Field(None, max_length=120)
    smtp_clave: str | None = Field(None, max_length=200)
    cf_cuenta: str | None = Field(None, max_length=64)
    cf_token: str | None = Field(None, max_length=200)


@app.get("/api/ajustes")
def ver_ajustes():
    with bd().tx(escritura=False) as c:
        return _publicos(ajustes(c))


@app.put("/api/ajustes")
def guarda_ajustes(datos: Ajustes):
    if datos.mi_video and not re.match(r"^https?://\S+$", datos.mi_video.strip()):
        raise HTTPException(422, "El enlace del video debe empezar con https:// (por ejemplo, de YouTube o Google Drive).")
    with bd().tx() as c:
        for k, v in datos.model_dump(exclude_none=True).items():
            if k in PREDETERMINADOS:
                guarda_ajuste(c, k, str(v).strip())
        if datos.seguimientos is not None:
            P.recupera_para_seguimiento(c)
        return _publicos(ajustes(c))


@app.post("/api/ajustes/probar-google")
def probar_google():
    with bd().tx(escritura=False) as c:
        aj = ajustes(c)
    try:
        negocios, usadas = google.busca("farmacias", aj.get("ciudad") or "Ciudad de México", aj["google_clave"],
                                        aj["google_tipo"], paginas=1)
    except ErrorFuente as e:
        raise HTTPException(400, str(e)) from e
    with bd().tx() as c:
        c.ejecuta("INSERT INTO busquedas (id, giro, ciudad, fuente, encontrados, solicitudes, creada) "
                  "VALUES (?, 'prueba de clave', ?, 'google', ?, ?, ?)",
                  (nuevo_id(), aj.get("ciudad") or "", len(negocios), usadas, ahora()))
    con_fotos = any(n["num_fotos"] for n in negocios)
    return {"ok": True, "negocios": len(negocios), "con_fotos": con_fotos,
            "mensaje": f"La clave funciona: Google devolvió {len(negocios)} negocios de prueba."}


@app.post("/api/ajustes/probar-correo")
def probar_correo():
    with bd().tx(escritura=False) as c:
        aj = ajustes(c)
    if not aj.get("smtp_usuario") or not aj.get("smtp_clave"):
        raise HTTPException(400, "Escribe tu correo y tu contraseña de aplicación primero.")
    try:
        correos.prueba_smtp(aj)
    except smtplib.SMTPAuthenticationError as e:
        raise HTTPException(400, "Usuario o contraseña rechazados. En Gmail usa una contraseña de aplicación.") from e
    except (OSError, smtplib.SMTPException) as e:
        raise HTTPException(400, f"No se pudo conectar: {e}") from e
    return {"ok": True, "mensaje": "Conexión correcta: ya puedes enviar correos."}


@app.post("/api/ajustes/probar-cloudflare")
def probar_cloudflare():
    with bd().tx(escritura=False) as c:
        aj = ajustes(c)
    try:
        s = estadisticas.sitios(aj["cf_cuenta"], aj["cf_token"])
    except ErrorFuente as e:
        raise HTTPException(400, str(e)) from e
    except httpx.HTTPError as e:
        raise HTTPException(502, "No se pudo conectar con Cloudflare. Revisa tu conexión a internet.") from e
    return {"ok": True, "sitios": s, "mensaje": f"Conexión correcta: tienes {len(s)} página(s) en Web Analytics."}


# ------------------------------------------------------------------ actualizaciones
@app.get("/api/actualizacion")
def busca_actualizacion(forzar: bool = False):
    try:
        return actualizacion.ultima(VERSION, forzar=forzar)
    except (ErrorFuente, httpx.HTTPError, ValueError):
        return {"actual": VERSION, "hay": False, "error": "No se pudo revisar si hay versión nueva (¿sin internet?)."}


@app.post("/api/actualizacion/instalar")
def instala_actualizacion(request: Request):
    try:
        info = actualizacion.ultima(VERSION, forzar=True)
        if not info["hay"]:
            return {"ok": False, "mensaje": "Ya tienes la versión más reciente."}
        actualizacion.instala(info, request.url.port or 8830)
    except ErrorFuente as e:
        raise HTTPException(400, str(e)) from e
    except httpx.HTTPError as e:
        raise HTTPException(502, "No se pudo descargar la versión nueva. Revisa tu conexión a internet.") from e
    return {"ok": True, "version": info["ultima"],
            "mensaje": f"Instalando la versión {info['ultima']}. Prospecta se cierra y se vuelve a abrir solo."}


# ------------------------------------------------------------------ búsqueda
class Busqueda(BaseModel):
    giro: str = Field(min_length=2, max_length=80)
    ciudad: str = Field(min_length=2, max_length=120)
    fuente: Literal["google", "osm"]
    paginas: int = Field(3, ge=1, le=3)


@app.post("/api/buscar")
def buscar(b: Busqueda):
    with bd().tx(escritura=False) as c:
        aj = ajustes(c)
    giro, ciudad = b.giro.strip(), b.ciudad.strip()
    try:
        if b.fuente == "google":
            negocios, usadas = google.busca(giro, ciudad, aj["google_clave"], aj["google_tipo"], b.paginas)
        else:
            negocios, usadas = osm.busca(giro, ciudad)
    except ErrorFuente as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:  # noqa: BLE001 (sin internet, tiempo agotado…)
        log.exception("Búsqueda fallida")
        raise HTTPException(502, f"No se pudo completar la búsqueda. Revisa tu conexión a internet. ({type(e).__name__})") from e
    with bd().tx() as c:
        if not aj.get("ciudad"):
            guarda_ajuste(c, "ciudad", ciudad)
        return P.guarda_busqueda(c, giro, ciudad, b.fuente, negocios, usadas)


class Varias(BaseModel):
    giros: list[str] | str
    ciudades: list[str] | str
    fuente: Literal["google", "osm"]
    paginas: int = Field(3, ge=1, le=3)


@app.post("/api/buscar-varios")
def buscar_varios(b: Varias):
    """Varios giros en varias ciudades, en segundo plano. El avance se consulta en /api/trabajo."""
    giros_, ciudades = varias.lista(b.giros), varias.lista(b.ciudades)
    if not giros_ or not ciudades:
        raise HTTPException(422, "Escribe al menos un giro y una ciudad.")
    if any(len(x) > 120 for x in giros_ + ciudades):
        raise HTTPException(422, "Algún giro o ciudad es demasiado largo.")
    combos = varias.combinaciones(giros_, ciudades)
    if len(combos) > varias.MAXIMO:
        raise HTTPException(422, f"Son {len(combos)} búsquedas; el máximo por tanda es {varias.MAXIMO}. "
                                 "Quita algunos giros o ciudades.")
    with bd().tx(escritura=False) as c:
        aj = ajustes(c)
        google_hoy = c.valor("SELECT COALESCE(SUM(solicitudes), 0) FROM busquedas WHERE fuente = 'google' "
                             "AND creada >= ?", (hoy(),)) or 0
    if b.fuente == "google":
        if not aj.get("google_clave"):
            raise HTTPException(400, "Falta tu clave de Google. Escríbela en Ajustes o usa OpenStreetMap.")
        if aj.get("google_tipo") == "demo" and google_hoy + len(combos) > 100:
            raise HTTPException(400, f"Con la clave demo te quedan {max(0, 100 - google_hoy)} consultas hoy y esta tanda "
                                     f"necesita al menos {len(combos)}. Quita giros o ciudades, o usa OpenStreetMap.")
        paginas = 1 if aj.get("google_tipo") == "demo" and len(combos) > 1 else b.paginas
    else:
        paginas = 1
    try:
        correos.trabajo.inicia("busqueda", len(combos), varias.corre, bd(), combos, b.fuente, paginas)
    except RuntimeError as e:
        raise HTTPException(409, "Ya hay otra tarea en curso (búsqueda o correos). Espera a que termine.") from e
    with bd().tx() as c:
        if not aj.get("ciudad"):
            guarda_ajuste(c, "ciudad", ciudades[0])
    return {**correos.trabajo.estado, "paginas": paginas}


@app.get("/api/trabajo")
def trabajo():
    return correos.trabajo.estado


@app.get("/api/aprendizaje")
def aprendizaje():
    """Qué giros, ciudades, tamaños y mensajes te contestan más."""
    with bd().tx(escritura=False) as c:
        return probabilidad.aprendizaje(c)


@app.get("/api/busquedas")
def busquedas():
    with bd().tx(escritura=False) as c:
        return c.todos("SELECT * FROM busquedas WHERE giro <> 'prueba de clave' ORDER BY creada DESC LIMIT 50")


@app.delete("/api/busquedas/{bid}")
def borra_busqueda(bid: str):
    """Borra una búsqueda y los negocios que trajo y que todavía no contactaste."""
    with bd().tx() as c:
        n = c.ejecuta("DELETE FROM prospectos WHERE busqueda_id = ? AND estado = 'nuevo' AND intentos = 0", (bid,))
        c.ejecuta("DELETE FROM busquedas WHERE id = ?", (bid,))
    return {"borrados": n}


# ------------------------------------------------------------------ prospectos
@app.get("/api/resumen")
def resumen():
    with bd().tx() as c:
        P.archiva_sin_respuesta(c)
        return P.resumen(c)


@app.get("/api/prospectos")
def lista(estado: str = "", q: str = "", busqueda: str = "", con: str = "", orden: str = "puntaje",
          limite: int = 100, desde: int = 0, vista: Literal["activos", "archivados", "todos"] = "activos"):
    with bd().tx() as c:
        P.archiva_sin_respuesta(c)
        return P.lista(c, estado, q, busqueda, con, orden, max(1, min(limite, 500)), max(0, desde), vista)


@app.get("/api/prospectos/{pid}")
def detalle(pid: str):
    with bd().tx(escritura=False) as c:
        try:
            return P.detalle(c, pid)
        except KeyError as e:
            _no_existe(e)


class Cambio(BaseModel):
    estado: Literal[P.ESTADOS] | None = None  # type: ignore[valid-type]
    notas: str | None = Field(None, max_length=4000)
    correo: str | None = Field(None, max_length=160)


@app.patch("/api/prospectos/{pid}")
def cambia(pid: str, d: Cambio):
    if d.correo and not correos.CORREO_VALIDO.match(d.correo.strip().lower()):
        raise HTTPException(422, "Ese correo no parece válido.")
    with bd().tx() as c:
        try:
            return P.cambia(c, pid, d.estado, d.notas, d.correo)
        except KeyError as e:
            _no_existe(e)


class Accion(BaseModel):
    accion: Literal["whatsapp_enviado", "sin_whatsapp", "saltar", "no_contactar", "respuesta_enviada", "no_contesto",
                    "reactivar"]
    plantilla: str = Field("", max_length=60)


@app.post("/api/prospectos/{pid}/accion")
def accion(pid: str, a: Accion):
    with bd().tx() as c:
        try:
            return P.accion(c, pid, a.accion, a.plantilla.strip())
        except KeyError as e:
            _no_existe(e)
        except ValueError as e:
            raise HTTPException(400, "Este negocio pidió no ser contactado: no se puede volver a poner en la fila.") from e


@app.get("/api/fila")
def fila(modo: Literal["nuevos", "seguimiento", "respuesta", "ronda"] = "nuevos", busqueda: str = "",
         puntaje_min: int = 0, orden: Literal["probable", "puntaje"] = "probable"):
    with bd().tx() as c:
        P.archiva_sin_respuesta(c)
        return P.fila(c, modo, busqueda, puntaje_min, cuantos=1, orden=orden)


# ------------------------------------------------------------------ plantillas
class Plantilla(BaseModel):
    canal: Literal["whatsapp", "correo", "seguimiento", "respuesta"]
    nombre: str = Field(min_length=1, max_length=60)
    asunto: str = Field("", max_length=160)
    cuerpo: str = Field(min_length=10, max_length=4000)
    activa: bool = True


@app.get("/api/plantillas")
def plantillas():
    with bd().tx(escritura=False) as c:
        return c.todos("SELECT * FROM plantillas ORDER BY canal, orden, nombre")


@app.post("/api/plantillas")
def crea_plantilla(p: Plantilla):
    with bd().tx() as c:
        pid = nuevo_id()
        orden = (c.valor("SELECT MAX(orden) FROM plantillas") or 0) + 1
        c.ejecuta("INSERT INTO plantillas (id, canal, nombre, asunto, cuerpo, activa, orden) VALUES (?, ?, ?, ?, ?, ?, ?)",
                  (pid, p.canal, p.nombre.strip(), p.asunto.strip(), p.cuerpo.strip(), int(p.activa), orden))
        return c.uno("SELECT * FROM plantillas WHERE id = ?", (pid,))


@app.put("/api/plantillas/{pid}")
def edita_plantilla(pid: str, p: Plantilla):
    with bd().tx() as c:
        if not c.ejecuta("UPDATE plantillas SET canal = ?, nombre = ?, asunto = ?, cuerpo = ?, activa = ? WHERE id = ?",
                         (p.canal, p.nombre.strip(), p.asunto.strip(), p.cuerpo.strip(), int(p.activa), pid)):
            raise HTTPException(404, "La plantilla no existe.")
        return c.uno("SELECT * FROM plantillas WHERE id = ?", (pid,))


@app.delete("/api/plantillas/{pid}")
def borra_plantilla(pid: str):
    with bd().tx() as c:
        c.ejecuta("DELETE FROM plantillas WHERE id = ?", (pid,))
    return {"ok": True}


class Vista(BaseModel):
    asunto: str = Field("", max_length=160)
    cuerpo: str = Field(max_length=4000)


@app.post("/api/plantillas/vista")
def vista_plantilla(v: Vista):
    """Cómo se vería la plantilla con el negocio de mayor puntaje (o uno de ejemplo)."""
    with bd().tx(escritura=False) as c:
        aj = ajustes(c)
        p = c.uno("SELECT * FROM prospectos WHERE estado = 'nuevo' ORDER BY puntaje DESC LIMIT 1") or {
            "id": "ejemplo", "nombre": "Taquería El Güero", "giro": "taquería", "fuente": "google",
            "ciudad": aj.get("ciudad") or "Tuxtepec",
            "faltantes": '[{"texto": "no aparece una página web del negocio"}, {"texto": "el perfil tiene pocas reseñas (4)"}]'}
        valores = mensajes.variables(p, aj)
    return {"negocio": p["nombre"], "asunto": mensajes.rellena(v.asunto, valores),
            "texto": mensajes.rellena(v.cuerpo, valores)}


# ------------------------------------------------------------------ correos y trabajos
@app.get("/api/correos/estado")
def estado_correos():
    with bd().tx(escritura=False) as c:
        aj = ajustes(c)
        hoy_ = P.enviados_hoy(c, "correo_enviado")
    return {"trabajo": correos.trabajo.estado, "falta": correos.smtp_listo(aj),
            "listos": len(correos.candidatos_correo(bd(), 1000)), "sitios_por_revisar": len(correos.sitios_por_revisar(bd())),
            "enviados_hoy": hoy_, "limite": int(aj.get("limite_correos") or 40)}


class Tanda(BaseModel):
    cuantos: int = Field(10, ge=1, le=300)


@app.post("/api/correos/enviar")
def envia_correos(t: Tanda):
    with bd().tx(escritura=False) as c:
        aj = ajustes(c)
        restantes = int(aj.get("limite_correos") or 40) - P.enviados_hoy(c, "correo_enviado")
    if falta := correos.smtp_listo(aj):
        raise HTTPException(400, falta)
    if restantes <= 0:
        raise HTTPException(400, "Ya llegaste a tu límite de correos de hoy.")
    ids = [p["id"] for p in correos.candidatos_correo(bd(), min(t.cuantos, restantes))]
    if not ids:
        raise HTTPException(400, "No hay negocios nuevos con correo.")
    try:
        correos.trabajo.inicia("correos", len(ids), correos.envia_tanda, bd(), ids)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    return correos.trabajo.estado


@app.post("/api/correos/buscar-en-sitios")
def busca_en_sitios():
    filas = correos.sitios_por_revisar(bd())
    if not filas:
        raise HTTPException(400, "No hay negocios con página web pendientes de revisar.")
    try:
        correos.trabajo.inicia("sitios", len(filas), correos.busca_correos, bd(), filas)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    return correos.trabajo.estado


@app.post("/api/trabajo/parar")
def parar():
    correos.trabajo.para()
    return correos.trabajo.estado


# ------------------------------------------------------------------ no contactar
class Bloqueo(BaseModel):
    valor: str = Field(min_length=5, max_length=160)
    motivo: str = Field("", max_length=200)


@app.get("/api/no-contactar")
def no_contactar():
    with bd().tx(escritura=False) as c:
        return c.todos("SELECT * FROM no_contactar ORDER BY creado DESC")


@app.post("/api/no-contactar")
def agrega_bloqueo(b: Bloqueo):
    v = b.valor.strip().lower()
    valor = v if "@" in v else telefono_mx(v)
    if not valor or ("@" in valor and not correos.CORREO_VALIDO.match(valor)):
        raise HTTPException(422, "Escribe un teléfono de 10 dígitos o un correo válido.")
    with bd().tx() as c:
        c.ejecuta("INSERT INTO no_contactar (valor, motivo, creado) VALUES (?, ?, ?) ON CONFLICT (valor) DO NOTHING",
                  (valor, b.motivo.strip(), ahora()))
        c.ejecuta("UPDATE prospectos SET estado = 'no_contactar', actualizado = ? WHERE (telefono = ? OR correo = ?) "
                  "AND estado IN ('nuevo', 'contactado', 'sin_whatsapp')", (ahora(), valor, valor))
    return {"ok": True, "valor": valor}


@app.delete("/api/no-contactar/{valor}")
def quita_bloqueo(valor: str):
    with bd().tx() as c:
        c.ejecuta("DELETE FROM no_contactar WHERE valor = ?", (valor,))
    return {"ok": True}


# ------------------------------------------------------------------ proyectos
class Proyecto(BaseModel):
    cliente: str | None = Field(None, max_length=120)
    contacto: str | None = Field(None, max_length=120)
    telefono: str | None = Field(None, max_length=30)
    servicio: str | None = Field(None, max_length=200)
    etapa: Literal[PR.ETAPAS] | None = None  # type: ignore[valid-type]
    precio: float | None = Field(None, ge=0, le=10_000_000)
    url_muestra: str | None = Field(None, max_length=300)
    url_publica: str | None = Field(None, max_length=300)
    dominio: str | None = Field(None, max_length=120)
    dominio_vence: dt.date | None | Literal[""] = None
    entrega: dt.date | None | Literal[""] = None
    soporte_hasta: dt.date | None | Literal[""] = None
    proxima_accion: str | None = Field(None, max_length=200)
    proxima_fecha: dt.date | None | Literal[""] = None
    cf_sitio: str | None = Field(None, max_length=64)
    notas: str | None = Field(None, max_length=8000)
    prospecto_id: str | None = None


def _datos(p: Proyecto) -> dict:
    d = p.model_dump(exclude_unset=True, exclude={"prospecto_id"})
    return {k: (v.isoformat() if isinstance(v, dt.date) else v) for k, v in d.items()}


def _proyecto_no_existe(e: KeyError):
    raise HTTPException(404, "Ese proyecto ya no existe.") from e


@app.get("/api/proyectos")
def proyectos():
    with bd().tx(escritura=False) as c:
        return {"proyectos": PR.lista(c), "resumen": PR.resumen(c)}


@app.post("/api/proyectos")
def crea_proyecto(p: Proyecto):
    with bd().tx() as c:
        try:
            return PR.crea(c, _datos(p), p.prospecto_id)
        except KeyError as e:
            raise HTTPException(404, "Ese prospecto ya no existe.") from e
        except ValueError as e:
            if str(e) == "cliente":
                raise HTTPException(422, "Escribe el nombre del cliente.") from e
            raise HTTPException(409, "Ese negocio ya tiene un proyecto abierto.") from e


@app.get("/api/proyectos/{pid}")
def proyecto(pid: str):
    with bd().tx(escritura=False) as c:
        try:
            return PR.detalle(c, pid)
        except KeyError as e:
            _proyecto_no_existe(e)


@app.patch("/api/proyectos/{pid}")
def cambia_proyecto(pid: str, p: Proyecto):
    with bd().tx() as c:
        try:
            return PR.cambia(c, pid, _datos(p))
        except KeyError as e:
            _proyecto_no_existe(e)


@app.delete("/api/proyectos/{pid}")
def borra_proyecto(pid: str):
    with bd().tx() as c:
        PR.borra(c, pid)
    return {"ok": True}


class Pago(BaseModel):
    monto: float = Field(gt=0, le=10_000_000)
    fecha: dt.date | None = None
    concepto: str = Field("", max_length=120)


@app.post("/api/proyectos/{pid}/pagos")
def agrega_pago(pid: str, p: Pago):
    with bd().tx() as c:
        try:
            return PR.agrega_pago(c, pid, p.monto, p.fecha.isoformat() if p.fecha else None, p.concepto)
        except KeyError as e:
            _proyecto_no_existe(e)


@app.delete("/api/proyectos/{pid}/pagos/{pago_id}")
def borra_pago(pid: str, pago_id: str):
    with bd().tx() as c:
        return PR.borra_pago(c, pid, pago_id)


class Pendiente(BaseModel):
    texto: str | None = Field(None, min_length=1, max_length=200)
    hecho: bool | None = None


@app.post("/api/proyectos/{pid}/pendientes")
def agrega_pendiente(pid: str, p: Pendiente):
    if not p.texto:
        raise HTTPException(422, "Escribe el pendiente.")
    with bd().tx() as c:
        return PR.agrega_pendiente(c, pid, p.texto)


@app.patch("/api/proyectos/{pid}/pendientes/{pend_id}")
def marca_pendiente(pid: str, pend_id: str, p: Pendiente):
    with bd().tx() as c:
        return PR.marca_pendiente(c, pid, pend_id, bool(p.hecho))


@app.delete("/api/proyectos/{pid}/pendientes/{pend_id}")
def borra_pendiente(pid: str, pend_id: str):
    with bd().tx() as c:
        return PR.borra_pendiente(c, pid, pend_id)


@app.post("/api/proyectos/{pid}/visitas")
def actualiza_visitas(pid: str):
    """Trae de Cloudflare las visitas de los últimos 30 días."""
    with bd().tx(escritura=False) as c:
        aj = ajustes(c)
        try:
            p = PR.detalle(c, pid)
        except KeyError as e:
            _proyecto_no_existe(e)
    if not p["cf_sitio"]:
        raise HTTPException(400, "Primero elige qué página de Cloudflare corresponde a este proyecto.")
    fin = dt.date.fromisoformat(hoy())
    try:
        datos = estadisticas.consulta(aj["cf_cuenta"], aj["cf_token"], p["cf_sitio"], fin - dt.timedelta(days=29), fin)
    except ErrorFuente as e:
        raise HTTPException(400, str(e)) from e
    except httpx.HTTPError as e:
        raise HTTPException(502, "No se pudo conectar con Cloudflare. Revisa tu conexión a internet.") from e
    with bd().tx() as c:
        estadisticas.guarda(c, pid, datos)
        return PR.detalle(c, pid)


@app.get("/api/proyectos/{pid}/reporte")
def reporte(pid: str):
    with bd().tx(escritura=False) as c:
        try:
            p = PR.detalle(c, pid)
        except KeyError as e:
            _proyecto_no_existe(e)
    texto = estadisticas.reporte(p["cliente"], p["url_publica"] or p["url_muestra"], p["visitas_dias"],
                                 p["visitas_detalle"] or {}, dt.date.fromisoformat(hoy()))
    return {"texto": texto, "telefono": p["telefono"]}


@app.get("/api/cloudflare/sitios")
def sitios_cloudflare():
    return probar_cloudflare()


# ------------------------------------------------------------------ exportar
@app.get("/api/exportar.xlsx")
def exportar():
    with bd().tx(escritura=False) as c:
        datos = excel(c)
    return Response(datos, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="prospectos.xlsx"'})


# ------------------------------------------------------------------ interfaz
if (WEB / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")


@app.get("/{ruta:path}", include_in_schema=False)
def interfaz(ruta: str):
    if ruta.startswith("api/"):
        raise HTTPException(404, "No existe.")
    archivo = WEB / ruta
    if ruta and archivo.is_file() and WEB in archivo.resolve().parents:
        return FileResponse(archivo)
    indice = WEB / "index.html"
    if indice.is_file():
        return FileResponse(indice)
    return JSONResponse({"detail": "La interfaz no está compilada. Ejecuta: cd web && npm run build"}, status_code=404)
