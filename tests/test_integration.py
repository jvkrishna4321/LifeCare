"""Opt-in, destructive workflow test on an isolated local Supabase database."""
import os
from datetime import timedelta
import uuid
import pytest
from dotenv import load_dotenv
from lifecare.config import today
from lifecare.auth import login
from lifecare.config import Settings
from lifecare.repository import Repository

load_dotenv()
pytestmark=pytest.mark.integration
@pytest.fixture(scope="module")
def users():
    if os.getenv("RUN_SUPABASE_TESTS")!="1":
        pytest.skip("Set RUN_SUPABASE_TESTS=1 after local Supabase setup")
    settings=Settings.load()
    assert settings.url.startswith(("http://localhost:","http://127.0.0.1:")), "Local test only"
    return {role:Repository(login(settings,f"{role}@lifecare.example",os.environ["DEMO_PASSWORD"])[0]) for role in ("admin","doctor","receptionist","patient")}

def test_rbac(users):
    p=users["patient"]
    assert len(p.rows("patients"))==1
    assert p.rows("audit_logs")==[]
    assert p.rows("medicine_batches")==[]
    with pytest.raises(Exception): p.rpc("receive_stock",p_medicine=str(uuid.uuid4()),p_lot="X",p_expiry=str(today()+timedelta(days=1)),p_quantity=5)
    with pytest.raises(Exception): p.update("profiles",p.rows("profiles")[0]["id"],role="admin")
    assert p.rows("profiles")[0]["role"]=="patient"
    assert users["receptionist"].rows("consultations")==[]

def test_workflow(users):
    admin,doctor,desk,patient=(users[r] for r in ("admin","doctor","receptionist","patient"))
    pid=patient.rows("patients")[0]["id"]
    doc=admin.rows("doctors")[0]["id"]
    day=today()+timedelta(days=8)
    if day.isoweekday()==7: day+=timedelta(days=1)
    admin.rpc("generate_slots",p_doctor=doc,p_day=str(day))
    slot=patient.rpc("free_slots",p_doctor=doc,p_day=str(day))[0]["id"]
    visit=patient.rpc("book_visit",p_patient=pid,p_slot=slot,p_reason="Integration test")
    with pytest.raises(Exception): patient.rpc("book_visit",p_patient=pid,p_slot=slot,p_reason="Duplicate")
    with pytest.raises(Exception): patient.rpc("change_visit",p_visit=visit,p_action="confirm")
    desk.rpc("change_visit",p_visit=visit,p_action="confirm")
    med=admin.rows("medicines")[0]["id"]
    c=doctor.rpc("finish_consultation",p_visit=visit,p_diagnosis="Fictional diagnosis",p_notes="Test",p_items=[dict(medicine_id=med,dose="Demo",frequency="Demo",duration="Demo",quantity=1)])
    rx=doctor.rows("prescriptions",consultation_id=c)[0]
    item=doctor.rows("prescription_items",prescription_id=rx["id"])[0]
    with pytest.raises(Exception): desk.rpc("issue_invoice",p_visit=visit)
    desk.rpc("dispense",p_item=item["id"])
    with pytest.raises(Exception): desk.rpc("dispense",p_item=item["id"])
    invoice=desk.rpc("issue_invoice",p_visit=visit)
    total=desk.rows("invoices",id=invoice)[0]["total"]
    token=str(uuid.uuid4())
    pay=desk.rpc("record_payment",p_invoice=invoice,p_amount=total,p_method="cash",p_reference="",p_request=token)
    assert desk.rpc("record_payment",p_invoice=invoice,p_amount=total,p_method="cash",p_reference="",p_request=token)==pay
    with pytest.raises(Exception): desk.rpc("record_payment",p_invoice=invoice,p_amount=1,p_method="cash",p_reference="",p_request=str(uuid.uuid4()))
    assert patient.rows("invoices",id=invoice)
