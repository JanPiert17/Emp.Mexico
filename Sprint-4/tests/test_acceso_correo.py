"""Sprint 4: inicio de sesión con correo, política de contraseñas y hash."""

from datetime import datetime, timedelta, timezone

import pytest
from conftest import PASSWORD, email_of, find, in_app, login, reload

from app.auth import services as auth
from app.auth.credentials import email_problem, needs_rehash, password_problems
from app.auth.routes import INVALID_CREDENTIALS, TOO_MANY_ATTEMPTS
from app.extensions import db
from app.models import LoginAttempt, User
from werkzeug.security import generate_password_hash


# --- Correo ----------------------------------------------------------------------------

@pytest.mark.parametrize("email", ["ana@bajio.mx", "ana.lopez+mtto@empresa.com.mx", "  ANA@Bajio.MX  "])
def test_correos_validos(email):
    assert email_problem(email) is None


@pytest.mark.parametrize("email", ["", "ana", "ana@", "@bajio.mx", "ana@bajio", "ana@@bajio.mx", "ana lopez@bajio.mx",
                                   "ana..lopez@bajio.mx", "ana@-bajio.mx", "a" * 65 + "@bajio.mx"])
def test_correos_invalidos(email):
    assert email_problem(email) is not None


def test_login_con_correo_mal_escrito_no_consulta_la_base(client, requester):
    response = client.post("/login", data={"email": "no-es-correo", "password": PASSWORD})
    assert response.status_code == 200
    assert "Escribe un correo válido" in response.get_data(as_text=True)


def test_ya_no_se_inicia_sesion_con_el_usuario(client, requester):
    response = client.post("/login", data={"email": "solicitante", "password": PASSWORD})
    assert response.status_code == 200
    assert client.get("/").status_code == 302


# --- Contraseña --------------------------------------------------------------------------

@pytest.mark.parametrize("password, problem", [
    ("Corta1!", "entre 8 y 128"),
    ("sinmayuscula1!", "mayúscula"),
    ("SINMINUSCULA1!", "minúscula"),
    ("SinNumeros!!", "número"),
    ("SinSimbolo2026", "símbolo"),
    (" Espacios2026! ", "espacios"),
    ("Password2026!", "muy común"),
    ("Admin2026!", "muy común"),
])
def test_politica_de_contrasenas(password, problem):
    problems = password_problems(password)
    assert any(problem in p for p in problems), problems


def test_la_contrasena_no_puede_contener_datos_personales():
    assert password_problems("Rodriguez#2026", full_name="Laura Rodriguez")
    assert password_problems("Laura.perez#26", email="laura.perez@bajio.mx")
    assert password_problems("Segura#2026", full_name="Laura Rodriguez", email="laura@bajio.mx") == []


def test_solo_se_guarda_el_hash_scrypt(make_user):
    user = make_user("hash")
    assert user.password_hash != PASSWORD
    assert user.password_hash.startswith("scrypt:")
    assert PASSWORD not in user.password_hash


def test_dos_cuentas_con_la_misma_clave_tienen_hash_distinto(make_user):
    """La sal aleatoria hace que el mismo texto produzca hashes diferentes."""
    assert make_user("uno").password_hash != make_user("dos").password_hash


def test_hash_antiguo_se_actualiza_al_iniciar_sesion(client, make_user):
    user = make_user("antiguo")
    with in_app():
        stored = db.session.get(User, user.id)
        stored.password_hash = generate_password_hash(PASSWORD, method="pbkdf2:sha256")
        db.session.commit()
    assert needs_rehash(reload(user).password_hash)
    assert login(client, "antiguo").status_code == 302
    assert reload(user).password_hash.startswith("scrypt:")


# --- Bloqueo por intentos fallidos ----------------------------------------------------------

def test_cinco_intentos_fallidos_bloquean_el_correo(client, requester):
    for _ in range(5):
        assert login(client, "solicitante", "Equivocada#1").status_code == 401
    response = login(client, "solicitante")  # aunque ahora la contraseña sea correcta
    assert response.status_code == 429
    assert TOO_MANY_ATTEMPTS in response.get_data(as_text=True)
    assert client.get("/").status_code == 302


def test_el_bloqueo_no_revela_si_la_cuenta_existe(client, requester):
    for _ in range(5):
        login(client, "noexiste@prueba.example", "Equivocada#1")
    response = client.post("/login", data={"email": "noexiste@prueba.example", "password": PASSWORD})
    assert response.status_code == 429  # mismo trato que una cuenta real


def test_el_bloqueo_vence_a_los_15_minutos(app, requester):
    now = datetime.now(timezone.utc)
    with in_app():
        for _ in range(5):
            auth.authenticate(email_of("solicitante"), "Equivocada#1", now=now)
        assert auth.authenticate(email_of("solicitante"), PASSWORD, now=now + timedelta(minutes=5))[0] == "locked"
        result, user = auth.authenticate(email_of("solicitante"), PASSWORD, now=now + timedelta(minutes=16))
        assert result == "ok"


def test_inicio_correcto_reinicia_el_contador(client, requester):
    for _ in range(3):
        login(client, "solicitante", "Equivocada#1")
    assert login(client, "solicitante").status_code == 302
    with in_app():
        assert db.session.get(LoginAttempt, email_of("solicitante")) is None


def test_mensaje_generico_se_mantiene(client, requester):
    body = login(client, "solicitante", "Equivocada#1").get_data(as_text=True)
    assert INVALID_CREDENTIALS in body and "Correo o contraseña incorrectos." == INVALID_CREDENTIALS


# --- Mi cuenta: cambio de la propia contraseña --------------------------------------------

def test_cambiar_mi_contrasena(client, requester):
    login(client, "solicitante")
    response = client.post("/cuenta", data={"current": PASSWORD, "password": "Nueva#Clave26", "confirm": "Nueva#Clave26"})
    assert response.status_code == 302
    assert client.get("/").status_code == 200  # la sesión actual sigue abierta
    assert reload(requester).check_password("Nueva#Clave26")


def test_cambiar_contrasena_cierra_otras_sesiones(app, requester):
    other = app.test_client()
    login(other, "solicitante")
    mine = app.test_client()
    login(mine, "solicitante")
    mine.post("/cuenta", data={"current": PASSWORD, "password": "Nueva#Clave26", "confirm": "Nueva#Clave26"})
    assert other.get("/").status_code == 302


@pytest.mark.parametrize("data", [
    {"current": "Equivocada#1", "password": "Nueva#Clave26", "confirm": "Nueva#Clave26"},
    {"current": PASSWORD, "password": "debil", "confirm": "debil"},
    {"current": PASSWORD, "password": "Nueva#Clave26", "confirm": "Otra#Clave26"},
])
def test_cambio_de_contrasena_invalido(client, requester, data):
    login(client, "solicitante")
    assert client.post("/cuenta", data=data).status_code == 200
    assert reload(requester).check_password(PASSWORD)


def test_administrador_no_puede_poner_contrasena_debil(client, admin, requester):
    login(client, "admin")
    response = client.post(f"/usuarios/{requester.id}/contrasena", data={"password": "debil123", "confirm": "debil123"})
    assert response.status_code == 200
    assert reload(requester).check_password(PASSWORD)


def test_correo_obligatorio_al_crear_usuario(client, admin):
    login(client, "admin")
    data = {"username": "sin.correo", "full_name": "Sin Correo", "email": "", "area": "", "role": "solicitante",
            "password": "Segura#2026", "confirm": "Segura#2026"}
    assert client.post("/usuarios/nuevo", data=data).status_code == 200
    assert find("sin.correo") is None
