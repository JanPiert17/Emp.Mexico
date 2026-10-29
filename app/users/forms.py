import re

from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectField, StringField, SubmitField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, EqualTo, Length, Optional, Regexp, ValidationError

from app.auth.permissions import Role

USERNAME_HELP = "Entre 3 y 50 caracteres: letras, números, punto, guion o guion bajo."


def strong_password(_form, field):
    value = field.data or ""
    if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ValidationError("La contraseña debe incluir al menos una letra y un número.")


PASSWORD_VALIDATORS = [
    DataRequired("La contraseña es obligatoria."),
    Length(min=8, max=128, message="La contraseña debe tener entre 8 y 128 caracteres."),
    strong_password,
]


class UserForm(FlaskForm):
    username = StringField(
        "Usuario",
        validators=[
            DataRequired("El usuario es obligatorio."),
            Length(min=3, max=50, message=USERNAME_HELP),
            Regexp(r"^\s*[A-Za-z0-9._-]+\s*$", message=USERNAME_HELP),
        ],
        description="Se guarda en minúsculas. Es el dato con el que la persona inicia sesión.",
    )
    full_name = StringField(
        "Nombre completo",
        validators=[
            DataRequired("El nombre es obligatorio."),
            Length(min=3, max=120, message="El nombre debe tener entre 3 y 120 caracteres."),
        ],
    )
    email = StringField(
        "Correo (opcional)",
        validators=[
            Optional(),
            Length(max=254, message="El correo no puede superar 254 caracteres."),
            Regexp(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", message="Escribe un correo válido."),
        ],
    )
    area = StringField(
        "Área (opcional)",
        validators=[Optional(), Length(max=80, message="El área no puede superar 80 caracteres.")],
    )
    role = SelectField(
        "Rol",
        choices=[SelectChoice(value, label) for value, label in Role.CHOICES],
        validators=[DataRequired("Selecciona un rol.")],
    )
    submit = SubmitField("Guardar")


class UserCreateForm(UserForm):
    password = PasswordField("Contraseña inicial", validators=PASSWORD_VALIDATORS)
    confirm = PasswordField(
        "Confirmar contraseña",
        validators=[DataRequired("Confirma la contraseña."), EqualTo("password", "Las contraseñas no coinciden.")],
    )


class PasswordResetForm(FlaskForm):
    password = PasswordField("Nueva contraseña", validators=PASSWORD_VALIDATORS)
    confirm = PasswordField(
        "Confirmar contraseña",
        validators=[DataRequired("Confirma la contraseña."), EqualTo("password", "Las contraseñas no coinciden.")],
    )
    submit = SubmitField("Cambiar contraseña")


class ConfirmForm(FlaskForm):
    """Formulario vacío: solo lleva el token CSRF de los botones de acción."""
