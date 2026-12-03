from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from alumnos.models import Alumno
from maquinas.models import Maquina
from materiales.models import Material, SeccionMaterial
from personal.roles import ACCESO_ESPECIAL, ALMACENISTA, ENCARGADO
from vales.models import DetalleVale, Vale

from . import servicios
from .models import MovimientoInventario
from .servicios import ErrorAlmacen

Tipo = MovimientoInventario.Tipo


def crear_alumno(matricula="20260001"):
    alumno = Alumno(
        matricula=matricula,
        nombre="Ana",
        apellido_paterno="López",
        especialidad="MECANICA",
        grupo="3A",
        correo="ana@example.com",
    )
    alumno.set_password("secreta-123")
    alumno.save()
    return alumno


def crear_vale(alumno, *renglones):
    """renglones: (material, cantidad)"""
    vale = Vale.objects.create(alumno=alumno, materia="Máquinas herramienta")
    for material, cantidad in renglones:
        DetalleVale.objects.create(
            vale=vale,
            material=material,
            nombre_material=material.nombre,
            nombre_seccion=material.seccion.nombre,
            tipo_material=material.tipo,
            cantidad_solicitada=cantidad,
        )
    return vale


class Base(TestCase):

    def setUp(self):
        self.torno = SeccionMaterial.objects.get(slug="torno")
        self.material = Material.objects.create(seccion=self.torno, nombre="Buril de prueba")
        self.otro = Material.objects.create(seccion=self.torno, nombre="Calibrador de prueba")
        self.usuario = User.objects.create_user("marcelino", password="clave-segura-123")
        self.usuario.groups.add(Group.objects.get(name=ALMACENISTA))
        self.alumno = crear_alumno()

    def contar(self, material, unidades):
        servicios.registrar_movimiento(material, Tipo.AJUSTE, unidades, usuario=self.usuario)
        material.refresh_from_db()


# =================================================================
# INVENTARIO
# =================================================================

class InventarioTests(Base):

    def test_material_nuevo_no_tiene_conteo(self):
        self.assertIsNone(self.material.existencia)
        self.assertFalse(self.material.lleva_conteo)

    def test_ajuste_entrada_y_baja(self):
        self.contar(self.material, 10)
        self.assertEqual(self.material.existencia, 10)
        servicios.registrar_movimiento(self.material, Tipo.ENTRADA, 5, usuario=self.usuario)
        servicios.registrar_movimiento(self.material, Tipo.BAJA, 2, usuario=self.usuario)
        self.material.refresh_from_db()
        self.assertEqual(self.material.existencia, 13)
        ultimo = self.material.movimientos.first()
        self.assertEqual((ultimo.existencia_anterior, ultimo.existencia_nueva), (15, 13))
        self.assertEqual(ultimo.diferencia, -2)

    def test_no_queda_negativo(self):
        self.contar(self.material, 1)
        with self.assertRaises(ErrorAlmacen):
            servicios.registrar_movimiento(self.material, Tipo.BAJA, 2)
        self.material.refresh_from_db()
        self.assertEqual(self.material.existencia, 1)

    def test_baja_sin_conteo_pide_contar(self):
        with self.assertRaises(ErrorAlmacen):
            servicios.registrar_movimiento(self.material, Tipo.BAJA, 1)

    def test_cantidad_invalida(self):
        for valor in ("", "abc", 0, -3):
            with self.assertRaises(ErrorAlmacen):
                servicios.registrar_movimiento(self.material, Tipo.ENTRADA, valor)

    def test_stock_bajo(self):
        self.material.stock_minimo = 5
        self.material.save()
        self.contar(self.material, 4)
        self.assertTrue(self.material.stock_bajo)


# =================================================================
# ATENCIÓN DE VALES
# =================================================================

class FlujoValeTests(Base):

    def test_flujo_completo_descuenta_y_regresa(self):
        self.contar(self.material, 10)
        maquina = Maquina.objects.create(tipo=Maquina.Tipo.TORNO, numero=3, seccion=self.torno)
        vale = crear_vale(self.alumno, (self.material, 3))
        detalle = vale.detalles.get()

        servicios.preparar(vale, self.usuario)
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.PREPARADO)
        self.assertEqual(vale.preparado_por, self.usuario)

        servicios.entregar(vale, self.usuario, {detalle.pk: 3}, maquina=maquina)
        vale.refresh_from_db()
        self.material.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.ENTREGADO)
        self.assertEqual(vale.maquina, maquina)
        self.assertEqual(self.material.existencia, 7)

        # Devolución parcial: 1 bien.
        servicios.recibir(vale, self.usuario, {detalle.pk: (1, 0, 0)})
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.DEVOLUCION_PARCIAL)
        self.assertIsNone(vale.fecha_cierre)

        # El resto: 1 bien y 1 dañada.
        servicios.recibir(vale, self.usuario, {detalle.pk: (1, 1, 0)})
        vale.refresh_from_db()
        detalle.refresh_from_db()
        self.material.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.DEVUELTO)
        self.assertIsNotNone(vale.fecha_cierre)
        self.assertEqual(detalle.estado, DetalleVale.Estado.DANADO)
        self.assertEqual(detalle.cantidad_pendiente, 0)
        # Regresaron 2 buenas; la dañada no vuelve al anaquel.
        self.assertEqual(self.material.existencia, 9)
        tipos = list(vale.movimientos.order_by("id").values_list("tipo", flat=True))
        self.assertEqual(tipos, [Tipo.SALIDA, Tipo.DEVOLUCION, Tipo.DEVOLUCION, Tipo.DANO_PERDIDA])

    def test_sin_conteo_se_presta_sin_movimientos(self):
        vale = crear_vale(self.alumno, (self.material, 2))
        servicios.entregar(vale, self.usuario, {})
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.ENTREGADO)
        self.assertFalse(MovimientoInventario.objects.exists())
        self.material.refresh_from_db()
        self.assertIsNone(self.material.existencia)

    def test_no_entrega_mas_de_lo_que_hay(self):
        self.contar(self.material, 1)
        vale = crear_vale(self.alumno, (self.material, 2))
        with self.assertRaises(ErrorAlmacen):
            servicios.entregar(vale, self.usuario, {})
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.PENDIENTE)
        self.material.refresh_from_db()
        self.assertEqual(self.material.existencia, 1)

    def test_entrega_parcial_y_no_mas_de_lo_pedido(self):
        vale = crear_vale(self.alumno, (self.material, 2), (self.otro, 1))
        d1, d2 = vale.detalles.order_by("id")
        with self.assertRaises(ErrorAlmacen):
            servicios.entregar(vale, self.usuario, {d1.pk: 3, d2.pk: 1})
        with self.assertRaises(ErrorAlmacen):
            servicios.entregar(vale, self.usuario, {d1.pk: 0, d2.pk: 0})
        servicios.entregar(vale, self.usuario, {d1.pk: 1, d2.pk: 0})
        d1.refresh_from_db()
        d2.refresh_from_db()
        self.assertEqual(d1.cantidad_entregada, 1)
        self.assertEqual(d2.cantidad_pendiente, 0)
        servicios.recibir(vale, self.usuario, {d1.pk: (1, 0, 0)})
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.DEVUELTO)

    def test_maquina_fuera_de_servicio_no_se_asigna(self):
        maquina = Maquina.objects.create(
            tipo=Maquina.Tipo.TORNO, numero=1, estado=Maquina.Estado.FUERA_SERVICIO
        )
        vale = crear_vale(self.alumno, (self.material, 1))
        with self.assertRaises(ErrorAlmacen):
            servicios.entregar(vale, self.usuario, {}, maquina=maquina)

    def test_consumible_cierra_el_vale_al_entregar(self):
        self.material.consumible = True
        self.material.save()
        self.contar(self.material, 5)
        vale = crear_vale(self.alumno, (self.material, 2))
        servicios.entregar(vale, self.usuario, {})
        vale.refresh_from_db()
        self.material.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.DEVUELTO)
        self.assertEqual(self.material.existencia, 3)
        self.assertEqual(vale.movimientos.get().tipo, Tipo.CONSUMO)

    def test_no_recibe_mas_de_lo_pendiente(self):
        vale = crear_vale(self.alumno, (self.material, 1))
        detalle = vale.detalles.get()
        servicios.entregar(vale, self.usuario, {})
        with self.assertRaises(ErrorAlmacen):
            servicios.recibir(vale, self.usuario, {detalle.pk: (1, 1, 0)})
        with self.assertRaises(ErrorAlmacen):
            servicios.recibir(vale, self.usuario, {detalle.pk: (0, 0, 0)})

    def test_perdido(self):
        vale = crear_vale(self.alumno, (self.material, 1))
        detalle = vale.detalles.get()
        servicios.entregar(vale, self.usuario, {})
        servicios.recibir(vale, self.usuario, {detalle.pk: (0, 0, 1)})
        detalle.refresh_from_db()
        self.assertEqual(detalle.estado, DetalleVale.Estado.PERDIDO)

    def test_cancelar(self):
        vale = crear_vale(self.alumno, (self.material, 1))
        servicios.cancelar(vale, self.usuario, motivo="No vino")
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.CANCELADO)
        self.assertIn("No vino", vale.observaciones)
        with self.assertRaises(ErrorAlmacen):
            servicios.entregar(vale, self.usuario, {})

    def test_no_se_cancela_entregado(self):
        vale = crear_vale(self.alumno, (self.material, 1))
        servicios.entregar(vale, self.usuario, {})
        with self.assertRaises(ErrorAlmacen):
            servicios.cancelar(vale, self.usuario)

    def test_alumno_solo_cancela_pendiente(self):
        vale = crear_vale(self.alumno, (self.material, 1))
        servicios.preparar(vale, self.usuario)
        with self.assertRaises(ErrorAlmacen):
            servicios.cancelar(vale, por_alumno=True)


# =================================================================
# PANTALLAS
# =================================================================

class PantallasTests(Base):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.usuario)

    def test_acceso_por_rol(self):
        self.client.logout()
        r = self.client.get(reverse("almacen:cola"))
        self.assertEqual(r.status_code, 302)

        especial = User.objects.create_user("especial", password="x")
        especial.groups.add(Group.objects.get(name=ACCESO_ESPECIAL))
        self.client.force_login(especial)
        self.assertEqual(self.client.get(reverse("almacen:cola")).status_code, 403)
        self.assertEqual(self.client.get(reverse("almacen:inventario")).status_code, 403)

        encargado = User.objects.create_user("jefe", password="x")
        encargado.groups.add(Group.objects.get(name=ENCARGADO))
        self.client.force_login(encargado)
        self.assertEqual(self.client.get(reverse("almacen:cola")).status_code, 200)

    def test_cola_y_pestanas(self):
        pendiente = crear_vale(self.alumno, (self.material, 1))
        prestado = crear_vale(self.alumno, (self.material, 1))
        servicios.entregar(prestado, self.usuario, {})

        r = self.client.get(reverse("almacen:cola"))
        self.assertContains(r, pendiente.folio)
        self.assertNotContains(r, prestado.folio)

        r = self.client.get(reverse("almacen:cola") + "?ver=prestados")
        self.assertContains(r, prestado.folio)

        r = self.client.get(reverse("almacen:cola") + "?ver=pendientes&q=" + self.alumno.matricula)
        self.assertContains(r, pendiente.folio)
        r = self.client.get(reverse("almacen:cola") + "?q=noexiste")
        self.assertNotContains(r, pendiente.folio)

    def test_atender_vale_desde_la_pantalla(self):
        self.contar(self.material, 4)
        maquina = Maquina.objects.create(tipo=Maquina.Tipo.TORNO, numero=2, seccion=self.torno)
        vale = crear_vale(self.alumno, (self.material, 2))
        detalle = vale.detalles.get()

        r = self.client.get(reverse("almacen:vale", args=[vale.pk]))
        self.assertContains(r, "Entregar material")
        self.assertContains(r, "Torno 2")

        self.client.post(reverse("almacen:preparar", args=[vale.pk]))
        r = self.client.post(
            reverse("almacen:entregar", args=[vale.pk]),
            {f"entregar_{detalle.pk}": "2", "maquina": maquina.pk},
            follow=True,
        )
        self.assertContains(r, "entregado")
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.ENTREGADO)
        self.assertEqual(vale.entregado_por, self.usuario)

        r = self.client.post(
            reverse("almacen:recibir", args=[vale.pk]),
            {f"buenas_{detalle.pk}": "2", f"danadas_{detalle.pk}": "0", f"perdidas_{detalle.pk}": "0"},
            follow=True,
        )
        self.assertContains(r, "cerrado")
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.DEVUELTO)
        self.material.refresh_from_db()
        self.assertEqual(self.material.existencia, 4)

    def test_error_se_muestra(self):
        vale = crear_vale(self.alumno, (self.material, 1))
        detalle = vale.detalles.get()
        r = self.client.post(
            reverse("almacen:entregar", args=[vale.pk]),
            {f"entregar_{detalle.pk}": "0"},
            follow=True,
        )
        self.assertContains(r, "No se entregó ningún material")

    def test_cancelar_desde_la_pantalla(self):
        vale = crear_vale(self.alumno, (self.material, 1))
        self.client.post(reverse("almacen:cancelar", args=[vale.pk]), {"motivo": "Duplicado"})
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.CANCELADO)

    def test_solo_post(self):
        vale = crear_vale(self.alumno, (self.material, 1))
        self.assertEqual(self.client.get(reverse("almacen:preparar", args=[vale.pk])).status_code, 405)

    def test_inventario_muestra_prestadas(self):
        self.contar(self.material, 5)
        vale = crear_vale(self.alumno, (self.material, 2))
        servicios.entregar(vale, self.usuario, {})
        r = self.client.get(reverse("almacen:inventario"))
        self.assertContains(r, self.material.nombre)
        fila = [m for g in r.context["secciones"] for m in g["materiales"] if m.pk == self.material.pk][0]
        self.assertEqual(fila.existencia, 3)
        self.assertEqual(fila.prestadas, 2)

        r = self.client.get(reverse("almacen:material", args=[self.material.pk]))
        self.assertEqual(r.context["material"].prestadas, 2)
        self.assertContains(r, vale.folio)

    def test_filtros_inventario(self):
        self.contar(self.material, 1)
        self.material.stock_minimo = 3
        self.material.save()
        r = self.client.get(reverse("almacen:inventario") + "?filtro=bajo")
        materiales = [m for g in r.context["secciones"] for m in g["materiales"]]
        self.assertEqual([m.pk for m in materiales], [self.material.pk])

    def test_movimiento_y_datos_desde_la_pantalla(self):
        url = reverse("almacen:material", args=[self.material.pk])
        self.client.post(url, {"accion": "movimiento", "tipo": "AJUSTE", "cantidad": "8"})
        self.client.post(url, {"accion": "movimiento", "tipo": "ENTRADA", "cantidad": "2", "nota": "Compra"})
        self.client.post(url, {"accion": "ajustes", "stock_minimo": "4", "ubicacion": "Anaquel 2", "consumible": "on"})
        self.material.refresh_from_db()
        self.assertEqual(self.material.existencia, 10)
        self.assertEqual(self.material.stock_minimo, 4)
        self.assertEqual(self.material.ubicacion, "Anaquel 2")
        self.assertTrue(self.material.consumible)
        self.assertEqual(self.material.movimientos.first().usuario, self.usuario)

        # Los movimientos de vale no se pueden registrar a mano.
        self.client.post(url, {"accion": "movimiento", "tipo": "SALIDA", "cantidad": "1"})
        self.material.refresh_from_db()
        self.assertEqual(self.material.existencia, 10)

    def test_lista_de_movimientos(self):
        self.contar(self.material, 3)
        r = self.client.get(reverse("almacen:movimientos") + "?tipo=AJUSTE")
        self.assertContains(r, self.material.nombre)
        r = self.client.get(reverse("almacen:movimientos") + "?tipo=ENTRADA")
        self.assertNotContains(r, self.material.nombre)

    def test_panel_lleva_a_vales_e_inventario(self):
        r = self.client.get(reverse("personal:inicio"))
        self.assertContains(r, reverse("almacen:cola"))
        self.assertContains(r, reverse("almacen:inventario"))
