begin;
create function public.pharmacy_queue() returns table(item_id uuid,patient_no bigint,patient_name text,visit_id uuid)
language sql stable security definer set search_path='' as $$
 select i.id,p.patient_no,p.full_name,a.id
 from public.prescription_items i join public.prescriptions r on r.id=i.prescription_id
 join public.consultations c on c.id=r.consultation_id join public.appointments a on a.id=c.appointment_id
 join public.patients p on p.id=a.patient_id where public.is_staff()
 and not exists(select 1 from public.dispensations d where d.prescription_item_id=i.id)
$$;
revoke execute on function public.pharmacy_queue() from public,anon;
grant execute on function public.pharmacy_queue() to authenticated;
alter table public.prescription_items add constraint nonempty_directions check(length(trim(dose))>0 and length(trim(frequency))>0 and length(trim(duration))>0);
alter table public.doctors add constraint nonempty_doctor check(length(trim(name))>0 and length(trim(specialization))>0);
alter table public.medicines add constraint nonempty_medicine check(length(trim(name))>0 and length(trim(unit))>0);
commit;
