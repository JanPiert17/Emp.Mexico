"""HU-01 Autenticación."""

from conftest import PASSWORD, email_of, login, logout, reload

from app.auth.routes import INACTIVE_ACCOUNT, INVALID_CREDENTIALS


# Criterio 1: un usuario activo con credenciales válidas puede iniciar sesión
def test_usuario_activo_inicia_sesion(client, requester):
    response = login(client, "solicitante")
    assert response.status_code == 302
    assert response.headers["Location"] == "/"
    assert client.get("/").status_code == 200


def test_correo_no_distingue_mayusculas_ni_espacios(client, requester):
    response = login(client, "  SoliCitante@Prueba.EXAMPLE ")
    assert response.status_code == 302


def test_registra_fecha_del_ultimo_acceso(client, requester):
    assert requester.last_login_at is None
    login(client, "solicitante")
    assert reload(requester).last_login_at is not None


# Criterio 2: las credenciales inválidas no revelan qué dato falló
def test_contrasena_incorrecta_muestra_mensaje_generico(client, requester):
    response = login(client, "solicitante", "OtraClave123")
    assert response.status_code == 401
    assert INVALID_CREDENTIALS in response.get_data(as_text=True)


def test_usuario_inexistente_muestra_el_mismo_mensaje(client, requester):
    wrong_password = login(client, "solicitante", "OtraClave123").get_data(as_text=True)
    unknown_user = login(client, "noexiste", PASSWORD).get_data(as_text=True)
    assert INVALID_CREDENTIALS in wrong_password
    assert INVALID_CREDENTIALS in unknown_user
    assert "no existe" not in unknown_user.lower()


def test_campos_vacios_no_inician_sesion(client, requester):
    response = login(client, "", "")
    assert response.status_code == 200
    assert client.get("/").status_code == 302


# Criterio 3: una cuenta inactiva no puede iniciar sesión
def test_cuenta_inactiva_no_inicia_sesion(client, make_user):
    make_user("inactivo", active=False)
    response = login(client, "inactivo")
    assert response.status_code == 401
    assert INACTIVE_ACCOUNT in response.get_data(as_text=True)
    assert client.get("/").status_code == 302


def test_cuenta_inactiva_con_clave_incorrecta_no_revela_su_estado(client, make_user):
    make_user("inactivo", active=False)
    body = login(client, "inactivo", "OtraClave123").get_data(as_text=True)
    assert INVALID_CREDENTIALS in body
    assert INACTIVE_ACCOUNT not in body


# Criterio 4: al cerrar sesión se pierde el acceso a las funciones protegidas
def test_cerrar_sesion_quita_el_acceso(client, admin):
    login(client, "admin")
    assert client.get("/usuarios").status_code == 200

    response = logout(client)
    assert response.status_code == 302
    assert client.get("/").status_code == 302
    assert client.get("/usuarios").status_code == 302


def test_cerrar_sesion_solo_acepta_post(client, requester):
    login(client, "solicitante")
    assert client.get("/logout").status_code == 405


def test_paginas_protegidas_redirigen_al_login(client):
    for url in ("/", "/usuarios", "/usuarios/nuevo"):
        response = client.get(url)
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]


def test_redireccion_posterior_solo_a_rutas_internas(client, requester):
    response = client.post(
        "/login?next=https://sitio-malicioso.com",
        data={"email": email_of("solicitante"), "password": PASSWORD},
    )
    assert response.headers["Location"] == "/"

    client.post("/logout")
    response = client.post("/login?next=/", data={"email": email_of("solicitante"), "password": PASSWORD})
    assert response.headers["Location"] == "/"


def test_paginas_protegidas_no_se_guardan_en_cache(client, requester):
    login(client, "solicitante")
    assert client.get("/").headers["Cache-Control"] == "private, no-store"
