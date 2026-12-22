"""Prepara las fotos de las incidencias antes de guardarlas.

Cada foto se endereza, se reduce y se vuelve a guardar como JPEG. Así no llena
el disco y pierde los datos ocultos del celular, como el lugar donde se tomó.
"""

from io import BytesIO
from typing import NamedTuple

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAXIMO_POR_ENVIO = 5
MAXIMO_MB = 25
LADO_FOTO = 1600
LADO_MINIATURA = 400

# El iPhone guarda en HEIC, pero convierte a JPEG al pedirle estos formatos.
FORMATOS = ("JPEG", "PNG", "WEBP")
TIPOS_ACEPTADOS = "image/jpeg,image/png,image/webp"


class ErrorFoto(Exception):
    """La foto no se puede usar; el mensaje se le muestra tal cual a la persona."""


class FotoLista(NamedTuple):
    imagen: ContentFile
    miniatura: ContentFile


def _jpeg(imagen, lado, calidad):
    copia = imagen.copy()
    copia.thumbnail((lado, lado), Image.Resampling.LANCZOS)
    salida = BytesIO()
    copia.save(salida, "JPEG", quality=calidad, optimize=True)
    return ContentFile(salida.getvalue())


def _sin_transparencia(imagen):
    if imagen.mode in ("RGBA", "LA", "PA") or "transparency" in imagen.info:
        imagen = imagen.convert("RGBA")
        fondo = Image.new("RGB", imagen.size, "white")
        fondo.paste(imagen, mask=imagen.getchannel("A"))
        return fondo
    return imagen.convert("RGB")


def preparar(archivo):
    """Regresa la foto reducida y su miniatura."""
    if archivo.size > MAXIMO_MB * 1024 * 1024:
        raise ErrorFoto(f"«{archivo.name}» pesa más de {MAXIMO_MB} MB.")
    try:
        with Image.open(archivo, formats=FORMATOS) as original:
            # Solo en JPEG: la lee ya reducida, para gastar menos memoria.
            original.draft("RGB", (LADO_FOTO, LADO_FOTO))
            imagen = _sin_transparencia(ImageOps.exif_transpose(original))
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        raise ErrorFoto(
            f"«{archivo.name}» no se pudo leer como foto. Usa una imagen JPG o PNG."
        ) from error
    return FotoLista(_jpeg(imagen, LADO_FOTO, 82), _jpeg(imagen, LADO_MINIATURA, 75))
