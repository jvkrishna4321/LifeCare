"""Offline administrator-only account creation and password reset for a local test stack."""
import argparse
import os
from getpass import getpass
from dotenv import load_dotenv
from supabase import create_client

def main():
    load_dotenv()
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("action",choices=["create","reset"])
    args.add_argument("email")
    args.add_argument("--role",choices=["admin","doctor","receptionist","patient"],default="patient")
    args.add_argument("--name")
    opts=args.parse_args()
    url=os.environ["SUPABASE_URL"]
    if not url.startswith(("http://127.0.0.1:","http://localhost:")):
        raise SystemExit("Restricted to local Supabase.")
    client=create_client(url,os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    password=getpass("New password (minimum 12 characters): ")
    if len(password)<12 or password!=getpass("Confirm password: "): raise SystemExit("Invalid passwords")
    if opts.action=="create":
        if not opts.name: raise SystemExit("--name is required")
        user=client.auth.admin.create_user({"email":opts.email,"password":password,"email_confirm":True,"user_metadata":{"full_name":opts.name}}).user
        client.table("profiles").update({"role":opts.role}).eq("id",user.id).execute()
        print("Account created; link a doctor profile in Doctors & schedules if needed.")
    else:
        page=1
        while True:
            users=client.auth.admin.list_users(page=page,per_page=100)
            user=next((u for u in users if u.email==opts.email),None)
            if user: break
            if len(users)<100: raise SystemExit("Account not found")
            page+=1
        client.auth.admin.update_user_by_id(user.id,{"password":password})
        print("Password updated. Review/revoke existing sessions through local Supabase Auth administration.")
if __name__=="__main__": main()
