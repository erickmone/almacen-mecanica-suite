from django.core.management.base import BaseCommand, CommandError

from avisos.canales import CanalTelegram, ErrorEnvio


class Command(BaseCommand):
    help = (
        "Muestra el número de chat de las personas que le escribieron al bot "
        "hace poco. Úsalo para dar de alta a un destinatario."
    )

    def handle(self, *args, **opciones):
        canal = CanalTelegram()
        try:
            datos_bot = canal.llamar("getMe")
            chats = canal.chats_recientes()
        except ErrorEnvio as error:
            raise CommandError(str(error))

        self.stdout.write(f"Bot: @{datos_bot.get('username', '?')}")
        if not chats:
            self.stdout.write(
                "Nadie le ha escrito al bot en las últimas horas. Pide a la "
                "persona que abra el bot en Telegram, pulse Iniciar y le "
                "mande cualquier mensaje; luego vuelve a correr este comando."
            )
            return

        self.stdout.write("Número de chat    Nombre")
        for chat_id, nombre in chats.items():
            self.stdout.write(f"{chat_id:<17} {nombre}")
