"""Comandos de administración: flask crear-admin, flask datos-demo."""

import click

from app.auth.permissions import Role
from app.extensions import db
from app.models import User
from app.users import services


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
