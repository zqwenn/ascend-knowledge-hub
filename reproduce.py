"""Standalone offline verifier and explicit opt-in return client for a reviewed AKH archive."""
import argparse
import hashlib
import json
import platform
from pathlib import Path
import subprocess
import sys
import urllib.request
from statistics import median

ROOT=Path(__file__).resolve().parent
API="https://szoylewabiewzzkixpea.supabase.co/functions/v1/usage/v1/"
PROFILE="rmsnorm-cpu-v1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(ok,message):
    if not ok:
        raise ValueError(message)


def verify():
    m=json.loads((ROOT/"manifest.json").read_bytes())
    for path,expected in m["files"].items():
        f=(ROOT/path).resolve()
        check(f.is_relative_to(ROOT) and sha(f.read_bytes())==expected,"file digest mismatch")
    sys.path.insert(0,str(ROOT/"skills/distill-case/scripts"))
    from distill import distill, canonical
    report,_=distill(ROOT/"train",ROOT/"reg" if (ROOT/"reg").exists() else None)
    check(report==json.loads((ROOT/"report.json").read_bytes()),"report mismatch")
    check(sha(canonical(dict(**m["binding"],**report)))==m["report"],"card binding mismatch")
    print("Verified",m["report"],len(report["rows"]),"archived traces",report["decision"])
    return m


def summarize(data):
    rows=[]
    for seed,d in enumerate(sorted(data,key=lambda d:d["seed"]),44):
        check(d["seed"]==seed and d["trials"]==31 and d["min_gain"]==.05 and d["min_wins"]==22,"protocol mismatch")
        arms=d["arms"]
        check([a["name"] for a in arms]==["dot","reuse","reciprocal"],"unexpected methods")
        samples=[a["samples"] for a in arms]
        check(all(len(s)==31 and all(type(v) in (int,float) and 0<v<1e9 for v in s) for s in samples),"invalid timing")
        wins=[sum(x>y for x,y in zip(a,b)) for a,b in zip(samples,samples[1:])]
        check(all(type(a["correct"])==bool for a in arms),"missing precision")
        rows.append([seed,*[median(s) for s in samples],*wins,sum(1<<i for i,a in enumerate(arms) if a["correct"])])
    check(len(rows)==8,"expected seeds 44..51")
    return rows


def result_payload(report,data):
    return dict(report=report,run=sha(json.dumps(data,sort_keys=True,allow_nan=False).encode()),results=summarize(data))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["verify","run","submit"])
    parser.add_argument("--out",type=Path,default=Path("run"))
    args=parser.parse_args()
    m=verify()
    if args.mode=="verify":
        return
    check(m["profile"]==PROFILE,"archive supports evidence verification only")
    out=args.out.resolve()
    if args.mode=="run":
        import numpy
        check(numpy.__version__==m["numpy"] and platform.python_version()==m["python"],"match pinned Python and NumPy first")
        out.mkdir(parents=True,exist_ok=False)
        subprocess.run([sys.executable,"-I",str(ROOT/"examples/rmsnorm.py"),str(out/"samples.json")],check=True,timeout=900)
    data=json.loads((out/"samples.json").read_bytes())
    from distill import protocol
    cfg=json.loads((ROOT/"report.json").read_bytes())["protocol"]
    check(all(protocol(d)==cfg and d["code"]==m["files"]["examples/rmsnorm.py"] for d in data),"incompatible evidence")
    payload=result_payload(m["report"],data)
    payload["manifest"]=sha((ROOT/"manifest.json").read_bytes())
    if args.mode=="run":
        from capture import capture
        from distill import distill
        for d in data:
            capture(d,out/"captures")
        report,_=distill(ROOT/"train",out/"captures")
        (out/"assessment.json").write_text(json.dumps(report,indent=2),encoding="utf8")
        (out/"return.json").write_text(json.dumps(payload,indent=2),encoding="utf8")
        print("Local decision",report["decision"],"By contrast:",[sum(x["comparisons"][i]["passed"] for x in report["rows"] if x["kind"]!="source") for i in range(2)])
        print("Review return.json before explicit submission. Nothing sent.")
    else:
        check(json.loads((out/"return.json").read_bytes())==payload,"result changed")
        req=urllib.request.Request(API+"reproductions",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=25) as response:
            print(response.read().decode())


if __name__=="__main__":
    main()
