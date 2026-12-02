
from django.contrib.auth.hashers import check_password, make_password
from django.db import models


class Alumno(models.Model):

    ESPECIALIDADES = [
        ("MECANICA", "Mecánica"),
        ("ELECTRONICA", "Electrónica"),
        ("INFORMATICA_ADMINISTRATIVA", "Informática Administrativa"),
        ("COMPUTACION", "Computación"),
        ("LABORATORISTA_QUIMICO", "Laboratorista Químico"),
    ]

    matricula = models.CharField(
        max_length=20,
        unique=True,
        verbose_name="Matrícula",
    )

    nombre = models.CharField(
        max_length=100,
        verbose_name="Nombre",
    )

    apellido_paterno = models.CharField(
        max_length=100,
        verbose_name="Apellido paterno",
    )

    apellido_materno = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Apellido materno",
    )

    especialidad = models.CharField(
        max_length=40,
        choices=ESPECIALIDADES,
        verbose_name="Especialidad",
    )

    grupo = models.CharField(
        max_length=30,
        verbose_name="Grupo",
    )

    correo = models.EmailField(
        verbose_name="Correo Electrónico Esemtia",
    )

    password_hash = models.CharField(
        max_length=128,
        editable=False,
    )

    activo = models.BooleanField(
        default=True,
    )

    fecha_registro = models.DateTimeField(
        auto_now_add=True,
    )

    def set_password(self, raw_password):
        self.password_hash = make_password(raw_password)

    def check_password(self, raw_password):
        return check_password(
            raw_password,
            self.password_hash,
        )

    def __str__(self):
        return (
            f"{self.matricula} - "
            f"{self.nombre} "
            f"{self.apellido_paterno}"
        )

    class Meta:
        verbose_name = "Alumno"
        verbose_name_plural = "Alumnos"
        ordering = [
            "apellido_paterno",
            "nombre",
        ]