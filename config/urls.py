from django.contrib import admin
from django.urls import include, path


urlpatterns = [
    path(
        "admin/",
        admin.site.urls,
    ),

    path(
        "alumnos/",
        include("alumnos.urls"),
    ),

    path(
        "materiales/",
        include("materiales.urls"),
    ),

    path(
        "personal/",
        include("personal.urls"),
    ),

    path(
        "almacen/",
        include("almacen.urls"),
    ),

    path(
        "incidencias/",
        include("incidencias.urls"),
    ),

    path(
        "horarios/",
        include("horarios.urls"),
    ),

    path(
        "maquinas/",
        include("maquinas.urls"),
    ),

    path(
        "cortes/",
        include("cortes.urls"),
    ),

    path(
        "adeudos/",
        include("adeudos.urls"),
    ),

    path(
        "",
        include("portal.urls"),
    ),

    path(
    "vales/",
    include("vales.urls"),
),

]