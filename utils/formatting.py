def format_currency(value: float, currency: str = "USD") -> str:

    if currency == "ILS":
        return f"₪{value:,.2f}"

    return f"${value:,.2f}"