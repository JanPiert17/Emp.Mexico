from flask import Blueprint, abort, flash, redirect, render_template, url_for

from app.auth.decorators import permission_required
from app.auth.permissions import Permission
from app.common.errors import RuleError, show_rule_error
from app.extensions import db
from app.users.forms import ConfirmForm

from . import services
from .forms import CatalogItemForm

catalogs_bp = Blueprint("catalogs", __name__, url_prefix="/catalogos")


def _kind_or_404(slug):
    kind = services.get_kind(slug)
    if kind is None:
        abort(404)
    return kind


@catalogs_bp.route("/<slug>", methods=["GET", "POST"])
@permission_required(Permission.MANAGE_CATALOGS)
def list_items(slug):
    kind = _kind_or_404(slug)
    form = CatalogItemForm()
    if form.validate_on_submit():
        try:
            item = services.create_item(kind, name=form.name.data, description=form.description.data)
        except RuleError as error:
            show_rule_error(form, error)
        else:
            flash(f"Se agregó «{item.name}» a {kind.title.lower()}.", "success")
            return redirect(url_for("catalogs.list_items", slug=slug))

    return render_template(
        "catalogs/list.html",
        kind=kind,
        items=services.list_items(kind),
        form=form,
        action_form=ConfirmForm(),
        kinds=services.CATALOGS.values(),
    )


@catalogs_bp.route("/<slug>/<int:item_id>/editar", methods=["GET", "POST"])
@permission_required(Permission.MANAGE_CATALOGS)
def edit_item(slug, item_id):
    kind = _kind_or_404(slug)
    item = db.get_or_404(kind.model, item_id)
    form = CatalogItemForm(obj=item)
    if form.validate_on_submit():
        try:
            services.update_item(kind, item, name=form.name.data, description=form.description.data)
        except RuleError as error:
            db.session.rollback()
            show_rule_error(form, error)
        else:
            flash(f"«{item.name}» actualizado.", "success")
            return redirect(url_for("catalogs.list_items", slug=slug))
    return render_template("catalogs/form.html", kind=kind, item=item, form=form)


def _change_status(slug, item_id, active):
    kind = _kind_or_404(slug)
    item = db.get_or_404(kind.model, item_id)
    if ConfirmForm().validate_on_submit():
        services.set_active(kind, item, active)
        state = "activado" if active else "desactivado"
        flash(f"«{item.name}» {state}.", "success")
    return redirect(url_for("catalogs.list_items", slug=slug))


@catalogs_bp.post("/<slug>/<int:item_id>/activar")
@permission_required(Permission.MANAGE_CATALOGS)
def activate_item(slug, item_id):
    return _change_status(slug, item_id, True)


@catalogs_bp.post("/<slug>/<int:item_id>/desactivar")
@permission_required(Permission.MANAGE_CATALOGS)
def deactivate_item(slug, item_id):
    return _change_status(slug, item_id, False)
