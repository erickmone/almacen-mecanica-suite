from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from personal.roles import ACCESO_ESPECIAL, ALMACENISTA, ENCARGADO, PROFESOR


class RolesTests(TestCase):

    def test_grupos_creados_con_permisos(self):
        for rol in (ENCARGADO, ALMACENISTA, ACCESO_ESPECIAL, PROFESOR):
            self.assertTrue(Group.objects.filter(name=rol).exists(), rol)
        almacenista = Group.objects.get(name=ALMACENISTA)
        codigos = set(almacenista.permissions.values_list("codename", flat=True))
        self.assertIn("change_vale", codigos)
        self.assertNotIn("delete_vale", codigos)
        self.assertNotIn("add_materia", codigos)
        encargado = Group.objects.get(name=ENCARGADO)
        self.assertTrue(encargado.permissions.filter(codename="add_periodo").exists())

    def test_asignar_rol_da_acceso_al_panel(self):
        u = User.objects.create_user("marcelino", password="x")
        self.assertFalse(u.is_staff)
        u.groups.add(Group.objects.get(name=ALMACENISTA))
        u.refresh_from_db()
        self.assertTrue(u.is_staff)


class PanelTests(TestCase):

    def entrar_como(self, rol=None, **extra):
        u = User.objects.create_user("usuario", password="clave-segura-123", **extra)
        if rol:
            u.groups.add(Group.objects.get(name=rol))
        self.client.force_login(u)
        return u

    def test_pide_iniciar_sesion(self):
        r = self.client.get(reverse("personal:inicio"))
        self.assertRedirects(r, reverse("personal:entrar") + "?next=" + reverse("personal:inicio"))

    def test_pantalla_de_entrada(self):
        r = self.client.get(reverse("personal:entrar"))
        self.assertContains(r, "Acceso del personal")

    def test_sin_rol_no_entra(self):
        self.entrar_como()
        self.assertEqual(self.client.get(reverse("personal:inicio")).status_code, 403)

    def test_almacenista_ve_vales_pero_no_usuarios(self):
        self.entrar_como(ALMACENISTA)
        r = self.client.get(reverse("personal:inicio"))
        self.assertContains(r, "Vales")
        self.assertNotContains(r, "Usuarios del personal")

    def test_encargado_ve_catalogos(self):
        self.entrar_como(ENCARGADO)
        r = self.client.get(reverse("personal:inicio"))
        self.assertContains(r, "Periodos y materias")
        self.assertContains(r, "Usuarios del personal")
        self.assertEqual(self.client.get(reverse("admin:catalogos_periodo_add")).status_code, 200)

    def test_superusuario_entra(self):
        self.entrar_como(is_superuser=True, is_staff=True)
        self.assertContains(self.client.get(reverse("personal:inicio")), "Administrador")
