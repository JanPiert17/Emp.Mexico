"""Comandos de administración: flask crear-admin, flask datos-demo."""

from datetime import date, datetime, timedelta, timezone

import click

from app.auth.permissions import Role
from app.extensions import db
from app.models import (
    Area,
    Equipment,
    EquipmentCategory,
    EquipmentCondition,
    Priority,
    Ticket,
    TicketEvent,
    TicketStatus,
    TicketType,
    User,
)
from app.tickets.services import create_ticket
from app.users import services

# Datos ficticios basados en el brief (no son el inventario real de la empresa)
DEMO_AREAS = [
    ("Integración", "Armado y pruebas de tableros y automatización."),
    ("Diseño", "Diseño mecánico y prototipos."),
    ("Sistemas", "Infraestructura de cómputo y red."),
    ("Desarrollo", "Desarrollo de software a la medida."),
    ("Taller", "Herramientas y maquinaria de uso común."),
]
DEMO_CATEGORIES = [
    ("PLC y automatización", "PLC de pruebas, fuentes, sensores y actuadores."),
    ("Herramientas y maquinaria", "Máquinas de corte, taladros, compresora, soldadora."),
    ("Cómputo", "Computadoras, monitores e impresión 3D."),
    ("Red", "Módems, puntos de acceso y servidor."),
    ("Respaldo de energía", "No-break / UPS."),
    ("Electrónica", "Tarjetas de desarrollo y componentes."),
]
# código, nombre, categoría, área, marca, modelo, ubicación, (cada, unidad) preventivo, activo
DEMO_EQUIPMENT = [
    ("PLC-01", "PLC de pruebas", "PLC y automatización", "Integración", "Siemens", "S7-1200", "Banco de pruebas 1", (6, "meses"), True),
    ("PLC-02", "PLC de pruebas", "PLC y automatización", "Integración", "Allen-Bradley", "Micro820", "Banco de pruebas 2", None, True),
    ("FTE-PLC-01", "Fuente para PLC 24 V", "PLC y automatización", "Integración", "Phoenix Contact", "QUINT 5A", "Banco de pruebas 1", None, True),
    ("CORTE-01", "Máquina de corte", "Herramientas y maquinaria", "Taller", "DeWalt", "D28715", "Taller, zona de corte", (3, "meses"), True),
    ("TAL-01", "Taladro de banco", "Herramientas y maquinaria", "Taller", "Truper", "TB-16", "Taller, mesa 2", None, True),
    ("TAL-02", "Taladro inalámbrico", "Herramientas y maquinaria", "Taller", "Makita", "DF333D", "Taller, gabinete", None, True),
    ("COMP-01", "Compresora", "Herramientas y maquinaria", "Taller", "Truper", "COMP-50L", "Taller, exterior", (1, "meses"), True),
    ("SOLD-01", "Soldadora eléctrica portátil", "Herramientas y maquinaria", "Taller", "Lincoln", "AC-225", "Taller, gabinete", None, True),
    ("IMP3D-01", "Impresora 3D", "Cómputo", "Diseño", "Creality", "Ender 3 V2", "Diseño, mesa de prototipos", (2, "semanas"), True),
    ("PC-DIS-01", "Computadora de diseño", "Cómputo", "Diseño", "Dell", "Precision 3660", "Diseño, puesto 1", None, True),
    ("PC-DEV-03", "Computadora de desarrollo", "Cómputo", "Desarrollo", "HP", "ProDesk 400", "Desarrollo, puesto 3", None, True),
    ("MON-DEV-03", "Monitor 24 pulgadas", "Cómputo", "Desarrollo", "LG", "24MK430", "Desarrollo, puesto 3", None, True),
    ("SRV-01", "Servidor", "Red", "Sistemas", "Dell", "PowerEdge T150", "Site de sistemas", (1, "meses"), True),
    ("AP-01", "Punto de acceso", "Red", "Sistemas", "TP-Link", "EAP225", "Techo, oficina", None, True),
    ("UPS-01", "No-break del servidor", "Respaldo de energía", "Sistemas", "APC", "BX1500M", "Site de sistemas", (6, "meses"), True),
    ("ARD-01", "Tarjeta de desarrollo", "Electrónica", "Desarrollo", "Arduino", "Mega 2560", "Desarrollo, cajón 2", None, True),
    ("MODEM-OLD", "Módem anterior", "Red", "Sistemas", "Huawei", "HG8245", "Bodega", None, False),
]


def register_cli(app):
    @app.cli.command("crear-admin")
    @click.option("--usuario", prompt="Usuario del administrador")
    @click.option("--nombre", prompt="Nombre completo")
    @click.password_option("--contrasena", prompt="Contraseña", confirmation_prompt="Confirmar contraseña")
    def create_admin(usuario, nombre, contrasena):
        """Crea el primer administrador del sistema."""
        if len(contrasena) < 8 or not any(c.isalpha() for c in contrasena) or not any(c.isdigit() for c in contrasena):
            raise click.ClickException("La contraseña debe tener al menos 8 caracteres, con letras y números.")
        try:
            user = services.create_user(
                username=usuario,
                full_name=nombre,
                email=None,
                area=None,
                role=Role.ADMIN,
                password=contrasena,
            )
        except services.UserRuleError as error:
            raise click.ClickException(error.message) from error
        click.echo(f"Administrador «{user.username}» creado.")

    @app.cli.command("datos-demo")
    def demo_data():
        """Crea usuarios ficticios para la demostración (no usar en producción)."""
        demo_users = [
            ("admin.demo", "Ana Administradora", Role.ADMIN, "Sistemas", True),
            ("resp.demo", "Rubén Responsable", Role.RESPONSIBLE, "Mantenimiento", True),
            ("soli.demo", "Sofía Solicitante", Role.REQUESTER, "Diseño", True),
            ("inactivo.demo", "Iván Inactivo", Role.REQUESTER, "Integración", False),
        ]
        password = "Demo2026!"
        created = 0
        for username, full_name, role, area, active in demo_users:
            exists = db.session.execute(db.select(User.id).where(User.username == username)).first()
            if exists:
                continue
            user = services.create_user(
                username=username, full_name=full_name, email=None, area=area, role=role, password=password
            )
            if not active:
                user.is_active = False
                db.session.commit()
            created += 1
        click.echo(f"Usuarios de demostración creados: {created}. Contraseña de todos: {password}")
        _demo_catalogs()

    def _get_or_create(model, name, description):
        item = db.session.execute(db.select(model).where(model.name == name)).scalar_one_or_none()
        if item is None:
            item = model(name=name, description=description, is_active=True)
            db.session.add(item)
            db.session.flush()
        return item

    def _demo_catalogs():
        areas = {name: _get_or_create(Area, name, text) for name, text in DEMO_AREAS}
        categories = {name: _get_or_create(EquipmentCategory, name, text) for name, text in DEMO_CATEGORIES}
        created = 0
        for code, name, category, area, brand, model, location, preventive, active in DEMO_EQUIPMENT:
            if db.session.execute(db.select(Equipment.id).where(Equipment.code == code)).first():
                continue
            db.session.add(
                Equipment(
                    code=code,
                    name=name,
                    category=categories[category],
                    area=areas[area],
                    brand=brand,
                    model=model,
                    location=location,
                    preventive_every=preventive[0] if preventive else None,
                    preventive_unit=preventive[1] if preventive else None,
                    preventive_since=date(2026, 1, 15) if preventive else None,
                    is_active=active,
                )
            )
            created += 1
        db.session.commit()
        click.echo(f"Áreas: {len(areas)} · Categorías: {len(categories)} · Equipos nuevos: {created}")
        _demo_tickets()

    def _demo_tickets():
        if db.session.execute(db.select(Ticket.id)).first():
            click.echo("Ya hay tickets; no se crean tickets de demostración.")
            return
        users = {u.username: u for u in db.session.execute(db.select(User)).scalars()}
        equipment = {e.code: e for e in db.session.execute(db.select(Equipment)).scalars()}
        if not {"admin.demo", "resp.demo", "soli.demo"} <= users.keys():
            return
        now = datetime.now(timezone.utc)
        samples = [
            # (solicitante, equipo, tipo, prioridad, estado del equipo, resumen, descripción, detectó, hace_dias, asignar_a)
            ("admin.demo", "UPS-01", TicketType.CORRECTIVE, Priority.HIGH, EquipmentCondition.LIMITED,
             "El no-break ya no da tiempo para guardar",
             "Con el último corte de luz el servidor se apagó a los pocos segundos. Antes aguantaba varios minutos. Parece que las baterías ya no retienen carga.",
             "Ana Administradora", 9, "resp.demo"),
            ("soli.demo", "IMP3D-01", TicketType.CORRECTIVE, Priority.MEDIUM, EquipmentCondition.DOWN,
             "La impresora no arrastra el filamento",
             "El cabezal dejó de arrastrar el filamento a mitad de una impresión. Se escucha que el motor gira pero el filamento no avanza.",
             "Sofía Solicitante", 3, None),
            ("soli.demo", "PC-DIS-01", TicketType.CORRECTIVE, Priority.HIGH, EquipmentCondition.DOWN,
             "La computadora enciende pero no da video",
             "Enciende, se escuchan los ventiladores, pero el monitor dice «sin señal». Ya probé con otro cable y otro monitor.",
             "Sofía Solicitante", 1, "resp.demo"),
            ("admin.demo", "COMP-01", TicketType.PREVENTIVE, Priority.LOW, EquipmentCondition.RUNNING,
             "Purga y revisión mensual de la compresora",
             "Mantenimiento preventivo mensual: purgar el tanque, revisar fugas y nivel de aceite.",
             "Ana Administradora", 0, None),
        ]
        for username, code, kind, prio, condition, title, text, detected_by, days, assignee in samples:
            ticket = create_ticket(
                actor=users[username],
                data={
                    "equipment_id": equipment[code].id,
                    "request_type": kind,
                    "title": title,
                    "description": text,
                    "equipment_condition": condition,
                    "priority": prio,
                    "detected_by": detected_by,
                    "detected_at": None,
                },
                files=[],
            )
            # Fechas en el pasado para que la demostración se vea realista
            ticket.created_at = now - timedelta(days=days, hours=2)
            ticket.detected_at = ticket.created_at - timedelta(hours=1)
            for event in ticket.events:
                event.created_at = ticket.created_at
            if assignee:
                # La asignación formal llega en el Sprint 3; aquí solo se simula
                # para demostrar que el responsable ve los tickets que tiene asignados.
                ticket.assignee = users[assignee]
                ticket.status = TicketStatus.ASSIGNED
                db.session.add(
                    TicketEvent(
                        ticket=ticket,
                        actor_id=users["admin.demo"].id,
                        kind="asignado",
                        message=f"Asignado a {users[assignee].full_name} (dato de demostración).",
                        created_at=ticket.created_at + timedelta(hours=1),
                    )
                )
            db.session.commit()
        click.echo(f"Tickets de demostración creados: {len(samples)}")
