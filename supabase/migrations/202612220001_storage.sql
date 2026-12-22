-- Only a maintainer can publish an archive or attest a returned measurement.
create table hub.trace_packages(
 report text not null references hub.distillations,
 sha text primary key check(sha ~ '^[a-f0-9]{64}$'),
 bytes int not null check(bytes between 1 and 5242880),
 profile text not null check(profile in ('verify-only','rmsnorm-cpu-v1')),
 manifest text unique not null check(manifest ~ '^[a-f0-9]{64}$'),
 published timestamptz not null default now()
);
create index package_report on hub.trace_packages(report,published desc);
create table hub.reproductions(
 run text primary key check(run ~ '^[a-f0-9]{64}$'),
 package text not null references hub.trace_packages,
 results jsonb not null,
 passed int not null,
 alternative int not null,
 decision text not null check(decision in ('reproduced','review')),
 received timestamptz not null default now(),
 reviewed timestamptz
);
create index package_returns on hub.reproductions(package,reviewed);
alter table hub.trace_packages enable row level security;
alter table hub.reproductions enable row level security;
revoke all on hub.trace_packages,hub.reproductions from public,anon,authenticated,akh_catalog;

create function public.akh_submit_reproduction(entry jsonb) returns text language plpgsql security definer
set search_path=pg_catalog,hub as $$
declare pkg text; hits_now int; rowdata jsonb; i int:=44; ok int:=0; alt int:=0; flags int;
begin
 select sha into pkg from trace_packages where report=entry->>'report'
   and manifest=entry->>'manifest' and profile='rmsnorm-cpu-v1';
 if pkg is null or jsonb_typeof(entry->'results') is distinct from 'array' or
    jsonb_array_length(entry->'results')<>8 then return 'invalid'; end if;
 insert into traffic values(date_trunc('minute',now()),'reproduction',1)
 on conflict on constraint traffic_pkey do update set hits=traffic.hits+1 returning hits into hits_now;
 if hits_now>30 then return 'limited'; end if;
 for rowdata in select value from jsonb_array_elements(entry->'results') loop
   if jsonb_array_length(rowdata)<>7 or exists(select from jsonb_array_elements(rowdata) x where jsonb_typeof(x)<>'number')
      or (rowdata->>0)::int<>i or (rowdata->>4)::int not between 0 and 31
      or (rowdata->>5)::int not between 0 and 31 or (rowdata->>6)::int not between 0 and 7
      or exists(select from generate_series(1,3) j where (rowdata->>j)::numeric<=0 or (rowdata->>j)::numeric>=1e9)
      then return 'invalid'; end if;
   flags:=(rowdata->>6)::int;
   if (flags & 3)=3 and (rowdata->>2)::numeric <= (rowdata->>1)::numeric*0.95 and (rowdata->>4)::int>=22 then ok:=ok+1; end if;
   if (flags & 6)=6 and (rowdata->>3)::numeric <= (rowdata->>2)::numeric*0.95 and (rowdata->>5)::int>=22 then alt:=alt+1; end if;
   i:=i+1;
 end loop;
 delete from reproductions where reviewed is null and received<now()-interval '30 days';
 insert into reproductions(run,package,results,passed,alternative,decision)
 values(entry->>'run',pkg,entry->'results',ok,alt,case when ok=8 then 'reproduced' else 'review' end)
 on conflict do nothing;
 if found then return 'pending'; end if;
 if exists(select from reproductions where run=entry->>'run' and package=pkg and results=entry->'results') then return 'duplicate'; end if;
 return 'conflict';
end $$;

create function public.akh_package(target text) returns jsonb language sql stable security definer
set search_path=pg_catalog,hub as $$
 select jsonb_build_object('data',coalesce(jsonb_agg(payload order by published desc),'[]'))
 from (select p.published,to_jsonb(p)||jsonb_build_object('prior',d.decision,
   'decision',case when exists(select from reproductions where package=p.sha and reviewed is not null and decision='review')
       then 'review' when exists(select from reproductions where package=p.sha and reviewed is not null)
       then case when d.decision='supported' then 'reproduced' else 'review' end else d.decision end,
   'runs',coalesce((select jsonb_agg(to_jsonb(r) order by reviewed desc)
        from (select * from reproductions where package=p.sha and reviewed is not null order by reviewed desc limit 20) r),'[]'))
    payload from trace_packages p join distillations d on d.id=p.report
    where p.report=target order by p.published desc limit 5) t
$$;
revoke all on function public.akh_package(text),public.akh_submit_reproduction(jsonb) from public,anon,authenticated,akh_catalog;
grant execute on function public.akh_package(text),public.akh_submit_reproduction(jsonb) to service_role;
