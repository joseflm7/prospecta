"""Base de datos local (SQLite). Cada operación abre su conexión; las escrituras van de una en una."""
from __future__ import annotations

import datetime as dt
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from typing import Any, Iterator

from . import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS ajustes (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS busquedas (
    id TEXT PRIMARY KEY,
    giro TEXT NOT NULL,
    ciudad TEXT NOT NULL,
    fuente TEXT NOT NULL,
    encontrados INTEGER NOT NULL DEFAULT 0,
    nuevos INTEGER NOT NULL DEFAULT 0,
    solicitudes INTEGER NOT NULL DEFAULT 0,
    creada TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prospectos (
    id TEXT PRIMARY KEY,
    fuente TEXT NOT NULL,
    fuente_id TEXT NOT NULL,
    busqueda_id TEXT REFERENCES busquedas(id) ON DELETE SET NULL,
    nombre TEXT NOT NULL,
    giro TEXT NOT NULL DEFAULT '',
    ciudad TEXT NOT NULL DEFAULT '',
    direccion TEXT NOT NULL DEFAULT '',
    telefono TEXT NOT NULL DEFAULT '',          -- 10 dígitos, o vacío si no hay uno válido
    telefono_original TEXT NOT NULL DEFAULT '',
    correo TEXT NOT NULL DEFAULT '',
    sitio_web TEXT NOT NULL DEFAULT '',
    maps_url TEXT NOT NULL DEFAULT '',
    calificacion REAL,                          -- NULL = la fuente no lo informa
    num_resenas INTEGER,
    num_fotos INTEGER,
    tiene_horario INTEGER,
    faltantes TEXT NOT NULL DEFAULT '[]',
    puntaje INTEGER NOT NULL DEFAULT 0,
    estado TEXT NOT NULL DEFAULT 'nuevo' CHECK (estado IN
        ('nuevo', 'contactado', 'respondio', 'interesado', 'cliente', 'no_interesado', 'sin_respuesta', 'sin_whatsapp',
         'no_contactar')),
    notas TEXT NOT NULL DEFAULT '',
    intentos INTEGER NOT NULL DEFAULT 0,
    ultimo_contacto TEXT,
    pospuesto_hasta TEXT,
    creado TEXT NOT NULL,
    actualizado TEXT NOT NULL,
    UNIQUE (fuente, fuente_id)
);
CREATE INDEX IF NOT EXISTS prospectos_estado ON prospectos (estado, puntaje);
CREATE INDEX IF NOT EXISTS prospectos_telefono ON prospectos (telefono);
CREATE TABLE IF NOT EXISTS actividad (
    id TEXT PRIMARY KEY,
    prospecto_id TEXT NOT NULL REFERENCES prospectos(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL,
    detalle TEXT NOT NULL DEFAULT '',
    creada TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS actividad_prospecto ON actividad (prospecto_id, creada);
CREATE INDEX IF NOT EXISTS actividad_tipo ON actividad (tipo, creada);
CREATE TABLE IF NOT EXISTS plantillas (
    id TEXT PRIMARY KEY,
    canal TEXT NOT NULL CHECK (canal IN ('whatsapp', 'correo', 'seguimiento', 'respuesta')),
    nombre TEXT NOT NULL,
    asunto TEXT NOT NULL DEFAULT '',
    cuerpo TEXT NOT NULL,
    activa INTEGER NOT NULL DEFAULT 1,
    orden INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS no_contactar (
    valor TEXT PRIMARY KEY,                     -- teléfono de 10 dígitos o correo en minúsculas
    motivo TEXT NOT NULL DEFAULT '',
    creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proyectos (
    id TEXT PRIMARY KEY,
    prospecto_id TEXT REFERENCES prospectos(id) ON DELETE SET NULL,
    cliente TEXT NOT NULL,
    contacto TEXT NOT NULL DEFAULT '',
    telefono TEXT NOT NULL DEFAULT '',
    servicio TEXT NOT NULL DEFAULT '',
    etapa TEXT NOT NULL DEFAULT 'propuesta' CHECK (etapa IN
        ('propuesta', 'aceptado', 'en_desarrollo', 'revision', 'publicado', 'cancelado')),
    precio REAL NOT NULL DEFAULT 0,
    url_muestra TEXT NOT NULL DEFAULT '',
    url_publica TEXT NOT NULL DEFAULT '',
    dominio TEXT NOT NULL DEFAULT '',
    dominio_vence TEXT,
    entrega TEXT,
    soporte_hasta TEXT,
    proxima_accion TEXT NOT NULL DEFAULT '',
    proxima_fecha TEXT,
    cf_sitio TEXT NOT NULL DEFAULT '',          -- site_tag de Cloudflare Web Analytics
    notas TEXT NOT NULL DEFAULT '',
    creado TEXT NOT NULL,
    actualizado TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS proyectos_etapa ON proyectos (etapa, proxima_fecha);
CREATE TABLE IF NOT EXISTS pagos (
    id TEXT PRIMARY KEY,
    proyecto_id TEXT NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
    monto REAL NOT NULL CHECK (monto > 0),
    fecha TEXT NOT NULL,
    concepto TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS pendientes (
    id TEXT PRIMARY KEY,
    proyecto_id TEXT NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
    texto TEXT NOT NULL,
    hecho INTEGER NOT NULL DEFAULT 0,
    orden INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS visitas (
    proyecto_id TEXT NOT NULL REFERENCES proyectos(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    vistas INTEGER NOT NULL DEFAULT 0,
    visitas INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (proyecto_id, fecha)
);
CREATE TABLE IF NOT EXISTS visitas_detalle (
    proyecto_id TEXT PRIMARY KEY REFERENCES proyectos(id) ON DELETE CASCADE,
    datos TEXT NOT NULL,                        -- páginas, origen, dispositivos y países de los últimos 30 días
    actualizado TEXT NOT NULL
);
"""


def ahora() -> str:
    return dt.datetime.now(config.ZONA).replace(microsecond=0, tzinfo=None).isoformat()


def hoy() -> str:
    return dt.datetime.now(config.ZONA).date().isoformat()


def nuevo_id() -> str:
    return uuid.uuid4().hex[:16]


class Con:
    def __init__(self, crudo: sqlite3.Connection):
        self.crudo = crudo

    def todos(self, sql: str, params: tuple | list = ()) -> list[dict]:
        cur = self.crudo.execute(sql, tuple(params))
        if cur.description is None:
            return []
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, f)) for f in cur.fetchall()]

    def uno(self, sql: str, params: tuple | list = ()) -> dict | None:
        f = self.todos(sql, params)
        return f[0] if f else None

    def valor(self, sql: str, params: tuple | list = ()) -> Any:
        f = self.uno(sql, params)
        return next(iter(f.values())) if f else None

    def ejecuta(self, sql: str, params: tuple | list = ()) -> int:
        return self.crudo.execute(sql, tuple(params)).rowcount


class BaseDatos:
    def __init__(self, ruta: str):
        self.ruta = ruta
        self._candado = threading.Lock()

    def _abre(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.ruta, isolation_level=None, check_same_thread=False, timeout=15)
        c.execute("PRAGMA foreign_keys = ON")
        if self.ruta != ":memory:":
            c.execute("PRAGMA journal_mode = WAL")
        return c

    @contextmanager
    def tx(self, escritura: bool = True) -> Iterator[Con]:
        crudo = self._abre()
        if escritura:
            self._candado.acquire()
        try:
            crudo.execute("BEGIN IMMEDIATE" if escritura else "BEGIN")
            yield Con(crudo)
            crudo.execute("COMMIT")
        except Exception:
            try:
                crudo.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            if escritura:
                self._candado.release()
            crudo.close()

    def crea_esquema(self) -> None:
        crudo = self._abre()
        try:
            crudo.executescript(ESQUEMA)
            _migra(crudo)
        finally:
            crudo.close()
        from .mensajes import siembra_plantillas   # plantillas iniciales si la base es nueva
        from .prospectos import recupera_para_seguimiento
        with self.tx() as c:
            siembra_plantillas(c)
            recupera_para_seguimiento(c)


def _migra(crudo: sqlite3.Connection) -> None:
    """Actualiza bases creadas con versiones anteriores sin perder datos."""
    sql = crudo.execute("SELECT sql FROM sqlite_master WHERE name = 'plantillas'").fetchone()[0]
    if "'respuesta'" not in sql:      # v1.0: la tabla no aceptaba plantillas "Cuando contestan"
        crudo.executescript("""
            BEGIN;
            ALTER TABLE plantillas RENAME TO plantillas_v1;
            CREATE TABLE plantillas (
                id TEXT PRIMARY KEY,
                canal TEXT NOT NULL CHECK (canal IN ('whatsapp', 'correo', 'seguimiento', 'respuesta')),
                nombre TEXT NOT NULL,
                asunto TEXT NOT NULL DEFAULT '',
                cuerpo TEXT NOT NULL,
                activa INTEGER NOT NULL DEFAULT 1,
                orden INTEGER NOT NULL DEFAULT 0
            );
            INSERT INTO plantillas SELECT * FROM plantillas_v1;
            DROP TABLE plantillas_v1;
            COMMIT;
        """)
    sql = crudo.execute("SELECT sql FROM sqlite_master WHERE name = 'prospectos'").fetchone()[0]
    if "'sin_respuesta'" not in sql:  # v1.1: no existía el estado "No contestó"
        inicio = ESQUEMA.index("CREATE TABLE IF NOT EXISTS prospectos")
        fin = ESQUEMA.index(");", inicio) + 2
        nueva = ESQUEMA[inicio:fin].replace("CREATE TABLE IF NOT EXISTS prospectos", "CREATE TABLE prospectos_nueva")
        crudo.execute("PRAGMA foreign_keys = OFF")
        try:
            crudo.executescript(f"""
                BEGIN;
                {nueva}
                INSERT INTO prospectos_nueva SELECT * FROM prospectos;
                DROP TABLE prospectos;
                ALTER TABLE prospectos_nueva RENAME TO prospectos;
                CREATE INDEX IF NOT EXISTS prospectos_estado ON prospectos (estado, puntaje);
                CREATE INDEX IF NOT EXISTS prospectos_telefono ON prospectos (telefono);
                COMMIT;
            """)
        finally:
            crudo.execute("PRAGMA foreign_keys = ON")


_bd: BaseDatos | None = None


def bd() -> BaseDatos:
    global _bd
    if _bd is None:
        _bd = BaseDatos(config.RUTA_BD)
    return _bd


def usa(ruta: str) -> BaseDatos:
    global _bd
    _bd = BaseDatos(ruta)
    return _bd


# ------------------------------------------------------------ ajustes
PREDETERMINADOS = {
    "google_clave": "",
    "google_tipo": "demo",            # demo | completa
    "mi_nombre": "",
    "mi_negocio": "",
    "mi_telefono": "",
    "mi_sitio": "",
    "mi_video": "",
    "ciudad": "",
    "limite_whatsapp": "30",
    "limite_correos": "40",
    "dias_seguimiento": "4",
    "seguimientos": "2",
    "smtp_host": "smtp.gmail.com",
    "smtp_puerto": "587",
    "smtp_usuario": "",
    "smtp_clave": "",
    "cf_cuenta": "",
    "cf_token": "",
}
SECRETOS = {"google_clave", "smtp_clave", "cf_token"}


def ajustes(c: Con) -> dict[str, str]:
    a = dict(PREDETERMINADOS)
    for f in c.todos("SELECT clave, valor FROM ajustes"):
        if f["clave"] in a:
            a[f["clave"]] = f["valor"]
    return a


def guarda_ajuste(c: Con, clave: str, valor: str) -> None:
    c.ejecuta("INSERT INTO ajustes (clave, valor) VALUES (?, ?) "
              "ON CONFLICT (clave) DO UPDATE SET valor = excluded.valor", (clave, valor))
