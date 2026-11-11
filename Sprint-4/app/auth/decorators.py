"""Decoradores de autorización para las rutas."""

from functools import wraps

from flask import abort
from flask_login import current_user, login_required


def permission_required(permission):
    """Exige sesión iniciada y el permiso indicado.

    Si el usuario no tiene el permiso se responde 403 antes de ejecutar la
    vista, así que ningún dato llega a modificarse.
    """

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not current_user.can(permission):
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator
