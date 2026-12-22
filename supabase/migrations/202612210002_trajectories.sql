-- Trusted imports only. No sample arrays, commands, local paths or user identifiers.
create table hub.trajectories(
 uid text primary key check(uid ~ '^[a-f0-9]{64}$'),
 receipt text not null check(receipt ~ '^[a-f0-9]{64}$'),
 code text not null check(code ~ '^[a-f0-9]{64}$'),
 seed int not null check(seed>=0),
 measurements jsonb not null check(jsonb_typeof(measurements)='array'),
 errors jsonb not null
);
create table hub.distillations(
 id text primary key check(id ~ '^[a-f0-9]{64}$'),
 repo text not null, num int not null, card text not null, version text not null,
 protocol jsonb not null,
 decision text not null check(decision in ('candidate','counterexample','scope','revise','supported','more_tests')),
 recorded timestamptz not null default now(),
 foreign key(repo,num) references hub.pull_requests,
 foreign key(repo,card,version) references hub.contributions
);
create index trace_history on hub.distillations(card,recorded desc);
create table hub.trajectory_cases(
 report text references hub.distillations,
 uid text references hub.trajectories,
 kind text not null check(kind in ('source','repeat','holdout')),
 primary key(report,uid)
);
alter table hub.trajectories enable row level security;
alter table hub.distillations enable row level security;
alter table hub.trajectory_cases enable row level security;
revoke all on hub.trajectories,hub.trajectory_cases,hub.distillations from public,anon,authenticated,akh_catalog;

create function public.akh_trajectories(target text) returns jsonb language sql stable security definer
set search_path=pg_catalog,hub as $$
 select jsonb_build_object('data',coalesce(jsonb_agg(payload order by recorded desc),'[]')) from (
  select recorded, to_jsonb(d) || jsonb_build_object(
   'rows',(select jsonb_agg(jsonb_build_object('uid',uid,'kind',l.kind,'seed',t.seed,'code',t.code,
        'errors',t.errors,'comparisons',t.measurements) order by
        case l.kind when 'source' then 1 when 'repeat' then 2 else 3 end, t.seed)
     from trajectory_cases l join trajectories t using(uid) where l.report=d.id),
   'usage_advice',case when exists(select from pull_requests p where p.repo=d.repo and p.num=d.num and p.state='merged')
     then (select jsonb_agg(advice) from rsi_evaluations e where e.card=d.card and e.version=d.version) end
  ) payload
  from distillations d where d.card=target and exists(
    select from evolution_history h where (h.repo,h.num,h.card,h.version)=(d.repo,d.num,d.card,d.version))
  order by recorded desc limit 12
 ) reports
$$;
revoke all on function public.akh_trajectories(text) from public,anon,authenticated;
grant execute on function public.akh_trajectories(text) to service_role;
