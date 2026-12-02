from django.urls import path

from . import views


app_name = "materiales"


urlpatterns = [

    path(
        "",
        views.secciones,
        name="secciones",
    ),

    path(
        "mi-solicitud/",
        views.solicitud,
        name="solicitud",
    ),

    path(
        "<slug:slug>/",
        views.detalle_seccion,
        name="detalle_seccion",
    ),

]