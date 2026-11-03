"""Tickets de mantenimiento (HU-05 y HU-06)."""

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
    """Estados del ciclo de atención. En el Sprint 2 todo ticket nace ABIERTO;
    las transiciones se implementan en el sprint de atención."""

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
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())

    ticket = db.relationship("Ticket", back_populates="attachments")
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


class TicketEvent(db.Model):
    """Historial del ticket. Solo se agregan eventos; nunca se editan ni borran."""

    __tablename__ = "ticket_events"

    id = db.Column(db.Integer, primary_key=True)
    ticket_id = db.Column(db.Integer, db.ForeignKey("tickets.id"), nullable=False, index=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    kind = db.Column(db.String(30), nullable=False)
    message = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())

    ticket = db.relationship("Ticket", back_populates="events")
    actor = db.relationship("User", lazy="joined")
