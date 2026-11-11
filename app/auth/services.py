"""Lógica de autenticación, separada de las rutas para poder probarla."""

from datetime import datetime, timedelta, timezone

from app.extensions import db, login_manager
from app.models import LoginAttempt, User

from .credentials import hash_password, needs_rehash, normalize_email, verify_password

# Hash de relleno: cuando el correo no existe igual se calcula un hash,
# para que la respuesta tarde lo mismo y no delate qué cuentas existen.
_DUMMY_HASH = hash_password("Contrasena-de-relleno-1")

MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)
LOCK_TIME = timedelta(minutes=15)


class LoginResult:
    OK = "ok"
    INVALID = "invalid"
    INACTIVE = "inactive"
    LOCKED = "locked"


def normalize_username(username):
    return (username or "").strip().lower()


def _now():
    return datetime.now(timezone.utc)


def _attempt(email):
    return db.session.get(LoginAttempt, email[:254]) if email else None


def is_locked(email, now=None):
    attempt = _attempt(normalize_email(email))
    return bool(attempt and attempt.locked_until and attempt.locked_until > (now or _now()))


def _register_failure(email, now):
    if not email:
        return
    attempt = _attempt(email)
    if attempt is None or now - attempt.first_failure_at > WINDOW:
        if attempt is None:
            attempt = LoginAttempt(email=email[:254])
            db.session.add(attempt)
        attempt.failures, attempt.first_failure_at, attempt.locked_until = 0, now, None
    attempt.failures += 1
    if attempt.failures >= MAX_FAILURES:
        attempt.locked_until = now + LOCK_TIME
    db.session.commit()


def authenticate(email, password, now=None):
    """Devuelve (resultado, usuario).

    - LOCKED: demasiados intentos fallidos con ese correo; se espera 15 minutos.
    - INVALID: el correo no existe o la contraseña no coincide (no se dice cuál).
    - INACTIVE: las credenciales son correctas pero la cuenta está desactivada.
    """
    now = now or _now()
    email = normalize_email(email)
    if is_locked(email, now):
        verify_password(_DUMMY_HASH, password)  # mismo tiempo de respuesta
        return LoginResult.LOCKED, None

    user = db.session.execute(db.select(User).where(User.email == email)).scalar_one_or_none() if email else None
    if user is None:
        verify_password(_DUMMY_HASH, password)
        _register_failure(email, now)
        return LoginResult.INVALID, None

    if not user.check_password(password or ""):
        _register_failure(email, now)
        return LoginResult.INVALID, None

    attempt = _attempt(email)
    if attempt is not None:
        db.session.delete(attempt)  # inicio correcto: se olvidan los intentos fallidos

    if not user.is_active:
        db.session.commit()
        return LoginResult.INACTIVE, None

    if needs_rehash(user.password_hash):
        user.set_password(password)  # actualiza hashes antiguos al método actual
    db.session.commit()
    return LoginResult.OK, user


def register_login(user):
    user.last_login_at = _now()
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
