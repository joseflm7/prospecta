"""Una base creada con la versión 1.0 se actualiza sin perder datos ni las plantillas que editaste."""
import sqlite3

from app import db, mensajes

ESQUEMA_V1 = db.ESQUEMA.replace("('whatsapp', 'correo', 'seguimiento', 'respuesta')", "('whatsapp', 'correo', 'seguimiento')")


def test_migra_base_v1(tmp_path):
    ruta = str(tmp_path / "v1.sqlite3")
    c = sqlite3.connect(ruta)
    c.executescript(ESQUEMA_V1)
    plantillas = [("a", "whatsapp", "Directo", "", mensajes.V1_DIRECTO), ("b", "whatsapp", "Mía", "", "Hola {nombre}, texto mío."),
                  ("c", "correo", "Correo", "Asunto", mensajes.V1_CORREO)]
    c.executemany("INSERT INTO plantillas (id, canal, nombre, asunto, cuerpo, activa, orden) VALUES (?, ?, ?, ?, ?, 1, 0)",
                  plantillas)
    c.execute("INSERT INTO ajustes VALUES ('mi_nombre', 'José')")
    c.commit()
    c.close()

    b = db.usa(ruta)
    b.crea_esquema()
    b.crea_esquema()                     # dos veces: no debe duplicar nada
    with b.tx(escritura=False) as con:
        pl = {p["id"]: p for p in con.todos("SELECT * FROM plantillas")}
        assert pl["a"]["cuerpo"] == mensajes.DIRECTO          # la de fábrica se actualiza
        assert pl["b"]["cuerpo"] == "Hola {nombre}, texto mío."   # la tuya no se toca
        assert pl["c"]["cuerpo"] == mensajes.CORREO
        assert sum(1 for p in pl.values() if p["canal"] == "respuesta") == 1
        assert db.ajustes(con)["mi_nombre"] == "José"
    with b.tx() as con:                  # ya acepta el nuevo tipo
        con.ejecuta("INSERT INTO plantillas (id, canal, nombre, cuerpo) VALUES ('z', 'respuesta', 'Otra', 'Texto largo')")
