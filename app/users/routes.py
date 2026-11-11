from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.auth.decorators import permission_required
from app.auth.credentials import PASSWORD_RULES
from app.auth.permissions import Permission, Role
from app.extensions import db
from app.models import User

from . import services
from .forms import ConfirmForm, PasswordResetForm, UserCreateForm, UserForm

users_bp = Blueprint("users", __name__, url_prefix="/usuarios")


def _get_user_or_404(user_id):
    return db.get_or_404(User, user_id)


def _show_rule_error(form, error):
    field = getattr(form, error.field, None) if error.field else None
    if field is not None:
        field.errors.append(error.message)
    else:
        flash(error.message, "danger")


@users_bp.get("")
@permission_required(Permission.MANAGE_USERS)
def list_users():
    search = (request.args.get("q") or "").strip()
    role = request.args.get("rol") or ""
    status = request.args.get("estado") or ""

    query = db.select(User).order_by(User.full_name)
    if search:
        pattern = f"%{search}%"
        query = query.where(
            db.or_(User.username.ilike(pattern), User.full_name.ilike(pattern), User.email.ilike(pattern), User.area.ilike(pattern))
        )
    if role in Role.ALL:
        query = query.where(User.role == role)
    if status == "activos":
        query = query.where(User.is_active.is_(True))
    elif status == "inactivos":
        query = query.where(User.is_active.is_(False))

    users = db.session.execute(query).scalars().all()
    return render_template(
        "users/list.html",
        users=users,
        filters={"q": search, "rol": role, "estado": status},
        action_form=ConfirmForm(),
    )


@users_bp.route("/nuevo", methods=["GET", "POST"])
@permission_required(Permission.MANAGE_USERS)
def create_user():
    form = UserCreateForm()
    if form.validate_on_submit():
        try:
            user = services.create_user(
                username=form.username.data,
                full_name=form.full_name.data,
                email=form.email.data,
                area=form.area.data,
                role=form.role.data,
                password=form.password.data,
            )
        except services.UserRuleError as error:
            _show_rule_error(form, error)
        else:
            flash(f"Usuario «{user.username}» creado correctamente.", "success")
            return redirect(url_for("users.list_users"))

    return render_template("users/form.html", form=form, user=None, rules=PASSWORD_RULES)


@users_bp.route("/<int:user_id>/editar", methods=["GET", "POST"])
@permission_required(Permission.MANAGE_USERS)
def edit_user(user_id):
    user = _get_user_or_404(user_id)
    form = UserForm(obj=user)
    if form.validate_on_submit():
        try:
            services.update_user(
                user,
                actor=current_user,
                username=form.username.data,
                full_name=form.full_name.data,
                email=form.email.data,
                area=form.area.data,
                role=form.role.data,
            )
        except services.UserRuleError as error:
            db.session.rollback()
            _show_rule_error(form, error)
        else:
            flash(f"Usuario «{user.username}» actualizado.", "success")
            return redirect(url_for("users.list_users"))

    return render_template("users/form.html", form=form, user=user)


def _change_status(user_id, active):
    user = _get_user_or_404(user_id)
    if not ConfirmForm().validate_on_submit():
        flash("La solicitud no es válida. Vuelve a intentarlo.", "danger")
        return redirect(url_for("users.list_users"))
    try:
        services.set_active(user, active, actor=current_user)
    except services.UserRuleError as error:
        db.session.rollback()
        flash(error.message, "danger")
    else:
        state = "activada" if active else "desactivada"
        flash(f"Cuenta de «{user.username}» {state}.", "success")
    return redirect(url_for("users.list_users"))


@users_bp.post("/<int:user_id>/activar")
@permission_required(Permission.MANAGE_USERS)
def activate_user(user_id):
    return _change_status(user_id, active=True)


@users_bp.post("/<int:user_id>/desactivar")
@permission_required(Permission.MANAGE_USERS)
def deactivate_user(user_id):
    return _change_status(user_id, active=False)


@users_bp.route("/<int:user_id>/contrasena", methods=["GET", "POST"])
@permission_required(Permission.MANAGE_USERS)
def reset_password(user_id):
    user = _get_user_or_404(user_id)
    form = PasswordResetForm(user=user)
    if form.validate_on_submit():
        services.reset_password(user, form.password.data)
        flash(f"Contraseña de «{user.username}» actualizada. Sus sesiones abiertas se cerraron.", "success")
        return redirect(url_for("users.list_users"))
    return render_template("users/password.html", form=form, user=user, rules=PASSWORD_RULES)
