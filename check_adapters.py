"""Isolated smoke test against public repository checkouts and local PostgreSQL."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import uuid

import psycopg
from psycopg.types.json import Jsonb

from catalog import register, ROOT, DATA


def run(db, ms, cann, ie):
    assert db.info.host in ("127.0.0.1","localhost") and db.info.dbname=="akh_test"
    for p in sorted((ROOT/"supabase/migrations").glob("*.sql")):
        if "schedule" not in p.name:
            db.execute(p.read_text(encoding="utf8"))
    register(db)
    sys.path.insert(0,str(ie))
    from mindie_agent.knowledge.query_engine import create_read_engine, KbQueryRequest
    import akh_usage as sdk

    class TestRPC(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            code = """
                import {handle} from './supabase/functions/usage/handler.mjs';
                import fs from 'node:fs';
                const req=new Request('http://localhost/v1/events/batch',{method:'POST',
                  headers:{'content-type':'application/json'},body:fs.readFileSync(0)});
                const res=await handle(req, async (name,payload)=>{
                  console.log(JSON.stringify(payload));return 1;
                });
                if(res.status!==200)process.exit(1);
            """
            args = json.loads(subprocess.check_output(["node","--input-type=module","-e",code], input=body))
            count = db.execute("select public.akh_write(%s,%s)",(args["actor"],Jsonb(args["events"]))).fetchone()[0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(dict(accepted=count)).encode())

    with HTTPServer(("127.0.0.1",0),TestRPC) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        session = str(uuid.uuid4())
        sdk.enable("http://127.0.0.1:1/v1",DATA)
        results=json.loads(subprocess.check_output([sys.executable,ms/"knowledge/index.py","--tier","case","--max-tokens","800000"]))
        rms=next(r for r in results if r["id"]=="case-rmsnorm")
        assert sdk.observe("ms",ms,[rms],session)==1
        sdk.flush()
        assert list(sdk.HOME.glob("batch-*.json"))
        cfg=sdk.consent()
        cfg["endpoint"]=f"http://127.0.0.1:{server.server_port}/v1"
        sdk.CONFIG.write_text(json.dumps(cfg))
        assert sdk.outcome("ms",ms,rms["path"],session,"supports")==2
        rows=json.loads(subprocess.check_output([sys.executable,cann/".agents/skills/knowledge-query/scripts/knowledge_query.py",
                        "search","--query","RMSNorm","--platform","A3","-k","2","--json"]))
        assert sdk.observe("cann",cann,rows,session)>0
        assert sdk.cannbot_receipt(cann,session,{"ok":True,"outcomes":{"d":"rejected"}},
                                   {"d":Path(rows["results"][0]["local_path"]).relative_to(cann).as_posix()})==2
        engine=create_read_engine(kb_root=ie/"corpora")
        resp=engine.kb_query(KbQueryRequest("RMSNorm"))
        assert sdk.observe("ie",ie,resp,session)>0
        assert sdk.outcome("ie",ie,resp.cards[0].unit_id,session,"inconclusive")==2
        sdk.flush()
        assert not list(sdk.HOME.glob("batch-*.json"))
        actual = db.execute("select channel,kind,count(*) from hub.usage_events group by 1,2").fetchall()
        print(actual)
        assert {c for c,k,n in actual if k=="retrieved"}=={"ie","ms","cann"}
        assert {k for c,k,n in actual} >= {"verified","rejected","inconclusive"}
        sdk.disable()
        assert not sdk.observe("ms",ms,[rms],session)
        server.shutdown()


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp, psycopg.connect() as conn:
        os.environ["AKH_HOME"]=tmp
        try:
            run(conn,*(Path(p).resolve() for p in sys.argv[1:]))
        finally:
            conn.rollback()
