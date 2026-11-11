from flask import Blueprint, render_template
from flask_login import current_user, login_required

from app.auth.permissions import Role
from app.extensions import db
from app.models import Ticket
from app.tickets import services
from app.tickets.access import visible_tickets_query

main_bp = Blueprint("main", __name__)

# Indicadores del inicio según el rol (cada uno abre su vista en el listado)
TILES = {
    Role.ADMIN: ["sin_asignar", "activos", "espera", "por_confirmar"],
    Role.RESPONSIBLE: ["mios", "espera", "por_confirmar", "activos"],
    Role.REQUESTER: ["activos", "espera", "por_confirmar", "cerrados"],
}
TILE_HELP = {
    "sin_asignar": "Esperan responsable",
    "activos": "Abiertos o en proceso",
    "mios": "Pendientes de atender",
    "espera": "Presupuesto, piezas, externos",
    "por_confirmar": "Resueltos sin confirmar",
    "cerrados": "Historial terminado",
}


@main_bp.get("/")
@login_required
def index():
    base = visible_tickets_query(current_user)
    tiles = [
        {"view": key, "label": services.VIEWS[key], "help": TILE_HELP[key],
         "count": services.count_view(base, key, current_user)}
        for key in TILES.get(current_user.role, TILES[Role.REQUESTER])
    ]
    recent = db.session.execute(base.order_by(Ticket.created_at.desc()).limit(6)).scalars().all()
    todo = services.needs_my_action(current_user, base)
    return render_template("main/index.html", tiles=tiles, recent=recent, todo=todo)
