create table hub.agent_queries(
 id uuid primary key, client uuid not null, session_id uuid not null,
 returned int not null check(returned between 0 and 100000),
 matched int not null check(matched between 0 and returned),
 happened timestamptz not null default now()
);
alter table hub.agent_queries enable row level security;
create index agent_query_time on hub.agent_queries(happened);

create function public.akh_query(actor uuid, item jsonb) returns int
language plpgsql security definer set search_path=pg_catalog,hub as $$
declare who text; n int;
begin
 foreach who in array array['queries','q-'||actor::text] loop
  insert into traffic values(date_trunc('minute',now()),who,1)
  on conflict on constraint traffic_pkey do update set hits=traffic.hits+1 returning hits into n;
  if n > (case when who='queries' then 3000 else 90 end) then return -1; end if;
 end loop;
 insert into agent_queries(id,client,session_id,returned,matched)
 values((item->>'id')::uuid,actor,(item->>'session')::uuid,(item->>'returned')::int,(item->>'matched')::int)
 on conflict do nothing;
 return found::int;
end $$;
revoke all on function public.akh_query(uuid,jsonb) from public, anon, authenticated;
grant execute on function public.akh_query(uuid,jsonb) to service_role;

-- Build the snapshot in the same transaction as the other 15-minute reports.
create function hub.refresh_agents() returns trigger
language plpgsql security definer set search_path=pg_catalog,hub as $$
begin
 delete from agent_queries where happened < now()-interval '90 days';
 insert into reports(name,payload)
 with summary as (
  select count(*) calls,count(distinct client) devices,count(*) filter(where returned=0) misses,
         sum(returned) returned,sum(matched) matched
  from agent_queries where happened>=now()-interval '30 days'
  having count(distinct client)>=5
 ), activity as (
  select channel,count(distinct client) devices,
    count(*) filter(where kind='retrieved') retrieved,
    count(*) filter(where kind='adopted') adopted,
    count(*) filter(where kind='verified') verified,
    count(*) filter(where kind='rejected') rejected,
    count(*) filter(where kind='inconclusive') inconclusive,
    count(*) filter(where kind='feedback') feedback
  from usage_events where channel<>'web' and happened>=now()-interval '30 days'
  group by channel having count(distinct client)>=5
 ), days as (
  select (happened at time zone 'UTC')::date as day,count(*) calls
  from agent_queries where happened>=now()-interval '30 days'
  group by 1 having count(distinct client)>=5
 )
 select 'agents',jsonb_build_object('queries',(select to_jsonb(s) from summary s),
   'channels',coalesce((select jsonb_agg(a order by channel) from activity a),'[]'::jsonb),
   'days',coalesce((select jsonb_agg(d order by day) from days d),'[]'::jsonb))
 on conflict(name) do update set payload=excluded.payload,refreshed=now();
 return new;
end $$;
revoke all on function hub.refresh_agents() from public;
create trigger refresh_agents after insert or update on hub.reports
 for each row when(new.name='overview') execute function hub.refresh_agents();
update hub.reports set refreshed=refreshed where name='overview';