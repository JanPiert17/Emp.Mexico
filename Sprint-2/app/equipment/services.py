from sqlalchemy.exc import IntegrityError

from app.common.errors import RuleError, clean_text
from app.extensions import db
from app.models import Area, Equipment, EquipmentCategory, PreventiveUnit


def normalize_code(code):
    return "".join((code or "").split()).upper()


def search_query(*, text=None, area_id=None, category_id=None, status="activos", preventive=None):
    """Consulta de equipos con filtros combinables (todos se aplican a la vez)."""
    query = db.select(Equipment).order_by(Equipment.code)
    if text:
        pattern = f"%{text}%"
        query = query.where(
            db.or_(
                Equipment.code.ilike(pattern),
                Equipment.name.ilike(pattern),
                Equipment.brand.ilike(pattern),
                Equipment.model.ilike(pattern),
                Equipment.serial_number.ilike(pattern),
                Equipment.location.ilike(pattern),
            )
        )
    if area_id:
        query = query.where(Equipment.area_id == area_id)
    if category_id:
        query = query.where(Equipment.category_id == category_id)
    if status == "activos":
        query = query.where(Equipment.is_active.is_(True))
    elif status == "inactivos":
        query = query.where(Equipment.is_active.is_(False))
    if preventive == "si":
        query = query.where(Equipment.preventive_every.is_not(None))
    elif preventive == "no":
        query = query.where(Equipment.preventive_every.is_(None))
    return query


def active_equipment():
    return (
        db.session.execute(
            db.select(Equipment).where(Equipment.is_active.is_(True)).order_by(Equipment.code)
        )
        .scalars()
        .all()
    )


def _check_unique(code, exclude_id=None):
    query = db.select(Equipment.id).where(Equipment.code == code)
    if exclude_id:
        query = query.where(Equipment.id != exclude_id)
    if db.session.execute(query).first():
        raise RuleError("Ya existe un equipo con ese código.", "code")


def _check_catalog(model, item_id, current_id, field, label):
    """Un valor nuevo debe estar activo; el valor que el equipo ya tenía se
    respeta aunque se haya desactivado después (referencia histórica)."""
    item = db.session.get(model, item_id) if item_id else None
    if item is None:
        raise RuleError(f"Selecciona {label}.", field)
    if not item.is_active and item.id != current_id:
        raise RuleError(f"{label.capitalize()} seleccionada está inactiva.", field)
    return item


def _preventive(every, unit, since):
    if not every and not unit:
        return None, None, None
    if not every or unit not in PreventiveUnit.ALL:
        raise RuleError("Indica cada cuánto se hace el mantenimiento preventivo.", "preventive_every")
    if not 1 <= every <= 365:
        raise RuleError("La periodicidad debe estar entre 1 y 365.", "preventive_every")
    return every, unit, since


def _apply(equipment, data, current_area_id=None, current_category_id=None):
    equipment.code = normalize_code(data["code"])
    equipment.name = clean_text(data["name"])
    equipment.category = _check_catalog(
        EquipmentCategory, data["category_id"], current_category_id, "category_id", "una categoría"
    )
    equipment.area = _check_catalog(Area, data["area_id"], current_area_id, "area_id", "un área")
    equipment.brand = clean_text(data.get("brand"))
    equipment.model = clean_text(data.get("model"))
    equipment.serial_number = clean_text(data.get("serial_number"))
    equipment.location = clean_text(data.get("location"))
    equipment.notes = (data.get("notes") or "").strip() or None
    every, unit, since = _preventive(data.get("preventive_every"), data.get("preventive_unit"), data.get("preventive_since"))
    equipment.preventive_every = every
    equipment.preventive_unit = unit
    equipment.preventive_since = since


def _commit():
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise RuleError("Ya existe un equipo con ese código.", "code") from error


def create_equipment(data):
    _check_unique(normalize_code(data["code"]))
    equipment = Equipment(is_active=True)
    _apply(equipment, data)
    db.session.add(equipment)
    _commit()
    return equipment


def update_equipment(equipment, data):
    _check_unique(normalize_code(data["code"]), exclude_id=equipment.id)
    with db.session.no_autoflush:
        _apply(equipment, data, equipment.area_id, equipment.category_id)
    _commit()
    return equipment


def set_active(equipment, active):
    equipment.is_active = active
    _commit()
    return equipment
