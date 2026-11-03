"""Configuración común de las pruebas.

Las pruebas usan una base PostgreSQL aparte (TEST_DATABASE_URL), que se vacía
antes de cada prueba. Nunca apuntar TEST_DATABASE_URL a la base real.

Importante: las peticiones del cliente de prueba deben hacerse SIN un
contexto de aplicación abierto, igual que en el servidor real. Por eso los
accesos directos a la base se hacen dentro de `in_app()`.
"""

import shutil
from pathlib import Path

import pytest
from sqlalchemy import text

from app import create_app
from app.auth.permissions import Role
from app.extensions import db
from app.models import Area, Equipment, EquipmentCategory, Ticket, User
from config import Config, TestConfig

PASSWORD = "Prueba2026!"
_app = None


def in_app():
    """Abre un contexto de aplicación para consultar o modificar la base."""
    return _app.app_context()


@pytest.fixture(scope="session")
def app():
    global _app
    if TestConfig.SQLALCHEMY_DATABASE_URI == Config.SQLALCHEMY_DATABASE_URI:
        pytest.exit("TEST_DATABASE_URL no puede ser la misma base que DATABASE_URL.")
    _app = create_app(TestConfig)
    with _app.app_context():
        db.drop_all()
        db.create_all()
    yield _app
    with _app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture(autouse=True)
def clean_database(app):
    with app.app_context():
        tables = ", ".join(table.name for table in db.metadata.sorted_tables)
        db.session.execute(text(f"TRUNCATE TABLE {tables} RESTART IDENTITY CASCADE"))
        db.session.commit()
    # Las evidencias de una prueba no deben quedar para la siguiente
    shutil.rmtree(app.config["UPLOAD_FOLDER"], ignore_errors=True)


@pytest.fixture
def client(app):
    return app.test_client()


def _detach(user):
    db.session.refresh(user)
    db.session.expunge(user)
    return user


@pytest.fixture
def make_user(app):
    def _make(username, role=Role.REQUESTER, active=True, password=PASSWORD, **extra):
        with in_app():
            user = User(
                username=username,
                full_name=extra.get("full_name", username.title()),
                email=extra.get("email"),
                area=extra.get("area"),
                role=role,
                is_active=active,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            return _detach(user)

    return _make


@pytest.fixture
def admin(make_user):
    return make_user("admin", Role.ADMIN)


@pytest.fixture
def responsible(make_user):
    return make_user("responsable", Role.RESPONSIBLE)


@pytest.fixture
def requester(make_user):
    return make_user("solicitante", Role.REQUESTER)


def login(client, username, password=PASSWORD, follow=False):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=follow)


def logout(client):
    return client.post("/logout", follow_redirects=False)


def reload(user):
    """Vuelve a leer el usuario desde la base (o None si no existe)."""
    with in_app():
        fresh = db.session.get(User, user.id)
        return _detach(fresh) if fresh else None


def find(username):
    with in_app():
        user = db.session.execute(db.select(User).where(User.username == username)).scalar_one_or_none()
        return _detach(user) if user else None


def count_users():
    with in_app():
        return db.session.execute(db.select(db.func.count(User.id))).scalar_one()


# --- Datos de Sprint 2: catálogos, equipos y tickets ----------------------------

def make_area(name="Diseño", active=True):
    with in_app():
        item = Area(name=name, is_active=active)
        db.session.add(item)
        db.session.commit()
        return item.id


def make_category(name="Cómputo", active=True):
    with in_app():
        item = EquipmentCategory(name=name, is_active=active)
        db.session.add(item)
        db.session.commit()
        return item.id


def make_equipment(code="IMP3D-01", name="Impresora 3D", area_id=None, category_id=None, active=True, **extra):
    with in_app():
        item = Equipment(
            code=code,
            name=name,
            area_id=area_id or make_area(f"Área {code}"),
            category_id=category_id or make_category(f"Categoría {code}"),
            is_active=active,
            **extra,
        )
        db.session.add(item)
        db.session.commit()
        return item.id


def get_ticket(folio):
    """Devuelve un diccionario con los datos del ticket (o None)."""
    with in_app():
        ticket = db.session.execute(db.select(Ticket).where(Ticket.folio == folio)).scalar_one_or_none()
        if ticket is None:
            return None
        return {
            "id": ticket.id,
            "folio": ticket.folio,
            "status": ticket.status,
            "requester_id": ticket.requester_id,
            "area_id": ticket.area_id,
            "attachments": [(a.id, a.original_name, a.stored_name, a.size_bytes) for a in ticket.attachments],
            "events": [e.kind for e in ticket.events],
        }


def count(model):
    with in_app():
        return db.session.execute(db.select(db.func.count()).select_from(model)).scalar_one()


def upload_folder():
    return Path(_app.config["UPLOAD_FOLDER"])
