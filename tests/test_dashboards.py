from types import SimpleNamespace
from streamlit.testing.v1 import AppTest
import pytest
from lifecare.auth import NAV

class Result:
    def __init__(self,data): self.data=data

class MockQuery:
    def __init__(self,table,role): self.table=table; self.role=role; self.one=False
    def __getattr__(self,name):
        return lambda *a,**kw:self
    def single(self): self.one=True; return self
    def execute(self):
        return Result({"id":"demo","full_name":"Fictional Person","role":self.role} if self.table=="profiles" and self.one else [])

class MockClient:
    def __init__(self,role):
        self.role=role
        self.auth=SimpleNamespace(get_session=lambda:SimpleNamespace(user=SimpleNamespace(id="demo")))
    def table(self,name): return MockQuery(name,self.role)
    def rpc(self,*a,**kw): return MockQuery("",self.role)

@pytest.mark.parametrize("role",list(NAV))
def test_dashboard_and_navigation(monkeypatch,role):
    monkeypatch.setenv("SUPABASE_URL","http://127.0.0.1:54321")
    monkeypatch.setenv("SUPABASE_ANON_KEY","test-only")
    at=AppTest.from_file("app.py")
    at.session_state["client"]=MockClient(role)
    at.run()
    assert not at.exception
    assert not at.error
    nav=at.radio[0]
    assert nav.options==NAV[role]
    # All role dashboards and navigation render with empty records.
    for page in NAV[role]:
        at.radio[0].set_value(page).run()
        assert not at.exception, page
        assert not at.error, page

def test_create_doctor_form(monkeypatch):
    from lifecare.repository import Repository
    calls = []
    def invoke(name, options):
        calls.append((name, options["body"]))
        return {"created": True}

    client = MockClient("admin")
    client.functions = SimpleNamespace(invoke=invoke)
    def rows(self, table, *args, **filters):
        return [{"id":"dept", "name":"General"}] if table == "departments" else []
    monkeypatch.setattr(Repository, "rows", rows)
    monkeypatch.setenv("SUPABASE_URL","http://127.0.0.1:54321")
    monkeypatch.setenv("SUPABASE_ANON_KEY","test-only")
    at = AppTest.from_file("app.py")
    at.session_state["client"] = client
    at.run()
    at.radio[0].set_value("Doctors & schedules").run()
    assert "Add doctor account" not in [tab.label for tab in at.tabs]
    at.toggle(key="create_doctor_login").set_value(True).run()
    fields = {w.label: w for w in at.text_input}
    for label, value in [("Full name","Demo"), ("Doctor email","test@example.com"),
                         ("Initial password","temporary-example"), ("Repeat initial password","temporary-example")]:
        fields[label].set_value(value)
    at.text_input(key="new_specialty").set_value("General")
    at.multiselect[0].set_value(["Monday","Sunday"])
    next(b for b in at.button if b.label == "Add doctor and create login").click().run()
    assert not at.exception and not at.error
    assert len(calls) == 1 and calls[0][0] == "create-doctor"
    assert calls[0][1]["days"] == [1,7]
    assert calls[0][1]["department"] == "dept"

@pytest.mark.parametrize("doctor", [False, True])
def test_delete_requires_name(doctor):
    at = AppTest.from_string(f"""
import streamlit as st
from lifecare.ui import delete_control
class DB:
    def rpc(self, name, **params):
        st.session_state["call"] = name
        return "pending" if {doctor} else "assigned"
delete_control(DB(), dict(id="row", profile_id="login", name="Example"), doctor={doctor})
""").run()
    at.text_input[0].set_value("Wrong")
    at.button[0].click().run()
    assert "call" not in at.session_state
    assert "did not match" in at.error[0].value
    at.text_input[0].set_value("Example")
    at.button[0].click().run()
    assert at.session_state["call"] == ("delete_doctor_account" if doctor else "delete_department")
    assert not at.exception


def test_doctor_actions_keep_separate_records():
    at = AppTest.from_string("""
import streamlit as st
from lifecare.ui import doctors
class DB:
    def rows(self, table, **filters):
        if table == "departments":
            return [dict(id="dept", name="General")]
        if table == "doctors":
            return [dict(id="doc", name="Existing", specialization="General",
                         fee=200, active=True, department_id="dept", profile_id=None)]
        return []
    def insert(self, table, **data):
        st.session_state["added"] = data
    def update(self, table, record, **data):
        st.session_state["edited"] = (record, data)
doctors(DB())
""").run()
    at.selectbox(key="edit_doc").set_value(at.selectbox(key="schedule_doc").value).run()
    assert at.text_input(key="edit_doc_name").value == "Existing"
    assert at.text_input(key="add_name").value == ""
    assert at.selectbox(key="remove_doc").value is None
    at.text_input(key="edit_doc_name").set_value("Updated")
    next(b for b in at.button if b.label == "Save changes").click().run()
    record, data = at.session_state["edited"]
    assert record == "doc" and data["name"] == "Updated"
    at.text_input(key="add_name").set_value("New")
    at.text_input(key="add_specialty").set_value("General")
    next(b for b in at.button if b.label == "Add doctor").click().run()
    assert at.session_state["added"]["name"] == "New"
    assert not at.exception and not at.error
