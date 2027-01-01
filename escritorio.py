"""Prospecta en tu computadora.

Arranca el programa y lo abre en tu navegador. Tus prospectos, notas y claves se guardan en un archivo
de esta computadora; nada se sube a ningún servidor (salvo las búsquedas que tú haces a Google u OpenStreetMap).

Uso:  python escritorio.py          (o el ejecutable Prospecta.exe en Windows)
"""
from __future__ import annotations

import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path


def carpeta_datos() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Prospecta"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "Prospecta"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "prospecta"
    base.mkdir(parents=True, exist_ok=True)
    return base


def puerto_libre(preferido: int = 8830) -> int:
    for puerto in range(preferido, preferido + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", puerto)) != 0:
                return puerto
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ya_abierto(puerto: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/api/salud", timeout=1) as r:
            return b'"ok"' in r.read()
    except OSError:
        return False


def abrir_cuando_este_listo(url: str) -> None:
    for _ in range(80):
        try:
            urllib.request.urlopen(url + "api/salud", timeout=1)
            break
        except OSError:
            time.sleep(0.25)
    if not os.environ.get("PROSPECTA_SIN_NAVEGADOR"):
        webbrowser.open(url)


def main() -> None:
    if len(sys.argv) > 3 and sys.argv[1] == "--reemplaza":      # lo pide la versión anterior al actualizarse
        from app.actualizacion import desde_argumentos
        desde_argumentos(sys.argv[2:])
        return
    if getattr(sys, "frozen", False):
        from app.actualizacion import limpia_sobrantes
        threading.Thread(target=limpia_sobrantes, args=(Path(sys.executable).resolve(),), daemon=True).start()
    datos = carpeta_datos()
    os.environ.setdefault("PROSPECTA_DB", str(datos / "prospecta.sqlite3"))   # antes de importar la app

    # Si ya está abierto (por ejemplo, le diste doble clic otra vez), solo abre el navegador
    preferido = int(os.environ.get("PROSPECTA_PUERTO") or 8830)
    if ya_abierto(preferido):
        webbrowser.open(f"http://127.0.0.1:{preferido}/")
        return

    import uvicorn
    from app.main import app

    puerto = int(os.environ.get("PROSPECTA_PUERTO") or puerto_libre(preferido))
    url = f"http://127.0.0.1:{puerto}/"
    print("=" * 64)
    print(" Prospecta · buscador de clientes")
    print(f" Abierto en: {url}")
    print(f" Tus datos se guardan en: {datos}")
    print(" Para salir, cierra esta ventana.")
    print("=" * 64)
    threading.Thread(target=abrir_cuando_este_listo, args=(url,), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=puerto, log_level="warning")   # solo esta computadora puede entrar


if __name__ == "__main__":
    main()
