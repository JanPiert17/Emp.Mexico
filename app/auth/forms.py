from flask_wtf import FlaskForm
from wtforms import EmailField, PasswordField, SubmitField
from wtforms.validators import DataRequired, EqualTo, Length, ValidationError

from .credentials import email_problem, password_problems


def valid_email(_form, field):
    problem = email_problem(field.data)
    if problem:
        raise ValidationError(problem)


class LoginForm(FlaskForm):
    email = EmailField(
        "Correo electrónico",
        validators=[DataRequired("Escribe tu correo."), Length(max=254, message="Correo demasiado largo."), valid_email],
        render_kw={"autocomplete": "username", "autofocus": True, "placeholder": "nombre@empresa.com",
                   "inputmode": "email", "spellcheck": "false", "autocapitalize": "none"},
    )
    password = PasswordField(
        "Contraseña",
        validators=[DataRequired("Escribe tu contraseña."), Length(max=128, message="Contraseña demasiado larga.")],
        render_kw={"autocomplete": "current-password"},
    )
    submit = SubmitField("Iniciar sesión")


class ChangeOwnPasswordForm(FlaskForm):
    """Cambio de contraseña por la propia persona (pide la actual)."""

    current = PasswordField("Contraseña actual", validators=[DataRequired("Escribe tu contraseña actual.")],
                            render_kw={"autocomplete": "current-password"})
    password = PasswordField("Nueva contraseña", validators=[DataRequired("Escribe la nueva contraseña.")],
                             render_kw={"autocomplete": "new-password", "data-password-rules": ""})
    confirm = PasswordField(
        "Confirmar nueva contraseña",
        validators=[DataRequired("Confirma la contraseña."), EqualTo("password", "Las contraseñas no coinciden.")],
        render_kw={"autocomplete": "new-password"},
    )
    submit = SubmitField("Cambiar contraseña")

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def validate_password(self, field):
        problems = password_problems(field.data, email=self.user.email, username=self.user.username,
                                     full_name=self.user.full_name)
        if problems:
            raise ValidationError(problems[0])
