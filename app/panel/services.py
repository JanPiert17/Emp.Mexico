"""Cálculos del panel (HU-12).

Todo parte de visible_tickets_query(usuario): el panel y la exportación solo
cuentan los tickets que esa persona puede consultar (criterio 2).
"""

import calendar
import csv
import io
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import current_app

from app.extensions import db
from app.models import (
    Area,
    Equipment,
    EquipmentCategory,
    Priority,
    PreventiveUnit,
    Ticket,
    TicketCost,
    TicketStatus,
    TicketType,
    User,
)
from app.tickets.access import visible_tickets_query
from app.tickets.workflow import time_summary

S = TicketStatus
UPCOMING_DAYS = 14  # un preventivo es «próximo» si vence en los siguientes 14 días


def _tz():
    return ZoneInfo(current_app.config["APP_TIMEZONE"])


def today_local():
    return datetime.now(_tz()).date()


# --- Filtros ----------------------------------------------------------------------
def _parse_date(raw):
    try:
        return date.fromisoformat(raw) if raw else None
    except ValueError:
        return None


def _int(raw):
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def read_filters(args):
    responsible = args.get("responsable") or ""
    filters = {
        "desde": _parse_date(args.get("desde")),
        "hasta": _parse_date(args.get("hasta")),
        "area": _int(args.get("area")),
        "categoria": _int(args.get("categoria")),
        "prioridad": args.get("prioridad") if args.get("prioridad") in Priority.ALL else "",
        "tipo": args.get("tipo") if args.get("tipo") in TicketType.ALL else "",
        "responsable": "sin" if responsible == "sin" else _int(responsible),
    }
    if filters["desde"] and filters["hasta"] and filters["desde"] > filters["hasta"]:
        filters["desde"], filters["hasta"] = filters["hasta"], filters["desde"]
    return filters


def filters_as_args(filters):
    """Los filtros como parámetros de URL (para el enlace de exportación)."""
    args = {}
    for key, value in filters.items():
        if value:
            args[key] = value.isoformat() if isinstance(value, date) else value
    return args


def filtered_query(user, filters):
    """Tickets visibles para la persona que cumplen los filtros (criterio 1)."""
    query = visible_tickets_query(user)
    tz = _tz()
    if filters["desde"]:
        query = query.where(Ticket.created_at >= datetime.combine(filters["desde"], time.min, tz))
    if filters["hasta"]:
        query = query.where(Ticket.created_at < datetime.combine(filters["hasta"] + timedelta(days=1), time.min, tz))
    if filters["area"]:
        query = query.where(Ticket.area_id == filters["area"])
    if filters["categoria"]:
        query = query.where(Ticket.equipment.has(Equipment.category_id == filters["categoria"]))
    if filters["prioridad"]:
        query = query.where(Ticket.priority == filters["prioridad"])
    if filters["tipo"]:
        query = query.where(Ticket.request_type == filters["tipo"])
    if filters["responsable"] == "sin":
        query = query.where(Ticket.assignee_id.is_(None))
    elif filters["responsable"]:
        query = query.where(Ticket.assignee_id == filters["responsable"])
    return query


def filter_options(user):
    return {
        "areas": db.session.execute(db.select(Area).order_by(Area.name)).scalars().all(),
        "categories": db.session.execute(db.select(EquipmentCategory).order_by(EquipmentCategory.name)).scalars().all(),
        "assignees": db.session.execute(
            db.select(User).where(User.id.in_(
                visible_tickets_query(user).with_only_columns(Ticket.assignee_id).where(Ticket.assignee_id.is_not(None))
            )).order_by(User.full_name)
        ).scalars().all(),
    }


# --- Indicadores --------------------------------------------------------------------
def _hours(seconds):
    return round((seconds or 0) / 3600, 2)


def summary(user, filters):
    tickets = db.session.execute(filtered_query(user, filters).order_by(Ticket.created_at)).unique().scalars().all()
    by_status = {status: 0 for status in S.ALL}
    for ticket in tickets:
        by_status[ticket.status] += 1

    # Tiempos promedio (solo de los tickets donde aplica)
    times = [time_summary(ticket) for ticket in tickets]
    finished = [t for ticket, t in zip(tickets, times) if ticket.status in (S.CLOSED, S.CLOSED_UNRESOLVED)]
    attended = [t["attention"] for t in times if t["attention"]]
    resolution = [
        (ticket.closed_at - ticket.created_at).total_seconds()
        for ticket in tickets if ticket.status == S.CLOSED and ticket.closed_at
    ]
    ids = [ticket.id for ticket in tickets]
    total_cost = db.session.execute(
        db.select(db.func.coalesce(db.func.sum(TicketCost.amount), 0)).where(TicketCost.ticket_id.in_(ids))
    ).scalar_one() if ids else 0

    pending = [t for t in tickets if t.status in S.PENDING + (S.RESOLVED,)]
    kpis = {
        "total": len(tickets),
        "pending": len(pending),
        "unassigned": by_status[S.OPEN],
        "in_progress": by_status[S.ASSIGNED] + by_status[S.IN_PROGRESS],
        "waiting": by_status[S.ON_HOLD],
        "to_confirm": by_status[S.RESOLVED],
        "closed": by_status[S.CLOSED],
        "unresolved": by_status[S.CLOSED_UNRESOLVED],
        "discarded": by_status[S.CANCELLED] + by_status[S.DUPLICATE],
        "urgent_pending": sum(1 for t in pending if t.priority in (Priority.CRITICAL, Priority.HIGH)),
        "avg_resolution": sum(resolution) / len(resolution) if resolution else 0,
        "avg_attention": sum(attended) / len(attended) if attended else 0,
        "waiting_total": sum(t["waiting"] for t in times),
        "out_of_service_total": sum(t["out_of_service"] for t in times),
        "total_cost": total_cost,
        "finished": len(finished),
    }
    return {
        "kpis": kpis,
        "by_status": [(s, TicketStatus.LABELS[s], TicketStatus.TONE[s], by_status[s]) for s in S.ALL],
        "by_priority": [
            (p, Priority.LABELS[p], sum(1 for t in pending if t.priority == p))
            for p in (Priority.CRITICAL, Priority.HIGH, Priority.MEDIUM, Priority.LOW)
        ],
        "by_area": _group(tickets, lambda t: t.area.name),
        "workload": _workload(tickets),
        "monthly": _monthly(tickets),
        "tickets": tickets,
    }


def _group(tickets, key):
    """{nombre: (pendientes, cerrados, total)} ordenado por total."""
    groups = {}
    for ticket in tickets:
        pending, closed = groups.get(key(ticket), (0, 0))
        if ticket.status in S.FINAL:
            closed += 1
        else:
            pending += 1
        groups[key(ticket)] = (pending, closed)
    rows = [(name, p, c, p + c) for name, (p, c) in groups.items()]
    return sorted(rows, key=lambda row: (-row[3], row[0]))


def _workload(tickets):
    """Carga de cada responsable: cuántos atiende, cuántos esperan y cuántos cerró."""
    rows = {}
    for ticket in tickets:
        name = ticket.assignee.full_name if ticket.assignee else "Sin asignar"
        row = rows.setdefault(name, {"name": name, "active": 0, "waiting": 0, "to_confirm": 0, "closed": 0})
        if ticket.status in (S.OPEN, S.ASSIGNED, S.IN_PROGRESS):
            row["active"] += 1
        elif ticket.status == S.ON_HOLD:
            row["waiting"] += 1
        elif ticket.status == S.RESOLVED:
            row["to_confirm"] += 1
        else:
            row["closed"] += 1
    return sorted(rows.values(), key=lambda r: (r["name"] == "Sin asignar", -(r["active"] + r["waiting"]), r["name"]))


MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _monthly(tickets, months=6):
    """Registrados y cerrados en los últimos meses (hora de México)."""
    tz = _tz()
    today = today_local()
    keys = []
    year, month = today.year, today.month
    for _ in range(months):
        keys.append((year, month))
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    keys.reverse()
    data = {key: [0, 0] for key in keys}
    for ticket in tickets:
        created = ticket.created_at.astimezone(tz)
        if (created.year, created.month) in data:
            data[(created.year, created.month)][0] += 1
        if ticket.closed_at and ticket.status in S.FINAL:
            closed = ticket.closed_at.astimezone(tz)
            if (closed.year, closed.month) in data:
                data[(closed.year, closed.month)][1] += 1
    peak = max([max(v) for v in data.values()] + [1])
    return [
        {"label": f"{MONTHS[m - 1]} {str(y)[2:]}", "created": c, "closed": d, "peak": peak}
        for (y, m), (c, d) in data.items()
    ]


# --- Mantenimiento preventivo (criterio 4) ---------------------------------------------
def add_period(start, every, unit):
    if unit == PreventiveUnit.DAYS:
        return start + timedelta(days=every)
    if unit == PreventiveUnit.WEEKS:
        return start + timedelta(weeks=every)
    month = start.month - 1 + every
    year, month = start.year + month // 12, month % 12 + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def preventive_status(equipment, today=None):
    """Calcula el siguiente mantenimiento preventivo de un equipo.

    Regla: próxima fecha = último preventivo cerrado (o la fecha «a partir del»)
    + la periodicidad. Estados: en curso (hay un preventivo abierto),
    vencido (la fecha ya pasó), próximo (vence en 14 días o menos) o al día.
    """
    if not equipment.has_preventive:
        return None
    today = today or today_local()
    tz = _tz()
    preventive = db.select(Ticket).where(
        Ticket.equipment_id == equipment.id, Ticket.request_type == TicketType.PREVENTIVE
    )
    open_ticket = db.session.execute(
        preventive.where(Ticket.status.in_(S.PENDING + (S.RESOLVED,))).order_by(Ticket.created_at.desc())
    ).scalars().first()
    last_done = db.session.execute(
        preventive.where(Ticket.status == S.CLOSED).order_by(Ticket.closed_at.desc())
    ).scalars().first()
    if last_done is not None and last_done.closed_at:
        base = last_done.closed_at.astimezone(tz).date()
        due = add_period(base, equipment.preventive_every, equipment.preventive_unit)
    else:
        base = equipment.preventive_since or equipment.created_at.astimezone(tz).date()
        due = base  # la primera vez vence en la fecha «a partir del»
    days = (due - today).days
    if open_ticket is not None:
        state = "en_curso"
    elif days < 0:
        state = "vencido"
    elif days <= UPCOMING_DAYS:
        state = "proximo"
    else:
        state = "al_dia"
    return {"equipment": equipment, "due": due, "days": days, "state": state,
            "last_done": last_done, "open_ticket": open_ticket}


PREVENTIVE_LABELS = {"vencido": "Vencido", "proximo": "Próximo", "en_curso": "En curso", "al_dia": "Al día"}


def preventive_overview(filters, today=None):
    query = db.select(Equipment).where(Equipment.is_active.is_(True), Equipment.preventive_every.is_not(None))
    if filters.get("area"):
        query = query.where(Equipment.area_id == filters["area"])
    if filters.get("categoria"):
        query = query.where(Equipment.category_id == filters["categoria"])
    rows = [preventive_status(e, today) for e in db.session.execute(query.order_by(Equipment.code)).scalars()]
    order = {"vencido": 0, "proximo": 1, "en_curso": 2, "al_dia": 3}
    rows.sort(key=lambda r: (order[r["state"]], r["due"]))
    counts = {state: sum(1 for r in rows if r["state"] == state) for state in order}
    return {"rows": rows, "counts": counts}


# --- Exportación CSV (criterio 5) -------------------------------------------------------
CSV_COLUMNS = [
    "Folio", "Resumen", "Tipo", "Prioridad", "Estado", "Motivo de espera", "Código del equipo", "Equipo",
    "Área", "Solicitante", "Responsable", "Detectó", "Registrado", "Cerrado", "Horas de atención",
    "Horas en espera", "Horas fuera de servicio", "Costo total (MXN)", "Duplicado de", "Atención anterior",
]


def _safe(value):
    """Evita que Excel interprete un texto como fórmula (inyección CSV)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _local(value):
    return value.astimezone(_tz()).strftime("%Y-%m-%d %H:%M") if value else ""


def export_csv(tickets):
    """CSV en UTF-8 con BOM (Excel lo abre con acentos correctos), separado por comas."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for ticket in tickets:
        t = time_summary(ticket)
        writer.writerow([_safe(v) for v in (
            ticket.folio, ticket.title, ticket.type_label, ticket.priority_label, ticket.status_label,
            ticket.wait_reason_label or "", ticket.equipment.code, ticket.equipment.name, ticket.area.name,
            ticket.requester.full_name, ticket.assignee.full_name if ticket.assignee else "", ticket.detected_by,
            _local(ticket.created_at), _local(ticket.closed_at) if ticket.is_final else "",
            f"{_hours(t['attention']):.2f}", f"{_hours(t['waiting']):.2f}", f"{_hours(t['out_of_service']):.2f}",
            f"{ticket.total_cost:.2f}", ticket.duplicate_of.folio if ticket.duplicate_of else "",
            ticket.previous_ticket.folio if ticket.previous_ticket else "",
        )])
    return "﻿" + buffer.getvalue()


def export_filename(prefix="tickets"):
    return f"{prefix}-{datetime.now(_tz()).strftime('%Y%m%d-%H%M')}.csv"
