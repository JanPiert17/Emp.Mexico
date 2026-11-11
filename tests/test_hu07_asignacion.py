"""HU-07 Clasificación y asignación."""

import pytest
from conftest import login, make_ticket, make_user, run_as, ticket_info, user_id

from app.auth.permissions import Role


@pytest.fixture
def people(admin, responsible, requester, make_user):
    make_user("otro.resp", Role.RESPONSIBLE, full_name="Otro Responsable")
    make_user("resp.inactivo", Role.RESPONSIBLE, active=False)
    return None


def assign(client, folio, username, reason="", expected=""):
    return client.post(f"/tickets/{folio}/asignar",
                       data={"assignee_id": user_id(username), "reason": reason, "expected_status": expected})


# --- Criterio 1: clasificar y asignar a un responsable activo ------------------------

def test_administrador_asigna_y_el_ticket_pasa_a_asignado(client, people):
    folio = make_ticket()
    login(client, "admin")
    response = assign(client, folio, "responsable")
    assert response.status_code == 302
    info = ticket_info(folio)
    assert info["assignee_id"] == user_id("responsable")
    assert info["status"] == "asignado"


def test_solo_se_asigna_a_responsables_activos(client, people):
    folio = make_ticket()
    login(client, "admin")
    assert assign(client, folio, "resp.inactivo").status_code == 422
    assert assign(client, folio, "solicitante").status_code == 422  # un solicitante no atiende tickets
    assert ticket_info(folio)["assignee_id"] is None


def test_administrador_puede_asignarse_a_si_mismo(client, people):
    folio = make_ticket()
    login(client, "admin")
    assign(client, folio, "admin")
    assert ticket_info(folio)["assignee_id"] == user_id("admin")


def test_administrador_clasifica_tipo_y_prioridad(client, people):
    folio = make_ticket(priority="media")
    login(client, "admin")
    response = client.post(f"/tickets/{folio}/clasificar",
                           data={"request_type": "preventivo", "priority": "critica", "reason": "Detiene la línea"})
    assert response.status_code == 302
    info = ticket_info(folio)
    assert (info["request_type"], info["priority"]) == ("preventivo", "critica")
    event = info["events"][-1]
    assert event["kind"] == "clasificacion"
    assert event["from_value"] == "Correctivo, Media" and event["to_value"] == "Preventivo, Crítica"


def test_clasificar_sin_cambios_se_rechaza(client, people):
    folio = make_ticket(priority="media")
    login(client, "admin")
    response = client.post(f"/tickets/{folio}/clasificar", data={"request_type": "correctivo", "priority": "media"})
    assert response.status_code == 422
    assert len(ticket_info(folio)["events"]) == 1


@pytest.mark.parametrize("username", ["responsable", "solicitante"])
def test_sin_permiso_no_asigna_ni_clasifica(client, people, username):
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    login(client, username)
    assert assign(client, folio, "otro.resp", reason="Quiero pasarlo a otra persona").status_code == 403
    assert client.post(f"/tickets/{folio}/clasificar", data={"request_type": "correctivo", "priority": "critica"}).status_code == 403
    info = ticket_info(folio)
    assert info["assignee_id"] == user_id("responsable") and info["priority"] == "media"


def test_ticket_cerrado_no_se_asigna(client, people):
    folio = make_ticket()
    run_as("solicitante", "change_status", folio, to_status="cancelado", reason="Se reportó por error.")
    login(client, "admin")
    assert assign(client, folio, "responsable").status_code == 422
    assert ticket_info(folio)["assignee_id"] is None


# --- Criterio 2: el responsable actual se identifica al consultar ------------------------

def test_detalle_muestra_al_responsable_actual(client, people):
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    login(client, "solicitante")
    html = client.get(f"/tickets/{folio}").get_data(as_text=True)
    assert "Responsable" in html and "Responsable</strong>" in html  # nombre del responsable en la tarjeta


def test_listado_muestra_responsable_y_sin_asignar(client, people):
    assigned = make_ticket(title="Ticket con responsable")
    unassigned = make_ticket(title="Ticket sin responsable")
    run_as("admin", "assign", assigned, assignee_id=user_id("responsable"))
    login(client, "admin")
    html = client.get("/tickets").get_data(as_text=True)
    assert "Sin asignar" in html and "Responsable</td>" in html


# --- Criterio 3: la reasignación requiere motivo -------------------------------------------

def test_reasignar_sin_motivo_se_rechaza(client, people):
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    login(client, "admin")
    response = assign(client, folio, "otro.resp", reason="")
    assert response.status_code == 422
    assert "motivo de la reasignación" in response.get_data(as_text=True)
    assert ticket_info(folio)["assignee_id"] == user_id("responsable")


def test_reasignar_con_motivo_cambia_el_responsable(client, people):
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    login(client, "admin")
    response = assign(client, folio, "otro.resp", reason="Rubén está de vacaciones esta semana.")
    assert response.status_code == 302
    assert ticket_info(folio)["assignee_id"] == user_id("otro.resp")


def test_reasignar_a_la_misma_persona_se_rechaza(client, people):
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    login(client, "admin")
    assert assign(client, folio, "responsable", reason="Mismo responsable de antes.").status_code == 422


def test_reasignar_en_atencion_conserva_el_estado(client, people):
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    run_as("responsable", "change_status", folio, to_status="en_atencion")
    login(client, "admin")
    assign(client, folio, "otro.resp", reason="Se necesita a alguien con experiencia en PLC.")
    assert ticket_info(folio)["status"] == "en_atencion"


# --- Criterio 4: los cambios de asignación permanecen en el historial ------------------------

def test_historial_conserva_cada_asignacion_con_su_motivo(client, people):
    folio = make_ticket()
    login(client, "admin")
    assign(client, folio, "responsable", reason="Primera asignación")
    assign(client, folio, "otro.resp", reason="Rubén está de vacaciones esta semana.")
    assign(client, folio, "responsable", reason="Rubén regresó y conoce el equipo.")
    events = [e for e in ticket_info(folio)["events"] if e["kind"] in ("asignacion", "reasignacion")]
    assert [e["kind"] for e in events] == ["asignacion", "reasignacion", "reasignacion"]
    assert [e["to_value"] for e in events] == ["Responsable", "Otro Responsable", "Responsable"]
    assert events[1]["from_value"] == "Responsable"
    assert events[1]["reason"] == "Rubén está de vacaciones esta semana."
    assert all(e["actor_id"] == user_id("admin") for e in events)
    html = client.get(f"/tickets/{folio}").get_data(as_text=True)
    assert "Rubén está de vacaciones esta semana." in html and "Rubén regresó y conoce el equipo." in html


def test_responsable_anterior_conserva_consulta_pero_no_actua(client, people):
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    run_as("admin", "assign", folio, assignee_id=user_id("otro.resp"), reason="Cambio de turno del personal.")
    login(client, "responsable")
    assert client.get(f"/tickets/{folio}").status_code == 200
    assert folio in client.get("/tickets").get_data(as_text=True)
    response = client.post(f"/tickets/{folio}/estado", data={"to_status": "en_atencion"})
    assert response.status_code == 422
    assert ticket_info(folio)["status"] == "asignado"


def test_formulario_desactualizado_no_sobrescribe(client, people):
    """Si otra persona cambió el ticket mientras se veía, no se aplica el cambio."""
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    login(client, "admin")
    response = assign(client, folio, "otro.resp", reason="Motivo suficientemente largo.", expected="abierto")
    assert response.status_code == 422
    assert ticket_info(folio)["assignee_id"] == user_id("responsable")
