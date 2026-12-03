from django.urls import path

from . import views


app_name = "almacen"


urlpatterns = [
    path("", views.cola, name="cola"),
    path("vale/<int:pk>/", views.detalle_vale, name="vale"),
    path("vale/<int:pk>/preparar/", views.preparar, name="preparar"),
    path("vale/<int:pk>/entregar/", views.entregar, name="entregar"),
    path("vale/<int:pk>/recibir/", views.recibir, name="recibir"),
    path("vale/<int:pk>/cancelar/", views.cancelar, name="cancelar"),
    path("inventario/", views.inventario, name="inventario"),
    path("inventario/<int:pk>/", views.material, name="material"),
    path("movimientos/", views.movimientos, name="movimientos"),
]
