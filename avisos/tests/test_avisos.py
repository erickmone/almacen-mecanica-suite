import io
import json
import urllib.error
from datetime import date, datetime, timedelta
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from alumnos.models import Alumno
from catalogos.models import Profesor
from materiales.models import Material, SeccionMaterial
from personal.roles import ALMACENISTA, ENCARGADO
from vales.models import DetalleVale, Vale

from avisos import mensajes, servicios
from avisos.canales import CanalTelegram, ErrorEnvio
from avisos.models import Aviso, Destinatario

TOKEN = "123456:ABC-prueba"


def crear_alumno(matricula="20260001"):
    alumno = Alumno(
        matricula=matricula,
        nombre="Ana",
        apellido_paterno="López",
        apellido_materno="Ruiz",
        especialidad="MECANICA",
        grupo="3A",
        correo="ana@example.com",
    )
    alumno.set_password("secreta-123")
    alumno.save()
    return alumno


def crear_vale(alumno, material, cantidad=1, fecha=None, estado=Vale.Estado.PENDIENTE):
    vale = Vale.objects.create(
        alumno=alumno,
        materia="Máquinas herramienta",
        profesor_responsable="Ing. Pérez",
        fecha_entrega_programada=fecha,
        estado=estado,
    )
    DetalleVale.objects.create(
        vale=vale,
        material=material,
        nombre_material=material.nombre,
        nombre_seccion=material.seccion.nombre,
        tipo_material=material.tipo,
        cantidad_solicitada=cantidad,
    )
    return vale


class RespuestaFalsa(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def respuesta(datos):
    return RespuestaFalsa(json.dumps(datos).encode("utf-8"))


@override_settings(TELEGRAM_BOT_TOKEN=TOKEN, AVISOS_EN_SEGUNDO_PLANO=False)
class Base(TestCase):
    def setUp(self):
        self.torno = SeccionMaterial.objects.get(slug="torno")
        self.material = Material.objects.create(seccion=self.torno, nombre="Buril de prueba")
        self.alumno = crear_alumno()
        self.marcelino = Destinatario.objects.create(nombre="Marcelino", chat_id="111")
        # Simula Telegram: guarda lo que se le mandó.
        self.enviados = []
        parche = mock.patch.object(
            CanalTelegram,
            "enviar",
            autospec=True,
            side_effect=lambda canal, chat_id, texto: self.enviados.append((chat_id, texto)),
        )
        self.enviar = parche.start()
        self.addCleanup(parche.stop)


class MensajesTests(Base):
    def test_texto_vale_nuevo(self):
        vale = crear_vale(self.alumno, self.material, 3, fecha=date(2026, 12, 7))
        texto = mensajes.texto_vale_nuevo(vale)
        self.assertIn(vale.folio, texto)
        self.assertIn("Ana López Ruiz (20260001)", texto)
        self.assertIn("Máquinas herramienta", texto)
        self.assertIn("Ing. Pérez", texto)
        self.assertIn("lunes 7 de diciembre", texto)
        self.assertIn("3 × Buril de prueba", texto)

    def test_texto_vale_con_kit(self):
        vale = crear_vale(self.alumno, self.material)
        vale.detalles.update(contenido_kit=[{"nombre": "Llave Allen", "cantidad": 2}])
        self.assertIn("2 Llave Allen", mensajes.texto_vale_nuevo(vale))

    def test_resumen(self):
        hoy = date(2026, 12, 4)
        crear_vale(self.alumno, self.material, 2, fecha=hoy + timedelta(days=1))
        crear_vale(self.alumno, self.material, 1, fecha=hoy - timedelta(days=2))
        crear_vale(self.alumno, self.material, 1, fecha=hoy + timedelta(days=1),
                   estado=Vale.Estado.CANCELADO)
        crear_vale(self.alumno, self.material, 1, estado=Vale.Estado.ENTREGADO)

        texto = mensajes.texto_resumen(hoy)
        self.assertIn("viernes 4 de diciembre", texto)
        self.assertIn("Para entregar mañana (sábado 5 de diciembre): 1", texto)
        self.assertIn("Atrasados, sin entregar: 1", texto)
        self.assertIn("sin devolver: 1", texto)

    def test_resumen_largo_se_corta(self):
        manana = date(2026, 12, 5)
        for _ in range(mensajes.MAXIMO_EN_LISTA + 3):
            crear_vale(self.alumno, self.material, fecha=manana)
        texto = mensajes.texto_resumen(date(2026, 12, 4))
        self.assertIn("… y 3 más", texto)


class EnvioTests(Base):
    def test_vale_nuevo_solo_a_activos_que_lo_reciben(self):
        Destinatario.objects.create(nombre="Inactivo", chat_id="222", activo=False)
        Destinatario.objects.create(nombre="Solo resumen", chat_id="333", recibe_vales_nuevos=False)
        vale = crear_vale(self.alumno, self.material)

        servicios.avisar_vale_nuevo(vale)

        self.assertEqual([c for c, _ in self.enviados], ["111"])
        aviso = Aviso.objects.get()
        self.assertEqual(aviso.estado, Aviso.Estado.ENVIADO)
        self.assertEqual(aviso.tipo, Aviso.Tipo.VALE_NUEVO)
        self.assertEqual(aviso.vale, vale)

    def test_fallo_queda_registrado(self):
        self.enviar.side_effect = ErrorEnvio("sin internet")
        servicios.avisar_vale_nuevo(crear_vale(self.alumno, self.material))
        aviso = Aviso.objects.get()
        self.assertEqual(aviso.estado, Aviso.Estado.FALLIDO)
        self.assertEqual(aviso.error, "sin internet")

    def test_error_inesperado_no_rompe(self):
        self.enviar.side_effect = RuntimeError("algo raro")
        servicios.avisar_vale_nuevo(crear_vale(self.alumno, self.material))
        self.assertEqual(Aviso.objects.get().estado, Aviso.Estado.FALLIDO)

    def test_sin_destinatarios_no_hace_nada(self):
        Destinatario.objects.all().delete()
        servicios.avisar_vale_nuevo(crear_vale(self.alumno, self.material))
        self.assertFalse(Aviso.objects.exists())

    @override_settings(AVISOS_EN_SEGUNDO_PLANO=True)
    def test_segundo_plano_usa_hilo(self):
        with mock.patch("avisos.servicios.threading.Thread") as hilo:
            servicios.avisar_vale_nuevo(crear_vale(self.alumno, self.material))
        hilo.return_value.start.assert_called_once()
        self.assertEqual(self.enviados, [])

    def test_comando_resumen(self):
        Destinatario.objects.create(nombre="Solo vales", chat_id="444", recibe_resumen=False)
        salida = io.StringIO()
        call_command("enviar_resumen", "--fecha", "2026-12-04", stdout=salida)
        self.assertIn("Enviado a Marcelino", salida.getvalue())
        self.assertEqual([c for c, _ in self.enviados], ["111"])
        self.assertEqual(Aviso.objects.get().tipo, Aviso.Tipo.RESUMEN)

    def test_comando_resumen_sin_destinatarios(self):
        Destinatario.objects.all().delete()
        salida = io.StringIO()
        call_command("enviar_resumen", stdout=salida)
        self.assertIn("No hay destinatarios", salida.getvalue())


class GenerarValeTests(Base):
    """El alumno genera su vale y el almacenista recibe el aviso."""

    def preparar_sesion(self):
        profesor = Profesor.objects.create(nombre="Ing. Pérez")
        sesion = self.client.session
        sesion["alumno_id"] = self.alumno.pk
        sesion["carrito"] = {str(self.material.pk): {"cantidad": 2}}
        sesion["materia_vale"] = "Máquinas herramienta"
        sesion["profesor_vale"] = str(profesor.pk)
        sesion.save()

    def generar(self):
        mediodia = timezone.make_aware(datetime(2026, 12, 4, 12, 0))
        with mock.patch("vales.views.timezone.localtime", return_value=mediodia):
            return self.client.post(reverse("vales:generar"))

    def test_aviso_al_generar(self):
        self.preparar_sesion()
        respuesta_http = self.generar()
        vale = Vale.objects.get()
        self.assertRedirects(respuesta_http, reverse("vales:confirmacion", args=[vale.pk]),
                             fetch_redirect_response=False)
        self.assertEqual(len(self.enviados), 1)
        self.assertIn(vale.folio, self.enviados[0][1])
        self.assertIn("2 × Buril de prueba", self.enviados[0][1])

    def test_vale_se_guarda_aunque_falle_el_aviso(self):
        self.preparar_sesion()
        with mock.patch("vales.views.avisar_vale_nuevo", side_effect=RuntimeError("x")):
            self.generar()
        self.assertEqual(Vale.objects.count(), 1)


class CanalTelegramTests(TestCase):
    def setUp(self):
        self.canal = CanalTelegram()

    @override_settings(TELEGRAM_BOT_TOKEN="")
    def test_sin_token(self):
        with self.assertRaisesMessage(ErrorEnvio, "Falta la clave del bot"):
            self.canal.enviar("1", "hola")

    @override_settings(TELEGRAM_BOT_TOKEN=TOKEN)
    def test_peticion_correcta(self):
        with mock.patch("urllib.request.urlopen", return_value=respuesta({"ok": True, "result": {}})) as abrir:
            self.canal.enviar("987", "hola")
        peticion = abrir.call_args.args[0]
        self.assertEqual(peticion.full_url, f"https://api.telegram.org/bot{TOKEN}/sendMessage")
        cuerpo = json.loads(peticion.data)
        self.assertEqual(cuerpo["chat_id"], "987")
        self.assertEqual(cuerpo["text"], "hola")

    @override_settings(TELEGRAM_BOT_TOKEN=TOKEN)
    def test_mensaje_largo_se_recorta(self):
        with mock.patch("urllib.request.urlopen", return_value=respuesta({"ok": True})) as abrir:
            self.canal.enviar("987", "x" * 5000)
        self.assertLessEqual(len(json.loads(abrir.call_args.args[0].data)["text"]), 4096)

    @override_settings(TELEGRAM_BOT_TOKEN=TOKEN)
    def test_chat_no_encontrado(self):
        error = urllib.error.HTTPError(
            "url", 400, "Bad Request", {},
            io.BytesIO(b'{"ok":false,"error_code":400,"description":"Bad Request: chat not found"}'),
        )
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaisesMessage(ErrorEnvio, "pulsar Iniciar"):
                self.canal.enviar("987", "hola")

    @override_settings(TELEGRAM_BOT_TOKEN=TOKEN)
    def test_sin_internet(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("sin red")):
            with self.assertRaisesMessage(ErrorEnvio, "internet"):
                self.canal.enviar("987", "hola")

    @override_settings(TELEGRAM_BOT_TOKEN=TOKEN)
    def test_comando_telegram_chats(self):
        respuestas = [
            respuesta({"ok": True, "result": {"username": "almacen_bot"}}),
            respuesta({"ok": True, "result": [
                {"update_id": 1, "message": {"chat": {"id": 555, "first_name": "Marcelino", "last_name": "Rodríguez"}}},
            ]}),
        ]
        salida = io.StringIO()
        with mock.patch("urllib.request.urlopen", side_effect=respuestas):
            call_command("telegram_chats", stdout=salida)
        self.assertIn("@almacen_bot", salida.getvalue())
        self.assertIn("555", salida.getvalue())
        self.assertIn("Marcelino Rodríguez", salida.getvalue())


@override_settings(TELEGRAM_BOT_TOKEN=TOKEN, AVISOS_EN_SEGUNDO_PLANO=False)
class AdminTests(TestCase):
    def usuario(self, rol):
        usuario = User.objects.create_user(rol, password="clave-segura-123")
        usuario.groups.add(Group.objects.get(name=rol))
        self.client.force_login(usuario)
        return usuario

    def test_encargado_administra_destinatarios_y_prueba(self):
        self.usuario(ENCARGADO)
        destinatario = Destinatario.objects.create(nombre="Marcelino", chat_id="111")
        lista = reverse("admin:avisos_destinatario_changelist")
        self.assertEqual(self.client.get(reverse("admin:avisos_destinatario_add")).status_code, 200)
        with mock.patch.object(CanalTelegram, "enviar") as enviar:
            respuesta_http = self.client.post(
                lista,
                {"action": "enviar_mensaje_de_prueba", "_selected_action": [destinatario.pk]},
                follow=True,
            )
        enviar.assert_called_once()
        self.assertContains(respuesta_http, "Mensaje de prueba enviado a Marcelino")
        self.assertEqual(Aviso.objects.get().tipo, Aviso.Tipo.PRUEBA)

    def test_almacenista_solo_consulta(self):
        self.usuario(ALMACENISTA)
        self.assertEqual(self.client.get(reverse("admin:avisos_destinatario_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:avisos_aviso_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:avisos_destinatario_add")).status_code, 403)

    def test_panel_enlaza_avisos(self):
        self.usuario(ENCARGADO)
        respuesta_http = self.client.get(reverse("personal:inicio"))
        self.assertContains(respuesta_http, reverse("admin:avisos_destinatario_changelist"))
