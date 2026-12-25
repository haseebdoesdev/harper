"""A shopping cart. All amounts are integer cents."""

from dataclasses import dataclass, field

from pricing import apply_discount, shipping_cost


@dataclass
class Cart:
    items: list[tuple[str, int, int]] = field(default_factory=list)
    discount_percent: int = 0

    def add(self, name: str, price: int, quantity: int = 1) -> None:
        self.items.append((name, price, quantity))

    def subtotal(self) -> int:
        return sum(price * quantity for _, price, quantity in self.items)

    def total(self) -> int:
        discounted = apply_discount(self.subtotal(), self.discount_percent)
        return discounted + shipping_cost(discounted)
