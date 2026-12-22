import shutil
import tempfile
from io import BytesIO
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from almacen import servicios as almacen
from almacen.servicios import ErrorAlmacen
from almacen.tests import crear_alumno, crear_vale
from avisos.canales import CanalTelegram, ErrorEnvio
from avisos.models import Aviso, Destinatario
from maquinas.models import Maquina
from materiales.models import Material, SeccionMaterial
from personal.roles import ACCESO_ESPECIAL, ALMACENISTA, ENCARGADO, PROFESOR

from . import servicios
from .fotos import MAXIMO_POR_ENVIO
from .models import FotoIncidencia, Incidencia
from .servicios import ErrorIncidencia

Estado = Incidencia.Estado
Prioridad = Incidencia.Prioridad


def crear_usuario(nombre, rol=None):
    usuario = User.objects.create_user(nombre, password="clave-segura-123")
    if rol:
        usuario.groups.add(Group.objects.get(name=rol))
    return usuario


class Base(TestCase):

    def setUp(self):
        self.usuario = crear_usuario("marcelino", ALMACENISTA)
        self.especial = crear_usuario("especial", ACCESO_ESPECIAL)
        self.torno = SeccionMaterial.objects.get(slug="torno")
        self.material = Material.objects.create(seccion=self.torno, nombre="Buril de prueba")
        self.otro = Material.objects.create(seccion=self.torno, nombre="Calibrador de prueba")
        self.maquina = Maquina.objects.create(tipo=Maquina.Tipo.TORNO, numero=3)
        self.alumno = crear_alumno()

    def abrir(self, descripcion="La lámpara no enciende", **datos):
        return servicios.abrir(Incidencia(descripcion=descripcion, **datos), self.usuario)

    def seguir(self, incidencia, **cambios):
        datos = {
            "estado": incidencia.estado,
            "prioridad": incidencia.prioridad,
            "asignado_a": incidencia.asignado_a,
        }
        datos.update(cambios)
        return servicios.dar_seguimiento(incidencia, self.usuario, **datos)

    def vale_entregado(self, *renglones):
        vale = crear_vale(self.alumno, *renglones)
        return almacen.entregar(vale, self.usuario, {}, maquina=self.maquina)


class AccesoTests(Base):

    def paginas(self):
        incidencia = self.abrir()
        return [
            reverse("incidencias:tablero"),
            reverse("incidencias:nueva"),
            reverse("incidencias:detalle", args=[incidencia.pk]),
        ]

    def test_entran_los_tres_roles(self):
        paginas = self.paginas()
        for usuario in (self.usuario, self.especial, crear_usuario("jefe", ENCARGADO)):
            self.client.force_login(usuario)
            for pagina in paginas:
                self.assertEqual(self.client.get(pagina).status_code, 200, (usuario, pagina))
            self.assertContains(
                self.client.get(reverse("personal:inicio")), reverse("incidencias:tablero")
            )

    def test_no_entran_profesor_ni_cuenta_sin_rol(self):
        paginas = self.paginas()
        for usuario in (crear_usuario("profe", PROFESOR), crear_usuario("nadie")):
            self.client.force_login(usuario)
            for pagina in paginas:
                self.assertEqual(self.client.get(pagina).status_code, 403, (usuario, pagina))
                self.assertEqual(self.client.post(pagina).status_code, 403, (usuario, pagina))

    def test_alumno_no_entra(self):
        sesion = self.client.session
        sesion["alumno_id"] = self.alumno.pk
        sesion.save()
        for pagina in self.paginas():
            self.assertRedirects(
                self.client.get(pagina), f"{reverse('personal:entrar')}?next={pagina}"
            )

    def test_enlaces_del_almacen_solo_para_el_almacen(self):
        vale = self.vale_entregado((self.material, 1))
        incidencia = self.abrir(vale=vale, material=self.material)
        pagina = reverse("incidencias:detalle", args=[incidencia.pk])
        enlace = reverse("almacen:vale", args=[vale.pk])
        self.client.force_login(self.especial)
        r = self.client.get(pagina)
        self.assertContains(r, vale.folio)
        self.assertNotContains(r, enlace)
        self.client.force_login(self.usuario)
        self.assertContains(self.client.get(pagina), enlace)


class AltaTests(Base):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.especial)
        self.url = reverse("incidencias:nueva")

    def test_solo_lo_obligatorio(self):
        r = self.client.post(self.url, {"descripcion": "Fuga de aceite", "prioridad": "BAJA"})
        incidencia = Incidencia.objects.get()
        self.assertRedirects(r, reverse("incidencias:detalle", args=[incidencia.pk]))
        self.assertRegex(incidencia.folio, r"^INC-\d{4}-\d{6}$")
        self.assertEqual(incidencia.creado_por, self.especial)
        self.assertEqual(incidencia.estado, Estado.SIN_EMPEZAR)
        self.assertEqual(incidencia.origen, Incidencia.Origen.MANUAL)
        self.assertEqual(incidencia.seguimientos.count(), 1)

    def test_sin_descripcion_no_guarda(self):
        r = self.client.post(self.url, {"descripcion": "  ", "prioridad": "BAJA"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "error-campo")
        self.assertFalse(Incidencia.objects.exists())

    def test_ligada_a_un_vale(self):
        vale = self.vale_entregado((self.material, 1))
        self.client.post(self.url, {
            "descripcion": "Reporte", "prioridad": "MEDIA",
            "folio_vale": f" {vale.folio.lower()} ", "asignado_a": self.usuario.pk,
        })
        incidencia = Incidencia.objects.get()
        self.assertEqual(incidencia.vale, vale)
        self.assertEqual(incidencia.alumno, self.alumno)
        self.assertEqual(incidencia.maquina, self.maquina)
        self.assertEqual(incidencia.asignado_a, self.usuario)

    def test_vale_que_no_existe(self):
        r = self.client.post(self.url, {
            "descripcion": "Reporte", "prioridad": "MEDIA", "folio_vale": "VA-1",
        })
        self.assertContains(r, "No existe un vale con ese folio")
        self.assertFalse(Incidencia.objects.exists())

    def test_no_se_asigna_a_quien_no_tiene_acceso(self):
        profe = crear_usuario("profe", PROFESOR)
        self.client.post(self.url, {
            "descripcion": "Reporte", "prioridad": "MEDIA", "asignado_a": profe.pk,
        })
        self.assertFalse(Incidencia.objects.exists())


class SeguimientoTests(Base):

    def test_cerrar_y_reabrir(self):
        incidencia = self.seguir(self.abrir(), estado=Estado.CERRADO)
        self.assertIsNotNone(incidencia.fecha_resolucion)
        cierre = incidencia.fecha_resolucion
        # Comentar una cerrada no mueve la fecha.
        incidencia = self.seguir(incidencia, comentario="Quedó bien")
        self.assertEqual(incidencia.fecha_resolucion, cierre)
        incidencia = self.seguir(incidencia, estado=Estado.EN_PROCESO)
        self.assertIsNone(incidencia.fecha_resolucion)
        cambios = list(incidencia.seguimientos.values_list("cambios", flat=True))
        self.assertIn("Estado: Sin empezar → Cerrado", cambios)
        self.assertIn("Estado: Cerrado → En proceso", cambios)

    def test_sin_cambios_ni_comentario(self):
        with self.assertRaises(ErrorIncidencia):
            self.seguir(self.abrir(), comentario="   ")

    def test_desde_la_pantalla(self):
        incidencia = self.abrir()
        self.client.force_login(self.especial)
        r = self.client.post(
            reverse("incidencias:detalle", args=[incidencia.pk]),
            {
                "estado": "EN_PROCESO", "prioridad": "BAJA",
                "asignado_a": self.usuario.pk, "comentario": "Ya pedí el foco",
            },
            follow=True,
        )
        self.assertContains(r, "Ya pedí el foco")
        self.assertContains(r, "Asignado a: Sin asignar → marcelino")
        incidencia.refresh_from_db()
        self.assertEqual(incidencia.estado, Estado.EN_PROCESO)
        self.assertEqual(incidencia.seguimientos.last().usuario, self.especial)

    def test_conserva_al_responsable_que_perdio_el_rol(self):
        incidencia = self.abrir(asignado_a=self.especial)
        self.especial.groups.clear()
        self.client.force_login(self.usuario)
        self.client.post(reverse("incidencias:detalle", args=[incidencia.pk]), {
            "estado": incidencia.estado, "prioridad": incidencia.prioridad,
            "asignado_a": self.especial.pk, "comentario": "Sigue pendiente",
        })
        incidencia.refresh_from_db()
        self.assertEqual(incidencia.asignado_a, self.especial)
        self.assertEqual(incidencia.seguimientos.count(), 2)


class TableroTests(Base):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.usuario)
        self.url = reverse("incidencias:tablero")
        self.primera = self.abrir("Lámpara fundida", prioridad=Prioridad.BAJA)
        self.segunda = self.abrir("Manivela floja", asignado_a=self.especial)
        self.tercera = self.seguir(
            self.abrir("Fuga de aceite", asignado_a=self.especial), estado=Estado.CERRADO
        )

    def folios(self, consulta=""):
        r = self.client.get(self.url + consulta)
        return {i.folio for i in r.context["pagina"].object_list}

    def test_conteos(self):
        contexto = self.client.get(self.url).context
        self.assertEqual(contexto["total"], 3)
        self.assertEqual(
            {e["valor"]: e["total"] for e in contexto["por_estado"]},
            {"SIN_EMPEZAR": 2, "EN_PROCESO": 0, "CERRADO": 1, "BLOQUEADO": 0},
        )
        self.assertEqual(
            {p["valor"]: p["total"] for p in contexto["por_prioridad"]},
            {"ALTA": 0, "MEDIA": 2, "BAJA": 1},
        )
        (responsable,) = contexto["por_responsable"]
        self.assertEqual(responsable["nombre"], "especial")
        self.assertEqual((responsable["asignadas"], responsable["cerradas"]), (2, 1))

    def test_filtros(self):
        self.assertEqual(len(self.folios()), 3)
        self.assertEqual(self.folios("?estado=CERRADO"), {self.tercera.folio})
        self.assertEqual(self.folios("?prioridad=BAJA"), {self.primera.folio})
        self.assertEqual(self.folios("?asignado=nadie"), {self.primera.folio})
        self.assertEqual(
            self.folios(f"?asignado={self.especial.pk}"),
            {self.segunda.folio, self.tercera.folio},
        )
        self.assertEqual(self.folios("?q=manivela"), {self.segunda.folio})
        self.assertEqual(self.folios(f"?q={self.primera.folio}"), {self.primera.folio})
        # Un filtro que no existe se ignora.
        self.assertEqual(len(self.folios("?estado=X&asignado=abc")), 3)

    def test_sin_incidencias(self):
        Incidencia.objects.all().delete()
        self.assertContains(self.client.get(self.url), "Todavía no hay incidencias")


class DevolucionTests(Base):

    def test_dano_y_perdida_abren_una_cada_uno(self):
        vale = self.vale_entregado((self.material, 4), (self.otro, 1))
        d1, d2 = vale.detalles.order_by("id")
        almacen.recibir(
            vale, self.usuario, {d1.pk: (1, 2, 1), d2.pk: (1, 0, 0)},
            observaciones="Se cayó de la mesa",
        )
        danado = Incidencia.objects.get(origen=Incidencia.Origen.DANADO)
        perdido = Incidencia.objects.get(origen=Incidencia.Origen.PERDIDO)
        self.assertEqual(Incidencia.objects.count(), 2)
        self.assertIn("Buril de prueba (2 unidades)", danado.descripcion)
        self.assertIn("Buril de prueba (1 unidad)", perdido.descripcion)
        self.assertIn("Se cayó de la mesa", danado.descripcion)
        for incidencia in (danado, perdido):
            self.assertEqual(incidencia.vale, vale)
            self.assertEqual(incidencia.alumno, self.alumno)
            self.assertEqual(incidencia.maquina, self.maquina)
            self.assertEqual(incidencia.material, self.material)
            self.assertEqual(incidencia.creado_por, self.usuario)
            self.assertEqual(incidencia.prioridad, Prioridad.MEDIA)
            self.assertEqual(incidencia.estado, Estado.SIN_EMPEZAR)
            self.assertIsNone(incidencia.asignado_a)

    def test_todo_bien_no_abre(self):
        vale = self.vale_entregado((self.material, 1))
        almacen.recibir(vale, self.usuario, {vale.detalles.get().pk: (1, 0, 0)})
        self.assertFalse(Incidencia.objects.exists())

    def test_por_partes_no_se_repite(self):
        vale = self.vale_entregado((self.material, 3))
        pk = vale.detalles.get().pk
        almacen.recibir(vale, self.usuario, {pk: (0, 1, 0)})
        self.assertEqual(Incidencia.objects.count(), 1)
        almacen.recibir(vale, self.usuario, {pk: (1, 0, 0)})
        self.assertEqual(Incidencia.objects.count(), 1)
        almacen.recibir(vale, self.usuario, {pk: (0, 0, 1)})
        self.assertEqual(Incidencia.objects.count(), 2)

    def test_devolucion_rechazada_no_deja_incidencia(self):
        vale = self.vale_entregado((self.material, 1), (self.otro, 1))
        d1, d2 = vale.detalles.order_by("id")
        with self.assertRaises(ErrorAlmacen):
            almacen.recibir(vale, self.usuario, {d1.pk: (0, 1, 0), d2.pk: (0, 5, 0)})
        self.assertFalse(Incidencia.objects.exists())

    def test_se_ve_en_la_pantalla_del_vale(self):
        vale = self.vale_entregado((self.material, 1))
        pk = vale.detalles.get().pk
        self.client.force_login(self.usuario)
        r = self.client.post(
            reverse("almacen:recibir", args=[vale.pk]),
            {f"buenas_{pk}": "0", f"danadas_{pk}": "1", f"perdidas_{pk}": "0"},
            follow=True,
        )
        incidencia = Incidencia.objects.get()
        self.assertContains(r, f"Se abrió incidencia por lo dañado o perdido: {incidencia.folio}")
        self.assertContains(r, reverse("incidencias:detalle", args=[incidencia.pk]))


@override_settings(TELEGRAM_BOT_TOKEN="123456:ABC-prueba", AVISOS_EN_SEGUNDO_PLANO=False)
class AvisoTests(Base):

    def setUp(self):
        super().setUp()
        Destinatario.objects.create(nombre="Sí", chat_id="1")
        Destinatario.objects.create(nombre="No", chat_id="2", recibe_incidencias=False)
        Destinatario.objects.create(nombre="Inactivo", chat_id="3", activo=False)
        parche = mock.patch.object(CanalTelegram, "enviar", autospec=True)
        self.enviar = parche.start()
        self.addCleanup(parche.stop)

    def test_avisa_solo_la_alta_y_a_quien_lo_recibe(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.abrir()
        self.enviar.assert_not_called()
        with self.captureOnCommitCallbacks(execute=True):
            incidencia = self.abrir("Corto en el torno", prioridad=Prioridad.ALTA, maquina=self.maquina)
        self.enviar.assert_called_once()
        _, chat, texto = self.enviar.call_args.args
        self.assertEqual(chat, "1")
        for parte in (incidencia.folio, "Corto en el torno", "Torno 3", "marcelino", "Sin asignar"):
            self.assertIn(parte, texto)
        self.assertEqual(Aviso.objects.get().tipo, Aviso.Tipo.INCIDENCIA)

    def test_avisa_al_subir_a_alta_una_sola_vez(self):
        incidencia = self.abrir()
        with self.captureOnCommitCallbacks(execute=True):
            incidencia = self.seguir(incidencia, prioridad=Prioridad.ALTA)
            self.seguir(incidencia, comentario="Revisando")
        self.enviar.assert_called_once()

    def test_si_telegram_falla_la_incidencia_queda(self):
        self.enviar.side_effect = ErrorEnvio("Sin internet")
        with self.captureOnCommitCallbacks(execute=True):
            incidencia = self.abrir(prioridad=Prioridad.ALTA)
        self.assertTrue(Incidencia.objects.filter(pk=incidencia.pk).exists())
        self.assertEqual(Aviso.objects.get().estado, Aviso.Estado.FALLIDO)

    def test_si_el_aviso_truena_la_pantalla_responde(self):
        self.client.force_login(self.usuario)
        with (
            mock.patch("incidencias.servicios.avisar_incidencia", side_effect=RuntimeError("x")),
            self.assertLogs("django.test", "ERROR"),
            self.captureOnCommitCallbacks(execute=True),
        ):
            r = self.client.post(
                reverse("incidencias:nueva"), {"descripcion": "Corto", "prioridad": "ALTA"}
            )
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Incidencia.objects.exists())


class FotosTests(Base):

    def setUp(self):
        super().setUp()
        self.carpeta = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.carpeta)
        ajuste = override_settings(MEDIA_ROOT=self.carpeta)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        self.client.force_login(self.usuario)

    def archivo(self, ancho=3000, alto=2000, formato="JPEG", modo="RGB", **opciones):
        salida = BytesIO()
        Image.new(modo, (ancho, alto), "red").save(salida, formato, **opciones)
        return SimpleUploadedFile(f"foto.{formato.lower()}", salida.getvalue())

    def reportar(self, *fotos, **datos):
        return self.client.post(reverse("incidencias:nueva"), {
            "descripcion": "Fuga de aceite", "prioridad": "MEDIA", "fotos": fotos, **datos,
        })

    def archivos(self):
        return [a for a in self.carpeta.rglob("*") if a.is_file()]

    def abrir_imagen(self, foto, nombre="foto"):
        respuesta = self.client.get(reverse(f"incidencias:{nombre}", args=[foto.pk]))
        self.assertEqual(respuesta["Content-Type"], "image/jpeg")
        return Image.open(BytesIO(b"".join(respuesta.streaming_content)))

    def test_se_reducen_al_crear_la_incidencia(self):
        self.reportar(self.archivo(), self.archivo(formato="PNG", modo="RGBA"))
        incidencia = Incidencia.objects.get()
        fotos = FotoIncidencia.objects.filter(seguimiento__incidencia=incidencia)
        self.assertEqual(len(fotos), 2)
        self.assertEqual(self.abrir_imagen(fotos[0]).size, (1600, 1067))
        self.assertEqual(max(self.abrir_imagen(fotos[1], "miniatura").size), 400)
        respuesta = self.client.get(reverse("incidencias:detalle", args=[incidencia.pk]))
        self.assertContains(respuesta, "miniatura/", count=2)

    def test_se_enderezan_y_pierden_los_datos_del_celular(self):
        exif = Image.Exif()
        exif[0x0112] = 6  # Girada, como la guarda un celular en vertical.
        exif[0x010F] = "Celular"
        self.reportar(self.archivo(800, 600, exif=exif))
        imagen = self.abrir_imagen(FotoIncidencia.objects.get())
        self.assertEqual(imagen.size, (600, 800))
        self.assertFalse(dict(imagen.getexif()))

    def test_seguimiento_solo_con_una_foto(self):
        incidencia = self.abrir()
        self.client.post(reverse("incidencias:detalle", args=[incidencia.pk]), {
            "estado": incidencia.estado, "prioridad": incidencia.prioridad,
            "asignado_a": "", "comentario": "", "fotos": [self.archivo()],
        })
        self.assertEqual(incidencia.seguimientos.count(), 2)
        self.assertEqual(incidencia.seguimientos.last().fotos.count(), 1)

    def test_rechaza_lo_que_no_es_foto(self):
        respuesta = self.reportar(SimpleUploadedFile("foto.jpg", b"<script>alert(1)</script>"))
        self.assertContains(respuesta, "no se pudo leer como foto")
        self.assertFalse(Incidencia.objects.exists())
        self.assertEqual(self.archivos(), [])

    def test_limite_por_envio(self):
        respuesta = self.reportar(*[self.archivo(50, 50) for _ in range(MAXIMO_POR_ENVIO + 1)])
        self.assertContains(respuesta, "Sube hasta 5 fotos")
        self.assertFalse(Incidencia.objects.exists())

    def test_avisa_que_hay_que_elegirlas_otra_vez(self):
        respuesta = self.reportar(self.archivo(50, 50), folio_vale="NO-EXISTE")
        self.assertContains(respuesta, "Vuelve a elegir las fotos")

    def test_solo_las_ve_quien_entra_a_incidencias(self):
        self.reportar(self.archivo(50, 50))
        foto = FotoIncidencia.objects.get()
        for nombre in ("foto", "miniatura"):
            url = reverse(f"incidencias:{nombre}", args=[foto.pk])
            self.client.force_login(crear_usuario(f"profe-{nombre}", PROFESOR))
            self.assertEqual(self.client.get(url).status_code, 403)
            self.client.logout()
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_si_falta_el_archivo_no_truena(self):
        self.reportar(self.archivo(50, 50))
        for archivo in self.archivos():
            archivo.unlink()
        url = reverse("incidencias:foto", args=[FotoIncidencia.objects.get().pk])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_si_falla_al_guardar_no_deja_archivos_sueltos(self):
        with mock.patch.object(FotoIncidencia, "save", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.reportar(self.archivo(50, 50))
        self.assertFalse(Incidencia.objects.exists())
        self.assertEqual(self.archivos(), [])
