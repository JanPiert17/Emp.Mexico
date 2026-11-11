"""Quién puede ver cada ticket (HU-02 y HU-06).

- Administrador: todos los tickets.
- Responsable y solicitante: los que reportaron, los que tienen asignados y
  los que tuvieron asignados antes (pueden consultarlos, pero ya no actuar).

Toda consulta de tickets pasa por aquí, así la regla se cumple igual en el
listado, el detalle, la búsqueda por folio y la descarga de evidencias.
"""

from flask import abort

from app.auth.permissions import Permission
from app.extensions import db
from app.models import Ticket, TicketEvent


def visible_tickets_query(user):
    query = db.select(Ticket)
    if user.can(Permission.VIEW_ALL_TICKETS):
        return query
    was_assigned = (
        db.select(TicketEvent.id)
        .where(TicketEvent.ticket_id == Ticket.id, TicketEvent.assignee_id == user.id)
        .exists()
    )
    return query.where(db.or_(Ticket.requester_id == user.id, Ticket.assignee_id == user.id, was_assigned))


def can_view_ticket(user, ticket):
    if user.can(Permission.VIEW_ALL_TICKETS):
        return True
    if user.id in (ticket.requester_id, ticket.assignee_id):
        return True
    return any(event.assignee_id == user.id for event in ticket.events)


def normalize_folio(folio):
    return "".join((folio or "").split()).upper()


def get_visible_ticket_or_404(user, folio):
    """Devuelve 404 tanto si el folio no existe como si no hay permiso,
    para no revelar qué folios existen."""
    ticket = db.session.execute(
        db.select(Ticket).where(Ticket.folio == normalize_folio(folio))
    ).scalar_one_or_none()
    if ticket is None or not can_view_ticket(user, ticket):
        abort(404)
    return ticket
