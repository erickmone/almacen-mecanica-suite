import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from . import red


class HostsPermitidosTests(SimpleTestCase):

    def permitidos(self, texto=None, propias=(), entorno=""):
        with tempfile.TemporaryDirectory() as carpeta:
            archivo = Path(carpeta) / "hosts_permitidos.txt"
            if texto is not None:
                archivo.write_text(texto, encoding="utf-8-sig")
            with (
                mock.patch.object(red, "direcciones_propias", return_value=set(propias)),
                mock.patch.dict("os.environ", {"DJANGO_ALLOWED_HOSTS": entorno}),
            ):
                return red.hosts_permitidos(archivo, "localhost")

    def test_reconoce_la_direccion_de_la_computadora(self):
        self.assertEqual(self.permitidos(propias=["192.168.1.98"]), ["192.168.1.98", "localhost"])

    def test_lee_el_archivo_aunque_se_pegue_la_direccion_completa(self):
        texto = "# mi casa\nhttp://192.168.1.50:8000/\n\ntaller.local  # escuela\n"
        self.assertEqual(self.permitidos(texto), ["192.168.1.50", "localhost", "taller.local"])

    def test_lee_la_variable_de_entorno(self):
        self.assertEqual(self.permitidos(entorno="10.0.0.5, 10.0.0.6"), ["10.0.0.5", "10.0.0.6", "localhost"])

    def test_un_renglon_mal_escrito_no_impide_arrancar(self):
        self.assertEqual(self.permitidos("http://[mal\n"), ["localhost"])

    def test_sin_red_no_falla(self):
        with (
            mock.patch("socket.gethostbyname_ex", side_effect=OSError),
            mock.patch("socket.socket", side_effect=OSError),
        ):
            self.assertEqual(red.direcciones_propias(), set())
