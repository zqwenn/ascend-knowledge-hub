"""Exercise ownership against disposable local Postgres; always roll back."""
from pathlib import Path
import psycopg
from psycopg.types.json import Jsonb
from uuid import uuid4

with psycopg.connect() as db:
    if db.info.host not in ("127.0.0.1","localhost") or db.info.dbname!="akh_test":
        raise ValueError("requires local akh_test")
    try:
        for f in sorted(Path("supabase/migrations").glob("*.sql")):
            if "schedule" not in f.name:
                db.execute(f.read_text(encoding="utf8"))
        db.execute("insert into hub.repositories values('ms','base',now())")
        for role in ("anon","authenticated","akh_catalog"):
            assert not db.execute("select has_function_privilege(%s,'public.akh_space(text,text,jsonb)','execute')",(role,)).fetchone()[0]
        db.execute("set local role service_role")
        def call(k,op,**entry):
            return db.execute("select public.akh_space(%s,%s,%s)",(k*64,op,Jsonb(entry))).fetchone()[0]
        for k in "ab":
            assert "space" in call(k,"create")
        def save(k,kind="trace",**extra):
            entry=dict(revision=0,kind=kind,title="private",repo="ms",object=str(uuid4()),bytes=5,digest="d"*64)
            entry.update(extra)
            return call(k,"save",**entry)
        first=save("a")
        link=dict(linked=first["asset"],linked_revision=1)
        assert save("b","case",**link)["error"]==400
        case=save("a","case",**link)
        assert call("b","list")["versions"]==[]
        for entry in [first,case]:
            for op in ("read","submit","withdraw"):
                assert call("b",op,**entry)["error"]==404
            assert save("b",**entry)["error"]==404
        assert call("a","submit",**case)["ok"]
        assert save("a",**first)["revision"]==2
        assert save("a",**first)["error"]==409
        assert "object" in call("a","read",**first)
        assert call("a","withdraw",**case)["ok"]
        assert call("a","rotate",replacement="c"*64)["space"]
        assert call("a","list")["error"]==401
        assert len(call("c","list")["versions"])==3
        def github(session,op,payload=None,space=None):
            return db.execute("select public.akh_github(%s,%s,%s,%s)",
                              (session*64,op,Jsonb(payload or {}),space)).fetchone()[0]
        for role in ("anon","authenticated","akh_catalog"):
            assert not db.execute("select has_function_privilege(%s,'public.akh_github(text,text,jsonb,uuid)','execute')",(role,)).fetchone()[0]
        assert github("d","list")["error"]==401
        github("d","login",dict(id=12,login="original"))
        github("e","login",dict(id=13,login="other"))
        own=github("d","list")["space"]
        linked=github("d","bind",dict(legacy="c"*64))["space"]
        assert github("e","bind",dict(legacy="c"*64))["error"]==409
        assert github("e","list",space=linked)["error"]==404
        assert github("d","read",first,own)["error"]==404
        assert "object" in github("d","read",first,linked)
        assert github("d","logout")["ok"] and github("d","list")["error"]==401
        github("f","login",dict(id=12,login="renamed"))
        page=github("f","list")
        assert len(page["spaces"])==2 and page["space"]==linked and len(page["versions"])==3
        assert github("f","rotate",dict(replacement="a"*64),linked)["space"]==linked
        assert call("c","list")["error"]==401 and len(call("a","list")["versions"])==3
        db.execute("reset role")
        db.execute("update hub.github_sessions set expires=now()")
        assert github("f","list")["error"]==401
        print("GitHub ID login, rename, legacy bind, isolation, rotation, logout, expiry passed")
        print("private spaces, ownership, versions, linked case, review and rotation passed")
    finally:
        db.rollback()
