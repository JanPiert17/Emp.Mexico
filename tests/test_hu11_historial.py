"""HU-11 Historial."""

import pytest
from conftest import in_app, login, make_ticket, run_as, ticket_info, user_id
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.extensions import db


@pytest.fixture
def full_cycle(admin, responsible, requester, make_user):
    """Recorrido completo: registro → asignación → clasificación → atención →
    espera → comentario → costo → atención → resolución → cierre."""
    make_user("ajeno")
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    run_as("admin", "classify", folio, request_type="correctivo", priority="alta", reason="Afecta a producción.")
    run_as("responsable", "change_status", folio, to_status="en_atencion")
    run_as("responsable", "change_status", folio, to_status="en_espera", wait_reason="refacciones",
           reason="Se pidió la pieza al proveedor.")
    run_as("responsable", "add_comment", folio, kind="diagnostico", body="La fuente está quemada.", files=[])
    run_as("responsable", "add_cost", folio, concept="Fuente de poder", amount="650")
    run_as("responsable", "change_status", folio, to_status="en_atencion")
    run_as("responsable", "change_status", folio, to_status="resuelto", reason="Fuente reemplazada y probada.")
    run_as("solicitante", "change_status", folio, to_status="cerrado")
    return folio


# --- Criterio 1: el historial muestra los eventos relevantes ---------------------------------

def test_historial_reconstruye_el_recorrido_completo(client, full_cycle):
    info = ticket_info(full_cycle)
    assert [e["kind"] for e in info["events"]] == [
        "registrado", "asignacion", "clasificacion", "estado", "estado", "estado", "estado", "estado"]
    assert [e["to_status"] for e in info["events"] if e["to_status"]] == [
        "abierto", "asignado", "en_atencion", "en_espera", "en_atencion", "resuelto", "cerrado"]
    login(client, "admin")
    html = client.get(f"/tickets/{full_cycle}").get_data(as_text=True)
    for text_ in ("registró el ticket", "asignó el ticket a Responsable", "Clasificó el ticket".lower(),
                  "puso el ticket en espera", "La fuente está quemada.", "registró un costo", "«Resuelto»", "«Cerrado»"):
        assert text_ in html.lower() or text_ in html, text_


# --- Criterio 2: cada evento identifica acción, momento y persona ---------------------------

def test_cada_evento_tiene_accion_fecha_y_persona(full_cycle):
    from app.models import Ticket
    with in_app():
        ticket = db.session.execute(db.select(Ticket).where(Ticket.folio == full_cycle)).scalar_one()
        for event in ticket.events:
            assert event.kind and event.message and event.created_at and event.actor_id
        assert {e.actor.username for e in ticket.events} == {"solicitante", "admin", "responsable"}
        dates = [e.created_at for e in ticket.events]
        assert dates == sorted(dates)


# --- Criterio 3: no se edita ni se elimina ---------------------------------------------------

def test_no_existen_rutas_para_editar_el_historial(app):
    rules = [(r.rule, r.methods) for r in app.url_map.iter_rules() if r.rule.startswith("/tickets")]
    assert not any("DELETE" in methods or "PUT" in methods or "PATCH" in methods for _, methods in rules)
    assert not any("editar" in rule or "eliminar" in rule or "borrar" in rule for rule, _ in rules)


@pytest.mark.parametrize("table", ["ticket_events", "ticket_comments", "ticket_costs"])
def test_la_base_rechaza_modificar_o_borrar(full_cycle, table):
    with in_app():
        for statement in (f"UPDATE {table} SET created_at = now()", f"DELETE FROM {table}"):
            with pytest.raises(DBAPIError, match="no se puede modificar"):
                db.session.execute(text(statement))
            db.session.rollback()
    assert len(ticket_info(full_cycle)["events"]) == 8


# --- Criterio 4: respeta los permisos de consulta ---------------------------------------------

@pytest.mark.parametrize("username, status", [("solicitante", 200), ("responsable", 200), ("admin", 200), ("ajeno", 404)])
def test_historial_respeta_permisos(client, full_cycle, username, status):
    login(client, username)
    response = client.get(f"/tickets/{full_cycle}")
    assert response.status_code == status
    if status == 404:
        assert "La fuente está quemada." not in response.get_data(as_text=True)


def test_historial_se_puede_filtrar_e_imprimir(client, full_cycle):
    login(client, "admin")
    html = client.get(f"/tickets/{full_cycle}").get_data(as_text=True)
    assert 'data-track-filter="historial"' in html and "data-print" in html
