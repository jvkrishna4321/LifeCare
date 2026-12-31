begin;
create function public.clinical_history() returns table(appointment_id uuid,patient_id uuid,patient_no bigint,patient_name text,visit_date date,diagnosis text,notes text,created_at timestamptz)
language sql stable security definer set search_path='' as $$
select a.id,p.id,p.patient_no,p.full_name,a.visit_date,c.diagnosis,c.notes,c.created_at
from public.consultations c join public.appointments a on a.id=c.appointment_id
join public.patients p on p.id=a.patient_id
where public.can_clinical(a.id) order by a.visit_date desc,c.created_at desc
$$;
revoke execute on function public.clinical_history() from public,anon;
grant execute on function public.clinical_history() to authenticated;
commit;
