-- Run with psql -v ON_ERROR_STOP=1 against local Supabase only.
begin;
do $$
declare
 admin_id uuid := gen_random_uuid();
 login_id uuid := gen_random_uuid();
 dept uuid;
 doc uuid;
 slot uuid;
 patient uuid;
begin
 insert into auth.users(id) values(admin_id),(login_id);
 update public.profiles set role='admin' where id=admin_id;
 update public.profiles set role='doctor' where id=login_id;
 insert into public.departments(name) values('Test '||admin_id) returning id into dept;
 insert into public.doctors(name,department_id,specialization,profile_id,fee)
 values('Example',dept,'General',login_id,50) returning id into doc;
 perform set_config('request.jwt.claim.sub',login_id::text,true);
 begin
   perform public.delete_doctor_account(doc,login_id,'Example');
   raise exception 'Doctor was allowed to delete';
 exception when raise_exception then
   if sqlerrm <> 'Access denied' then raise; end if;
 end;
 insert into public.doctor_schedules(doctor_id,weekday,start_time,end_time,slot_minutes)
 values(doc,1,'09:00','10:00',30);
 perform set_config('request.jwt.claim.sub',admin_id::text,true);
 assert public.delete_department(dept,'Test '||admin_id)='assigned';
 assert public.delete_doctor_account(doc,null,'Example')='changed';
 assert public.delete_doctor_account(doc,login_id,'Example')='deleted';
 assert not exists(select from auth.users where id=login_id);
 assert exists(select from public.audit_logs where actor_id=login_id);
 assert public.delete_department(dept,'Test '||admin_id)='deleted';

 login_id := gen_random_uuid();
 insert into auth.users(id) values(login_id);
 update public.profiles set role='doctor' where id=login_id;
 insert into public.departments(name) values('Test '||admin_id) returning id into dept;
 insert into public.doctors(name,department_id,specialization,profile_id,fee)
 values('History',dept,'General',login_id,50) returning id into doc;
 insert into public.appointment_slots(doctor_id,doctor_key,starts_at,ends_at)
 select id,slot_key,now()+interval '1 day',now()+interval '25 hours' from public.doctors where id=doc returning id into slot;
 insert into public.patients(full_name,dob,phone) values('Test','1990-01-01','0000000111') returning id into patient;
 insert into public.appointments(slot_id,patient_id,doctor_id,visit_date,fee) values(slot,patient,doc,current_date+1,50);
 assert public.delete_doctor_account(doc,login_id,'History')='pending';
 assert exists(select from auth.users where id=login_id);
 update public.appointments set status='cancelled' where doctor_id=doc;
 assert public.delete_doctor_account(doc,login_id,'History')='archived';
 assert not exists(select from auth.users where id=login_id);
 assert exists(select from public.doctors where id=doc and not active and profile_id is null);
 assert exists(select from public.appointments where doctor_id=doc);
end $$;
rollback;
