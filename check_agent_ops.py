"""Isolated integration test. Use an empty loopback akh_test database and a reviewed card."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import os
import sys
import uuid
import psycopg
from psycopg.types.json import Jsonb


def exercise(directory, db, raw):
    os.environ["MINDSPEED_HUB_HOME"] = str(directory / "consent")
    sys.path.insert(0, str(Path("../MindSpeed-Agent").resolve()))
    from knowledge import hub, index
    usage = hub.usage
    usage.background = lambda: None
    for file in sorted(Path("supabase/migrations").glob("*.sql")):
        if "schedule" not in file.name:
            db.execute(file.read_text(encoding="utf8"))
    relative = "knowledge/cases/ops/case-rmsnorm-dot-cpu.md"
    card = directory / relative
    card.parent.mkdir(parents=True)
    card.write_bytes(raw)
    root = directory / "knowledge"
    rows = index.query(root, {"tier": "case"}, 80000)
    assert len(rows) == 1 and rows[0]["id"] == "case-rmsnorm-dot-cpu"
    assert not usage.HOME.exists()
    row = dict(uid=hashlib.sha256(b"ms:case-rmsnorm-dot-cpu").hexdigest(),
               version=hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest(),
               p=relative, t="RMSNorm", k="Case Study")
    (directory / "ms.json").write_text(json.dumps([row]))
    db.execute("select hub.register('ms','test',now(),%s)", (Jsonb([row]),))
    for i, verdict in enumerate(["verified", "verified", "rejected", "inconclusive", "verified"]):
        usage.enable("http://127.0.0.1:1", directory)
        sid = str(uuid.uuid4())
        assert index.query(root, {"tier": "case"}, 80000, sid) == rows
        if not i:
            assert index.query(root, {"tier": "case"}, 2) == []
        steps = ["opened", "adopted", verdict]
        if not i:
            steps.append("feedback:helpful")
        hub.feedback(directory, relative, sid, steps)
        for file in sorted(usage.HOME.glob("batch-*.json")):
            batch = json.loads(file.read_bytes())
            events = batch["events"]
            is_query = events[0]["kind"] == "query"
            sql = "select public.akh_query(%s,%s)" if is_query else "select public.akh_write(%s,%s)"
            args = batch["client"], Jsonb(events[0] if is_query else events)
            assert db.execute(sql, args).fetchone()[0] == len(events)
            assert db.execute(sql, args).fetchone()[0] == 0
        usage.disable()
        assert not list(usage.HOME.glob("batch-*"))
        db.execute("select hub.refresh()")
        result = db.execute("select public.akh_read('agents')").fetchone()[0]
        data = result["data"]
        if i < 4:
            assert data == dict(days=[], channels=[], queries=None)
    assert data["queries"]["calls"] == 6 and data["queries"]["misses"] == 1
    assert data["channels"] == [dict(channel="ms", devices=5, retrieved=5, adopted=5,
                                     verified=3, rejected=1, inconclusive=1, feedback=1)]
    assert not db.execute("select has_function_privilege('anon','public.akh_query(uuid,jsonb)','execute')").fetchone()[0]
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    with TemporaryDirectory() as folder, psycopg.connect() as conn:
        if conn.info.host != "127.0.0.1" or conn.info.dbname != "akh_test":
            raise SystemExit("Requires isolated local akh_test")
        exercise(Path(folder), conn, Path(sys.argv[1]).read_bytes())
        conn.rollback()