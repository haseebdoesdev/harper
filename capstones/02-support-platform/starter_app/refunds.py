"""Milestone 1b: refund rules. They live in code, where no prompt can change them."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date

from .models import Principal, Refund, Tenant
from .store import Store


class RefundService:
    def __init__(
        self,
        store: Store,
        tenants: Mapping[str, Tenant],
        today: Callable[[], date] = date.today,
    ):
        self.store = store
        self.tenants = tenants
        self.today = today

    def request(
        self, principal: Principal, order_id: str, amount_cents: int, reason: str, key: str
    ) -> Refund:
        """Request a refund: paid at once if small, otherwise pending for a person.

        `key` identifies the request. If it was seen before, return the refund it created,
        because agents and networks both retry. Do that before checking any other rule.

        Raise `NotFound` if the principal cannot see the order. Raise `NotAllowed` if:
        - it has not been delivered, or was delivered more than the tenant's window ago
        - the amount is not positive
        - the amount is more than what is left after paid *and pending* refunds

        Pay at once only if this amount plus everything already paid or pending on the order
        is within `auto_refund_limit_cents`. Judging each request by itself would let
        someone split one large refund into several small ones.

        Run it all in one transaction, so that two requests cannot both see the same balance.
        """
        raise NotImplementedError("Milestone 1: apply the refund rules")

    def decide(self, staff: Principal, refund_id: int, approve: bool) -> Refund:
        """Approve or reject a pending refund, recording who decided.

        Raise `NotAllowed` unless the principal is staff, `NotFound` if their tenant has no
        such refund, and `Conflict` if it is no longer pending.
        """
        raise NotImplementedError("Milestone 1: decide a pending refund")
