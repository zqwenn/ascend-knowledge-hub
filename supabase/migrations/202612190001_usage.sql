create schema hub;
revoke all on schema hub from public;
set search_path = hub, pg_catalog;
create table repositories(repo text primary key check(repo in ('ms','cann','ie')), sha text not null, checked timestamptz not null);
create table cards(
 id text primary key check(id ~ '^[a-f0-9]{64}$'), repo text references repositories not null,
 title text not null, kind text not null, current_version text not null,
 active boolean default true, added timestamptz default now(), last_used timestamptz
);
create table card_versions(
 card text references cards, version text check(version ~ '^[a-f0-9]{64}$'),
 sha text not null, added timestamptz default now(), primary key(card,version)
);
create table clients(id uuid primary key, last_seen timestamptz default now());
create table usage_events(
 id uuid primary key, client uuid references clients not null, session uuid not null,
 card text not null, version text not null, channel text not null check(channel in ('web','ms','cann','ie')),
 kind text not null check(kind in ('retrieved','opened','source_clicked','adopted','verified','rejected','inconclusive','feedback')),
 happened timestamptz default now() not null,
 foreign key(card,version) references card_versions
);
create unique index one_step on usage_events(client,session,card,version,
 (case when kind in ('verified','rejected','inconclusive') then 'result' else kind end));
create index by_time on usage_events(happened);
create table feedback(event uuid primary key references usage_events on delete cascade,
 reason text not null check(reason in ('helpful','incorrect','outdated','unclear','incompatible')));
create table traffic(bucket timestamptz, actor text, hits int, primary key(bucket,actor));
create table covered_days(repo text, day date, primary key(repo,day));
create table daily_metrics(day date,card text,version text,kind text,hits bigint,devices bigint,primary key(day,card,version,kind));
create table rsi_evaluations(card text, version text, advice text, primary key(card,version,advice));
create table reports(name text primary key, payload jsonb not null, refreshed timestamptz default now());
do $$ declare t text; begin
 for t in select tablename from pg_tables where schemaname='hub' loop
  execute format('alter table hub.%I enable row level security', t);
 end loop;
end $$;

create function public.akh_write(actor uuid, events jsonb) returns int
language plpgsql security definer set search_path=pg_catalog,hub as $$
declare n int := 0; item jsonb; e usage_events; accepted uuid; amount int; who text;
begin
 amount := jsonb_array_length(events);
 if amount not between 1 and 50 or actor is null then raise exception 'invalid batch'; end if;
 foreach who in array array['global',actor::text] loop
  insert into traffic values(date_trunc('minute',now()),who,amount)
  on conflict on constraint traffic_pkey do update set hits=traffic.hits+excluded.hits
  returning hits into n;
  if n > (case when who='global' then 6000 else 180 end) then return -1; end if;
 end loop;
 n:=0;
 insert into clients values(actor,now()) on conflict(id) do update set last_seen=now();
 for item in select value from jsonb_array_elements(events) loop
  e:=jsonb_populate_record(null::usage_events,item);
  if not exists(select 1 from cards where id=e.card and (e.channel='web' or repo=e.channel)) then
   raise exception 'unknown card';
  end if;
  if e.kind in ('verified','rejected','inconclusive') and not exists(
   select 1 from usage_events u where (u.client,u.session,u.card,u.version,u.kind)=(actor,e.session,e.card,e.version,'adopted')
  ) then raise exception 'missing adoption'; end if;
  insert into usage_events(id,client,session,card,version,channel,kind)
  values(e.id,actor,e.session,e.card,e.version,e.channel,e.kind)
  on conflict do nothing returning id into accepted;
  if accepted is not null then
   if e.kind='feedback' then insert into feedback values(accepted,item->>'reason'); end if;
   update cards set last_used=now() where id=e.card;
   n:=n+1;
  end if;
 end loop;
 return n;
end $$;

create function public.akh_read(report text) returns jsonb
language sql stable security definer set search_path=pg_catalog,hub as $$
 select coalesce((select jsonb_build_object('at',refreshed,'data',payload) from reports where name=report),
 jsonb_build_object('at',null,'data','[]'::jsonb))
$$;
revoke all on function public.akh_write(uuid,jsonb), public.akh_read(text) from public,anon,authenticated;
grant execute on function public.akh_write(uuid,jsonb), public.akh_read(text) to service_role;

-- One row per attempt. Only explicit outcomes count toward success.
create view attempts as
 select client,session,card,version,
 bool_or(kind='retrieved') recalled, bool_or(kind='opened') opened,
 bool_or(kind='adopted') adopted, bool_or(kind='verified') passed,
 bool_or(kind='rejected') failed, bool_or(kind='inconclusive') uncertain,
 bool_or(kind='source_clicked') clicked, bool_or(kind='feedback') rated
 from usage_events group by client,session,card,version;

create view scores as
 with counts as (
  select card,version,count(distinct client) devices,count(*) uses,
   count(*) filter(where recalled) retrieved,count(*) filter(where opened) opened,
   count(*) filter(where clicked) clicked,count(*) filter(where adopted) adopted,
   count(*) filter(where recalled and adopted) picked,
   count(*) filter(where passed) verified,count(*) filter(where failed) rejected,
   count(*) filter(where uncertain) inconclusive,count(*) filter(where rated) feedback
  from attempts group by card,version having count(distinct client)>=5
 )
 select counts.*,verified+rejected tested,verified::numeric/nullif(verified+rejected,0) success,
 picked::numeric/nullif(retrieved,0) adoption from counts;

create function hub.refresh() returns void language plpgsql
set search_path=pg_catalog,hub set timezone='GMT' as $$
declare today date:=current_date;
begin
 if not pg_try_advisory_xact_lock(731940) then return; end if;
 insert into daily_metrics
 select happened::date,card,version,kind,count(*),count(distinct client)
 from usage_events where happened::date>=today-89 group by 1,2,3,4
 on conflict(day,card,version,kind) do update set hits=excluded.hits,devices=excluded.devices;
 insert into covered_days
 select repo,happened::date from usage_events u join cards c on c.id=u.card
 where u.channel=c.repo group by 1,2 having count(distinct client)>=5 on conflict do nothing;
 delete from usage_events where happened < now()-interval '90 days';
 delete from clients where last_seen < now()-interval '90 days' and not exists(select from usage_events where client=clients.id);
 delete from traffic where bucket<now()-interval '1 day';
 delete from reports;
 delete from rsi_evaluations;
 insert into reports(name,payload)
 select 'overview',jsonb_build_object(
 'active',(select jsonb_object_agg(days,num) from (
    select days,count(distinct client) num from (values(1),(7),(30)) w(days)
    join usage_events on happened>=today+1-days group by days having count(distinct client)>=5) a),
 'trend',(select jsonb_agg(t order by day) from (
    select happened::date as day,repo,count(*) hits from usage_events u join cards c on c.id=u.card
    where happened>=today-29 group by 1,2 having count(distinct client)>=5) t),
 'funnel',(select jsonb_object_agg(step,hits) from (
    select step,count(*) hits from attempts cross join lateral (values
    ('retrieved',recalled),('opened',opened),('adopted',adopted),('tested',passed or failed),
    ('read_after',recalled and opened),('pick_after',recalled and opened and adopted),
    ('test_after',recalled and opened and adopted and (passed or failed))) f(step,ok)
    where ok group by step having count(distinct client)>=5) t),
 'coverage',(select jsonb_object_agg(repo,days) from (
    select repo,count(*) as days from covered_days where day>=today-90 and day<today group by repo) t)
 );
 insert into reports(name,payload)
 select 'card/'||s.card,jsonb_agg(to_jsonb(s)||jsonb_build_object('since',v.added,'sha',v.sha,
 'history',(select jsonb_agg(jsonb_build_array(day,kind,hits) order by day) from daily_metrics d
 where d.card=s.card and d.version=s.version and devices>=5)) order by v.added desc)
 from scores s join card_versions v using(card,version) group by s.card;
 insert into reports(name,payload)
 select 'cards',coalesce(jsonb_agg(to_jsonb(s)||jsonb_build_object('title',title,'repo',repo) order by uses desc),'[]')
 from scores s join cards on id=card and current_version=version where active;
 insert into rsi_evaluations
 select card,version,advice from scores s join cards c on c.id=s.card and c.current_version=s.version
 cross join lateral (values ('revise',tested>=20 and success<0.60),('match',retrieved>=100 and adoption<0.10),
 ('regress',tested>=30 and success >= 0.10+(select prev.success from card_versions v left join scores prev using(card,version)
 where v.card=s.card and v.added<(select added from card_versions where card=s.card and version=s.version)
 order by v.added desc limit 1))) f(advice,flag) where active and flag;
 insert into rsi_evaluations
 select id,current_version,'idle' from cards where active and added<now()-interval '90 days'
 and (last_used is null or last_used<now()-interval '90 days')
 and (select (payload->'coverage'->>repo)::int from reports where name='overview')=90;
 insert into reports(name,payload)
 select 'rsi',coalesce(jsonb_agg(jsonb_build_object('card',card,'title',title,'repo',repo,'version',version,'advice',advice)),'[]')
 from rsi_evaluations join cards on id=card;
 insert into reports(name,payload)
 select 'unused',coalesce(jsonb_agg(jsonb_build_object('card',id,'repo',repo,'title',title)),'[]')
 from cards where active and last_used is null and (select (payload->'coverage'->>repo)::int from reports where name='overview')>=1;
end $$;
reset search_path;
