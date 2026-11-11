from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.auth.decorators import permission_required
from app.auth.permissions import Permission
from app.catalogs.services import active_items
from app.common.errors import RuleError, show_rule_error
from app.extensions import db
from app.models import Area, Equipment, EquipmentCategory, Ticket
from app.panel.services import PREVENTIVE_LABELS, preventive_status
from app.tickets.access import visible_tickets_query
from app.users.forms import ConfirmForm

from . import services
from .forms import EquipmentForm

equipment_bp = Blueprint("equipment", __name__, url_prefix="/equipos")


def _int_arg(name):
    value = request.args.get(name, type=int)
    return value if value and value > 0 else None


@equipment_bp.get("")
@permission_required(Permission.VIEW_EQUIPMENT)
def list_equipment():
    can_manage = current_user.can(Permission.MANAGE_CATALOGS)
    filters = {
        "q": (request.args.get("q") or "").strip(),
        "area": _int_arg("area"),
        "categoria": _int_arg("categoria"),
        # Quien no administra solo consulta equipos activos (HU-04, criterio 1)
        "estado": (request.args.get("estado") or "activos") if can_manage else "activos",
        "preventivo": request.args.get("preventivo") or "",
    }
    query = services.search_query(
        text=filters["q"],
        area_id=filters["area"],
        category_id=filters["categoria"],
        status=filters["estado"],
        preventive=filters["preventivo"],
    )
    page = db.paginate(query, per_page=25, error_out=False)
    return render_template(
        "equipment/list.html",
        page=page,
        filters=filters,
        areas=db.session.execute(db.select(Area).order_by(Area.name)).scalars().all(),
        categories=db.session.execute(db.select(EquipmentCategory).order_by(EquipmentCategory.name)).scalars().all(),
        can_manage=can_manage,
        action_form=ConfirmForm(),
    )


@equipment_bp.get("/<int:equipment_id>")
@permission_required(Permission.VIEW_EQUIPMENT)
def detail(equipment_id):
    equipment = db.get_or_404(Equipment, equipment_id)
    if not equipment.is_active and not current_user.can(Permission.MANAGE_CATALOGS):
        abort(404)
    tickets = (
        db.session.execute(
            visible_tickets_query(current_user)
            .where(Ticket.equipment_id == equipment.id)
            .order_by(Ticket.created_at.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    return render_template(
        "equipment/detail.html",
        equipment=equipment,
        tickets=tickets,
        can_manage=current_user.can(Permission.MANAGE_CATALOGS),
        action_form=ConfirmForm(),
        preventive=preventive_status(equipment) if equipment.is_active else None,
        preventive_labels=PREVENTIVE_LABELS,
    )


def _form_choices(form, equipment=None):
    categories = active_items(EquipmentCategory)
    areas = active_items(Area)
    if equipment is not None:
        if equipment.category not in categories:
            categories.append(equipment.category)
        if equipment.area not in areas:
            areas.append(equipment.area)
    form.set_choices(categories, areas)


@equipment_bp.route("/nuevo", methods=["GET", "POST"])
@permission_required(Permission.MANAGE_CATALOGS)
def create():
    form = EquipmentForm()
    _form_choices(form)
    if form.validate_on_submit():
        try:
            equipment = services.create_equipment(form.data_dict())
        except RuleError as error:
            db.session.rollback()
            show_rule_error(form, error)
        else:
            flash(f"Equipo {equipment.code} registrado.", "success")
            return redirect(url_for("equipment.detail", equipment_id=equipment.id))
    return render_template("equipment/form.html", form=form, equipment=None)


@equipment_bp.route("/<int:equipment_id>/editar", methods=["GET", "POST"])
@permission_required(Permission.MANAGE_CATALOGS)
def edit(equipment_id):
    equipment = db.get_or_404(Equipment, equipment_id)
    form = EquipmentForm(obj=equipment)
    _form_choices(form, equipment)
    if form.validate_on_submit():
        try:
            services.update_equipment(equipment, form.data_dict())
        except RuleError as error:
            db.session.rollback()
            show_rule_error(form, error)
        else:
            flash(f"Equipo {equipment.code} actualizado.", "success")
            return redirect(url_for("equipment.detail", equipment_id=equipment.id))
    return render_template("equipment/form.html", form=form, equipment=equipment)


def _change_status(equipment_id, active):
    equipment = db.get_or_404(Equipment, equipment_id)
    if ConfirmForm().validate_on_submit():
        services.set_active(equipment, active)
        flash(f"Equipo {equipment.code} {'activado' if active else 'desactivado'}.", "success")
    return redirect(url_for("equipment.detail", equipment_id=equipment.id))


@equipment_bp.post("/<int:equipment_id>/activar")
@permission_required(Permission.MANAGE_CATALOGS)
def activate(equipment_id):
    return _change_status(equipment_id, True)


@equipment_bp.post("/<int:equipment_id>/desactivar")
@permission_required(Permission.MANAGE_CATALOGS)
def deactivate(equipment_id):
    return _change_status(equipment_id, False)
