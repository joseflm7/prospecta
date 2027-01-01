import hashlib

import httpx
import pytest

from app import actualizacion as A
from app.fuentes import ErrorFuente
from tests.conftest import CABECERAS

EXE = b"MZ" + b"\x00" * 5000
BASE = "https://github.com/joseflm7/prospecta/releases/download/v9.0.0/"


def falso_github(exe=EXE, huella=None, version="v9.0.0", estado=200):
    huella = huella if huella is not None else hashlib.sha256(exe).hexdigest()

    def f(req: httpx.Request):
        if req.url.host == "api.github.com":
            if estado != 200:
                return httpx.Response(estado, json={})
            return httpx.Response(200, json={"tag_name": version, "body": "Novedades", "assets": [
                {"name": "Prospecta.exe", "browser_download_url": BASE + "Prospecta.exe"},
                {"name": "Prospecta.exe.sha256", "browser_download_url": BASE + "Prospecta.exe.sha256"}]})
        if req.url.path.endswith(".sha256"):
            return httpx.Response(200, text=f"{huella}  Prospecta.exe\n")
        return httpx.Response(200, content=exe)
    return f


@pytest.fixture
def github(monkeypatch):
    A._cache.update(cuando=0.0, datos=None)
    estado = {"f": falso_github()}
    monkeypatch.setattr(A, "cliente", lambda transporte=None, timeout=30:
                        httpx.Client(transport=httpx.MockTransport(lambda r: estado["f"](r))))
    yield estado
    A._cache.update(cuando=0.0, datos=None)


def test_compara_versiones():
    assert A.numero("v1.10.0") > A.numero("1.9.9")
    assert A.numero("v1.3.0") == (1, 3, 0)
    assert A.numero("") == (0,)


def test_detecta_version_nueva(api, github):
    r = api.get("/api/actualizacion").json()
    assert r["hay"] is True and r["ultima"] == "9.0.0" and r["actual"] == "1.5.1"
    assert r["puede_instalar"] is False          # en pruebas no es el .exe de Windows
    github["f"] = falso_github(version="v1.5.1")
    assert api.get("/api/actualizacion?forzar=true").json()["hay"] is False


def test_sin_internet_no_truena(api, github):
    github["f"] = falso_github(estado=500)
    r = api.get("/api/actualizacion").json()
    assert r["hay"] is False and "error" in r


def test_instalar_fuera_de_windows(api, github):
    r = api.post("/api/actualizacion/instalar", headers=CABECERAS)
    assert r.status_code == 400 and "Windows" in r.json()["detail"]


def test_descarga_verifica_huella(github, tmp_path):
    info = A.ultima("1.0.0")
    nuevo = A.descarga(info, tmp_path / "Prospecta.exe")
    assert nuevo.read_bytes() == EXE

    A._cache.update(cuando=0.0, datos=None)
    github["f"] = falso_github(huella="0" * 64)
    with pytest.raises(ErrorFuente):
        A.descarga(A.ultima("1.0.0"), tmp_path / "Prospecta.exe")
    assert not (tmp_path / "Prospecta-nuevo.exe").exists()


def test_rechaza_archivo_que_no_es_exe(github, tmp_path):
    github["f"] = falso_github(exe=b"<html>no</html>")
    with pytest.raises(ErrorFuente):
        A.descarga(A.ultima("1.0.0"), tmp_path / "Prospecta.exe")


def test_rechaza_descargas_de_otro_lado(tmp_path):
    with pytest.raises(ErrorFuente):
        A.descarga({"exe": "https://otro.com/x.exe", "huella": BASE + "Prospecta.exe.sha256"}, tmp_path / "P.exe")


def test_reemplaza_copia_y_abre_la_version_nueva(tmp_path, monkeypatch):
    viejo, nuevo = tmp_path / "Prospecta.exe", tmp_path / "Prospecta-nuevo.exe"
    viejo.write_bytes(b"MZ viejo")
    nuevo.write_bytes(b"MZ nuevo")
    abiertos = []
    monkeypatch.setattr(A.subprocess, "Popen", lambda args, **kw: abiertos.append((args, kw["env"])))
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", "C:/temp/_MEI123")
    assert A.reemplaza(nuevo, viejo, [], 8830) == viejo
    assert viejo.read_bytes() == b"MZ nuevo"
    (args, env), = abiertos
    assert args == [str(viejo)] and env["PROSPECTA_PUERTO"] == "8830" and env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert "_PYI_APPLICATION_HOME_DIR" not in env
    assert "Listo" in (tmp_path / "actualiza-prospecta.log").read_text(encoding="utf-8")


def test_si_no_puede_reemplazar_abre_la_nueva(tmp_path, monkeypatch):
    viejo, nuevo = tmp_path / "Prospecta.exe", tmp_path / "Prospecta-nuevo.exe"
    nuevo.write_bytes(b"MZ nuevo")
    abiertos = []
    monkeypatch.setattr(A.subprocess, "Popen", lambda args, **kw: abiertos.append(args))
    monkeypatch.setattr(A.shutil, "copyfile", lambda *a: (_ for _ in ()).throw(PermissionError("en uso")))
    monkeypatch.setattr(A.time, "sleep", lambda s: None)
    assert A.reemplaza(nuevo, viejo, [], 8830) == nuevo
    assert abiertos == [[str(nuevo)]]
    assert "No se pudo reemplazar" in (tmp_path / "actualiza-prospecta.log").read_text(encoding="utf-8")


def test_limpia_la_copia_de_descarga(tmp_path):
    import os
    copia = tmp_path / "Prospecta-nuevo.exe"
    copia.write_bytes(b"x")
    A.limpia_sobrantes(tmp_path / "Prospecta.exe")
    assert copia.exists()                        # recién descargada: no se toca
    os.utime(copia, (0, 0))
    A.limpia_sobrantes(tmp_path / "Prospecta.exe")
    assert not copia.exists()
