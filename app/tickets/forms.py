from flask_wtf import FlaskForm
from wtforms import (
    DateTimeLocalField,
    MultipleFileField,
    RadioField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional

from app.models import EquipmentCondition, Priority, TicketType


class TicketForm(FlaskForm):
    equipment_id = SelectField(
        "Equipo afectado", coerce=int, validators=[DataRequired("Selecciona el equipo afectado.")]
    )
    request_type = RadioField(
        "Tipo de solicitud",
        choices=[SelectChoice(value, TicketType.LABELS[value]) for value in TicketType.ALL],
        default=TicketType.CORRECTIVE,
        validators=[DataRequired("Selecciona el tipo de solicitud.")],
    )
    title = StringField(
        "Resumen",
        validators=[
            DataRequired("Escribe un resumen corto de la situación."),
            Length(min=5, max=120, message="El resumen debe tener entre 5 y 120 caracteres."),
        ],
        description="En una línea. Ejemplo: La impresora no arrastra el filamento.",
    )
    description = TextAreaField(
        "Qué está pasando",
        validators=[
            DataRequired("Describe la situación."),
            Length(min=15, max=4000, message="La descripción debe tener entre 15 y 4000 caracteres."),
        ],
        description="Qué notaste, desde cuándo y qué ya se intentó.",
    )
    equipment_condition = RadioField(
        "Estado del equipo",
        choices=[SelectChoice(value, EquipmentCondition.LABELS[value]) for value in EquipmentCondition.ALL],
        validators=[DataRequired("Indica cómo está el equipo.")],
    )
    priority = RadioField(
        "Prioridad",
        choices=[SelectChoice(value, Priority.LABELS[value]) for value in Priority.ALL],
        default=Priority.MEDIUM,
        validators=[DataRequired("Selecciona la prioridad.")],
    )
    detected_by = StringField(
        "Quién detectó el problema",
        validators=[
            DataRequired("Indica quién detectó el problema."),
            Length(min=3, max=120, message="Escribe entre 3 y 120 caracteres."),
        ],
        description="Puede ser otra persona, aunque no tenga cuenta en el sistema.",
    )
    detected_at = DateTimeLocalField("Cuándo se detectó (opcional)", validators=[Optional()], format="%Y-%m-%dT%H:%M")
    evidence = MultipleFileField("Evidencias (opcional)")
    submit = SubmitField("Registrar ticket")

    def set_equipment_choices(self, equipment_list):
        self.equipment_id.choices = [SelectChoice(0, "Selecciona el equipo…")] + [
            SelectChoice(item.id, f"{item.code} · {item.name}", optgroup=item.category.name)
            for item in sorted(equipment_list, key=lambda e: (e.category.name, e.code))
        ]

    def data_dict(self):
        return {
            "equipment_id": self.equipment_id.data,
            "request_type": self.request_type.data,
            "title": self.title.data,
            "description": self.description.data,
            "equipment_condition": self.equipment_condition.data,
            "priority": self.priority.data,
            "detected_by": self.detected_by.data,
            "detected_at": self.detected_at.data,
        }
