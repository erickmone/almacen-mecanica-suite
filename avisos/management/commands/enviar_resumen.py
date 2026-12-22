from datetime import date

from django.core.management.base import BaseCommand, CommandError

from avisos import servicios
from avisos.models import Aviso
from maquinas.servicios import revisar_relojes


class Command(BaseCommand):
    help = (
        "Envía el resumen del día (vales para mañana y atrasados) a los "
        "destinatarios que lo reciben, y avisa de los mantenimientos por "
        "vencer. Prográmalo para las 20:00."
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

        self.enviar_resumen(hoy)
        # Los relojes que van por días no dependen de que alguien use el
        # sistema; por eso se revisan aquí.
        relojes = revisar_relojes(en_segundo_plano=False)
        if relojes:
            self.stdout.write(f"Mantenimientos por avisar: {len(relojes)}")

    def enviar_resumen(self, hoy):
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
