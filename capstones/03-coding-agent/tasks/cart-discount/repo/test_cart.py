from cart import Cart


def test_no_discount():
    cart = Cart()
    cart.add("mug", 1_200, 2)
    assert cart.total() == 2_400 + 700


def test_free_shipping_survives_a_discount():
    cart = Cart(discount_percent=10)
    cart.add("lamp", 5_200)
    assert cart.total() == 4_680
