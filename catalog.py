"""Sync published card identities in one transaction. Never send card bodies."""
import hashlib
import json
import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

ROOT = Path(__file__).parent
DATA = ROOT / "site/data"


def register(db):
    manifest = json.loads((DATA / "manifest.json").read_bytes())
    assert {s["key"] for s in manifest["sources"]} == {"ms", "ie", "cann"}
    for s in manifest["sources"]:
        repo = s["key"]
        raw = (DATA / (repo + ".json")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != s["digest"] or not s["total"]:
            raise ValueError("incomplete catalog")
        items = [{k:r[k] for k in ("uid","t","k","version")} for r in json.loads(raw)]
        count = db.execute("select hub.register(%s,%s,%s,%s)",
                           (repo, s["sha"], s["checked"], Jsonb(items))).fetchone()[0]
        if count != s["total"]:
            raise ValueError("catalog row mismatch")
        print(repo, count)


if __name__ == "__main__":
    with psycopg.connect(os.environ["AKH_DATABASE_URL"], connect_timeout=10) as db:
        register(db)
