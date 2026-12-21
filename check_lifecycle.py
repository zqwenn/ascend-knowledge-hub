"""Replay PR revisions in a disposable local transaction. No outbound requests."""
import argparse
import json
from pathlib import Path
import uuid

import psycopg
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parent


def check(db, first, second):
    if db.info.host not in ("127.0.0.1","localhost") or db.info.dbname!="akh_test":
        raise RuntimeError("only a local akh_test database is allowed")
    for migration in sorted((ROOT/"supabase/migrations").glob("*.sql")):
        if "schedule" not in migration.name:
            db.execute(migration.read_text(encoding="utf8"))
    db.execute("insert into hub.repositories values('ms','initial',now())")
    first_card,second_card = first['cards'][0],second['cards'][0]
    assert first_card['card']==second_card['card'] and first_card['version']!=second_card['version']
    card=first_card["card"]
    def submit(d):
        db.execute("select hub.save_review(%s)",(Jsonb(d),))
    def snapshot():
        return db.execute("select public.akh_timeline()").fetchone()[0]["data"][0]
    for role in ('anon','authenticated','akh_catalog'):
        assert not db.execute("select has_function_privilege(%s,'public.akh_timeline()','execute')",(role,)).fetchone()[0]
    db.execute('set local role service_role')
    for stage in ('prepared','checked','submitted'):
        entry=dict(repo='ms',stage=stage)
        if stage=='submitted':
            entry['number']=170
        else:
            entry.update(card=card,version=first_card['version'])
        db.execute("select public.akh_track(%s)",(Jsonb(entry),))
    assert not db.execute("select public.akh_timeline()").fetchone()[0]["data"]
    db.execute('set local role akh_catalog')
    assert db.execute("select * from hub.pending_reviews()").fetchall()==[('ms',170)]
    submit(first)
    submit(first)
    submit(dict(first,state='unavailable'))
    db.execute("reset role")
    assert not snapshot()["indexed"] and len(snapshot()["history"])==1 and snapshot()["failures"]==1
    submit(dict(first,state="closed"))
    assert snapshot()["state"]=="closed" and not snapshot()["indexed"]
    devices=[str(uuid.uuid4()) for _ in range(5)]
    results=[]
    for seq,item in enumerate([first,second]):
        meta=item["cards"][0]
        v=meta["version"]
        submit(dict(item,state="merged",merged=item["updated"],gate="passed"))
        assert not snapshot()["indexed"]
        db.execute("select hub.register('ms',%s,now(),%s)",(item['head'],Jsonb([
            dict(uid=card,t=meta['title'],k='Case Study',version=v)])))
        # now() is constant within this rollback-only transaction.
        db.execute("update hub.card_versions set added=now()+(%s*interval '1 second') where version=%s",(seq,v))
        assert snapshot()["indexed"]
        for i in range(30 if seq else 20):
            session=str(uuid.uuid4())
            stages=['retrieved','opened','adopted','verified' if seq or i<4 else 'rejected']
            batch=[dict(id=str(uuid.uuid4()),card=card,version=v,kind=step,channel='ms',session=session) for step in stages]
            db.execute('select public.akh_write(%s,%s)',(devices[i%5],Jsonb(batch)))
            if i==3:
                db.execute('select hub.refresh()')
                assert snapshot()["metrics"] is None
        db.execute("select hub.refresh()")
        row=snapshot()
        assert row['advice']==(['regress'] if seq else ['revise'])
        if seq:
            assert row["previous"]==first_card['version']
            assert {s["kind"] for s in row["signals"]}=={"revise","usage","regress"}
        fields=('devices','retrieved','opened','adopted','tested','verified','rejected','success')
        results.append(dict(version=v,advice=row['advice'][0],**{f:row['metrics'][f] for f in fields}))
    return dict(mode="simulation",repo="ms",number=170,card=card,results=results)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("initial",type=Path,nargs="?",default=ROOT/"fixtures/ms170-original.json")
    parser.add_argument("revision",type=Path,nargs="?",default=ROOT/"fixtures/ms170-updated.json")
    args=parser.parse_args()
    with psycopg.connect() as db:
        try:
            result=check(db,json.loads(args.initial.read_bytes()),json.loads(args.revision.read_bytes()))
        finally:
            db.rollback()
    print(json.dumps(result,indent=2))
