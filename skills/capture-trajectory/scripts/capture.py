"""Capture an ordered, paired experiment. Never executes input or uploads files."""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from statistics import median


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def exact(d, fields):
    require(type(d) is dict and set(d) == set(fields.split()), "unexpected or missing fields")


def validate(d):
    checklist="steps" in d
    exact(d, "task seed environment code receipt "+("steps" if checklist else "trials warmup min_gain min_wins arms"))
    for k in ("task", "code", "receipt"):
        require(re.fullmatch("[0-9a-f]{64}", d[k]), "expected SHA256")
    require(type(d["seed"]) is int and 0<=d["seed"]<=2147483647,"bad input identifier")
    for k in (() if checklist else ("trials", "warmup", "min_wins")):
        require(type(d[k]) is int and 0 <= d[k] <= 2147483647, "invalid count")
    env = d["environment"]
    require(type(env) is dict and env and len(env) <= 24, "environment required")
    for key, value in env.items():
        require(key in {"python","numpy","cann","torch","device","dtype","shape","tail","compiler","driver","rtol","atol","epsilon","threads"}, "unknown environment key")
        if key in ("shape","tail"):
            require(type(value) is list and 1 <= len(value) <= 12 and
                    all(type(x) is int and 0 < x <= 2**31 for x in value), "bad shape")
        else:
            require(isinstance(value,str) and re.fullmatch(r"[a-zA-Z0-9.+_-]{1,32}",value), "bad environment value")
    if checklist:
        steps=d["steps"]
        require(type(steps) is list and 1<=len(steps)<=100 and steps[-1]["action"]=="verify","final check required")
        for s in steps:
            exact(s,"action outcome artifact")
            require(s["action"] in ("retrieve","inspect","setup","build","patch","run","verify","rollback"),"unknown action")
            require(s["outcome"] in ("pass","fail","inconclusive"),"unknown outcome")
            require(re.fullmatch("[0-9a-f]{64}",s["artifact"]),"artifact digest required")
        return digest(canonical(d))
    n=d["trials"]
    require(3<=n<=10000 and n/2<d["min_wins"]<=n,"invalid paired gate")
    require(finite(d["min_gain"]) and 0<=d["min_gain"]<1,"invalid gain")
    arms = d["arms"]
    require(isinstance(arms,list) and 2 <= len(arms) <= 16, "need baseline and candidate")
    seen = set()
    for a in arms:
        exact(a,"name correct samples max_abs tail_max_abs")
        require(re.fullmatch("[a-z][a-z0-9_]{0,31}",a["name"]) and a["name"] not in seen, "invalid variant")
        seen.add(a["name"])
        require(type(a["correct"]) is bool, "verification result required")
        require(all(finite(a[k]) and a[k]>=0 for k in ("max_abs","tail_max_abs")), "invalid error")
        require(type(a["samples"]) is list and len(a["samples"]) == n and
                all(finite(x) and x>0 for x in a["samples"]), "invalid timings")
    return digest(canonical(d))


def capture(d, folder):
    uid = validate(d)
    folder.mkdir(parents=True,exist_ok=True)
    path = folder / (uid+".json")
    data = canonical(d)
    if path.exists():
        require(path.read_bytes()==data, "modified capture")
    else:
        with path.open("xb") as out:
            out.write(data)
    return path


def load(path):
    d = json.loads(path.read_bytes())
    require(path.stem == validate(d), "capture digest mismatch")
    return d


def compare(d, old, new):
    a,b = d["arms"][old],d["arms"][new]
    x,y = median(a["samples"]),median(b["samples"])
    wins = sum(j<i for i,j in zip(a["samples"],b["samples"],strict=True))
    passed = a["correct"] and b["correct"] and y <= x*(1-d["min_gain"]) and wins >= d["min_wins"]
    reason = ("baseline" if not a["correct"] else "precision" if not b["correct"] else
              "accepted" if passed else "latency" if y > x*(1-d["min_gain"]) else "wins")
    return dict(before=x,after=y,wins=wins,gain=1-y/x,passed=passed,reason=reason)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("input",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    for obj in json.loads(args.input.read_bytes()):
        print(capture(obj,args.output))
