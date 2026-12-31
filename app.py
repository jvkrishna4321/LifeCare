import logging
import streamlit as st
from lifecare.auth import NAV, login, signup
from lifecare.config import Settings
from lifecare.repository import Repository
from lifecare import ui

st.set_page_config(page_title="LifeCare+",page_icon="🏥",layout="wide")
settings=Settings.load()
st.sidebar.title("✚ LifeCare+")
st.sidebar.caption("Hospital management system")
if not settings.ready:
    st.title("Welcome to LifeCare+")
    st.warning("Configure SUPABASE_URL and SUPABASE_ANON_KEY in .env to connect your local Supabase instance.")
    st.info("See the README for local database and demo account setup. No public deployment is configured.")
    st.stop()

if "client" not in st.session_state:
    st.title("Welcome to LifeCare+")
    st.caption("Secure hospital workspace")
    if st.session_state.pop("signed_up",False): st.success("Account created. Confirm your email if required, then sign in.")
    tab, reg=st.tabs(["Sign in","Create patient account"])
    with tab:
        with st.form("login"):
            email=st.text_input("Email")
            password=st.text_input("Password",type="password")
            if st.form_submit_button("Sign in",type="primary"):
                try:
                    client,profile=login(settings,email,password)
                    st.session_state.update(client=client,profile=profile)
                    st.rerun()
                except Exception:
                    st.error("Sign-in failed. Check credentials and account status.")
    with reg:
        with st.form("signup"):
            name=st.text_input("Full name")
            mail=st.text_input("Email address")
            pw=st.text_input("Create password",type="password")
            if st.form_submit_button("Create patient account"):
                if len(pw)<12 or not name.strip(): st.error("Enter your name and a password of at least 12 characters.")
                else:
                    try:
                        signup(settings,name,mail,pw)
                        st.session_state["signed_up"]=True; st.rerun()
                    except Exception: st.error("Unable to register. Check account details or contact reception.")
    st.stop()

client=st.session_state["client"]
try:
    session=client.auth.get_session()
    if not session: raise ValueError("Session expired")
    profile=client.table("profiles").select("id,full_name,role").eq("id",session.user.id).single().execute().data
    role=profile["role"]
    if role not in NAV: raise ValueError("Invalid role")
except Exception:
    st.session_state.clear()
    st.error("Session unavailable. Reload to sign in again.")
    st.stop()
st.sidebar.markdown(f"**{profile['full_name']}**")
st.sidebar.caption(role.capitalize())
if st.sidebar.button("Sign out"):
    try: client.auth.sign_out()
    finally: st.session_state.clear()
    st.rerun()
with st.sidebar.expander("Change password"):
    with st.form("change_password"):
        new_password=st.text_input("New password",type="password")
        confirm_password=st.text_input("Confirm password",type="password")
        if st.form_submit_button("Update password"):
            if len(new_password)<12 or new_password!=confirm_password:
                st.error("Use at least 12 characters and matching passwords.")
            else:
                try:
                    client.auth.update_user({"password":new_password})
                    st.success("Password updated.")
                except Exception: st.error("Password update failed. Sign in again or contact an administrator.")
page=st.sidebar.radio("Navigation",NAV[role])
st.sidebar.divider()
st.sidebar.caption("Local pilot · fictional data only")
if msg:=st.session_state.pop("notice",None): st.success(msg)
db=Repository(client)
try:
    if page=="Overview": ui.overview(db,role)
    elif page in ("Patients","My profile"): ui.patients(db,role)
    elif page=="Appointments": ui.appointments(db,role)
    elif page=="Doctors & schedules": ui.doctors(db)
    elif page=="Consultations": ui.consultations(db)
    elif page=="Medical records": st.title("Medical records"); ui.records(db)
    elif page=="Pharmacy": ui.pharmacy(db,role)
    elif page=="Billing": ui.billing(db,role)
    elif page=="Reports": ui.reports(db)
    elif page=="Users & audit": ui.audit(db)
except Exception as error:
    # Avoid dumping PHI, credentials or request bodies to the browser or log.
    logging.warning("LifeCare request failed (%s)",type(error).__name__)
    st.error("The operation could not be completed. Verify required inputs, permissions, slot availability or stock and try again. No partial transactional changes are committed by a failed RPC.")
