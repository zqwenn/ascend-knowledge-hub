"""Build, publish and retrieve reviewed, content-addressed trajectory archives."""
import argparse
import io
import json
import os
from pathlib import Path
import re
from urllib.request import Request, urlopen, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
import zipfile

from reproduce import API, PROFILE, check, sha

ROOT=Path(__file__).resolve().parent
BUCKET="akh-reviewed-traces"
STORE=API.split("/functions/")[0]+"/storage/v1/"
MAX=5*1024*1024


def public_url(digest):
    check(re.fullmatch("[0-9a-f]{64}",digest),"invalid digest")
    return STORE+"object/public/"+BUCKET+"/"+digest+".zip"


def build(item, train, regression=None):
    from distill import canonical, distill, RMS
    report,_=distill(train,regression)
    binding={k:item[k] for k in ("repo","num","card","version","path")}
    check(item==dict(**binding,**report),"report mismatch")
    p=report["protocol"]
    env=p["environment"]
    rms=(p["task"]==RMS and p.get("names")==["dot","reuse","reciprocal"] and
         [a["seed"] for a in report["rows"] if a["kind"]=="source"]==[44,45,46,47])
    files={"report.json":canonical(report)}
    for name,folder in [("train",train),("reg",regression)]:
        if not folder:
            continue
        for path in folder.glob("*.json"):
            from capture import load
            files[name+"/"+path.name]=canonical(load(path))
    for name in ("reproduce.py","skills/capture-trajectory/scripts/capture.py","skills/distill-case/scripts/distill.py"):
        files[name]=(ROOT/name).read_bytes().replace(b"\r\n",b"\n")
    if rms:
        check(env["numpy"]=="2.5.5" and env["python"]=="3.12.2","unreviewed environment")
        code=(ROOT/"examples/rmsnorm.py").read_bytes().replace(b"\r\n",b"\n")
        # Original #170 run included a trailing blank CRLF after the last LF.
        if any(r["code"]==sha(code+b"\r\n") for r in report["rows"]):
            code+=b"\r\n"
        files["examples/rmsnorm.py"]=code
        files["requirements.txt"]=b"numpy==2.5.5\n"
    instructions="""先从 Hub 核对整个 ZIP 的 SHA256，再解压到空目录，审阅脚本。
离线复核历史结果使用 python -I reproduce.py verify
压缩包不含原始会话、用户标识或私有工作目录。
"""
    if rms:
        instructions+="""独立复测使用 Python 3.12.2 新虚拟环境。
python -I -m pip install --only-binary=:all: -r requirements.txt
python -I reproduce.py run
审阅 run/return.json。只有明确愿意回传时才执行 python -I reproduce.py submit
回传含报告和本次运行摘要、种子、耗时中位数、胜次、精度通过位。无用户标识。复核后公开。
重复测量用 --out 指定新的目录。结果限 CPU 前向，性能受系统负载影响。
"""
    files["README.txt"]=instructions.encode()
    manifest=dict(schema=1,profile=PROFILE if rms else "verify-only",binding=binding,
                  report=sha(canonical(item)),python=env.get("python"),numpy=env.get("numpy"),
                  files={n:sha(data) for n,data in files.items()})
    files["manifest.json"]=canonical(manifest)
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w") as z:
        for name,data in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(name),data,compress_type=zipfile.ZIP_DEFLATED)
    data=stream.getvalue()
    check(len(data)<=MAX and sum(map(len,files.values()))<=MAX*8,"archive too large")
    return data,manifest


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def storage(path,body=None):
    key=os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    headers={"apikey":key,"Authorization":"Bearer "+key}
    if isinstance(body,dict):
        headers["Content-Type"]="application/json"
        body=json.dumps(body).encode()
    elif body:
        headers["Content-Type"]="application/zip"
        headers["x-upsert"]="false"
    with build_opener(NoRedirect).open(Request(STORE+path,headers=headers,data=body),timeout=30) as res:
        return json.load(res)


def fetch(digest):
    with urlopen(public_url(digest),timeout=30) as res:
        data=res.read(MAX+1)
    check(len(data)<=MAX and sha(data)==digest,"size or digest mismatch")
    return data


def publish(db,data,m):
    uid=sha(data)
    check(db.execute("select 1 from hub.distillations where id=%s",(m["report"],)).fetchone(),"register report first")
    if not any(b["id"]==BUCKET for b in storage("bucket")):
        storage("bucket",dict(id=BUCKET,name=BUCKET,public=True,file_size_limit=MAX,allowed_mime_types=["application/zip"]))
    check(storage("bucket/"+BUCKET)["public"] is True,"unexpected bucket visibility")
    try:
        storage("object/"+BUCKET+"/"+uid+".zip",data)
    except HTTPError as exc:
        if exc.code not in (400,409):
            raise
        if b"duplicate" not in exc.read().lower() and exc.code!=409:
            raise
    check(fetch(uid)==data,"public round trip failed")
    db.execute("""insert into hub.trace_packages(report,sha,bytes,profile,manifest) values(%s,%s,%s,%s,%s)
                  on conflict(sha) do nothing""",(m["report"],uid,len(data),m["profile"],sha(json.dumps(m,sort_keys=True,separators=(",",":")).encode())))
    print(public_url(uid))


def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="action",required=True)
    get=sub.add_parser("download")
    get.add_argument("sha")
    get.add_argument("out",type=Path)
    pack=sub.add_parser("build")
    pack.add_argument("repo")
    pack.add_argument("num",type=int)
    pack.add_argument("path")
    pack.add_argument("candidate",type=Path)
    pack.add_argument("train",type=Path)
    pack.add_argument("--regression",type=Path)
    pack.add_argument("--out",type=Path)
    pack.add_argument("--publish",metavar="REVIEWED_ZIP_SHA256")
    review=sub.add_parser("approve")
    review.add_argument("sha")
    review.add_argument("run",type=Path)
    args=p.parse_args()
    if args.action=="download":
        data=fetch(args.sha)
        with args.out.open("xb") as out:
            out.write(data)
        print("Verified",args.sha)
    elif args.action=="build":
        from register_trajectory import bind,distill
        item=bind(distill(args.train,args.regression)[0],args.repo,args.num,args.path,args.candidate.read_text(encoding="utf-8-sig"))
        data,m=build(item,args.train,args.regression)
        print(m["report"],m["profile"],len(data),sha(data))
        if args.out:
            with args.out.open("xb") as out:
                out.write(data)
        if args.publish:
            import psycopg
            check(sha(data)==args.publish,"unreviewed changes")
            with psycopg.connect() as db:
                publish(db,data,m)
    else:
        approve(args.sha,args.run)


def approve(package,folder):
    import psycopg
    from reproduce import result_payload
    from register_trajectory import distill
    from capture import validate
    from distill import protocol
    raw=json.loads((folder/"samples.json").read_bytes())
    with zipfile.ZipFile(io.BytesIO(fetch(package))) as archive:
        manifest=archive.read("manifest.json")
        m=json.loads(manifest)
        cfg=json.loads(archive.read("report.json"))["protocol"]
        check(m["profile"]==PROFILE,"wrong profile")
        for d in raw:
            validate(d)
            check(protocol(d)==cfg and d["code"]==m["files"]["examples/rmsnorm.py"],"protocol mismatch")
        check(not {d["receipt"] for d in raw}.intersection(
            r["receipt"] for r in json.loads(archive.read("report.json"))["rows"]),"archived samples")
    payload=result_payload(m["report"],raw)
    payload["manifest"]=sha(manifest)
    check(payload==json.loads((folder/"return.json").read_bytes()),"return mismatch")
    with psycopg.connect() as db:
        row=db.execute("""update hub.reproductions set reviewed=coalesce(reviewed,now())
           where run=%s and package=%s and results=%s::jsonb returning decision""",
           (payload["run"],package,json.dumps(payload["results"]))).fetchone()
        check(row,"no matching submission")
        print("Reviewed",payload["run"],row[0])


if __name__=="__main__":
    main()
