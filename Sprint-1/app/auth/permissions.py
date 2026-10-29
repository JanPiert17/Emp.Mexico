"""Roles del sistema y permisos de cada uno.

Las reglas viven en un solo lugar: para dar o quitar un permiso a un rol
basta con modificar ROLE_PERMISSIONS.
"""


class Role:
    ADMIN = "administrador"
    RESPONSIBLE = "responsable"
    REQUESTER = "solicitante"

    ALL = (ADMIN, RESPONSIBLE, REQUESTER)

    LABELS = {
        ADMIN: "Administrador",
        RESPONSIBLE: "Responsable de mantenimiento",
        REQUESTER: "Solicitante",
    }


# Opciones para los formularios: [(valor, etiqueta), ...]
Role.CHOICES = [(value, Role.LABELS[value]) for value in Role.ALL]


class Permission:
    MANAGE_USERS = "usuarios.gestionar"
    # Los permisos de equipos y tickets se agregarán en los siguientes sprints.


ROLE_PERMISSIONS = {
    Role.ADMIN: {Permission.MANAGE_USERS},
    Role.RESPONSIBLE: set(),
    Role.REQUESTER: set(),
}
