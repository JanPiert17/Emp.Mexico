from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import current_app

from app.common.errors import RuleError, clean_text
from app.extensions import db
from app.models import (
    Equipment,
    EquipmentCondition,
    Priority,
    Ticket,
    TicketAttachment,
    TicketEvent,
    TicketStatus,
    TicketType,
)

from . import evidence


def _local_now():
    return datetime.now(ZoneInfo(current_app.config["APP_TIMEZONE"]))


def build_folio(ticket_id, when):
    """Folio legible: MT-2026-00042. El consecutivo es el id interno, que
    PostgreSQL garantiza único aunque dos personas guarden a la vez."""
    return f"MT-{when.year}-{ticket_id:05d}"


def create_ticket(*, actor, data, files):
    """Registra un ticket con sus evidencias (HU-05).

    Todo se valida antes de guardar. Si algo falla, no queda nada a medias:
    ni el ticket en la base ni archivos en el disco.
    """
    equipment = db.session.get(Equipment, data.get("equipment_id") or 0)
    if equipment is None or not equipment.is_active:
        raise RuleError("Selecciona un equipo activo.", "equipment_id")
    if data.get("request_type") not in TicketType.ALL:
        raise RuleError("Selecciona el tipo de solicitud.", "request_type")
    if data.get("priority") not in Priority.ALL:
        raise RuleError("Selecciona la prioridad.", "priority")
    if data.get("equipment_condition") not in EquipmentCondition.ALL:
        raise RuleError("Indica cómo está el equipo.", "equipment_condition")

    now = _local_now()
    detected_at = data.get("detected_at")
    if detected_at is not None:
        if detected_at.tzinfo is None:
            detected_at = detected_at.replace(tzinfo=now.tzinfo)
        if detected_at > now:
            raise RuleError("La fecha de detección no puede ser futura.", "detected_at")

    checked = evidence.validate_files(evidence.selected_files(files))

    ticket = Ticket(
        title=clean_text(data["title"]),
        description=data["description"].strip(),
        request_type=data["request_type"],
        priority=data["priority"],
        status=TicketStatus.OPEN,
        equipment_condition=data["equipment_condition"],
        equipment=equipment,
        area_id=equipment.area_id,
        requester_id=actor.id,
        detected_by=clean_text(data["detected_by"]),
        detected_at=detected_at,
    )
    db.session.add(ticket)

    stored, paths = evidence.store(checked)
    try:
        db.session.flush()  # obtiene el id para armar el folio
        ticket.folio = build_folio(ticket.id, now)
        for item in stored:
            db.session.add(TicketAttachment(ticket=ticket, uploaded_by_id=actor.id, **item))
        db.session.add(
            TicketEvent(
                ticket=ticket,
                actor_id=actor.id,
                kind="registrado",
                message=f"Ticket registrado con prioridad {Priority.LABELS[ticket.priority].lower()}"
                + (f" y {len(stored)} {'evidencia' if len(stored) == 1 else 'evidencias'}." if stored else "."),
            )
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        evidence.remove(paths)
        raise

    return ticket


def apply_filters(query, filters):
    """Filtros combinables del listado (HU-06, criterio 3). Todos los que
    tengan valor se aplican a la vez."""
    text = filters.get("q")
    if text:
        pattern = f"%{text}%"
        query = query.where(db.or_(Ticket.folio.ilike(pattern), Ticket.title.ilike(pattern)))
    if filters.get("equipo"):
        query = query.where(Ticket.equipment_id == filters["equipo"])
    if filters.get("solicitante"):
        query = query.where(Ticket.requester_id == filters["solicitante"])
    if filters.get("responsable") == "sin":
        query = query.where(Ticket.assignee_id.is_(None))
    elif filters.get("responsable"):
        query = query.where(Ticket.assignee_id == filters["responsable"])
    if filters.get("area"):
        query = query.where(Ticket.area_id == filters["area"])
    if filters.get("prioridad") in Priority.ALL:
        query = query.where(Ticket.priority == filters["prioridad"])
    if filters.get("estado") in TicketStatus.ALL:
        query = query.where(Ticket.status == filters["estado"])
    if filters.get("tipo") in TicketType.ALL:
        query = query.where(Ticket.request_type == filters["tipo"])
    return query
