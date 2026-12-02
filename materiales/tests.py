from django.core.management import call_command
from django.test import TestCase

from materiales.models import ComponenteKit, Material, SeccionMaterial


class CatalogoInicialTests(TestCase):

    def test_base_nueva_trae_el_catalogo(self):
        # La base de pruebas se crea desde cero, como una instalación nueva.
        self.assertEqual(SeccionMaterial.objects.count(), 5)
        self.assertEqual(Material.objects.count(), 25)
        self.assertEqual(ComponenteKit.objects.count(), 27)
        kit = Material.objects.get(nombre="Kit Fresadora")
        self.assertEqual(kit.componentes.get(nombre="Llave nariz").cantidad, 2)

    def test_comando_no_duplica_ni_borra_lo_agregado(self):
        extra = Material.objects.create(
            seccion=SeccionMaterial.objects.get(slug="torno"), nombre="Buril"
        )
        call_command("cargar_materiales", stdout=open("/dev/null", "w"))
        self.assertEqual(Material.objects.count(), 26)
        self.assertEqual(ComponenteKit.objects.count(), 27)
        self.assertTrue(Material.objects.filter(pk=extra.pk).exists())
