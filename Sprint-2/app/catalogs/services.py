from sqlalchemy.exc import IntegrityError

from app.common.errors import RuleError, clean_text
from app.extensions import db
from app.models import Area, Equipment, EquipmentCategory


class CatalogKind:
    """Describe cada catálogo para reutilizar las mismas pantallas."""

    def __init__(self, slug, model, title, singular, article, usage_column):
        self.slug = slug
        self.model = model
        self.title = title
        self.singular = singular
        self.article = article  # «un área», «una categoría»
        self.usage_column = usage_column  # columna de Equipment que lo referencia


CATALOGS = {
    "areas": CatalogKind("areas", Area, "Áreas", "área", "un", Equipment.area_id),
    "categorias": CatalogKind("categorias", EquipmentCategory, "Categorías de equipo", "categoría", "una", Equipment.category_id),
}


def get_kind(slug):
    return CATALOGS.get(slug)


def list_items(kind):
    usage = (
        db.select(kind.usage_column.label("item_id"), db.func.count(Equipment.id).label("total"))
        .group_by(kind.usage_column)
        .subquery()
    )
    rows = db.session.execute(
        db.select(kind.model, db.func.coalesce(usage.c.total, 0))
        .outerjoin(usage, usage.c.item_id == kind.model.id)
        .order_by(kind.model.is_active.desc(), kind.model.name)
    ).all()
    return [(item, total) for item, total in rows]


def active_items(model):
    return db.session.execute(db.select(model).where(model.is_active.is_(True)).order_by(model.name)).scalars().all()


def _check_unique(kind, name, exclude_id=None):
    query = db.select(kind.model.id).where(db.func.lower(kind.model.name) == name.lower())
    if exclude_id:
        query = query.where(kind.model.id != exclude_id)
    if db.session.execute(query).first():
        raise RuleError(f"Ya existe {kind.article} {kind.singular} con ese nombre.", "name")


def _commit(kind):
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise RuleError(f"Ya existe {kind.article} {kind.singular} con ese nombre.", "name") from error


def create_item(kind, *, name, description):
    name = clean_text(name)
    _check_unique(kind, name)
    item = kind.model(name=name, description=clean_text(description), is_active=True)
    db.session.add(item)
    _commit(kind)
    return item


def update_item(kind, item, *, name, description):
    name = clean_text(name)
    _check_unique(kind, name, exclude_id=item.id)
    item.name = name
    item.description = clean_text(description)
    _commit(kind)
    return item


def set_active(kind, item, active):
    """Activa o desactiva. Nunca se borra: los equipos y tickets que ya usan
    el valor lo siguen mostrando como referencia histórica."""
    item.is_active = active
    _commit(kind)
    return item
