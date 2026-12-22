from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.http import QueryDict
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from almacen import servicios as almacen
from almacen.tests import crear_alumno, crear_vale
from cortes.filtros import Filtro
from cortes.reportes import REPORTES, calcular
from materiales.models import Material, SeccionMaterial
from personal.roles import ACCESO_ESPECIAL, ALMACENISTA, ENCARGADO, PROFESOR
from vales.models import Vale

from . import servicios
from .models import Adeudo
from .servicios import ErrorAdeudo

Estado = Adeudo.Estado


class Base(TestCase):

    def setUp(self):
        self.almacenista = self.crear_usuario("marcelino", ALMACENISTA)
        self.encargado = self.crear_usuario("erick", ENCARGADO)
        torno = SeccionMaterial.objects.get(slug="torno")
        self.buril = Material.objects.create(seccion=torno, nombre="Buril de prueba")
        self.calibrador = Material.objects.create(seccion=torno, nombre="Calibrador de prueba")
        self.alumno = crear_alumno()
        self.client.force_login(self.almacenista)

    def crear_usuario(self, nombre, rol):
        usuario = User.objects.create_user(nombre, password="clave-segura-123")
        usuario.groups.add(Group.objects.get(name=rol))
        return usuario

    def adeudo(self, **datos):
        datos = {"alumno": self.alumno, "concepto": "Broca", **datos}
        return servicios.registrar(Adeudo(**datos), self.almacenista)

    def prestar(self, *renglones, dias=0):
        vale = almacen.entregar(crear_vale(self.alumno, *renglones), self.almacenista, {})
        Vale.objects.filter(pk=vale.pk).update(fecha_entrega=timezone.now() - timedelta(days=dias))
        return vale

    def ver(self, nombre, *args, **consulta):
        return self.client.get(reverse(nombre, args=args), consulta)


class AccesoTests(Base):

    def test_quien_entra(self):
        adeudo = self.adeudo()
        urls = [
            reverse("adeudos:lista"), reverse("adeudos:nuevo"),
            reverse("adeudos:detalle", args=[adeudo.pk]),
        ]
        especial = self.crear_usuario("especial", ACCESO_ESPECIAL)
        profesor = self.crear_usuario("profe", PROFESOR)
        for usuario, codigo in (
            (self.almacenista, 200), (self.encargado, 200), (especial, 403), (profesor, 403),
        ):
            self.client.force_login(usuario)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, codigo, (usuario, url))

    def test_esta_en_el_panel(self):
        self.assertContains(self.ver("personal:inicio"), reverse("adeudos:lista"))

    def test_solo_el_encargado_cancela(self):
        adeudo = self.adeudo()
        url = reverse("adeudos:cancelar", args=[adeudo.pk])
        self.assertNotContains(self.ver("adeudos:detalle", adeudo.pk), url)
        self.assertEqual(self.client.post(url, {"nota": "Error"}).status_code, 403)
        self.client.force_login(self.encargado)
        self.client.post(url, {"nota": "Se registró por error"})
        adeudo.refresh_from_db()
        self.assertEqual((adeudo.estado, adeudo.cerrado_por), (Estado.CANCELADO, self.encargado))


class RegistroTests(Base):

    def registrar(self, **cambios):
        datos = {
            "matricula": "20260001", "material": self.buril.pk, "concepto": "", "cantidad": 2,
            "motivo": "PERDIDO", "fecha": timezone.localdate().isoformat(), "costo": "85.50",
            "nota": "", "folio_vale": "", **cambios,
        }
        return self.client.post(reverse("adeudos:nuevo"), datos)

    def test_con_material_de_la_lista(self):
        self.registrar()
        adeudo = Adeudo.objects.get()
        self.assertEqual(
            (adeudo.alumno, adeudo.concepto, adeudo.cantidad, adeudo.costo, adeudo.creado_por),
            (self.alumno, "Buril de prueba", 2, Decimal("85.50"), self.almacenista),
        )
        self.assertRegex(adeudo.folio, r"^AD-\d{4}-\d{6}$")

    def test_escrito_a_mano(self):
        self.registrar(material="", concepto="Candado", costo="")
        self.assertEqual(Adeudo.objects.get().concepto, "Candado")

    def test_errores(self):
        otro = crear_vale(crear_alumno("20260002"))
        manana = timezone.localdate() + timedelta(days=1)
        for cambios, texto in (
            ({"matricula": "999"}, "No hay un alumno registrado"),
            ({"material": ""}, "Elige qué debe"),
            ({"concepto": "Candado"}, "pero no las dos cosas"),
            ({"cantidad": 0}, "cantidad"),
            ({"fecha": manana.isoformat()}, "no puede ser futura"),
            ({"folio_vale": "VA-0"}, "No existe un vale"),
            ({"folio_vale": otro.folio}, "Ese vale es de otro alumno"),
        ):
            with self.subTest(cambios):
                self.assertContains(self.registrar(**cambios), texto)
        self.assertFalse(Adeudo.objects.exists())

    def test_saldar_una_sola_vez(self):
        adeudo = self.adeudo()
        self.client.post(reverse("adeudos:saldar", args=[adeudo.pk]), {"nota": "Trajo una nueva"})
        adeudo.refresh_from_db()
        self.assertEqual((adeudo.estado, adeudo.nota_cierre), (Estado.SALDADO, "Trajo una nueva"))
        self.assertIsNotNone(adeudo.fecha_cierre)
        with self.assertRaises(ErrorAdeudo):
            servicios.cancelar(adeudo, self.encargado, "Tarde")

    def test_cancelar_pide_motivo(self):
        with self.assertRaises(ErrorAdeudo):
            servicios.cancelar(self.adeudo(), self.encargado, "  ")


class ListaTests(Base):

    def test_busca_por_nombre_completo_o_matricula(self):
        self.adeudo()
        self.adeudo(alumno=crear_alumno("20260002"), concepto="Lima")
        self.assertContains(self.ver("adeudos:lista", q="ana lópez"), "Lima")
        respuesta = self.ver("adeudos:lista", q="20260001")
        self.assertContains(respuesta, "Broca")
        self.assertNotContains(respuesta, "Lima")

    def test_incluye_el_material_sin_devolver(self):
        vale = self.prestar((self.buril, 2), dias=3)
        respuesta = self.ver("adeudos:lista")
        self.assertContains(respuesta, vale.folio)
        self.assertContains(respuesta, "Hace 3 días")
        self.assertNotContains(self.ver("adeudos:lista", ver="saldados"), vale.folio)


class ValesTests(Base):

    def test_lo_perdido_crea_adeudo_y_lo_danado_no(self):
        vale = self.prestar((self.buril, 3), (self.calibrador, 1))
        buril, calibrador = vale.detalles.order_by("id")
        respuesta = self.client.post(reverse("almacen:recibir", args=[vale.pk]), {
            f"buenas_{buril.pk}": 1, f"perdidas_{buril.pk}": 2,
            f"danadas_{calibrador.pk}": 1, "observaciones": "No aparecen",
        }, follow=True)
        adeudo = Adeudo.objects.get()
        self.assertEqual(
            (adeudo.alumno, adeudo.vale, adeudo.material, adeudo.cantidad, adeudo.nota),
            (self.alumno, vale, self.buril, 2, "No aparecen"),
        )
        self.assertContains(respuesta, f"por lo perdido: {adeudo.folio}")
        self.assertContains(respuesta, "Agregar adeudo")

        formulario = self.ver(
            "adeudos:nuevo", vale=vale.folio, material=self.calibrador.pk, cantidad=1, motivo="DANADO",
        )
        self.assertEqual(formulario.context["form"]["matricula"].value(), "20260001")
        self.adeudo(vale=vale, material=self.calibrador, motivo="DANADO")
        self.assertNotContains(self.ver("almacen:vale", vale.pk), "Agregar adeudo")

    def test_avisa_en_los_vales_sin_bloquear(self):
        self.adeudo()
        vale = crear_vale(self.alumno, (self.buril, 1))
        self.assertContains(self.ver("almacen:cola"), "Con adeudo")
        self.assertContains(self.ver("almacen:vale", vale.pk), "Ana tiene adeudos")
        self.client.post(reverse("almacen:entregar", args=[vale.pk]))
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.ENTREGADO)

    def test_lo_prestado_hoy_no_es_adeudo(self):
        self.prestar((self.buril, 1))
        crear_vale(self.alumno, (self.buril, 1))
        self.assertNotContains(self.ver("almacen:cola"), "Con adeudo")
        self.prestar((self.calibrador, 1), dias=2)
        self.assertContains(self.ver("almacen:cola"), "Con adeudo")

    def test_el_alumno_ve_solo_los_suyos_pendientes(self):
        self.adeudo(costo=Decimal("1250"))
        servicios.saldar(self.adeudo(concepto="Lima"), self.almacenista)
        self.adeudo(alumno=crear_alumno("20260002"), concepto="Machuelo")
        self.client.logout()
        sesion = self.client.session
        sesion["alumno_id"] = self.alumno.pk
        sesion.save()
        respuesta = self.ver("vales:mis_vales")
        self.assertContains(respuesta, "1 × Broca")
        self.assertNotContains(respuesta, "Lima")
        self.assertNotContains(respuesta, "Machuelo")


class CorteTests(Base):

    def test_salen_en_el_corte_solo_los_pendientes(self):
        adeudo = self.adeudo(material=self.buril, cantidad=2, costo=Decimal("1250"))
        servicios.saldar(self.adeudo(concepto="Lima"), self.almacenista)
        reporte = calcular(REPORTES["adeudos"], Filtro(QueryDict("rango=hoy")))
        [tabla] = [t for t in reporte.tablas if t.titulo == "Por reponer"]
        [fila] = tabla.filas
        self.assertEqual(fila[3:8], [adeudo.folio, "Broca", 2, "Material perdido", 1250])
        self.assertEqual(tabla.renglones[0][7].texto, "$1,250.00")
        self.assertIn(("Unidades por reponer", 2, "entero"), reporte.cifras)
        for vista in ("reporte", "reporte_excel", "reporte_imprimir"):
            self.assertEqual(self.ver(f"cortes:{vista}", "adeudos").status_code, 200)
