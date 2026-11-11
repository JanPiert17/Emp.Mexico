"""HU-09 Comentarios."""

import io
from datetime import datetime, timedelta, timezone

import pytest
from conftest import count, in_app, login, make_ticket, run_as, ticket_info, upload_folder, user_id
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.extensions import db
from app.models import TicketAttachment, TicketComment

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n" + b"0" * 64


def comment(client, folio, body="Se desmontó el cabezal y se encontró suciedad.", kind="diagnostico", files=None):
    data = {"body": body, "kind": kind}
    if files:
        data["evidence"] = [(io.BytesIO(content), name) for name, content in files]
    return client.post(f"/tickets/{folio}/comentarios", data=data, content_type="multipart/form-data")


@pytest.fixture
def assigned(admin, responsible, requester, make_user):
    make_user("ajeno")
    folio = make_ticket()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    return folio


# --- Criterio 1: un participante autorizado comenta ----------------------------------------

@pytest.mark.parametrize("username", ["solicitante", "responsable", "admin"])
def test_participantes_pueden_comentar(client, assigned, username):
    login(client, username)
    response = comment(client, assigned)
    assert response.status_code == 302 and "#comentario-" in response.headers["Location"]
    assert len(ticket_info(assigned)["comments"]) == 1


def test_quien_no_participa_no_comenta(client, assigned):
    login(client, "ajeno")
    assert comment(client, assigned).status_code == 404
    assert count(TicketComment) == 0


def test_responsable_anterior_ya_no_comenta(client, assigned, make_user):
    from app.auth.permissions import Role
    make_user("nuevo.resp", Role.RESPONSIBLE)
    run_as("admin", "assign", assigned, assignee_id=user_id("nuevo.resp"), reason="Cambio de responsable.")
    login(client, "responsable")
    assert comment(client, assigned).status_code == 422
    assert count(TicketComment) == 0


def test_comentario_vacio_o_tipo_invalido_se_rechaza(client, assigned):
    login(client, "responsable")
    assert comment(client, assigned, body="  ").status_code == 422
    assert comment(client, assigned, kind="chisme").status_code == 422
    assert count(TicketComment) == 0


def test_ticket_cerrado_no_admite_comentarios(client, assigned):
    run_as("solicitante", "change_status", assigned, to_status="cancelado", reason="Ya no se necesita.")
    login(client, "solicitante")
    assert comment(client, assigned).status_code == 422
    assert "ya no admite comentarios" in client.get(f"/tickets/{assigned}").get_data(as_text=True)


def test_sin_sesion_no_comenta(client, assigned):
    assert comment(client, assigned).status_code == 302
    assert count(TicketComment) == 0


# --- Criterio 2: autor y fecha registrados e inalterables -------------------------------------

def test_autor_y_fecha_los_pone_el_sistema(client, assigned):
    login(client, "solicitante")
    before = datetime.now(timezone.utc)
    client.post(f"/tickets/{assigned}/comentarios",
                data={"body": "Sigue fallando.", "kind": "nota", "author_id": str(user_id("admin")),
                      "created_at": "2020-01-01T00:00"})
    saved = ticket_info(assigned)["comments"][0]
    assert saved["author_id"] == user_id("solicitante")
    assert saved["created_at"] >= before - timedelta(seconds=5)


def test_no_hay_rutas_para_editar_o_borrar_comentarios(app):
    rules = [rule.rule for rule in app.url_map.iter_rules()]
    assert not any("comentarios/<" in rule for rule in rules)


@pytest.mark.parametrize("statement", [
    "UPDATE ticket_comments SET body = 'cambiado'",
    "UPDATE ticket_comments SET author_id = author_id, created_at = now()",
    "DELETE FROM ticket_comments",
    "UPDATE ticket_events SET reason = 'cambiado'",
    "DELETE FROM ticket_events",
])
def test_la_base_impide_modificar_el_historial(client, assigned, statement):
    login(client, "responsable")
    comment(client, assigned)
    with in_app():
        with pytest.raises(DBAPIError, match="no se puede modificar"):
            db.session.execute(text(statement))
        db.session.rollback()
    info = ticket_info(assigned)
    assert info["comments"][0]["body"] == "Se desmontó el cabezal y se encontró suciedad."


# --- Criterio 3: orden cronológico ----------------------------------------------------------

def test_seguimiento_en_orden_cronologico(client, assigned):
    login(client, "responsable")
    comment(client, assigned, body="Primero: diagnóstico del cabezal.")
    client.post(f"/tickets/{assigned}/estado", data={"to_status": "en_atencion"})
    comment(client, assigned, body="Segundo: limpieza del engrane.", kind="actividad")
    comment(client, assigned, body="Tercero: impresión de prueba correcta.", kind="prueba")
    html = client.get(f"/tickets/{assigned}").get_data(as_text=True)
    positions = [html.index(text) for text in (
        "registró el ticket", "asignó el ticket", "Primero: diagnóstico", "«En atención»",
        "Segundo: limpieza", "Tercero: impresión")]
    assert positions == sorted(positions)


def test_tipo_de_comentario_se_muestra(client, assigned):
    login(client, "responsable")
    comment(client, assigned, kind="prueba", body="Prueba de 30 minutos sin fallas.")
    html = client.get(f"/tickets/{assigned}").get_data(as_text=True)
    assert "tag-prueba" in html and "Prueba de 30 minutos sin fallas." in html


# --- Criterio 4: evidencias con límite de tamaño y permisos -----------------------------------

def test_comentario_con_evidencias(client, assigned):
    login(client, "responsable")
    response = comment(client, assigned, files=[("cabezal.png", PNG), ("cotizacion.pdf", PDF)])
    assert response.status_code == 302
    saved = ticket_info(assigned)["comments"][0]
    assert saved["files"] == ["cabezal.png", "cotizacion.pdf"]


def test_evidencia_mayor_a_10_mb_no_guarda_nada(client, assigned):
    login(client, "responsable")
    big = b"\xff\xd8\xff\xe0" + b"\x00" * (10 * 1024 * 1024)
    response = comment(client, assigned, files=[("ok.png", PNG), ("grande.jpg", big)])
    assert response.status_code == 422 and "10 MB" in response.get_data(as_text=True)
    assert count(TicketComment) == 0 and count(TicketAttachment) == 0
    assert not upload_folder().exists() or not any(upload_folder().iterdir())


@pytest.mark.parametrize("name, content", [("virus.exe", b"MZ" + b"\x00" * 20), ("foto.jpg", b"texto")])
def test_evidencia_no_permitida_se_rechaza(client, assigned, name, content):
    login(client, "responsable")
    assert comment(client, assigned, files=[(name, content)]).status_code == 422
    assert count(TicketComment) == 0


def test_evidencia_de_comentario_respeta_permisos(client, assigned):
    login(client, "responsable")
    comment(client, assigned, files=[("cabezal.png", PNG)])
    with in_app():
        attachment_id = db.session.execute(db.select(TicketAttachment.id)).scalar_one()
    url = f"/tickets/{assigned}/evidencias/{attachment_id}"
    assert client.get(url).data == PNG
    client.post("/logout")
    login(client, "solicitante")
    assert client.get(url).status_code == 200
    client.post("/logout")
    login(client, "ajeno")
    assert client.get(url).status_code == 404
