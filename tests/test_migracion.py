"""Una base creada con la versión 1.0 se actualiza sin perder datos ni las plantillas que editaste."""
import sqlite3

from app import db, mensajes

ESQUEMA_V1 = (db.ESQUEMA.replace("('whatsapp', 'correo', 'seguimiento', 'respuesta')", "('whatsapp', 'correo', 'seguimiento')")
              .replace("'no_interesado', 'sin_respuesta', 'sin_whatsapp',", "'no_interesado', 'sin_whatsapp',"))


def test_migra_base_v1(tmp_path):
    ruta = str(tmp_path / "v1.sqlite3")
    c = sqlite3.connect(ruta)
    c.executescript(ESQUEMA_V1)
    plantillas = [("a", "whatsapp", "Directo", "", mensajes.V1_DIRECTO), ("b", "whatsapp", "Mía", "", "Hola {nombre}, texto mío."),
                  ("c", "correo", "Correo", "Asunto", mensajes.V1_CORREO)]
    c.executemany("INSERT INTO plantillas (id, canal, nombre, asunto, cuerpo, activa, orden) VALUES (?, ?, ?, ?, ?, 1, 0)",
                  plantillas)
    c.execute("INSERT INTO ajustes VALUES ('mi_nombre', 'José')")
    c.execute("INSERT INTO prospectos (id, fuente, fuente_id, nombre, telefono, estado, creado, actualizado) "
              "VALUES ('p1', 'google', 'g1', 'Taller Paco', '2871112222', 'contactado', '2026-12-01', '2026-12-01')")
    c.execute("INSERT INTO actividad VALUES ('a1', 'p1', 'whatsapp_enviado', '', '2026-12-01')")
    assert "sin_respuesta" not in c.execute("SELECT sql FROM sqlite_master WHERE name='prospectos'").fetchone()[0]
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
    with b.tx() as con:                  # prospectos y su historial se conservan, y acepta el estado nuevo
        assert con.valor("SELECT nombre FROM prospectos WHERE id = 'p1'") == "Taller Paco"
        assert con.valor("SELECT COUNT(*) FROM actividad WHERE prospecto_id = 'p1'") == 1
        con.ejecuta("UPDATE prospectos SET estado = 'sin_respuesta' WHERE id = 'p1'")
        con.ejecuta("DELETE FROM prospectos WHERE id = 'p1'")   # la relación con actividad sigue funcionando
        assert con.valor("SELECT COUNT(*) FROM actividad") == 0
    with b.tx() as con:                  # ya acepta el nuevo tipo
        con.ejecuta("INSERT INTO plantillas (id, canal, nombre, cuerpo) VALUES ('z', 'respuesta', 'Otra', 'Texto largo')")
