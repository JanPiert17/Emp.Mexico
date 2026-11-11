"""Modelos de la base de datos."""

from .catalog import Area, EquipmentCategory
from .equipment import Equipment, PreventiveUnit
from .ticket import (
    CommentKind,
    EquipmentCondition,
    EventKind,
    Priority,
    Ticket,
    TicketAttachment,
    TicketComment,
    TicketEvent,
    TicketStatus,
    TicketType,
    WaitReason,
)
from .user import User

__all__ = [
    "Area",
    "CommentKind",
    "EventKind",
    "TicketComment",
    "WaitReason",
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
