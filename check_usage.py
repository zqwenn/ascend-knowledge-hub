"""Integration test. Requires a blank local database named akh_test. Always rolls back."""
import uuid
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from catalog import register, ROOT


def uid():
    return str(uuid.uuid4())


def check(db):
    assert db.info.host in ("127.0.0.1","localhost") and db.info.dbname=="akh_test"
    for migration in sorted((ROOT/"supabase/migrations").glob("*.sql")):
        if "schedule" not in migration.name:
            db.execute(migration.read_text(encoding="utf8"))
    db.execute("set local role akh_catalog")
    register(db)
    db.execute("reset role")
    for role in ("anon","authenticated","akh_catalog"):
        assert not db.execute("select has_schema_privilege(%s,'hub','usage') and has_table_privilege(%s,'hub.usage_events','select')", (role,role)).fetchone()[0]
        assert not db.execute("select has_function_privilege(%s,'public.akh_write(uuid,jsonb)','execute')",(role,)).fetchone()[0]
    card, ver = db.execute("select id,current_version from hub.cards where repo='ms' and title='RMSNorm'").fetchone()
    actors = [uid() for _ in range(5)]
    def emit(i, version, status):
        session = uid()
        batch = [dict(id=uid(),session=session,card=card,version=version,channel="ms",kind=k)
                 for k in ("retrieved","opened","adopted",status,"feedback")]
        batch[-1]["reason"]="helpful"
        def send():
            return db.execute("select public.akh_write(%s,%s)",(actors[i%5],Jsonb(batch))).fetchone()[0]
        assert send()==5 and send()==0

    def stats():
        db.execute("select hub.refresh()")
        return db.execute("select public.akh_read(%s)",("card/"+card,)).fetchone()[0]["data"]

    for i in range(4):
        emit(i,ver,"verified")
    assert stats()==[]
    for i in range(4,20):
        emit(i,ver,"rejected")
    assert float(stats()[0]["success"])==0.2
    assert db.execute("select advice from hub.rsi_evaluations").fetchone()==("revise",)
    new="a"*64
    db.execute("insert into hub.card_versions values(%s,%s,'fixture',now()+interval '1 second')",(card,new))
    db.execute("update hub.cards set current_version=%s where id=%s",(new,card))
    db.execute("delete from hub.traffic")
    for i in range(31):
        emit(i,new,"inconclusive" if i==30 else "verified")
    result=stats()
    assert len(result)==2 and result[0]["tested"]==30 and result[0]["inconclusive"]==1
    assert db.execute("select advice from hub.rsi_evaluations").fetchone()==("regress",)
    assert db.execute("select count(*) from hub.feedback").fetchone()[0]==51
    print("RMSNorm",[(r["devices"],r["tested"],r["success"]) for r in result])
    db.execute("update hub.usage_events set happened=now()-interval '91 days'")
    stats()
    assert db.execute("select count(*) from hub.usage_events").fetchone()[0]==0
    assert db.execute("select count(*) from hub.daily_metrics").fetchone()[0]>0


if __name__=="__main__":
    with psycopg.connect() as connection:
        try:
            check(connection)
        finally:
            connection.rollback()
