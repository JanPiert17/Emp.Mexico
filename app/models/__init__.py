"""Modelos de la base de datos."""

from .catalog import Area, EquipmentCategory
from .equipment import Equipment, PreventiveUnit
from .ticket import (
    EquipmentCondition,
    Priority,
    Ticket,
    TicketAttachment,
    TicketEvent,
    TicketStatus,
    TicketType,
)
from .user import User

__all__ = [
    "Area",
    "Equipment",
    "EquipmentCategory",
    "EquipmentCondition",
    "PreventiveUnit",
    "Priority",
    "Ticket",
    "TicketAttachment",
    "TicketEvent",
    "TicketStatus",
    "TicketType",
    "User",
]
