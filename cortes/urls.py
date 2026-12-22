from django.urls import path

from . import views


app_name = "cortes"


urlpatterns = [
    path("", views.tablero, name="tablero"),
    path("excel/", views.excel, name="excel"),
    path("imprimir/", views.imprimir, name="imprimir"),
    path("<slug:clave>/", views.reporte, name="reporte"),
    path("<slug:clave>/excel/", views.excel, name="reporte_excel"),
    path("<slug:clave>/imprimir/", views.imprimir, name="reporte_imprimir"),
]
