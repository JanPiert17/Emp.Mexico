from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField, SubmitField
from wtforms.validators import DataRequired, Length


class LoginForm(FlaskForm):
    username = StringField(
        "Usuario",
        validators=[DataRequired("Escribe tu usuario."), Length(max=50, message="Usuario demasiado largo.")],
        render_kw={"autocomplete": "username", "autofocus": True},
    )
    password = PasswordField(
        "Contraseña",
        validators=[DataRequired("Escribe tu contraseña."), Length(max=128, message="Contraseña demasiado larga.")],
        render_kw={"autocomplete": "current-password"},
    )
    submit = SubmitField("Iniciar sesión")
