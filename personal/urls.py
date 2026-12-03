from django.contrib.auth import views as auth_views
from django.urls import path

from . import views


app_name = "personal"


urlpatterns = [
    path(
        "entrar/",
        auth_views.LoginView.as_view(
            template_name="personal/entrar.html",
            redirect_authenticated_user=True,
        ),
        name="entrar",
    ),
    path(
        "salir/",
        auth_views.LogoutView.as_view(),
        name="salir",
    ),
    path(
        "",
        views.inicio,
        name="inicio",
    ),
]
