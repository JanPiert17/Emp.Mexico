"""HU-10 Resolver, cerrar y reabrir."""

from decimal import Decimal

import pytest
from conftest import count, in_app, login, make_ticket, run_as, ticket_info, user_id
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.extensions import db
from app.models import Ticket, TicketCost


@pytest.fixture
def in_progress(admin, responsible, requester, make_user):
    make_user("ajeno")
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    run_as("responsable", "change_status", folio, to_status="en_atencion")
    return folio


def change(client, folio, to_status, **data):
    return client.post(f"/tickets/{folio}/estado", data={"to_status": to_status, **data})


def ticket_row(folio):
    with in_app():
        t = db.session.execute(db.select(Ticket).where(Ticket.folio == folio)).scalar_one()
        return {"previous": t.previous_ticket.folio if t.previous_ticket else None,
                "equipment_id": t.equipment_id, "attempts": t.attempts_note,
                "follow_ups": [f.folio for f in t.follow_ups], "costs": [(c.concept, c.amount) for c in t.costs]}


# --- Criterio 1: la resolución registra solución o justificación ---------------------------

def test_resolver_exige_la_solucion(client, in_progress):
    login(client, "responsable")
    assert change(client, in_progress, "resuelto", reason="").status_code == 422
    assert change(client, in_progress, "resuelto", reason="Se cambió la fuente dañada.").status_code == 302
    assert ticket_info(in_progress)["closure_note"] == "Se cambió la fuente dañada."


def test_cancelar_exige_justificacion(client, admin, requester):
    folio = make_ticket()
    login(client, "solicitante")
    assert change(client, folio, "cancelado", reason="").status_code == 422
    assert ticket_info(folio)["status"] == "abierto"


# --- Criterio 2: una persona autorizada confirma el cierre ----------------------------------

@pytest.mark.parametrize("username, allowed", [("solicitante", True), ("admin", True), ("responsable", False), ("ajeno", False)])
def test_confirmar_el_cierre(client, in_progress, username, allowed):
    run_as("responsable", "change_status", in_progress, to_status="resuelto", reason="Se cambió la fuente dañada.")
    login(client, username)
    response = change(client, in_progress, "cerrado")
    assert ticket_info(in_progress)["status"] == ("cerrado" if allowed else "resuelto")
    assert response.status_code == (302 if allowed else 404 if username == "ajeno" else 422)


# --- Criterio 3: cierre sin solución con justificación y lo que se intentó -------------------

def test_cierre_sin_solucion_exige_lo_que_se_intento(client, in_progress):
    login(client, "responsable")
    response = change(client, in_progress, "cerrado_sin_solucion", reason="No hay presupuesto para el técnico.")
    assert response.status_code == 422 and "qué se intentó" in response.get_data(as_text=True)
    assert ticket_info(in_progress)["status"] == "en_atencion"


def test_cierre_sin_solucion_conserva_justificacion_e_intentos(client, in_progress):
    login(client, "responsable")
    change(client, in_progress, "cerrado_sin_solucion", reason="No hay presupuesto para el técnico.",
           attempts="Otra tarjeta de video y reacomodo de la RAM.")
    info, row = ticket_info(in_progress), ticket_row(in_progress)
    assert info["status"] == "cerrado_sin_solucion"
    assert info["closure_note"] == "No hay presupuesto para el técnico."
    assert row["attempts"] == "Otra tarjeta de video y reacomodo de la RAM."
    assert "Lo que se intentó: Otra tarjeta de video" in info["events"][-1]["reason"]
    html = client.get(f"/tickets/{in_progress}").get_data(as_text=True)
    assert "Lo que se intentó:" in html and "reacomodo de la RAM" in html


# --- Costos (tratamiento de los costos de la atención) ---------------------------------------

def test_registrar_costo(client, in_progress):
    login(client, "responsable")
    response = client.post(f"/tickets/{in_progress}/costos",
                           data={"concept": "2 baterías 12 V", "amount": "$1,850.50", "provider": "Electrónica"})
    assert response.status_code == 302
    assert ticket_row(in_progress)["costs"] == [("2 baterías 12 V", Decimal("1850.50"))]
    assert "$1,850.50" in client.get(f"/tickets/{in_progress}").get_data(as_text=True)


@pytest.mark.parametrize("amount", ["", "abc", "0", "-50", "99999999"])
def test_monto_invalido_se_rechaza(client, in_progress, amount):
    login(client, "responsable")
    assert client.post(f"/tickets/{in_progress}/costos", data={"concept": "Pieza", "amount": amount}).status_code == 422
    assert count(TicketCost) == 0


def test_solicitante_no_registra_costos(client, in_progress):
    login(client, "solicitante")
    assert client.post(f"/tickets/{in_progress}/costos", data={"concept": "Pieza", "amount": "100"}).status_code == 422
    assert count(TicketCost) == 0


def test_costos_no_se_pueden_modificar(client, in_progress):
    run_as("responsable", "add_cost", in_progress, concept="Pieza", amount="100")
    with in_app():
        for statement in ("UPDATE ticket_costs SET amount = 1", "DELETE FROM ticket_costs"):
            with pytest.raises(DBAPIError, match="no se puede modificar"):
                db.session.execute(text(statement))
            db.session.rollback()
    assert ticket_row(in_progress)["costs"] == [("Pieza", Decimal("100.00"))]


# --- Criterio 4: un ticket cerrado no admite cambios ordinarios -------------------------------

def test_ticket_cerrado_no_admite_cambios(client, in_progress):
    run_as("responsable", "change_status", in_progress, to_status="resuelto", reason="Se cambió la fuente dañada.")
    run_as("solicitante", "change_status", in_progress, to_status="cerrado")
    before = ticket_info(in_progress)
    login(client, "admin")
    assert change(client, in_progress, "en_atencion", reason="Quiero reabrirlo directo.").status_code == 422
    assert client.post(f"/tickets/{in_progress}/asignar", data={"assignee_id": user_id("admin"), "reason": "Cambio de responsable."}).status_code == 422
    assert client.post(f"/tickets/{in_progress}/clasificar", data={"request_type": "preventivo", "priority": "alta"}).status_code == 422
    assert client.post(f"/tickets/{in_progress}/comentarios", data={"body": "Un comentario más", "kind": "nota"}).status_code == 422
    assert client.post(f"/tickets/{in_progress}/costos", data={"concept": "Pieza", "amount": "100"}).status_code == 422
    assert client.post(f"/tickets/{in_progress}/condicion", data={"condition": "fuera_de_servicio"}).status_code == 422
    assert ticket_info(in_progress) == before


# --- Criterio 5: si reaparece, nueva atención relacionada --------------------------------------

def _closed(folio, unresolved=False):
    if unresolved:
        run_as("responsable", "change_status", folio, to_status="cerrado_sin_solucion",
               reason="No hay presupuesto por ahora.", attempts="Se probaron varias piezas.")
    else:
        run_as("responsable", "change_status", folio, to_status="resuelto", reason="Se cambió la fuente dañada.")
        run_as("solicitante", "change_status", folio, to_status="cerrado")


def new_attention(client, previous, equipment_id, **extra):
    data = {"equipment_id": str(equipment_id), "request_type": "correctivo", "title": "Volvió a fallar la fuente",
            "description": "La misma falla apareció otra vez esta mañana.", "equipment_condition": "fuera_de_servicio",
            "priority": "alta", "detected_by": "Solicitante", "previous_folio": previous}
    data.update(extra)
    return client.post(f"/tickets/nuevo?anterior={previous}", data=data)


@pytest.mark.parametrize("unresolved", [False, True])
def test_nueva_atencion_relacionada(client, in_progress, unresolved):
    _closed(in_progress, unresolved)
    previous_events = len(ticket_info(in_progress)["events"])
    login(client, "solicitante")
    assert client.get(f"/tickets/nuevo?anterior={in_progress}").status_code == 200
    response = new_attention(client, in_progress, ticket_row(in_progress)["equipment_id"])
    assert response.status_code == 302
    new_folio = response.headers["Location"].rsplit("/", 1)[-1]
    assert ticket_row(new_folio)["previous"] == in_progress
    assert ticket_row(in_progress)["follow_ups"] == [new_folio]
    # El ticket anterior sigue cerrado, pero su historial registra la continuación
    old = ticket_info(in_progress)
    assert old["status"] in ("cerrado", "cerrado_sin_solucion")
    assert len(old["events"]) == previous_events + 1 and old["events"][-1]["kind"] == "nueva_atencion"
    assert in_progress in client.get(f"/tickets/{new_folio}").get_data(as_text=True)


def test_nueva_atencion_debe_ser_del_mismo_equipo(client, in_progress):
    from conftest import make_equipment
    _closed(in_progress)
    other = make_equipment("OTRO-01", "Otro equipo")
    login(client, "solicitante")
    assert new_attention(client, in_progress, other).status_code == 200
    assert ticket_row(in_progress)["follow_ups"] == []


def test_no_hay_nueva_atencion_de_un_ticket_abierto_o_ajeno(client, in_progress):
    login(client, "solicitante")
    assert client.get(f"/tickets/nuevo?anterior={in_progress}").status_code == 404  # sigue en atención
    _closed(in_progress)
    client.post("/logout")
    login(client, "ajeno")
    assert client.get(f"/tickets/nuevo?anterior={in_progress}").status_code == 404


def test_reabrir_antes_de_confirmar_sigue_disponible(client, in_progress):
    run_as("responsable", "change_status", in_progress, to_status="resuelto", reason="Se cambió la fuente dañada.")
    login(client, "solicitante")
    assert change(client, in_progress, "en_atencion", reason="Volvió a fallar el mismo día.").status_code == 302
