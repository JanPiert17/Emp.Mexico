from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField
from wtforms.validators import DataRequired, Length, Optional


class CatalogItemForm(FlaskForm):
    name = StringField(
        "Nombre",
        validators=[
            DataRequired("El nombre es obligatorio."),
            Length(min=2, max=80, message="El nombre debe tener entre 2 y 80 caracteres."),
        ],
    )
    description = StringField(
        "Descripción (opcional)",
        validators=[Optional(), Length(max=255, message="La descripción no puede superar 255 caracteres.")],
    )
    submit = SubmitField("Guardar")
