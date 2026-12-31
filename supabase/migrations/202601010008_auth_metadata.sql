begin;

create or replace function public.on_signup() returns trigger language plpgsql security definer set search_path='' as $$
begin
 insert into public.profiles(id,full_name) values(new.id, coalesce(nullif(left(trim(new.raw_user_meta_data->>'full_name'),120),''),'Patient'));
 return new;
end $$;
create or replace function public.apply_doctor_account() returns trigger language plpgsql security definer set search_path='' as $$
declare
 provision jsonb := to_jsonb(new)->'raw_app_meta_data'->'lifecare_doctor';
 actor uuid;
 doctor uuid;
 label text := coalesce(nullif(left(trim(new.raw_user_meta_data->>'full_name'),120),''),'Patient');
begin
 if provision is null or (tg_op='UPDATE' and to_jsonb(old)->'raw_app_meta_data'->'lifecare_doctor' is not null) then
   return new;
 end if;
 actor := (provision->>'actor')::uuid;
 perform 1 from public.profiles where id=actor and role='admin' for share;
 if not found then raise exception 'Administrator required'; end if;
 update public.profiles set role='doctor',full_name=label where id=new.id and role='patient';
 if not found then raise exception 'New profile required'; end if;
 insert into public.doctors(profile_id,department_id,name,specialization,fee,active)
 values(new.id,(provision->>'department')::uuid,label,provision->>'specialization',
        (provision->>'fee')::numeric,(provision->>'active')::boolean) returning id into doctor;
 insert into public.doctor_schedules(doctor_id,weekday,start_time,end_time,slot_minutes)
 select doctor,d::int,(provision->>'start')::time,(provision->>'end')::time,(provision->>'minutes')::int
 from jsonb_array_elements_text(provision->'days') as days(d);
 insert into public.audit_logs(actor_id,action,entity,record_id) values(actor,'CREATE_ACCOUNT','doctors',doctor::text);
 return new;
end $$;
-- Auth may write app metadata after the initial signup insert.
create trigger provision_doctor after insert or update on auth.users
for each row execute function public.apply_doctor_account();
commit;
