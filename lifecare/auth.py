from supabase import create_client
from supabase.lib.client_options import ClientOptions

NAV = {
    "admin": ["Overview", "Patients", "Appointments", "Doctors & schedules", "Pharmacy", "Billing", "Reports", "Users & audit"],
    "doctor": ["Overview", "Consultations", "Patients"],
    "receptionist": ["Overview", "Patients", "Appointments", "Pharmacy", "Billing"],
    "patient": ["Overview", "My profile", "Appointments", "Medical records", "Billing"],
}

def login(settings, email, password):
    client = create_client(settings.url, settings.key, options=ClientOptions(auto_refresh_token=True, persist_session=False))
    response = client.auth.sign_in_with_password({"email": email, "password": password})
    if not response.user or not response.session:
        raise ValueError("Login unsuccessful")
    profile = client.table("profiles").select("id,full_name,role").eq("id", response.user.id).single().execute().data
    if not profile or profile.get("role") not in NAV:
        client.auth.sign_out()
        raise ValueError("Account not provisioned")
    return client, profile

def signup(settings, name, email, password):
    client = create_client(settings.url, settings.key, options=ClientOptions(persist_session=False))
    return client.auth.sign_up({"email":email,"password":password,"options":{"data":{"full_name":name}}})
