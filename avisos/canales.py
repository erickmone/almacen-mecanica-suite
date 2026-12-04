"""Canales de envío.

Cada canal sabe mandar un texto a un número de chat. El resto del sistema
no sabe si es Telegram o WhatsApp: solo llama a ``canal_para(...).enviar``.
Para agregar WhatsApp después basta con escribir otra clase con el mismo
método ``enviar`` y registrarla en ``CANALES``.
"""

import json
import urllib.error
import urllib.request

from django.conf import settings

from .models import Canal

# Telegram no acepta mensajes de más de 4096 caracteres.
LIMITE_TELEGRAM = 4096


class ErrorEnvio(Exception):
    """El mensaje no se pudo enviar. El texto explica por qué."""


class CanalTelegram:
    url_api = "https://api.telegram.org"

    def token(self):
        token = getattr(settings, "TELEGRAM_BOT_TOKEN", "") or ""
        if not token.strip():
            raise ErrorEnvio(
                "Falta la clave del bot. Pon el token de BotFather en el "
                "archivo telegram_token.txt (junto a manage.py) o en la "
                "variable TELEGRAM_BOT_TOKEN y reinicia el servidor."
            )
        return token.strip()

    def llamar(self, metodo, datos=None):
        """Llama a la API de Telegram y regresa el campo ``result``."""
        url = f"{self.url_api}/bot{self.token()}/{metodo}"
        cuerpo = json.dumps(datos or {}).encode("utf-8")
        peticion = urllib.request.Request(
            url,
            data=cuerpo,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(peticion, timeout=15) as respuesta:
                contenido = json.loads(respuesta.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            try:
                detalle = json.loads(error.read().decode("utf-8"))
                motivo = detalle.get("description", str(error))
            except Exception:
                motivo = str(error)
            raise ErrorEnvio(self.explicar(error.code, motivo)) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise ErrorEnvio(
                "No hay conexión con Telegram. Revisa que el servidor tenga "
                f"internet. ({error})"
            ) from error

        if not contenido.get("ok"):
            raise ErrorEnvio(
                self.explicar(
                    contenido.get("error_code"),
                    contenido.get("description", "respuesta inesperada"),
                )
            )
        return contenido.get("result")

    @staticmethod
    def explicar(codigo, motivo):
        if codigo == 401:
            return f"El token del bot no es válido. Revísalo. ({motivo})"
        if codigo == 400 and "chat not found" in str(motivo).lower():
            return (
                "Telegram no encuentra ese número de chat. La persona debe "
                f"abrir el bot y pulsar Iniciar. ({motivo})"
            )
        if codigo == 403:
            return (
                "La persona bloqueó el bot o nunca lo inició. Debe abrir el "
                f"bot y pulsar Iniciar. ({motivo})"
            )
        return f"Telegram rechazó el mensaje: {motivo}"

    def enviar(self, chat_id, texto):
        if len(texto) > LIMITE_TELEGRAM:
            aviso = "\n… (mensaje recortado)"
            texto = texto[: LIMITE_TELEGRAM - len(aviso)] + aviso
        self.llamar(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": texto,
                "disable_web_page_preview": True,
            },
        )

    def chats_recientes(self):
        """Personas y grupos que le escribieron al bot hace poco."""
        chats = {}
        for actualizacion in self.llamar("getUpdates") or []:
            mensaje = (
                actualizacion.get("message")
                or actualizacion.get("edited_message")
                or actualizacion.get("channel_post")
                or (actualizacion.get("my_chat_member") or {})
            )
            chat = mensaje.get("chat") if isinstance(mensaje, dict) else None
            if not chat:
                continue
            nombre = (
                chat.get("title")
                or " ".join(
                    filter(None, [chat.get("first_name"), chat.get("last_name")])
                )
                or chat.get("username")
                or "(sin nombre)"
            )
            chats[str(chat["id"])] = nombre
        return chats


CANALES = {
    Canal.TELEGRAM: CanalTelegram(),
}


def canal_para(clave):
    try:
        return CANALES[clave]
    except KeyError:
        raise ErrorEnvio(f"El canal {clave} todavía no está disponible.")
