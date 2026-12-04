from django.apps import AppConfig
from django.db.models.signals import m2m_changed, post_migrate


class PersonalConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "personal"
    verbose_name = "Personal del taller"

    def ready(self):
        from django.contrib.auth import get_user_model

        from .roles import configurar_roles
        from .signals import marcar_como_personal

        # Sin "sender": se ejecuta al terminar de migrar cada app, para que
        # los permisos de las apps que van después de "personal" (máquinas,
        # almacén, avisos) también queden asignados desde el primer migrate.
        post_migrate.connect(configurar_roles, dispatch_uid="personal_configurar_roles")
        m2m_changed.connect(
            marcar_como_personal,
            sender=get_user_model().groups.through,
        )
