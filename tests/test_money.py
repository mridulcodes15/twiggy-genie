import pytest

from app.money import rupees


@pytest.mark.parametrize("amount, text", [(0, "₹0"), (343, "₹343"), (1000, "₹1,000"), (12500, "₹12,500"), (125000, "₹1,25,000")])
def test_amounts_look_the_same_as_on_the_page(amount, text):
    assert rupees(amount) == text
