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

]