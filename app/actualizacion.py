"""Actualización automática de Prospecta.exe desde GitHub Releases.

1. Al abrir, la interfaz pregunta si hay versión nueva (se consulta GitHub como mucho cada 6 horas).
2. Si tú das clic en "Actualizar", se descarga el .exe nuevo y se comprueba su huella SHA-256
   (publicada junto al .exe). Luego se abre la versión nueva con "--reemplaza": espera a que la vieja se
   cierre, se copia encima de ella y la vuelve a abrir en el mismo puerto. Tus datos no se tocan.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

from .fuentes import ErrorFuente, cliente

REPO = "joseflm7/prospecta"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
DESCARGAS = f"https://github.com/{REPO}/releases/download/"
CADA = 6 * 3600

_cache: dict = {"cuando": 0.0, "datos": None}
_candado = threading.Lock()


def numero(v: str) -> tuple[int, ...]:
    """'v1.10.2' → (1, 10, 2). Lo que no sea número se ignora."""
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3]) or (0,)


def puede_instalar() -> bool:
    """Solo el .exe de Windows se reemplaza solo; desde el código fuente se actualiza con git."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def ultima(actual: str, transporte: httpx.BaseTransport | None = None, forzar: bool = False) -> dict:
    with _candado:
        if not forzar and _cache["datos"] and time.time() - _cache["cuando"] < CADA:
            datos = _cache["datos"]
        else:
            with cliente(transporte, timeout=15) as http:
                r = http.get(API, headers={"Accept": "application/vnd.github+json"})
            if r.status_code == 404:
                raise ErrorFuente("No se encontró ninguna versión publicada.")
            if r.status_code >= 400:
                raise ErrorFuente(f"GitHub respondió {r.status_code}. Intenta más tarde.")
            j = r.json()
            activos = {a.get("name"): a.get("browser_download_url", "") for a in j.get("assets", [])}
            datos = {"ultima": (j.get("tag_name") or "").lstrip("v"), "notas": (j.get("body") or "")[:2000],
                     "exe": activos.get("Prospecta.exe", ""), "huella": activos.get("Prospecta.exe.sha256", "")}
            _cache.update(cuando=time.time(), datos=datos)
    return {"actual": actual, **datos, "hay": numero(datos["ultima"]) > numero(actual),
            "puede_instalar": puede_instalar() and bool(datos["exe"]) and bool(datos["huella"]),
            "pagina": f"https://github.com/{REPO}/releases/latest"}


def descarga(info: dict, destino: Path, transporte: httpx.BaseTransport | None = None) -> Path:
    """Baja el .exe nuevo junto a destino y comprueba que sea el que publicó GitHub Actions."""
    for url in (info.get("exe", ""), info.get("huella", "")):
        if not url.startswith(DESCARGAS):
            raise ErrorFuente("La dirección de descarga no es la de Prospecta en GitHub.")
    nuevo = destino.with_name("Prospecta-nuevo.exe")
    h = hashlib.sha256()
    with cliente(transporte, timeout=180) as http:
        rh = http.get(info["huella"])
        partes = rh.text.strip().split() if rh.status_code < 400 else []
        esperada = partes[0].lower() if partes else ""
        with http.stream("GET", info["exe"]) as r:
            if r.status_code >= 400:
                raise ErrorFuente(f"No se pudo descargar la versión nueva (GitHub respondió {r.status_code}).")
            with open(nuevo, "wb") as f:
                for trozo in r.iter_bytes(1 << 16):
                    h.update(trozo)
                    f.write(trozo)
    with open(nuevo, "rb") as f:
        cabeza = f.read(2)
    if not re.fullmatch(r"[0-9a-f]{64}", esperada) or h.hexdigest() != esperada or cabeza != b"MZ":
        nuevo.unlink(missing_ok=True)
        raise ErrorFuente("La descarga llegó incompleta o no coincide con la versión publicada. Intenta otra vez.")
    return nuevo


# ------------------------------------------------------------------ cambio del programa
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NEW_CONSOLE = 0x00000010
CREATE_NO_WINDOW = 0x08000000


def entorno_limpio(**extra: str) -> dict:
    """Variables para abrir OTRO Prospecta.exe desde este.

    PyInstaller deja variables que harían que el programa nuevo crea ser parte de este (y use su carpeta
    temporal, que desaparece al cerrarse). PYINSTALLER_RESET_ENVIRONMENT le pide arrancar desde cero.
    """
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI") and k not in ("_MEIPASS2", "_MEIPASS")}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    env.update(extra)
    return env


def espera_que_terminen(pids: list[int], segundos: float = 90) -> bool:
    """Espera a que se cierren esos procesos (Windows). True si todos terminaron."""
    if sys.platform != "win32":
        return True
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = ctypes.c_void_p
    limite = time.time() + segundos
    for pid in pids:
        if not pid:
            continue
        h = k32.OpenProcess(0x00100000, False, pid)          # SYNCHRONIZE
        if not h:
            continue                                         # ya no existe
        try:
            restante = max(0, int((limite - time.time()) * 1000))
            if k32.WaitForSingleObject(ctypes.c_void_p(h), restante) != 0:
                return False
        finally:
            k32.CloseHandle(ctypes.c_void_p(h))
    return True


def _anota(carpeta: Path, texto: str) -> None:
    try:
        with open(carpeta / "actualiza-prospecta.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {texto}\n")
    except OSError:
        pass


def reemplaza(nuevo: Path, viejo: Path, pids: list[int], puerto: int) -> Path:
    """Lo corre el programa NUEVO (Prospecta-nuevo.exe --reemplaza ...): espera a que el viejo se cierre,
    se copia encima de él y lo abre. Devuelve el programa que quedó abierto."""
    carpeta = viejo.parent
    _anota(carpeta, f"Actualizando {viejo.name}")
    if not espera_que_terminen(pids):
        _anota(carpeta, "El programa anterior no se cerró a tiempo")
    abrir = nuevo
    for _ in range(60):
        try:
            shutil.copyfile(nuevo, viejo)
            abrir = viejo
            _anota(carpeta, "Listo")
            break
        except OSError as e:
            ultimo = e
            time.sleep(1)
    else:
        _anota(carpeta, f"No se pudo reemplazar {viejo.name} ({ultimo}); se abre la versión nueva desde {nuevo.name}")
    subprocess.Popen([str(abrir)], cwd=str(carpeta), close_fds=True,
                     creationflags=(CREATE_NEW_CONSOLE | CREATE_NEW_PROCESS_GROUP) if sys.platform == "win32" else 0,
                     env=entorno_limpio(PROSPECTA_PUERTO=str(puerto), PROSPECTA_SIN_NAVEGADOR="1"))
    return abrir


def desde_argumentos(args: list[str]) -> None:
    """Prospecta-nuevo.exe --reemplaza <ruta del viejo> <puerto> <pid> [<pid> ...]"""
    viejo, puerto, pids = Path(args[0]), int(args[1]), [int(x) for x in args[2:]]
    reemplaza(Path(sys.executable).resolve(), viejo, pids, puerto)


def limpia_sobrantes(exe: Path) -> None:
    """Al abrir la versión nueva, borra la copia de descarga que ya no se usa."""
    sobrante = exe.with_name("Prospecta-nuevo.exe")
    if exe.name == sobrante.name or not sobrante.exists():
        return
    try:
        if time.time() - sobrante.stat().st_mtime < 120:      # una descarga reciente no se toca
            return
    except OSError:
        return
    for _ in range(20):
        try:
            sobrante.unlink()
            return
        except OSError:
            time.sleep(1)


def instala(info: dict, puerto: int) -> None:
    """Descarga, abre la versión nueva para que reemplace a esta y cierra este proceso. Solo en el .exe de Windows."""
    if not puede_instalar():
        raise ErrorFuente("La actualización automática solo funciona en Prospecta.exe para Windows.")
    exe = Path(sys.executable).resolve()
    if not os.access(exe.parent, os.W_OK):
        raise ErrorFuente(f"No tengo permiso para cambiar el programa en {exe.parent}. "
                          "Mueve Prospecta.exe a tu carpeta de Descargas o Documentos.")
    if not re.fullmatch(r"[\w .()\-]+\.exe", exe.name, re.ASCII):
        raise ErrorFuente(f'Cámbiale el nombre al programa a "Prospecta.exe" (ahora se llama "{exe.name}") y vuelve a intentar.')
    nuevo = descarga(info, exe)
    # Este programa son dos procesos (el que descomprime y Python): el nuevo espera a que terminen los dos
    subprocess.Popen([str(nuevo), "--reemplaza", str(exe), str(puerto), str(os.getpid()), str(os.getppid())],
                     cwd=str(exe.parent), close_fds=True, creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
                     env=entorno_limpio())
    threading.Timer(1.0, lambda: os._exit(0)).start()   # deja que la respuesta llegue al navegador
