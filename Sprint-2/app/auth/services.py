"""Lógica de autenticación, separada de las rutas para poder probarla."""

from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager
from app.models import User

# Hash de relleno: cuando el usuario no existe igual se calcula un hash,
# para que la respuesta tarde lo mismo y no delate qué usuarios existen.
_DUMMY_HASH = generate_password_hash("contrasena-de-relleno")


class LoginResult:
    OK = "ok"
    INVALID = "invalid"
    INACTIVE = "inactive"


def normalize_username(username):
    return (username or "").strip().lower()


def authenticate(username, password):
    """Devuelve (resultado, usuario).

    - INVALID: el usuario no existe o la contraseña no coincide (no se dice cuál).
    - INACTIVE: las credenciales son correctas pero la cuenta está desactivada.
    """
    user = db.session.execute(
        db.select(User).where(User.username == normalize_username(username))
    ).scalar_one_or_none()

    if user is None:
        check_password_hash(_DUMMY_HASH, password or "")
        return LoginResult.INVALID, None

    if not user.check_password(password or ""):
        return LoginResult.INVALID, None

    if not user.is_active:
        return LoginResult.INACTIVE, None

    return LoginResult.OK, user


def register_login(user):
    user.last_login_at = datetime.now(timezone.utc)
    db.session.commit()


@login_manager.user_loader
def load_user(session_id):
    """Carga el usuario de la sesión en cada petición.

    Si la cuenta fue desactivada o su versión de sesión cambió, devuelve None
    y el usuario queda fuera del sistema de inmediato.
    """
    try:
        user_id, version = (int(part) for part in session_id.split(":"))
    except (AttributeError, ValueError):
        return None

    user = db.session.get(User, user_id)
    if user is None or not user.is_active or user.session_version != version:
        return None
    return user
