"""Maintainer import. Recompute local evidence and require an observed public card version."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT/"skills"/name/"scripts") for name in ("distill-case","contribute-case")]
from distill import distill, canonical, digest, require
from contribute import REPOS, review, check_trajectory
import yaml


def bind(report, repo, number, path, text):
    text=text.replace("\r\n","\n")
    review(text)
    require(path.startswith(REPOS[repo][2]) and path.endswith(".md"),"wrong directory")
    meta=yaml.safe_load(text.split("\n---\n",1)[0][4:])
    identity=path if repo=="cann" else meta["id"]
    check_trajectory(report,text)
    return dict(repo=repo,num=number,path=path,card=digest((repo+":"+identity).encode()),
                version=digest(text.encode()),**report)


def register(db, item):
    from psycopg.types.json import Jsonb
    key=tuple(item[k] for k in ("repo","num","card","version"))
    uid=digest(canonical(item))
    observed=db.execute("""select 1 from hub.evolution_history h join hub.candidate_cards c using(repo,num,card)
        where (h.repo,h.num,h.card,h.version)=(%s,%s,%s,%s) and c.path=%s""",(*key,item["path"])).fetchone()
    require(observed,"version not observed for this PR, card and path")
    db.execute("""insert into hub.distillations(id,repo,num,card,version,protocol,decision)
                  values(%s,%s,%s,%s,%s,%s,%s) on conflict do nothing""",
               (uid,*key,Jsonb(item["protocol"]),item["decision"]))
    for r in item["rows"]:
        db.execute("""insert into hub.trajectories values(%s,%s,%s,%s,%s,%s) on conflict do nothing""",
                   (r["uid"],r["receipt"],r["code"],r["seed"],Jsonb(r["comparisons"]),Jsonb(r["errors"])))
        db.execute("insert into hub.trajectory_cases values(%s,%s,%s) on conflict do nothing",
                   (uid,r["uid"],r["kind"]))
    return uid


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("repo",choices=REPOS)
    parser.add_argument("number",type=int)
    parser.add_argument("path")
    parser.add_argument("candidate",type=Path)
    parser.add_argument("train",type=Path)
    parser.add_argument("--regression",type=Path)
    parser.add_argument("--publish",metavar="REVIEWED_REPORT_DIGEST")
    args=parser.parse_args()
    report,_=distill(args.train,args.regression)
    obj=bind(report,args.repo,args.number,args.path,args.candidate.read_text(encoding="utf-8-sig"))
    if args.publish:
        import psycopg
        require(args.publish==digest(canonical(obj)),"report changed")
        with psycopg.connect() as db:
            print(register(db,obj))
    else:
        import json
        print(json.dumps(obj,ensure_ascii=False,indent=2))
        print(digest(canonical(obj)))
