from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db

from .credentials import PASSWORD_RULES
from .forms import ChangeOwnPasswordForm, LoginForm
from .services import LoginResult, authenticate, register_login

auth_bp = Blueprint("auth", __name__)

INVALID_CREDENTIALS = "Correo o contraseña incorrectos."
INACTIVE_ACCOUNT = "Tu cuenta está desactivada. Comunícate con el administrador."
TOO_MANY_ATTEMPTS = "Demasiados intentos fallidos con este correo. Espera 15 minutos e inténtalo de nuevo."


def _safe_next_url(target):
    """Solo permite redirigir a rutas internas del sistema."""
    if not target:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or not target.startswith("/") or target.startswith("//"):
        return None
    return target


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = LoginForm()
    if form.validate_on_submit():
        result, user = authenticate(form.email.data, form.password.data)

        if result == LoginResult.OK:
            next_url = _safe_next_url(request.args.get("next"))
            # Sesión nueva en cada inicio: evita reutilizar una sesión anterior
            session.clear()
            login_user(user)
            register_login(user)
            flash(f"Bienvenido, {user.full_name}.", "success")
            return redirect(next_url or url_for("main.index"))

        if result == LoginResult.LOCKED:
            flash(TOO_MANY_ATTEMPTS, "danger")
            return render_template("auth/login.html", form=form), 429
        message = INACTIVE_ACCOUNT if result == LoginResult.INACTIVE else INVALID_CREDENTIALS
        flash(message, "danger")
        form.password.data = ""
        return render_template("auth/login.html", form=form), 401

    return render_template("auth/login.html", form=form)


@auth_bp.post("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    flash("Cerraste sesión correctamente.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/cuenta", methods=["GET", "POST"])
@login_required
def account():
    """Datos de la propia cuenta y cambio de contraseña."""
    form = ChangeOwnPasswordForm(current_user)
    if form.validate_on_submit():
        if not current_user.check_password(form.current.data):
            form.current.errors = list(form.current.errors) + ["La contraseña actual no es correcta."]
        else:
            user = current_user._get_current_object()  # el usuario real, no el «proxy» de Flask-Login
            user.set_password(form.password.data)
            user.invalidate_sessions()  # cierra las sesiones en otros equipos
            db.session.commit()
            login_user(user)  # mantiene abierta la sesión actual con la nueva versión
            flash("Contraseña actualizada. Se cerraron tus sesiones en otros equipos.", "success")
            return redirect(url_for("auth.account"))
    return render_template("auth/account.html", form=form, rules=PASSWORD_RULES)
