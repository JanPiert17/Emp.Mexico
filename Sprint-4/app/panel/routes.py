from flask import Blueprint, Response, render_template, request
from flask_login import current_user

from app.auth.decorators import permission_required
from app.auth.permissions import Permission
from app.models import Priority, TicketType

from . import services

panel_bp = Blueprint("panel", __name__, url_prefix="/panel")


@panel_bp.get("")
@permission_required(Permission.VIEW_PANEL)
def index():
    filters = services.read_filters(request.args)
    data = services.summary(current_user, filters)
    return render_template(
        "panel/index.html",
        data=data,
        kpis=data["kpis"],
        filters=filters,
        export_args=services.filters_as_args(filters),
        options=services.filter_options(current_user),
        preventive=services.preventive_overview(filters),
        preventive_labels=services.PREVENTIVE_LABELS,
        Priority=Priority,
        TicketType=TicketType,
        today=services.today_local(),
    )


def csv_response(tickets, prefix):
    response = Response(services.export_csv(tickets), mimetype="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="{services.export_filename(prefix)}"'
    response.headers["Cache-Control"] = "private, no-store"
    return response


@panel_bp.get("/exportar.csv")
@permission_required(Permission.VIEW_PANEL)
def export():
    """Exporta los mismos tickets que cuenta el panel con los filtros aplicados."""
    filters = services.read_filters(request.args)
    tickets = services.summary(current_user, filters)["tickets"]
    return csv_response(tickets, "panel-tickets")
