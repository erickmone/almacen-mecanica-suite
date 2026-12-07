from datetime import date

from django.core.management.base import BaseCommand, CommandError

from avisos import servicios
from avisos.models import Aviso


class Command(BaseCommand):
    help = (
        "Envía el resumen del día (vales para mañana y atrasados) a los "
        "destinatarios que lo reciben. Prográmalo para las 20:00."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--fecha",
            help="Día del resumen en formato AAAA-MM-DD (por omisión, hoy).",
        )

    def handle(self, *args, **opciones):
        hoy = None
        if opciones.get("fecha"):
            try:
                hoy = date.fromisoformat(opciones["fecha"])
            except ValueError:
                raise CommandError("La fecha debe ir como AAAA-MM-DD.")

        avisos = servicios.enviar_resumen(hoy)
        if not avisos:
            self.stdout.write(
                "No hay destinatarios activos que reciban el resumen."
            )
            return

        for aviso in avisos:
            if aviso.estado == Aviso.Estado.ENVIADO:
                self.stdout.write(
                    self.style.SUCCESS(f"Enviado a {aviso.nombre_destinatario}")
                )
            else:
                self.stdout.write(
                    self.style.ERROR(
                        f"Falló con {aviso.nombre_destinatario}: {aviso.error}"
                    )
                )
