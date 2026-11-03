from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from app.auth.decorators import permission_required
from app.auth.permissions import Permission
from app.common.errors import RuleError, show_rule_error
from app.equipment.services import active_equipment
from app.extensions import db
from app.models import Area, Equipment, EquipmentCondition, Priority, Ticket, TicketAttachment, TicketStatus, TicketType, User

from . import evidence, services
from .access import get_visible_ticket_or_404, normalize_folio, visible_tickets_query
from .forms import TicketForm

tickets_bp = Blueprint("tickets", __name__, url_prefix="/tickets")

PER_PAGE = 20


def _int_arg(name):
    value = request.args.get(name, type=int)
    return value if value and value > 0 else None


def _read_filters():
    responsible = request.args.get("responsable") or ""
    return {
        "q": (request.args.get("q") or "").strip(),
        "equipo": _int_arg("equipo"),
        "solicitante": _int_arg("solicitante"),
        "responsable": "sin" if responsible == "sin" else _int_arg("responsable"),
        "area": _int_arg("area"),
        "prioridad": request.args.get("prioridad") or "",
        "estado": request.args.get("estado") or "",
        "tipo": request.args.get("tipo") or "",
    }


def _filter_options(base_query):
    """Las opciones de cada filtro salen solo de los tickets que la persona
    puede ver, para no revelar nombres ni equipos ajenos."""
    visible = base_query.with_only_columns(
        Ticket.equipment_id, Ticket.requester_id, Ticket.assignee_id, Ticket.area_id
    ).subquery()

    def ids(column):
        return db.select(column).distinct()

    return {
        "equipment": db.session.execute(
            db.select(Equipment).where(Equipment.id.in_(ids(visible.c.equipment_id))).order_by(Equipment.code)
        ).scalars().all(),
        "requesters": db.session.execute(
            db.select(User).where(User.id.in_(ids(visible.c.requester_id))).order_by(User.full_name)
        ).scalars().all(),
        "assignees": db.session.execute(
            db.select(User).where(User.id.in_(ids(visible.c.assignee_id))).order_by(User.full_name)
        ).scalars().all(),
        "areas": db.session.execute(
            db.select(Area).where(Area.id.in_(ids(visible.c.area_id))).order_by(Area.name)
        ).scalars().all(),
    }


@tickets_bp.get("")
@permission_required(Permission.CREATE_TICKETS)
def list_tickets():
    filters = _read_filters()
    base = visible_tickets_query(current_user)
    query = services.apply_filters(base, filters).order_by(Ticket.created_at.desc(), Ticket.id.desc())
    page = db.paginate(query, per_page=PER_PAGE, error_out=False)
    active_filters = sum(1 for key, value in filters.items() if value and key != "q")
    return render_template(
        "tickets/list.html",
        page=page,
        filters=filters,
        active_filters=active_filters,
        options=_filter_options(base),
        Priority=Priority,
        TicketStatus=TicketStatus,
        TicketType=TicketType,
        sees_all=current_user.can(Permission.VIEW_ALL_TICKETS),
    )


@tickets_bp.route("/nuevo", methods=["GET", "POST"])
@permission_required(Permission.CREATE_TICKETS)
def create():
    form = TicketForm()
    form.set_equipment_choices(active_equipment())
    if request.method == "GET":
        form.detected_by.data = current_user.full_name
        preselected = request.args.get("equipo", type=int)
        if preselected:
            form.equipment_id.data = preselected

    if form.validate_on_submit():
        try:
            ticket = services.create_ticket(
                actor=current_user,
                data=form.data_dict(),
                files=request.files.getlist(form.evidence.name),
            )
        except RuleError as error:
            db.session.rollback()
            show_rule_error(form, error)
        else:
            flash(f"Ticket {ticket.folio} registrado. Guarda este folio para darle seguimiento.", "success")
            return redirect(url_for("tickets.detail", folio=ticket.folio))

    return render_template(
        "tickets/form.html",
        form=form,
        Priority=Priority,
        TicketType=TicketType,
        allowed_label=evidence.ALLOWED_LABEL,
        allowed_ext=",".join(evidence.ALLOWED),
        EquipmentCondition=EquipmentCondition,
    )


@tickets_bp.get("/buscar")
@permission_required(Permission.CREATE_TICKETS)
def search():
    """Ir directo a un ticket por su folio (HU-06, criterio 2)."""
    folio = normalize_folio(request.args.get("folio"))
    if not folio:
        return redirect(url_for("tickets.list_tickets"))
    if folio.isdigit():
        # Permite escribir solo el número: 42 → busca el folio que termina en 00042
        ticket = db.session.execute(
            visible_tickets_query(current_user).where(Ticket.folio.like(f"MT-%-{int(folio):05d}"))
        ).scalar_one_or_none()
    else:
        ticket = db.session.execute(
            visible_tickets_query(current_user).where(Ticket.folio == folio)
        ).scalar_one_or_none()
    if ticket is None:
        flash(f"No encontramos un ticket con el folio «{folio}» entre los que puedes consultar.", "warning")
        return redirect(url_for("tickets.list_tickets"))
    return redirect(url_for("tickets.detail", folio=ticket.folio))


@tickets_bp.get("/<folio>")
@permission_required(Permission.CREATE_TICKETS)
def detail(folio):
    ticket = get_visible_ticket_or_404(current_user, folio)
    return render_template("tickets/detail.html", ticket=ticket, TicketStatus=TicketStatus)


@tickets_bp.get("/<folio>/evidencias/<int:attachment_id>")
@permission_required(Permission.CREATE_TICKETS)
def download_evidence(folio, attachment_id):
    ticket = get_visible_ticket_or_404(current_user, folio)
    attachment = db.session.get(TicketAttachment, attachment_id)
    if attachment is None or attachment.ticket_id != ticket.id:
        abort(404)
    path = evidence.file_path(attachment)
    if not path.exists():
        abort(404)
    response = send_file(
        path,
        mimetype=attachment.content_type,
        as_attachment=request.args.get("descargar") == "1" or not attachment.is_image,
        download_name=attachment.original_name,
        max_age=0,
    )
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'"
    return response
