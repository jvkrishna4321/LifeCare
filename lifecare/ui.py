from datetime import date, datetime
from decimal import Decimal
import uuid
import pandas as pd
import streamlit as st
from lifecare.config import today, TZ
from lifecare.money import balance, inr, money
from lifecare.pdf import receipt

def pick(label, rows, fmt=lambda r:r["name"], key=None, index=0):
    if not rows:
        st.info(f"No options available for {label.lower()}.")
        return None
    return st.selectbox(label, rows, format_func=fmt, key=key, index=index)

def table(rows, fields=None):
    if not rows:
        st.info("No records found.")
        return
    df = pd.DataFrame(rows)
    if fields:
        df = df[[c for c in fields if c in df.columns]]
    st.dataframe(df, hide_index=True, use_container_width=True)

def person(r):
    return f"LC-{r['patient_no']:06d} · {r['full_name']}"

def local_time(value):
    return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(TZ).strftime("%d %b %Y, %I:%M %p")

def success(message):
    st.session_state["notice"] = message
    st.rerun()

def overview(db, role):
    st.title("Hospital overview" if role=="admin" else {"doctor":"Doctor dashboard","receptionist":"Reception desk","patient":"Patient portal"}[role])
    visits=db.rows("appointments")
    patients=db.rows("patients")
    invoices=db.rows("invoices") if role!="doctor" else []
    payments=db.rows("payments") if role!="doctor" else []
    cols=st.columns(4)
    cols[0].metric("Patients" if role!="patient" else "My profile",len(patients))
    cols[1].metric("Appointments today",sum(v["visit_date"]==str(today()) for v in visits))
    cols[2].metric("Confirmed visits",sum(v["status"]=="confirmed" for v in visits))
    cols[3].metric("Collections" if role=="admin" else ("Completed" if role=="doctor" else "Outstanding"),inr(sum((money(p["amount"]) for p in payments),Decimal("0.00"))) if role=="admin" else (sum(v["status"]=="completed" for v in visits) if role=="doctor" else inr(sum((balance(i["total"],[p for p in payments if p["invoice_id"]==i["id"]]) for i in invoices),0))))
    if visits:
        st.subheader("Appointment status")
        st.bar_chart(pd.Series([v["status"] for v in visits]).value_counts())
    st.subheader("Today's schedule")
    display_visits(db,[v for v in visits if v["visit_date"]==str(today())])

def display_visits(db, visits):
    people={p["id"]:p["full_name"] for p in db.rows("patients")}
    doctors={d["id"]:d["name"] for d in db.rows("doctors")}
    slots={s["id"]:s["starts_at"] for s in db.rows("appointment_slots")}
    table([{"Patient":people.get(v["patient_id"],"Assigned patient"),"Doctor":doctors.get(v["doctor_id"],""),"Time":local_time(slots[v["slot_id"]]) if v["slot_id"] in slots else v["visit_date"],"Token":v["token"],"Status":v["status"]} for v in sorted(visits,key=lambda v:slots.get(v["slot_id"],""))])

def patients(db, role):
    st.title("My profile" if role=="patient" else "Patient records")
    rows=db.rows("patients")
    if role in ("admin","receptionist") or (role=="patient" and not rows):
        with st.form("patient"):
            name=st.text_input("Full name")
            dob=st.date_input("Date of birth",value=date(1990,1,1),min_value=date(1900,1,1),max_value=today())
            phone=st.text_input("Phone number")
            if st.form_submit_button("Register patient",type="primary"):
                db.rpc("register_patient",p_name=name.strip(),p_dob=str(dob),p_phone=phone.strip())
                success("Patient registered.")
    query=st.text_input("Search patient",key="patient_search") if role!="patient" else ""
    table([dict(Patient=person(p),Birth_date=p["dob"],Phone=p["phone"]) for p in rows if query.lower() in person(p).lower()])

def appointments(db, role):
    st.title("Appointments")
    book, manage=st.tabs(["Book appointment","Manage appointments"])
    with book:
        patient=pick("Patient",db.rows("patients"),person,key="book_patient")
        dept=pick("Department",db.rows("departments"),key="book_dept")
        doctor=pick("Doctor",[d for d in db.rows("doctors") if dept and d["department_id"]==dept["id"] and d["active"]],lambda d:f"{d['name']} · {d['specialization']} · {inr(d['fee'])}",key="book_doctor")
        day=st.date_input("Visit date",min_value=today(),key="book_day")
        if doctor:
            slot=pick("Available slot",db.rpc("free_slots",p_doctor=doctor["id"],p_day=str(day)),lambda s:local_time(s["starts_at"]),key="book_slot")
            reason=st.text_area("Reason for visit",max_chars=1000)
            if st.button("Book appointment",type="primary",disabled=not(patient and slot)):
                db.rpc("book_visit",p_patient=patient["id"],p_slot=slot["id"],p_reason=reason)
                success("Appointment booked.")
    with manage:
        visits=db.rows("appointments")
        display_visits(db,visits)
        names={p["id"]:p["full_name"] for p in db.rows("patients")}
        a=pick("Visit to manage",[v for v in visits if v["status"] in ("booked","confirmed")],lambda v:f"{v['visit_date']} · {names.get(v['patient_id'],'Patient')} · {v['status']} · {v['id'][:8]}",key="manage_visit")
        if a:
            c1,c2=st.columns(2)
            if role!="patient" and c1.button("Confirm & issue token",disabled=a["status"]!="booked"):
                db.rpc("change_visit",p_visit=a["id"],p_action="confirm")
                success("Visit confirmed.")
            if c2.button("Cancel appointment"):
                db.rpc("change_visit",p_visit=a["id"],p_action="cancel")
                success("Visit cancelled.")
            day=st.date_input("New date",min_value=today(),key="resched_day")
            slot=pick("New slot",db.rpc("free_slots",p_doctor=a["doctor_id"],p_day=str(day)),lambda s:local_time(s["starts_at"]),key="resched_slot")
            if st.button("Reschedule",disabled=not slot):
                db.rpc("change_visit",p_visit=a["id"],p_action="reschedule",p_slot=slot["id"])
                success("Visit rescheduled; confirmation required.")

def doctor_fields(departments, key, doctor=None):
    doctor = doctor or {}
    st.markdown("**Doctor details**")
    left, right = st.columns(2)
    name = left.text_input("Full name", doctor.get("name", ""), max_chars=120, key=f"{key}_name").strip()
    specialty = right.text_input("Specialization", doctor.get("specialization", ""), key=f"{key}_specialty").strip()
    index = next((i for i, d in enumerate(departments) if d["id"] == doctor.get("department_id")), 0)
    dept = left.selectbox("Department", departments, index=index, format_func=lambda d:d["name"], key=f"{key}_dept")
    fee = right.number_input("Consultation fee (INR)", 0.0, 9999999999.99,
                             value=float(doctor.get("fee", 0)), step=10.0, key=f"{key}_fee")
    active = st.checkbox("Active doctor", doctor.get("active", True), key=f"{key}_active",
                         help="Inactive doctors cannot access assigned visits. This does not disable sign-in.")
    return name, specialty, dept, fee, active


def doctor_form(db, departments, doctor=None):
    if not departments:
        st.info("Add a department first.")
        return
    key = f"edit_{doctor['id']}" if doctor else "add"
    profiles = [{"id": None, "full_name": "Not linked"}] + db.rows("profiles", role="doctor")
    login = doctor.get("profile_id") if doctor else None
    with st.form(f"doctor_{key}"):
        name, specialty, dept, fee, active = doctor_fields(departments, key, doctor)
        profile = pick("Doctor login", profiles, lambda p:p["full_name"], key=f"{key}_login",
                       index=next((i for i, p in enumerate(profiles) if p["id"] == login), 0))
        if not st.form_submit_button("Save changes" if doctor else "Add doctor", type="primary"):
            return
    if not name or not specialty:
        st.error("Enter the doctor's name and specialization.")
        return
    data = dict(name=name, specialization=specialty, fee=str(money(fee)), active=active,
                department_id=dept["id"], profile_id=profile["id"])
    if doctor:
        db.update("doctors", doctor["id"], **data)
        success("Doctor updated.")
    else:
        db.insert("doctors", **data)
        success("Doctor added.")


def create_doctor_account(db, departments):
    from datetime import time
    from supafunc.errors import FunctionsHttpError

    if not departments:
        st.info("Add a department first.")
        return
    with st.form("create_doctor", clear_on_submit=True):
        name, specialization, dept, fee, active = doctor_fields(departments, "new")
        st.markdown("**Login details**")
        email = st.text_input("Doctor email").strip()
        left, right = st.columns(2)
        password = left.text_input("Initial password", type="password", help="At least 12 characters.")
        confirm = right.text_input("Repeat initial password", type="password")
        st.caption("Ask the doctor to change the initial password after signing in. No email will be sent.")
        st.markdown("**Weekly schedule**")
        week = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
        days = st.multiselect("Working days", week)
        a,b,c = st.columns(3)
        start = a.time_input("Shift start", time(9))
        end = b.time_input("Shift end", time(13))
        minutes = c.number_input("Slot length (minutes)", 5, 120, 30)
        if not st.form_submit_button("Add doctor and create login", type="primary"):
            return
    if not name or not specialization or "@" not in email:
        st.error("Enter the doctor's name, specialization and email address.")
        return
    if len(password) < 12 or password != confirm:
        st.error("Enter matching passwords of at least 12 characters.")
        return
    if not days or (end.hour-start.hour)*60 + end.minute-start.minute < minutes:
        st.error("Choose working days and a shift long enough for at least one slot.")
        return
    payload = dict(name=name, email=email, password=password, specialization=specialization,
                   department=dept["id"], fee=str(money(fee)), active=active,
                   days=[week.index(day)+1 for day in days],
                   start=start.strftime("%H:%M"), end=end.strftime("%H:%M"), minutes=minutes)
    try:
        result = db.client.functions.invoke("create-doctor", {"body":payload, "responseType":"json"})
    except FunctionsHttpError as exc:
        st.error({409:"Email already registered. Use a different email or link the existing doctor login.",
                  403:"Only administrators can create doctors.", 401:"Sign in again to continue.",
                  422:"Check the email, password and department, then try again."
                  }.get(exc.status, "Check the local create-doctor function and database migrations."))
        return
    if result.get("created"):
        success(f"Created {name}'s login and weekly schedule. Use Generate slots to open dates for booking.")
    else:
        st.error("Could not verify account creation. Check Doctors before retrying.")

def delete_control(db, row, *, doctor=False):
    label = "Delete doctor account" if doctor and row["profile_id"] else (
        "Delete doctor" if doctor else "Delete department")
    with st.container(border=True) if doctor else st.expander(label):
        if doctor:
            if row["profile_id"]:
                st.warning("This permanently deletes the linked login and weekly schedule. If visits exist, the doctor stays inactive for visit history.")
            else:
                st.warning("This doctor has no linked login. Only doctors without visits can be removed.")
            st.caption("Resolve booked and confirmed visits first. Unused slots will be removed.")
        else:
            st.warning("This permanently deletes the department. Reassign all doctors first.")
        key = f"delete_{row['id']}_{row.get('profile_id')}"
        with st.form(key, clear_on_submit=True):
            typed = st.text_input(f"Type the exact name to confirm deletion of {row['name']}")
            if not st.form_submit_button(label):
                return
        if typed != row["name"]:
            st.error("Name did not match. Nothing was deleted.")
            return
        if doctor:
            result = db.rpc("delete_doctor_account", p_doctor=row["id"], p_profile=row["profile_id"], p_name=typed)
        else:
            result = db.rpc("delete_department", p_department=row["id"], p_name=typed)
        if result == "archived":
            success("Doctor login deleted. The inactive doctor record preserves visit history.")
        if result == "deleted":
            success(f"Deleted {typed}.")
        st.error({
            "pending":"Resolve booked or confirmed appointments before deleting this account.",
            "assigned":"Reassign all doctors, including inactive doctors, to another department first.",
            "protected":"This login is also linked to a patient or does not have the doctor role.",
            "history":"This doctor has visit history and must be retained. Mark the doctor inactive instead.",
        }.get(result, "The record changed. Refresh and check the selection."))


def doctors(db):
    st.title("Doctors & schedules")
    tabs=st.tabs(["Departments","Doctors","Weekly schedules","Generate slots"])
    with tabs[0]:
        departments = db.rows("departments")
        table(departments,["name"])
        with st.form("department"):
            name=st.text_input("Department name")
            if st.form_submit_button("Add department"):
                db.insert("departments",name=name.strip()); success("Department added.")
        if departments:
            target = pick("Department to delete", departments, key="remove_dept", index=None)
            if target:
                delete_control(db, target)
    with tabs[1]:
        ds = db.rows("doctors")
        names = {d["id"]: d["name"] for d in departments}
        table([{"Doctor": d["name"], "Specialization": d["specialization"],
                "Department": names.get(d.get("department_id"), "Unassigned"),
                "Fee (INR)": float(d["fee"]), "Status": "Active" if d["active"] else "Inactive",
                "Login": "Linked" if d.get("profile_id") else "Not linked"} for d in ds])

        def doctor_label(d):
            return f"{d['name']} · {d['specialization']} · {d['id'][:8]}"

        add, edit, remove = st.tabs(["Add doctor", "Edit doctor", "Delete doctor"])
        with add:
            create_login = st.toggle("Create a new login", key="create_doctor_login",
                                     help="Leave off to link an existing login or add a doctor without one.")
            if create_login:
                create_doctor_account(db, departments)
            else:
                doctor_form(db, departments)
        with edit:
            selected = pick("Doctor to edit", ds, doctor_label, key="edit_doc", index=None)
            if selected:
                doctor_form(db, departments, selected)
        with remove:
            target = pick("Doctor to delete", ds, doctor_label, key="remove_doc", index=None)
            if target:
                delete_control(db, target, doctor=True)
    with tabs[2]:
        table(db.rows("doctor_schedules"),["doctor_id","weekday","start_time","end_time","slot_minutes"])
        doctor=pick("Doctor",ds,doctor_label,key="schedule_doc")
        from datetime import time
        with st.form("schedule"):
            weekday=st.selectbox("Weekday",range(1,8),format_func=lambda n:["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"][n-1])
            start=st.time_input("Start",time(9)); end=st.time_input("End",time(13)); mins=st.number_input("Minutes per slot",5,120,30)
            if st.form_submit_button("Save schedule",disabled=not doctor):
                existing=db.rows("doctor_schedules",doctor_id=doctor["id"],weekday=weekday)
                data=dict(doctor_id=doctor["id"],weekday=weekday,start_time=str(start),end_time=str(end),slot_minutes=mins)
                if existing: db.update("doctor_schedules",existing[0]["id"],**data)
                else: db.insert("doctor_schedules",**data)
                success("Schedule saved.")
    with tabs[3]:
        doctor=pick("Doctor",ds,doctor_label,key="slots_doc")
        day=st.date_input("Date",min_value=today(),key="generate_day")
        if st.button("Generate available slots",disabled=not doctor):
            n=db.rpc("generate_slots",p_doctor=doctor["id"],p_day=str(day)); success(f"{n} slots generated.")
        if doctor:
            slots=db.rows("appointment_slots",doctor_id=doctor["id"])
            table(slots,["starts_at","ends_at","is_open"])
            s=pick("Manage slot",slots,lambda x:local_time(x["starts_at"])+(" · Open" if x["is_open"] else " · Closed"),key="slot_manage")
            if s and st.button("Close slot" if s["is_open"] else "Reopen slot"):
                db.rpc("set_slot_open",p_slot=s["id"],p_open=not s["is_open"]); success("Slot updated.")

def records(db):
    st.subheader("Visit history")
    history=db.rpc("clinical_history")
    table(history,["patient_no","patient_name","visit_date","diagnosis","notes","created_at"])
    meds={m["id"]:m["name"] for m in db.rows("medicines")}
    st.subheader("Prescriptions")
    rxs={r["id"]:r["consultation_id"] for r in db.rows("prescriptions")}
    consults={c["id"]:c["appointment_id"] for c in db.rows("consultations")}
    patients_by_visit={h["appointment_id"]:h["patient_name"] for h in history}
    table([dict(Patient=patients_by_visit.get(consults.get(rxs.get(p["prescription_id"])),""),Medicine=meds.get(p["medicine_id"],""),Dose=p["dose"],Frequency=p["frequency"],Duration=p["duration"],Quantity=p["quantity"],Prescription=p["prescription_id"]) for p in db.rows("prescription_items")])

def consultations(db):
    st.title("Consultations")
    visits=db.rows("appointments")
    display_visits(db,visits)
    people={p["id"]:person(p) for p in db.rows("patients")}
    a=pick("Confirmed patient",[v for v in visits if v["status"]=="confirmed"],lambda v:f"Token {v['token']} · {people.get(v['patient_id'],'Patient')} · {v['visit_date']}",key="visit_consult")
    if a:
        diagnosis=st.text_area("Diagnosis")
        notes=st.text_area("Clinical notes")
        st.markdown("**Prescription**")
        count=st.number_input("Number of different medicines",0,10,0)
        meds=db.rows("medicines")
        items=[]
        for ix in range(count):
            with st.container(border=True):
                med=pick(f"Medicine {ix+1}",meds,key=f"med{ix}")
                cols=st.columns(3)
                dose=cols[0].text_input("Dose",key=f"dose{ix}")
                frequency=cols[1].text_input("Frequency",key=f"freq{ix}")
                duration=cols[2].text_input("Duration",key=f"duration{ix}")
                quantity=st.number_input("Quantity",1,10000,1,key=f"qty{ix}")
                if med: items.append(dict(medicine_id=med["id"],dose=dose,frequency=frequency,duration=duration,quantity=quantity))
        if st.button("Complete consultation",type="primary"):
            if not diagnosis.strip() or len(items)!=count or any(not all(i[k].strip() for k in ("dose","frequency","duration")) for i in items) or len({i["medicine_id"] for i in items})!=len(items):
                st.error("Enter a diagnosis and complete, distinct prescription items.")
            else:
                db.rpc("finish_consultation",p_visit=a["id"],p_diagnosis=diagnosis,p_notes=notes,p_items=items)
                success("Consultation completed.")
    records(db)

def pharmacy(db, role):
    st.title("Pharmacy")
    meds=db.rows("medicines")
    batches=db.rows("medicine_batches")
    stock={m["id"]:sum(b["remaining"] for b in batches if b["medicine_id"]==m["id"] and b["expires_on"]>str(today())) for m in meds}
    table([{"Medicine":m["name"],"Available":stock[m["id"]],"Price (INR)":m["price"],"Status":"LOW STOCK" if stock[m["id"]]<=m["reorder_level"] else "In stock"} for m in meds])
    st.subheader("Batch & expiry register")
    table(batches,["medicine_id","lot","expires_on","remaining"])
    if role=="admin":
        with st.expander("Medicine catalog"):
            m=pick("Medicine", [{"id":None,"name":"New medicine","unit":"","price":0,"reorder_level":10}]+meds,key="catalog")
            with st.form("medicine"):
                name=st.text_input("Name",value=m["name"] if m["id"] else "")
                unit=st.text_input("Unit",value=m["unit"])
                price=st.number_input("Unit price (INR)",min_value=0.0,value=float(m["price"]),step=0.5)
                reorder=st.number_input("Low stock threshold",min_value=0,value=m["reorder_level"])
                if st.form_submit_button("Save medicine"):
                    data=dict(name=name.strip(),unit=unit.strip(),price=str(money(price)),reorder_level=reorder)
                    if m["id"]: db.update("medicines",m["id"],**data)
                    else: db.insert("medicines",**data)
                    success("Catalog saved.")
        with st.expander("Receive stock"):
            med=pick("Medicine to receive",meds,key="recv_med")
            with st.form("receive"):
                lot=st.text_input("Batch lot")
                expiry=st.date_input("Expiry",min_value=today())
                qty=st.number_input("Quantity",1,100000,1)
                if st.form_submit_button("Receive",disabled=not med):
                    db.rpc("receive_stock",p_medicine=med["id"],p_lot=lot,p_expiry=str(expiry),p_quantity=qty); success("Stock received.")
    st.subheader("Dispense prescribed medicines")
    filled={d["prescription_item_id"] for d in db.rows("dispensations")}
    mednames={m["id"]:m["name"] for m in meds}
    pending=[i for i in db.rows("prescription_items") if i["id"] not in filled]
    queue={r["item_id"]:r for r in db.rpc("pharmacy_queue")}
    item=pick("Prescription item",[i for i in pending if i["id"] in queue],lambda i:f"LC-{queue[i['id']]['patient_no']:06d} · {queue[i['id']]['patient_name']} · {mednames.get(i['medicine_id'],'Medicine')} × {i['quantity']}",key="dispense")
    if item:
        st.write(f"Dose: {item['dose']} · Frequency: {item['frequency']} · Duration: {item['duration']}")
        st.warning("Verify the prescription and patient identity before recording dispensing.")
        check=st.checkbox("Prescription and patient identity verified")
        if st.button("Record full dispensing",type="primary",disabled=not check):
            db.rpc("dispense",p_item=item["id"]); success("Dispensed; inventory updated.")

def billing(db,role):
    st.title("Billing & payments")
    invoices=db.rows("invoices")
    visits={a["id"]:a for a in db.rows("appointments")}
    people={p["id"]:person(p) for p in db.rows("patients")}
    if role!="patient":
        issued={i["appointment_id"] for i in invoices}
        a=pick("Completed visit to bill",[v for v in visits.values() if v["status"]=="completed" and v["id"] not in issued],lambda v:f"{people.get(v['patient_id'],'Patient')} · {v['visit_date']}",key="bill_visit")
        if st.button("Generate itemized invoice",disabled=not a):
            db.rpc("issue_invoice",p_visit=a["id"]); success("Invoice issued.")
    invoice=pick("Invoice history",invoices,lambda i:f"LC-INV-{i['invoice_no']:06d} · {inr(i['total'])}",key="invoice")
    if invoice:
        items=db.rows("invoice_items",invoice_id=invoice["id"])
        pays=db.rows("payments",invoice_id=invoice["id"])
        due=balance(invoice["total"],pays)
        cols=st.columns(3)
        cols[0].metric("Total",inr(invoice["total"]))
        cols[1].metric("Paid",inr(money(invoice["total"])-due))
        cols[2].metric("Balance",inr(due))
        table(items,["description","quantity","unit_price","amount"])
        table(pays,["created_at","amount","method","reference"])
        if role!="patient" and due>0:
            request_key=f"payment_request_{invoice['id']}"
            if request_key not in st.session_state: st.session_state[request_key]=str(uuid.uuid4())
            with st.form("payment"):
                amt=st.text_input("Amount (INR)",value=str(due))
                method=st.selectbox("Method",["cash","card","upi","bank"])
                ref=st.text_input("External reference (optional)")
                if st.form_submit_button("Record payment",type="primary"):
                    value=money(amt)
                    if value<=0 or value>due: st.error("Payment must be positive and no greater than balance.")
                    else:
                        db.rpc("record_payment",p_invoice=invoice["id"],p_amount=str(value),p_method=method,p_reference=ref,p_request=st.session_state[request_key])
                        del st.session_state[request_key]; success("Payment recorded.")
        name=people.get(visits.get(invoice["appointment_id"],{}).get("patient_id"),"")
        st.download_button("Download invoice / receipt PDF",receipt(invoice,items,pays,name),file_name=f"LC-INV-{invoice['invoice_no']}.pdf",mime="application/pdf")

def reports(db):
    st.title("Reports & analytics")
    payments=db.rows("payments")
    if payments:
        df=pd.DataFrame(payments)
        df["Date"]=pd.to_datetime(df["created_at"],utc=True).dt.tz_convert("Asia/Kolkata").dt.date
        df["Amount"]=pd.to_numeric(df["amount"])
        st.subheader("Daily collections")
        st.bar_chart(df.groupby("Date")["Amount"].sum())
        st.download_button("Export collections CSV",df.groupby("Date")["Amount"].sum().to_csv(),"collections.csv","text/csv")
    visits=db.rows("appointments")
    doctors={d["id"]:d["name"] for d in db.rows("doctors")}
    if visits:
        df=pd.DataFrame(visits)
        df["Doctor"]=df["doctor_id"].map(doctors)
        st.subheader("Doctor-wise appointments")
        st.bar_chart(df.groupby("Doctor").size())
        st.subheader("Patient visit history")
        display_visits(db,visits)
    else: st.info("No appointments yet.")
    st.subheader("Stock report")
    meds=db.rows("medicines"); batches=db.rows("medicine_batches")
    table([{"Medicine":m["name"],"Unexpired units":sum(b["remaining"] for b in batches if b["medicine_id"]==m["id"] and b["expires_on"]>str(today())), "Threshold":m["reorder_level"]} for m in meds])

def audit(db):
    st.title("Users & audit")
    st.caption("Privileged account provisioning is restricted to the offline administrator script.")
    table(db.rows("profiles"),["full_name","role","created_at"])
    st.subheader("Recorded mutations")
    table(sorted(db.rows("audit_logs"),key=lambda x:x["id"],reverse=True),["created_at","actor_id","action","entity","record_id"])
