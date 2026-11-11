"""Reglas de negocio de la administración de usuarios (HU-03).

Las rutas solo reciben datos y muestran resultados; todas las reglas se
aplican aquí, así que también se cumplen si alguien intenta saltarse la
interfaz.
"""

from sqlalchemy.exc import IntegrityError

from app.auth.credentials import email_problem, normalize_email, password_problems
from app.auth.permissions import Role
from app.auth.services import normalize_username
from app.extensions import db
from app.models import User


class UserRuleError(Exception):
    """Una regla impidió la operación. `field` indica el campo relacionado."""

    def __init__(self, message, field=None):
        super().__init__(message)
        self.message = message
        self.field = field


def _clean(value):
    value = (value or "").strip()
    return value or None


def _normalize_email(email):
    """El correo es obligatorio y se valida igual que en el formulario."""
    problem = email_problem(email)
    if problem:
        raise UserRuleError(problem, "email")
    return normalize_email(email)


def _check_password(password, *, email, username, full_name):
    problems = password_problems(password, email=email, username=username, full_name=full_name)
    if problems:
        raise UserRuleError(problems[0], "password")


def _check_unique(username, email, exclude_id=None):
    query = db.select(User.id).where(User.username == username)
    if exclude_id:
        query = query.where(User.id != exclude_id)
    if db.session.execute(query).first():
        raise UserRuleError("Ya existe un usuario con ese identificador.", "username")

    if email:
        query = db.select(User.id).where(db.func.lower(User.email) == email)
        if exclude_id:
            query = query.where(User.id != exclude_id)
        if db.session.execute(query).first():
            raise UserRuleError("Ya existe un usuario con ese correo.", "email")


def _other_active_admins(user):
    return db.session.execute(
        db.select(db.func.count(User.id)).where(
            User.role == Role.ADMIN,
            User.is_active.is_(True),
            User.id != user.id,
        )
    ).scalar_one()


def _ensure_admin_remains(user, new_role, new_active):
    """Impide dejar el sistema sin ningún administrador activo."""
    loses_admin = user.role == Role.ADMIN and user.is_active and (new_role != Role.ADMIN or not new_active)
    if loses_admin and _other_active_admins(user) == 0:
        raise UserRuleError("Debe existir al menos un administrador activo.")


def _commit():
    try:
        db.session.commit()
    except IntegrityError as error:
        # Por si dos administradores guardan el mismo usuario al mismo tiempo
        db.session.rollback()
        raise UserRuleError("El usuario o el correo ya están registrados.") from error


def create_user(*, username, full_name, email, area, role, password):
    username = normalize_username(username)
    email = _normalize_email(email)
    if role not in Role.ALL:
        raise UserRuleError("El rol no es válido.", "role")
    _check_unique(username, email)
    _check_password(password, email=email, username=username, full_name=full_name)

    user = User(
        username=username,
        full_name=full_name.strip(),
        email=email,
        area=_clean(area),
        role=role,
        is_active=True,
    )
    user.set_password(password)
    db.session.add(user)
    _commit()
    return user


def update_user(user, *, actor, username, full_name, email, area, role):
    username = normalize_username(username)
    email = _normalize_email(email)
    if role not in Role.ALL:
        raise UserRuleError("El rol no es válido.", "role")
    if user.id == actor.id and role != user.role:
        raise UserRuleError("No puedes cambiar tu propio rol.", "role")
    _check_unique(username, email, exclude_id=user.id)
    _ensure_admin_remains(user, new_role=role, new_active=user.is_active)

    user.username = username
    user.full_name = full_name.strip()
    user.email = email
    user.area = _clean(area)
    user.role = role
    _commit()
    return user


def set_active(user, active, *, actor):
    if user.id == actor.id and not active:
        raise UserRuleError("No puedes desactivar tu propia cuenta.")
    if user.is_active == active:
        return user
    _ensure_admin_remains(user, new_role=user.role, new_active=active)

    user.is_active = active
    if not active:
        user.invalidate_sessions()  # cierra sus sesiones abiertas
    _commit()
    return user


def reset_password(user, password):
    _check_password(password, email=user.email, username=user.username, full_name=user.full_name)
    user.set_password(password)
    user.invalidate_sessions()
    _commit()
    return user
