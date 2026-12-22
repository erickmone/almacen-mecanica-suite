from django.urls import path

from . import views


app_name = "incidencias"


urlpatterns = [
    path("", views.tablero, name="tablero"),
    path("excel/", views.excel, name="excel"),
    path("nueva/", views.nueva, name="nueva"),
    path("<int:pk>/", views.detalle, name="detalle"),
]
