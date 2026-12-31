begin;
create type public.app_role as enum ('admin','doctor','receptionist','patient');
create type public.visit_status as enum ('booked','confirmed','completed','cancelled');
create table public.profiles (
 id uuid primary key references auth.users(id) on delete restrict,
 full_name text not null check(length(trim(full_name)) between 1 and 120),
 role public.app_role not null default 'patient',
 created_at timestamptz not null default now()
);
create table public.departments (
 id uuid primary key default gen_random_uuid(), name text unique not null check(length(trim(name))>0),
 created_at timestamptz not null default now()
);
create table public.doctors (
 id uuid primary key default gen_random_uuid(), slot_key bigint generated always as identity unique, profile_id uuid unique references public.profiles(id),
 department_id uuid not null references public.departments(id), name text not null,
 specialization text not null, fee numeric(12,2) not null check(fee>=0), active boolean not null default true,
 created_at timestamptz not null default now(), unique(id,slot_key)
);
create table public.patients (
 id uuid primary key default gen_random_uuid(), patient_no bigint generated always as identity unique,
 profile_id uuid unique references public.profiles(id), full_name text not null check(length(trim(full_name)) between 1 and 120),
 dob date not null check(dob<=current_date), phone text not null check(phone ~ '^[+0-9 ()-]{7,20}$'),
 created_at timestamptz not null default now()
);
create table public.doctor_schedules (
 id uuid primary key default gen_random_uuid(), doctor_id uuid not null references public.doctors(id),
 weekday int not null check(weekday between 1 and 7), start_time time not null, end_time time not null,
 slot_minutes int not null check(slot_minutes between 5 and 120), check(start_time<end_time),
 unique(doctor_id,weekday), created_at timestamptz not null default now()
);
create table public.appointment_slots (
 id uuid primary key default gen_random_uuid(), doctor_id uuid not null references public.doctors(id),
 doctor_key bigint not null, starts_at timestamptz not null, ends_at timestamptz not null, check(ends_at>starts_at),
 foreign key(doctor_id,doctor_key) references public.doctors(id,slot_key),
 unique(doctor_id,starts_at), created_at timestamptz not null default now()
);
alter table public.appointment_slots add constraint no_overlapping_slots exclude using gist
 (int8range(doctor_key,doctor_key,'[]') with &&, tstzrange(starts_at,ends_at,'[)') with &&);
create table public.appointments (
 id uuid primary key default gen_random_uuid(), slot_id uuid not null references public.appointment_slots(id),
 patient_id uuid not null references public.patients(id), doctor_id uuid not null references public.doctors(id),
 status public.visit_status not null default 'booked', token int check(token>0), visit_date date not null,
 fee numeric(12,2) not null check(fee>=0), reason text not null default '',
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 unique(doctor_id,visit_date,token)
);
create unique index one_active_slot on public.appointments(slot_id) where status!='cancelled';
create index appointments_patient on public.appointments(patient_id);
create index appointments_doctor on public.appointments(doctor_id,visit_date);
create table public.consultations (
 id uuid primary key default gen_random_uuid(), appointment_id uuid unique not null references public.appointments(id),
 diagnosis text not null check(length(trim(diagnosis))>0), notes text not null default '',
 created_at timestamptz not null default now()
);
create table public.medicines (
 id uuid primary key default gen_random_uuid(), name text unique not null, unit text not null,
 price numeric(12,2) not null check(price>=0), reorder_level int not null default 10 check(reorder_level>=0),
 created_at timestamptz not null default now()
);
create table public.medicine_batches (
 id uuid primary key default gen_random_uuid(), medicine_id uuid not null references public.medicines(id),
 lot text not null, expires_on date not null, remaining int not null check(remaining>=0),
 unique(medicine_id,lot), created_at timestamptz not null default now()
);
create table public.prescriptions (
 id uuid primary key default gen_random_uuid(), consultation_id uuid unique not null references public.consultations(id),
 created_at timestamptz not null default now()
);
create table public.prescription_items (
 id uuid primary key default gen_random_uuid(), prescription_id uuid not null references public.prescriptions(id),
 medicine_id uuid not null references public.medicines(id), dose text not null, frequency text not null,
 duration text not null, quantity int not null check(quantity>0), unique(prescription_id,medicine_id),
 created_at timestamptz not null default now()
);
create table public.dispensations (
 id uuid primary key default gen_random_uuid(), prescription_item_id uuid unique not null references public.prescription_items(id),
 quantity int not null check(quantity>0), unit_price numeric(12,2) not null check(unit_price>=0),
 created_at timestamptz not null default now()
);
create table public.stock_movements (
 id uuid primary key default gen_random_uuid(), batch_id uuid not null references public.medicine_batches(id),
 dispensation_id uuid references public.dispensations(id), delta int not null check(delta<>0),
 created_at timestamptz not null default now()
);
create table public.invoices (
 id uuid primary key default gen_random_uuid(), invoice_no bigint generated always as identity unique,
 appointment_id uuid unique not null references public.appointments(id),
 total numeric(12,2) not null check(total>=0), created_at timestamptz not null default now()
);
create table public.invoice_items (
 id uuid primary key default gen_random_uuid(), invoice_id uuid not null references public.invoices(id),
 description text not null, quantity int not null check(quantity>0), unit_price numeric(12,2) not null check(unit_price>=0),
 amount numeric(12,2) generated always as (quantity*unit_price) stored,
 created_at timestamptz not null default now()
);
create table public.payments (
 id uuid primary key default gen_random_uuid(), invoice_id uuid not null references public.invoices(id),
 amount numeric(12,2) not null check(amount>0), method text not null check(method in ('cash','card','upi','bank')),
 reference text not null default '', request_id uuid unique not null, created_at timestamptz not null default now()
);
create table public.audit_logs (
 id bigint generated always as identity primary key, actor_id uuid references public.profiles(id),
 action text not null, entity text not null, record_id text not null, created_at timestamptz not null default now()
);
-- Auth signup cannot choose privileged roles via metadata.
create function public.on_signup() returns trigger language plpgsql security definer set search_path='' as $$
begin
 insert into public.profiles(id,full_name) values(new.id, coalesce(nullif(left(trim(new.raw_user_meta_data->>'full_name'),120),''),'Patient'));
 return new;
end $$;
create trigger lifecare_signup after insert on auth.users for each row execute function public.on_signup();
create function public.audit_change() returns trigger language plpgsql security definer set search_path='' as $$
begin
 insert into public.audit_logs(actor_id,action,entity,record_id)
 values(auth.uid(),tg_op,tg_table_name,coalesce(new.id,old.id)::text);
 return coalesce(new,old);
end $$;
do $$ declare t text; begin
 foreach t in array array['profiles','departments','doctors','patients','doctor_schedules','appointment_slots','appointments','consultations','medicines','medicine_batches','prescriptions','prescription_items','dispensations','stock_movements','invoices','invoice_items','payments'] loop
 execute format('create trigger audit_%I after insert or update or delete on public.%I for each row execute function public.audit_change()',t,t);
 end loop;
end $$;
commit;
