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
    EventKind,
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


def create_ticket(*, actor, data, files, when=None):
    """Registra un ticket con sus evidencias (HU-05).

    Todo se valida antes de guardar. Si algo falla, no queda nada a medias:
    ni el ticket en la base ni archivos en el disco.
    """
    previous = None
    if data.get("previous_folio"):
        # Nueva atención de una falla que reapareció (HU-10, criterio 5)
        from .access import can_view_ticket, normalize_folio

        previous = db.session.execute(
            db.select(Ticket).where(Ticket.folio == normalize_folio(data["previous_folio"]))
        ).scalar_one_or_none()
        if previous is None or not can_view_ticket(actor, previous):
            raise RuleError("No encontramos el ticket anterior.")
        if previous.status not in (TicketStatus.CLOSED, TicketStatus.CLOSED_UNRESOLVED):
            raise RuleError("Solo se abre una nueva atención de un ticket cerrado.")
        if (data.get("equipment_id") or 0) != previous.equipment_id:
            raise RuleError("La nueva atención debe ser del mismo equipo que el ticket anterior.", "equipment_id")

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
    if when is not None:
        ticket.created_at = when
    if previous is not None:
        ticket.previous_ticket_id = previous.id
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
                kind=EventKind.CREATED,
                to_status=TicketStatus.OPEN,
                to_condition=ticket.equipment_condition,
                **({"created_at": when} if when else {}),
                message=f"Registró el ticket con prioridad {Priority.LABELS[ticket.priority].lower()}"
                + (f" y {len(stored)} {'evidencia' if len(stored) == 1 else 'evidencias'}" if stored else "")
                + (f", como nueva atención de {previous.folio}." if previous else "."),
            )
        )
        if previous is not None:
            # El ticket anterior queda cerrado, pero su historial registra la continuación
            db.session.add(
                TicketEvent(
                    ticket_id=previous.id,
                    actor_id=actor.id,
                    kind=EventKind.FOLLOW_UP,
                    to_value=ticket.folio,
                    message=f"La falla reapareció: se abrió la nueva atención {ticket.folio}",
                    **({"created_at": when} if when else {}),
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


# --- Vistas rápidas del listado (Sprint 3) -------------------------------------------
# Cada vista es un filtro listo para usar: "Sin asignar", "Asignados a mí"…
VIEWS = {
    "activos": "Activos",
    "sin_asignar": "Sin asignar",
    "mios": "Asignados a mí",
    "espera": "En espera",
    "por_confirmar": "Por confirmar",
    "cerrados": "Cerrados",
    "todos": "Todos",
}
ACTIVE_STATES = TicketStatus.PENDING + (TicketStatus.RESOLVED,)


def views_for(user):
    """Vistas que tienen sentido para cada persona."""
    from app.auth.permissions import Permission, Role

    keys = ["activos"]
    if user.can(Permission.ASSIGN_TICKETS):
        keys.append("sin_asignar")
    if user.role in (Role.ADMIN, Role.RESPONSIBLE):
        keys.append("mios")
    keys += ["espera", "por_confirmar", "cerrados", "todos"]
    return keys


def apply_view(query, view, user):
    if view == "activos":
        return query.where(Ticket.status.in_(ACTIVE_STATES))
    if view == "sin_asignar":
        return query.where(Ticket.status == TicketStatus.OPEN)
    if view == "mios":
        return query.where(Ticket.assignee_id == user.id, Ticket.status.in_(ACTIVE_STATES))
    if view == "espera":
        return query.where(Ticket.status == TicketStatus.ON_HOLD)
    if view == "por_confirmar":
        return query.where(Ticket.status == TicketStatus.RESOLVED)
    if view == "cerrados":
        return query.where(Ticket.status.in_(TicketStatus.FINAL))
    return query


def count_view(base, view, user):
    query = apply_view(base, view, user).with_only_columns(db.func.count(Ticket.id))
    return db.session.execute(query).scalar_one()


def needs_my_action(user, base, limit=6):
    """Tickets en los que esta persona tiene el siguiente paso, ordenados
    por prioridad: asignar (administrador), atender (responsable) o
    confirmar la solución (solicitante)."""
    from app.auth.permissions import Permission

    conditions = [db.and_(Ticket.assignee_id == user.id,
                          Ticket.status.in_((TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS)))]
    conditions.append(db.and_(Ticket.requester_id == user.id, Ticket.status == TicketStatus.RESOLVED))
    if user.can(Permission.ASSIGN_TICKETS):
        conditions.append(Ticket.status == TicketStatus.OPEN)
    priority_order = db.case(
        {Priority.CRITICAL: 0, Priority.HIGH: 1, Priority.MEDIUM: 2, Priority.LOW: 3}, value=Ticket.priority
    )
    query = base.where(db.or_(*conditions)).order_by(priority_order, Ticket.created_at)
    return db.session.execute(query.limit(limit)).scalars().all()
