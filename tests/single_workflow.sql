insert into auth.users select ('10000000-0000-0000-0000-00000000000'||i)::uuid,'{"full_name":"Fictional Test","role":"admin"}'::jsonb from generate_series(1,5) i;
do $$ begin if exists(select 1 from profiles where role<>'patient') then raise exception 'Role injection'; end if; end $$;
update profiles set role='admin' where id='10000000-0000-0000-0000-000000000001';
update profiles set role='doctor' where id='10000000-0000-0000-0000-000000000002';
update profiles set role='receptionist' where id='10000000-0000-0000-0000-000000000003';
update doctors set profile_id='10000000-0000-0000-0000-000000000002';
@@
set role authenticated;
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000004',false);
@@
select set_config('test.pid',register_patient('Fictional A','1990-01-01','0000000001')::text,false);
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000005',false);
@@
select set_config('test.other',register_patient('Fictional B','1990-01-01','0000000002')::text,false);
@@
do $$ begin
 if not owns_patient(current_setting('test.other')::uuid) or owns_patient(current_setting('test.pid')::uuid) then raise exception 'Ownership helper failed'; end if;
end $$;
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000001',false);
@@
do $$ declare doc uuid; med uuid; day date:=(now() at time zone 'Asia/Kolkata')::date+1; begin
 if extract(isodow from day)=7 then day:=day+1; end if;
 select id into doc from doctors limit 1; select id into med from medicines limit 1;
 perform set_config('test.doc',doc::text,false); perform set_config('test.med',med::text,false); perform set_config('test.day',day::text,false);
 if generate_slots(doc,day)<=0 then raise exception 'No slots created'; end if;
end $$;
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000004',false);
@@
do $$ declare pid uuid:=current_setting('test.pid')::uuid; other_id uuid:=current_setting('test.other')::uuid; slot uuid; visit uuid; begin
 select id into slot from free_slots(current_setting('test.doc')::uuid,current_setting('test.day')::date) limit 1;
 begin perform book_visit(other_id,slot,'Unauthorized'); raise exception 'UNEXPECTED'; exception when raise_exception then if sqlerrm='UNEXPECTED' then raise; end if; end;
 visit:=book_visit(pid,slot,'Test'); perform set_config('test.visit',visit::text,false);
 begin perform book_visit(pid,slot,'Duplicate'); raise exception 'UNEXPECTED'; exception when unique_violation then null; end;
 begin perform change_visit(visit,'confirm'); raise exception 'UNEXPECTED'; exception when raise_exception then if sqlerrm='UNEXPECTED' then raise; end if; end;
end $$;
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000003',false);
@@
do $$ declare visit uuid:=current_setting('test.visit')::uuid; begin
 perform change_visit(visit,'confirm');
 if (select token from appointments where id=visit)<>1 then raise exception 'Token not issued'; end if;
end $$;
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000002',false);
@@
do $$ declare item uuid; begin
 perform finish_consultation(current_setting('test.visit')::uuid,'Fictional diagnosis','private',jsonb_build_array(jsonb_build_object('medicine_id',current_setting('test.med'),'dose','Demo','frequency','Demo','duration','Demo','quantity',101)));
 select id into item from prescription_items limit 1; perform set_config('test.item',item::text,false);
end $$;
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000003',false);
@@
do $$ declare item uuid:=current_setting('test.item')::uuid; begin
 if can_clinical(current_setting('test.visit')::uuid) then raise exception 'Clinical access helper failed'; end if;
 begin perform dispense(item); raise exception 'UNEXPECTED'; exception when raise_exception then if sqlerrm='UNEXPECTED' then raise; end if; end;
 if (select sum(remaining) from medicine_batches where medicine_id=current_setting('test.med')::uuid)<>100 then raise exception 'Stock rollback failed'; end if;
end $$;
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000001',false);
@@
select receive_stock(current_setting('test.med')::uuid,'TEST',current_setting('test.day')::date+30,10);
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000003',false);
@@
do $$ declare item uuid:=current_setting('test.item')::uuid; invoice uuid; total numeric; payment uuid; req uuid:=gen_random_uuid(); begin
 if not exists(select 1 from pharmacy_queue() where item_id=item) then raise exception 'Pharmacy queue missing'; end if;
 perform dispense(item);
 begin perform dispense(item); raise exception 'UNEXPECTED'; exception when unique_violation then null; end;
 invoice:=issue_invoice(current_setting('test.visit')::uuid); perform set_config('test.invoice',invoice::text,false);
 select n.total into total from invoices n where n.id=invoice;
 if (select sum(amount) from invoice_items where invoice_id=invoice)<>total then raise exception 'Invoice not reconciled'; end if;
 payment:=record_payment(invoice,total,'cash','',req);
 if record_payment(invoice,total,'cash','',req)<>payment then raise exception 'Payment retry failed'; end if;
 begin perform record_payment(invoice,1,'cash','',gen_random_uuid()); raise exception 'UNEXPECTED'; exception when raise_exception then if sqlerrm='UNEXPECTED' then raise; end if; end;
end $$;
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000005',false);
@@
do $$ begin if can_invoice(current_setting('test.invoice')::uuid) or can_clinical(current_setting('test.visit')::uuid) then raise exception 'Patient privacy helper failed'; end if; end $$;
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000004',false);
@@
do $$ begin if not exists(select 1 from invoices where id=current_setting('test.invoice')::uuid) then raise exception 'Own invoice inaccessible'; end if; end $$;
@@
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000001',false);
@@
do $$ begin if (select count(*) from audit_logs)=0 then raise exception 'Audit missing'; end if; end $$;
@@
reset role;
@@
set role anon;
@@
select 1;
@@
reset role;
@@
do $$ begin if (select count(*) from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='public' and c.relrowsecurity)<>18 then raise exception 'RLS not enabled on all tables'; end if; if has_table_privilege('anon','public.patients','select') or has_table_privilege('authenticated','public.profiles','update') then raise exception 'Unexpected grant'; end if; end $$;
@@
select 'LIFECARE_SQL_WORKFLOW_OK';
