"""Milestone 1b: refund rules. They live in code, where no prompt can change them."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, timedelta

from .models import Conflict, NotAllowed, NotFound, Principal, Refund, Tenant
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
        tenant = self.tenants[principal.tenant_id]
        with self.store.transaction():
            order = self.store.get_order(principal, order_id)
            if existing := self.store.refund_by_key(tenant.id, key):
                return existing
            if order.delivered_on is None:
                raise NotAllowed("the order has not been delivered yet")
            if self.today() - order.delivered_on > timedelta(days=tenant.refund_window_days):
                raise NotAllowed(f"the {tenant.refund_window_days}-day refund window has closed")
            if amount_cents <= 0:
                raise NotAllowed("the amount must be positive")
            claimed = sum(
                r.amount_cents
                for r in self.store.refunds(tenant.id, order_id=order.id)
                if r.status != "rejected"
            )
            left = order.total_cents - claimed
            if amount_cents > left:
                raise NotAllowed(f"only {left} cents of this order can still be refunded")
            automatic = claimed + amount_cents <= tenant.auto_refund_limit_cents
            status, by = ("paid", "policy") if automatic else ("pending", "")
            return self.store.add_refund(order, amount_cents, reason, status, by, key)

    def decide(self, staff: Principal, refund_id: int, approve: bool) -> Refund:
        """Approve or reject a pending refund, recording who decided.

        Raise `NotAllowed` unless the principal is staff, `NotFound` if their tenant has no
        such refund, and `Conflict` if it is no longer pending.
        """
        if staff.role != "staff":
            raise NotAllowed("only staff can decide refunds")
        if all(r.id != refund_id for r in self.store.refunds(staff.tenant_id)):
            raise NotFound(f"no refund {refund_id}")
        status = "paid" if approve else "rejected"
        settled = self.store.settle(staff.tenant_id, refund_id, status, staff.user_id)
        if settled is None:
            raise Conflict(f"refund {refund_id} has already been decided")
        return settled
