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


def test_script_de_windows():
    s = A.script(1234, "Prospecta.exe", 8830)
    assert 'cd /d "%~dp0"' in s and 'PID eq 1234' in s
    assert 'move /y "Prospecta-nuevo.exe" "Prospecta.exe"' in s
    assert "PROSPECTA_PUERTO=8830" in s and s.isascii()
    # Sin ventana, "timeout" falla al instante: las pausas deben ser con ping
    assert "timeout" not in s and "ping -n 2 127.0.0.1" in s
    assert "PID eq" in s and "5678" not in s
    s2 = A.script(1234, "Prospecta.exe", 8830, padre=5678)
    assert 'PID eq 5678" /FI "IMAGENAME eq Prospecta.exe"' in s2
