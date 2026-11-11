"""HU-12 Panel y exportación CSV."""

import csv
import io
from datetime import date, datetime, timedelta, timezone

import pytest
from conftest import in_app, login, make_area, make_equipment, make_ticket, run_as, user_id

from app.extensions import db
from app.models import Equipment
from app.panel import services as panel


def read_csv(response):
    body = response.data.decode("utf-8")
    assert body.startswith("﻿")  # BOM: Excel respeta los acentos
    return list(csv.reader(io.StringIO(body.lstrip("﻿"))))


@pytest.fixture
def scenario(admin, responsible, requester, make_user):
    make_user("ajeno")
    diseno, taller = make_area("Diseño"), make_area("Taller")
    printer = make_equipment("IMP-01", "Impresora", area_id=diseno)
    drill = make_equipment("TAL-01", "Taladro", area_id=taller)
    tickets = {
        "open": make_ticket("solicitante", printer, "Impresora sin asignar", priority="critica"),
        "waiting": make_ticket("solicitante", printer, "Impresora en espera", priority="alta"),
        "closed": make_ticket("admin", drill, "Taladro reparado", priority="baja"),
        "other": make_ticket("ajeno", drill, "Taladro de otra persona", priority="media"),
    }
    run_as("admin", "assign", tickets["waiting"], assignee_id=user_id("responsable"))
    run_as("responsable", "change_status", tickets["waiting"], to_status="en_atencion")
    run_as("responsable", "change_status", tickets["waiting"], to_status="en_espera", wait_reason="presupuesto",
           reason="Falta autorizar la compra.")
    run_as("admin", "assign", tickets["closed"], assignee_id=user_id("responsable"))
    run_as("responsable", "change_status", tickets["closed"], to_status="en_atencion")
    run_as("responsable", "add_cost", tickets["closed"], concept="Carbones del motor", amount="320")
    run_as("responsable", "change_status", tickets["closed"], to_status="resuelto", reason="Se cambiaron carbones.")
    run_as("admin", "change_status", tickets["closed"], to_status="cerrado")
    tickets.update(diseno=diseno, taller=taller, printer=printer, drill=drill)
    return tickets


# --- Criterio 1: los conteos coinciden con los filtros ---------------------------------------

def test_conteos_del_administrador(client, scenario):
    login(client, "admin")
    with in_app():
        from app.models import User
        admin_user = db.session.execute(db.select(User).where(User.username == "admin")).scalar_one()
        kpis = panel.summary(admin_user, panel.read_filters({}))["kpis"]
    assert kpis["total"] == 4 and kpis["pending"] == 3
    assert kpis["unassigned"] == 2 and kpis["waiting"] == 1 and kpis["closed"] == 1
    assert kpis["urgent_pending"] == 2 and float(kpis["total_cost"]) == 320.0


def _kpis(username, **args):
    with in_app():
        from app.models import User
        user = db.session.execute(db.select(User).where(User.username == username)).scalar_one()
        return panel.summary(user, panel.read_filters(args))


@pytest.mark.parametrize("args, expected", [
    ({"area": "diseno"}, 2),
    ({"prioridad": "critica"}, 1),
    ({"responsable": "sin"}, 2),
    ({"tipo": "preventivo"}, 0),
])
def test_conteos_coinciden_con_los_filtros(scenario, args, expected):
    if args.get("area") == "diseno":
        args = {"area": str(scenario["diseno"])}
    data = _kpis("admin", **args)
    assert data["kpis"]["total"] == expected == len(data["tickets"])
    assert sum(total for *_, total in data["by_status"]) == expected


def test_filtro_por_fechas(scenario):
    tomorrow = (date.today() + timedelta(days=2)).isoformat()
    assert _kpis("admin", desde=tomorrow)["kpis"]["total"] == 0
    assert _kpis("admin", desde="2020-01-01", hasta=tomorrow)["kpis"]["total"] == 4


def test_csv_tiene_las_mismas_filas_que_el_panel(client, scenario):
    login(client, "admin")
    rows = read_csv(client.get(f"/panel/exportar.csv?area={scenario['diseno']}"))
    assert rows[0][0] == "Folio" and len(rows) - 1 == _kpis("admin", area=str(scenario["diseno"]))["kpis"]["total"]


# --- Criterio 2: panel y exportación respetan los permisos ------------------------------------

def test_responsable_solo_cuenta_lo_que_puede_ver(client, scenario):
    data = _kpis("responsable")
    assert data["kpis"]["total"] == 2  # los dos que tiene o tuvo asignados
    login(client, "responsable")
    folios = [row[0] for row in read_csv(client.get("/panel/exportar.csv"))[1:]]
    assert sorted(folios) == sorted([scenario["waiting"], scenario["closed"]])


def test_solicitante_no_entra_al_panel(client, scenario):
    login(client, "solicitante")
    assert client.get("/panel").status_code == 403
    assert client.get("/panel/exportar.csv").status_code == 403


def test_exportar_listado_solo_trae_tickets_visibles(client, scenario):
    login(client, "solicitante")
    folios = [row[0] for row in read_csv(client.get("/tickets/exportar.csv?vista=todos"))[1:]]
    assert sorted(folios) == sorted([scenario["open"], scenario["waiting"]])
    assert scenario["other"] not in folios


def test_sin_sesion_no_exporta(client, scenario):
    assert client.get("/panel/exportar.csv").status_code == 302
    assert client.get("/tickets/exportar.csv").status_code == 302


# --- Criterio 3: el resumen distingue las situaciones principales -------------------------------

def test_panel_muestra_las_situaciones(client, scenario):
    login(client, "admin")
    html = client.get("/panel").get_data(as_text=True)
    for label in ("Pendientes", "Sin asignar", "En espera", "Por confirmar", "Cerrados con solución",
                  "Cerrados sin solución", "Tickets por estado", "Carga por responsable", "Por área"):
        assert label in html


# --- Criterio 4: preventivos próximos y vencidos -------------------------------------------------

def _set_preventive(code, every, unit, since):
    with in_app():
        e = db.session.execute(db.select(Equipment).where(Equipment.code == code)).scalar_one()
        e.preventive_every, e.preventive_unit, e.preventive_since = every, unit, since
        db.session.commit()
        return e.id


def _status(code, today):
    with in_app():
        e = db.session.execute(db.select(Equipment).where(Equipment.code == code)).scalar_one()
        return panel.preventive_status(e, today)


def test_preventivo_vencido_proximo_y_al_dia(scenario):
    today = date(2026, 11, 20)
    _set_preventive("IMP-01", 1, "meses", date(2026, 11, 1))
    assert _status("IMP-01", today)["state"] == "vencido"
    _set_preventive("IMP-01", 1, "meses", date(2026, 11, 30))
    assert _status("IMP-01", today)["state"] == "proximo"
    _set_preventive("IMP-01", 1, "meses", date(2026, 12, 31))
    assert _status("IMP-01", today)["state"] == "al_dia"


def test_preventivo_cerrado_reinicia_el_conteo(scenario, admin):
    _set_preventive("TAL-01", 2, "semanas", date(2026, 1, 1))
    folio = make_ticket("admin", scenario["drill"], "Preventivo del taladro")
    with in_app():
        from app.models import Ticket
        t = db.session.execute(db.select(Ticket).where(Ticket.folio == folio)).scalar_one()
        t.request_type = "preventivo"
        db.session.commit()
    run_as("admin", "assign", folio, assignee_id=user_id("responsable"))
    assert _status("TAL-01", date.today())["state"] == "en_curso"
    run_as("responsable", "change_status", folio, to_status="en_atencion")
    run_as("responsable", "change_status", folio, to_status="resuelto", reason="Preventivo realizado completo.")
    run_as("admin", "change_status", folio, to_status="cerrado")
    status = _status("TAL-01", date.today())
    assert status["due"] == date.today() + timedelta(weeks=2) or status["days"] in (13, 14, 15)
    assert status["state"] == "proximo"


def test_suma_de_meses_respeta_fin_de_mes():
    assert panel.add_period(date(2026, 1, 31), 1, "meses") == date(2026, 2, 28)
    assert panel.add_period(date(2026, 11, 15), 3, "meses") == date(2027, 2, 15)
    assert panel.add_period(date(2026, 11, 15), 10, "dias") == date(2026, 11, 25)


def test_panel_muestra_preventivos(client, scenario):
    _set_preventive("IMP-01", 1, "meses", date(2026, 1, 1))
    login(client, "admin")
    html = client.get("/panel").get_data(as_text=True)
    assert "Mantenimiento preventivo" in html and "IMP-01" in html and "Vencido" in html


# --- Criterio 5: exportación CSV verificable ------------------------------------------------------

def test_csv_columnas_y_valores(client, scenario):
    login(client, "admin")
    response = client.get("/panel/exportar.csv")
    assert response.mimetype == "text/csv" and "attachment" in response.headers["Content-Disposition"]
    rows = read_csv(response)
    assert rows[0] == panel.CSV_COLUMNS
    closed = next(r for r in rows if r[0] == scenario["closed"])
    data = dict(zip(rows[0], closed))
    assert data["Estado"] == "Cerrado" and data["Costo total (MXN)"] == "320.00"
    assert data["Responsable"] == "Responsable" and data["Cerrado"] != ""
    waiting = dict(zip(rows[0], next(r for r in rows if r[0] == scenario["waiting"])))
    assert waiting["Motivo de espera"] == "Presupuesto"


def test_csv_evita_formulas(client, admin, requester):
    folio = make_ticket(title="=HYPERLINK(\"http://x\")")
    login(client, "admin")
    rows = read_csv(client.get("/panel/exportar.csv"))
    row = next(r for r in rows if r[0] == folio)
    assert row[1].startswith("'=")
