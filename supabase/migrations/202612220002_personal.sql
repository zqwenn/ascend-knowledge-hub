-- One private namespace per randomly generated access key. No identity from request fields.
create table hub.spaces(
 id uuid primary key default gen_random_uuid(),
 fingerprint text unique not null check(fingerprint ~ '^[0-9a-f]{64}$'),
 created timestamptz not null default now()
);
create table hub.personal_versions(
 owner uuid not null references hub.spaces,
 asset uuid not null,
 revision integer not null check(revision>0),
 kind text not null check(kind in ('case','trace')),
 repo text not null references hub.repositories,
 title text not null check(length(trim(title)) between 1 and 120),
 object_id uuid not null unique,
 digest text not null check(digest ~ '^[0-9a-f]{64}$'),
 bytes integer not null check(bytes between 1 and 5242880),
 linked uuid, linked_revision int,
 state text default 'private' not null check(state in ('private','pending','returned','accepted')),
 response text check(length(response)<=500),
 saved timestamptz default now() not null,
 submitted timestamptz,
 primary key(asset,revision),
 unique(owner,asset,revision),
 foreign key(owner,linked,linked_revision) references hub.personal_versions(owner,asset,revision),
 check((linked is null)=(linked_revision is null))
);
create index personal_queue on hub.personal_versions(submitted) where state='pending';
alter table hub.spaces enable row level security;
alter table hub.personal_versions enable row level security;
revoke all on hub.spaces,hub.personal_versions from public,anon,authenticated,akh_catalog;

create function public.akh_space(fingerprint_in text, action_in text, entry jsonb)
returns jsonb language plpgsql security definer set search_path=pg_catalog,hub as $$
declare who uuid; item uuid:=(entry->>'asset')::uuid; rev int:=(entry->>'revision')::int;
 n int; cur personal_versions%rowtype; cost int; hits_now int; link uuid; linkrev int;
begin
 if action_in='create' then
   insert into traffic values(date_trunc('minute',now()),'space-signup',1)
    on conflict on constraint traffic_pkey do update set hits=traffic.hits+1 returning hits into hits_now;
   if hits_now>30 then return '{"error":429}'; end if;
   insert into spaces(fingerprint) values(fingerprint_in) returning id into who;
   return jsonb_build_object('space',who);
 end if;
 select id into who from spaces where fingerprint=fingerprint_in for update;
 if who is null then return '{"error":401}'; end if;
 if action_in='list' then
   return jsonb_build_object('space',who,'versions',coalesce((select jsonb_agg(to_jsonb(v)-'owner'-'object_id' order by saved desc)
     from personal_versions v where owner=who),'[]'::jsonb));
 end if;
 if action_in='rotate' then
   update spaces set fingerprint=entry->>'replacement' where id=who;
   return jsonb_build_object('space',who);
 end if;
 if action_in in ('read','submit','withdraw') then
   select * into cur from personal_versions where asset=item and revision=rev and owner=who for update;
   if not found then return '{"error":404}'; end if;
   if action_in='read' then
     return jsonb_build_object('object',cur.object_id,'kind',cur.kind,'digest',cur.digest);
   end if;
   if (action_in='submit' and cur.state not in ('private','returned')) or
      (action_in='withdraw' and cur.state<>'pending') then return '{"error":409}'; end if;
   update personal_versions set state=case when action_in='submit' then 'pending' else 'private' end,
     submitted=case when action_in='submit' then now() end,response=null
     where owner=who and asset=item and revision=rev;
   return '{"ok":true}';
 end if;
 if action_in not in ('check','save') or action_in is null then return '{"error":400}'; end if;
 if item is not null then
   select * into cur from personal_versions where asset=item and owner=who order by revision desc limit 1;
   if not found then return '{"error":404}'; end if;
   if cur.revision is distinct from rev or cur.kind is distinct from (entry->>'kind') then return '{"error":409}'; end if;
 else
   if rev is distinct from 0 then return '{"error":400}'; end if;
   item:=gen_random_uuid();
 end if;
 link:=(entry->>'linked')::uuid; linkrev:=(entry->>'linked_revision')::int;
 if (link is null)<>(linkrev is null) or (link is not null and
    (entry->>'kind'<>'case' or not exists(select from personal_versions where owner=who and asset=link
     and revision=linkrev and kind='trace' and repo=entry->>'repo'))) then return '{"error":400}'; end if;
 cost:=(entry->>'bytes')::int;
 select count(*) into n from personal_versions where owner=who;
 if n>=200 or (select coalesce(sum(bytes),0) from personal_versions where owner=who)+cost>52428800
    then return '{"error":413}'; end if;
 if action_in='check' then
   insert into traffic values(date_trunc('minute',now()),'space-upload',1)
    on conflict on constraint traffic_pkey do update set hits=traffic.hits+1 returning hits into hits_now;
   if hits_now>60 then return '{"error":429}'; end if;
   return '{"ok":true}';
 end if;
 perform pg_advisory_xact_lock(8814762);
 if (select coalesce(sum(bytes),0) from personal_versions)+cost>536870912 then return '{"error":507}'; end if;
 insert into personal_versions(owner,asset,revision,kind,repo,title,object_id,digest,bytes,linked,linked_revision)
 values(who,item,rev+1,entry->>'kind',entry->>'repo',entry->>'title',(entry->>'object')::uuid,
        entry->>'digest',cost,link,linkrev);
 return jsonb_build_object('asset',item,'revision',rev+1);
end $$;
revoke all on function public.akh_space(text,text,jsonb) from public,anon,authenticated,akh_catalog;
grant execute on function public.akh_space(text,text,jsonb) to service_role;
