from app.extensions import db


class PreventiveUnit:
    DAYS = "dias"
    WEEKS = "semanas"
    MONTHS = "meses"

    ALL = (DAYS, WEEKS, MONTHS)
    LABELS = {DAYS: "días", WEEKS: "semanas", MONTHS: "meses"}
    SINGULAR = {DAYS: "día", WEEKS: "semana", MONTHS: "mes"}


class Equipment(db.Model):
    """Equipo, herramienta o máquina que puede recibir mantenimiento (HU-04)."""

    __tablename__ = "equipment"
    __table_args__ = (
        db.CheckConstraint(
            "(preventive_every IS NULL AND preventive_unit IS NULL) OR "
            "(preventive_every BETWEEN 1 AND 365 AND preventive_unit IN ('dias', 'semanas', 'meses'))",
            name="preventive_valid",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    # Código interno del inventario. Se guarda en mayúsculas y no se repite.
    code = db.Column(db.String(30), nullable=False, unique=True, index=True)
    name = db.Column(db.String(120), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("equipment_categories.id"), nullable=False, index=True)
    area_id = db.Column(db.Integer, db.ForeignKey("areas.id"), nullable=False, index=True)
    brand = db.Column(db.String(80))
    model = db.Column(db.String(80))
    serial_number = db.Column(db.String(80))
    location = db.Column(db.String(120))
    notes = db.Column(db.Text)

    # Periodicidad preventiva: "cada N días/semanas/meses" a partir de una fecha base
    preventive_every = db.Column(db.SmallInteger)
    preventive_unit = db.Column(db.String(10))
    preventive_since = db.Column(db.Date)

    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=db.func.now(), onupdate=db.func.now()
    )

    category = db.relationship("EquipmentCategory", lazy="joined")
    area = db.relationship("Area", lazy="joined")

    @property
    def has_preventive(self):
        return self.preventive_every is not None

    @property
    def preventive_label(self):
        if not self.has_preventive:
            return None
        if self.preventive_every == 1:
            return f"Cada {PreventiveUnit.SINGULAR[self.preventive_unit]}"
        return f"Cada {self.preventive_every} {PreventiveUnit.LABELS[self.preventive_unit]}"

    @property
    def display_name(self):
        label = f"{self.code} · {self.name}"
        return label if self.is_active else f"{label} (inactivo)"

    def __repr__(self):
        return f"<Equipment {self.code}>"
