from flask import Blueprint, render_template
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Ticket, TicketStatus
from app.tickets.access import visible_tickets_query

main_bp = Blueprint("main", __name__)

OPEN_STATES = (TicketStatus.OPEN, TicketStatus.ASSIGNED, TicketStatus.IN_PROGRESS, TicketStatus.ON_HOLD)


@main_bp.get("/")
@login_required
def index():
    base = visible_tickets_query(current_user)
    recent = db.session.execute(base.order_by(Ticket.created_at.desc()).limit(6)).scalars().all()
    pending = db.session.execute(
        base.with_only_columns(db.func.count(Ticket.id)).where(Ticket.status.in_(OPEN_STATES))
    ).scalar_one()
    return render_template("main/index.html", recent=recent, pending=pending)
