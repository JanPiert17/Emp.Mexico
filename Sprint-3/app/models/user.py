from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.auth.permissions import ROLE_PERMISSIONS, Role
from app.extensions import db


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint(
            "role IN ('administrador', 'responsable', 'solicitante')",
            name="role_valid",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    # Identificador de acceso: siempre se guarda en minúsculas
    username = db.Column(db.String(50), nullable=False, unique=True, index=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(254), unique=True)
    area = db.Column(db.String(80))
    role = db.Column(db.String(20), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    # Cambia cuando se desactiva la cuenta o se restablece la contraseña,
    # para cerrar de inmediato las sesiones abiertas de ese usuario.
    session_version = db.Column(db.Integer, nullable=False, default=1, server_default="1")
    last_login_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=db.func.now(),
        onupdate=db.func.now(),
    )

    # --- Contraseña -------------------------------------------------------
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    # --- Sesión (Flask-Login) ---------------------------------------------
    def get_id(self):
        # Se guarda el id junto con la versión de sesión: si la versión cambia,
        # la sesión anterior deja de ser válida.
        return f"{self.id}:{self.session_version}"

    def invalidate_sessions(self):
        self.session_version = (self.session_version or 1) + 1

    # --- Permisos ---------------------------------------------------------
    def can(self, permission):
        return self.is_active and permission in ROLE_PERMISSIONS.get(self.role, set())

    @property
    def is_admin(self):
        return self.role == Role.ADMIN

    @property
    def role_label(self):
        return Role.LABELS.get(self.role, self.role)

    def __repr__(self):
        return f"<User {self.username}>"
