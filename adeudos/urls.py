from django.urls import path

from . import views


app_name = "adeudos"


urlpatterns = [
    path("", views.lista, name="lista"),
    path("nuevo/", views.nuevo, name="nuevo"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/saldar/", views.saldar, name="saldar"),
    path("<int:pk>/cancelar/", views.cancelar, name="cancelar"),
]
