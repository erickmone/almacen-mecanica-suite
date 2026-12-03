from .roles import ROLES


def marcar_como_personal(sender, instance, action, **kwargs):
    """Al asignar un rol a un usuario, le da acceso al panel (is_staff).

    Así el encargado solo tiene que elegir el grupo; no tiene que acordarse
    de marcar también la casilla "Es staff".
    """
    if action != "post_add":
        return
    usuario = instance
    if not hasattr(usuario, "is_staff"):
        return
    if not usuario.is_staff and usuario.groups.filter(name__in=ROLES).exists():
        usuario.is_staff = True
        usuario.save(update_fields=["is_staff"])
