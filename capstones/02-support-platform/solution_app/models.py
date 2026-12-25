"""Shared types and errors. Provided."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

RefundStatus = Literal["pending", "paid", "rejected"]


@dataclass(frozen=True)
class Principal:
    """Who is asking. Built from a verified token, never from anything a model wrote."""

    tenant_id: str
    user_id: str
    role: Literal["customer", "staff"] = "customer"


@dataclass(frozen=True)
class Tenant:
    id: str
    name: str
    refund_window_days: int
    auto_refund_limit_cents: int
    """Refunds up to this total per order are paid at once. Above it, a person decides."""


@dataclass(frozen=True)
class Order:
    id: str
    tenant_id: str
    customer_id: str
    item: str
    total_cents: int
    delivered_on: date | None


@dataclass(frozen=True)
class Refund:
    id: int
    tenant_id: str
    order_id: str
    amount_cents: int
    reason: str
    status: RefundStatus
    decided_by: str
    """`policy`, a staff user id, or empty while pending."""


@dataclass(frozen=True)
class ChatReply:
    text: str
    conversation_id: str
    trace_id: str
    flags: list[str]
    """Guardrails that fired. For logs and staff, not for customers."""


class SupportError(Exception):
    """A problem that is safe to explain to the model and the customer."""


class NotFound(SupportError):
    """Missing, or belongs to someone else. Callers must not be able to tell which."""


class NotAllowed(SupportError):
    """Understood, but against the rules."""


class Conflict(SupportError):
    """Too late: the thing has already changed."""


class InvalidMessage(SupportError):
    """The customer's message cannot be processed."""
