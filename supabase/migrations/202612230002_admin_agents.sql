-- Separate, read-only aggregates. Never copy these into the public report cache.
create function public.akh_admin_agents(scope_session uuid default null)
returns jsonb language sql stable security definer set search_path=pg_catalog,hub as $$
with queries as (
  select count(*) calls, count(distinct client) devices,
         count(*) filter(where returned=0) misses,
         coalesce(sum(returned),0) returned, coalesce(sum(matched),0) matched
  from agent_queries where happened >= now()-interval '30 days'
    and (scope_session is null or session_id=scope_session)
), events as (
  select client,channel,card,kind,happened
  from usage_events where channel <> 'web' and happened >= now()-interval '30 days'
    and (scope_session is null or session=scope_session)
), totals as (
  select channel,card,grouping(card) as summary,max(happened) latest,
    count(distinct client) devices,
    count(*) filter(where kind='retrieved') retrieved,
    count(*) filter(where kind='adopted') adopted,
    count(*) filter(where kind='verified') verified,
    count(*) filter(where kind='rejected') rejected,
    count(*) filter(where kind='inconclusive') inconclusive,
    count(*) filter(where kind='feedback') feedback
  from events group by grouping sets ((channel),(channel,card))
), details as (
  select c.title,t.* from totals t join cards c on t.card=c.id
  where summary=0 order by latest desc,card,channel limit 100
)
select jsonb_build_object('at',now(),'queries',(select to_jsonb(q) from queries q),
 'channels',coalesce((select jsonb_agg(to_jsonb(t)-'card'-'summary' order by channel)
   from totals t where summary=1),'[]'::jsonb),
 'cards',coalesce((select jsonb_agg(to_jsonb(d)-'card'-'summary' order by latest desc,card,channel)
   from details d),'[]'::jsonb))
$$;
revoke all on function public.akh_admin_agents(uuid) from public, anon, authenticated, akh_catalog;
grant execute on function public.akh_admin_agents(uuid) to service_role;
