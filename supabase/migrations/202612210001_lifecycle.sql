-- No private drafts or card bodies. Only the trusted poller can publish a review.
set search_path=hub,pg_catalog;
create table contributions(
 repo text references repositories, card text check(card ~ '^[a-f0-9]{64}$'),
 version text check(version ~ '^[a-f0-9]{64}$'), previous text check(previous ~ '^[a-f0-9]{64}$'),
 prepared timestamptz, checked timestamptz, primary key(repo,card,version)
);
create table pull_requests(
 repo text references repositories, num int check(num>0), state text not null default 'queued',
 head text, opened timestamptz, updated timestamptz, merged timestamptz, closed timestamptz,
 checked timestamptz, attempted timestamptz, failures int default 0,
 primary key(repo,num)
);
create table candidate_cards(
 repo text, num int, card text, version text, title text, path text,
 evidence text, observations int, head text, primary key(repo,num,card),
 foreign key(repo,num) references pull_requests,
 foreign key(repo,card,version) references contributions
);
create table quality_reviews(
 repo text,num int, head text, reviewed timestamptz, comments int, suggestions int, approvals int,
 gate text, gate_at timestamptz, primary key(repo,num,head),
 foreign key(repo,num) references pull_requests
);
create table evolution_history(
 repo text,num int,card text,version text,head text, observed timestamptz default now(),
 state text,gate text,previous text,evidence text, primary key(repo,num,card,head,state,gate),
 foreign key(repo,card,version) references contributions
);
do $$ declare name text; begin
 foreach name in array array['contributions','pull_requests','candidate_cards','quality_reviews','evolution_history'] loop
  execute format('alter table hub.%I enable row level security',name);
 end loop;
end $$;

create function public.akh_track(entry jsonb) returns boolean language plpgsql security definer
set search_path=pg_catalog,hub as $$
declare hits_now int; r text:=entry->>'repo'; step text:=entry->>'stage';
begin
 insert into traffic values(date_trunc('minute',now()),'tracking',1)
 on conflict on constraint traffic_pkey do update set hits=traffic.hits+1 returning hits into hits_now;
 if hits_now>60 then return false; end if;
 if step='submitted' then
  insert into pull_requests(repo,num) values(r,(entry->>'number')::int) on conflict do nothing;
 elsif step in ('prepared','checked') then
  insert into contributions(repo,card,version,previous,prepared,checked)
  values(r,entry->>'card',entry->>'version',entry->>'previous',
         case when step='prepared' then now() end,case when step='checked' then now() end)
  on conflict(repo,card,version) do update set
   prepared=coalesce(contributions.prepared,excluded.prepared),
   checked=coalesce(contributions.checked,excluded.checked),
   previous=coalesce(contributions.previous,excluded.previous);
 else raise exception 'unknown stage'; end if;
 return true;
end $$;

create function hub.pending_reviews() returns table(repo text,num int)
language sql security definer set search_path=pg_catalog,hub as $$
 select repo,num from pull_requests
 where (state in ('queued','open') or (state='closed' and updated>now()-interval '30 days'))
 and (attempted is null or attempted<now()-interval '10 minutes')
 and (failures<3 or attempted<now()-interval '1 day')
 order by (state='open') desc, attempted nulls first limit 40
$$;

create function hub.save_review(info jsonb) returns void language plpgsql security definer
set search_path=pg_catalog,hub as $$
declare r text:=info->>'repo'; n int:=(info->>'number')::int; h text:=info->>'head';
 item jsonb; ident text; v text; prior text; gate_status text:=info->>'gate';
begin
 if info->>'state'='unavailable' then
  update pull_requests set attempted=now(),failures=failures+1 where repo=r and num=n;
  return;
 end if;
 if info->>'state' not in ('open','closed','merged') or h !~ '^[0-9a-f]{40}$'
    or jsonb_typeof(info->'cards') is distinct from 'array' then raise exception 'invalid review'; end if;
 insert into pull_requests(repo,num,state,head,opened,updated,merged,closed,checked,attempted)
 values(r,n,info->>'state',h,(info->>'opened')::timestamptz,(info->>'updated')::timestamptz,
        (info->>'merged')::timestamptz,(info->>'closed')::timestamptz,now(),now())
 on conflict(repo,num) do update set state=excluded.state,head=excluded.head,updated=excluded.updated,
 opened=excluded.opened,merged=excluded.merged,closed=excluded.closed,checked=now(),attempted=now(),failures=0
 where pull_requests.updated is null or excluded.updated>=pull_requests.updated;
 if not found then return; end if;
 insert into quality_reviews values(r,n,h,now(),(info->>'comments')::int,(info->>'suggestions')::int,
   (info->>'approvals')::int,gate_status,(info->>'gate_at')::timestamptz)
 on conflict(repo,num,head) do update set reviewed=now(),comments=excluded.comments,suggestions=excluded.suggestions,
 approvals=excluded.approvals,gate=excluded.gate,gate_at=excluded.gate_at;
 for item in select value from jsonb_array_elements(info->'cards') loop
  ident:=item->>'card'; v:=item->>'version';
  select version into prior from candidate_cards where repo=r and num=n and card=ident;
  if prior is null then
   select current_version into prior from cards where id=ident and repo=r and current_version<>v;
  end if;
  insert into contributions(repo,card,version) values(r,ident,v) on conflict do nothing;
  insert into candidate_cards values(r,n,ident,v,left(item->>'title',240),item->>'path',item->>'evidence',
    (item->>'observations')::int,h)
  on conflict(repo,num,card) do update set version=v,head=h,title=excluded.title,path=excluded.path,
    evidence=excluded.evidence,observations=excluded.observations;
  insert into evolution_history(repo,num,card,version,head,state,gate,previous,evidence)
  values(r,n,ident,v,h,info->>'state',gate_status,nullif(prior,v),item->>'evidence') on conflict do nothing;
 end loop;
 delete from candidate_cards where repo=r and num=n and head<>h;
end $$;

-- Preserve first occurrence of each public signal after the rolling window expires.
create table hub.lifecycle_signals(
 card text,version text,kind text,first_seen timestamptz default now(),last_seen timestamptz default now(),
 primary key(card,version,kind),foreign key(card,version) references hub.card_versions);
alter table hub.lifecycle_signals enable row level security;
create function hub.capture_signals() returns trigger language plpgsql
set search_path=pg_catalog,hub as $$
begin
 if tg_table_name='rsi_evaluations' then
  insert into lifecycle_signals(card,version,kind) values(new.card,new.version,new.advice)
  on conflict(card,version,kind) do update set last_seen=now();
 elsif new.name='overview' then
  delete from contributions c where coalesce(checked,prepared)<now()-interval '30 days'
   and not exists(select from evolution_history h where (h.repo,h.card,h.version)=(c.repo,c.card,c.version));
  delete from pull_requests where state='queued' and failures>=7;
 elsif new.name like 'card/%' then
  insert into lifecycle_signals(card,version,kind)
  select value->>'card',value->>'version','usage' from jsonb_array_elements(new.payload)
  on conflict(card,version,kind) do update set last_seen=now();
 end if;
 return new;
end $$;
create trigger record_usage after insert on hub.reports for each row execute function hub.capture_signals();
create trigger record_rsi after insert on hub.rsi_evaluations for each row execute function hub.capture_signals();

create function public.akh_timeline() returns jsonb language sql stable security definer
set search_path=pg_catalog,hub as $$
 select jsonb_build_object('at',now(),'data',coalesce(jsonb_agg(row_data order by opened desc),'[]'))
 from (
  select p.opened, to_jsonb(p)-'attempted' || to_jsonb(k) || (to_jsonb(q)-'reviewed') ||
   jsonb_build_object('prepared',s.prepared,'validated',s.checked,
   'indexed',p.state='merged' and coalesce(c.active and c.current_version=k.version,false),
   'catalog_version',c.current_version,'published_at',case when p.state='merged' then cv.added end,
   'history',(select jsonb_agg(jsonb_build_object('version',e.version,'head',e.head,'state',e.state,
    'gate',e.gate,'previous',e.previous,'observed',e.observed,'suggestions',qr.suggestions,
    'prepared',cs.prepared,'validated',cs.checked,'evidence',e.evidence) order by e.observed)
    from evolution_history e join quality_reviews qr using(repo,num,head)
    join contributions cs using(repo,card,version)
    where e.repo=k.repo and e.num=k.num and e.card=k.card),
   'metrics',case when p.state='merged' then
     (select value-'history' from jsonb_array_elements(report.payload) where value->>'version'=k.version) end,
   'aggregate_at',(select refreshed from reports where name='overview'),
   'signals',(select jsonb_agg(to_jsonb(sig) order by first_seen) from lifecycle_signals sig where sig.card=k.card),
   'previous',coalesce((select previous from evolution_history e where e.repo=k.repo and e.num=k.num
      and e.card=k.card and e.version=k.version and previous is not null order by observed desc limit 1),
      (select v.version from card_versions v where v.card=k.card and v.version=s.previous)),
   'advice',case when p.state='merged' and c.current_version=k.version then
     (select jsonb_agg(advice) from rsi_evaluations where card=k.card and version=k.version) end)
   as row_data
  from candidate_cards k join pull_requests p using(repo,num,head)
  join quality_reviews q using(repo,num,head) join contributions s using(repo,card,version)
  left join cards c on c.id=k.card and c.repo=k.repo
  left join card_versions cv on cv.card=k.card and cv.version=k.version
  left join reports report on report.name='card/'||k.card
  order by p.opened desc limit 200
 ) t
$$;

revoke all on function public.akh_track(jsonb),public.akh_timeline(),hub.pending_reviews(),hub.save_review(jsonb) from public,anon,authenticated;
grant execute on function public.akh_track(jsonb),public.akh_timeline() to service_role;
grant execute on function hub.pending_reviews(),hub.save_review(jsonb) to akh_catalog;
reset search_path;
