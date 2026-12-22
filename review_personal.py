"""Maintainer queue for explicitly submitted revisions. Never extract or run submissions."""
import argparse
import json
import os
from pathlib import Path
from hashlib import sha256
import psycopg
from psycopg.rows import dict_row
from trajectory_storage import NoRedirect, STORE
from urllib.request import Request,build_opener

def main():
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("queue")
    for action in ("download","returned","accepted"):
        cmd=sub.add_parser(action)
        cmd.add_argument("asset")
        cmd.add_argument("revision",type=int)
        if action=="download":
            cmd.add_argument("out",type=Path)
        else:
            cmd.add_argument("digest")
            cmd.add_argument("response")
    args=parser.parse_args()
    with psycopg.connect(row_factory=dict_row) as db:
        if args.action=="queue":
            items=db.execute("""select asset,revision,repo,kind,title,digest,bytes,linked,linked_revision,submitted
                from hub.personal_versions where state='pending' order by submitted""").fetchall()
            print(json.dumps(items,default=str,ensure_ascii=False,indent=2))
            return
        params=(args.asset,args.revision)
        item=db.execute("""select object_id,digest from hub.personal_versions
            where asset=%s and revision=%s and state='pending' for update""",params).fetchone()
        if not item:
            raise SystemExit("not pending")
        if args.action=="download":
            key=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
            req=Request(STORE+"object/akh-personal/"+str(item["object_id"]),
                        headers={"apikey":key,"Authorization":"Bearer "+key})
            with build_opener(NoRedirect).open(req,timeout=30) as response:
                data=response.read(5242881)
            if sha256(data).hexdigest()!=item["digest"]:
                raise ValueError("file mismatch")
            with args.out.open("xb") as out:
                out.write(data)
            print(item["digest"])
            return
        if args.digest!=item["digest"] or not 1<=len(args.response.strip())<=500:
            raise SystemExit("digest or response invalid")
        db.execute("""update hub.personal_versions set state=%s,response=%s
            where asset=%s and revision=%s""",(args.action,args.response,*params))

if __name__=="__main__":
    main()
