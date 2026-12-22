from datetime import date, datetime, time, timedelta
from importlib import import_module
from io import BytesIO

from django.apps import apps
from django.http import QueryDict
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from almacen import servicios as almacen
from almacen.models import MovimientoInventario
from catalogos.models import Nivel
from horarios.servicios import marcar_sesion
from incidencias import servicios as incidencias
from incidencias.models import Incidencia
from maquinas import servicios as maquinas
from maquinas.models import CambioEstado, Checklist, Mantenimiento, Maquina, PuntoChecklist
from maquinas.tests import LUNES, Base as BaseMaquinas, a_las
from materiales.models import Material, SeccionMaterial
from personal.roles import ACCESO_ESPECIAL, ENCARGADO, PROFESOR
from personal.tablas import Columna, Tabla, escribir_hoja
from vales.models import DetalleVale

from .filtros import Filtro
from .reportes import REPORTES, calcular

DIA = timedelta(days=1)


class Base(BaseMaquinas):
    """Es lunes 7 de septiembre de 2026, a las 9:00."""

    def setUp(self):
        reloj = a_las(9)
        reloj.start()
        self.addCleanup(reloj.stop)
        super().setUp()
        self.encargado = self.crear_usuario("erick", ENCARGADO)

    def pedir(self, matricula, *renglones, dia=LUNES, grupo="5A", con_materia=True):
        """Un vale para ese día. ``renglones``: (material, unidades)."""
        vale = self.crear_vale(matricula, con_materia=con_materia, grupo=grupo)
        vale.detalles.all().delete()
        vale.fecha_entrega_programada = dia
        vale.save()
        for material, unidades in renglones:
            DetalleVale.objects.create(
                vale=vale, material=material, nombre_material=material.nombre,
                nombre_seccion="Torno", tipo_material=material.tipo,
                cantidad_solicitada=unidades,
            )
        return vale

    def contar(self, material, unidades):
        almacen.registrar_movimiento(
            material, MovimientoInventario.Tipo.AJUSTE, unidades, self.usuario,
        )

    def reporte(self, clave, consulta="rango=mes"):
        return calcular(REPORTES[clave], Filtro(QueryDict(consulta)))

    def cifras(self, reporte):
        return {etiqueta: valor for etiqueta, valor, _ in reporte.cifras}

    def filas(self, reporte, titulo):
        [tabla] = [t for t in reporte.tablas if t.titulo == titulo]
        return [list(f) for f in tabla.filas]


class FiltroTests(Base):

    def fechas(self, consulta):
        return Filtro(QueryDict(consulta)).fechas

    def test_rangos(self):
        self.assertEqual(self.fechas("rango=hoy"), (LUNES, LUNES))
        self.assertEqual(self.fechas("rango=semana"), (LUNES, LUNES + 6 * DIA))
        mes = (date(2026, 9, 1), date(2026, 9, 30))
        self.assertEqual(self.fechas("rango=mes"), mes)
        self.assertEqual(
            self.fechas("rango=fechas&desde=2026-01-05&hasta=2026-02-01"),
            (date(2026, 1, 5), date(2026, 2, 1)),
        )

    def test_lo_que_no_se_entiende_es_el_mes(self):
        mes = (date(2026, 9, 1), date(2026, 9, 30))
        for consulta in (
            "", "rango=nada", "rango=fechas", "rango=fechas&desde=2026-13-45",
            "rango=periodo-999", "rango=periodo-x", "nivel=x&area=99999999999999999999",
        ):
            self.assertEqual(self.fechas(consulta), mes, consulta)

    def test_fechas_al_reves(self):
        self.assertEqual(
            self.fechas("rango=fechas&desde=2026-02-01&hasta=2026-01-05"),
            (date(2026, 1, 5), date(2026, 2, 1)),
        )

    def test_periodo_trae_sus_fechas_y_su_nivel(self):
        periodo = self.materia.periodo
        otro = Nivel.objects.get(clave="TSU")
        filtro = Filtro(QueryDict(f"rango=periodo-{periodo.pk}&nivel={otro.pk}"))
        self.assertEqual(filtro.fechas, (periodo.fecha_inicio, periodo.fecha_fin))
        self.assertEqual(filtro.nivel, periodo.nivel)

    def test_la_consulta_repite_el_filtro(self):
        area = SeccionMaterial.objects.first()
        nivel = Nivel.objects.first()
        filtro = Filtro(QueryDict(
            f"rango=fechas&desde=2026-01-05&hasta=2026-02-01&nivel={nivel.pk}&area={area.pk}"
        ))
        copia = Filtro(QueryDict(filtro.consulta))
        self.assertEqual(copia.fechas, filtro.fechas)
        self.assertEqual((copia.nivel, copia.area), (nivel, area))


class MaterialTests(Base):

    def test_usados(self):
        self.pedir("1", (self.buril, 2), (self.lija, 5))
        self.pedir("2", (self.buril, 1), con_materia=False)
        cancelado = self.pedir("3", (self.buril, 9))
        almacen.cancelar(cancelado, self.usuario)
        self.pedir("4", (self.buril, 9), dia=LUNES - 30 * DIA)

        r = self.reporte("usados")
        self.assertEqual(self.cifras(r), {
            "Vales": 2, "Unidades pedidas": 8, "Lo más pedido": "Buril",
        })
        self.assertEqual(self.filas(r, "Materiales y kits"), [
            ["Buril", "Torno", "Material individual", 2, 3, 0],
            ["Lija", "Torno", "Material individual", 1, 5, 0],
        ])
        self.assertEqual(self.filas(r, "Por nivel"), [
            [self.materia.nivel.nombre, 1, 7, "Buril (Torno)"],
            ["Sin nivel", 1, 1, "Buril (Torno)"],
        ])

    def test_usados_por_nivel_periodo_y_area(self):
        self.pedir("1", (self.buril, 2))
        self.pedir("2", (self.buril, 1), con_materia=False)
        bt, tsu = Nivel.objects.get(clave="BT"), Nivel.objects.get(clave="TSU")
        otra_area = SeccionMaterial.objects.exclude(slug="torno").first()

        def vales(consulta):
            return self.cifras(self.reporte("usados", consulta))["Vales"]

        self.assertEqual(vales(f"nivel={bt.pk}"), 1)
        self.assertEqual(vales(f"nivel={tsu.pk}"), 0)
        self.assertEqual(vales(f"rango=periodo-{self.materia.periodo_id}"), 1)
        self.assertEqual(vales(f"area={self.buril.seccion_id}"), 2)
        self.assertEqual(vales(f"area={otra_area.pk}"), 0)

    def test_vale_sin_dia_de_entrega_cuenta_el_dia_que_se_pidio(self):
        self.pedir("1", (self.buril, 2), dia=None)
        self.assertEqual(self.cifras(self.reporte("usados", "rango=hoy"))["Vales"], 1)

    def test_demanda(self):
        self.contar(self.buril, 5)
        prestado = self.pedir("1", (self.buril, 2))
        self.entregar(prestado)  # Quedan 3 y 2 prestadas: hay 5.
        self.pedir("2", (self.buril, 6))
        self.pedir("3", (self.buril, 5), dia=LUNES + DIA)
        sin_conteo = Material.objects.create(seccion=self.buril.seccion, nombre="Broca")
        self.pedir("4", (sin_conteo, 4), (self.lija, 100))

        r = self.reporte("demanda")
        self.assertEqual(self.filas(r, "Lo pedido contra lo que hay"), [
            ["Buril", "Torno", 8, LUNES, 3, 2, 5, 3, 1],
        ])
        self.assertEqual(self.filas(r, "Sin conteo en el inventario"), [
            ["Broca", "Torno", 4, LUNES],
        ])
        self.assertEqual(self.cifras(r), {
            "Materiales que no alcanzaron": 1, "Unidades que faltaron": 3,
            "Materiales sin conteo": 1,
        })

    def test_danos_juntan_el_mismo_grupo_escrito_distinto(self):
        for matricula, grupo, regreso in (
            ("1", "5.º A", (1, 1, 0)), ("2", "5a", (0, 1, 1)), ("3", "5B", (2, 0, 0)),
        ):
            vale = self.pedir(matricula, (self.buril, 2), grupo=grupo)
            self.entregar(vale)
            almacen.recibir(vale, self.usuario, {vale.detalles.get().pk: regreso})

        r = self.reporte("danos")
        self.assertEqual(self.filas(r, "Por material"), [["Buril", "Torno", 2, 1, 3, 6, 50]])
        [[_, vales, danadas, perdidas, total]] = self.filas(r, "Por grupo")
        self.assertEqual((vales, danadas, perdidas, total), (2, 2, 1, 3))
        self.assertEqual(len(self.filas(r, "Detalle")), 2)

    def test_consumibles(self):
        self.contar(self.lija, 60)
        self.lija.refresh_from_db()
        self.lija.stock_minimo = 45
        self.lija.save()
        with a_las(9, fecha=LUNES - 9 * DIA):  # 29 de agosto
            self.entregar(self.pedir("1", (self.lija, 12)))
        self.entregar(self.pedir("2", (self.lija, 8)))

        r = self.reporte("consumibles", "rango=fechas&desde=2026-08-01&hasta=2026-09-30")
        [tabla] = r.tablas
        self.assertEqual([c.titulo for c in tabla.columnas][2:4], ["ago 2026", "sep 2026"])
        # 20 en los 10 días con historia: 2 al día, quedan 40.
        self.assertEqual(list(tabla.filas[0]), ["Lija", "Torno", 12, 8, 20, 40, 45, 20, "Sí"])

        poca_historia = self.reporte("consumibles", "rango=hoy")
        self.assertIsNone(poca_historia.tablas[0].filas[0][-2])

    def test_adeudos_no_dependen_de_las_fechas(self):
        with a_las(9, fecha=LUNES - 3 * DIA):
            vale = self.pedir("1", (self.buril, 3), (self.lija, 1), dia=LUNES - 3 * DIA)
            self.entregar(vale)
        buril = vale.detalles.get(material=self.buril)
        almacen.recibir(vale, self.usuario, {buril.pk: (1, 0, 0)}, horas_maquina="1")
        self.pedir("2", (self.buril, 1))  # Sin entregar: no debe nada.

        r = self.reporte("adeudos", "rango=hoy")
        [fila] = self.filas(r, "Por alumno")
        self.assertEqual(fila[4:], [str(vale), "Buril", 2, LUNES - 3 * DIA, 3])
        self.assertEqual(self.cifras(r)["De días anteriores"], 2)


class TallerTests(Base):

    def test_horas_y_ocupacion(self):
        self.crear_clase(9, 11, grupo="5.º B")  # Se cruza una hora con la de 8 a 10.
        # Cinco lunes de periodo: del 10 de agosto al 7 de septiembre.
        periodo = f"rango=periodo-{self.materia.periodo_id}"
        marcar_sesion(self.clase, LUNES - 7 * DIA, False, self.usuario, "Junta")

        r = self.reporte("taller", periodo)
        self.assertEqual(self.cifras(r), {
            "Horas impartidas": 18, "Horas no impartidas": 2, "Taller ocupado": 14,
        })
        [nivel] = self.filas(r, "Horas por nivel")
        self.assertEqual(nivel, ["Bachillerato Tecnológico", 10, 20, 2, 18, 1])
        ocupacion = self.filas(r, "Ocupación por día y hora")
        self.assertEqual([f[0] for f in ocupacion],
                         ["08:00 a 09:00", "09:00 a 10:00", "10:00 a 11:00"])
        self.assertEqual([f[1] for f in ocupacion], [0.8, 1, 1])
        self.assertEqual([f[2] for f in ocupacion], [0, 0, 0])
        [no_dada] = self.filas(r, "Clases que no se dieron")
        self.assertEqual((no_dada[0], no_dada[4]), (LUNES - 7 * DIA, "Junta"))

    def test_otro_nivel_no_suma(self):
        tsu = Nivel.objects.get(clave="TSU")
        self.assertEqual(
            self.cifras(self.reporte("taller", f"nivel={tsu.pk}"))["Horas impartidas"], 0,
        )

    def test_maquinas(self):
        maquinas.anotar_uso_a_mano(self.torno, LUNES, 3, self.usuario)
        maquinas.anotar_uso_a_mano(self.torno, LUNES - DIA, 2, self.usuario)
        maquinas.anotar_uso_a_mano(self.torno, LUNES - 20 * DIA, 5, self.usuario)
        r = self.reporte("maquinas")
        self.assertEqual(self.filas(r, "Por máquina"), [
            ["Torno 1", "Operativa", 5, 2, 0, 10], ["Torno 2", "Operativa", 0, 0, 0, 0],
        ])
        self.assertEqual(self.filas(r, "Por tipo"), [["Torno", 2, 5, 2.5, 1]])

    def test_horas_de_clase_no_impartida_no_cuentan(self):
        self.entregar(self.pedir("1", (self.buril, 1)))
        self.assertEqual(self.cifras(self.reporte("maquinas"))["Horas de uso"], 2)
        self.assertEqual(self.filas(self.reporte("maquinas"), "Por máquina")[0][4], 1)
        marcar_sesion(self.clase, LUNES, False, self.usuario)
        self.assertEqual(self.cifras(self.reporte("maquinas"))["Horas de uso"], 0)

    def test_varios_vales_en_un_uso_no_repiten_horas(self):
        self.entregar(self.pedir("1", (self.buril, 1)))
        self.entregar(self.pedir("2", (self.buril, 1)))
        fila = self.filas(self.reporte("maquinas"), "Por máquina")[0]
        self.assertEqual(fila[2:5], [2, 1, 2])

    def test_mantenimiento(self):
        reloj = self.crear_reloj()
        self.crear_reloj(tarea="Bandas", cada_horas=None, cada_dias=5,
                         desde=timezone.now() - 6 * DIA)
        maquinas.registrar_mantenimiento(
            reloj, Mantenimiento(fecha=LUNES, realizado_por="Marcelino"), self.usuario,
        )
        r = self.reporte("mantenimiento")
        cifras = self.cifras(r)
        self.assertEqual((cifras["Mantenimientos hechos"], cifras["Vencidos hoy"]), (1, 1))
        relojes = {f[1]: f for f in self.filas(r, "Relojes")}
        self.assertEqual(relojes["Aceite"][-1], 1)
        self.assertEqual(relojes["Bandas"][3], 1.2)


class EstadoTests(Base):

    def en(self, dias, estado):
        with a_las(9, fecha=LUNES + dias * DIA):
            maquinas.cambiar_estado(self.torno, estado)

    def test_dias_fuera_de_servicio(self):
        self.en(1, "FUERA_SERVICIO")
        self.en(3, "MANTENIMIENTO")
        self.en(4, "OPERATIVA")
        with a_las(9, fecha=LUNES + 10 * DIA):
            r = self.reporte("mantenimiento")
            self.assertEqual(self.filas(r, "Días sin operar"),
                             [["Torno 1", "Operativa", 2, 1, 3]])
            # De un solo día cuentan nada más sus 24 horas.
            corte = self.reporte("mantenimiento", "rango=fechas&desde=2026-09-09&hasta=2026-09-09")
            self.assertAlmostEqual(self.cifras(corte)["Días fuera de servicio"], 1)

    def test_sigue_contando_hasta_hoy(self):
        self.en(0, "FUERA_SERVICIO")
        with a_las(9, fecha=LUNES + 5 * DIA):
            self.assertAlmostEqual(
                self.cifras(self.reporte("mantenimiento"))["Días fuera de servicio"], 5,
            )

    def test_el_historial_se_guarda_desde_cualquier_pantalla(self):
        self.torno.estado = "MANTENIMIENTO"
        self.torno.save()  # Como lo hace el admin.
        self.torno.notas = "Sin cambio de estado"
        self.torno.save()
        self.torno.save(update_fields=["notas"])
        self.assertEqual(
            list(self.torno.cambios_estado.values_list("estado", flat=True)),
            ["OPERATIVA", "MANTENIMIENTO"],
        )

    def test_la_migracion_anota_las_maquinas_que_ya_existian(self):
        Maquina.objects.filter(pk=self.torno.pk).update(estado="FUERA_SERVICIO")
        CambioEstado.objects.all().delete()
        import_module("maquinas.migrations.0004_cambios_de_estado").anotar_estado_actual(apps, None)
        self.assertEqual(self.torno.cambios_estado.get().estado, "FUERA_SERVICIO")
        self.assertEqual(CambioEstado.objects.count(), 2)


class IncidenciasTests(Base):

    def test_reporte(self):
        ahora = timezone.now()
        cerrada = incidencias.abrir(Incidencia(
            descripcion="Lámpara", prioridad="ALTA", maquina=self.torno, fecha_apertura=ahora,
        ), self.usuario)
        incidencias.abrir(Incidencia(descripcion="Fuga", fecha_apertura=ahora), self.usuario)
        with a_las(9, fecha=LUNES + 4 * DIA):
            incidencias.dar_seguimiento(
                cerrada, self.usuario, estado="CERRADO", prioridad="ALTA",
                asignado_a=self.usuario,
            )
        r = self.reporte("incidencias")
        self.assertEqual(self.cifras(r), {
            "Abiertas en estas fechas": 2, "Siguen sin resolver": 1, "Cerradas": 1,
            "Días en cerrarse (promedio)": 4,
        })
        self.assertEqual(self.filas(r, "Por prioridad"), [
            ["Alta", 1, 0, 0, 1, 0, 4], ["Media", 1, 1, 0, 0, 0, None],
        ])
        self.assertEqual({f[0] for f in self.filas(r, "Por responsable")},
                         {"marcelino", "Sin asignar"})


class PantallasTests(Base):

    def entrar(self, usuario):
        self.client.force_login(usuario)

    def datos(self):
        self.contar(self.buril, 1)
        self.crear_reloj()
        vale = self.pedir("1", (self.buril, 2), (self.lija, 1))
        almacen.entregar(
            vale, self.usuario, {vale.detalles.get(material=self.buril).pk: 1}, maquina=self.torno,
        )
        incidencias.abrir(Incidencia(descripcion="=1+1"), self.usuario)
        return vale

    def test_encargado_ve_todo(self):
        self.datos()
        self.entrar(self.encargado)
        respuesta = self.client.get(reverse("cortes:tablero"))
        self.assertEqual(len(respuesta.context["reportes"]), 9)
        self.assertEqual(self.client.get(reverse("cortes:imprimir")).status_code, 200)
        for clave in REPORTES:
            for vista in ("reporte", "reporte_imprimir", "reporte_excel"):
                url = reverse(f"cortes:{vista}", args=[clave])
                self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_sin_datos_tambien_abren(self):
        self.entrar(self.encargado)
        for consulta in ("rango=fechas&desde=2020-01-01&hasta=2020-01-31", "rango=hoy"):
            for vista in ("tablero", "imprimir", "excel"):
                self.assertEqual(
                    self.client.get(f"{reverse(f'cortes:{vista}')}?{consulta}").status_code, 200,
                )

    def test_almacenista_ve_solo_los_suyos(self):
        self.entrar(self.usuario)
        respuesta = self.client.get(reverse("cortes:tablero"))
        self.assertEqual([r.clave for r in respuesta.context["reportes"]],
                         ["demanda", "consumibles", "adeudos"])
        libro = self.abrir(self.client.get(reverse("cortes:excel")))
        self.assertEqual(libro.sheetnames, ["Demanda contra existencias", "Consumibles", "Adeudos"])
        for vista in ("reporte", "reporte_imprimir", "reporte_excel"):
            url = reverse(f"cortes:{vista}", args=["incidencias"])
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_los_demas_no_entran(self):
        for nombre, rol in (("especial", ACCESO_ESPECIAL), ("profe", PROFESOR)):
            self.entrar(self.crear_usuario(nombre, rol))
            for url in (reverse("cortes:tablero"), reverse("cortes:excel"),
                        reverse("cortes:reporte", args=["adeudos"])):
                self.assertEqual(self.client.get(url).status_code, 403)
            self.assertNotContains(self.client.get(reverse("personal:inicio")), "/cortes/")
        self.client.logout()
        self.assertEqual(self.client.get(reverse("cortes:tablero")).status_code, 302)

    def test_reporte_que_no_existe(self):
        self.entrar(self.encargado)
        self.assertEqual(self.client.get("/cortes/nada/").status_code, 404)

    def abrir(self, respuesta):
        self.assertIn("attachment", respuesta["Content-Disposition"])
        return load_workbook(BytesIO(respuesta.content))

    def valores(self, hoja):
        return [[c for c in fila if c is not None] for fila in hoja.iter_rows(values_only=True)]

    def test_excel_trae_lo_mismo_que_la_pantalla(self):
        self.datos()
        self.entrar(self.encargado)
        libro = self.abrir(self.client.get(reverse("cortes:excel")))
        self.assertEqual(libro.sheetnames, [d.titulo for d in REPORTES.values()])
        for clave, definicion in REPORTES.items():
            valores = self.valores(libro[definicion.titulo])
            for tabla in self.reporte(clave).tablas:
                for fila in tabla.filas:
                    esperado = [
                        datetime.combine(v, time()) if isinstance(v, date) else
                        float(v) if hasattr(v, "quantize") else v
                        for v in fila if v not in (None, "")
                    ]
                    self.assertIn(esperado, [[v for v in f if v != ""] for f in valores])

    def test_excel_de_incidencias_respeta_el_filtro(self):
        self.datos()
        incidencias.abrir(Incidencia(descripcion="Fuga", prioridad="ALTA"), self.usuario)
        self.entrar(self.crear_usuario("especial", ACCESO_ESPECIAL))
        url = reverse("incidencias:excel")
        [hoja] = self.abrir(self.client.get(url))
        # Un texto que empieza con «=» no se vuelve fórmula.
        [celda] = [c for c in hoja["B"] if c.value == "=1+1"]
        self.assertEqual(celda.data_type, "s")
        [hoja] = self.abrir(self.client.get(url + "?prioridad=ALTA"))
        self.assertIn("Fuga", [c.value for c in hoja["B"]])
        self.assertNotIn("=1+1", [c.value for c in hoja["B"]])
        self.assertEqual(hoja["A2"].value, "Prioridad: Alta")
        self.entrar(self.crear_usuario("profe", PROFESOR))
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_checklist_en_excel_y_para_imprimir(self):
        puntos = list(PuntoChecklist.objects.filter(tipo="TORNO")[:2])
        revision = Checklist(maquina=self.torno, reviso="Marcelino")
        maquinas.guardar_checklist(revision, {
            puntos[0]: ("BIEN", False, ""), puntos[1]: ("MAL", True, "Rota"),
        }, self.usuario)
        self.entrar(self.usuario)
        [hoja] = self.abrir(self.client.get(reverse("maquinas:checklist_excel", args=[revision.pk])))
        filas = {f[1]: f for f in hoja.iter_rows(values_only=True) if f[1]}
        self.assertEqual(filas[puntos[0].texto][2], "X")
        self.assertEqual(filas[puntos[1].texto][3:], ("X", "GRAVE. Rota"))
        hoja = self.client.get(reverse("maquinas:checklist_imprimir", args=[revision.pk]))
        self.assertContains(hoja, "Firma del supervisor")
        self.entrar(self.crear_usuario("profe", PROFESOR))
        for vista in ("checklist_excel", "checklist_imprimir"):
            url = reverse(f"maquinas:{vista}", args=[revision.pk])
            self.assertEqual(self.client.get(url).status_code, 403)


class TablasTests(SimpleTestCase):

    def test_barra_y_calor(self):
        tabla = Tabla("", [Columna("A", "entero", barra=True), Columna("B", "calor")],
                      [[10, 1], [5, 0], [None, None]])
        [[a, b], [c, d], [e, _]] = tabla.renglones
        self.assertEqual((a.ancho, c.ancho, e.texto), ("100.0", "50.0", "—"))
        self.assertEqual((b.calor, b.texto, d.calor, d.texto), ("60", "100%", "", "0%"))

    def test_caracteres_que_excel_no_acepta(self):
        hoja = Workbook().active
        escribir_hoja(hoja, "T", [], [Tabla("", [Columna("A")], [["a\x0bb"]])])
        self.assertIn("ab", [c.value for c in hoja["A"]])
