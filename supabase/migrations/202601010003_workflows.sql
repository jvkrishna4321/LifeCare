begin;
create function public.register_patient(p_name text,p_dob date,p_phone text) returns uuid language plpgsql security definer set search_path='' as $$
declare result uuid;
begin
 if public.my_role()='patient' then
 insert into public.patients(profile_id,full_name,dob,phone) values(auth.uid(),p_name,p_dob,p_phone) returning id into result;
 elsif public.is_staff() then
 insert into public.patients(full_name,dob,phone) values(p_name,p_dob,p_phone) returning id into result;
 else raise exception 'Access denied'; end if;
 return result;
end $$;
create function public.generate_slots(p_doctor uuid,p_day date) returns int language plpgsql security definer set search_path='' as $$
declare s public.doctor_schedules; n int;
begin
 if public.my_role() is distinct from 'admin' then raise exception 'Access denied'; end if;
 if p_day<(now() at time zone 'Asia/Kolkata')::date or p_day>(now() at time zone 'Asia/Kolkata')::date+90 then raise exception 'Invalid schedule date'; end if;
 select * into strict s from public.doctor_schedules where doctor_id=p_doctor and weekday=extract(isodow from p_day);
 insert into public.appointment_slots(doctor_id,doctor_key,starts_at,ends_at)
 select p_doctor,(select slot_key from public.doctors where id=p_doctor),t,t+make_interval(mins=>s.slot_minutes)
 from generate_series((p_day+s.start_time) at time zone 'Asia/Kolkata',
 ((p_day+s.end_time) at time zone 'Asia/Kolkata')-make_interval(mins=>s.slot_minutes),
 make_interval(mins=>s.slot_minutes)) t where t>now()
 on conflict(doctor_id,starts_at) do nothing;
 get diagnostics n=row_count; return n;
end $$;
create function public.free_slots(p_doctor uuid,p_day date) returns setof public.appointment_slots language sql stable security definer set search_path='' as $$
 select s.* from public.appointment_slots s join public.doctors d on d.id=s.doctor_id
 where public.my_role() is not null and d.active and s.doctor_id=p_doctor
 and (s.starts_at at time zone 'Asia/Kolkata')::date=p_day and s.starts_at>now()
 and not exists(select 1 from public.appointments a where a.slot_id=s.id and a.status!='cancelled')
 order by s.starts_at
$$;
create function public.book_visit(p_patient uuid,p_slot uuid,p_reason text) returns uuid language plpgsql security definer set search_path='' as $$
declare s public.appointment_slots; d public.doctors; result uuid;
begin
 if not(public.is_staff() or public.owns_patient(p_patient)) then raise exception 'Access denied'; end if;
 select * into strict s from public.appointment_slots where id=p_slot for update;
 select * into strict d from public.doctors where id=s.doctor_id and active;
 if s.starts_at<=now() then raise exception 'Slot has passed'; end if;
 insert into public.appointments(slot_id,patient_id,doctor_id,visit_date,fee,reason)
 values(s.id,p_patient,d.id,(s.starts_at at time zone 'Asia/Kolkata')::date,d.fee,left(coalesce(p_reason,''),1000)) returning id into result;
 return result;
end $$;
create function public.change_visit(p_visit uuid,p_action text,p_slot uuid default null) returns void language plpgsql security definer set search_path='' as $$
declare a public.appointments; s public.appointment_slots; next_token int;
begin
 select * into strict a from public.appointments where id=p_visit for update;
 if not(public.is_staff() or public.owns_patient(a.patient_id)) then raise exception 'Access denied'; end if;
 if a.status not in ('booked','confirmed') then raise exception 'Visit is closed'; end if;
 if p_action='confirm' and public.is_staff() and a.status='booked' then
 perform pg_advisory_xact_lock(hashtextextended(a.doctor_id::text||a.visit_date::text,0));
 select coalesce(max(token),0)+1 into next_token from public.appointments where doctor_id=a.doctor_id and visit_date=a.visit_date;
 update public.appointments set status='confirmed',token=next_token,updated_at=now() where id=a.id;
 elsif p_action='cancel' then
 update public.appointments set status='cancelled',updated_at=now() where id=a.id;
 elsif p_action='reschedule' then
 select * into strict s from public.appointment_slots where id=p_slot and doctor_id=a.doctor_id for update;
 if s.starts_at<=now() or not exists(select 1 from public.doctors where id=a.doctor_id and active) then raise exception 'Invalid new slot'; end if;
 update public.appointments set slot_id=s.id,visit_date=(s.starts_at at time zone 'Asia/Kolkata')::date,status='booked',token=null,updated_at=now() where id=a.id;
 else raise exception 'Invalid action'; end if;
end $$;
create function public.finish_consultation(p_visit uuid,p_diagnosis text,p_notes text,p_items jsonb) returns uuid language plpgsql security definer set search_path='' as $$
declare a public.appointments; c uuid; r uuid; item jsonb;
begin
 select * into strict a from public.appointments where id=p_visit for update;
 if not(public.owns_doctor(a.doctor_id) and public.my_role()='doctor') then raise exception 'Access denied'; end if;
 if a.status!='confirmed' then raise exception 'Confirm visit first'; end if;
 if jsonb_typeof(p_items) is distinct from 'array' or jsonb_array_length(p_items)>50 then raise exception 'Invalid prescription'; end if;
 insert into public.consultations(appointment_id,diagnosis,notes) values(a.id,p_diagnosis,coalesce(p_notes,'')) returning id into c;
 if jsonb_array_length(p_items)>0 then
 insert into public.prescriptions(consultation_id) values(c) returning id into r;
 for item in select * from jsonb_array_elements(p_items) loop
 insert into public.prescription_items(prescription_id,medicine_id,dose,frequency,duration,quantity)
 values(r,(item->>'medicine_id')::uuid,item->>'dose',item->>'frequency',item->>'duration',(item->>'quantity')::int);
 end loop;
 end if;
 update public.appointments set status='completed',updated_at=now() where id=a.id;
 return c;
end $$;
create function public.receive_stock(p_medicine uuid,p_lot text,p_expiry date,p_quantity int) returns uuid language plpgsql security definer set search_path='' as $$
declare b uuid;
begin
 if public.my_role() is distinct from 'admin' then raise exception 'Access denied'; end if;
 if p_quantity<=0 or p_expiry<=(now() at time zone 'Asia/Kolkata')::date or trim(p_lot)='' then raise exception 'Invalid batch'; end if;
 perform 1 from public.medicines where id=p_medicine for update;
 insert into public.medicine_batches(medicine_id,lot,expires_on,remaining) values(p_medicine,p_lot,p_expiry,p_quantity)
 on conflict(medicine_id,lot) do update set remaining=public.medicine_batches.remaining+excluded.remaining
 where public.medicine_batches.expires_on=excluded.expires_on returning id into b;
 if b is null then raise exception 'Lot expiry mismatch'; end if;
 insert into public.stock_movements(batch_id,delta) values(b,p_quantity); return b;
end $$;
create function public.dispense(p_item uuid) returns uuid language plpgsql security definer set search_path='' as $$
declare i public.prescription_items; a uuid; b public.medicine_batches; need int; take_qty int; result uuid; price numeric;
begin
 if not public.is_staff() then raise exception 'Access denied'; end if;
 select * into strict i from public.prescription_items where id=p_item for update;
 select c.appointment_id into strict a from public.prescriptions r join public.consultations c on c.id=r.consultation_id where r.id=i.prescription_id;
 perform 1 from public.appointments where id=a for update;
 if exists(select 1 from public.invoices where appointment_id=a) then raise exception 'Invoice already issued'; end if;
 select m.price into strict price from public.medicines m where m.id=i.medicine_id for update;
 insert into public.dispensations(prescription_item_id,quantity,unit_price) values(i.id,i.quantity,price) returning id into result;
 need:=i.quantity;
 for b in select * from public.medicine_batches where medicine_id=i.medicine_id and remaining>0 and expires_on>(now() at time zone 'Asia/Kolkata')::date order by expires_on,id for update loop
 take_qty:=least(need,b.remaining);
 update public.medicine_batches set remaining=remaining-take_qty where id=b.id;
 insert into public.stock_movements(batch_id,dispensation_id,delta) values(b.id,result,-take_qty);
 need:=need-take_qty; exit when need=0;
 end loop;
 if need>0 then raise exception 'Insufficient unexpired stock'; end if;
 return result;
end $$;
create function public.issue_invoice(p_visit uuid) returns uuid language plpgsql security definer set search_path='' as $$
declare a public.appointments; result uuid; charge numeric;
begin
 if not public.is_staff() then raise exception 'Access denied'; end if;
 select * into strict a from public.appointments where id=p_visit for update;
 if a.status!='completed' then raise exception 'Consultation incomplete'; end if;
 if exists(select 1 from public.consultations c join public.prescriptions r on r.consultation_id=c.id join public.prescription_items i on i.prescription_id=r.id where c.appointment_id=a.id and not exists(select 1 from public.dispensations d where d.prescription_item_id=i.id)) then raise exception 'Dispense all prescribed items first'; end if;
 select a.fee+coalesce(sum(d.quantity*d.unit_price),0) into charge from public.consultations c join public.prescriptions r on r.consultation_id=c.id join public.prescription_items i on i.prescription_id=r.id join public.dispensations d on d.prescription_item_id=i.id where c.appointment_id=a.id;
 insert into public.invoices(appointment_id,total) values(a.id,charge) returning id into result;
 insert into public.invoice_items(invoice_id,description,quantity,unit_price) values(result,'Consultation',1,a.fee);
 insert into public.invoice_items(invoice_id,description,quantity,unit_price)
 select result,m.name,d.quantity,d.unit_price from public.consultations c join public.prescriptions r on r.consultation_id=c.id join public.prescription_items i on i.prescription_id=r.id join public.dispensations d on d.prescription_item_id=i.id join public.medicines m on m.id=i.medicine_id where c.appointment_id=a.id;
 return result;
end $$;
create function public.record_payment(p_invoice uuid,p_amount numeric,p_method text,p_reference text,p_request uuid) returns uuid language plpgsql security definer set search_path='' as $$
declare n public.invoices; paid numeric; result uuid;
begin
 if not public.is_staff() then raise exception 'Access denied'; end if;
 select * into strict n from public.invoices where id=p_invoice for update;
 select id into result from public.payments where request_id=p_request and invoice_id=p_invoice and amount=p_amount and method=p_method and reference=coalesce(p_reference,'');
 if result is not null then return result; end if;
 select coalesce(sum(amount),0) into paid from public.payments where invoice_id=n.id;
 if p_amount is null or p_amount<=0 or p_amount<>round(p_amount,2) or paid+p_amount>n.total then raise exception 'Invalid payment amount'; end if;
 insert into public.payments(invoice_id,amount,method,reference,request_id) values(n.id,p_amount,p_method,coalesce(p_reference,''),p_request) returning id into result;
 return result;
end $$;
revoke execute on all functions in schema public from public,anon;
grant execute on function public.register_patient(text,date,text),public.generate_slots(uuid,date),public.free_slots(uuid,date),public.book_visit(uuid,uuid,text),public.change_visit(uuid,text,uuid),public.finish_consultation(uuid,text,text,jsonb),public.receive_stock(uuid,text,date,int),public.dispense(uuid),public.issue_invoice(uuid),public.record_payment(uuid,numeric,text,text,uuid) to authenticated;
commit;
