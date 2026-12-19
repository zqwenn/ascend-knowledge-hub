create role akh_catalog nologin;
grant usage on schema hub to akh_catalog;
create function hub.register(source text, revision text, stamp timestamptz, items jsonb)
returns int language plpgsql security definer set search_path=pg_catalog,hub as $$
declare total int;
begin
 if jsonb_array_length(items) < 1 then raise exception 'empty catalog'; end if;
 if exists(select from repositories where repo=source and sha=revision) then
  update repositories set checked=stamp where repo=source;
  return (select count(*) from cards where repo=source and active);
 end if;
 insert into repositories values(source,revision,stamp)
 on conflict(repo) do update set sha=excluded.sha,checked=excluded.checked;
 update cards set active=false where repo=source and active;
 insert into cards(id,repo,title,kind,current_version)
 select uid,source,t,k,version from jsonb_to_recordset(items) as r(uid text,t text,k text,version text)
 on conflict(id) do update set active=true,title=excluded.title,kind=excluded.kind,current_version=excluded.current_version
 where cards.repo=excluded.repo;
 get diagnostics total = row_count;
 if total<>jsonb_array_length(items) then raise exception 'catalog conflict'; end if;
 insert into card_versions(card,version,sha)
 select id,current_version,revision from cards where repo=source and active on conflict do nothing;
 return total;
end $$;
revoke all on function hub.register(text,text,timestamptz,jsonb) from public,anon,authenticated;
grant execute on function hub.register(text,text,timestamptz,jsonb) to akh_catalog;
