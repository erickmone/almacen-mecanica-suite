from django.urls import path

from . import views


app_name = "maquinas"


urlpatterns = [
    path("", views.lista, name="lista"),
    path("mantenimiento/", views.mantenimiento, name="mantenimiento"),
    path("<int:pk>/", views.ficha, name="ficha"),
    path("<int:pk>/estado/", views.estado, name="estado"),
    path("<int:pk>/horas/", views.anotar_horas, name="anotar_horas"),
    path("<int:pk>/checklist/", views.nuevo_checklist, name="nuevo_checklist"),
    path("<int:pk>/reloj/", views.nuevo_reloj, name="nuevo_reloj"),
    path("checklist/<int:pk>/", views.checklist, name="checklist"),
    path("checklist/<int:pk>/imprimir/", views.checklist_imprimir, name="checklist_imprimir"),
    path("checklist/<int:pk>/excel/", views.checklist_excel, name="checklist_excel"),
    path("uso/<int:pk>/", views.corregir_uso, name="corregir_uso"),
    path("vale/<int:pk>/horas/", views.horas_vale, name="horas_vale"),
    path("reloj/<int:pk>/", views.editar_reloj, name="editar_reloj"),
    path("reloj/<int:pk>/mantenimiento/", views.registrar_mantenimiento, name="registrar_mantenimiento"),
]
