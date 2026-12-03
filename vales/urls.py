from django.urls import path

from . import views


app_name = "vales"


urlpatterns = [

    path(
        "generar/",
        views.generar,
        name="generar",
    ),

    path(
        "<int:pk>/",
        views.confirmacion,
        name="confirmacion",
    ),

    path(
        "<int:pk>/cancelar/",
        views.cancelar,
        name="cancelar",
    ),

    path(
        "mis-vales/",
        views.mis_vales,
        name="mis_vales",
    ),

]