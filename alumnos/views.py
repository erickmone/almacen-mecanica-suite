from django.shortcuts import (
    get_object_or_404,
    redirect,
    render,
)

from .forms import RegistroAlumnoForm
from .models import Alumno


def identificar(request):

    error = None

    if request.method == "POST":

        matricula = request.POST.get(
            "matricula",
            "",
        ).strip()

        password = request.POST.get(
            "password",
            "",
        )

        if not matricula or not password:

            error = (
                "Ingresa tu matrícula "
                "y contraseña."
            )

        else:

            try:

                alumno = Alumno.objects.get(
                    matricula=matricula
                )

                if not alumno.activo:

                    error = (
                        "Esta cuenta se encuentra "
                        "deshabilitada."
                    )

                elif not alumno.check_password(
                    password
                ):

                    error = (
                        "Matrícula o contraseña "
                        "incorrectas."
                    )

                else:

                    request.session[
                        "alumno_id"
                    ] = alumno.id

                    return redirect(
                        "alumnos:bienvenida"
                    )

            except Alumno.DoesNotExist:

                request.session[
                    "matricula_nueva"
                ] = matricula

                return redirect(
                    "alumnos:registrar"
                )

    return render(
        request,
        "alumnos/identificar.html",
        {
            "error": error,
        },
    )


def registrar(request):

    matricula_inicial = (
        request.session.get(
            "matricula_nueva",
            "",
        )
    )

    if request.method == "POST":

        form = RegistroAlumnoForm(
            request.POST
        )

        if form.is_valid():

            alumno = form.save()

            request.session[
                "alumno_id"
            ] = alumno.id

            request.session.pop(
                "matricula_nueva",
                None,
            )

            return redirect(
                "alumnos:bienvenida"
            )

    else:

        form = RegistroAlumnoForm(
            initial={
                "matricula":
                    matricula_inicial,
            }
        )

    return render(
        request,
        "alumnos/registrar.html",
        {
            "form": form,
        },
    )


def bienvenida(request):

    alumno_id = request.session.get(
        "alumno_id"
    )

    if not alumno_id:

        return redirect(
            "alumnos:identificar"
        )

    alumno = get_object_or_404(
        Alumno,
        id=alumno_id,
    )

    return render(
        request,
        "alumnos/bienvenida.html",
        {
            "alumno": alumno,
        },
    )


def salir(request):

    request.session.flush()

    return redirect(
        "portal:inicio"
    )