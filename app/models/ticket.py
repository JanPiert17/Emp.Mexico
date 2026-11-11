"""Tickets de mantenimiento (HU-05 a HU-09)."""

from decimal import Decimal

from sqlalchemy import DDL, event

from app.extensions import db


class TicketType:
    CORRECTIVE = "correctivo"
    PREVENTIVE = "preventivo"

    ALL = (CORRECTIVE, PREVENTIVE)
    LABELS = {CORRECTIVE: "Correctivo", PREVENTIVE: "Preventivo"}
    HELP = {
        CORRECTIVE: "Algo falló o no funciona como debe.",
        PREVENTIVE: "Revisión o mantenimiento programado, sin falla.",
    }


class Priority:
    LOW = "baja"
    MEDIUM = "media"
    HIGH = "alta"
    CRITICAL = "critica"

    ALL = (LOW, MEDIUM, HIGH, CRITICAL)
    LABELS = {LOW: "Baja", MEDIUM: "Media", HIGH: "Alta", CRITICAL: "Crítica"}
    HELP = {
        LOW: "Puede esperar; no afecta el trabajo.",
        MEDIUM: "Afecta el trabajo, pero hay alternativa.",
        HIGH: "Detiene el trabajo de una persona o proceso.",
        CRITICAL: "Detiene la operación o hay riesgo para personas o equipo.",
    }
    ORDER = {CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3}


class EquipmentCondition:
    DOWN = "fuera_de_servicio"
    LIMITED = "operacion_limitada"
    RUNNING = "opera_normal"

    ALL = (DOWN, LIMITED, RUNNING)
    LABELS = {
        DOWN: "Fuera de servicio",
        LIMITED: "Operación limitada",
        RUNNING: "Opera normalmente",
    }


class TicketStatus:
    """Estados del ciclo de atención (HU-08). Las transiciones permitidas
    están en app/tickets/workflow.py."""

    OPEN = "abierto"
    ASSIGNED = "asignado"
    IN_PROGRESS = "en_atencion"
    ON_HOLD = "en_espera"
    RESOLVED = "resuelto"
    CLOSED = "cerrado"
    CLOSED_UNRESOLVED = "cerrado_sin_solucion"
    CANCELLED = "cancelado"
    DUPLICATE = "duplicado"

    ALL = (OPEN, ASSIGNED, IN_PROGRESS, ON_HOLD, RESOLVED, CLOSED, CLOSED_UNRESOLVED, CANCELLED, DUPLICATE)
    LABELS = {
        OPEN: "Abierto",
        ASSIGNED: "Asignado",
        IN_PROGRESS: "En atención",
        ON_HOLD: "En espera",
        RESOLVED: "Resuelto",
        CLOSED: "Cerrado",
        CLOSED_UNRESOLVED: "Cerrado sin solución",
        CANCELLED: "Cancelado",
        DUPLICATE: "Duplicado",
    }
    # Grupo visual de cada estado (define su color en la interfaz)
    TONE = {
        OPEN: "open",
        ASSIGNED: "active",
        IN_PROGRESS: "active",
        ON_HOLD: "waiting",
        RESOLVED: "done",
        CLOSED: "done",
        CLOSED_UNRESOLVED: "closed",
        CANCELLED: "closed",
        DUPLICATE: "closed",
    }
    # Estados finales: ya no admiten cambios, comentarios ni asignaciones
    FINAL = (CLOSED, CLOSED_UNRESOLVED, CANCELLED, DUPLICATE)
    # Estados en los que el ticket sigue pendiente de atención
    PENDING = (OPEN, ASSIGNED, IN_PROGRESS, ON_HOLD)


class WaitReason:
    """Por qué un ticket está en espera (los casos del brief)."""

    BUDGET = "presupuesto"
    PARTS = "refacciones"
    EXTERNAL = "servicio_externo"
    EQUIPMENT = "disponibilidad"
    OTHER = "otro"

    ALL = (BUDGET, PARTS, EXTERNAL, EQUIPMENT, OTHER)
    LABELS = {
        BUDGET: "Presupuesto",
        PARTS: "Refacciones o compra",
        EXTERNAL: "Servicio técnico externo",
        EQUIPMENT: "Disponibilidad del equipo",
        OTHER: "Otro motivo",
    }


class CommentKind:
    """Tipo de comentario, para distinguir el conocimiento técnico (HU-09)."""

    NOTE = "nota"
    DIAGNOSIS = "diagnostico"
    ACTIVITY = "actividad"
    TEST = "prueba"
    AGREEMENT = "acuerdo"

    ALL = (NOTE, DIAGNOSIS, ACTIVITY, TEST, AGREEMENT)
    LABELS = {
        NOTE: "Nota",
        DIAGNOSIS: "Diagnóstico",
        ACTIVITY: "Actividad realizada",
        TEST: "Prueba",
        AGREEMENT: "Acuerdo",
    }
    HELP = {
        NOTE: "Información general o avance.",
        DIAGNOSIS: "Qué se encontró y cuál es la causa probable.",
        ACTIVITY: "Qué se hizo: limpieza, ajuste, cambio de pieza…",
        TEST: "Qué se probó y con qué resultado.",
        AGREEMENT: "Algo que se acordó con el solicitante o un proveedor.",
    }


def _sql_list(values):
    return ", ".join(f"'{value}'" for value in values)


class Ticket(db.Model):
    __tablename__ = "tickets"
    __table_args__ = (
        db.CheckConstraint(f"request_type IN ({_sql_list(TicketType.ALL)})", name="type_valid"),
        db.CheckConstraint(f"priority IN ({_sql_list(Priority.ALL)})", name="priority_valid"),
        db.CheckConstraint(f"status IN ({_sql_list(TicketStatus.ALL)})", name="status_valid"),
        db.CheckConstraint(
            f"equipment_condition IN ({_sql_list(EquipmentCondition.ALL)})", name="condition_valid"
        ),
        db.CheckConstraint(
            f"wait_reason IS NULL OR wait_reason IN ({_sql_list(WaitReason.ALL)})", name="wait_reason_valid"
        ),
        db.CheckConstraint("duplicate_of_id IS NULL OR duplicate_of_id <> id", name="not_duplicate_of_itself"),
    )

    id = db.Column(db.Integer, primary_key=True)
    # Folio legible y único: MT-<año>-<consecutivo>. Se asigna al guardar.
    folio = db.Column(db.String(20), unique=True, index=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    request_type = db.Column(db.String(12), nullable=False)
    priority = db.Column(db.String(10), nullable=False, index=True)
    status = db.Column(db.String(25), nullable=False, default=TicketStatus.OPEN, index=True)
    equipment_condition = db.Column(db.String(20), nullable=False)

    equipment_id = db.Column(db.Integer, db.ForeignKey("equipment.id"), nullable=False, index=True)
    # Área del equipo al momento del reporte (se conserva aunque el equipo cambie de área)
    area_id = db.Column(db.Integer, db.ForeignKey("areas.id"), nullable=False, index=True)
    requester_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    assignee_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    detected_by = db.Column(db.String(120), nullable=False)
    detected_at = db.Column(db.DateTime(timezone=True))

    # --- Seguimiento (Sprint 3) ---
    # Motivo de la espera actual (solo mientras está "en espera")
    wait_reason = db.Column(db.String(20))
    # Ticket que continúa la atención cuando este es un duplicado
    duplicate_of_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), index=True)
    # Solución aplicada, motivo del cierre sin solución o justificación de la cancelación
    closure_note = db.Column(db.Text)
    closed_at = db.Column(db.DateTime(timezone=True))

    # --- Cierre y continuidad (Sprint 4) ---
    # En un cierre sin solución: qué se intentó antes de rendirse (HU-10, criterio 3)
    attempts_note = db.Column(db.Text)
    # Si la falla reapareció: ticket anterior del que este es una nueva atención (HU-10, criterio 5)
    previous_ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), index=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now(), index=True)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=db.func.now(), onupdate=db.func.now()
    )

    equipment = db.relationship("Equipment", lazy="joined")
    area = db.relationship("Area", lazy="joined")
    requester = db.relationship("User", foreign_keys=[requester_id], lazy="joined")
    assignee = db.relationship("User", foreign_keys=[assignee_id], lazy="joined")
    attachments = db.relationship(
        "TicketAttachment", back_populates="ticket", order_by="TicketAttachment.id", lazy="selectin"
    )
    events = db.relationship("TicketEvent", back_populates="ticket", order_by="TicketEvent.id", lazy="selectin")
    comments = db.relationship(
        "TicketComment", back_populates="ticket", order_by="TicketComment.id", lazy="selectin"
    )
    duplicate_of = db.relationship("Ticket", remote_side=[id], foreign_keys=[duplicate_of_id], backref="duplicates")
    previous_ticket = db.relationship("Ticket", remote_side=[id], foreign_keys=[previous_ticket_id],
                                      backref="follow_ups")
    costs = db.relationship("TicketCost", back_populates="ticket", order_by="TicketCost.id", lazy="selectin")

    @property
    def total_cost(self):
        return sum((cost.amount for cost in self.costs), Decimal("0"))

    @property
    def is_final(self):
        return self.status in TicketStatus.FINAL

    @property
    def wait_reason_label(self):
        return WaitReason.LABELS.get(self.wait_reason)

    @property
    def report_attachments(self):
        """Evidencias del registro inicial (las de los comentarios van con cada comentario)."""
        return [item for item in self.attachments if item.comment_id is None]

    @property
    def type_label(self):
        return TicketType.LABELS[self.request_type]

    @property
    def priority_label(self):
        return Priority.LABELS[self.priority]

    @property
    def status_label(self):
        return TicketStatus.LABELS[self.status]

    @property
    def status_tone(self):
        return TicketStatus.TONE[self.status]

    @property
    def condition_label(self):
        return EquipmentCondition.LABELS[self.equipment_condition]

    def __repr__(self):
        return f"<Ticket {self.folio}>"


class TicketAttachment(db.Model):
    """Evidencia adjunta. El archivo se guarda fuera de la carpeta pública
    con un nombre aleatorio; solo se descarga a través de una ruta que
    revisa permisos."""

    __tablename__ = "ticket_attachments"

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), nullable=False, index=True)
    original_name = db.Column(db.String(255), nullable=False)
    stored_name = db.Column(db.String(64), nullable=False, unique=True)
    content_type = db.Column(db.String(100), nullable=False)
    size_bytes = db.Column(db.Integer, nullable=False)
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    # Si se adjuntó en un comentario (HU-09); vacío si fue al registrar el ticket
    comment_id = db.Column(db.Integer, db.ForeignKey("ticket_comments.id"), index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())

    ticket = db.relationship("Ticket", back_populates="attachments")
    comment = db.relationship("TicketComment", back_populates="attachments")
    uploaded_by = db.relationship("User", lazy="joined")

    @property
    def is_image(self):
        return self.content_type.startswith("image/")

    @property
    def size_label(self):
        size = self.size_bytes
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.0f} KB"
        return f"{size / (1024 * 1024):.1f} MB"


class EventKind:
    CREATED = "registrado"
    ASSIGNED = "asignacion"
    REASSIGNED = "reasignacion"
    CLASSIFIED = "clasificacion"
    STATUS = "estado"
    CONDITION = "condicion"
    DUPLICATE_LINKED = "duplicado_vinculado"
    FOLLOW_UP = "nueva_atencion"   # en el ticket anterior: se abrió otra atención


class TicketEvent(db.Model):
    """Historial del ticket. Solo se agregan eventos; nunca se editan ni
    borran (lo impide además un disparador en PostgreSQL).

    Cada evento guarda el estado y la condición del equipo antes y después,
    así se pueden calcular los tiempos de atención, espera y fuera de
    servicio (HU-08, criterio 5)."""

    __tablename__ = "ticket_events"

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), nullable=False, index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    kind = db.Column(db.String(30), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    reason = db.Column(db.Text)  # motivo o nota escrita por la persona
    from_status = db.Column(db.String(25))
    to_status = db.Column(db.String(25))
    from_condition = db.Column(db.String(20))
    to_condition = db.Column(db.String(20))
    # Valor anterior y nuevo en texto (responsable, prioridad, motivo de espera…)
    from_value = db.Column(db.String(120))
    to_value = db.Column(db.String(120))
    # Persona asignada en este evento: quien fue responsable sigue pudiendo consultar el ticket
    assignee_id = db.Column(db.Integer, db.ForeignKey("users.id"), index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())

    ticket = db.relationship("Ticket", back_populates="events")
    actor = db.relationship("User", foreign_keys=[actor_id], lazy="joined")

    @property
    def to_status_label(self):
        return TicketStatus.LABELS.get(self.to_status)


class TicketComment(db.Model):
    """Comentario de seguimiento (HU-09). El autor y la fecha los pone el
    sistema y no se pueden modificar: no existe ruta para editar ni borrar,
    y la base rechaza cualquier UPDATE o DELETE."""

    __tablename__ = "ticket_comments"
    __table_args__ = (
        db.CheckConstraint(f"kind IN ({_sql_list(CommentKind.ALL)})", name="kind_valid"),
    )

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    kind = db.Column(db.String(20), nullable=False, default=CommentKind.NOTE)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())

    ticket = db.relationship("Ticket", back_populates="comments")
    author = db.relationship("User", lazy="joined")
    attachments = db.relationship(
        "TicketAttachment", back_populates="comment", order_by="TicketAttachment.id", lazy="selectin"
    )

    @property
    def kind_label(self):
        return CommentKind.LABELS[self.kind]


class TicketCost(db.Model):
    """Costo de la atención: refacciones, servicio externo, materiales… (HU-10).
    Como el resto del historial, no se edita ni se borra."""

    __tablename__ = "ticket_costs"
    __table_args__ = (
        db.CheckConstraint("amount > 0 AND amount <= 10000000", name="amount_valid"),
    )

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    concept = db.Column(db.String(160), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)  # pesos mexicanos (MXN)
    provider = db.Column(db.String(120))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())

    ticket = db.relationship("Ticket", back_populates="costs")
    author = db.relationship("User", lazy="joined")


# --- Historial inalterable --------------------------------------------------------
# Un disparador de PostgreSQL rechaza cualquier modificación o borrado de
# eventos, comentarios y evidencias. La misma instrucción está en la migración;
# aquí se repite para que también exista en la base de pruebas (create_all).
IMMUTABLE_FUNCTION = DDL(
    """
    CREATE OR REPLACE FUNCTION historial_inalterable() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION 'El historial del ticket no se puede modificar ni borrar (tabla %%)', TG_TABLE_NAME;
    END;
    $$ LANGUAGE plpgsql
    """
)
IMMUTABLE_TABLES = ("ticket_events", "ticket_comments", "ticket_attachments", "ticket_costs")


def _trigger_ddl(table):
    return DDL(
        f"CREATE TRIGGER {table}_inalterable BEFORE UPDATE OR DELETE ON {table} "
        f"FOR EACH ROW EXECUTE FUNCTION historial_inalterable()"
    )


event.listen(db.Model.metadata, "before_create", IMMUTABLE_FUNCTION.execute_if(dialect="postgresql"))
for _model in (TicketEvent, TicketComment, TicketAttachment, TicketCost):
    event.listen(_model.__table__, "after_create", _trigger_ddl(_model.__tablename__).execute_if(dialect="postgresql"))
