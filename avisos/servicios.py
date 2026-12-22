"""Envío de avisos y registro de cada intento.

Ningún error de envío debe impedir que el alumno guarde su vale: los fallos
se anotan en el historial de avisos y se ven en el admin.
"""

import logging
import threading

from django.conf import settings
from django.db import close_old_connections

from . import mensajes
from .canales import ErrorEnvio, canal_para
from .models import Aviso, Destinatario

logger = logging.getLogger(__name__)


def enviar(destinatario, tipo, texto, vale=None):
    """Envía un texto a un destinatario y deja el registro. Regresa el Aviso."""
    aviso = Aviso(
        destinatario=destinatario,
        nombre_destinatario=destinatario.nombre,
        canal=destinatario.canal,
        tipo=tipo,
        vale=vale,
        texto=texto,
    )
    try:
        canal_para(destinatario.canal).enviar(destinatario.chat_id, texto)
    except ErrorEnvio as error:
        aviso.estado = Aviso.Estado.FALLIDO
        aviso.error = str(error)
    except Exception as error:  # nunca tumbar al que llama
        logger.exception("Error inesperado al enviar un aviso")
        aviso.estado = Aviso.Estado.FALLIDO
        aviso.error = f"Error inesperado: {error}"
    else:
        aviso.estado = Aviso.Estado.ENVIADO
    aviso.save()
    return aviso


def enviar_a_varios(destinatarios, tipo, texto, vale=None):
    return [enviar(d, tipo, texto, vale=vale) for d in destinatarios]


def _en_segundo_plano(funcion, *args):
    """Corre ``funcion`` sin hacer esperar al alumno.

    En las pruebas (AVISOS_EN_SEGUNDO_PLANO = False) corre en el momento.
    """
    if not getattr(settings, "AVISOS_EN_SEGUNDO_PLANO", True):
        funcion(*args)
        return

    def trabajo():
        try:
            funcion(*args)
        except Exception:
            logger.exception("Error al enviar avisos en segundo plano")
        finally:
            close_old_connections()

    threading.Thread(target=trabajo, daemon=True).start()


def avisar_vale_nuevo(vale):
    """Avisa a los destinatarios activos que llegó un vale nuevo."""
    destinatarios = list(
        Destinatario.objects.filter(activo=True, recibe_vales_nuevos=True)
    )
    if not destinatarios:
        return
    # El texto se arma aquí, con el vale ya guardado; el envío (lo lento)
    # va en segundo plano.
    texto = mensajes.texto_vale_nuevo(vale)
    _en_segundo_plano(
        enviar_a_varios, destinatarios, Aviso.Tipo.VALE_NUEVO, texto, vale
    )


def avisar_incidencia(incidencia):
    """Avisa a los destinatarios activos de una incidencia de prioridad alta."""
    destinatarios = list(
        Destinatario.objects.filter(activo=True, recibe_incidencias=True)
    )
    if not destinatarios:
        return
    texto = mensajes.texto_incidencia(incidencia)
    _en_segundo_plano(
        enviar_a_varios, destinatarios, Aviso.Tipo.INCIDENCIA, texto, incidencia.vale
    )


def avisar_mantenimiento(relojes, al_llegar, en_segundo_plano=True):
    """Avisa de los relojes por vencer o vencidos, en un solo mensaje.

    Llama a ``al_llegar`` si el mensaje le llegó al menos a una persona.
    """
    destinatarios = list(
        Destinatario.objects.filter(activo=True, recibe_mantenimiento=True)
    )
    if not destinatarios:
        return
    texto = mensajes.texto_mantenimiento(relojes)

    def trabajo():
        avisos = enviar_a_varios(destinatarios, Aviso.Tipo.MANTENIMIENTO, texto)
        if any(a.estado == Aviso.Estado.ENVIADO for a in avisos):
            al_llegar()

    if en_segundo_plano:
        _en_segundo_plano(trabajo)
    else:
        trabajo()


def enviar_resumen(hoy=None):
    """Envía el resumen del día. Regresa la lista de Avisos."""
    destinatarios = list(
        Destinatario.objects.filter(activo=True, recibe_resumen=True)
    )
    if not destinatarios:
        return []
    texto = mensajes.texto_resumen(hoy)
    return enviar_a_varios(destinatarios, Aviso.Tipo.RESUMEN, texto)


def enviar_prueba(destinatario):
    return enviar(
        destinatario,
        Aviso.Tipo.PRUEBA,
        mensajes.texto_prueba(destinatario),
    )
