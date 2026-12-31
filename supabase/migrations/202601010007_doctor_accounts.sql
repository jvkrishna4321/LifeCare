begin;
-- The Edge Function checks this with the caller's JWT before calling Auth.
create function public.can_create_doctor() returns boolean language sql stable
set search_path='' as $$ select coalesce(public.my_role()='admin', false) $$;
revoke all on function public.can_create_doctor() from public, anon;
grant execute on function public.can_create_doctor() to authenticated;

-- Only the Auth admin API can set app_metadata. Never trust user_metadata for roles.
create or replace function public.on_signup() returns trigger language plpgsql security definer set search_path='' as $$
declare
 provision jsonb := to_jsonb(new)->'raw_app_meta_data'->'lifecare_doctor';
 actor uuid;
 doctor uuid;
 label text := coalesce(nullif(left(trim(new.raw_user_meta_data->>'full_name'),120),''),'Patient');
begin
 if provision is null then
   insert into public.profiles(id,full_name) values(new.id,label);
   return new;
 end if;
 actor := (provision->>'actor')::uuid;
 perform 1 from public.profiles where id=actor and role='admin' for share;
 if not found then raise exception 'Administrator required'; end if;
 insert into public.profiles(id,full_name,role) values(new.id,label,'doctor');
 insert into public.doctors(profile_id,department_id,name,specialization,fee,active)
 values(new.id,(provision->>'department')::uuid,label,provision->>'specialization',
        (provision->>'fee')::numeric,(provision->>'active')::boolean) returning id into doctor;
 insert into public.doctor_schedules(doctor_id,weekday,start_time,end_time,slot_minutes)
 select doctor,d::int,(provision->>'start')::time,(provision->>'end')::time,(provision->>'minutes')::int
 from jsonb_array_elements_text(provision->'days') as days(d);
 insert into public.audit_logs(actor_id,action,entity,record_id) values(actor,'CREATE_ACCOUNT','doctors',doctor::text);
 return new;
end $$;
commit;
