from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from alumnos.models import Alumno
from almacen import servicios as almacen
from almacen.servicios import ErrorAlmacen
from avisos.canales import ErrorEnvio
from avisos.models import Aviso, Destinatario
from catalogos.models import Materia, Nivel, Periodo, Profesor
from horarios.models import Area, Clase
from horarios.servicios import impartidas_en_semana, marcar_sesion
from incidencias.models import Incidencia
from materiales.models import Material, SeccionMaterial
from personal.roles import ACCESO_ESPECIAL, ALMACENISTA, ENCARGADO, PROFESOR
from vales.models import DetalleVale, Vale

from . import servicios
from .checklist_inicial import cargar
from .models import (
    Checklist,
    Mantenimiento,
    Maquina,
    PuntoChecklist,
    RelojMantenimiento,
    UsoMaquina,
)
from .servicios import ErrorMaquina

LUNES = date(2026, 9, 7)


def a_las(hora, minuto=0, fecha=LUNES):
    """Hace que el sistema crea que es esa hora."""
    momento = timezone.make_aware(datetime.combine(fecha, time(hora, minuto)))
    return patch("django.utils.timezone.now", return_value=momento)


@override_settings(AVISOS_EN_SEGUNDO_PLANO=False)
class Base(TestCase):

    def setUp(self):
        self.usuario = self.crear_usuario("marcelino", ALMACENISTA)
        self.torno = Maquina.objects.create(tipo="TORNO", numero=1)
        self.otro_torno = Maquina.objects.create(tipo="TORNO", numero=2)

        periodo = Periodo.objects.create(
            nivel=Nivel.objects.get(clave="BT"), nombre="Semestre",
            fecha_inicio=LUNES - timedelta(days=30), fecha_fin=LUNES + timedelta(days=90),
        )
        self.materia = Materia.objects.create(nombre="Torno I", periodo=periodo)
        self.profesor = Profesor.objects.create(nombre="Ana Prueba")
        self.clase = self.crear_clase(8, 10)

        seccion = SeccionMaterial.objects.get(slug="torno")
        self.buril = Material.objects.create(seccion=seccion, nombre="Buril")
        self.lija = Material.objects.create(seccion=seccion, nombre="Lija", consumible=True)

    def crear_usuario(self, nombre, rol):
        usuario = User.objects.create_user(nombre, password="clave-segura-123")
        usuario.groups.add(Group.objects.get(name=rol))
        return usuario

    def crear_clase(self, inicio, fin, grupo="5.º A", dia=0):
        clase = Clase.objects.create(
            materia=self.materia, profesor=self.profesor, grupo=grupo,
            dia=dia, hora_inicio=time(inicio), hora_fin=time(fin),
        )
        clase.areas.set(Area.objects.filter(nombre="Torno"))
        return clase

    def crear_vale(self, matricula="1", material=None, con_materia=True, grupo="5A"):
        alumno = Alumno(
            matricula=matricula, nombre="Eva", apellido_paterno="Ruiz",
            especialidad="MECANICA", grupo=grupo, correo=f"a{matricula}@example.com",
        )
        alumno.set_password("secreta-123")
        alumno.save()
        vale = Vale.objects.create(
            alumno=alumno, materia="Torno I",
            materia_catalogo=self.materia if con_materia else None,
        )
        material = material or self.buril
        DetalleVale.objects.create(
            vale=vale, material=material, nombre_material=material.nombre,
            nombre_seccion="Torno", tipo_material=material.tipo, cantidad_solicitada=2,
        )
        return vale

    def entregar(self, vale, maquina=None):
        return almacen.entregar(vale, self.usuario, {}, maquina=maquina or self.torno)

    def recibir(self, vale, buenas=2, **extra):
        return almacen.recibir(
            vale, self.usuario, {vale.detalles.get().pk: (buenas, 0, 0)}, **extra
        )

    def horas(self, maquina=None):
        return Maquina.objects.con_horas().get(pk=(maquina or self.torno).pk).horas_totales

    def crear_reloj(self, **extra):
        datos = {"maquina": self.torno, "tarea": "Aceite", "cada_horas": 10, **extra}
        if "desde" not in datos:
            datos["desde"] = timezone.make_aware(datetime.combine(LUNES, time(0)))
        return RelojMantenimiento.objects.create(**datos)

    def anotar(self, horas, hora=12, fecha=LUNES):
        with a_las(hora, fecha=fecha), self.captureOnCommitCallbacks(execute=True):
            servicios.anotar_uso_a_mano(self.torno, fecha, Decimal(horas), self.usuario)

    def ver(self, reloj):
        return RelojMantenimiento.objects.con_horas().get(pk=reloj.pk)


# =================================================================
# HORAS DE USO
# =================================================================

class HorasDeClaseTests(Base):

    def test_cuentan_las_horas_de_la_clase(self):
        with a_las(8, 10):
            vale = self.entregar(self.crear_vale())
        self.assertEqual(vale.uso_maquina.clase, self.clase)
        self.assertEqual(self.horas(), 2)
        with a_las(9, 50):
            self.recibir(vale)
        self.assertEqual(self.horas(), 2)

    def test_dos_alumnos_en_la_misma_maquina_cuentan_una_vez(self):
        with a_las(8, 10):
            self.entregar(self.crear_vale("1"))
            self.entregar(self.crear_vale("2"))
            self.entregar(self.crear_vale("3"), self.otro_torno)
        self.assertEqual(self.horas(), 2)
        self.assertEqual(self.horas(self.otro_torno), 2)
        self.assertEqual(UsoMaquina.objects.get(maquina=self.torno).vales.count(), 2)

    def test_elige_la_clase_en_curso_del_grupo(self):
        tarde = self.crear_clase(12, 15)
        self.crear_clase(12, 13, grupo="5.º B")
        with a_las(10, 30):
            vale = self.entregar(self.crear_vale())
        self.assertEqual(vale.uso_maquina.clase, tarde)
        self.assertEqual(self.horas(), 3)

    def test_no_coincide_si_la_clase_ya_termino_o_es_otro_dia(self):
        with a_las(11):
            self.assertIsNone(self.entregar(self.crear_vale("1")).uso_maquina)
        with a_las(8, fecha=LUNES + timedelta(days=1)):
            self.assertIsNone(self.entregar(self.crear_vale("2")).uso_maquina)
        with a_las(8, fecha=LUNES + timedelta(days=98)):
            self.assertIsNone(self.entregar(self.crear_vale("3")).uso_maquina)
        self.assertEqual(self.horas(), 0)

    def test_sin_maquina_no_hay_uso(self):
        with a_las(8):
            vale = almacen.entregar(self.crear_vale(), self.usuario, {})
            self.recibir(vale)
        self.assertFalse(UsoMaquina.objects.exists())

    def test_vale_de_consumibles_toma_las_horas_de_la_clase(self):
        with a_las(8):
            vale = self.entregar(self.crear_vale(material=self.lija))
        self.assertEqual(vale.estado, Vale.Estado.DEVUELTO)
        self.assertEqual(self.horas(), 2)

    def test_quitar_la_clase_conserva_las_horas(self):
        with a_las(8):
            self.entregar(self.crear_vale())
        self.clase.delete()
        self.assertEqual(self.horas(), 2)


class HorasDeValeTests(Base):

    def vale_libre(self, matricula="1"):
        return self.crear_vale(matricula, con_materia=False)

    def test_tiempo_entre_entrega_y_primera_devolucion(self):
        with a_las(11):
            vale = self.entregar(self.vale_libre())
        self.assertEqual(self.horas(), 0)
        with a_las(12, 30):
            self.recibir(vale, buenas=1)
        self.assertEqual(self.horas(), Decimal("1.5"))
        with a_las(14):
            self.recibir(vale, buenas=1)
        self.assertEqual(self.horas(), Decimal("1.5"))

    def test_el_tiempo_compartido_no_se_duplica(self):
        with a_las(11):
            uno = self.entregar(self.vale_libre("1"))
        with a_las(11, 30):
            dos = self.entregar(self.vale_libre("2"))
        with a_las(12):
            self.recibir(dos)
        with a_las(13):
            self.recibir(uno)
        self.assertEqual(self.horas(), 2)

    def test_si_regresa_otro_dia_se_piden_las_horas(self):
        with a_las(11):
            vale = self.entregar(self.vale_libre())
        with a_las(9, fecha=LUNES + timedelta(days=1)):
            vale = self.recibir(vale)
        self.assertIsNone(vale.uso_maquina)
        servicios.anotar_horas_de_vale(vale, Decimal("1.5"), self.usuario)
        self.assertEqual(self.horas(), Decimal("1.5"))
        self.assertEqual(UsoMaquina.objects.get().fecha, LUNES)

    def test_horas_escritas_al_recibir(self):
        with a_las(8):
            vale = self.entregar(self.crear_vale())
        with a_las(9):
            self.recibir(vale, horas_maquina="0,75")
        self.assertEqual(self.horas(), Decimal("0.75"))

    def test_horas_no_validas_no_guardan_la_devolucion(self):
        with a_las(8):
            vale = self.entregar(self.crear_vale())
            for malo in ("abc", "-1", "25", "nan", "inf"):
                with self.assertRaises(ErrorAlmacen):
                    self.recibir(vale, horas_maquina=malo)
        vale.refresh_from_db()
        self.assertEqual(vale.estado, Vale.Estado.ENTREGADO)

    def test_uso_a_mano_y_horas_iniciales(self):
        Maquina.objects.filter(pk=self.torno.pk).update(horas_iniciales=100)
        with a_las(12):
            servicios.anotar_uso_a_mano(self.torno, LUNES, Decimal(3), self.usuario)
            with self.assertRaises(ErrorMaquina):
                servicios.anotar_uso_a_mano(
                    self.torno, LUNES + timedelta(days=1), Decimal(3), self.usuario,
                )
        self.assertEqual(self.horas(), 103)


class ClaseNoImpartidaTests(Base):

    def test_deja_de_sumar_y_se_puede_deshacer(self):
        with a_las(8):
            self.entregar(self.crear_vale())
            marcar_sesion(self.clase, LUNES, False, self.usuario, "Junta")
            self.assertEqual(self.horas(), 0)
            marcar_sesion(self.clase, LUNES, True, self.usuario)
        self.assertEqual(self.horas(), 2)

    def test_las_horas_escritas_a_mano_se_respetan(self):
        with a_las(8):
            vale = self.entregar(self.crear_vale())
            servicios.anotar_horas_de_vale(vale, Decimal(1), self.usuario)
            marcar_sesion(self.clase, LUNES, False, self.usuario)
        self.assertEqual(self.horas(), 1)

    def test_marcada_antes_no_se_usa_en_el_vale(self):
        with a_las(8):
            marcar_sesion(self.clase, LUNES, False, self.usuario)
            self.assertIsNone(self.entregar(self.crear_vale()).uso_maquina)

    def test_reporte_de_la_semana(self):
        self.crear_clase(8, 11, dia=1)
        self.crear_clase(8, 9, dia=4)
        martes = LUNES + timedelta(days=1)
        marcar_sesion(self.clase, LUNES, False, self.usuario)
        [fila] = impartidas_en_semana(LUNES, hoy=martes)
        self.assertEqual(
            (fila["programadas"], fila["no_impartidas"], fila["impartidas"]), (5, 2, 3),
        )
        [siguiente] = impartidas_en_semana(LUNES + timedelta(days=7), hoy=LUNES + timedelta(days=13))
        self.assertEqual(siguiente["impartidas"], 6)

    def test_pantalla_y_permisos(self):
        url = reverse("horarios:marcar_impartida", args=[self.clase.pk])
        datos = {"fecha": LUNES.isoformat(), "impartida": "no", "motivo": "Puente"}
        self.client.force_login(self.crear_usuario("especial", ACCESO_ESPECIAL))
        self.assertEqual(self.client.post(url, datos).status_code, 403)
        self.client.force_login(self.usuario)
        r = self.client.post(url, datos, follow=True)
        self.assertContains(r, "Puente")
        self.assertContains(r, "Sí se dio")
        # Un martes no tiene esa clase.
        datos["fecha"] = (LUNES + timedelta(days=1)).isoformat()
        self.assertContains(self.client.post(url, datos, follow=True), "no está en el horario")
        self.assertEqual(self.client.get(reverse("horarios:dia") + "?fecha=2026-99-99").status_code, 200)
        self.assertEqual(self.client.get(reverse("horarios:uso") + "?semana=2026-09-09").status_code, 200)


# =================================================================
# RELOJES
# =================================================================

class RelojTests(Base):

    def test_niveles_por_horas(self):
        reloj = self.crear_reloj()
        with a_las(20):
            for horas, nivel in (("8.99", 0), ("0.01", 1), ("0.99", 1), ("0.01", 2)):
                self.anotar(horas)
                self.assertEqual(self.ver(reloj).nivel, nivel)

    def test_vence_lo_que_ocurra_primero(self):
        reloj = self.crear_reloj(cada_dias=10)
        with a_las(8, fecha=LUNES + timedelta(days=9)):
            self.assertEqual(self.ver(reloj).nivel, 1)
        with a_las(8, fecha=LUNES + timedelta(days=10)):
            self.assertEqual(self.ver(reloj).nivel, 2)

    def test_el_uso_anterior_no_cuenta(self):
        self.anotar(5, hora=9)
        with a_las(10):
            reloj = self.crear_reloj(desde=timezone.now(), horas_previas=3)
        self.anotar(2, hora=11)
        self.assertEqual(self.ver(reloj).horas_uso, 5)

    def test_mantenimiento_reinicia_y_queda_en_el_historial(self):
        reloj = self.crear_reloj(horas_previas=2, avisado=2)
        self.anotar(9)
        servicios.cambiar_estado(self.torno, "MANTENIMIENTO")
        with a_las(13):
            servicios.registrar_mantenimiento(
                reloj, Mantenimiento(fecha=LUNES, realizado_por="Beto"),
                self.usuario, dejar_operativa=True,
            )
        reloj = self.ver(reloj)
        self.assertEqual((reloj.horas_uso, reloj.avisado), (0, 0))
        self.assertEqual(Mantenimiento.objects.get().horas_uso, 11)
        self.torno.refresh_from_db()
        self.assertTrue(self.torno.disponible)
        self.assertEqual(self.horas(), 9)

    def test_reinicia_a_cero_aunque_la_clase_no_haya_terminado(self):
        reloj = self.crear_reloj()
        with a_las(8, 30):
            self.entregar(self.crear_vale())
            self.assertEqual(self.ver(reloj).horas_uso, 2)
            servicios.registrar_mantenimiento(
                reloj, Mantenimiento(fecha=LUNES, realizado_por="Beto"), self.usuario,
            )
            self.assertEqual(self.ver(reloj).horas_uso, 0)
        self.anotar(1)
        self.assertEqual(self.ver(reloj).horas_uso, 1)

    def test_mantenimiento_de_un_dia_pasado(self):
        reloj = self.crear_reloj()
        self.anotar(3)
        self.anotar(4, fecha=LUNES + timedelta(days=2))
        with a_las(9, fecha=LUNES + timedelta(days=3)):
            servicios.registrar_mantenimiento(
                reloj, Mantenimiento(fecha=LUNES + timedelta(days=1), realizado_por="Beto"),
                self.usuario,
            )
            self.assertEqual(self.ver(reloj).horas_uso, 4)
            with self.assertRaises(ErrorMaquina):
                servicios.registrar_mantenimiento(
                    reloj, Mantenimiento(fecha=LUNES, realizado_por="Beto"), self.usuario,
                )

    def test_crear_en_todas_las_del_tipo(self):
        self.crear_reloj(maquina=self.otro_torno, tarea="Banda")
        taladro = Maquina.objects.create(tipo="TALADRO_FRESADOR", numero=1)
        nuevo = RelojMantenimiento(maquina=self.torno, tarea="Aceite", cada_dias=30, horas_previas=5)
        self.assertEqual(servicios.guardar_reloj(nuevo, en_todas=True), 2)
        self.assertEqual(self.otro_torno.relojes.get(tarea="Aceite").horas_previas, 0)
        self.assertFalse(taladro.relojes.exists())


@patch("avisos.canales.CanalTelegram.enviar")
class AvisosTests(Base):

    def destinatario(self, **extra):
        return Destinatario.objects.create(nombre="Marcelino", chat_id="1", **extra)

    def avisos(self):
        return Aviso.objects.filter(tipo=Aviso.Tipo.MANTENIMIENTO).order_by("pk")

    def test_una_vez_por_nivel(self, enviar):
        self.destinatario()
        reloj = self.crear_reloj()
        self.anotar(8)
        self.assertEqual(self.avisos().count(), 0)
        self.anotar(1)
        self.anotar("0.5")
        self.assertEqual(self.avisos().count(), 1)
        self.assertIn("Torno 1 · Aceite · lleva 9 de 10 h", self.avisos()[0].texto)
        self.anotar(1)
        self.anotar(1)
        self.assertEqual(self.avisos().count(), 2)
        self.assertIn("Vencido", self.avisos()[1].texto)
        self.assertEqual(self.ver(reloj).avisado, 2)

    def test_corregir_horas_permite_avisar_otra_vez(self, enviar):
        self.destinatario()
        self.crear_reloj()
        self.anotar(9)
        with self.captureOnCommitCallbacks(execute=True):
            servicios.corregir_uso(UsoMaquina.objects.get(), Decimal(1), self.usuario)
        self.anotar(8)
        self.assertEqual(self.avisos().count(), 2)

    def test_si_falla_se_reintenta_con_el_resumen(self, enviar):
        self.destinatario(recibe_resumen=False)
        reloj = self.crear_reloj()
        enviar.side_effect = ErrorEnvio("sin internet")
        self.anotar(9)
        self.assertEqual(self.ver(reloj).avisado, 0)
        enviar.side_effect = None
        with a_las(20):
            call_command("enviar_resumen", stdout=StringIO())
            call_command("enviar_resumen", stdout=StringIO())
        self.assertEqual(self.avisos().filter(estado="ENVIADO").count(), 1)

    def test_por_dias_se_revisa_con_el_resumen(self, enviar):
        self.destinatario()
        self.crear_reloj(cada_horas=None, cada_dias=7)
        self.crear_reloj(tarea="Detenido", cada_horas=None, cada_dias=1, activo=False)
        with a_las(20, fecha=LUNES + timedelta(days=7)):
            call_command("enviar_resumen", stdout=StringIO())
        self.assertIn("lleva 7 de 7 días", self.avisos().get().texto)
        self.assertNotIn("Detenido", self.avisos().get().texto)

    def test_solo_a_quien_lo_recibe(self, enviar):
        self.destinatario(recibe_mantenimiento=False)
        self.crear_reloj()
        self.anotar(9)
        self.assertEqual(self.avisos().count(), 0)


# =================================================================
# CHECKLISTS
# =================================================================

class PuntosTests(TestCase):

    def test_vienen_los_del_excel(self):
        for tipo, total in (("TORNO", 36), ("TALADRO_FRESADOR", 39), ("FRESADORA", 39), ("SOLDADORA", 0)):
            self.assertEqual(PuntoChecklist.objects.filter(tipo=tipo).count(), total)
        ultimo = PuntoChecklist.objects.filter(tipo="TORNO").last()
        self.assertEqual((ultimo.referencia, ultimo.seccion[:2]), ("7.3", "7."))

    def test_cargar_otra_vez_no_duplica(self):
        cargar(PuntoChecklist)
        self.assertEqual(PuntoChecklist.objects.count(), 114)


class ChecklistTests(Base):

    def setUp(self):
        super().setUp()
        self.puntos = list(servicios.puntos_para(self.torno))
        self.client.force_login(self.usuario)
        self.url = reverse("maquinas:nuevo_checklist", args=[self.torno.pk])

    def datos(self, malos=(), graves=(), **extra):
        datos = {"fecha": timezone.localdate().isoformat(), "reviso": "Beto", "cargo": "5.º A", **extra}
        for i, punto in enumerate(self.puntos):
            datos[f"resultado_{punto.pk}"] = "MAL" if i in malos or i in graves else "BIEN"
            if i in graves:
                datos[f"grave_{punto.pk}"] = "on"
            if i in malos:
                datos[f"observacion_{punto.pk}"] = "Está flojo"
        return datos

    def test_todo_bien(self):
        r = self.client.post(self.url, self.datos(), follow=True)
        self.assertContains(r, "36 puntos revisados, todos BIEN")
        self.assertFalse(Incidencia.objects.exists())

    def test_cada_mal_abre_una_incidencia_media(self):
        r = self.client.post(self.url, self.datos(malos=(0, 3)), follow=True)
        self.assertContains(r, "2 en MAL")
        self.assertEqual(Incidencia.objects.count(), 2)
        incidencia = Incidencia.objects.order_by("pk").first()
        self.assertEqual(
            (incidencia.prioridad, incidencia.origen, incidencia.maquina, incidencia.creado_por),
            ("MEDIA", "CHECKLIST", self.torno, self.usuario),
        )
        self.assertIn("Torno 1: 1.1 Limpieza y lubricación", incidencia.descripcion)
        self.assertIn("Está flojo", incidencia.descripcion)
        self.torno.refresh_from_db()
        self.assertTrue(self.torno.disponible)

    def test_grave_sube_a_alta_y_saca_de_servicio(self):
        self.client.post(self.url, self.datos(malos=(0,)))
        self.client.post(self.url, self.datos(graves=(0,)))
        incidencia = Incidencia.objects.get()
        self.assertEqual(incidencia.prioridad, "ALTA")
        self.torno.refresh_from_db()
        self.assertEqual(self.torno.estado, "FUERA_SERVICIO")

    def test_no_duplica_si_sigue_abierta(self):
        self.client.post(self.url, self.datos(malos=(0,)))
        self.client.post(self.url, self.datos(malos=(0,)))
        incidencia = Incidencia.objects.get()
        self.assertIn("Sigue en MAL", incidencia.seguimientos.last().comentario)
        # En otra máquina, o ya cerrada, sí es una incidencia nueva.
        self.client.post(
            reverse("maquinas:nuevo_checklist", args=[self.otro_torno.pk]), self.datos(malos=(0,)),
        )
        Incidencia.objects.filter(pk=incidencia.pk).update(estado="CERRADO")
        self.client.post(self.url, self.datos(malos=(0,)))
        self.assertEqual(Incidencia.objects.count(), 3)

    def test_grave_en_un_punto_bien_no_cuenta(self):
        datos = self.datos()
        datos[f"grave_{self.puntos[0].pk}"] = "on"
        self.client.post(self.url, datos)
        self.torno.refresh_from_db()
        self.assertTrue(self.torno.disponible)

    def test_si_falta_un_punto_no_se_guarda_ni_se_pierde_lo_marcado(self):
        datos = self.datos(malos=(1,))
        del datos[f"resultado_{self.puntos[0].pk}"]
        r = self.client.post(self.url, datos)
        self.assertContains(r, "Falta marcar 1 punto.")
        self.assertContains(r, "Está flojo")
        self.assertFalse(Checklist.objects.exists())

    def test_fechas(self):
        manana = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.assertContains(self.client.post(self.url, self.datos(fecha=manana)), "no puede ser futura")
        hoy = timezone.localdate().isoformat()
        self.assertContains(
            self.client.post(self.url, self.datos(proxima_fecha=hoy)), "Debe ser posterior",
        )

    def test_cambiar_un_punto_no_altera_lo_revisado(self):
        self.client.post(self.url, self.datos())
        PuntoChecklist.objects.filter(pk=self.puntos[0].pk).update(texto="Otro texto", activo=False)
        respuesta = Checklist.objects.get().respuestas.first()
        self.assertEqual(respuesta.texto, "Limpieza y lubricación")
        self.assertEqual(servicios.puntos_para(self.torno).count(), 35)

    def test_las_soldadoras_no_llevan(self):
        soldadora = Maquina.objects.create(tipo="SOLDADORA", numero=1)
        r = self.client.get(reverse("maquinas:nuevo_checklist", args=[soldadora.pk]), follow=True)
        self.assertContains(r, "no llevan checklist")


# =================================================================
# PANTALLAS Y PERMISOS
# =================================================================

class PantallasTests(Base):

    def entrar(self, rol):
        self.client.force_login(self.crear_usuario(rol.replace(" ", ""), rol))

    def test_quien_entra(self):
        reloj = self.crear_reloj()
        ficha, m = [self.torno.pk], "maquinas:"
        consulta = [(m + "lista", []), (m + "ficha", ficha), (m + "mantenimiento", []), (m + "nuevo_checklist", ficha)]
        mantener = [(m + "registrar_mantenimiento", [reloj.pk])]
        configurar = [(m + "nuevo_reloj", ficha), (m + "editar_reloj", [reloj.pk])]
        for rol, permitidas in (
            (ENCARGADO, consulta + mantener + configurar),
            (ALMACENISTA, consulta + mantener),
            (ACCESO_ESPECIAL, consulta),
            (PROFESOR, []),
        ):
            self.entrar(rol)
            for nombre, args in consulta + mantener + configurar:
                with self.subTest(rol=rol, pantalla=nombre):
                    esperado = 200 if (nombre, args) in permitidas else 403
                    self.assertEqual(
                        self.client.get(reverse(nombre, args=args)).status_code, esperado,
                    )

    def test_acceso_especial_no_cambia_horas_ni_estado(self):
        with a_las(8):
            vale = self.entregar(self.crear_vale())
        self.entrar(ACCESO_ESPECIAL)
        for nombre, pk in (
            ("estado", self.torno.pk), ("anotar_horas", self.torno.pk),
            ("corregir_uso", UsoMaquina.objects.get().pk), ("horas_vale", vale.pk),
        ):
            r = self.client.post(reverse(f"maquinas:{nombre}", args=[pk]), {"horas": 5, "estado": "MANTENIMIENTO"})
            self.assertEqual(r.status_code, 403)
        self.assertEqual(self.horas(), 2)

    def test_puntos_solo_los_cambia_el_encargado(self):
        url = reverse("admin:maquinas_puntochecklist_changelist")
        for rol, esperado in ((ENCARGADO, 200), (ALMACENISTA, 403)):
            usuario = self.crear_usuario("admin" + rol[0], rol)
            User.objects.filter(pk=usuario.pk).update(is_staff=True)
            self.client.force_login(User.objects.get(pk=usuario.pk))
            self.assertEqual(self.client.get(url).status_code, esperado)

    def test_formulario_de_reloj(self):
        self.entrar(ENCARGADO)
        url = reverse("maquinas:nuevo_reloj", args=[self.torno.pk])
        hoy = timezone.localdate().isoformat()
        datos = {"tarea": "Aceite", "ultimo": hoy, "horas_previas": 0}
        self.assertContains(self.client.post(url, datos), "Escribe cada cuántas horas")
        r = self.client.post(url, {**datos, "cada_horas": 200, "en_todas": "on"}, follow=True)
        self.assertContains(r, "Reloj creado en 2 máquinas")
        self.assertContains(self.client.post(url, {**datos, "cada_horas": 5}), "ya tiene un reloj")

        # Cambiar el intervalo conserva el momento del último mantenimiento.
        reloj = self.torno.relojes.get()
        self.client.post(
            reverse("maquinas:editar_reloj", args=[reloj.pk]),
            {**datos, "cada_horas": 100, "activo": "on"},
        )
        despues = self.torno.relojes.get()
        self.assertEqual((despues.cada_horas, despues.desde), (100, reloj.desde))

    def test_recorrido_del_vale(self):
        self.client.force_login(self.usuario)
        self.crear_reloj()
        vale = self.crear_vale(con_materia=False)
        detalle = vale.detalles.get()
        ficha_vale = reverse("almacen:vale", args=[vale.pk])
        self.client.post(reverse("almacen:entregar", args=[vale.pk]), {"maquina": self.torno.pk})
        self.assertContains(self.client.get(ficha_vale), "Horas de uso de Torno 1")
        self.client.post(
            reverse("almacen:recibir", args=[vale.pk]),
            {f"buenas_{detalle.pk}": 2, "horas_maquina": "1.5"},
        )
        self.assertEqual(self.horas(), Decimal("1.5"))
        self.client.post(reverse("maquinas:horas_vale", args=[vale.pk]), {"horas": "2.25"})
        r = self.client.get(reverse("maquinas:ficha", args=[self.torno.pk]))
        self.assertContains(r, "2.25 h")
        self.assertContains(r, vale.folio)

    def test_consumibles_sin_clase_piden_las_horas(self):
        self.client.force_login(self.usuario)
        vale = self.crear_vale(material=self.lija, con_materia=False)
        r = self.client.post(
            reverse("almacen:entregar", args=[vale.pk]), {"maquina": self.torno.pk}, follow=True,
        )
        self.assertContains(r, "Falta anotar cuántas horas trabajó Torno 1")

    def test_fecha_mal_escrita_al_anotar_horas(self):
        self.client.force_login(self.usuario)
        for fecha in ("", "2026-99-99"):
            r = self.client.post(
                reverse("maquinas:anotar_horas", args=[self.torno.pk]),
                {"fecha": fecha, "horas": 2}, follow=True,
            )
            self.assertContains(r, "Elige la fecha del uso")
