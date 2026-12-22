-- Server-verified GitHub IDs only. A personal key remains scoped to its one space.
create table hub.github_spaces(
 space uuid primary key references hub.spaces(id) on delete cascade,
 github_id bigint not null check(github_id>0),
 bound timestamptz not null default clock_timestamp()
);
create index github_owner on hub.github_spaces(github_id,bound desc);
create table hub.github_sessions(
 fingerprint text primary key check(fingerprint ~ '^[a-f0-9]{64}$'),
 github_id bigint not null check(github_id>0),
 login text not null check(length(login) between 1 and 100),
 expires timestamptz not null default now()+interval '8 hours'
);
create index github_expiry on hub.github_sessions(expires);
alter table hub.github_spaces enable row level security;
alter table hub.github_sessions enable row level security;
revoke all on hub.github_spaces,hub.github_sessions from public,anon,authenticated,akh_catalog;

create function public.akh_github(session_in text,action_in text,entry jsonb,space_in uuid default null)
returns jsonb language plpgsql security definer set search_path=pg_catalog,hub as $$
declare uid bigint; account text; target uuid; fp text; response jsonb; until_at timestamptz;
begin
 if action_in='login' then
  uid:=(entry->>'id')::bigint;
  account:=entry->>'login';
  perform pg_advisory_xact_lock(hashtextextended('github:'||uid::text,0));
  delete from github_sessions where expires<=now();
  insert into github_sessions(fingerprint,github_id,login) values(session_in,uid,account) returning expires into until_at;
  if not exists(select from github_spaces where github_id=uid) then
   insert into spaces(fingerprint) values(encode(sha256(convert_to(gen_random_uuid()::text||gen_random_uuid()::text,'UTF8')),'hex')) returning id into target;
   insert into github_spaces(space,github_id) values(target,uid);
  end if;
  return jsonb_build_object('login',account,'expires',until_at);
 end if;
 select github_id,login,expires into uid,account,until_at from github_sessions
  where fingerprint=session_in and expires>now() for update;
 if not found then return '{"error":401}'; end if;
 if action_in='logout' then
  delete from github_sessions where fingerprint=session_in;
  return '{"ok":true}';
 end if;
 if action_in='bind' then
  select id into target from spaces where fingerprint=entry->>'legacy' for update;
  if not found then return '{"error":404}'; end if;
  insert into github_spaces(space,github_id) values(target,uid) on conflict do nothing;
  if not exists(select from github_spaces where space=target and github_id=uid) then return '{"error":409}'; end if;
  return jsonb_build_object('space',target);
 end if;
 if action_in not in ('list','read','check','save','rotate','submit','withdraw') then return '{"error":400}'; end if;
 select s.id,s.fingerprint into target,fp from github_spaces g join spaces s on s.id=g.space
   where g.github_id=uid and (space_in is null or g.space=space_in) order by bound desc limit 1 for update of s;
 if not found then return '{"error":404}'; end if;
 if space_in is null and action_in<>'list' then return '{"error":400}'; end if;
 response:=public.akh_space(fp,action_in,entry);
 if action_in='list' then
   response:=response||jsonb_build_object('login',account,'expires',until_at,'spaces',
    (select jsonb_agg(jsonb_build_object('id',space,'bound',bound) order by bound desc)
      from github_spaces where github_id=uid));
 end if;
 return response;
end $$;
revoke all on function public.akh_github(text,text,jsonb,uuid) from public,anon,authenticated,akh_catalog;
grant execute on function public.akh_github(text,text,jsonb,uuid) to service_role;
