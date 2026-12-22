"""Group compatible paired experiments and derive an evidence-backed contribution."""
import argparse
import json
import sys
from pathlib import Path
from statistics import median

SKILLS=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(SKILLS/"capture-trajectory/scripts"))
from capture import canonical, compare, digest, load, require

RMS=digest(b"rmsnorm-cpu-output-reuse-v1")


def batch(folder):
    data=sorted((load(p) for p in folder.glob("*.json")),key=lambda d:d["seed"])
    require(data and len(data)<=128,"need 1..128 captures")
    require(len({d["seed"] for d in data})==len(data),"duplicate seed within cohort")
    require(len({d["code"] for d in data})==1,"mixed implementations in cohort")
    return data


def protocol(d):
    if "steps" in d:
        return dict(task=d["task"],environment=d["environment"],mode="steps",names=["任务","验收"])
    return dict(**{k:d[k] for k in ("environment","task","trials","warmup","min_gain","min_wins")},
                names=[a["name"] for a in d["arms"]])


def source(d):
    seed=d["seed"]
    env=d["environment"]
    result=dict(seed=seed,**{k:env[k] for k in ("python","numpy","shape","tail") if k in env})
    for a in d.get("arms",[]):
        result[a["name"]]=dict(us=median(a["samples"]),**{k:a[k] for k in ("max_abs","tail_max_abs","samples")})
    rms=d["task"]==RMS and "arms" in d
    return dict(id=f"seed-{seed}",text=json.dumps(result if rms else d),
                resource="urn:sha256:"+d["receipt"],
                run_id=("rmsnorm-cpu-" if rms else "paired-")+str(seed),
                locator=(f"seed {seed}，31 轮中位数和逐轮配对胜次，卡内转录，原始日志未公开" if rms
                         else f"input {seed}, {len(d['steps'])} steps" if 'steps' in d else f"seed {seed}, {d['trials']} paired trials"))


def distill(train, regression=None):
    base=batch(train)
    test=batch(regression) if regression else []
    cfg=protocol(base[0])
    require(all(protocol(d)==cfg for d in base+test),"incompatible task, environment, variants or gates")
    if cfg["task"]==RMS and "mode" not in cfg:
        require(cfg["names"]==["dot","reuse","reciprocal"] and cfg["trials"]==31 and
                cfg["min_gain"]==.05 and cfg["min_wins"]==22,"wrong RMSNorm protocol")
    require(len({d["receipt"] for d in base+test})==len(base+test),"reused evidence")
    known={d["seed"] for d in base}
    rows=[]
    for i,d in enumerate(base+test):
        kind="source" if i<len(base) else "repeat" if d["seed"] in known else "holdout"
        if "steps" in d:
            outcome=d["steps"][-1]["outcome"]
            sequence=[dict(action=s["action"],outcome=s["outcome"]) for s in d["steps"]]
            rows.append(dict(kind=kind,seed=d["seed"],uid=digest(canonical(d)),receipt=d["receipt"],code=d["code"],
                             errors=[],comparisons=[dict(steps=sequence,passed=outcome=="pass",reason=outcome)]))
            continue
        rows.append(dict(kind=kind,seed=d["seed"],uid=digest(canonical(d)),receipt=d["receipt"],code=d["code"],
                         errors=[max(a["max_abs"],a["tail_max_abs"]) for a in d["arms"]],
                         comparisons=[compare(d,j-1,j) for j in range(1,len(d["arms"]))]))
    accepted=sum(row["comparisons"][0]["passed"] for row in rows[:len(base)])
    if any(r["comparisons"][0]["reason"]=="inconclusive" for r in rows):
        decision="more_tests"
    elif not accepted:
        decision="counterexample"
    elif accepted<len(base):
        decision="scope"
    elif not test:
        decision="candidate"
    elif not all(r["comparisons"][0]["passed"] for r in rows[len(base):]):
        decision="revise"
    elif not known.issubset({d["seed"] for d in test}) or not any(r["kind"]=="holdout" for r in rows):
        decision="more_tests"
    else:
        decision="supported"
    report=dict(protocol=cfg,decision=decision,rows=rows)
    return report,dict(sources=[source(d) for d in base])


def summary(report):
    p=report["protocol"]
    if p.get("mode")=="steps":
        lines=["# 任务验收",f"建议 {report['decision']}"]
        for row in report["rows"]:
            sequence=row["comparisons"][0]["steps"]
            lines.append(f"- {row['kind']} {row['seed']}　"+" → ".join(s["action"]+" "+s["outcome"] for s in sequence))
        return "\n".join(lines)
    lines=["# "+" → ".join(p["names"][:2]),"",f"建议 {report['decision']}",
           f"条件 {json.dumps(p['environment'])}",
           f"精度通过，中位耗时下降至少 {p['min_gain']:.1%}，胜次至少 {p['min_wins']}/{p['trials']}。",
           "", "| 集合 | seed | 方案 | 中位耗时 μs | 降幅 | 胜次 | 结论 |","|---|---|---|---|---|---|---|"]
    for r in report["rows"]:
        for i,c in enumerate(r["comparisons"]):
            lines.append(f"| {r['kind']} | {r['seed']} | {p['names'][i]} → {p['names'][i+1]} | "
                         f"{c['before']:.2f} → {c['after']:.2f} | {c['gain']:.2%} | {c['wins']} | {c['reason']} |")
    lines+=["","失败样本限定适用范围。相邻对照独立判定，禁止用次要对照替换主结论。"]
    return "\n".join(lines)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("train",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--regression",type=Path)
    args=parser.parse_args()
    report,evidence=distill(args.train,args.regression)
    args.out.mkdir(parents=True,exist_ok=False)
    for name,obj in (("report",report),("evidence",evidence)):
        (args.out/(name+".json")).write_text(json.dumps(obj,ensure_ascii=False),encoding="utf8")
    (args.out/"findings.md").write_text(summary(report),encoding="utf8")
    print(summary(report))
