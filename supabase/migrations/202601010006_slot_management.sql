begin;
alter table public.appointment_slots add column is_open boolean not null default true;
create function public.set_slot_open(p_slot uuid,p_open boolean) returns void language plpgsql security definer set search_path='' as $$
begin
 if public.my_role() is distinct from 'admin' then raise exception 'Access denied'; end if;
 perform 1 from public.appointment_slots where id=p_slot for update;
 if not found then raise exception 'Unknown slot'; end if;
 if exists(select 1 from public.appointments where slot_id=p_slot and status!='cancelled') then raise exception 'Slot already booked'; end if;
 update public.appointment_slots set is_open=p_open where id=p_slot;
end $$;
-- Guard all appointment insert/reschedule paths, including RPCs.
create function public.guard_slot() returns trigger language plpgsql security definer set search_path='' as $$
declare actual public.appointment_slots;
begin
 if tg_op='INSERT' or new.slot_id is distinct from old.slot_id then
 select * into strict actual from public.appointment_slots where id=new.slot_id for update;
 if not actual.is_open or actual.doctor_id<>new.doctor_id then raise exception 'Slot unavailable'; end if;
 end if;
 return new;
end $$;
create trigger appointment_slot_guard before insert or update on public.appointments for each row execute function public.guard_slot();
create or replace function public.free_slots(p_doctor uuid,p_day date) returns setof public.appointment_slots language sql stable security definer set search_path='' as $$
 select s.* from public.appointment_slots s join public.doctors d on d.id=s.doctor_id
 where public.my_role() is not null and d.active and s.is_open and s.doctor_id=p_doctor
 and (s.starts_at at time zone 'Asia/Kolkata')::date=p_day and s.starts_at>now()
 and not exists(select 1 from public.appointments a where a.slot_id=s.id and a.status!='cancelled')
 order by s.starts_at
$$;
revoke execute on function public.set_slot_open(uuid,boolean),public.guard_slot() from public,anon;
grant execute on function public.set_slot_open(uuid,boolean) to authenticated;
commit;
