"""The refund desk: the one small problem this module solves in every framework.

This file is ordinary Python with no AI in it. The same copy sits in all three labs, so
the only thing that changes between them is the framework.
"""

from typing import Literal

from pydantic import BaseModel

APPROVAL_LIMIT = 100.0
RETURN_WINDOW_DAYS = 30

POLICY = f"""You work the refund desk.
Look the order up before deciding anything.
Refund the full order total when it was delivered at most {RETURN_WINDOW_DAYS} days ago.
Deny the refund when it is older. Never promise a refund you have not issued."""


class Order(BaseModel):
    id: str
    item: str
    total: float
    days_since_delivery: int


class Decision(BaseModel):
    order_id: str
    action: Literal["refunded", "denied"]
    amount: float
    message: str


class RefundDesk:
    """The orders and the money. Its rules hold no matter what a model asks for."""

    def __init__(self) -> None:
        self.orders = {
            o.id: o
            for o in (
                Order(id="A-100", item="headphones", total=59.0, days_since_delivery=5),
                Order(id="A-200", item="laptop", total=1200.0, days_since_delivery=5),
                Order(id="A-300", item="kettle", total=35.0, days_since_delivery=60),
            )
        }
        self.refunds: dict[str, float] = {}

    def get_order(self, order_id: str) -> Order:
        if order_id not in self.orders:
            raise ValueError(f"no order {order_id!r}")
        return self.orders[order_id]

    def issue_refund(self, order_id: str, amount: float) -> str:
        order = self.get_order(order_id)
        if order.days_since_delivery > RETURN_WINDOW_DAYS:
            raise ValueError(f"{order_id} is outside the {RETURN_WINDOW_DAYS}-day window")
        if order_id in self.refunds:
            raise ValueError(f"{order_id} was already refunded")
        if not 0 < amount <= order.total:
            raise ValueError(f"amount must be between 0 and {order.total}")
        self.refunds[order_id] = amount
        return f"refunded {amount:.2f} for {order_id}"
