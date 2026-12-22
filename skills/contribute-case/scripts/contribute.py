"""Preview, compare and deliver one native card. No context is sent to a model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

import yaml

REPOS = {
    "ms": ("gitcode.com", "Ascend/MindSpeed-Agent", "knowledge/cases/"),
    "cann": ("gitcode.com", "cann/cannbot-knowledge", "knowledge/"),
    "ie": ("github.com", "mindie-agent/mindie-agent", "corpora/nodes/"),
}
PUBLIC = "https://zqwenn.github.io/ascend-knowledge-hub/data/"
PRIVATE = re.compile(
    r"(?i)(?:(?<![a-z])[a-z]:[\\/]|/(?:home|users|root|mnt)/|\\\\[a-z0-9]+\\|"
    r"[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:\d{1,3}\.){3}\d{1,3}\b|"
    r"(?:api[_-]?key|password|secret|access[_-]?token|authorization|private-token)\s*[:=]|"
    r"(?:gh[pousr]_|github_pat_|sbp_|sk-)[a-z0-9_-]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY|"
    r"https?://[^/\s]+@|(?:localhost|\.internal)\b)"
)


def require(test, message):
    if not test:
        raise ValueError(message)


def review(text):
    for n, line in enumerate(text.splitlines(), 1):
        require(not PRIVATE.search(line), f"possible sensitive data on line {n}, redact before publishing")
    require(not re.search(r"(?i)\b(?:TODO|FIXME|TBD)\b|<script\b|javascript:", text), "placeholder or unsafe markup")


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args]).decode("utf8").strip()


def read_index(directory):
    def read(name, digest=""):
        if directory:
            return (directory / name).read_bytes()
        with urlopen(PUBLIC+name+("?v="+digest if digest else ""), timeout=25) as r:
            return r.read(30000000)
    sources = json.loads(read("manifest.json"))["sources"]
    require({s["key"] for s in sources} == set(REPOS), "incomplete index")
    for s in sources:
        key = s["key"]
        raw = read(key+".json", s["digest"])
        require(hashlib.sha256(raw).hexdigest()==s["digest"], "index digest mismatch")
        rows = json.loads(raw)
        require(s["total"]==len(rows), "index count mismatch")
        for row in rows:
            yield key, row


def norm(value):
    return re.sub(r"[\W_]", "", value.casefold())


def matches(rows, terms):
    words = set(filter(None, map(norm, terms)))
    hits = []
    for key, row in rows:
        text = norm(row["t"]+" "+row["p"]+" "+row["i"])
        score = sum(w in text for w in words)
        if score:
            hits.append((score, key, row["p"], row["t"]))
    return sorted(hits, key=lambda hit:-hit[0])


def inspect_card(text, target, path, rows, previous=None):
    review(text)
    require(path.startswith(REPOS[target][2]) and path.endswith(".md")
            and all(re.fullmatch(r"[\w.-]+", p) and p not in (".","..") for p in path.split("/"))
            and Path(path).name.lower() not in ("readme.md","index.md","_template.md"), "invalid destination")
    parts = text.split("\n---\n",1)
    require(text.startswith("---\n") and len(parts)==2 and parts[1].strip(), "missing YAML or body")
    meta = yaml.safe_load(parts[0][4:])
    ident = meta.get("id")
    title = meta.get("title")
    require(isinstance(title,str) and norm(title), "missing title")
    if target=="ie":
        require(meta.get("schema")=="mindie-graded-unit/1" and ident and meta.get("category")
                and meta.get("tier") in ("L1","L2","L3","L4") and meta.get("revision"), "invalid MindIE unit")
    else:
        require(meta.get("type") and meta.get("status") in (("draft","stable") if previous else ("draft",)),
                "new cards must be drafts")
        if target=="ms":
            require(ident and meta.get("tier")=="case" and meta.get("scenario"), "invalid MindSpeed card")
            if meta["type"]=="Case Study":
                require(meta.get("sources") and "[^" in parts[1], "observation required")
        else:
            require(meta.get("sources") and meta.get("tags"), "missing CANNBot provenance or tags")
    updated = False
    for key, row in rows:
        if key!=target:
            continue
        if row["p"]==path and previous:
            require(row["version"]==previous and (target=="cann" or ident==row["i"]), "stale or renamed card")
            updated = True
            continue
        require(row["p"]!=path and not (ident and row["i"]==ident) and norm(row["t"])!=norm(title),
                "existing card, review for update: "+row["p"])
    require(not previous or updated, "missing update target in Hub")
    return meta


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def gitcode(path, body=None):
    token = os.getenv("GITCODE_TOKEN")
    if not token:
        raw = subprocess.check_output(["git","credential","fill"],input=b"protocol=https\nhost=gitcode.com\n\n",
                                      env=dict(os.environ,GIT_TERMINAL_PROMPT="0",GCM_INTERACTIVE="never"))
        token = dict(x.split("=",1) for x in raw.decode().splitlines() if "=" in x)["password"]
    req = Request("https://api.gitcode.com/api/v5/"+path,
                  data=json.dumps(body).encode() if body is not None else None,
                  headers={"PRIVATE-TOKEN":token,"Content-Type":"application/json"})
    with build_opener(NoRedirect).open(req,timeout=35) as r:
        return json.load(r)


def track(stage, repo, *, text=None, previous=None, number=None):
    entry={"repo":repo,"stage":stage}
    if number is not None:
        entry["number"]=number
    else:
        path,content=text
        meta=yaml.safe_load(content.split("\n---\n",1)[0][4:])
        identity=path if repo=="cann" else meta["id"]
        entry["card"]=hashlib.sha256((repo+":"+identity).encode()).hexdigest()
        entry["version"]=hashlib.sha256(content.replace("\r\n","\n").encode()).hexdigest()
        if previous:
            entry["previous"]=previous
    request=Request("https://szoylewabiewzzkixpea.supabase.co/functions/v1/usage/v1/lifecycle",
                    data=json.dumps(entry).encode(),headers={"Content-Type":"application/json"})
    try:
        with build_opener(NoRedirect).open(request, timeout=8) as r:
            if r.status!=202:
                raise ValueError("tracking unavailable")
    except (OSError,ValueError):
        print("Hub tracking unavailable. Retry with preview or status --track.",file=sys.stderr)


def check_trajectory(report, text):
    meta=yaml.safe_load(text.split("\n---\n",1)[0][4:])
    references=meta.get("sources") or (meta.get("provenance") or {}).get("evidence_refs") or []
    resources=set()
    def collect(item):
        if isinstance(item,dict):
            for v in item.values():
                collect(v)
        elif isinstance(item,list):
            for v in item:
                collect(v)
        elif isinstance(item,str):
            resources.add(item)
    collect(references)
    sources=[row["receipt"] for row in report["rows"] if row["kind"]=="source"]
    require(sources and len(set(sources))==len(sources),"missing or duplicate evidence")
    for receipt in sources:
        require(re.fullmatch("[0-9a-f]{64}",receipt) and "urn:sha256:"+receipt in resources,
                "source receipt missing in candidate")


def tracked_review(repo, number, path, head):
    endpoint="https://szoylewabiewzzkixpea.supabase.co/functions/v1/usage/v1/stats/lifecycle"
    try:
        with build_opener(NoRedirect).open(endpoint,timeout=8) as reply:
            rows=json.load(reply)["data"]
        row=next((d for d in rows if (d["repo"],d["num"],d["path"])==(repo,number,path)),None)
        if not row or row["head"]!=head or row["failures"]:
            return {"status":"pending_sync"}
        result={k:row[k] for k in ("checked","gate","version","indexed","published_at")}
        if "card" in row:
            try:
                url=endpoint.removesuffix("stats/lifecycle")+"cards/"+row["card"]+"/trajectories"
                with build_opener(NoRedirect).open(url,timeout=8) as res:
                    reports=json.load(res)["data"]
                current=next((d for d in reports if d["version"]==row["version"] and
                              d["repo"]==repo and d["num"]==number),None)
                if current:
                    result["trajectory"]={k:current[k] for k in ("id","decision","recorded")}
                    try:
                        package_url=endpoint.removesuffix("stats/lifecycle")+"packages/"+current["id"]
                        with build_opener(NoRedirect).open(package_url,timeout=8) as res:
                            packages=json.load(res)["data"]
                        if packages:
                            pack=packages[0]
                            result["trajectory"]["reproduction"]={
                                "decision":pack["decision"],"sha256":pack["sha"],
                                "recent_reviewed":len(pack["runs"]),
                                "url":f"https://zqwenn.github.io/ascend-knowledge-hub/#lifecycle/{repo}/{number}/{row['card']}/storage"}
                    except (OSError,ValueError,KeyError,TypeError):
                        result["trajectory"]["reproduction"]={"status":"unavailable"}
            except (OSError,ValueError,KeyError,TypeError):
                result["trajectory"]={"status":"unavailable"}
        if row["indexed"]:
            result.update(metrics=row["metrics"],advice=row["advice"] or [],previous_for_revision=row["version"])
        return result
    except (OSError,ValueError,KeyError,TypeError):
        return {"status":"unavailable"}


def submit(args, candidate):
    repo, target = args.repo, args.target
    host, upstream, _ = REPOS[target]
    branch = git(repo,"branch","--show-current")
    require(branch and branch not in ("main","master",args.base), "use a dedicated branch")
    remote = "https://"+host+"/"+upstream+".git"
    require(git(repo,"remote","get-url","origin").removesuffix(".git")==remote[:-4], "wrong upstream")
    base = git(repo,"rev-parse","origin/"+args.base)
    require(git(repo,"ls-remote",remote,"refs/heads/"+args.base).split()[0]==base, "refresh upstream and recheck")
    head = git(repo,"rev-parse","HEAD")
    require(git(repo,"rev-list","--parents","-1","HEAD").split()==[head,base] and not git(repo,"status","--porcelain"), "need one clean commit on base")
    base_paths=git(repo,"ls-tree","--name-only",base,"--",args.path)
    if args.previous:
        previous=subprocess.check_output(["git","-C",str(repo),"show",base+":"+args.path])
        require(hashlib.sha256(previous.replace(b"\r\n",b"\n")).hexdigest()==args.previous,"upstream changed")
    else:
        require(not base_paths,"cannot overwrite an existing path")
    paths = git(repo,"-c","core.quotePath=false","diff","--no-renames","--name-only",base,head).splitlines()
    require(args.path in paths and set(paths)=={args.path,*args.include}, "unexpected diff: "+str(paths))
    require(git(repo,"show",head+":"+args.path).replace("\r\n","\n")==candidate.strip(),"preview differs from commit")
    body=args.body.read_text(encoding="utf8")
    review(args.title+"\n"+body+"\n"+git(repo,"log","-1","--format=%B"))
    diff=git(repo,"diff","--no-ext-diff","--no-textconv",base,head)
    require("Binary files " not in diff,"no binary attachments")
    review("\n".join(line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")))
    print(head,paths,args.title,body,sep="\n")
    if not args.publish:
        return
    require(args.publish==head,"commit changed since review")
    if host=="github.com":
        owner=git_cli(repo,"api","user","--jq",".login")
        git_cli(repo,"repo","fork",upstream,"--clone=false","--remote=false")
    else:
        owner=gitcode("user")["login"]
        fork_path="repos/"+owner+"/"+upstream.split("/")[1]
        try:
            fork=gitcode(fork_path)
        except HTTPError as e:
            if e.code!=404:
                raise
            fork=gitcode("repos/"+upstream+"/forks",{})
        require(fork.get("parent",{}).get("full_name","").lower()==upstream.lower(),"verify fork parent")
    fork_name=owner+"/"+upstream.split("/")[1]
    url="https://"+host+"/"+fork_name+".git"
    if git(repo,"rev-parse","--is-shallow-repository")=="true":
        git(repo,"fetch","--unshallow","origin",args.base)
    auth=["-c","credential.helper=","-c","credential.helper=!gh auth git-credential"] if host=="github.com" else []
    git(repo,*auth,"push",url,head+":refs/heads/"+branch)
    require(git(repo,"ls-remote",url,"refs/heads/"+branch).split()[0]==head,"fork head mismatch")
    if host=="github.com":
        prs=json.loads(git_cli(repo,"pr","list","-R",upstream,"--head",branch,"--json","url,headRefOid"))
        existing=next((p["url"] for p in prs if p["headRefOid"]==head),None)
        link=existing or git_cli(repo,"pr","create","-R",upstream,"--head",owner+":"+branch,
                                   "--base",args.base,"--title",args.title,"--body-file",str(args.body.resolve()))
        print(link)
        number=int(link.rstrip("/").split("/")[-1])
    else:
        path="repos/"+upstream+"/pulls"
        opened=gitcode(path+"?state=open&per_page=100")
        pr=next((p for p in opened if p["head"]["ref"]==branch and p["head"]["sha"]==head),None)
        if not pr:
            pr=gitcode(path,dict(title=args.title,body=body,head=owner+":"+branch,base=args.base))
        latest=gitcode(path+"/"+str(pr["number"]))
        require(latest["head"]["sha"]==head and latest["base"]["ref"]==args.base,"PR head/base mismatch")
        print(latest["html_url"],latest["state"])
        number=int(latest["number"])
    if args.track:
        track("submitted",target,number=number)
        print(f"https://zqwenn.github.io/ascend-knowledge-hub/#lifecycle/{target}/{number}")


def git_cli(repo,*args):
    return subprocess.check_output(["gh",*args],cwd=repo).decode().strip()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--index",type=Path)
    sub=parser.add_subparsers(dest="mode",required=True)
    status=sub.add_parser("status")
    status.add_argument("target",choices=REPOS)
    status.add_argument("number",type=int)
    status.add_argument("path")
    draft=sub.add_parser("draft")
    draft.add_argument("repo", type=Path)
    draft.add_argument("evidence",type=Path)
    draft.add_argument("--area",required=True)
    draft.add_argument("--level",choices=["L1","L2","L3"],required=True)
    draft.add_argument("--proposal",type=Path)
    draft.add_argument("--output",type=Path,required=True)
    sub.add_parser("search").add_argument("terms",nargs="+")
    for mode in ("preview","pr"):
        cmd=sub.add_parser(mode)
        cmd.add_argument("target",choices=REPOS)
        cmd.add_argument("path")
        cmd.add_argument("candidate",type=Path)
        cmd.add_argument("--previous")
        cmd.add_argument("--trajectory-report",type=Path)
        if mode=="pr":
            cmd.add_argument("--repo",type=Path,required=True)
            cmd.add_argument("--title",required=True)
            cmd.add_argument("--body",type=Path,required=True)
            cmd.add_argument("--base",required=True)
            cmd.add_argument("--include",action="append",default=[])
            cmd.add_argument("--publish",metavar="REVIEWED_SHA")
    for command in ("draft","preview","pr","status"):
        sub.choices[command].add_argument("--track",action="store_true",help="register opaque lifecycle metadata with Hub")
    args=parser.parse_args()
    if args.mode=="draft":
        command=[sys.executable,"core/knowledge/generate_case.py","generate" if args.proposal else "prepare",
                 "--input",str(args.evidence.resolve()),"--area",args.area,"--level",args.level]
        if args.proposal:
            command.extend(["--proposal",str(args.proposal.resolve())])
        raw=subprocess.check_output(command,cwd=args.repo)
        if args.proposal:
            text=raw.decode("utf8").replace("\r\n","\n")
            proposal=json.loads(args.proposal.read_bytes())
            require(proposal.get("action")=="create","no publishable card")
            inspect_card(text,"ms",f"knowledge/cases/{args.area}/{proposal['id']}.md",read_index(args.index))
        with args.output.open("xb") as f:
            f.write(raw)
        if args.proposal and args.track:
            track("prepared","ms",text=(None,text))
        return
    rows=list(read_index(args.index))
    if args.mode=="status":
        host,project,folder=REPOS[args.target]
        require(args.number>0 and args.path.startswith(folder),"invalid PR number or path")
        name=f"repos/{project}/pulls/{args.number}"
        pr=gitcode(name) if host=="gitcode.com" else json.loads(git_cli(Path.cwd(),"api",name))
        card=next((r for key,r in rows if key==args.target and r["p"]==args.path),None)
        if args.track:
            track("submitted",args.target,number=args.number)
            print(f"https://zqwenn.github.io/ascend-knowledge-hub/#lifecycle/{args.target}/{args.number}",file=sys.stderr)
        print(json.dumps(dict(url=pr["html_url"],state=pr["state"],head=pr["head"]["sha"],
                              base=pr["base"]["ref"],merged_at=pr.get("merged_at"),
                              indexed_version=card["version"] if card else None,
                              **({"hub":tracked_review(args.target,args.number,args.path,pr["head"]["sha"])}
                                 if args.track else {}))))
        return
    if args.mode=="search":
        hits=matches(rows,args.terms)
        for target in REPOS:
            subset=[h for h in hits if h[1]==target]
            print(target,len(subset))
            for hit in subset[:6]:
                print(*hit)
        return
    text=args.candidate.read_text(encoding="utf-8-sig")
    inspect_card(text,args.target,args.path,rows,args.previous)
    if args.trajectory_report:
        report=json.loads(args.trajectory_report.read_bytes())
        check_trajectory(report,text)
        print("Experiment decision:",report["decision"],file=sys.stderr)
    if args.track and (args.mode=="preview" or args.publish):
        track("checked",args.target,text=(args.path,text),previous=args.previous)
    if args.mode=="pr":
        submit(args,text)
    else:
        print(text)


if __name__=="__main__":
    try:
        main()
    except (ValueError,OSError,KeyError,subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
