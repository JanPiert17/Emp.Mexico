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
    MANAGE_CATALOGS = "catalogos.gestionar"  # áreas, categorías y equipos
    VIEW_EQUIPMENT = "equipos.consultar"
    CREATE_TICKETS = "tickets.crear"
    VIEW_ALL_TICKETS = "tickets.ver_todos"
    ASSIGN_TICKETS = "tickets.asignar"  # clasificar, asignar y reasignar (HU-07)
    VIEW_PANEL = "panel.consultar"  # panel de seguimiento y exportación CSV (HU-12)


# Lo que cada rol puede hacer. La consulta de tickets además depende de la
# participación en cada ticket (ver app/tickets/access.py).
ROLE_PERMISSIONS = {
    Role.ADMIN: {
        Permission.MANAGE_USERS,
        Permission.MANAGE_CATALOGS,
        Permission.VIEW_EQUIPMENT,
        Permission.CREATE_TICKETS,
        Permission.VIEW_ALL_TICKETS,
        Permission.ASSIGN_TICKETS,
        Permission.VIEW_PANEL,
    },
    # El responsable ve el panel solo con los tickets que puede consultar
    Role.RESPONSIBLE: {Permission.VIEW_EQUIPMENT, Permission.CREATE_TICKETS, Permission.VIEW_PANEL},
    Role.REQUESTER: {Permission.VIEW_EQUIPMENT, Permission.CREATE_TICKETS},
}
