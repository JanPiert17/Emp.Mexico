"""Comandos de administración: flask crear-admin, flask datos-demo."""

import re
from datetime import date, datetime, timedelta, timezone

import click

from app.auth.permissions import Role
from app.extensions import db
from app.models import (
    Area,
    CommentKind,
    Equipment,
    EquipmentCategory,
    EquipmentCondition,
    Priority,
    Ticket,
    TicketEvent,
    TicketStatus,
    TicketType,
    User,
    WaitReason,
)
from app.tickets import workflow
from app.tickets.services import create_ticket
from app.users import services

# Dominio de los correos de demostración (.example está reservado: no es real)
DEMO_DOMAIN = "bajio.example"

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
    @click.option("--correo", prompt="Correo del administrador")
    @click.option("--nombre", prompt="Nombre completo")
    @click.option("--usuario", default=None, help="Identificador corto (por defecto, lo que va antes de la @).")
    @click.password_option("--contrasena", prompt="Contraseña", confirmation_prompt="Confirmar contraseña")
    def create_admin(correo, nombre, usuario, contrasena):
        """Crea el primer administrador del sistema."""
        username = usuario or re.sub(r"[^a-z0-9._-]", "", (correo or "").split("@")[0].lower()) or "admin"
        try:
            user = services.create_user(
                username=username,
                full_name=nombre,
                email=correo,
                area=None,
                role=Role.ADMIN,
                password=contrasena,
            )
        except services.UserRuleError as error:
            raise click.ClickException(error.message) from error
        click.echo(f"Administrador creado. Inicia sesión con {user.email}.")

    @app.cli.command("datos-demo")
    def demo_data():
        """Crea usuarios ficticios para la demostración (no usar en producción)."""
        # Los correos usan el dominio reservado .example: son ficticios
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
                username=username, full_name=full_name, email=f"{username}@{DEMO_DOMAIN}",
                area=area, role=role, password=password,
            )
            if not active:
                user.is_active = False
                db.session.commit()
            created += 1
        click.echo(f"Usuarios de demostración creados: {created}. Correos: admin.demo@{DEMO_DOMAIN}, "
                   f"resp.demo@{DEMO_DOMAIN}, soli.demo@{DEMO_DOMAIN}. Contraseña de todos: {password}")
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
        """Casos del brief con su seguimiento completo (Sprint 3). Cada caso
        se crea solo si todavía no existe un ticket con ese resumen."""
        users = {u.username: u for u in db.session.execute(db.select(User)).scalars()}
        equipment = {e.code: e for e in db.session.execute(db.select(Equipment)).scalars()}
        if not {"admin.demo", "resp.demo", "soli.demo"} <= users.keys():
            return
        admin, resp, soli = users["admin.demo"], users["resp.demo"], users["soli.demo"]
        now = datetime.now(timezone.utc)
        created = 0

        def exists(title):
            return db.session.execute(db.select(Ticket.id).where(Ticket.title == title)).first() is not None

        def new(actor, code, kind, prio, condition, title, text, start):
            return create_ticket(
                actor=actor,
                data={"equipment_id": equipment[code].id, "request_type": kind, "title": title,
                      "description": text, "equipment_condition": condition, "priority": prio,
                      "detected_by": actor.full_name, "detected_at": None},
                files=[], when=start,
            )

        def at(start, days=0, hours=0):
            return start + timedelta(days=days, hours=hours)

        # 5.1 No-break: diagnóstico, espera larga por presupuesto, compra, reemplazo y prueba
        title = "Las baterías del no-break ya no retienen carga"
        if not exists(title):
            t0 = now - timedelta(days=46)
            t = new(admin, "UPS-01", TicketType.CORRECTIVE, Priority.HIGH, EquipmentCondition.LIMITED, title,
                    "Con el corte de luz de ayer el servidor se apagó a los pocos segundos. Antes aguantaba varios minutos.", t0)
            workflow.assign(admin, t, assignee_id=resp.id, reason="Revisar baterías y autonomía.", when=at(t0, hours=1))
            workflow.change_status(resp, t, to_status=TicketStatus.IN_PROGRESS, when=at(t0, days=1))
            workflow.add_comment(resp, t, kind=CommentKind.DIAGNOSIS, files=[], when=at(t0, days=1, hours=2),
                                 body="Prueba de autonomía: 40 segundos con carga del servidor. Las dos baterías están hinchadas y no retienen carga.")
            workflow.change_status(resp, t, to_status=TicketStatus.ON_HOLD, wait_reason=WaitReason.BUDGET,
                                   reason="Se pidió cotización de dos baterías de 12 V 9 Ah. Falta autorización de compra.",
                                   when=at(t0, days=1, hours=3))
            workflow.add_comment(admin, t, kind=CommentKind.AGREEMENT, files=[], when=at(t0, days=30),
                                 body="Se autorizó la compra con el presupuesto del siguiente mes.")
            # Una espera no pasa directo a otra espera: se reanuda y se vuelve a pausar con el nuevo motivo
            workflow.change_status(resp, t, to_status=TicketStatus.IN_PROGRESS, when=at(t0, days=30, hours=1))
            workflow.change_status(resp, t, to_status=TicketStatus.ON_HOLD, wait_reason=WaitReason.PARTS,
                                   reason="Compra autorizada; esperando la entrega del proveedor.", when=at(t0, days=30, hours=2))
            workflow.change_status(resp, t, to_status=TicketStatus.IN_PROGRESS, when=at(t0, days=38))
            workflow.add_cost(resp, t, concept="2 baterías 12 V 9 Ah", amount="1850.00",
                              provider="Electrónica del Bajío", when=at(t0, days=38))
            workflow.add_comment(resp, t, kind=CommentKind.ACTIVITY, files=[], when=at(t0, days=38, hours=1),
                                 body="Se sustituyeron las dos baterías y se dejó cargando 8 horas.")
            workflow.add_comment(resp, t, kind=CommentKind.TEST, files=[], when=at(t0, days=39),
                                 body="Prueba de autonomía con el servidor conectado: 9 minutos. Suficiente para guardar y apagar.")
            workflow.change_status(resp, t, to_status=TicketStatus.RESOLVED, condition=EquipmentCondition.RUNNING,
                                   reason="Baterías reemplazadas y autonomía comprobada (9 min).", when=at(t0, days=39, hours=1))
            workflow.change_status(admin, t, to_status=TicketStatus.CLOSED, when=at(t0, days=40))
            created += 1

        # 5.2 Impresora 3D: diagnóstico, limpieza y prueba; espera la confirmación de la solicitante
        main_printer = None
        title = "El cabezal de la impresora no arrastra el filamento"
        if not exists(title):
            t0 = now - timedelta(days=3, hours=5)
            t = main_printer = new(soli, "IMP3D-01", TicketType.CORRECTIVE, Priority.MEDIUM, EquipmentCondition.DOWN, title,
                                   "A mitad de una impresión el cabezal dejó de arrastrar el filamento. El motor gira pero el filamento no avanza.", t0)
            workflow.assign(admin, t, assignee_id=resp.id, when=at(t0, hours=2))
            workflow.change_status(resp, t, to_status=TicketStatus.IN_PROGRESS, when=at(t0, days=1))
            workflow.add_comment(resp, t, kind=CommentKind.DIAGNOSIS, files=[], when=at(t0, days=1, hours=1),
                                 body="Se desmontó el cabezal: dos tornillos del extrusor flojos y suciedad en el engrane de arrastre.")
            workflow.add_comment(resp, t, kind=CommentKind.ACTIVITY, files=[], when=at(t0, days=1, hours=2),
                                 body="Limpieza del engrane y la boquilla, ajuste de tornillos y montaje.")
            workflow.add_comment(resp, t, kind=CommentKind.TEST, files=[], when=at(t0, days=1, hours=3),
                                 body="Impresión de prueba de 30 minutos sin atorones.")
            workflow.change_status(resp, t, to_status=TicketStatus.RESOLVED, condition=EquipmentCondition.RUNNING,
                                   reason="Extrusor limpio y ajustado; la impresión de prueba salió bien.", when=at(t0, days=1, hours=4))
            created += 1

        # Duplicado: la misma falla reportada por otra vía
        title = "La impresora 3D no saca filamento"
        if not exists(title) and main_printer is not None:
            t0 = now - timedelta(days=3, hours=1)
            t = new(admin, "IMP3D-01", TicketType.CORRECTIVE, Priority.MEDIUM, EquipmentCondition.DOWN, title,
                    "Me avisaron por WhatsApp que la impresora 3D no está sacando filamento.", t0)
            workflow.change_status(admin, t, to_status=TicketStatus.DUPLICATE, duplicate_folio=main_printer.folio,
                                   reason="Es la misma falla que reportó Sofía unas horas antes.", when=at(t0, hours=1))
            created += 1

        # 5.3 Computadora sin video: atención interna fallida y cierre sin solución
        title = "La computadora de diseño enciende pero no da video"
        if not exists(title):
            t0 = now - timedelta(days=21)
            t = new(soli, "PC-DIS-01", TicketType.CORRECTIVE, Priority.HIGH, EquipmentCondition.DOWN, title,
                    "Enciende y se escuchan los ventiladores, pero el monitor dice «sin señal». Ya probé con otro cable y otro monitor.", t0)
            workflow.assign(admin, t, assignee_id=resp.id, when=at(t0, hours=3))
            workflow.change_status(resp, t, to_status=TicketStatus.IN_PROGRESS, when=at(t0, days=1))
            workflow.add_comment(resp, t, kind=CommentKind.ACTIVITY, files=[], when=at(t0, days=1, hours=2),
                                 body="Se probó con otra tarjeta de video y se reacomodó la memoria RAM. Sigue sin video.")
            workflow.add_comment(resp, t, kind=CommentKind.DIAGNOSIS, files=[], when=at(t0, days=1, hours=3),
                                 body="Posible falla de tarjeta madre. Se necesita diagnóstico de un técnico externo.")
            workflow.change_status(resp, t, to_status=TicketStatus.ON_HOLD, wait_reason=WaitReason.EXTERNAL,
                                   reason="Se pidió presupuesto a un técnico externo.", when=at(t0, days=2))
            workflow.change_status(resp, t, to_status=TicketStatus.CLOSED_UNRESOLVED,
                                   reason="No hay presupuesto para el técnico externo. El equipo queda fuera de uso.",
                                   attempts="Otra tarjeta de video, reacomodo de la RAM, otro cable y otro monitor; "
                                            "se revisaron foros del fabricante sin éxito.",
                                   when=at(t0, days=16))
            created += 1

        # Preventivo recién registrado, todavía sin responsable
        title = "Purga y revisión mensual de la compresora"
        if not exists(title):
            new(admin, "COMP-01", TicketType.PREVENTIVE, Priority.LOW, EquipmentCondition.RUNNING, title,
                "Mantenimiento preventivo mensual: purgar el tanque, revisar fugas y nivel de aceite.",
                now - timedelta(hours=3))
            created += 1

        # Preventivos ya realizados: alimentan el panel (próximos y al día)
        for code, title, days_ago, note in (
            ("SRV-01", "Preventivo mensual del servidor", 20, "Limpieza de filtros, revisión de discos y respaldos."),
            ("PLC-01", "Preventivo semestral del PLC de pruebas", 60, "Revisión de conexiones, fuente y respaldo del programa."),
        ):
            if exists(title):
                continue
            t0 = now - timedelta(days=days_ago, hours=4)
            t = new(admin, code, TicketType.PREVENTIVE, Priority.LOW, EquipmentCondition.RUNNING, title,
                    f"Mantenimiento preventivo programado. {note}", t0)
            workflow.assign(admin, t, assignee_id=resp.id, when=at(t0, hours=1))
            workflow.change_status(resp, t, to_status=TicketStatus.IN_PROGRESS, when=at(t0, hours=2))
            workflow.change_status(resp, t, to_status=TicketStatus.RESOLVED, reason=f"Preventivo realizado. {note}",
                                   when=at(t0, hours=3))
            workflow.change_status(admin, t, to_status=TicketStatus.CLOSED, when=at(t0, hours=4))
            created += 1

        click.echo(f"Tickets de demostración creados: {created}")
