"""Amounts as people in India read them. The web page writes them the same way."""


def rupees(amount: int) -> str:
    """1364 -> '₹1,364' and 125000 -> '₹1,25,000': the last three digits, then groups of two."""
    digits = str(amount)
    head, tail = digits[:-3], digits[-3:]
    groups = [head[max(end - 2, 0):end] for end in range(len(head), 0, -2)]
    return "₹" + ",".join([*reversed(groups), tail])
