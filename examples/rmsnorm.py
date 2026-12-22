"""Import run3..6 or rerun the reviewed PR #170 CPU benchmark. No network."""
import argparse
import hashlib
import json
import os
import platform
import random
from pathlib import Path
from statistics import median
from time import perf_counter_ns

os.environ["OPENBLAS_NUM_THREADS"]="1"
import numpy as np

def sha(data):
    return hashlib.sha256(data).hexdigest()


def forward(x,w,mode):
    sq=np.einsum("ij,ij->i",x,x)[:,None]
    rms=np.sqrt(sq/x.shape[1]+1e-5)
    y=x*(1/rms) if mode in ("inverse","reciprocal") else x/rms
    if mode in ("reuse","reciprocal"):
        y*=w
        return y
    return y*w


def record(seed, code, receipt, arms, python, numpy):
    env=dict(python=python,numpy=numpy,device="cpu",threads="1",shape=[1024,4096],
             tail=[17,4097],dtype="fp32",epsilon="1e-5",rtol="1e-5",atol="1e-5")
    return dict(task=sha(b"rmsnorm-cpu-output-reuse-v1"),seed=seed,environment=env,
                code=code,receipt=receipt,trials=31,warmup=8,min_gain=0.05,min_wins=22,arms=arms)


def history(root, seed):
    folder=root/f"run{seed-41}"
    arms=[]
    for name in ("dot","reuse","reciprocal"):
        row=json.loads((folder/(name+".json")).read_bytes())
        p=row["protocol"]
        if (row["arm"]!=name or p["seed"]!=seed or p["shape"]!=[1024,4096] or p["tail"]!=[17,4097]
                or p["code"]!=sha((root/"ablate.py").read_bytes())
                or p["gate"]!=sha((root/"gates/check.py").read_bytes())
                or row["us"]!=median(row["samples"]) or (arms and prior!=p)):
            raise ValueError("historical experiment mismatch")
        prior=p
        arms.append(dict(name=name,**{k:row[k] for k in ("correct","samples","max_abs","tail_max_abs")}))
    return record(seed,p["code"],sha((folder/"state_transitions.jsonl").read_bytes()),arms,p["python"],p["numpy"])


def replay(seed):
    rng=np.random.default_rng(seed)
    order=random.Random(seed)
    arms={k:dict(name=k,samples=[],correct=True) for k in ("dot","inverse","reuse","reciprocal")}
    for shape in ((1024,4096),(17,4097)):
        x=rng.standard_normal(shape,dtype=np.float32)
        w=rng.standard_normal(shape[1],dtype=np.float32)
        x[0]=0
        x[1]*=1e-6
        z=x.astype(np.float64)
        ref=z/np.sqrt(np.mean(z*z,axis=1,keepdims=True)+1e-5)*w
        original=x.copy(),w.copy()
        for name,arm in arms.items():
            y=forward(x,w,name)
            arm["max_abs" if shape[0]==1024 else "tail_max_abs"]=float(np.max(abs(y-ref)))
            arm["correct"] &= bool(y.dtype==np.float32 and np.isfinite(y).all() and
                                    np.allclose(y,ref,rtol=1e-5,atol=1e-5))
            if not np.array_equal(x,original[0]) or not np.array_equal(w,original[1]):
                raise ValueError("input mutation")
        if shape[0]==1024:
            main=x,w
    for i in range(39):
        for name in order.sample(list(arms),len(arms)):
            start=perf_counter_ns()
            forward(*main,name)
            elapsed=(perf_counter_ns()-start)/1000
            if i>=8:
                arms[name]["samples"].append(elapsed)
    del arms["inverse"]  # randomized nuisance arm, outside both registered contrasts
    return record(seed,sha(Path(__file__).read_bytes()),sha(json.dumps(arms).encode()),
                  list(arms.values()),platform.python_version(),np.__version__)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--history",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    rows=[history(args.history,i) for i in range(44,48)] if args.history else [replay(i) for i in range(44,52)]
    with args.out.open("x",encoding="utf8") as out:
        json.dump(rows,out,allow_nan=False)
