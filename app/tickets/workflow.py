"""Atención y seguimiento de tickets (Sprints 3 y 4).

- HU-07: clasificar, asignar y reasignar.
- HU-08: cambiar de estado solo con transiciones válidas.
- HU-09: comentarios con evidencias.
- HU-10: solución, cierre sin solución con lo que se intentó, costos.
- Cálculo de tiempos de atención, espera y fuera de servicio.

Todas las reglas están aquí, separadas de las pantallas. Si una regla no se
cumple se lanza RuleError y el ticket no se modifica.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from app.auth.permissions import Permission, Role
from app.common.errors import RuleError
from app.extensions import db
from app.models import (
    CommentKind,
    EquipmentCondition,
    EventKind,
    Priority,
    Ticket,
    TicketAttachment,
    TicketComment,
    TicketCost,
    TicketEvent,
    TicketStatus,
    TicketType,
    User,
    WaitReason,
)

from . import evidence
from .access import can_view_ticket, normalize_folio

S = TicketStatus
MIN_REASON = 10  # caracteres mínimos de un motivo


# --- Quién participa en un ticket -------------------------------------------------
ADMIN = "administrador"
ASSIGNEE = "responsable"
REQUESTER = "solicitante"


def roles_in_ticket(user, ticket):
    """Papel de la persona en este ticket. Una misma persona puede tener
    varios (por ejemplo, el administrador que además lo reportó)."""
    roles = set()
    if user.can(Permission.ASSIGN_TICKETS):
        roles.add(ADMIN)
    if ticket.assignee_id == user.id:
        roles.add(ASSIGNEE)
    if ticket.requester_id == user.id:
        roles.add(REQUESTER)
    return roles


# --- Transiciones de estado (HU-08) ---------------------------------------------------
@dataclass(frozen=True)
class Transition:
    to: str
    label: str            # texto del botón
    actors: frozenset     # quién puede hacerla
    needs_reason: bool = False
    reason_label: str = "Motivo"
    style: str = ""       # "primary" o "danger" para el botón
    needs_attempts: bool = False  # cierre sin solución: también pide qué se intentó


def _t(to, label, actors, **extra):
    return Transition(to=to, label=label, actors=frozenset(actors), **extra)


# El paso de "Abierto" a "Asignado" ocurre al asignar un responsable (HU-07).
TRANSITIONS = {
    S.OPEN: [
        _t(S.CANCELLED, "Cancelar ticket", {ADMIN, REQUESTER}, needs_reason=True, reason_label="Justificación", style="danger"),
        _t(S.DUPLICATE, "Marcar como duplicado", {ADMIN}, needs_reason=True),
    ],
    S.ASSIGNED: [
        _t(S.IN_PROGRESS, "Iniciar atención", {ADMIN, ASSIGNEE}, style="primary"),
        _t(S.ON_HOLD, "Poner en espera", {ADMIN, ASSIGNEE}, needs_reason=True),
        _t(S.DUPLICATE, "Marcar como duplicado", {ADMIN, ASSIGNEE}, needs_reason=True),
        _t(S.CANCELLED, "Cancelar ticket", {ADMIN, REQUESTER}, needs_reason=True, reason_label="Justificación", style="danger"),
    ],
    S.IN_PROGRESS: [
        _t(S.RESOLVED, "Marcar como resuelto", {ADMIN, ASSIGNEE}, needs_reason=True,
           reason_label="Solución aplicada", style="primary"),
        _t(S.ON_HOLD, "Poner en espera", {ADMIN, ASSIGNEE}, needs_reason=True),
        _t(S.CLOSED_UNRESOLVED, "Cerrar sin solución", {ADMIN, ASSIGNEE}, needs_reason=True,
           reason_label="Justificación", needs_attempts=True, style="danger"),
    ],
    S.ON_HOLD: [
        _t(S.IN_PROGRESS, "Reanudar atención", {ADMIN, ASSIGNEE}, style="primary"),
        _t(S.CLOSED_UNRESOLVED, "Cerrar sin solución", {ADMIN, ASSIGNEE}, needs_reason=True,
           reason_label="Justificación", needs_attempts=True, style="danger"),
        _t(S.CANCELLED, "Cancelar ticket", {ADMIN}, needs_reason=True, reason_label="Justificación", style="danger"),
    ],
    S.RESOLVED: [
        _t(S.CLOSED, "Confirmar y cerrar", {ADMIN, REQUESTER}, style="primary"),
        _t(S.IN_PROGRESS, "Reabrir", {ADMIN, ASSIGNEE, REQUESTER}, needs_reason=True,
           reason_label="Por qué se reabre"),
    ],
}


def find_transition(from_status, to_status):
    for transition in TRANSITIONS.get(from_status, []):
        if transition.to == to_status:
            return transition
    return None


def available_transitions(user, ticket):
    """Transiciones que esta persona puede hacer ahora (para mostrar botones)."""
    roles = roles_in_ticket(user, ticket)
    return [t for t in TRANSITIONS.get(ticket.status, []) if roles & t.actors]


def _clean_reason(text):
    return "\n".join(line.rstrip() for line in (text or "").strip().splitlines()) or None


def _require_reason(reason, label="motivo"):
    if not reason or len(reason) < MIN_REASON:
        raise RuleError(f"Escribe el {label.lower()} (al menos {MIN_REASON} caracteres).", "reason")


def _now(when=None):
    return when or datetime.now(timezone.utc)


def _lock(ticket):
    """Bloquea la fila del ticket mientras se modifica, para que dos
    personas no lo cambien al mismo tiempo."""
    db.session.execute(db.select(Ticket.id).where(Ticket.id == ticket.id).with_for_update())
    db.session.refresh(ticket)


def _check_expected_status(ticket, expected):
    if expected and expected != ticket.status:
        raise RuleError(
            "Alguien más actualizó el ticket mientras lo veías. Revisa su estado actual e inténtalo de nuevo."
        )


def change_status(actor, ticket, *, to_status, reason=None, wait_reason=None, duplicate_folio=None,
                  condition=None, expected_status=None, attempts=None, when=None):
    """Mueve el ticket a otro estado si la transición es válida (HU-08)."""
    _lock(ticket)
    _check_expected_status(ticket, expected_status)
    transition = find_transition(ticket.status, to_status)
    if transition is None:
        target = TicketStatus.LABELS.get(to_status, to_status)
        raise RuleError(f"No se puede pasar de «{ticket.status_label}» a «{target}».")
    if not roles_in_ticket(actor, ticket) & transition.actors:
        raise RuleError("No tienes permiso para hacer este cambio en el ticket.")

    reason = _clean_reason(reason)
    if transition.needs_reason:
        _require_reason(reason, transition.reason_label)
    attempts = _clean_reason(attempts)
    if transition.needs_attempts:
        if not attempts or len(attempts) < MIN_REASON:
            raise RuleError(f"Describe qué se intentó (al menos {MIN_REASON} caracteres).", "attempts")

    now = _now(when)
    event = TicketEvent(
        ticket_id=ticket.id, actor_id=actor.id, kind=EventKind.STATUS, reason=reason,
        from_status=ticket.status, to_status=to_status, created_at=now,
        message=f"Cambió el estado a «{TicketStatus.LABELS[to_status]}»",
    )

    if to_status == S.ON_HOLD:
        if wait_reason not in WaitReason.ALL:
            raise RuleError("Indica por qué queda en espera.", "wait_reason")
        ticket.wait_reason = wait_reason
        event.to_value = WaitReason.LABELS[wait_reason]
        event.message = f"Puso el ticket en espera: {WaitReason.LABELS[wait_reason].lower()}"
    else:
        ticket.wait_reason = None

    if to_status == S.DUPLICATE:
        main = _find_main_ticket(actor, ticket, duplicate_folio)
        ticket.duplicate_of = main
        event.to_value = main.folio
        event.message = f"Marcó el ticket como duplicado de {main.folio}"
        db.session.add(TicketEvent(
            ticket_id=main.id, actor_id=actor.id, kind=EventKind.DUPLICATE_LINKED, created_at=now,
            from_value=ticket.folio, message=f"Se vinculó {ticket.folio} como duplicado de este ticket",
        ))

    if to_status in (S.RESOLVED, S.CLOSED_UNRESOLVED, S.CANCELLED, S.DUPLICATE):
        ticket.closure_note = reason
    if to_status == S.CLOSED_UNRESOLVED:
        ticket.attempts_note = attempts
        event.reason = f"{reason}\n\nLo que se intentó: {attempts}"
    elif to_status == S.IN_PROGRESS and ticket.status == S.RESOLVED:
        ticket.closure_note = None  # se reabrió: la solución anterior queda en el historial
        event.message = "Reabrió el ticket"

    if to_status in TicketStatus.FINAL:
        ticket.closed_at = now

    if condition and condition != ticket.equipment_condition:
        if condition not in EquipmentCondition.ALL:
            raise RuleError("Selecciona un estado del equipo válido.", "condition")
        event.from_condition, event.to_condition = ticket.equipment_condition, condition
        ticket.equipment_condition = condition

    ticket.status = to_status
    db.session.add(event)
    db.session.commit()
    return ticket


def _find_main_ticket(actor, ticket, folio):
    folio = normalize_folio(folio)
    if not folio:
        raise RuleError("Escribe el folio del ticket que continuará la atención.", "duplicate_folio")
    main = db.session.execute(db.select(Ticket).where(Ticket.folio == folio)).scalar_one_or_none()
    if main is None or not can_view_ticket(actor, main):
        raise RuleError(f"No encontramos el ticket {folio}.", "duplicate_folio")
    if main.id == ticket.id:
        raise RuleError("Un ticket no puede ser duplicado de sí mismo.", "duplicate_folio")
    if main.status in (S.CANCELLED, S.DUPLICATE):
        raise RuleError(f"{main.folio} está {main.status_label.lower()}; elige el ticket que sigue activo.",
                        "duplicate_folio")
    return main


def change_condition(actor, ticket, *, condition, reason=None, when=None):
    """Actualiza cómo está el equipo sin cambiar el estado del ticket
    (por ejemplo, queda funcionando con limitaciones mientras se espera una pieza)."""
    _lock(ticket)
    if ticket.is_final:
        raise RuleError("El ticket ya está cerrado.")
    if not roles_in_ticket(actor, ticket) & {ADMIN, ASSIGNEE}:
        raise RuleError("Solo el responsable o el administrador pueden actualizar el estado del equipo.")
    if condition not in EquipmentCondition.ALL:
        raise RuleError("Selecciona un estado del equipo válido.", "condition")
    if condition == ticket.equipment_condition:
        raise RuleError("El equipo ya tiene ese estado.", "condition")
    db.session.add(TicketEvent(
        ticket_id=ticket.id, actor_id=actor.id, kind=EventKind.CONDITION, reason=_clean_reason(reason),
        from_condition=ticket.equipment_condition, to_condition=condition, created_at=_now(when),
        message=f"Actualizó el estado del equipo a «{EquipmentCondition.LABELS[condition]}»",
    ))
    ticket.equipment_condition = condition
    db.session.commit()
    return ticket


# --- Clasificación y asignación (HU-07) -----------------------------------------------
ASSIGNABLE_STATES = (S.OPEN, S.ASSIGNED, S.IN_PROGRESS, S.ON_HOLD)


def assignable_users():
    """Pueden ser responsables las cuentas activas de responsables y administradores."""
    return db.session.execute(
        db.select(User)
        .where(User.is_active.is_(True), User.role.in_((Role.RESPONSIBLE, Role.ADMIN)))
        .order_by(User.full_name)
    ).scalars().all()


def can_assign(user, ticket):
    return user.can(Permission.ASSIGN_TICKETS) and ticket.status in ASSIGNABLE_STATES


def assign(actor, ticket, *, assignee_id, reason=None, expected_status=None, when=None):
    _lock(ticket)
    _check_expected_status(ticket, expected_status)
    if not actor.can(Permission.ASSIGN_TICKETS):
        raise RuleError("No tienes permiso para asignar tickets.")
    if ticket.status not in ASSIGNABLE_STATES:
        raise RuleError(f"Un ticket «{ticket.status_label.lower()}» ya no se puede asignar.")

    assignee = db.session.get(User, assignee_id or 0)
    if assignee is None or not assignee.is_active or assignee.role not in (Role.RESPONSIBLE, Role.ADMIN):
        raise RuleError("Elige un responsable activo.", "assignee_id")
    if assignee.id == ticket.assignee_id:
        raise RuleError(f"{assignee.full_name} ya es el responsable de este ticket.", "assignee_id")

    reason = _clean_reason(reason)
    previous = ticket.assignee
    if previous is not None:
        _require_reason(reason, "motivo de la reasignación")  # HU-07, criterio 3

    event = TicketEvent(
        ticket_id=ticket.id, actor_id=actor.id, reason=reason, created_at=_now(when),
        kind=EventKind.REASSIGNED if previous else EventKind.ASSIGNED,
        from_value=previous.full_name if previous else None, to_value=assignee.full_name,
        assignee_id=assignee.id,
        message=(f"Reasignó el ticket de {previous.full_name} a {assignee.full_name}" if previous
                 else f"Asignó el ticket a {assignee.full_name}"),
    )
    if ticket.status == S.OPEN:
        event.from_status, event.to_status = S.OPEN, S.ASSIGNED
        ticket.status = S.ASSIGNED
    ticket.assignee = assignee
    db.session.add(event)
    db.session.commit()
    return ticket


def classify(actor, ticket, *, request_type, priority, reason=None, when=None):
    """Revisa el tipo y la prioridad que puso el solicitante."""
    _lock(ticket)
    if not actor.can(Permission.ASSIGN_TICKETS):
        raise RuleError("No tienes permiso para clasificar tickets.")
    if ticket.is_final:
        raise RuleError("El ticket ya está cerrado.")
    if request_type not in TicketType.ALL:
        raise RuleError("Selecciona el tipo de solicitud.", "request_type")
    if priority not in Priority.ALL:
        raise RuleError("Selecciona la prioridad.", "priority")

    changes = []
    old, new = [], []
    if request_type != ticket.request_type:
        changes.append(f"tipo {TicketType.LABELS[ticket.request_type].lower()} → {TicketType.LABELS[request_type].lower()}")
        old.append(TicketType.LABELS[ticket.request_type])
        new.append(TicketType.LABELS[request_type])
    if priority != ticket.priority:
        changes.append(f"prioridad {Priority.LABELS[ticket.priority].lower()} → {Priority.LABELS[priority].lower()}")
        old.append(Priority.LABELS[ticket.priority])
        new.append(Priority.LABELS[priority])
    if not changes:
        raise RuleError("No cambiaste el tipo ni la prioridad.")

    db.session.add(TicketEvent(
        ticket_id=ticket.id, actor_id=actor.id, kind=EventKind.CLASSIFIED, reason=_clean_reason(reason),
        from_value=", ".join(old), to_value=", ".join(new), created_at=_now(when),
        message="Clasificó el ticket: " + "; ".join(changes),
    ))
    ticket.request_type, ticket.priority = request_type, priority
    db.session.commit()
    return ticket


# --- Comentarios (HU-09) -----------------------------------------------------------------
def can_comment(user, ticket):
    """Comentan el solicitante, el responsable actual y el administrador,
    mientras el ticket no esté cerrado."""
    return not ticket.is_final and bool(roles_in_ticket(user, ticket))


def add_comment(actor, ticket, *, kind, body, files, when=None):
    if not can_comment(actor, ticket):
        if ticket.is_final:
            raise RuleError("El ticket ya está cerrado; ya no admite comentarios.")
        raise RuleError("Solo los participantes del ticket pueden comentar.")
    if kind not in CommentKind.ALL:
        raise RuleError("Selecciona el tipo de comentario.", "kind")
    body = _clean_reason(body)
    if not body or len(body) < 3:
        raise RuleError("Escribe el comentario.", "body")
    if len(body) > 4000:
        raise RuleError("El comentario no puede superar 4000 caracteres.", "body")

    checked = evidence.validate_files(evidence.selected_files(files))
    stored, paths = evidence.store(checked)
    try:
        comment = TicketComment(ticket=ticket, author_id=actor.id, kind=kind, body=body, created_at=_now(when))
        db.session.add(comment)
        for item in stored:
            db.session.add(TicketAttachment(ticket=ticket, comment=comment, uploaded_by_id=actor.id, **item))
        db.session.commit()
    except Exception:
        db.session.rollback()
        evidence.remove(paths)
        raise
    return comment


# --- Costos (HU-10) -------------------------------------------------------------------
MAX_COST = Decimal("10000000")


def can_add_cost(user, ticket):
    return not ticket.is_final and bool(roles_in_ticket(user, ticket) & {ADMIN, ASSIGNEE})


def parse_amount(raw):
    """Acepta «1500», «1,500.50» o «$1 500». Devuelve Decimal con 2 decimales."""
    text = str(raw or "").replace("$", "").replace(" ", "").replace(",", "")
    try:
        amount = Decimal(text).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise RuleError("Escribe el monto en pesos, por ejemplo 1500.50.", "amount") from None
    if amount <= 0 or amount > MAX_COST:
        raise RuleError("El monto debe ser mayor que cero y menor a 10 millones.", "amount")
    return amount


def add_cost(actor, ticket, *, concept, amount, provider=None, when=None):
    """Registra un costo de la atención: refacciones, servicio externo, materiales…"""
    if not can_add_cost(actor, ticket):
        if ticket.is_final:
            raise RuleError("El ticket ya está cerrado.")
        raise RuleError("Solo el responsable o el administrador pueden registrar costos.")
    concept = " ".join((concept or "").split())
    if len(concept) < 3:
        raise RuleError("Escribe en qué se gastó (al menos 3 caracteres).", "concept")
    if len(concept) > 160:
        raise RuleError("El concepto no puede superar 160 caracteres.", "concept")
    cost = TicketCost(ticket_id=ticket.id, author_id=actor.id, concept=concept, amount=parse_amount(amount),
                      provider=" ".join((provider or "").split())[:120] or None, created_at=_now(when))
    db.session.add(cost)
    db.session.commit()
    return cost


# --- Seguimiento cronológico ------------------------------------------------------------
def timeline(ticket):
    """Eventos, comentarios y costos mezclados en orden cronológico (HU-09 y HU-11)."""
    order = {"event": 0, "cost": 1, "comment": 2}
    items = [("event", e.created_at, e.id, e) for e in ticket.events]
    items += [("comment", c.created_at, c.id, c) for c in ticket.comments]
    items += [("cost", c.created_at, c.id, c) for c in ticket.costs]
    items.sort(key=lambda item: (item[1], order[item[0]], item[2]))
    return [(kind, obj) for kind, _, _, obj in items]


# --- Nueva atención relacionada (HU-10, criterio 5) ------------------------------------
REOPENABLE_BY_NEW_TICKET = (S.CLOSED, S.CLOSED_UNRESOLVED)


def can_follow_up(user, ticket):
    """Si la falla reapareció en un ticket ya cerrado, se abre una nueva atención
    relacionada. La puede crear cualquiera que pueda consultar el ticket."""
    return ticket.status in REOPENABLE_BY_NEW_TICKET and user.can(Permission.CREATE_TICKETS)


# --- Tiempos (HU-08, criterio 5) ---------------------------------------------------------
def _aware(value):
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def time_summary(ticket, now=None):
    """Calcula cuánto tiempo pasó el ticket en cada estado y cuánto tiempo
    estuvo el equipo fuera de servicio.

    Se cuenta en tiempo de calendario, a partir de los cambios guardados en el
    historial. Si el ticket sigue abierto, el último periodo llega hasta ahora.
    """
    now = _aware(now) or datetime.now(timezone.utc)
    created = _aware(ticket.created_at)
    end = _aware(ticket.closed_at) or now
    events = sorted(ticket.events, key=lambda e: (_aware(e.created_at), e.id))

    # Periodos por estado
    by_status = {status: 0.0 for status in TicketStatus.ALL}
    wait_by_reason = {}
    segments = []
    current, since, wait_label = S.OPEN, created, None
    for item in events:
        if item.to_status and item.kind != EventKind.CREATED:
            at = max(_aware(item.created_at), since)
            seconds = (at - since).total_seconds()
            by_status[current] += seconds
            if current == S.ON_HOLD and wait_label:
                wait_by_reason[wait_label] = wait_by_reason.get(wait_label, 0) + seconds
            segments.append((current, since, at))
            current, since = item.to_status, at
            wait_label = item.to_value if item.to_status == S.ON_HOLD else None
    if current not in TicketStatus.FINAL:
        seconds = max((end - since).total_seconds(), 0)
        by_status[current] += seconds
        if current == S.ON_HOLD and wait_label:
            wait_by_reason[wait_label] = wait_by_reason.get(wait_label, 0) + seconds
        segments.append((current, since, end))

    # Periodos por condición del equipo. Si se indicó cuándo se detectó la
    # falla, el tiempo fuera de servicio empieza desde ese momento.
    first_condition = next((e.to_condition for e in events if e.kind == EventKind.CREATED and e.to_condition),
                           None) or _initial_condition(ticket, events)
    start = min(_aware(ticket.detected_at) or created, created)
    by_condition = {condition: 0.0 for condition in EquipmentCondition.ALL}
    condition, since = first_condition, start
    for item in events:
        if item.to_condition and item.kind != EventKind.CREATED:
            at = max(_aware(item.created_at), since)
            by_condition[condition] += (at - since).total_seconds()
            condition, since = item.to_condition, at
    by_condition[condition] += max((end - since).total_seconds(), 0)

    total = max((end - created).total_seconds(), 0)
    bar = [
        {"status": status, "label": TicketStatus.LABELS[status], "tone": TicketStatus.TONE[status],
         "share": (seg_end - seg_start).total_seconds() / total * 100 if total else 0}
        for status, seg_start, seg_end in segments if (seg_end - seg_start).total_seconds() > 0
    ]
    return {
        "total": total,
        "unassigned": by_status[S.OPEN],
        "attention": by_status[S.IN_PROGRESS],
        "waiting": by_status[S.ON_HOLD],
        "waiting_by_reason": wait_by_reason,
        "assigned_idle": by_status[S.ASSIGNED],
        "resolved_pending": by_status[S.RESOLVED],
        "out_of_service": by_condition[EquipmentCondition.DOWN],
        "limited": by_condition[EquipmentCondition.LIMITED],
        "is_open": ticket.closed_at is None,
        "bar": bar,
    }


def _initial_condition(ticket, events):
    """Condición con la que se registró el ticket: la primera condición
    'anterior' del historial o, si nunca cambió, la actual."""
    for item in events:
        if item.from_condition:
            return item.from_condition
    return ticket.equipment_condition


def format_duration(seconds):
    """3 d 4 h · 2 h 15 min · 12 min · menos de 1 min"""
    seconds = int(seconds or 0)
    if seconds < 60:
        return "menos de 1 min" if seconds else "—"
    minutes = seconds // 60
    days, minutes = divmod(minutes, 60 * 24)
    hours, minutes = divmod(minutes, 60)
    if days:
        return f"{days} d {hours} h" if hours else f"{days} d"
    if hours:
        return f"{hours} h {minutes} min" if minutes else f"{hours} h"
    return f"{minutes} min"
