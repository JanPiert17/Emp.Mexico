from flask_wtf import FlaskForm
from wtforms import (
    DateTimeLocalField,
    HiddenField,
    MultipleFileField,
    RadioField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional

from app.models import CommentKind, EquipmentCondition, Priority, TicketType, WaitReason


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
    # Folio del ticket cerrado del que esta es una nueva atención (HU-10)
    previous_folio = HiddenField()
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
            "previous_folio": self.previous_folio.data or None,
        }


# --- Sprint 3: atención y seguimiento -------------------------------------------------
# Las reglas (qué transición es válida, cuándo se exige motivo…) las revisa
# app/tickets/workflow.py; estos formularios solo reciben los datos.

class AssignForm(FlaskForm):
    assignee_id = SelectField("Responsable", coerce=int, validators=[Optional()])
    reason = TextAreaField(
        "Motivo",
        validators=[Optional(), Length(max=1000, message="El motivo no puede superar 1000 caracteres.")],
    )
    expected_status = HiddenField()
    submit = SubmitField("Asignar")

    def set_choices(self, users):
        self.assignee_id.choices = [SelectChoice(0, "Selecciona…")] + [
            SelectChoice(user.id, f"{user.full_name} · {user.role_label}") for user in users
        ]


class ClassifyForm(FlaskForm):
    request_type = RadioField(
        "Tipo de solicitud", choices=[SelectChoice(v, TicketType.LABELS[v]) for v in TicketType.ALL]
    )
    priority = RadioField("Prioridad", choices=[SelectChoice(v, Priority.LABELS[v]) for v in Priority.ALL])
    reason = TextAreaField("Nota", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Guardar clasificación")


class StatusForm(FlaskForm):
    to_status = HiddenField()
    expected_status = HiddenField()
    reason = TextAreaField("Motivo", validators=[Optional(), Length(max=2000, message="Máximo 2000 caracteres.")])
    wait_reason = RadioField(
        "¿Qué se está esperando?",
        choices=[SelectChoice(v, WaitReason.LABELS[v]) for v in WaitReason.ALL],
        validate_choice=False,
    )
    duplicate_folio = StringField("Folio del ticket que continúa la atención", validators=[Optional()])
    attempts = TextAreaField("Lo que se intentó", validators=[Optional(), Length(max=2000, message="Máximo 2000 caracteres.")])
    condition = SelectField(
        "Estado del equipo",
        choices=[SelectChoice(v, EquipmentCondition.LABELS[v]) for v in EquipmentCondition.ALL],
        validate_choice=False,
    )
    submit = SubmitField("Confirmar")


class ConditionForm(FlaskForm):
    condition = RadioField(
        "¿Cómo está el equipo ahora?",
        choices=[SelectChoice(v, EquipmentCondition.LABELS[v]) for v in EquipmentCondition.ALL],
        validate_choice=False,
    )
    reason = TextAreaField("Nota", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Actualizar")


class CommentForm(FlaskForm):
    kind = RadioField(
        "Tipo", choices=[SelectChoice(v, CommentKind.LABELS[v]) for v in CommentKind.ALL],
        default=CommentKind.NOTE, validate_choice=False,
    )
    body = TextAreaField("Comentario", validators=[Optional()])
    evidence = MultipleFileField("Evidencias (opcional)")
    submit = SubmitField("Agregar comentario")


class CostForm(FlaskForm):
    concept = StringField("Concepto", validators=[Optional()])
    amount = StringField("Monto (MXN)", validators=[Optional()])
    provider = StringField("Proveedor", validators=[Optional(), Length(max=120)])
    submit = SubmitField("Registrar costo")
