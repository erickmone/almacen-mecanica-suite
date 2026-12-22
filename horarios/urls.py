from django.urls import path

from . import views


app_name = "horarios"


urlpatterns = [
    path("", views.semana, name="semana"),
    path("nueva/", views.nueva, name="nueva"),
    path("<int:pk>/", views.editar, name="editar"),
    path("<int:pk>/quitar/", views.quitar, name="quitar"),
    path("uso/", views.uso, name="uso"),
    path("periodos/", views.periodos, name="periodos"),
    path("periodos/<int:pk>/cerrar/", views.cerrar_periodo, name="cerrar_periodo"),
    path("periodos/<int:pk>/reabrir/", views.reabrir_periodo, name="reabrir_periodo"),
]
