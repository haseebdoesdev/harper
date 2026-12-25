from cart import Cart


def total(price, percent):
    cart = Cart(discount_percent=percent)
    cart.add("x", price)
    return cart.total()


def test_discount_is_rounded_down():
    # 5% of 9.99 is 49.95 cents: take off 49, not 50.
    assert total(999, 5) == 950 + 700


def test_exact_percentages_are_exact():
    # 29% of 100.00. In floating point, 10_000 * (1 - 0.29) can lose a cent.
    assert all(total(10_000, p) == 10_000 - 100 * p for p in range(101))


def test_boundary():
    assert total(5_000, 50) == 2_500
    assert total(4_999, 0) == 5_699
