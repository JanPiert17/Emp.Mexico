"""HU-08 Estados del ticket."""

from datetime import datetime, timedelta, timezone

import pytest
from conftest import in_app, login, make_ticket, run_as, ticket_info, user_id

from app.extensions import db
from app.models import Ticket
from app.tickets import workflow


def change(client, folio, to_status, **data):
    return client.post(f"/tickets/{folio}/estado", data={"to_status": to_status, **data})


@pytest.fixture
def assigned(admin, responsible, requester):
    """Ticket del solicitante asignado al responsable."""
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    return folio


# --- Criterio 1: el flujo completo ----------------------------------------------------

def test_recorrido_normal_hasta_el_cierre(client, assigned):
    login(client, "responsable")
    assert change(client, assigned, "en_atencion").status_code == 302
    assert change(client, assigned, "resuelto", reason="Se limpió y ajustó el extrusor.").status_code == 302
    client.post("/logout")
    login(client, "solicitante")
    assert change(client, assigned, "cerrado").status_code == 302
    info = ticket_info(assigned)
    assert info["status"] == "cerrado" and info["closed_at"] is not None
    path = [e["to_status"] for e in info["events"] if e["to_status"]]
    assert path == ["abierto", "asignado", "en_atencion", "resuelto", "cerrado"]


def test_recorrido_con_espera(client, assigned):
    login(client, "responsable")
    change(client, assigned, "en_atencion")
    change(client, assigned, "en_espera", wait_reason="presupuesto", reason="Falta autorizar la compra de baterías.")
    info = ticket_info(assigned)
    assert info["status"] == "en_espera" and info["wait_reason"] == "presupuesto"
    change(client, assigned, "en_atencion")
    info = ticket_info(assigned)
    assert info["status"] == "en_atencion" and info["wait_reason"] is None


def test_reabrir_un_ticket_resuelto(client, assigned):
    run_as("responsable", "change_status", assigned, to_status="en_atencion")
    run_as("responsable", "change_status", assigned, to_status="resuelto", reason="Se cambió el cable de video.")
    login(client, "solicitante")
    assert change(client, assigned, "en_atencion", reason="Volvió a fallar al día siguiente.").status_code == 302
    info = ticket_info(assigned)
    assert info["status"] == "en_atencion" and info["closure_note"] is None


def test_botones_solo_muestran_transiciones_validas(client, assigned):
    login(client, "responsable")
    html = client.get(f"/tickets/{assigned}").get_data(as_text=True)
    assert "Iniciar atención" in html and "Poner en espera" in html
    assert "Marcar como resuelto" not in html and "Confirmar y cerrar" not in html


# --- Criterio 2: una transición no permitida se rechaza sin modificar el ticket ---------

@pytest.mark.parametrize("to_status", ["resuelto", "cerrado", "abierto", "inventado"])
def test_transicion_no_permitida_no_cambia_nada(client, assigned, to_status):
    before = ticket_info(assigned)
    login(client, "admin")
    response = change(client, assigned, to_status, reason="Motivo suficientemente largo.")
    assert response.status_code == 422
    assert ticket_info(assigned) == before


def test_estado_final_no_admite_cambios(client, assigned):
    run_as("solicitante", "change_status", assigned, to_status="cancelado", reason="Ya no se necesita el equipo.")
    before = ticket_info(assigned)
    login(client, "admin")
    assert change(client, assigned, "en_atencion", reason="Intento reabrir un cancelado.").status_code == 422
    assert ticket_info(assigned) == before


@pytest.mark.parametrize("username, to_status, data", [
    ("solicitante", "en_atencion", {}),                               # solo responsable o admin atienden
    ("solicitante", "en_espera", {"wait_reason": "otro", "reason": "Motivo largo de espera."}),
    ("responsable", "cancelado", {"reason": "El responsable no cancela tickets."}),
])
def test_actor_sin_permiso_para_la_transicion(client, assigned, username, to_status, data):
    before = ticket_info(assigned)
    login(client, username)
    assert change(client, assigned, to_status, **data).status_code == 422
    assert ticket_info(assigned) == before


def test_quien_no_participa_no_ve_ni_cambia(client, assigned, make_user):
    make_user("ajeno")
    login(client, "ajeno")
    assert change(client, assigned, "cancelado", reason="No es mi ticket pero lo intento.").status_code == 404
    assert ticket_info(assigned)["status"] == "asignado"


def test_formulario_desactualizado_se_rechaza(client, assigned):
    run_as("responsable", "change_status", assigned, to_status="en_atencion")
    login(client, "responsable")
    response = change(client, assigned, "en_espera", expected_status="asignado",
                      wait_reason="otro", reason="Motivo de la espera.")
    assert response.status_code == 422
    assert ticket_info(assigned)["status"] == "en_atencion"


# --- Criterio 3: esperas y situaciones excepcionales requieren motivo --------------------

@pytest.mark.parametrize("to_status, extra", [
    ("en_espera", {"wait_reason": "refacciones"}),
    ("cerrado_sin_solucion", {"attempts": "Se probaron varias soluciones."}),
    ("resuelto", {}),
])
def test_motivo_obligatorio(client, assigned, to_status, extra):
    run_as("responsable", "change_status", assigned, to_status="en_atencion")
    login(client, "responsable")
    for reason in ("", "corto"):
        response = change(client, assigned, to_status, reason=reason, **extra)
        assert response.status_code == 422
    assert ticket_info(assigned)["status"] == "en_atencion"


def test_espera_requiere_indicar_que_se_espera(client, assigned):
    run_as("responsable", "change_status", assigned, to_status="en_atencion")
    login(client, "responsable")
    response = change(client, assigned, "en_espera", reason="Esperando algo importante.")
    assert response.status_code == 422
    assert ticket_info(assigned)["status"] == "en_atencion"


def test_cierre_sin_solucion_conserva_el_motivo(client, assigned):
    run_as("responsable", "change_status", assigned, to_status="en_atencion")
    login(client, "responsable")
    reason = "No hay presupuesto para el técnico externo; queda fuera de uso."
    change(client, assigned, "cerrado_sin_solucion", reason=reason,
           attempts="Se cambió la tarjeta de video y se reacomodó la RAM.")
    info = ticket_info(assigned)
    assert info["status"] == "cerrado_sin_solucion" and info["closure_note"] == reason
    assert info["events"][-1]["reason"].startswith(reason)
    assert reason in client.get(f"/tickets/{assigned}").get_data(as_text=True)


# --- Criterio 4: duplicados y cancelaciones ----------------------------------------------

def test_duplicado_conserva_relacion_con_el_ticket_principal(client, assigned):
    copy = make_ticket(title="Misma falla reportada otra vez")
    login(client, "admin")
    response = change(client, copy, "duplicado", duplicate_folio=assigned.lower(),
                      reason="Es la misma falla reportada antes.")
    assert response.status_code == 302
    info = ticket_info(copy)
    assert info["status"] == "duplicado" and info["duplicate_of"] == assigned
    # El ticket principal también registra la relación
    main = ticket_info(assigned)
    assert main["events"][-1]["kind"] == "duplicado_vinculado"
    assert copy in client.get(f"/tickets/{assigned}").get_data(as_text=True)
    assert assigned in client.get(f"/tickets/{copy}").get_data(as_text=True)


@pytest.mark.parametrize("folio_value, message", [
    ("", "Escribe el folio"),
    ("MT-2026-99999", "No encontramos"),
    ("self", "sí mismo"),
])
def test_duplicado_invalido_se_rechaza(client, admin, requester, folio_value, message):
    folio = make_ticket()
    login(client, "admin")
    target = folio if folio_value == "self" else folio_value
    response = change(client, folio, "duplicado", duplicate_folio=target, reason="Motivo del duplicado.")
    assert response.status_code == 422
    assert message in response.get_data(as_text=True)
    assert ticket_info(folio)["status"] == "abierto"


def test_no_se_vincula_a_un_ticket_cancelado(client, admin, requester):
    cancelled = make_ticket(title="Ticket que se canceló")
    run_as("admin", "change_status", cancelled, to_status="cancelado", reason="Reportado por error.")
    folio = make_ticket()
    login(client, "admin")
    response = change(client, folio, "duplicado", duplicate_folio=cancelled, reason="Motivo del duplicado.")
    assert response.status_code == 422


def test_cancelacion_conserva_su_justificacion(client, admin, requester):
    folio = make_ticket()
    login(client, "solicitante")
    assert change(client, folio, "cancelado", reason="").status_code == 422
    response = change(client, folio, "cancelado", reason="Se reportó por error; el equipo funciona.")
    assert response.status_code == 302
    info = ticket_info(folio)
    assert info["status"] == "cancelado"
    assert info["closure_note"] == "Se reportó por error; el equipo funciona."


def test_solicitante_no_cancela_un_ticket_en_atencion(client, assigned):
    run_as("responsable", "change_status", assigned, to_status="en_atencion")
    login(client, "solicitante")
    assert change(client, assigned, "cancelado", reason="Ya no lo necesito, gracias.").status_code == 422


# --- Criterio 5: tiempos de atención, espera y fuera de servicio --------------------------

def _scenario_times():
    """Registro → 1 h sin asignar → 2 h asignado → 3 h en atención →
    5 h en espera → 1 h en atención → resuelto (equipo opera) → cerrado."""
    t0 = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)
    folio = make_ticket(when=t0, detected_at=t0 - timedelta(hours=2))
    h = lambda n: t0 + timedelta(hours=n)
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"), when=h(1))
    run_as("responsable", "change_status", folio, to_status="en_atencion", when=h(3))
    run_as("responsable", "change_status", folio, to_status="en_espera", wait_reason="refacciones",
           reason="Esperando la pieza de repuesto.", condition="operacion_limitada", when=h(6))
    run_as("responsable", "change_status", folio, to_status="en_atencion", when=h(11))
    run_as("responsable", "change_status", folio, to_status="resuelto", reason="Pieza cambiada y probada.",
           condition="opera_normal", when=h(12))
    run_as("solicitante", "change_status", folio, to_status="cerrado", when=h(13))
    return folio


def test_calculo_de_tiempos(app, admin, responsible, requester):
    folio = _scenario_times()
    with in_app():
        ticket = db.session.execute(db.select(Ticket).where(Ticket.folio == folio)).scalar_one()
        times = workflow.time_summary(ticket)
    hour = 3600
    assert times["unassigned"] == 1 * hour
    assert times["assigned_idle"] == 2 * hour
    assert times["attention"] == 4 * hour           # 3 h + 1 h
    assert times["waiting"] == 5 * hour
    assert times["waiting_by_reason"] == {"Refacciones o compra": 5 * hour}
    assert times["resolved_pending"] == 1 * hour
    assert times["total"] == 13 * hour
    # Fuera de servicio desde que se detectó (2 h antes del registro) hasta que quedó con operación limitada
    assert times["out_of_service"] == 8 * hour
    assert times["limited"] == 6 * hour
    assert times["is_open"] is False


def test_tiempos_se_muestran_en_el_detalle(client, admin, responsible, requester):
    folio = _scenario_times()
    login(client, "solicitante")
    html = client.get(f"/tickets/{folio}").get_data(as_text=True)
    assert "Tiempos" in html and "4 h" in html and "5 h" in html and "8 h" in html


def test_formato_de_duraciones():
    assert workflow.format_duration(0) == "—"
    assert workflow.format_duration(30) == "menos de 1 min"
    assert workflow.format_duration(15 * 60) == "15 min"
    assert workflow.format_duration(2 * 3600 + 15 * 60) == "2 h 15 min"
    assert workflow.format_duration(3 * 86400 + 4 * 3600) == "3 d 4 h"


# --- Vistas del listado y pendientes del inicio ------------------------------------------

def test_vistas_del_listado_por_estado(client, assigned):
    unassigned = make_ticket(title="Ticket todavía sin responsable")
    cancelled = make_ticket(title="Ticket cancelado por error")
    run_as("admin", "change_status", cancelled, to_status="cancelado", reason="Se reportó por error.")
    login(client, "admin")
    activos = client.get("/tickets").get_data(as_text=True)          # vista por defecto
    assert assigned in activos and unassigned in activos and cancelled not in activos
    sin_asignar = client.get("/tickets?vista=sin_asignar").get_data(as_text=True)
    assert unassigned in sin_asignar and assigned not in sin_asignar
    cerrados = client.get("/tickets?vista=cerrados").get_data(as_text=True)
    assert cancelled in cerrados and assigned not in cerrados
    # Filtrar por estado busca en todos, aunque sea un estado final
    assert cancelled in client.get("/tickets?estado=cancelado").get_data(as_text=True)


def test_vista_asignados_a_mi(client, assigned):
    other = make_ticket(title="Ticket de otra persona")
    login(client, "responsable")
    html = client.get("/tickets?vista=mios").get_data(as_text=True)
    assert assigned in html and other not in html


def test_inicio_muestra_lo_que_requiere_mi_accion(client, assigned):
    login(client, "responsable")
    html = client.get("/").get_data(as_text=True)
    assert "Para atender" in html and assigned in html and "Iniciar atención" in html
    run_as("responsable", "change_status", assigned, to_status="en_atencion")
    run_as("responsable", "change_status", assigned, to_status="resuelto", reason="Se cambió la pieza dañada.")
    client.post("/logout")
    login(client, "solicitante")
    html = client.get("/").get_data(as_text=True)
    assert assigned in html and "Confirmar solución" in html
