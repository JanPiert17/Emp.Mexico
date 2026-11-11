"""HU-06 Consulta de tickets."""

import pytest
from conftest import in_app, login, make_area, make_equipment

from app.auth.permissions import Role
from app.extensions import db
from app.models import Ticket, User
from app.tickets.services import create_ticket


def new_ticket(username, equipment_id, title="Falla de prueba registrada", priority="media",
               kind="correctivo", assignee=None):
    """Crea un ticket directamente con el servicio (sin pasar por la pantalla)."""
    with in_app():
        actor = db.session.execute(db.select(User).where(User.username == username)).scalar_one()
        ticket = create_ticket(
            actor=actor,
            data={
                "equipment_id": equipment_id,
                "request_type": kind,
                "title": title,
                "description": "Descripción suficientemente larga de la falla.",
                "equipment_condition": "operacion_limitada",
                "priority": priority,
                "detected_by": actor.full_name,
                "detected_at": None,
            },
            files=[],
        )
        if assignee:
            ticket.assignee_id = db.session.execute(db.select(User.id).where(User.username == assignee)).scalar_one()
            ticket.status = "asignado"
            db.session.commit()
        return ticket.folio


@pytest.fixture
def scenario(admin, responsible, requester, make_user):
    """Tres tickets: uno del solicitante, uno del admin asignado al
    responsable y uno de otra persona sin relación con los demás."""
    make_user("otro")
    diseno, taller = make_area("Diseño"), make_area("Taller")
    printer = make_equipment("IMP3D-01", "Impresora 3D", area_id=diseno)
    drill = make_equipment("TAL-01", "Taladro", area_id=taller)
    return {
        "mine": new_ticket("solicitante", printer, "La impresora no jala filamento", priority="alta"),
        "assigned": new_ticket("admin", drill, "Taladro con ruido extraño", priority="critica", assignee="responsable"),
        "other": new_ticket("otro", drill, "Taladro sin cable", priority="baja", kind="preventivo"),
        "printer": printer,
        "drill": drill,
        "diseno": diseno,
    }


# --- Criterio 1: cada quien consulta solo lo que le corresponde --------------------------

def test_solicitante_ve_solo_sus_tickets(client, scenario):
    login(client, "solicitante")
    html = client.get("/tickets").get_data(as_text=True)
    assert scenario["mine"] in html
    assert scenario["assigned"] not in html and scenario["other"] not in html


def test_responsable_ve_los_que_tiene_asignados(client, scenario):
    login(client, "responsable")
    html = client.get("/tickets").get_data(as_text=True)
    assert scenario["assigned"] in html
    assert scenario["mine"] not in html and scenario["other"] not in html


def test_administrador_ve_todos(client, scenario):
    login(client, "admin")
    html = client.get("/tickets").get_data(as_text=True)
    assert all(scenario[key] in html for key in ("mine", "assigned", "other"))


def test_ticket_ajeno_responde_404_aunque_se_conozca_el_folio(client, scenario):
    login(client, "solicitante")
    assert client.get(f"/tickets/{scenario['other']}").status_code == 404
    assert client.get(f"/tickets/{scenario['mine']}").status_code == 200


def test_filtros_no_revelan_personas_ajenas(client, scenario):
    login(client, "solicitante")
    html = client.get("/tickets").get_data(as_text=True)
    assert "Otro" not in html and "Taladro" not in html


def test_historial_del_equipo_respeta_permisos(client, scenario):
    login(client, "solicitante")
    html = client.get(f"/equipos/{scenario['drill']}").get_data(as_text=True)
    assert scenario["assigned"] not in html and scenario["other"] not in html


# --- Criterio 2: búsqueda por folio ----------------------------------------------------------

def test_busca_por_folio_completo_o_solo_numero(client, scenario):
    login(client, "admin")
    folio = scenario["other"]
    response = client.get(f"/tickets/buscar?folio={folio.lower()}")
    assert response.headers["Location"].endswith(f"/tickets/{folio}")
    number = int(folio.rsplit("-", 1)[-1])
    response = client.get(f"/tickets/buscar?folio={number}")
    assert response.headers["Location"].endswith(f"/tickets/{folio}")


def test_busqueda_de_folio_ajeno_no_lo_revela(client, scenario):
    login(client, "solicitante")
    response = client.get(f"/tickets/buscar?folio={scenario['other']}", follow_redirects=True)
    assert "No encontramos un ticket" in response.get_data(as_text=True)


def test_folio_en_minusculas_abre_el_detalle(client, scenario):
    login(client, "solicitante")
    assert client.get(f"/tickets/{scenario['mine'].lower()}").status_code == 200


# --- Criterio 3: filtros combinables -----------------------------------------------------------

def test_filtra_por_prioridad(client, scenario):
    login(client, "admin")
    html = client.get("/tickets?prioridad=critica").get_data(as_text=True)
    assert scenario["assigned"] in html and scenario["mine"] not in html


def test_filtra_por_equipo_y_tipo_a_la_vez(client, scenario):
    login(client, "admin")
    html = client.get(f"/tickets?equipo={scenario['drill']}&tipo=preventivo").get_data(as_text=True)
    assert scenario["other"] in html and scenario["assigned"] not in html and scenario["mine"] not in html


def test_filtra_por_area(client, scenario):
    login(client, "admin")
    html = client.get(f"/tickets?area={scenario['diseno']}").get_data(as_text=True)
    assert scenario["mine"] in html and scenario["other"] not in html


def test_filtra_por_responsable_y_sin_asignar(client, scenario, responsible):
    login(client, "admin")
    html = client.get(f"/tickets?responsable={responsible.id}").get_data(as_text=True)
    assert scenario["assigned"] in html and scenario["mine"] not in html
    html = client.get("/tickets?responsable=sin").get_data(as_text=True)
    assert scenario["assigned"] not in html and scenario["mine"] in html


def test_filtra_por_solicitante_y_estado(client, scenario, requester):
    login(client, "admin")
    html = client.get(f"/tickets?solicitante={requester.id}&estado=abierto").get_data(as_text=True)
    assert scenario["mine"] in html and scenario["other"] not in html
    html = client.get("/tickets?estado=asignado").get_data(as_text=True)
    assert scenario["assigned"] in html and scenario["mine"] not in html


def test_busqueda_por_texto(client, scenario):
    login(client, "admin")
    html = client.get("/tickets?q=filamento").get_data(as_text=True)
    assert scenario["mine"] in html and scenario["assigned"] not in html


def test_filtros_invalidos_se_ignoran(client, scenario):
    login(client, "admin")
    response = client.get("/tickets?prioridad=xyz&equipo=abc&estado=';DROP")
    assert response.status_code == 200
    assert scenario["other"] in response.get_data(as_text=True)


# --- Criterio 4: el detalle muestra la información del ticket ---------------------------------

def test_detalle_muestra_datos_y_historial(client, scenario):
    login(client, "responsable")
    html = client.get(f"/tickets/{scenario['assigned']}").get_data(as_text=True)
    for text in ("Taladro con ruido extraño", "TAL-01", "Taller", "Crítica", "Asignado", "registró el ticket"):
        assert text in html


def test_ticket_conserva_el_area_aunque_el_equipo_cambie(client, scenario):
    nueva = make_area("Integración")
    with in_app():
        from app.models import Equipment
        db.session.get(Equipment, scenario["printer"]).area_id = nueva
        db.session.commit()
    login(client, "solicitante")
    html = client.get(f"/tickets?area={scenario['diseno']}").get_data(as_text=True)
    assert scenario["mine"] in html


def test_listado_paginado(client, admin):
    item = make_equipment()
    for i in range(25):
        new_ticket("admin", item, f"Falla número {i:02d} registrada")
    login(client, "admin")
    first = client.get("/tickets").get_data(as_text=True)
    second = client.get("/tickets?page=2").get_data(as_text=True)
    assert "Página 1 de 2" in first and "Falla número 00" not in first
    assert "Falla número 00" in second
