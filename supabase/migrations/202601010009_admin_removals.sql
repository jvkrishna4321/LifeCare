begin;
-- Audit entries must retain their original actor UUID after account removal.
-- Give historical actors a stable reference independent of the live login.
create table public.audit_actors (id uuid primary key);
alter table public.audit_actors enable row level security;
revoke all on public.audit_actors from public,anon,authenticated;
create function public.remember_actor() returns trigger language plpgsql security definer set search_path='' as $$
begin
 insert into public.audit_actors(id) values(new.id) on conflict do nothing;
 return new;
end $$;
revoke all on function public.remember_actor() from public,anon,authenticated;
create trigger remember_profile before insert on public.profiles for each row execute function public.remember_actor();
insert into public.audit_actors select id from public.profiles;
alter table public.audit_logs drop constraint audit_logs_actor_id_fkey,
 add constraint audit_logs_actor_id_fkey foreign key(actor_id) references public.audit_actors(id);

create function public.delete_department(p_department uuid, p_name text)
returns text language plpgsql security definer set search_path='' as $$
begin
 if public.my_role() is distinct from 'admin' then raise exception 'Access denied'; end if;
 perform 1 from public.departments where id=p_department and name=p_name for update;
 if not found then return 'changed'; end if;
 if exists(select from public.doctors where department_id=p_department) then return 'assigned'; end if;
 delete from public.departments where id=p_department;
 return 'deleted';
end $$;

create function public.delete_doctor_account(p_doctor uuid, p_profile uuid, p_name text)
returns text language plpgsql security definer set search_path='' as $$
declare keep_history boolean;
begin
 if public.my_role() is distinct from 'admin' then raise exception 'Access denied'; end if;
 perform 1 from public.doctors where id=p_doctor and name=p_name
   and profile_id is not distinct from p_profile for update;
 if not found then return 'changed'; end if;
 if p_profile is not null then
   perform 1 from public.profiles where id=p_profile and role='doctor' for update;
   if not found or exists(select from public.patients where profile_id=p_profile) then return 'protected'; end if;
 end if;
 perform 1 from public.appointment_slots where doctor_id=p_doctor for update;
 if exists(select from public.appointments where doctor_id=p_doctor and status in ('booked','confirmed')) then
   return 'pending';
 end if;
 keep_history := exists(select from public.appointments where doctor_id=p_doctor);
 if keep_history and p_profile is null then return 'history'; end if;
 delete from public.doctor_schedules where doctor_id=p_doctor;
 delete from public.appointment_slots s where doctor_id=p_doctor
   and not exists(select from public.appointments a where a.slot_id=s.id);
 if keep_history then
   update public.appointment_slots set is_open=false where doctor_id=p_doctor;
   update public.doctors set active=false,profile_id=null where id=p_doctor;
 else
   delete from public.doctors where id=p_doctor;
 end if;
 if p_profile is not null then
   delete from public.profiles where id=p_profile;
   delete from auth.users where id=p_profile;
   if not found then raise exception 'Login removal failed'; end if;
 end if;
 return case when keep_history then 'archived' else 'deleted' end;
end $$;
revoke all on function public.delete_department(uuid,text),public.delete_doctor_account(uuid,uuid,text) from public,anon;
grant execute on function public.delete_department(uuid,text),public.delete_doctor_account(uuid,uuid,text) to authenticated;
commit;
