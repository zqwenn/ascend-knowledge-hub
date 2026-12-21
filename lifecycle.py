"""Verify public PR metadata before exposing any lifecycle entry."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
from urllib.parse import quote
from urllib.request import Request, urlopen

import psycopg
from psycopg.types.json import Jsonb
import sync


def get(url, *, raw=False):
    headers = {"User-Agent": "Ascend-Knowledge-Hub"}
    if url.startswith("https://api.gitcode.com/") and os.getenv("GITCODE_TOKEN"):
        headers["PRIVATE-TOKEN"] = os.environ["GITCODE_TOKEN"]
    if url.startswith("https://api.github.com/") and os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urlopen(Request(url,headers=headers),timeout=15) as response:
        data = response.read(8000001)
    if len(data)>8000000:
        raise ValueError("oversize response")
    return data if raw else json.loads(data)


def pages(url):
    for i in range(1,11):
        rows = get(f"{url}?per_page=100&page={i}")
        if not isinstance(rows,list):
            raise ValueError("unexpected pagination")
        yield from rows
        if len(rows)<100:
            return
    raise ValueError("incomplete review listing")


def card_metadata(repo,path,raw):
    row=sync.parse(repo,path,raw[:524288])
    identity=path if repo=="cann" else row["i"]
    if not identity:
        raise ValueError("missing card id")
    meta=sync.yaml.safe_load(sync.HEADER.match(raw)[1])
    refs=meta.get("sources") or (meta.get("provenance") or {}).get("evidence_refs") or []
    return dict(card=hashlib.sha256((repo+":"+identity).encode()).hexdigest(),
                version=hashlib.sha256(raw.replace(b"\r\n",b"\n")).hexdigest(),
                path=path,title=row["t"],evidence=row["e"],observations=len(refs))


def gate(comments,since):
    status,at="unknown",None
    for item in sorted(comments,key=lambda c:c["created_at"]):
        if item["user"]["login"]!="ascend-robot":
            continue
        stamp=item["created_at"]
        if since and dt.datetime.fromisoformat(stamp)<dt.datetime.fromisoformat(since):
            continue
        body=item["body"]
        if "文档门禁未通过" in body:
            status="markdownlint_failed" if re.search(r"markdownlint[^\n]*未通过",body) else "failed"
        elif "文档门禁通过" in body or "文档门禁已通过" in body:
            status="passed"
        elif "docs pipeline is running" in body:
            status="running"
        else:
            continue
        at=stamp
    return status,at


def collect(repo,number):
    _,url,folder,_=sync.SOURCES[repo]
    project="/".join(url.split("/")[-2:])
    github="github.com/" in url
    api=("https://api.github.com" if github else "https://api.gitcode.com/api/v5")+"/repos/"+project
    root=f"{api}/pulls/{number}"
    pr=get(root)
    head=pr["head"]["sha"]
    if not re.fullmatch("[0-9a-f]{40}",head) or pr["number"]!=number:
        raise ValueError("invalid head")
    cards=[]
    for f in pages(root+"/files"):
        path=f["filename"]
        if (not path.startswith(folder+"/") or not path.endswith(".md") or
                path.split("/")[-1].lower() in ("index.md","readme.md","_template.md") or
                f.get("status") in ("removed","deleted") or ".." in path.split("/")):
            continue
        if len(cards)>=25:
            raise ValueError("bulk PR requires explicit review")
        prefix=(f"https://raw.githubusercontent.com/{project}/{head}/" if github else
                f"https://raw.gitcode.com/{project}/raw/{head}/")
        raw=get(prefix+quote(path),raw=True)
        if f.get("blob_id") and hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=f["blob_id"]:
            raise ValueError("unexpected blob")
        if sync.HEADER.match(raw):
            cards.append(card_metadata(repo,path,raw))
    comments=list(pages(root+"/comments"))
    if github:
        reviews=list(pages(root+"/reviews"))
        reviewers={r["user"]["login"]:r["state"] for r in reviews if r["state"] in ("APPROVED","CHANGES_REQUESTED","DISMISSED")}
        approvals=sum(v=="APPROVED" for v in reviewers.values())
        suggestions=len(comments)
        comments.extend(pages(api+f"/issues/{number}/comments"))
        status,at="unknown",None
    else:
        approvals=len(pr.get("approval_reviewers") or [])
        suggestions=sum(i.get("comment_type")=="diff_comment" for i in comments)
        commit=get(api+"/commits/"+head)
        since=commit.get("commit",{}).get("committer",{}).get("date") or commit.get("committed_date")
        status,at=gate(comments,since)
    state="merged" if pr.get("merged_at") or pr["state"]=="merged" else pr["state"]
    if state=="opened":
        state="open"
    return dict(repo=repo,number=number,state=state,head=head,opened=pr["created_at"],updated=pr["updated_at"],
                merged=pr.get("merged_at") or None,closed=pr.get("closed_at") or None,
                approvals=approvals,comments=len(comments),suggestions=suggestions,gate=status,gate_at=at,cards=cards)


def poll(db, explicit=None):
    jobs=[explicit] if explicit else db.execute("select * from hub.pending_reviews()").fetchall()
    for repo,number in jobs:
        try:
            data=collect(repo,number)
            print(repo,number,data["state"],data["gate"],len(data["cards"]))
            with db.transaction():
                db.execute("select hub.save_review(%s)",(Jsonb(data),))
        except Exception as exc:
            if explicit:
                raise
            reason=getattr(exc,"code",type(exc).__name__)
            print(f"::warning::{repo} PR {number} unavailable ({reason})")
            db.execute("select hub.save_review(%s)",(Jsonb(dict(repo=repo,number=number,state="unavailable")),))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--pr",nargs=2,metavar=("REPO","NUMBER"))
    args=parser.parse_args()
    with psycopg.connect(os.environ["AKH_DATABASE_URL"],connect_timeout=10,autocommit=True) as db:
        poll(db,(args.pr[0],int(args.pr[1])) if args.pr else None)
