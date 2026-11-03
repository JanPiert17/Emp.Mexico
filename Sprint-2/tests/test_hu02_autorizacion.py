"""HU-02 Autorización por rol."""

import pytest
from conftest import PASSWORD, login, reload

from app import create_app
from app.auth.permissions import ROLE_PERMISSIONS, Permission, Role
from config import TestConfig

NEW_USER = {
    "username": "intruso",
    "full_name": "Usuario Intruso",
    "email": "",
    "area": "",
    "role": Role.ADMIN,
    "password": "Intruso2026!",
    "confirm": "Intruso2026!",
}


# Criterio 1: una persona autorizada puede realizar sus acciones
def test_administrador_accede_a_usuarios(client, admin):
    login(client, "admin")
    assert client.get("/usuarios").status_code == 200
    assert client.get("/usuarios/nuevo").status_code == 200


def test_menu_muestra_usuarios_solo_al_administrador(client, admin, requester):
    login(client, "admin")
    assert 'href="/usuarios"' in client.get("/").get_data(as_text=True)
    client.post("/logout")
    login(client, "solicitante")
    assert 'href="/usuarios"' not in client.get("/").get_data(as_text=True)


# Criterio 2: sin permiso no se consulta ni modifica información restringida
@pytest.mark.parametrize("username", ["responsable", "solicitante"])
def test_sin_permiso_no_consulta_usuarios(client, admin, responsible, requester, username):
    login(client, username)
    for url in ("/usuarios", "/usuarios/nuevo", f"/usuarios/{admin.id}/editar", f"/usuarios/{admin.id}/contrasena"):
        assert client.get(url).status_code == 403


# Criterio 3: una operación no autorizada se rechaza sin alterar los datos
@pytest.mark.parametrize("username", ["responsable", "solicitante"])
def test_crear_usuario_sin_permiso_no_altera_datos(client, admin, responsible, requester, username):
    login(client, username)
    response = client.post("/usuarios/nuevo", data=NEW_USER)
    assert response.status_code == 403
    login(client, "admin")
    assert "intruso" not in client.get("/usuarios").get_data(as_text=True)


def test_desactivar_sin_permiso_no_altera_datos(client, admin, requester):
    login(client, "solicitante")
    assert client.post(f"/usuarios/{admin.id}/desactivar").status_code == 403
    assert reload(admin).is_active is True


def test_cambiar_rol_sin_permiso_no_altera_datos(client, admin, requester):
    login(client, "solicitante")
    data = {"username": "solicitante", "full_name": "X", "role": Role.ADMIN}
    assert client.post(f"/usuarios/{requester.id}/editar", data=data).status_code == 403
    assert reload(requester).role == Role.REQUESTER


def test_cambiar_contrasena_ajena_sin_permiso_no_altera_datos(client, admin, requester):
    login(client, "solicitante")
    data = {"password": "Hackeo2026!", "confirm": "Hackeo2026!"}
    assert client.post(f"/usuarios/{admin.id}/contrasena", data=data).status_code == 403
    assert reload(admin).check_password(PASSWORD)


# Criterio 4: las reglas se aplican aunque se acceda directo a la función
def test_acceso_directo_sin_sesion_no_altera_datos(client, admin):
    assert client.post(f"/usuarios/{admin.id}/desactivar").status_code == 302
    assert client.post("/usuarios/nuevo", data=NEW_USER).status_code == 302
    assert reload(admin).is_active is True


def test_permiso_retirado_se_aplica_de_inmediato(client, admin, make_user):
    second_admin = make_user("admin2", Role.ADMIN)
    login(client, "admin2")
    assert client.get("/usuarios").status_code == 200

    other = client.application.test_client()
    login(other, "admin")
    other.post(
        f"/usuarios/{second_admin.id}/editar",
        data={"username": "admin2", "full_name": "Admin 2", "role": Role.REQUESTER},
    )
    assert client.get("/usuarios").status_code == 403


def test_formularios_exigen_token_csrf_en_produccion(admin):
    class CsrfConfig(TestConfig):
        WTF_CSRF_ENABLED = True

    app = create_app(CsrfConfig)
    client = app.test_client()
    login(client, "admin")  # sin token: el login se rechaza
    assert client.get("/usuarios").status_code == 302


def test_solo_el_administrador_tiene_permiso_de_gestionar_usuarios():
    assert Permission.MANAGE_USERS in ROLE_PERMISSIONS[Role.ADMIN]
    assert Permission.MANAGE_USERS not in ROLE_PERMISSIONS[Role.RESPONSIBLE]
    assert Permission.MANAGE_USERS not in ROLE_PERMISSIONS[Role.REQUESTER]
