from django.test import TestCase
from django.urls import reverse

from almacen.tests import crear_alumno, crear_vale
from materiales.models import Material
from vales.models import Vale


class MisValesTests(TestCase):

    def setUp(self):
        self.alumno = crear_alumno()
        self.material = Material.objects.first()
        session = self.client.session
        session["alumno_id"] = self.alumno.pk
        session.save()

    def test_pide_identificarse(self):
        self.client.logout()
        r = self.client.get(reverse("vales:mis_vales"))
        self.assertRedirects(r, reverse("alumnos:identificar"))

    def test_lista_solo_mis_vales(self):
        mio = crear_vale(self.alumno, (self.material, 1))
        ajeno = crear_vale(crear_alumno("20269999"), (self.material, 1))
        r = self.client.get(reverse("vales:mis_vales"))
        self.assertContains(r, mio.folio)
        self.assertNotContains(r, ajeno.folio)
        self.assertEqual(
            self.client.get(reverse("vales:confirmacion", args=[ajeno.pk])).status_code, 404
        )

    def test_ver_estado_y_cancelar(self):
        vale = crear_vale(self.alumno, (self.material, 1))
        r = self.client.get(reverse("vales:confirmacion", args=[vale.pk]))
        self.assertContains(r, "Cancelar este vale")
        self.assertNotContains(r, "Tu vale fue generado")
        r = self.client.post(reverse("vales:cancelar", args=[vale.pk]), follow=True)
        self.assertContains(r, "Cancelaste el vale")
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.CANCELADO)

    def test_no_cancela_vale_ajeno(self):
        ajeno = crear_vale(crear_alumno("20269999"), (self.material, 1))
        r = self.client.post(reverse("vales:cancelar", args=[ajeno.pk]))
        self.assertEqual(r.status_code, 404)

    def test_recien_generado(self):
        vale = crear_vale(self.alumno, (self.material, 1))
        session = self.client.session
        session["ultimo_vale_id"] = vale.pk
        session.save()
        r = self.client.get(reverse("vales:confirmacion", args=[vale.pk]))
        self.assertContains(r, "Tu vale fue generado")
