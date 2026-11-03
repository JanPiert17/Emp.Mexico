"""Catálogos básicos (HU-04): áreas y categorías de equipo.

Los registros no se borran: se desactivan. Así un ticket o equipo antiguo
conserva su referencia aunque el valor ya no se use (criterio 3 de HU-04).
"""

from app.extensions import db


class CatalogMixin:
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    description = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, server_default=db.func.now())
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, server_default=db.func.now(), onupdate=db.func.now()
    )

    @property
    def display_name(self):
        return self.name if self.is_active else f"{self.name} (inactivo)"

    def __repr__(self):
        return f"<{type(self).__name__} {self.name}>"


class Area(CatalogMixin, db.Model):
    __tablename__ = "areas"
    __table_args__ = (db.Index("uq_areas_name_lower", db.func.lower(db.text("name")), unique=True),)


class EquipmentCategory(CatalogMixin, db.Model):
    __tablename__ = "equipment_categories"
    __table_args__ = (
        db.Index("uq_equipment_categories_name_lower", db.func.lower(db.text("name")), unique=True),
    )
