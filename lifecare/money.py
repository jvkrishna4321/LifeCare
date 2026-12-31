from decimal import Decimal, InvalidOperation

def money(value):
    number = Decimal(str(value))
    if not number.is_finite() or number < 0 or number != number.quantize(Decimal("0.01")):
        raise ValueError("Enter a nonnegative INR amount with at most two decimal places")
    return number.quantize(Decimal("0.01"))

def balance(total, payments):
    return money(total) - sum((money(p["amount"]) for p in payments), Decimal("0.00"))

def inr(value):
    return f"₹{money(value):,.2f}"
