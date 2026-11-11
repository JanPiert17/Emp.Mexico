"""HU-03 Usuarios y roles."""

from conftest import PASSWORD, count_users, find, in_app, login, reload

from app.auth.permissions import Role
from app.users import services


def new_user_data(**changes):
    data = {
        "username": "nuevo.usuario",
        "full_name": "Nuevo Usuario",
        "email": "nuevo@ejemplo.com",
        "area": "Diseño",
        "role": Role.REQUESTER,
        "password": "Segura#2026",
        "confirm": "Segura#2026",
    }
    data.update(changes)
    return data


# Criterio 1: el administrador registra y actualiza usuarios
def test_administrador_registra_usuario(client, admin):
    login(client, "admin")
    response = client.post("/usuarios/nuevo", data=new_user_data(username="Nuevo.Usuario"))
    assert response.status_code == 302

    user = find("nuevo.usuario")
    assert user is not None
    assert user.role == Role.REQUESTER
    assert user.is_active is True
    assert user.password_hash != "Segura#2026"
    assert user.password_hash.startswith("scrypt:")  # solo se guarda el hash
    assert user.check_password("Segura#2026")


def test_usuario_creado_puede_iniciar_sesion(client, admin):
    login(client, "admin")
    client.post("/usuarios/nuevo", data=new_user_data())
    client.post("/logout")
    assert login(client, "nuevo@ejemplo.com", "Segura#2026").status_code == 302


def test_administrador_actualiza_usuario(client, admin, requester):
    login(client, "admin")
    response = client.post(
        f"/usuarios/{requester.id}/editar",
        data={"username": "solicitante", "full_name": "Nombre Corregido", "area": "Sistemas", "role": Role.RESPONSIBLE},
    )
    assert response.status_code == 302
    user = reload(requester)
    assert user.full_name == "Nombre Corregido"
    assert user.area == "Sistemas"
    assert user.role == Role.RESPONSIBLE


def test_validaciones_del_formulario(client, admin):
    login(client, "admin")
    cases = [
        new_user_data(username="ab"),
        new_user_data(username="con espacios"),
        new_user_data(full_name=""),
        new_user_data(email="no-es-correo"),
        new_user_data(role="superusuario"),
        new_user_data(password="corta1", confirm="corta1"),
        new_user_data(password="SoloLetras", confirm="SoloLetras"),
        new_user_data(confirm="Diferente2026!"),
    ]
    for data in cases:
        response = client.post("/usuarios/nuevo", data=data)
        assert response.status_code == 200, data
    assert find("nuevo.usuario") is None


# Criterio 2: no se permiten identificadores de acceso duplicados
def test_no_permite_usuario_duplicado_sin_importar_mayusculas(client, admin, requester):
    login(client, "admin")
    response = client.post("/usuarios/nuevo", data=new_user_data(username="SOLICITANTE"))
    assert response.status_code == 200
    assert "Ya existe un usuario con ese identificador" in response.get_data(as_text=True)
    assert count_users() == 2


def test_no_permite_correo_duplicado(client, admin, make_user):
    make_user("otro", email="repetido@ejemplo.com")
    login(client, "admin")
    response = client.post("/usuarios/nuevo", data=new_user_data(email="REPETIDO@ejemplo.com"))
    assert "Ya existe un usuario con ese correo" in response.get_data(as_text=True)
    assert find("nuevo.usuario") is None


def test_editar_no_permite_tomar_usuario_existente(client, admin, requester, responsible):
    login(client, "admin")
    response = client.post(
        f"/usuarios/{requester.id}/editar",
        data={"username": "responsable", "full_name": "X", "role": Role.REQUESTER},
    )
    assert response.status_code == 200
    assert reload(requester).username == "solicitante"


# Criterio 3: el administrador activa o desactiva una cuenta
def test_administrador_desactiva_y_activa_cuenta(client, admin, requester):
    login(client, "admin")
    client.post(f"/usuarios/{requester.id}/desactivar")
    assert reload(requester).is_active is False
    client.post(f"/usuarios/{requester.id}/activar")
    assert reload(requester).is_active is True


# Criterio 4: una cuenta inactiva no puede iniciar sesión
def test_cuenta_desactivada_no_inicia_sesion(client, admin, requester):
    login(client, "admin")
    client.post(f"/usuarios/{requester.id}/desactivar")
    client.post("/logout")
    assert login(client, "solicitante").status_code == 401


def test_desactivar_cierra_la_sesion_abierta(client, admin, requester):
    requester_client = client.application.test_client()
    login(requester_client, "solicitante")
    assert requester_client.get("/").status_code == 200

    login(client, "admin")
    client.post(f"/usuarios/{requester.id}/desactivar")
    assert requester_client.get("/").status_code == 302


# Reglas definidas por el equipo
def test_las_cuentas_no_se_eliminan(client, admin, requester):
    login(client, "admin")
    assert client.delete(f"/usuarios/{requester.id}").status_code in (404, 405)
    assert client.post(f"/usuarios/{requester.id}/eliminar").status_code == 404
    assert reload(requester) is not None


def test_administrador_no_puede_desactivarse_a_si_mismo(client, admin, make_user):
    make_user("admin2", Role.ADMIN)
    login(client, "admin")
    response = client.post(f"/usuarios/{admin.id}/desactivar", follow_redirects=True)
    assert "No puedes desactivar tu propia cuenta" in response.get_data(as_text=True)
    assert reload(admin).is_active is True


def test_administrador_no_puede_cambiar_su_propio_rol(client, admin, make_user):
    make_user("admin2", Role.ADMIN)
    login(client, "admin")
    client.post(f"/usuarios/{admin.id}/editar", data={"username": "admin", "full_name": "Admin", "role": Role.REQUESTER})
    assert reload(admin).role == Role.ADMIN


def test_siempre_queda_un_administrador_activo(client, admin, make_user):
    other_admin = make_user("admin2", Role.ADMIN)
    login(client, "admin2")
    # admin2 desactiva a admin: permitido, porque admin2 sigue activo
    client.post(f"/usuarios/{admin.id}/desactivar")
    assert reload(admin).is_active is False
    # Ahora admin2 es el único administrador activo: no se puede desactivar
    # (aunque la orden llegue por otra vía distinta a la interfaz)
    with in_app():
        from app.extensions import db
        from app.models import User

        target = db.session.get(User, other_admin.id)
        actor = db.session.get(User, admin.id)
        try:
            services.set_active(target, False, actor=actor)
        except services.UserRuleError as error:
            assert "al menos un administrador activo" in error.message
        else:
            raise AssertionError("Se permitió dejar el sistema sin administradores")
    assert reload(other_admin).is_active is True


def test_restablecer_contrasena_cierra_sesiones(client, admin, requester):
    requester_client = client.application.test_client()
    login(requester_client, "solicitante")

    login(client, "admin")
    response = client.post(f"/usuarios/{requester.id}/contrasena", data={"password": "Nueva2026!", "confirm": "Nueva2026!"})
    assert response.status_code == 302
    assert requester_client.get("/").status_code == 302
    assert login(requester_client, "solicitante", PASSWORD).status_code == 401
    assert login(requester_client, "solicitante", "Nueva2026!").status_code == 302


def test_listado_filtra_por_rol_estado_y_texto(client, admin, responsible, make_user):
    make_user("baja", Role.REQUESTER, active=False, area="Diseño")
    login(client, "admin")
    body = client.get("/usuarios?estado=inactivos").get_data(as_text=True)
    assert "mono\">baja</span>" in body and "mono\">responsable</span>" not in body
    body = client.get(f"/usuarios?rol={Role.RESPONSIBLE}").get_data(as_text=True)
    assert "mono\">responsable</span>" in body and "mono\">baja</span>" not in body
    body = client.get("/usuarios?q=diseño").get_data(as_text=True)
    assert "mono\">baja</span>" in body and "mono\">admin</span>" not in body
