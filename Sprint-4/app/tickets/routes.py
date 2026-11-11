from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from app.auth.decorators import permission_required
from app.auth.permissions import Permission
from app.common.errors import RuleError, show_rule_error
from app.equipment.services import active_equipment
from app.extensions import db
from app.models import (
    Area,
    CommentKind,
    Equipment,
    EquipmentCondition,
    Priority,
    Ticket,
    TicketAttachment,
    TicketStatus,
    TicketType,
    User,
    WaitReason,
)

from . import evidence, services
from .access import get_visible_ticket_or_404, normalize_folio, visible_tickets_query
from . import workflow
from .forms import AssignForm, ClassifyForm, CommentForm, ConditionForm, CostForm, StatusForm, TicketForm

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
        "vista": request.args.get("vista") or "",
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
    views = services.views_for(current_user)
    # Por defecto se ven los tickets activos; si se filtra por estado, todos.
    if filters["vista"] not in views:
        filters["vista"] = "todos" if filters["estado"] else "activos"
    base = visible_tickets_query(current_user)
    query = services.apply_filters(base, filters)
    query = services.apply_view(query, filters["vista"], current_user)
    query = query.order_by(Ticket.created_at.desc(), Ticket.id.desc())
    page = db.paginate(query, per_page=PER_PAGE, error_out=False)
    active_filters = sum(1 for key, value in filters.items() if value and key not in ("q", "vista"))
    return render_template(
        "tickets/list.html",
        page=page,
        filters=filters,
        views=[(key, services.VIEWS[key], services.count_view(base, key, current_user)) for key in views],
        active_filters=active_filters,
        options=_filter_options(base),
        Priority=Priority,
        TicketStatus=TicketStatus,
        TicketType=TicketType,
        sees_all=current_user.can(Permission.VIEW_ALL_TICKETS),
    )


@tickets_bp.get("/exportar.csv")
@permission_required(Permission.CREATE_TICKETS)
def export():
    """Exporta en CSV los tickets del listado con los filtros y la vista actuales
    (solo los que la persona puede consultar)."""
    from app.panel.routes import csv_response

    filters = _read_filters()
    views = services.views_for(current_user)
    if filters["vista"] not in views:
        filters["vista"] = "todos" if filters["estado"] else "activos"
    query = services.apply_filters(visible_tickets_query(current_user), filters)
    query = services.apply_view(query, filters["vista"], current_user).order_by(Ticket.created_at.desc())
    return csv_response(db.session.execute(query).unique().scalars().all(), "tickets")


@tickets_bp.route("/nuevo", methods=["GET", "POST"])
@permission_required(Permission.CREATE_TICKETS)
def create():
    form = TicketForm()
    # Nueva atención de un ticket cerrado (?anterior=MT-2026-00012): mismo equipo
    previous = None
    previous_folio = request.args.get("anterior") or form.previous_folio.data
    if previous_folio:
        previous = get_visible_ticket_or_404(current_user, previous_folio)
        if not workflow.can_follow_up(current_user, previous):
            abort(404)
        form.set_equipment_choices([previous.equipment] if previous.equipment.is_active else [])
    else:
        form.set_equipment_choices(active_equipment())
    if request.method == "GET":
        form.detected_by.data = current_user.full_name
        preselected = request.args.get("equipo", type=int)
        if preselected:
            form.equipment_id.data = preselected
        if request.args.get("tipo") in TicketType.ALL:
            form.request_type.data = request.args["tipo"]
        if previous is not None:
            form.previous_folio.data = previous.folio
            form.equipment_id.data = previous.equipment_id
            form.title.data = f"Volvió a fallar: {previous.title}"[:120]
            form.request_type.data = previous.request_type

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
        previous=previous,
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


# --- Detalle y seguimiento (Sprint 3) ------------------------------------------------

def _render_detail(ticket, *, status_code=200, open_dialog=None, **forms):
    """Muestra el detalle con todos los formularios de seguimiento. Si un
    formulario llegó con errores se vuelve a mostrar con lo que la persona
    escribió y con su ventana abierta."""
    assign_form = forms.get("assign_form") or AssignForm(formdata=None, expected_status=ticket.status)
    assign_form.set_choices(workflow.assignable_users())
    classify_form = forms.get("classify_form") or ClassifyForm(
        formdata=None, request_type=ticket.request_type, priority=ticket.priority
    )
    condition_form = forms.get("condition_form") or ConditionForm(formdata=None, condition=ticket.equipment_condition)
    comment_form = forms.get("comment_form") or CommentForm(formdata=None)
    cost_form = forms.get("cost_form") or CostForm(formdata=None)
    status_form = forms.get("status_form")
    html = render_template(
        "tickets/detail.html",
        ticket=ticket,
        timeline=workflow.timeline(ticket),
        times=workflow.time_summary(ticket),
        transitions=workflow.available_transitions(current_user, ticket),
        roles=workflow.roles_in_ticket(current_user, ticket),
        can_assign=workflow.can_assign(current_user, ticket),
        can_comment=workflow.can_comment(current_user, ticket),
        can_add_cost=workflow.can_add_cost(current_user, ticket),
        can_follow_up=workflow.can_follow_up(current_user, ticket),
        cost_form=cost_form,
        assign_form=assign_form,
        classify_form=classify_form,
        condition_form=condition_form,
        comment_form=comment_form,
        # Cada transición tiene su propio formulario; el que llegó con errores
        # se vuelve a mostrar con lo que la persona escribió.
        status_form_for=lambda t: (
            status_form if status_form is not None and status_form.to_status.data == t.to
            else _new_status_form(ticket, t)
        ),
        open_dialog=open_dialog,
        TicketStatus=TicketStatus,
        Priority=Priority,
        TicketType=TicketType,
        WaitReason=WaitReason,
        CommentKind=CommentKind,
        EquipmentCondition=EquipmentCondition,
        allowed_label=evidence.ALLOWED_LABEL,
        allowed_ext=",".join(evidence.ALLOWED),
    )
    return html, status_code


def _new_status_form(ticket, transition):
    return StatusForm(formdata=None, to_status=transition.to, expected_status=ticket.status,
                      condition=ticket.equipment_condition)


@tickets_bp.get("/<folio>")
@permission_required(Permission.CREATE_TICKETS)
def detail(folio):
    ticket = get_visible_ticket_or_404(current_user, folio)
    return _render_detail(ticket)


def _back(ticket, anchor="seguimiento"):
    return redirect(url_for("tickets.detail", folio=ticket.folio, _anchor=anchor))


def _rejected(ticket, form, error, dialog, form_name):
    """La operación no se hizo: se deshace todo y se explica por qué
    (HU-08, criterio 2: el ticket queda sin cambios)."""
    db.session.rollback()
    db.session.refresh(ticket)
    show_rule_error(form, error)  # junto al campo o, si no hay campo, como aviso
    return _render_detail(ticket, status_code=422, open_dialog=dialog, **{form_name: form})


@tickets_bp.post("/<folio>/asignar")
@permission_required(Permission.ASSIGN_TICKETS)
def assign(folio):
    ticket = get_visible_ticket_or_404(current_user, folio)
    form = AssignForm()
    form.set_choices(workflow.assignable_users())
    if not form.validate_on_submit():
        return _render_detail(ticket, status_code=422, open_dialog="asignar", assign_form=form)
    was_assigned = ticket.assignee is not None
    try:
        workflow.assign(current_user, ticket, assignee_id=form.assignee_id.data, reason=form.reason.data,
                        expected_status=form.expected_status.data)
    except RuleError as error:
        return _rejected(ticket, form, error, "asignar", "assign_form")
    verb = "reasignado" if was_assigned else "asignado"
    flash(f"Ticket {verb} a {ticket.assignee.full_name}.", "success")
    return _back(ticket)


@tickets_bp.post("/<folio>/clasificar")
@permission_required(Permission.ASSIGN_TICKETS)
def classify(folio):
    ticket = get_visible_ticket_or_404(current_user, folio)
    form = ClassifyForm()
    if not form.validate_on_submit():
        return _render_detail(ticket, status_code=422, open_dialog="clasificar", classify_form=form)
    try:
        workflow.classify(current_user, ticket, request_type=form.request_type.data,
                          priority=form.priority.data, reason=form.reason.data)
    except RuleError as error:
        return _rejected(ticket, form, error, "clasificar", "classify_form")
    flash("Clasificación actualizada.", "success")
    return _back(ticket)


@tickets_bp.post("/<folio>/estado")
@permission_required(Permission.CREATE_TICKETS)
def change_status(folio):
    ticket = get_visible_ticket_or_404(current_user, folio)
    form = StatusForm()
    dialog = f"estado-{form.to_status.data}"
    if not form.validate_on_submit():
        return _render_detail(ticket, status_code=422, open_dialog=dialog, status_form=form)
    try:
        workflow.change_status(
            current_user, ticket,
            to_status=form.to_status.data,
            reason=form.reason.data,
            wait_reason=form.wait_reason.data,
            duplicate_folio=form.duplicate_folio.data,
            condition=form.condition.data,
            expected_status=form.expected_status.data,
            attempts=form.attempts.data,
        )
    except RuleError as error:
        return _rejected(ticket, form, error, dialog, "status_form")
    flash(f"El ticket ahora está «{ticket.status_label}».", "success")
    return _back(ticket)


@tickets_bp.post("/<folio>/condicion")
@permission_required(Permission.CREATE_TICKETS)
def change_condition(folio):
    ticket = get_visible_ticket_or_404(current_user, folio)
    form = ConditionForm()
    if not form.validate_on_submit():
        return _render_detail(ticket, status_code=422, open_dialog="condicion", condition_form=form)
    try:
        workflow.change_condition(current_user, ticket, condition=form.condition.data, reason=form.reason.data)
    except RuleError as error:
        return _rejected(ticket, form, error, "condicion", "condition_form")
    flash(f"Estado del equipo: {ticket.condition_label.lower()}.", "success")
    return _back(ticket)


@tickets_bp.post("/<folio>/costos")
@permission_required(Permission.CREATE_TICKETS)
def add_cost(folio):
    ticket = get_visible_ticket_or_404(current_user, folio)
    form = CostForm()
    if not form.validate_on_submit():
        return _render_detail(ticket, status_code=422, open_dialog="costo", cost_form=form)
    try:
        cost = workflow.add_cost(current_user, ticket, concept=form.concept.data, amount=form.amount.data,
                                 provider=form.provider.data)
    except RuleError as error:
        return _rejected(ticket, form, error, "costo", "cost_form")
    flash(f"Costo registrado: ${cost.amount:,.2f} MXN.", "success")
    return _back(ticket)


@tickets_bp.post("/<folio>/comentarios")
@permission_required(Permission.CREATE_TICKETS)
def add_comment(folio):
    ticket = get_visible_ticket_or_404(current_user, folio)
    form = CommentForm()
    if not form.validate_on_submit():
        return _render_detail(ticket, status_code=422, comment_form=form)
    try:
        comment = workflow.add_comment(
            current_user, ticket, kind=form.kind.data, body=form.body.data,
            files=request.files.getlist(form.evidence.name),
        )
    except RuleError as error:
        db.session.rollback()
        show_rule_error(form, error)
        return _render_detail(ticket, status_code=422, comment_form=form)
    flash("Comentario agregado.", "success")
    return _back(ticket, anchor=f"comentario-{comment.id}")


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
