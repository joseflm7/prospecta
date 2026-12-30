"""Correos: envío en tandas pequeñas con pausas, y búsqueda de correos públicos en los sitios web de los negocios.

Ambos corren en segundo plano (un trabajo a la vez) y se pueden detener desde la pantalla.
"""
from __future__ import annotations

import random
import re
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from urllib.parse import urljoin, urlparse

import httpx

from . import config, mensajes
from .analisis import sin_web_real
from .db import BaseDatos, ahora, ajustes
from .fuentes import cliente
from .prospectos import bloqueados, enviados_hoy, registra

CORREO_VALIDO = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
CORREO_EN_TEXTO = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
DESCARTAR = ("example.", "sentry", "wixpress", "@2x", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", "domain.com",
             "tucorreo", "correo@", "email@", "noreply", "no-reply")


class Trabajo:
    """Estado del trabajo en segundo plano que se muestra en pantalla."""

    def __init__(self):
        self.candado = threading.Lock()
        self.estado = {"tipo": "", "activo": False, "hechos": 0, "total": 0, "errores": 0, "mensaje": "",
                       "inicio": None, "fin": None}
        self._parar = threading.Event()

    def ocupado(self) -> bool:
        return self.estado["activo"]

    def inicia(self, tipo: str, total: int, objetivo, *args) -> None:
        with self.candado:
            if self.estado["activo"]:
                raise RuntimeError("Ya hay un trabajo en curso.")
            self._parar.clear()
            self.estado = {"tipo": tipo, "activo": True, "hechos": 0, "total": total, "errores": 0,
                           "mensaje": "Empezando…", "inicio": ahora(), "fin": None}
        threading.Thread(target=self._corre, args=(objetivo, *args), daemon=True).start()

    def _corre(self, objetivo, *args) -> None:
        try:
            objetivo(self, *args)
        except Exception as e:  # noqa: BLE001
            self.estado["mensaje"] = f"Se detuvo por un error: {e}"
        finally:
            self.estado["activo"] = False
            self.estado["fin"] = ahora()

    def para(self) -> None:
        self._parar.set()

    def debe_parar(self) -> bool:
        return self._parar.is_set()

    def espera(self, segundos: float) -> bool:
        """Pausa que se interrumpe si piden detener. Devuelve True si hay que parar."""
        return self._parar.wait(segundos)


trabajo = Trabajo()


# ------------------------------------------------------------------ envío
def smtp_listo(aj: dict) -> str:
    """'' si está completo; si no, qué falta."""
    if not aj.get("smtp_usuario") or not aj.get("smtp_clave"):
        return "Configura tu correo en Ajustes (usuario y contraseña de aplicación)."
    if not aj.get("mi_nombre"):
        return "Escribe tu nombre en Ajustes: los correos deben decir quién los manda."
    return ""


def candidatos_correo(base: BaseDatos, limite: int) -> list[dict]:
    with base.tx(escritura=False) as c:
        bloq = bloqueados(c)
        filas = c.todos("SELECT p.* FROM prospectos p WHERE p.estado = 'nuevo' AND p.correo <> '' AND NOT EXISTS "
                        "(SELECT 1 FROM actividad a WHERE a.prospecto_id = p.id AND a.tipo = 'correo_enviado') "
                        "ORDER BY p.puntaje DESC, p.nombre LIMIT ?", (limite + len(bloq),))
    return [f for f in filas if f["correo"] not in bloq and CORREO_VALIDO.match(f["correo"])][:limite]


def _conecta(aj: dict) -> smtplib.SMTP:
    puerto = int(aj.get("smtp_puerto") or 587)
    if puerto == 465:
        s = smtplib.SMTP_SSL(aj["smtp_host"], puerto, context=ssl.create_default_context(), timeout=30)
    else:
        s = smtplib.SMTP(aj["smtp_host"], puerto, timeout=30)
        s.starttls(context=ssl.create_default_context())
    s.login(aj["smtp_usuario"], aj["smtp_clave"])
    return s


def prueba_smtp(aj: dict) -> None:
    s = _conecta(aj)
    s.quit()


def _mensaje(aj: dict, para: str, asunto: str, texto: str) -> EmailMessage:
    m = EmailMessage()
    m["From"] = formataddr((aj.get("mi_nombre") or aj["smtp_usuario"], aj["smtp_usuario"]))
    m["To"] = para
    m["Subject"] = asunto
    m["Message-ID"] = make_msgid(domain=aj["smtp_usuario"].split("@")[-1])
    m["List-Unsubscribe"] = f"<mailto:{aj['smtp_usuario']}?subject=BAJA>"
    m.set_content(texto)
    return m


def envia_tanda(t: Trabajo, base: BaseDatos, ids: list[str]) -> None:
    with base.tx(escritura=False) as c:
        aj = ajustes(c)
    try:
        smtp = _conecta(aj)
    except smtplib.SMTPAuthenticationError:
        t.estado["mensaje"] = ("Tu proveedor de correo rechazó el usuario o la contraseña. En Gmail necesitas una "
                               "\"contraseña de aplicación\", no tu contraseña normal.")
        return
    except (OSError, smtplib.SMTPException) as e:
        t.estado["mensaje"] = f"No se pudo conectar al servidor de correo: {e}"
        return
    try:
        for i, pid in enumerate(ids):
            if t.debe_parar():
                t.estado["mensaje"] = "Detenido."
                return
            with base.tx() as c:
                limite = int(ajustes(c).get("limite_correos") or 40)
                if enviados_hoy(c, "correo_enviado") >= limite:
                    t.estado["mensaje"] = f"Llegaste al límite de {limite} correos por hoy. Sigue mañana."
                    return
                p = c.uno("SELECT * FROM prospectos WHERE id = ?", (pid,))
                if not p or p["estado"] != "nuevo" or not p["correo"] or p["correo"] in bloqueados(c):
                    continue
                m = mensajes.arma(c, p, aj, "correo")
            t.estado["mensaje"] = f"Enviando a {p['nombre']}…"
            try:
                smtp.send_message(_mensaje(aj, p["correo"], m["asunto"], m["texto"]))
                with base.tx() as c:
                    momento = ahora()
                    c.ejecuta("UPDATE prospectos SET estado = 'contactado', intentos = intentos + 1, "
                              "ultimo_contacto = ?, actualizado = ? WHERE id = ?", (momento, momento, pid))
                    registra(c, pid, "correo_enviado", m["asunto"])
                t.estado["hechos"] += 1
            except smtplib.SMTPRecipientsRefused:
                with base.tx() as c:
                    registra(c, pid, "correo_error", "El servidor rechazó la dirección")
                t.estado["errores"] += 1
            except smtplib.SMTPServerDisconnected:
                smtp = _conecta(aj)
                t.estado["errores"] += 1
            if i < len(ids) - 1 and t.espera(random.uniform(*config.PAUSA_CORREOS)):
                t.estado["mensaje"] = "Detenido."
                return
        t.estado["mensaje"] = f"Listo: {t.estado['hechos']} correos enviados."
    finally:
        try:
            smtp.quit()
        except Exception:  # noqa: BLE001
            pass


# ------------------------------------------------------------------ correos en sitios web
def correos_en_html(html: str, dominio: str = "") -> list[str]:
    encontrados: list[str] = []
    for bruto in CORREO_EN_TEXTO.findall(html.replace("[at]", "@").replace("(arroba)", "@")):
        c = bruto.strip(".").lower()
        if any(x in c for x in DESCARTAR) or not CORREO_VALIDO.match(c) or c in encontrados:
            continue
        encontrados.append(c)
    # Primero los del propio dominio del negocio
    raiz = dominio.lower().removeprefix("www.")
    encontrados.sort(key=lambda c: 0 if raiz and c.endswith("@" + raiz) else 1)
    return encontrados


def sitios_por_revisar(base: BaseDatos) -> list[dict]:
    with base.tx(escritura=False) as c:
        filas = c.todos("SELECT p.id, p.nombre, p.sitio_web FROM prospectos p WHERE p.correo = '' AND p.sitio_web <> '' "
                        "AND p.estado IN ('nuevo', 'sin_whatsapp') AND NOT EXISTS (SELECT 1 FROM actividad a WHERE "
                        "a.prospecto_id = p.id AND a.tipo = 'sitio_revisado') ORDER BY p.puntaje DESC")
    return [f for f in filas if not sin_web_real(f["sitio_web"])]


def busca_correos(t: Trabajo, base: BaseDatos, filas: list[dict], transporte: httpx.BaseTransport | None = None) -> None:
    with cliente(transporte, timeout=12) as http:
        for f in filas:
            if t.debe_parar():
                t.estado["mensaje"] = "Detenido."
                return
            t.estado["mensaje"] = f"Revisando {f['nombre']}…"
            url = f["sitio_web"] if f["sitio_web"].startswith("http") else "https://" + f["sitio_web"]
            dominio = urlparse(url).netloc
            hallados: list[str] = []
            for ruta in ("", "contacto", "contact", "contactanos"):
                try:
                    r = http.get(urljoin(url if url.endswith("/") else url + "/", ruta))
                    if r.status_code == 200 and "html" in r.headers.get("content-type", "html"):
                        hallados = correos_en_html(r.text[:400_000], dominio)
                except httpx.HTTPError:
                    pass
                if hallados:
                    break
            with base.tx() as c:
                if hallados:
                    c.ejecuta("UPDATE prospectos SET correo = ?, actualizado = ? WHERE id = ? AND correo = ''",
                              (hallados[0], ahora(), f["id"]))
                registra(c, f["id"], "sitio_revisado", hallados[0] if hallados else "Sin correo público")
            t.estado["hechos"] += 1
            if not hallados:
                t.estado["errores"] += 1
            time.sleep(0.5)
    t.estado["mensaje"] = f"Listo: se encontraron {t.estado['hechos'] - t.estado['errores']} correos."
