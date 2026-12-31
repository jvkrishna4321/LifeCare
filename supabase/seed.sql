insert into public.departments(name) values ('General Medicine'),('Cardiology'),('Orthopedics'),('Pediatrics') on conflict do nothing;
insert into public.medicines(name,unit,price,reorder_level) values ('Demo tablet A','tablet',5.50,20),('Demo capsule B','capsule',12.00,10) on conflict do nothing;
insert into public.doctors(department_id,name,specialization,fee)
select id,'Dr. Demo Rao','General Medicine',450 from public.departments where name='General Medicine'
and not exists(select 1 from public.doctors where name='Dr. Demo Rao');
insert into public.doctor_schedules(doctor_id,weekday,start_time,end_time,slot_minutes)
select d.id,w,'09:00','13:00',30 from public.doctors d cross join generate_series(1,6) w where d.name='Dr. Demo Rao' on conflict do nothing;
insert into public.patients(full_name,dob,phone) select 'Fictional Walk-in','1990-01-01','0000000000'
where not exists(select 1 from public.patients where full_name='Fictional Walk-in');
insert into public.medicine_batches(medicine_id,lot,expires_on,remaining)
select id,'DEMO-001',current_date+365,100 from public.medicines on conflict do nothing;
