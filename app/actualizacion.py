"""Actualización automática de Prospecta.exe desde GitHub Releases.

1. Al abrir, la interfaz pregunta si hay versión nueva (se consulta GitHub como mucho cada 6 horas).
2. Si tú das clic en "Actualizar", se descarga el .exe nuevo, se comprueba su huella SHA-256
   (publicada junto al .exe) y un pequeño script espera a que el programa se cierre, cambia el
   archivo y lo vuelve a abrir en el mismo puerto. Tus datos no se tocan: viven en otra carpeta.
"""
from __future__ import annotations

import hashlib
import os
import re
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


def script(pid: int, nombre: str, puerto: int, padre: int = 0) -> str:
    """Script de Windows: espera a que se cierre Prospecta, cambia el .exe y lo vuelve a abrir.

    Va en la misma carpeta que el .exe y usa %~dp0 para no escribir la ruta (que puede tener acentos).
    - Corre sin ventana, y ahí el comando "timeout" falla al instante; por eso las pausas se hacen con "ping".
    - Prospecta.exe son dos procesos (el que descomprime y el programa); se espera a que terminen los dos,
      porque mientras el primero siga abierto Windows no deja reemplazar el archivo.
    - Deja un registro en actualiza-prospecta.log por si algo falla.
    """
    espera_padre = ""
    if padre:
        espera_padre = (f'tasklist /FI "PID eq {padre}" /FI "IMAGENAME eq {nombre}" 2>NUL | find "{padre}" >NUL\n'
                        "if not errorlevel 1 (set /a vueltas+=1 & ping -n 2 127.0.0.1 >NUL & "
                        "if !vueltas! lss 60 goto espera)\n")
    return f"""@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
echo %date% %time% Actualizando Prospecta>> "actualiza-prospecta.log"
set /a vueltas=0
:espera
tasklist /FI "PID eq {pid}" 2>NUL | find "{pid}" >NUL
if not errorlevel 1 (set /a vueltas+=1 & ping -n 2 127.0.0.1 >NUL & if !vueltas! lss 60 goto espera)
{espera_padre}set /a intentos=0
:cambia
move /y "Prospecta-nuevo.exe" "{nombre}" >NUL 2>&1
if errorlevel 1 (
  set /a intentos+=1
  if !intentos! lss 60 (ping -n 2 127.0.0.1 >NUL & goto cambia)
  echo %date% %time% No se pudo reemplazar {nombre}: sigue en uso o sin permiso>> "actualiza-prospecta.log"
) else (
  echo %date% %time% Listo>> "actualiza-prospecta.log"
)
set PROSPECTA_PUERTO={puerto}
set PROSPECTA_SIN_NAVEGADOR=1
start "" "{nombre}"
del "%~f0"
"""


def instala(info: dict, puerto: int) -> None:
    """Descarga, deja listo el cambio y cierra este proceso. Solo en el .exe de Windows."""
    if not puede_instalar():
        raise ErrorFuente("La actualización automática solo funciona en Prospecta.exe para Windows.")
    exe = Path(sys.executable).resolve()
    if not os.access(exe.parent, os.W_OK):
        raise ErrorFuente(f"No tengo permiso para cambiar el programa en {exe.parent}. "
                          "Mueve Prospecta.exe a tu carpeta de Descargas o Documentos.")
    if not re.fullmatch(r"[\w .()\-]+\.exe", exe.name, re.ASCII):
        raise ErrorFuente(f'Cámbiale el nombre al programa a "Prospecta.exe" (ahora se llama "{exe.name}") y vuelve a intentar.')
    descarga(info, exe)
    bat = exe.with_name("actualiza-prospecta.cmd")
    bat.write_text(script(os.getpid(), exe.name, puerto, os.getppid()), encoding="ascii")
    banderas = 0x00000008 | 0x00000200 | 0x08000000   # DETACHED_PROCESS | NEW_PROCESS_GROUP | NO_WINDOW
    subprocess.Popen(["cmd", "/c", str(bat)], creationflags=banderas, close_fds=True)
    threading.Timer(1.0, lambda: os._exit(0)).start()   # deja que la respuesta llegue al navegador
