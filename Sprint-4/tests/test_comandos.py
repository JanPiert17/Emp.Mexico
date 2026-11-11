"""Comandos de administración: crear-admin y datos-demo (instalación y demostración)."""

from conftest import count, in_app

from app.extensions import db
from app.models import Equipment, Ticket, TicketComment, User


def run(app, *args):
    return app.test_cli_runner().invoke(args=list(args))


def test_crear_admin_valida_la_contrasena(app):
    result = run(app, "crear-admin", "--correo", "jefe.ti@bajio.example", "--nombre", "Jefe de TI", "--contrasena", "corta")
    assert result.exit_code != 0 and "entre 8 y 128 caracteres" in result.output
    assert count(User) == 0


def test_crear_admin_crea_la_cuenta(app):
    result = run(app, "crear-admin", "--correo", "Jefe.TI@Bajio.example", "--nombre", "Jefe de TI", "--contrasena", "Segura2026!")
    assert result.exit_code == 0, result.output
    with in_app():
        user = db.session.execute(db.select(User).where(User.email == "jefe.ti@bajio.example")).scalar_one()
        assert user.is_admin and user.is_active and user.username == "jefe.ti"


def test_crear_admin_valida_el_correo(app):
    result = run(app, "crear-admin", "--correo", "jefe-sin-arroba", "--nombre", "Jefe de TI", "--contrasena", "Segura2026!")
    assert result.exit_code != 0 and "correo válido" in result.output
    assert count(User) == 0


def test_crear_admin_rechaza_correo_repetido(app):
    run(app, "crear-admin", "--correo", "jefe.ti@bajio.example", "--nombre", "Jefe de TI", "--contrasena", "Segura2026!")
    result = run(app, "crear-admin", "--correo", "JEFE.TI@bajio.example", "--usuario", "otro", "--nombre", "Otro",
                 "--contrasena", "Segura2026!")
    assert result.exit_code != 0
    assert count(User) == 1


def test_datos_demo_crea_los_casos_del_brief_con_su_seguimiento(app):
    result = run(app, "datos-demo")
    assert result.exit_code == 0, result.output
    assert count(User) == 4 and count(Equipment) == 17
    with in_app():
        status = dict(db.session.execute(db.select(Ticket.title, Ticket.status)).all())
    assert status["Las baterías del no-break ya no retienen carga"] == "cerrado"
    assert status["El cabezal de la impresora no arrastra el filamento"] == "resuelto"
    assert status["La impresora 3D no saca filamento"] == "duplicado"
    assert status["La computadora de diseño enciende pero no da video"] == "cerrado_sin_solucion"
    assert status["Purga y revisión mensual de la compresora"] == "abierto"
    assert count(TicketComment) >= 8


def test_datos_demo_se_puede_repetir_sin_duplicar(app):
    run(app, "datos-demo")
    before = (count(User), count(Equipment), count(Ticket), count(TicketComment))
    result = run(app, "datos-demo")
    assert result.exit_code == 0
    assert (count(User), count(Equipment), count(Ticket), count(TicketComment)) == before
