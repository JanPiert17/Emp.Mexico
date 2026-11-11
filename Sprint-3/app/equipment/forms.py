from flask_wtf import FlaskForm
from wtforms import DateField, IntegerField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, NumberRange, Optional, Regexp

from app.models import PreventiveUnit


class EquipmentForm(FlaskForm):
    code = StringField(
        "Código de inventario",
        validators=[
            DataRequired("El código es obligatorio."),
            Length(min=2, max=30, message="El código debe tener entre 2 y 30 caracteres."),
            Regexp(r"^[\w\-./ ]+$", message="Usa letras, números, guion, punto o diagonal."),
        ],
        description="Se guarda en mayúsculas. Ejemplo: IMP3D-01.",
    )
    name = StringField(
        "Nombre del equipo",
        validators=[
            DataRequired("El nombre es obligatorio."),
            Length(min=3, max=120, message="El nombre debe tener entre 3 y 120 caracteres."),
        ],
    )
    category_id = SelectField("Categoría", coerce=int, validators=[DataRequired("Selecciona una categoría.")])
    area_id = SelectField("Área", coerce=int, validators=[DataRequired("Selecciona un área.")])
    brand = StringField("Marca", validators=[Optional(), Length(max=80)])
    model = StringField("Modelo", validators=[Optional(), Length(max=80)])
    serial_number = StringField("Número de serie", validators=[Optional(), Length(max=80)])
    location = StringField(
        "Ubicación", validators=[Optional(), Length(max=120)], description="Dónde está físicamente. Ejemplo: Taller, mesa 2."
    )
    notes = TextAreaField("Notas", validators=[Optional(), Length(max=2000)])
    preventive_every = IntegerField(
        "Cada",
        validators=[Optional(), NumberRange(min=1, max=365, message="Escribe un número entre 1 y 365.")],
    )
    preventive_unit = SelectField(
        "Unidad",
        choices=[SelectChoice("", "—")] + [SelectChoice(v, PreventiveUnit.LABELS[v]) for v in PreventiveUnit.ALL],
        validators=[Optional()],
    )
    preventive_since = DateField("A partir del", validators=[Optional()])
    submit = SubmitField("Guardar equipo")

    def set_choices(self, categories, areas):
        self.category_id.choices = [SelectChoice(0, "Selecciona…")] + [
            SelectChoice(item.id, item.display_name) for item in categories
        ]
        self.area_id.choices = [SelectChoice(0, "Selecciona…")] + [
            SelectChoice(item.id, item.display_name) for item in areas
        ]

    def data_dict(self):
        return {
            "code": self.code.data,
            "name": self.name.data,
            "category_id": self.category_id.data,
            "area_id": self.area_id.data,
            "brand": self.brand.data,
            "model": self.model.data,
            "serial_number": self.serial_number.data,
            "location": self.location.data,
            "notes": self.notes.data,
            "preventive_every": self.preventive_every.data,
            "preventive_unit": self.preventive_unit.data or None,
            "preventive_since": self.preventive_since.data,
        }
