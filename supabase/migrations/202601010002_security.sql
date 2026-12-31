begin;
create function public.my_role() returns public.app_role language sql stable security definer set search_path='' as $$
 select role from public.profiles where id=auth.uid()
$$;
create function public.is_staff() returns boolean language sql stable security definer set search_path='' as $$
 select coalesce(public.my_role() in ('admin','receptionist'),false)
$$;
create function public.owns_patient(p uuid) returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.patients where id=p and profile_id=auth.uid() and public.my_role()='patient')
$$;
create function public.owns_doctor(d uuid) returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.doctors where id=d and profile_id=auth.uid() and active and public.my_role()='doctor')
$$;
create function public.assigned_patient(p uuid) returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.appointments a join public.doctors d on d.id=a.doctor_id
 where a.patient_id=p and d.profile_id=auth.uid() and d.active and public.my_role()='doctor' and a.status in ('confirmed','completed'))
$$;
create function public.can_visit(a uuid) returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.appointments v where v.id=a and
 (public.is_staff() or public.owns_patient(v.patient_id) or public.owns_doctor(v.doctor_id)))
$$;
create function public.can_clinical(a uuid) returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.appointments v where v.id=a and
 (public.my_role()='admin' or public.owns_patient(v.patient_id) or public.assigned_patient(v.patient_id)))
$$;
create function public.can_rx(r uuid) returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.prescriptions p join public.consultations c on c.id=p.consultation_id
 where p.id=r and (public.is_staff() or public.can_clinical(c.appointment_id)))
$$;
create function public.can_invoice(i uuid) returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.invoices n join public.appointments a on a.id=n.appointment_id
 where n.id=i and (public.is_staff() or public.owns_patient(a.patient_id)))
$$;
do $$ declare t text; begin
 foreach t in array array['profiles','departments','doctors','patients','doctor_schedules','appointment_slots','appointments','consultations','medicines','medicine_batches','prescriptions','prescription_items','dispensations','stock_movements','invoices','invoice_items','payments','audit_logs'] loop
 execute format('alter table public.%I enable row level security',t);
 execute format('revoke all on public.%I from anon, authenticated',t);
 execute format('grant select on public.%I to authenticated',t);
 end loop;
end $$;
create policy profile_read on public.profiles for select to authenticated using(id=auth.uid() or public.my_role()='admin');
create policy department_read on public.departments for select to authenticated using(public.my_role() is not null);
create policy doctor_read on public.doctors for select to authenticated using(public.my_role() is not null);
create policy schedule_read on public.doctor_schedules for select to authenticated using(public.my_role() is not null);
create policy slot_read on public.appointment_slots for select to authenticated using(public.my_role() is not null);
create policy patient_read on public.patients for select to authenticated using(public.is_staff() or public.owns_patient(id) or public.assigned_patient(id));
create policy visit_read on public.appointments for select to authenticated using(public.can_visit(id));
create policy consult_read on public.consultations for select to authenticated using(public.can_clinical(appointment_id));
create policy rx_read on public.prescriptions for select to authenticated using(public.can_rx(id));
create policy rx_item_read on public.prescription_items for select to authenticated using(public.can_rx(prescription_id));
create policy medicine_read on public.medicines for select to authenticated using(public.my_role() is not null);
create policy batch_read on public.medicine_batches for select to authenticated using(public.is_staff());
create policy disp_read on public.dispensations for select to authenticated using(exists(select 1 from public.prescription_items i where i.id=prescription_item_id and public.can_rx(i.prescription_id)));
create policy movement_read on public.stock_movements for select to authenticated using(public.my_role()='admin');
create policy invoice_read on public.invoices for select to authenticated using(public.can_invoice(id));
create policy invoice_item_read on public.invoice_items for select to authenticated using(public.can_invoice(invoice_id));
create policy payment_read on public.payments for select to authenticated using(public.can_invoice(invoice_id));
create policy audit_read on public.audit_logs for select to authenticated using(public.my_role()='admin');
-- Direct catalog writes only; core transactions have no direct write grants.
do $$ declare t text; begin
 foreach t in array array['departments','doctors','doctor_schedules','medicines'] loop
 execute format('grant insert,update on public.%I to authenticated',t);
 execute format('create policy admin_write on public.%I for all to authenticated using(public.my_role()=''admin'') with check(public.my_role()=''admin'')',t);
 end loop;
end $$;
-- Remove anonymous access to all public functions, including trigger functions.
revoke execute on all functions in schema public from public,anon;
grant execute on function public.my_role(),public.is_staff(),public.owns_patient(uuid),public.owns_doctor(uuid),public.assigned_patient(uuid),public.can_visit(uuid),public.can_clinical(uuid),public.can_rx(uuid),public.can_invoice(uuid) to authenticated;
commit;
