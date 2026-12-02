from django.urls import path

from . import views


app_name = "alumnos"


urlpatterns = [
    path(
        "",
        views.identificar,
        name="identificar",
    ),

    path(
        "registro/",
        views.registrar,
        name="registrar",
    ),

    path(
        "bienvenida/",
        views.bienvenida,
        name="bienvenida",
    ),

    path(
        "salir/",
        views.salir,
        name="salir",
    ),
]