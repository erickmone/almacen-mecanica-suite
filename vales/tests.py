from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from alumnos.models import Alumno
from catalogos.models import Materia, Nivel, Periodo, Profesor
from materiales.models import Material, SeccionMaterial
from vales.models import Vale

MEDIODIA = datetime(2026, 12, 2, 12, 0, tzinfo=ZoneInfo("America/Mexico_City"))


class GenerarValeTests(TestCase):

    def setUp(self):
        self.alumno = Alumno(
            matricula="2026001", nombre="Ana", apellido_paterno="Pérez",
            especialidad="MECANICA", grupo="3A", correo="ana@example.com",
        )
        self.alumno.set_password("secreta")
        self.alumno.save()
        seccion = SeccionMaterial.objects.create(nombre="Torno", slug="torno")
        self.material = Material.objects.create(seccion=seccion, nombre="Buril")

        session = self.client.session
        session["alumno_id"] = self.alumno.id
        session["carrito"] = {str(self.material.id): {"cantidad": 2}}
        session.save()

        self.profe = Profesor.objects.get(nombre="Erick Moreno")
        self.otro = Profesor.objects.get(nombre="Rodolfo")

    def crear_materia(self, con_profesor=True):
        hoy = timezone.localdate()
        periodo = Periodo.objects.create(
            nivel=Nivel.objects.get(clave="BT"), nombre="Actual",
            fecha_inicio=hoy - timedelta(days=5), fecha_fin=hoy + timedelta(days=60),
        )
        materia = Materia.objects.create(nombre="Procesos de Manufactura", periodo=periodo)
        if con_profesor:
            materia.profesores.add(self.profe)
        return materia

    def generar(self, **datos):
        with mock.patch("vales.views.timezone.localtime", return_value=MEDIODIA):
            return self.client.post(reverse("vales:generar"), datos)

    def test_vale_con_materia_del_catalogo(self):
        materia = self.crear_materia()
        r = self.generar(materia_id=materia.id, profesor_id=self.profe.id)
        vale = Vale.objects.get()
        self.assertRedirects(r, reverse("vales:confirmacion", args=[vale.pk]))
        self.assertEqual(vale.materia_catalogo, materia)
        self.assertEqual(vale.materia, "Procesos de Manufactura")
        self.assertEqual(vale.profesor, self.profe)
        self.assertEqual(vale.profesor_responsable, "Erick Moreno")
        self.assertEqual(vale.detalles.get().cantidad_solicitada, 2)
        r = self.client.get(reverse("vales:confirmacion", args=[vale.pk]))
        self.assertContains(r, "Erick Moreno")

    def test_rechaza_profesor_no_asignado(self):
        materia = self.crear_materia()
        self.generar(materia_id=materia.id, profesor_id=self.otro.id)
        self.assertFalse(Vale.objects.exists())

    def test_rechaza_materia_de_periodo_cerrado(self):
        materia = self.crear_materia()
        otra = self.crear_materia()
        otra.periodo.cerrado = True
        otra.periodo.save()
        self.generar(materia_id=otra.id, profesor_id=self.profe.id)
        self.assertFalse(Vale.objects.exists())
        self.assertTrue(materia.periodo.vigente)

    def test_sin_materias_en_catalogo_se_escribe_a_mano(self):
        self.generar(materia="Ajuste mecánico", profesor_id=self.otro.id)
        vale = Vale.objects.get()
        self.assertIsNone(vale.materia_catalogo)
        self.assertEqual(vale.materia, "Ajuste mecánico")
        self.assertEqual(vale.profesor, self.otro)

    def test_profesor_inactivo_no_se_acepta(self):
        self.otro.activo = False
        self.otro.save()
        self.generar(materia="Ajuste", profesor_id=self.otro.id)
        self.assertFalse(Vale.objects.exists())

    def test_solicitud_muestra_lista_de_materias(self):
        materia = self.crear_materia()
        r = self.client.get(reverse("materiales:solicitud"))
        self.assertContains(r, 'name="materia_id"')
        self.assertContains(r, materia.nombre)
        self.assertContains(r, "Bachillerato Tecnológico")

    def test_solicitud_sin_materias_muestra_campo_de_texto(self):
        r = self.client.get(reverse("materiales:solicitud"))
        self.assertContains(r, 'name="materia"')
        self.assertContains(r, "Manuel Leyva")
