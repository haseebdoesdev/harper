"""Pricing rules. All amounts are integer cents."""

FREE_SHIPPING_FROM = 5_000
SHIPPING = 700


def apply_discount(amount: int, percent: int) -> int:
    """The amount after taking off `percent` percent."""
    return int(amount * (1 - percent / 100))


def shipping_cost(subtotal: int) -> int:
    """Shipping is free from FREE_SHIPPING_FROM upwards."""
    return 0 if subtotal >= FREE_SHIPPING_FROM else SHIPPING
