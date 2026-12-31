"""Run once after local Supabase reset. Never run against real patient data."""
import os
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from dotenv import load_dotenv
from supabase import create_client

env_path = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(env_path)
required = ("SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY", "DEMO_PASSWORD")
missing = [key for key in required if not os.getenv(key, "").strip()]
if missing:
    raise SystemExit(f"Set {', '.join(missing)} in {env_path}. See .env.example for the template.")
url=os.environ["SUPABASE_URL"]
if not url.startswith(("http://127.0.0.1:","http://localhost:")):
    raise SystemExit("Demo provisioning is restricted to local Supabase.")
password=os.environ["DEMO_PASSWORD"]
if len(password)<12: raise SystemExit("Set a demo password of at least 12 characters.")
service=create_client(url,os.environ["SUPABASE_SERVICE_ROLE_KEY"])
ids={}
for role,name in [("admin","Demo Administrator"),("doctor","Dr. Demo Rao"),("receptionist","Demo Receptionist"),("patient","Fictional Patient")]:
    email=f"{role}@lifecare.example"
    existing=next((u for u in service.auth.admin.list_users() if u.email==email),None)
    user=existing or service.auth.admin.create_user({"email":email,"password":password,"email_confirm":True,"user_metadata":{"full_name":name}}).user
    ids[role]=user.id
    service.table("profiles").update({"role":role,"full_name":name}).eq("id",user.id).execute()
    if existing: service.auth.admin.update_user_by_id(user.id,{"password":password})
service.table("doctors").update({"profile_id":ids["doctor"]}).eq("name","Dr. Demo Rao").execute()
patient=create_client(url,os.environ["SUPABASE_ANON_KEY"])
patient.auth.sign_in_with_password({"email":"patient@lifecare.example","password":password})
rows=patient.table("patients").select("id").execute().data
pid=rows[0]["id"] if rows else patient.rpc("register_patient",{"p_name":"Fictional Patient","p_dob":"1995-03-15","p_phone":"0000000001"}).execute().data
admin=create_client(url,os.environ["SUPABASE_ANON_KEY"])
admin.auth.sign_in_with_password({"email":"admin@lifecare.example","password":password})
doctor=admin.table("doctors").select("id").eq("name","Dr. Demo Rao").single().execute().data["id"]
day=datetime.now(ZoneInfo("Asia/Kolkata")).date()+timedelta(days=1)
if day.isoweekday()==7: day+=timedelta(days=1)
admin.rpc("generate_slots",{"p_doctor":doctor,"p_day":str(day)}).execute()
slots=patient.rpc("free_slots",{"p_doctor":doctor,"p_day":str(day)}).execute().data
if slots and not patient.table("appointments").select("id").execute().data:
    patient.rpc("book_visit",{"p_patient":pid,"p_slot":slots[0]["id"],"p_reason":"Fictional demonstration visit"}).execute()
print("Four fictional demo accounts configured. Use the password from your .env.")
