"""Direcciones con las que se puede abrir la plataforma en la red local.

Django rechaza las direcciones que no conoce. Aquí se juntan las de siempre, las
que tiene esta computadora al arrancar y las que se escriban en
``hosts_permitidos.txt``, para no editar ``settings.py`` en cada instalación.
"""

import os
import socket
from urllib.parse import urlsplit


def _limpiar(texto):
    """Deja solo el nombre o la IP: «http://192.168.1.98:8000/» → «192.168.1.98»."""
    texto = texto.split("#")[0].strip()
    if not texto:
        return ""
    if "//" not in texto:
        texto = f"//{texto}"
    try:
        return urlsplit(texto).hostname or ""
    except ValueError:
        return ""


def direcciones_propias():
    """Las IP de esta computadora. Vacío si no está conectada a una red."""
    direcciones = set()
    try:
        direcciones.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    # La que se usa para salir a la red. Un «connect» UDP no envía nada.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conexion:
            conexion.connect(("10.255.255.255", 1))
            direcciones.add(conexion.getsockname()[0])
    except OSError:
        pass
    return direcciones


def direcciones_escritas(archivo):
    """Las de ``hosts_permitidos.txt`` (una por renglón) y DJANGO_ALLOWED_HOSTS."""
    renglones = os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",")
    if archivo.exists():
        renglones += archivo.read_text(encoding="utf-8-sig").splitlines()
    return {host for host in map(_limpiar, renglones) if host}


def hosts_permitidos(archivo, *fijos):
    return sorted({*fijos, *direcciones_propias(), *direcciones_escritas(archivo)})
