from streamlit.testing.v1 import AppTest

def test_missing_config(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL","")
    monkeypatch.setenv("SUPABASE_ANON_KEY","")
    at=AppTest.from_file("app.py").run()
    assert not at.exception
    assert "Configure SUPABASE_URL" in at.warning[0].value

def test_login_screen(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL","http://127.0.0.1:54321")
    monkeypatch.setenv("SUPABASE_ANON_KEY","test-only")
    at=AppTest.from_file("app.py").run()
    assert not at.exception
    assert [t.label for t in at.tabs]==["Sign in","Create patient account"]
    assert any(x.label=="Password" for x in at.text_input)
