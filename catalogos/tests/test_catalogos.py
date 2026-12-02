from datetime import date, timedelta

from django.test import TestCase
from django.utils import timezone

from catalogos.admin import copiar_materias
from catalogos.models import Materia, Nivel, Periodo, Profesor


def crear_periodo(nivel, nombre="Periodo", inicio_dias=-10, fin_dias=30, cerrado=False):
    hoy = timezone.localdate()
    return Periodo.objects.create(
        nivel=nivel,
        nombre=nombre,
        fecha_inicio=hoy + timedelta(days=inicio_dias),
        fecha_fin=hoy + timedelta(days=fin_dias),
        cerrado=cerrado,
    )


class DatosInicialesTests(TestCase):

    def test_niveles_y_profesores_precargados(self):
        self.assertEqual(
            set(Nivel.objects.values_list("clave", flat=True)),
            {"BT", "TSU", "ING", "CC"},
        )
        self.assertEqual(Profesor.objects.count(), 7)
        self.assertEqual(Nivel.objects.get(clave="TSU").tipo_periodo, "CUATRIMESTRE")


class VigenciaTests(TestCase):

    def setUp(self):
        self.bt = Nivel.objects.get(clave="BT")

    def test_solo_materias_de_periodos_vigentes(self):
        vigente = crear_periodo(self.bt, "Actual")
        terminado = crear_periodo(self.bt, "Pasado", -200, -20)
        cerrado = crear_periodo(self.bt, "Cerrado", cerrado=True)
        futuro = crear_periodo(self.bt, "Futuro", 20, 100)

        m1 = Materia.objects.create(nombre="Procesos", periodo=vigente)
        Materia.objects.create(nombre="Procesos", periodo=terminado)
        Materia.objects.create(nombre="Procesos", periodo=cerrado)
        Materia.objects.create(nombre="Procesos", periodo=futuro)
        Materia.objects.create(nombre="Inactiva", periodo=vigente, activa=False)

        self.assertEqual(list(Materia.objects.vigentes()), [m1])
        self.assertEqual(list(Periodo.objects.vigentes()), [vigente])
        self.assertTrue(vigente.vigente)
        self.assertFalse(cerrado.vigente)

    def test_copiar_materias_con_profesores(self):
        origen = crear_periodo(self.bt, "Ago-Dic", -150, -1)
        destino = crear_periodo(self.bt, "Ene-Jun", 0, 150)
        profe = Profesor.objects.first()
        m = Materia.objects.create(nombre="Torno I", periodo=origen)
        m.profesores.add(profe)
        Materia.objects.create(nombre="Vieja", periodo=origen, activa=False)

        self.assertEqual(copiar_materias(origen, destino), 1)
        copia = destino.materias.get()
        self.assertEqual(copia.nombre, "Torno I")
        self.assertEqual(list(copia.profesores.all()), [profe])
        # Repetir no duplica
        self.assertEqual(copiar_materias(origen, destino), 0)

    def test_fecha_fin_anterior_no_es_valida(self):
        from django.core.exceptions import ValidationError

        p = Periodo(nivel=self.bt, nombre="Mal", fecha_inicio=date(2027, 6, 1), fecha_fin=date(2027, 1, 1))
        with self.assertRaises(ValidationError):
            p.full_clean()
