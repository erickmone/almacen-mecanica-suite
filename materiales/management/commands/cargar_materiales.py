from django.core.management.base import BaseCommand
from django.db import transaction

from materiales.catalogo_inicial import cargar
from materiales.models import ComponenteKit, Material, SeccionMaterial


class Command(BaseCommand):
    help = (
        "Carga o restaura el catálogo inicial de secciones, materiales y kits. "
        "No borra materiales que hayas agregado por tu cuenta."
    )

    def handle(self, *args, **options):
        with transaction.atomic():
            total = cargar(SeccionMaterial, Material, ComponenteKit)
        self.stdout.write(self.style.SUCCESS(
            f"Catálogo cargado: {SeccionMaterial.objects.count()} secciones y {total} materiales."
        ))
