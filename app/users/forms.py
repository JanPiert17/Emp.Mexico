from flask_wtf import FlaskForm
from wtforms import EmailField, PasswordField, SelectField, StringField, SubmitField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, EqualTo, Length, Optional, Regexp, ValidationError

from app.auth.credentials import email_problem, password_problems
from app.auth.permissions import Role

USERNAME_HELP = "Entre 3 y 50 caracteres: letras, números, punto, guion o guion bajo."


def strong_password(form, field):
    """Revisa la política de contraseñas (credentials.py). Si el formulario
    tiene correo, usuario o nombre, la contraseña no puede contenerlos."""
    user = getattr(form, "user", None)
    problems = password_problems(
        field.data,
        email=form.email.data if hasattr(form, "email") else getattr(user, "email", None),
        username=form.username.data if hasattr(form, "username") else getattr(user, "username", None),
        full_name=form.full_name.data if hasattr(form, "full_name") else getattr(user, "full_name", None),
    )
    if problems:
        raise ValidationError(problems[0])


def valid_email(_form, field):
    problem = email_problem(field.data)
    if problem:
        raise ValidationError(problem)


PASSWORD_VALIDATORS = [DataRequired("La contraseña es obligatoria."), strong_password]


class UserForm(FlaskForm):
    username = StringField(
        "Usuario",
        validators=[
            DataRequired("El usuario es obligatorio."),
            Length(min=3, max=50, message=USERNAME_HELP),
            Regexp(r"^\s*[A-Za-z0-9._-]+\s*$", message=USERNAME_HELP),
        ],
        description="Identificador corto que se muestra en el sistema. Se guarda en minúsculas.",
    )
    full_name = StringField(
        "Nombre completo",
        validators=[
            DataRequired("El nombre es obligatorio."),
            Length(min=3, max=120, message="El nombre debe tener entre 3 y 120 caracteres."),
        ],
    )
    email = EmailField(
        "Correo electrónico",
        validators=[DataRequired("El correo es obligatorio."), valid_email],
        description="Con este correo la persona inicia sesión.",
        render_kw={"autocomplete": "off", "spellcheck": "false", "autocapitalize": "none"},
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
    password = PasswordField("Contraseña inicial", validators=PASSWORD_VALIDATORS,
                             render_kw={"autocomplete": "new-password", "data-password-rules": ""})
    confirm = PasswordField(
        "Confirmar contraseña",
        validators=[DataRequired("Confirma la contraseña."), EqualTo("password", "Las contraseñas no coinciden.")],
    )


class PasswordResetForm(FlaskForm):
    password = PasswordField("Nueva contraseña", validators=PASSWORD_VALIDATORS,
                             render_kw={"autocomplete": "new-password", "data-password-rules": ""})
    confirm = PasswordField(
        "Confirmar contraseña",
        validators=[DataRequired("Confirma la contraseña."), EqualTo("password", "Las contraseñas no coinciden.")],
    )
    submit = SubmitField("Cambiar contraseña")

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user


class ConfirmForm(FlaskForm):
    """Formulario vacío: solo lleva el token CSRF de los botones de acción."""
