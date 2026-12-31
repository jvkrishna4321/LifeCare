"""Real PostgreSQL tests with minimal Supabase identity fixture (not Auth/API tests)."""
import tempfile
from pathlib import Path
import uuid
import pytest
from datetime import timedelta
from lifecare.config import today

import os
pytestmark=pytest.mark.skipif(os.getenv("RUN_SOCKET_PG_TESTS")!="1", reason="Opt-in socket PostgreSQL suite")
pgserver=pytest.importorskip("pgserver")
psycopg=pytest.importorskip("psycopg")
A="10000000-0000-0000-0000-000000000001"
D="10000000-0000-0000-0000-000000000002"
R="10000000-0000-0000-0000-000000000003"
P="10000000-0000-0000-0000-000000000004"
Q="10000000-0000-0000-0000-000000000005"

@pytest.fixture(scope="module")
def conn():
    server=pgserver.get_server(tempfile.mkdtemp(prefix="lcpg-"),cleanup_mode="delete")
    with psycopg.connect(server.get_uri(),autocommit=True) as c:
        c.execute("""
        create role anon nologin; create role authenticated nologin;
        create schema auth; create schema extensions;
        create table auth.users(id uuid primary key,raw_user_meta_data jsonb);
        create function auth.uid() returns uuid language sql stable as $$
          select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid
        $$;
        grant usage on schema auth,public,extensions to authenticated,anon;
        set search_path=public,extensions;
        """)
        for migration in sorted(Path("supabase/migrations").glob("*.sql")):
            c.execute(migration.read_text())
        c.execute(Path("supabase/seed.sql").read_text())
        for who,role in [(A,"admin"),(D,"doctor"),(R,"receptionist"),(P,"patient"),(Q,"patient")]:
            c.execute("insert into auth.users values(%s,%s::jsonb)",(who,'{"full_name":"Fictional test","role":"admin"}'))
            assert c.execute("select role from profiles where id=%s",(who,)).fetchone()[0]=="patient"
            c.execute("update profiles set role=%s where id=%s",(role,who))
        c.execute("update doctors set profile_id=%s",(D,))
        yield c
    server.cleanup()

def as_user(c, who):
    c.execute("reset role")
    c.execute("select set_config('request.jwt.claim.sub',%s,false)",(who,))
    c.execute("set role authenticated")

def test_sql_workflow(conn):
    c=conn
    as_user(c,P)
    patient=c.execute("select register_patient('Fictional A','1990-01-01','0000000001')").fetchone()[0]
    as_user(c,Q)
    other=c.execute("select register_patient('Fictional B','1990-01-01','0000000002')").fetchone()[0]
    assert c.execute("select id from patients").fetchall()==[(other,)]
    with pytest.raises(psycopg.Error): c.execute("update profiles set role='admin'")
    assert c.execute("select count(*) from audit_logs").fetchone()[0]==0
    as_user(c,A)
    doctor=c.execute("select id from doctors limit 1").fetchone()[0]
    day=today()+timedelta(days=1)
    if day.isoweekday()==7: day+=timedelta(days=1)
    assert c.execute("select generate_slots(%s,%s)",(doctor,day)).fetchone()[0]>0
    as_user(c,P)
    slot=c.execute("select id from free_slots(%s,%s) limit 1",(doctor,day)).fetchone()[0]
    with pytest.raises(psycopg.Error): c.execute("select book_visit(%s,%s,'test')",(other,slot))
    visit=c.execute("select book_visit(%s,%s,'test')",(patient,slot)).fetchone()[0]
    with pytest.raises(psycopg.Error): c.execute("select book_visit(%s,%s,'duplicate')",(patient,slot))
    with pytest.raises(psycopg.Error): c.execute("select change_visit(%s,'confirm')",(visit,))
    as_user(c,R)
    c.execute("select change_visit(%s,'confirm')",(visit,))
    assert c.execute("select token from appointments where id=%s",(visit,)).fetchone()[0]==1
    as_user(c,D)
    med=c.execute("select id from medicines limit 1").fetchone()[0]
    from psycopg.types.json import Jsonb
    c.execute("select finish_consultation(%s,'Fictional diagnosis','private',%s)",(visit,Jsonb([dict(medicine_id=str(med),dose="Demo",frequency="Demo",duration="Demo",quantity=101)])))
    rx=c.execute("select id from prescription_items limit 1").fetchone()[0]
    as_user(c,R)
    assert c.execute("select count(*) from consultations").fetchone()[0]==0
    with pytest.raises(psycopg.Error): c.execute("select dispense(%s)",(rx,))
    assert c.execute("select sum(remaining) from medicine_batches where medicine_id=%s",(med,)).fetchone()[0]==100
    as_user(c,A)
    c.execute("select receive_stock(%s,'TEST',%s,10)",(med,today()+timedelta(days=30)))
    as_user(c,R)
    assert c.execute("select patient_no from pharmacy_queue() where item_id=%s",(rx,)).fetchone()
    c.execute("select dispense(%s)",(rx,))
    with pytest.raises(psycopg.Error): c.execute("select dispense(%s)",(rx,))
    invoice=c.execute("select issue_invoice(%s)",(visit,)).fetchone()[0]
    total=c.execute("select total from invoices where id=%s",(invoice,)).fetchone()[0]
    assert c.execute("select sum(amount) from invoice_items where invoice_id=%s",(invoice,)).fetchone()[0]==total
    key=uuid.uuid4()
    payment=c.execute("select record_payment(%s,%s,'cash','',%s)",(invoice,total,key)).fetchone()[0]
    assert c.execute("select record_payment(%s,%s,'cash','',%s)",(invoice,total,key)).fetchone()[0]==payment
    with pytest.raises(psycopg.Error): c.execute("select record_payment(%s,1,'cash','',%s)",(invoice,uuid.uuid4()))
    as_user(c,Q)
    assert c.execute("select count(*) from invoices").fetchone()[0]==0
    assert c.execute("select count(*) from consultations").fetchone()[0]==0
    assert c.execute("select count(*) from pharmacy_queue()").fetchone()[0]==0
    as_user(c,P)
    assert c.execute("select total from invoices where id=%s",(invoice,)).fetchone()[0]==total
    assert c.execute("select diagnosis from consultations").fetchone()[0]=="Fictional diagnosis"
    as_user(c,A)
    assert c.execute("select count(*) from audit_logs").fetchone()[0]>0
    c.execute("reset role")
    c.execute("set role anon")
    with pytest.raises(psycopg.Error): c.execute("select * from patients")
    with pytest.raises(psycopg.Error): c.execute("select register_patient('A','1990-01-01','0000000000')")
    c.execute("reset role")
