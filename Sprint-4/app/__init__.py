"""Sistema de tickets de mantenimiento: fábrica de la aplicación."""

import logging
import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import Flask, render_template, session, url_for
from flask_login import current_user

from config import Config
from .extensions import csrf, db, login_manager, migrate


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)
    _check_config(app)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    login_manager.init_app(app)

    from . import models  # noqa: F401  (registra los modelos para las migraciones)
    from .auth.permissions import Permission, Role
    from .auth.routes import auth_bp
    from .catalogs.routes import catalogs_bp
    from .equipment.routes import equipment_bp
    from .main.routes import main_bp
    from .panel.routes import panel_bp
    from .tickets.routes import tickets_bp
    from .users.routes import users_bp

    for blueprint in (auth_bp, main_bp, users_bp, catalogs_bp, equipment_bp, tickets_bp, panel_bp):
        app.register_blueprint(blueprint)

    from .cli import register_cli

    register_cli(app)
    _register_error_pages(app)
    _register_template_helpers(app, Permission, Role)

    @app.before_request
    def keep_session_alive():
        # La sesión expira tras PERMANENT_SESSION_LIFETIME minutos sin actividad
        session.permanent = True

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if current_user.is_authenticated:
            # Evita que el navegador muestre páginas protegidas desde la caché
            # después de cerrar sesión (botón "atrás").
            response.headers["Cache-Control"] = "private, no-store"
        return response

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return app


def _check_config(app):
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("Falta SECRET_KEY en el archivo .env")
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("Falta POSTGRES_PASSWORD (o DATABASE_URL) en el archivo .env")


def _register_error_pages(app):
    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def too_large(_error):
        return render_template("errors/413.html", max_mb=app.config["MAX_FILE_SIZE"] // (1024 * 1024)), 413


def _register_template_helpers(app, permission_cls, role_cls):
    local_tz = ZoneInfo(app.config["APP_TIMEZONE"])

    @app.template_filter("local_datetime")
    def local_datetime(value, fmt="%d/%m/%Y %H:%M"):
        """Muestra una fecha guardada en UTC con la hora de México."""
        if value is None:
            return "—"
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(local_tz).strftime(fmt)

    @app.template_filter("duration")
    def duration(seconds):
        from app.tickets.workflow import format_duration
        return format_duration(seconds)

    @app.template_filter("money")
    def money(value):
        """1500 → $1,500.00 (pesos mexicanos)."""
        return f"${float(value or 0):,.2f}"

    @app.template_filter("initials")
    def initials(name):
        parts = [p for p in (name or "").split() if p]
        return "".join(p[0] for p in parts[:2]).upper() or "?"

    @app.template_filter("local_date")
    def local_date(value):
        return value.strftime("%d/%m/%Y") if value else "—"

    def now_local():
        """Fecha y hora actual de México, para mostrarla en la barra lateral."""
        return datetime.now(local_tz).strftime("%d/%m/%Y %H:%M")

    def static_url(filename):
        """URL de un archivo estático con su fecha de modificación (?v=...).
        Cuando el archivo cambia, el navegador descarga la versión nueva en
        lugar de usar la que tenía guardada (ya no hace falta Ctrl + F5)."""
        path = os.path.join(app.static_folder, filename)
        version = int(os.path.getmtime(path)) if os.path.exists(path) else 0
        return url_for("static", filename=filename, v=version)

    @app.context_processor
    def inject_globals():
        return {"Permission": permission_cls, "Role": role_cls, "now_local": now_local, "static_url": static_url}
