from decimal import Decimal
import pytest
from lifecare.money import money,balance,inr
from lifecare.auth import NAV
from lifecare.pdf import receipt
from lifecare.config import Settings

@pytest.mark.parametrize("value",["1.001","NaN","Infinity","-1"])
def test_invalid_amount(value):
    with pytest.raises(ValueError): money(value)

def test_exact_money():
    assert balance("100.10",[{"amount":"40.05"},{"amount":"0.05"}]) == Decimal("60.00")
    assert inr("450")=="₹450.00"

def test_role_navigation():
    assert set(NAV)=={"admin","doctor","receptionist","patient"}
    assert "Billing" not in NAV["doctor"]
    assert "Users & audit" not in NAV["patient"]
    assert "Consultations" not in NAV["receptionist"]

def test_pdf():
    data=receipt({"invoice_no":1,"created_at":"2026-01-01","total":"10.50"},[{"description":"Demo <tablet>","quantity":2,"unit_price":"5.25","amount":"10.50"}],[{"id":"abc","amount":"10.50","method":"cash","created_at":"2026-01-01"}],"Test & Patient")
    assert data.startswith(b"%PDF-") and b"%%EOF" in data

def test_config():
    assert not Settings("","").ready
    assert Settings("http://127.0.0.1:54321","fake").ready
    assert not Settings("http://external.example","fake").ready
