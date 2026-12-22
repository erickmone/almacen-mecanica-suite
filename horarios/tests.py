from datetime import date, time, timedelta
from unittest import mock

from django.contrib.auth.models import Group, User
from django.db.models import ProtectedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from alumnos.models import Alumno
from catalogos.admin import copiar_materias
from catalogos.models import Materia, Nivel, Periodo, Profesor
from personal.roles import ACCESO_ESPECIAL, ALMACENISTA, ENCARGADO, PROFESOR
from vales.models import Vale

from . import servicios
from .models import Area, Clase
from .views import _acomodar


class Base(TestCase):

    def setUp(self):
        self.bt = Nivel.objects.get(clave="BT")
        self.tsu = Nivel.objects.get(clave="TSU")
        self.periodo = self.crear_periodo(self.bt, "Actual")
        self.materia = Materia.objects.create(nombre="Torno I", periodo=self.periodo)
        self.ana = Profesor.objects.create(nombre="Ana Prueba")
        self.luis = Profesor.objects.create(nombre="Luis Prueba")

    def crear_periodo(self, nivel, nombre, desde=-10, hasta=100, **extra):
        hoy = timezone.localdate()
        return Periodo.objects.create(
            nivel=nivel, nombre=nombre,
            fecha_inicio=hoy + timedelta(days=desde),
            fecha_fin=hoy + timedelta(days=hasta), **extra,
        )

    def crear_clase(self, inicio=8, fin=10, dia=0, areas=("Torno",), **extra):
        extra.setdefault("materia", self.materia)
        extra.setdefault("profesor", self.ana)
        extra.setdefault("grupo", "5.º A")
        clase = Clase.objects.create(
            dia=dia, hora_inicio=time(inicio), hora_fin=time(fin), **extra
        )
        clase.areas.set(Area.objects.filter(nombre__in=areas))
        return clase

    def area(self, nombre="Torno"):
        return Area.objects.get(nombre=nombre)

    def entrar(self, rol, nombre="persona"):
        usuario = User.objects.create_user(nombre, password="clave-segura-123")
        usuario.groups.add(Group.objects.get(name=rol))
        self.client.force_login(usuario)
        return usuario

    def datos(self, **cambios):
        return {
            "materia": self.materia.pk, "profesor": self.ana.pk, "grupo": "5.º A",
            "dia": 0, "hora_inicio": "08:00", "hora_fin": "10:00", "areas": [self.area().pk],
            **cambios,
        }

    def crear_vale(self, **extra):
        alumno = Alumno(
            matricula="20260001", nombre="Eva", apellido_paterno="Ruiz",
            especialidad="MECANICA", grupo=extra.pop("grupo", "5A"), correo="eva@example.com",
        )
        alumno.set_password("secreta-123")
        alumno.save()
        return Vale.objects.create(
            alumno=alumno, materia=self.materia.nombre, materia_catalogo=self.materia, **extra
        )


class EmpalmesTests(Base):

    def test_solo_por_profesor(self):
        a = self.crear_clase()
        misma_area = self.crear_clase(9, 11, profesor=self.luis, grupo="B")
        mismo_profesor = self.crear_clase(9, 11, areas=["Soldadora"], grupo="C")
        r = servicios.empalmes([a, misma_area, mismo_profesor])
        self.assertEqual(r, {a.pk: [str(mismo_profesor)], mismo_profesor.pk: [str(a)]})

    def test_no_hay_empalme(self):
        a = self.crear_clase()
        self.crear_clase(10, 12, grupo="seguida")
        self.crear_clase(dia=1, grupo="otro día")
        cerrado = self.crear_periodo(self.tsu, "Cerrado", cerrado=True)
        futuro = self.crear_periodo(self.tsu, "Futuro", 101, 200)
        for periodo in (cerrado, futuro):
            self.crear_clase(materia=Materia.objects.create(nombre="Otra", periodo=periodo))
        self.assertEqual(servicios.empalmes([a]), {})

    def test_entre_niveles_con_periodos_que_coinciden(self):
        a = self.crear_clase()
        otro = self.crear_periodo(self.tsu, "Cuatri", 50, 150)
        self.crear_clase(materia=Materia.objects.create(nombre="CNC", periodo=otro))
        self.assertIn(a.pk, servicios.empalmes([a]))


class UsoTests(Base):

    def test_horas_por_nivel_y_ocupacion(self):
        self.crear_clase(8, 10)
        self.crear_clase(9, 12, grupo="B")
        self.crear_clase(14, 15, grupo="C")
        cuatri = self.crear_periodo(self.tsu, "Cuatri")
        self.crear_clase(8, 12, dia=2, materia=Materia.objects.create(nombre="CNC", periodo=cuatri))
        uso = servicios.uso_por_nivel(Clase.objects.con_datos().vigentes())
        horas = {n["nivel"].clave: n["total"] for n in uso["niveles"]}
        self.assertEqual(horas, {"BT": 6, "TSU": 4, "ING": 0, "CC": 0})
        self.assertEqual(uso["ocupado_por_dia"], [5, 0, 4, 0, 0, 0])
        self.assertEqual(uso["total"], 10)

    def test_el_salon_no_cuenta_como_taller(self):
        self.crear_clase(8, 10, areas=["Salón"])
        self.crear_clase(10, 11, areas=["Salón", "Torno"])
        uso = servicios.uso_por_nivel(Clase.objects.con_datos())
        self.assertEqual((uso["total"], uso["ocupado_total"]), (1, 1))

    def test_sin_clases(self):
        self.assertEqual(servicios.uso_por_nivel([])["ocupado_total"], 0)


class CuadriculaTests(Base):

    def test_carriles(self):
        a = self.crear_clase(8, 10)
        b = self.crear_clase(9, 11, grupo="B")
        c = self.crear_clase(10, 12, grupo="C")
        d = self.crear_clase(12, 13, grupo="D")
        self.assertEqual(
            _acomodar([d, c, b, a]), [(a, 0, 2), (b, 1, 2), (c, 0, 2), (d, 0, 1)]
        )

    def test_estilo_con_punto_decimal(self):
        self.entrar(ENCARGADO)
        for grupo in "ABC":
            self.crear_clase(grupo=grupo)
        self.assertContains(self.client.get(reverse("horarios:semana")), "width:33.333%")


class PantallasTests(Base):

    def test_alta_con_empalme_avisa_y_guarda(self):
        self.entrar(ENCARGADO)
        self.crear_clase()
        r = self.client.post(
            reverse("horarios:nueva"), self.datos(grupo="B"), follow=True
        )
        self.assertEqual(Clase.objects.count(), 2)
        self.assertContains(r, "Ana Prueba también tiene")
        self.assertContains(r, "2 clases con empalme")

    def test_datos_invalidos(self):
        self.entrar(ENCARGADO)
        self.crear_clase()
        url = reverse("horarios:nueva")
        self.assertContains(
            self.client.post(url, self.datos(grupo="B", hora_fin="07:00")), "debe ser posterior"
        )
        self.assertContains(
            self.client.post(url, self.datos(grupo="B", areas=[])), "Marca al menos un área"
        )
        self.assertContains(self.client.post(url, self.datos()), "Ese grupo ya tiene")
        self.assertEqual(Clase.objects.count(), 1)

    def test_agregar_otra_conserva_los_datos(self):
        self.entrar(ENCARGADO)
        r = self.client.post(
            reverse("horarios:nueva"), self.datos(otra="1"), follow=True
        )
        inicial = r.context["form"].initial
        self.assertEqual((inicial["grupo"], inicial["areas"]), ("5.º A", [self.area()]))
        self.assertNotIn("dia", inicial)

    def test_profesor_se_agrega_a_su_materia_solo_si_hay_lista(self):
        self.entrar(ENCARGADO)
        self.client.post(reverse("horarios:nueva"), self.datos())
        self.assertFalse(self.materia.profesores.exists())
        self.materia.profesores.add(self.luis)
        self.client.post(reverse("horarios:nueva"), self.datos(dia=1))
        self.assertIn(self.ana, self.materia.profesores.all())

    def test_editar_y_quitar(self):
        self.entrar(ENCARGADO)
        clase = self.crear_clase()
        self.client.post(reverse("horarios:editar", args=[clase.pk]), self.datos(dia=3))
        clase.refresh_from_db()
        self.assertEqual(clase.dia, 3)
        self.assertEqual(
            self.client.get(reverse("horarios:quitar", args=[clase.pk])).status_code, 405
        )
        self.client.post(reverse("horarios:quitar", args=[clase.pk]))
        self.assertFalse(Clase.objects.exists())

    def test_periodo_cerrado_no_se_cambia(self):
        self.entrar(ENCARGADO)
        clase = self.crear_clase()
        servicios.cambiar_cierre(self.periodo, True)
        self.client.post(reverse("horarios:editar", args=[clase.pk]), self.datos(dia=3))
        self.client.post(reverse("horarios:quitar", args=[clase.pk]))
        clase.refresh_from_db()
        self.assertEqual(clase.dia, 0)

    def test_filtros(self):
        self.entrar(ALMACENISTA)
        torno = self.crear_clase()
        soldar = self.crear_clase(areas=["Soldadora"], profesor=self.luis, grupo="B")
        url = reverse("horarios:semana")
        for filtro, esperado in (
            ({"area": self.area().pk}, [torno]),
            ({"profesor": self.luis.pk}, [soldar]),
            ({"nivel": self.tsu.pk}, []),
            ({"nivel": "x", "area": "x", "periodo": "x"}, [torno, soldar]),
        ):
            self.assertCountEqual(self.client.get(url, filtro).context["clases"], esperado)


class PermisosTests(Base):

    def codigos(self):
        clase = self.crear_clase()
        rutas = (
            ("semana", []), ("uso", []), ("nueva", []), ("editar", [clase.pk]),
            ("periodos", []), ("cerrar_periodo", [self.periodo.pk]),
        )
        return [self.client.get(reverse(f"horarios:{r}", args=a)).status_code for r, a in rutas]

    def test_encargado(self):
        self.entrar(ENCARGADO)
        self.assertEqual(self.codigos(), [200] * 6)

    def test_consulta(self):
        self.entrar(ALMACENISTA)
        self.assertEqual(self.codigos(), [200, 200, 403, 403, 403, 403])

    def test_acceso_especial(self):
        self.entrar(ACCESO_ESPECIAL)
        self.assertEqual(self.codigos(), [200, 200, 403, 403, 403, 403])

    def test_profesor(self):
        self.entrar(PROFESOR)
        self.assertEqual(self.codigos(), [200, 403, 403, 403, 403, 403])

    def test_sin_sesion(self):
        self.assertEqual(self.codigos(), [302] * 6)

    def test_consulta_no_puede_cambiar_nada(self):
        self.entrar(ALMACENISTA)
        clase = self.crear_clase()
        for ruta, pk in (("quitar", clase.pk), ("cerrar_periodo", self.periodo.pk),
                         ("reabrir_periodo", self.periodo.pk)):
            r = self.client.post(reverse(f"horarios:{ruta}", args=[pk]))
            self.assertEqual(r.status_code, 403)
        self.assertTrue(Clase.objects.filter(pk=clase.pk).exists())

    def test_profesor_solo_ve_sus_clases(self):
        usuario = self.entrar(PROFESOR)
        propia = self.crear_clase()
        self.crear_clase(profesor=self.luis, grupo="B")
        url = reverse("horarios:semana")
        self.assertContains(self.client.get(url), "no está ligada")
        self.ana.usuario = usuario
        self.ana.save()
        r = self.client.get(url, {"profesor": self.luis.pk})
        self.assertEqual(r.context["clases"], [propia])
        self.assertNotContains(r, "Luis Prueba")


class CierreTests(Base):

    def test_resumen_cierre_y_reapertura(self):
        self.entrar(ENCARGADO)
        self.crear_clase()
        vale = self.crear_vale(estado=Vale.Estado.ENTREGADO)
        url = reverse("horarios:cerrar_periodo", args=[self.periodo.pk])
        self.assertContains(self.client.get(url), vale.folio)
        self.periodo.refresh_from_db()
        self.assertFalse(self.periodo.cerrado)

        self.client.post(url)
        self.assertFalse(Materia.objects.vigentes().exists())
        self.assertFalse(Clase.objects.vigentes().exists())
        self.assertEqual(Clase.objects.count(), 1)
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.ENTREGADO)

        self.client.post(reverse("horarios:reabrir_periodo", args=[self.periodo.pk]))
        self.assertEqual(Clase.objects.vigentes().count(), 1)

    def test_copiar_materias_copia_clases_una_vez(self):
        clase = self.crear_clase()
        nuevo = self.crear_periodo(self.bt, "Nuevo", 101, 200)
        copiar_materias(self.periodo, nuevo)
        copiar_materias(self.periodo, nuevo)
        copia = Clase.objects.get(materia__periodo=nuevo)
        for campo in ("profesor", "grupo", "dia", "hora_inicio", "hora_fin", "areas_texto"):
            self.assertEqual(getattr(copia, campo), getattr(clase, campo))

    def test_materia_con_clases_no_se_borra(self):
        self.crear_clase()
        with self.assertRaises(ProtectedError):
            self.materia.delete()


class ClaseDelValeTests(Base):

    lunes = date(2026, 12, 21)

    def test_elige_por_grupo_y_luego_por_profesor(self):
        a = self.crear_clase()
        b = self.crear_clase(12, 14, grupo="5.º B", profesor=self.luis)
        self.crear_clase(dia=1)
        vale = self.crear_vale(fecha_entrega_programada=self.lunes, profesor=self.luis)
        self.assertEqual(servicios.agregar_clases([vale])[0].clases_del_dia, [a])
        vale.alumno.grupo = "9Z"
        self.assertEqual(servicios.agregar_clases([vale])[0].clases_del_dia, [b])
        vale.profesor = None
        self.assertEqual(servicios.agregar_clases([vale])[0].clases_del_dia, [a, b])

    def test_se_ve_en_el_almacen(self):
        self.entrar(ALMACENISTA)
        self.crear_clase()
        vale = self.crear_vale(fecha_entrega_programada=self.lunes)
        detalle = reverse("almacen:vale", args=[vale.pk])
        self.assertContains(self.client.get(reverse("almacen:cola")), "Clase 08:00 a 10:00")
        self.assertContains(self.client.get(detalle), "08:00 a 10:00 · 5.º A")
        Vale.objects.update(fecha_entrega_programada=self.lunes + timedelta(days=1))
        self.assertContains(self.client.get(detalle), "Sin clase en el horario")

    def test_vale_sin_materia_de_catalogo(self):
        self.entrar(ALMACENISTA)
        vale = self.crear_vale()
        Vale.objects.update(materia_catalogo=None)
        self.assertEqual(self.client.get(reverse("almacen:cola")).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("almacen:vale", args=[vale.pk])).status_code, 200
        )


class AreasTests(Base):

    def test_encargado_agrega_un_salon_y_lo_usa(self):
        self.entrar(ENCARGADO)
        r = self.client.post(
            reverse("admin:horarios_area_add"), {"nombre": "Salón 12", "orden": 7, "activa": "on"}
        )
        self.assertEqual(r.status_code, 302)
        salon = self.area("Salón 12")
        self.assertFalse(salon.es_taller)
        self.client.post(reverse("horarios:nueva"), self.datos(areas=[salon.pk]))
        self.assertEqual(Clase.objects.get().areas_texto, "Salón 12")

    def test_no_se_borran_ni_las_cambia_el_almacenista(self):
        borrar = reverse("admin:horarios_area_delete", args=[self.area().pk])
        self.entrar(ENCARGADO)
        self.assertEqual(self.client.post(borrar, {"post": "yes"}).status_code, 403)
        self.entrar(ALMACENISTA, "otro")
        self.assertEqual(self.client.get(reverse("admin:horarios_area_add")).status_code, 403)

    def test_desactivada_solo_sigue_en_las_clases_que_la_usan(self):
        self.entrar(ENCARGADO)
        clase = self.crear_clase()
        Area.objects.filter(nombre="Torno").update(activa=False)
        nueva = self.client.get(reverse("horarios:nueva")).context["form"]
        editar = self.client.get(reverse("horarios:editar", args=[clase.pk])).context["form"]
        self.assertNotIn(self.area(), nueva.fields["areas"].queryset)
        self.assertIn(self.area(), editar.fields["areas"].queryset)


class UnDiaALaVezTests(Base):
    """En el celular el horario abre en el día de hoy."""

    def dia_abierto(self, hoy):
        self.crear_clase()
        self.entrar(ENCARGADO)
        with mock.patch("horarios.views.timezone.localdate", return_value=hoy):
            respuesta = self.client.get(reverse("horarios:semana"), {"periodo": self.periodo.pk})
        self.assertContains(respuesta, "checked", count=1)
        return [d["nombre"] for d in respuesta.context["cuadricula"]["dias"] if d["abierto"]]

    def test_abre_en_hoy(self):
        self.assertEqual(self.dia_abierto(date(2026, 12, 23)), ["Miércoles"])

    def test_el_domingo_abre_en_lunes(self):
        self.assertEqual(self.dia_abierto(date(2026, 12, 20)), ["Lunes"])
