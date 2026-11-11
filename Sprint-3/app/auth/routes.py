from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from .forms import LoginForm
from .services import LoginResult, authenticate, register_login

auth_bp = Blueprint("auth", __name__)

INVALID_CREDENTIALS = "Usuario o contraseña incorrectos."
INACTIVE_ACCOUNT = "Tu cuenta está desactivada. Comunícate con el administrador."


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
        result, user = authenticate(form.username.data, form.password.data)

        if result == LoginResult.OK:
            next_url = _safe_next_url(request.args.get("next"))
            # Sesión nueva en cada inicio: evita reutilizar una sesión anterior
            session.clear()
            login_user(user)
            register_login(user)
            flash(f"Bienvenido, {user.full_name}.", "success")
            return redirect(next_url or url_for("main.index"))

        message = INACTIVE_ACCOUNT if result == LoginResult.INACTIVE else INVALID_CREDENTIALS
        flash(message, "danger")
        return render_template("auth/login.html", form=form), 401

    return render_template("auth/login.html", form=form)


@auth_bp.post("/logout")
@login_required
def logout():
    logout_user()
    session.clear()
    flash("Cerraste sesión correctamente.", "info")
    return redirect(url_for("auth.login"))
