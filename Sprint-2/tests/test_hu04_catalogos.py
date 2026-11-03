"""HU-04 Catálogos: áreas, categorías y equipos."""

import pytest
from conftest import count, in_app, login, make_area, make_category, make_equipment

from app.extensions import db
from app.models import Area, Equipment

EQUIPMENT_FORM = {
    "code": "pc-dis 01",
    "name": "Computadora de diseño",
    "brand": "Dell",
    "model": "Precision",
    "serial_number": "",
    "location": "Diseño, puesto 1",
    "notes": "",
    "preventive_every": "",
    "preventive_unit": "",
    "preventive_since": "",
}


def equipment_data(area_id, category_id, **changes):
    data = dict(EQUIPMENT_FORM, area_id=area_id, category_id=category_id)
    data.update(changes)
    return data


def get_equipment(code):
    with in_app():
        item = db.session.execute(db.select(Equipment).where(Equipment.code == code)).scalar_one_or_none()
        return None if item is None else {"id": item.id, "is_active": item.is_active, "area_id": item.area_id,
                                          "preventive_every": item.preventive_every, "name": item.name}


# --- Criterio 1: consultar y localizar equipos activos -------------------------------------

def test_busqueda_por_texto_y_filtros_combinados(client, requester):
    diseno, taller = make_area("Diseño"), make_area("Taller")
    computo = make_category("Cómputo")
    make_equipment("IMP3D-01", "Impresora 3D", area_id=diseno, category_id=computo, brand="Creality")
    make_equipment("PC-DIS-01", "Computadora", area_id=diseno, category_id=computo)
    make_equipment("TAL-01", "Taladro de banco", area_id=taller, category_id=make_category("Herramientas"))
    login(client, "solicitante")

    html = client.get("/equipos?q=creality").get_data(as_text=True)
    assert ">IMP3D-01</a>" in html and ">PC-DIS-01</a>" not in html

    html = client.get(f"/equipos?area={diseno}&categoria={computo}").get_data(as_text=True)
    assert ">IMP3D-01</a>" in html and ">PC-DIS-01</a>" in html and ">TAL-01</a>" not in html


def test_filtro_de_preventivo(client, requester):
    make_equipment("UPS-01", "No-break", preventive_every=6, preventive_unit="meses")
    make_equipment("AP-01", "Punto de acceso")
    login(client, "solicitante")
    html = client.get("/equipos?preventivo=si").get_data(as_text=True)
    assert ">UPS-01</a>" in html and ">AP-01</a>" not in html


def test_quien_no_administra_solo_ve_equipos_activos(client, requester):
    make_equipment("ACT-01", "Activo")
    old = make_equipment("OLD-01", "Viejo", active=False)
    login(client, "solicitante")
    # Aunque pida ver inactivos en la URL, el filtro se ignora
    html = client.get("/equipos?estado=inactivos").get_data(as_text=True)
    assert ">ACT-01</a>" in html and ">OLD-01</a>" not in html
    assert client.get(f"/equipos/{old}").status_code == 404


def test_administrador_puede_ver_inactivos(client, admin):
    make_equipment("OLD-01", "Viejo", active=False)
    login(client, "admin")
    assert ">OLD-01</a>" in client.get("/equipos?estado=inactivos").get_data(as_text=True)


# --- Criterio 2: el administrador mantiene los catálogos ---------------------------------------------------

def test_administrador_registra_equipo_y_normaliza_el_codigo(client, admin):
    area, category = make_area(), make_category()
    login(client, "admin")
    response = client.post("/equipos/nuevo", data=equipment_data(area, category))
    assert response.status_code == 302
    saved = get_equipment("PC-DIS01")
    assert saved is not None and saved["is_active"]


def test_administrador_actualiza_equipo(client, admin):
    area, category = make_area(), make_category()
    item = make_equipment("PC-01", "PC", area_id=area, category_id=category)
    login(client, "admin")
    client.post(f"/equipos/{item}/editar", data=equipment_data(area, category, code="PC-01", name="PC renombrada"))
    assert get_equipment("PC-01")["name"] == "PC renombrada"


def test_codigo_de_equipo_duplicado_se_rechaza(client, admin):
    area, category = make_area(), make_category()
    make_equipment("PC-01", "PC", area_id=area, category_id=category)
    login(client, "admin")
    response = client.post("/equipos/nuevo", data=equipment_data(area, category, code="pc-01"))
    assert response.status_code == 200
    assert "Ya existe un equipo con ese código." in response.get_data(as_text=True)
    assert count(Equipment) == 1


# Criterio 4: periodicidad preventiva
def test_preventivo_incompleto_se_rechaza(client, admin):
    area, category = make_area(), make_category()
    login(client, "admin")
    response = client.post("/equipos/nuevo", data=equipment_data(area, category, preventive_every="3"))
    assert response.status_code == 200
    assert count(Equipment) == 0


def test_preventivo_completo_se_guarda(client, admin):
    area, category = make_area(), make_category()
    login(client, "admin")
    client.post("/equipos/nuevo", data=equipment_data(area, category, preventive_every="3",
                                                       preventive_unit="meses", preventive_since="2026-01-15"))
    assert get_equipment("PC-DIS01")["preventive_every"] == 3


def test_administrador_crea_y_edita_area(client, admin):
    login(client, "admin")
    client.post("/catalogos/areas", data={"name": "Integración", "description": ""})
    with in_app():
        area = db.session.execute(db.select(Area)).scalar_one()
        area_id = area.id
    client.post(f"/catalogos/areas/{area_id}/editar", data={"name": "Integración y pruebas", "description": "Tableros"})
    with in_app():
        assert db.session.get(Area, area_id).name == "Integración y pruebas"


def test_nombre_de_area_duplicado_sin_importar_mayusculas(client, admin):
    make_area("Diseño")
    login(client, "admin")
    response = client.post("/catalogos/areas", data={"name": "DISEÑO", "description": ""})
    assert "Ya existe un área con ese nombre." in response.get_data(as_text=True)
    assert count(Area) == 1


def test_catalogo_inexistente_responde_404(client, admin):
    login(client, "admin")
    assert client.get("/catalogos/proveedores").status_code == 404


# --- Criterio 2 (refinado): solo el administrador modifica ------------------------------------

@pytest.mark.parametrize("username", ["responsable", "solicitante"])
def test_sin_permiso_no_modifica_catalogos(client, admin, responsible, requester, username):
    area, category = make_area(), make_category()
    item = make_equipment("PC-01", "PC", area_id=area, category_id=category)
    login(client, username)
    assert client.get("/catalogos/areas").status_code == 403
    assert client.post("/catalogos/areas", data={"name": "Nueva", "description": ""}).status_code == 403
    assert client.post(f"/catalogos/areas/{area}/desactivar").status_code == 403
    assert client.get("/equipos/nuevo").status_code == 403
    assert client.post("/equipos/nuevo", data=equipment_data(area, category, code="X-1")).status_code == 403
    assert client.post(f"/equipos/{item}/editar", data=equipment_data(area, category, code="PC-01", name="Cambio")).status_code == 403
    assert client.post(f"/equipos/{item}/desactivar").status_code == 403
    # Nada cambió
    assert count(Area) == 1 and count(Equipment) == 1
    assert get_equipment("PC-01") == {"id": item, "is_active": True, "area_id": area, "preventive_every": None, "name": "PC"}


def test_sin_sesion_no_consulta_equipos(client):
    assert client.get("/equipos").status_code == 302


# --- Criterio 3: desactivar conserva la referencia histórica ---------------------------

def test_desactivar_equipo_lo_oculta_al_registrar_tickets(client, admin):
    item = make_equipment("PC-01", "PC")
    login(client, "admin")
    client.post(f"/equipos/{item}/desactivar")
    assert get_equipment("PC-01")["is_active"] is False
    assert "PC-01 · PC" not in client.get("/tickets/nuevo").get_data(as_text=True)


def test_desactivar_area_conserva_equipos_y_permite_editar(client, admin):
    area, category = make_area("Diseño"), make_category()
    item = make_equipment("PC-01", "PC", area_id=area, category_id=category)
    login(client, "admin")
    client.post(f"/catalogos/areas/{area}/desactivar")
    with in_app():
        assert db.session.get(Area, area).is_active is False
    # El equipo conserva su área y se puede seguir editando con ella
    response = client.post(f"/equipos/{item}/editar", data=equipment_data(area, category, code="PC-01", name="PC editada"))
    assert response.status_code == 302
    assert get_equipment("PC-01")["area_id"] == area
    # Pero un equipo nuevo no puede usar un área inactiva
    response = client.post("/equipos/nuevo", data=equipment_data(area, category, code="PC-02"))
    assert response.status_code == 200 and get_equipment("PC-02") is None


def test_catalogos_y_equipos_no_se_eliminan(app):
    rutas = {rule.rule: rule.methods for rule in app.url_map.iter_rules()}
    assert not any("DELETE" in methods for methods in rutas.values())
    assert not any("eliminar" in rule or "borrar" in rule for rule in rutas)
