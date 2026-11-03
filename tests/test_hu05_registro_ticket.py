"""HU-05 Registro de ticket con evidencias."""

import io
import re
from datetime import datetime, timedelta

import pytest
from conftest import count, get_ticket, in_app, login, make_area, make_equipment, upload_folder

from app.extensions import db
from app.models import Equipment, Ticket, TicketAttachment

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PDF = b"%PDF-1.4\n" + b"0" * 64


def ticket_data(equipment, **changes):
    data = {
        "equipment_id": str(equipment),
        "request_type": "correctivo",
        "title": "La impresora no arrastra el filamento",
        "description": "El motor gira pero el filamento no avanza desde ayer.",
        "equipment_condition": "fuera_de_servicio",
        "priority": "media",
        "detected_by": "Sofía",
        "detected_at": "",
    }
    data.update(changes)
    return data


def post_ticket(client, data, files=None):
    payload = dict(data)
    if files:
        payload["evidence"] = [(io.BytesIO(content), name) for name, content in files]
    return client.post("/tickets/nuevo", data=payload, content_type="multipart/form-data")


def folio_from(response):
    return response.headers["Location"].rsplit("/", 1)[-1]


# --- Criterios 1 y 4: registrar un ticket para un equipo activo -------------------------------

@pytest.mark.parametrize("username", ["admin", "responsable", "solicitante"])
def test_usuario_autenticado_registra_ticket(client, admin, responsible, requester, username):
    item = make_equipment()
    login(client, username)
    response = post_ticket(client, ticket_data(item))
    assert response.status_code == 302
    ticket = get_ticket(folio_from(response))
    assert ticket["status"] == "abierto"
    assert ticket["events"] == ["registrado"]


def test_ticket_guarda_el_area_del_equipo(client, requester):
    area = make_area("Diseño")
    item = make_equipment(area_id=area)
    login(client, "solicitante")
    ticket = get_ticket(folio_from(post_ticket(client, ticket_data(item))))
    assert ticket["area_id"] == area


def test_formulario_puede_preseleccionar_equipo(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    html = client.get(f"/tickets/nuevo?equipo={item}").get_data(as_text=True)
    assert re.search(rf'<option selected value="{item}"|<option value="{item}" selected', html)


def test_sin_sesion_no_registra(client):
    item = make_equipment()
    response = post_ticket(client, ticket_data(item))
    assert response.status_code == 302 and "/login" in response.headers["Location"]
    assert count(Ticket) == 0


# --- Criterio 3: folio único ----------------------------------------------------------

def test_cada_ticket_recibe_un_folio_unico(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    folios = [folio_from(post_ticket(client, ticket_data(item))) for _ in range(3)]
    year = datetime.now().year
    assert folios == [f"MT-{year}-00001", f"MT-{year}-00002", f"MT-{year}-00003"]


def test_el_folio_se_muestra_al_registrar(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    html = post_ticket(client, ticket_data(item)).status_code and client.get("/tickets").get_data(as_text=True)
    assert "MT-" in html


# --- Criterio 2: validar la información obligatoria -----------------------------------------------------

@pytest.mark.parametrize(
    "field, value",
    [("equipment_id", "0"), ("title", ""), ("title", "abc"), ("description", "corta"),
     ("equipment_condition", ""), ("priority", ""), ("priority", "urgentisima"), ("detected_by", "")],
)
def test_datos_obligatorios_invalidos_no_registran(client, requester, field, value):
    item = make_equipment()
    login(client, "solicitante")
    response = post_ticket(client, ticket_data(item, **{field: value}))
    assert response.status_code == 200
    assert count(Ticket) == 0


def test_equipo_inactivo_no_admite_tickets(client, requester):
    item = make_equipment(active=False)
    login(client, "solicitante")
    response = post_ticket(client, ticket_data(item))
    assert response.status_code == 200 and count(Ticket) == 0


def test_fecha_de_deteccion_futura_se_rechaza(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    future = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    response = post_ticket(client, ticket_data(item, detected_at=future))
    assert "no puede ser futura" in response.get_data(as_text=True)
    assert count(Ticket) == 0


def test_el_solicitante_es_quien_registra_aunque_se_envie_otro(client, admin, requester):
    item = make_equipment()
    login(client, "solicitante")
    data = ticket_data(item, requester_id=str(admin.id), status="cerrado", assignee_id=str(admin.id))
    ticket = get_ticket(folio_from(post_ticket(client, data)))
    assert ticket["requester_id"] == requester.id and ticket["status"] == "abierto"


# --- Criterio 5: evidencia permitida y límite de 10 MB ---------------------------------------------------------------

def test_registra_ticket_con_evidencias(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    response = post_ticket(client, ticket_data(item), files=[("foto.png", PNG), ("cotizacion.pdf", PDF)])
    ticket = get_ticket(folio_from(response))
    names = [a[1] for a in ticket["attachments"]]
    assert names == ["foto.png", "cotizacion.pdf"]
    # Se guardan con nombre aleatorio, no con el nombre original
    stored = [a[2] for a in ticket["attachments"]]
    assert all((upload_folder() / name).exists() for name in stored)
    assert not any("foto" in name for name in stored)


def test_tipo_no_permitido_se_rechaza(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    response = post_ticket(client, ticket_data(item), files=[("script.exe", b"MZ" + b"\x00" * 20)])
    assert "no es un tipo permitido" in response.get_data(as_text=True)
    assert count(Ticket) == 0


def test_archivo_renombrado_se_detecta_por_su_contenido(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    response = post_ticket(client, ticket_data(item), files=[("foto.jpg", b"<html>no soy imagen</html>")])
    assert response.status_code == 200
    assert count(Ticket) == 0


def test_archivo_mayor_a_10_mb_se_rechaza_sin_guardar_nada(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    big = JPG + b"\x00" * (10 * 1024 * 1024)
    response = post_ticket(client, ticket_data(item), files=[("ok.png", PNG), ("grande.jpg", big)])
    assert response.status_code == 200
    assert "10 MB" in response.get_data(as_text=True)
    assert count(Ticket) == 0 and count(TicketAttachment) == 0
    assert not upload_folder().exists() or not any(upload_folder().iterdir())


def test_mas_de_cinco_archivos_se_rechaza(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    files = [(f"foto{i}.png", PNG) for i in range(6)]
    response = post_ticket(client, ticket_data(item), files=files)
    assert "máximo 5 archivos" in response.get_data(as_text=True)
    assert count(Ticket) == 0


# --- Refinado (brief): la evidencia solo la descargan personas autorizadas ----------------------

def test_evidencia_solo_la_descargan_participantes(client, admin, requester, make_user):
    make_user("otro")
    item = make_equipment()
    login(client, "solicitante")
    ticket = get_ticket(folio_from(post_ticket(client, ticket_data(item), files=[("foto.png", PNG)])))
    url = f"/tickets/{ticket['folio']}/evidencias/{ticket['attachments'][0][0]}"

    response = client.get(url)
    assert response.status_code == 200 and response.data == PNG
    assert response.headers["Cache-Control"] == "private, no-store"
    client.post("/logout")

    login(client, "otro")
    assert client.get(url).status_code == 404
    client.post("/logout")

    login(client, "admin")
    assert client.get(url).status_code == 200
    client.post("/logout")

    assert client.get(url).status_code == 302  # sin sesión → login


def test_pdf_se_descarga_como_adjunto(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    ticket = get_ticket(folio_from(post_ticket(client, ticket_data(item), files=[("cotizacion.pdf", PDF)])))
    response = client.get(f"/tickets/{ticket['folio']}/evidencias/{ticket['attachments'][0][0]}")
    assert response.headers["Content-Disposition"].startswith("attachment")


def test_evidencia_de_otro_ticket_no_se_descarga_por_url(client, requester):
    item = make_equipment()
    login(client, "solicitante")
    first = get_ticket(folio_from(post_ticket(client, ticket_data(item), files=[("a.png", PNG)])))
    second = get_ticket(folio_from(post_ticket(client, ticket_data(item))))
    url = f"/tickets/{second['folio']}/evidencias/{first['attachments'][0][0]}"
    assert client.get(url).status_code == 404


def test_carpeta_de_evidencias_no_es_publica(app):
    static = app.static_folder
    assert not str(upload_folder().resolve()).startswith(str(__import__("pathlib").Path(static).resolve()))
