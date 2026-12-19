"""Build the public metadata index exclusively from committed upstream blobs."""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import urllib.request

import yaml

ROOT = Path(__file__).resolve().parent / "site/data"
PUBLIC = "https://zqwenn.github.io/ascend-knowledge-hub/data/"
SOURCES = {
    "ms": ("MindSpeed-Agent", "https://gitcode.com/Ascend/MindSpeed-Agent", "knowledge/cases", "LICENSE"),
    "cann": ("CANNBot Knowledge", "https://gitcode.com/cann/cannbot-knowledge", "knowledge", "LICENSE"),
    "ie": ("MindIE Agent", "https://github.com/mindie-agent/mindie-agent", "corpora/nodes", "corpora/LICENSE"),
}
HEADER = re.compile(rb"\A(?:\xef\xbb\xbf)?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", re.S)


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args], timeout=150).decode().strip()


def lines(value):
    return [str(x)[:100] for x in (value or [])[:12]] if isinstance(value, list) else []


def parse(key, path, raw):
    header = HEADER.match(raw)
    if not header:
        raise ValueError("no frontmatter")
    m = yaml.load(header[1], Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    kind = m["category" if key == "ie" else "type"]
    title = " ".join(m["title"].split())
    if not title or not isinstance(kind, str):
        raise ValueError("invalid card")
    cond = m.get("conditions") or {}
    chips = lines(m.get("platforms")) + lines(cond.get("chips")) + lines(cond.get("hardware")) + lines(cond.get("platforms"))
    level = m.get("tier") if key == "ie" else (m.get("x-mindspeed-case") or {}).get("scope_level")
    case = kind == "Case Study" or (key == "cann" and "/cases/" in path)
    sources = m.get("sources") or []
    cited = any(isinstance(s, dict) and bool(s.get("resource")) for s in sources)
    if key == "ie":
        if m.get("schema") != "mindie-graded-unit/1" or not isinstance(m.get("id"), str) or not m["id"].strip():
            raise ValueError("invalid MindIE unit")
        cited = bool((m.get("provenance") or {}).get("evidence_refs"))
    return {"ref": cited, "p": path, "t": title[:240], "k": kind, "s": m.get("status") or "",
            "c": case, "l": level or "", "h": chips,
            "e": m.get("evidence_strength") or "", "i": str(m.get("id") or "")}


def changes(before, after):
    """Compare only the published index, never card bodies."""
    left = {r["p"]: r for r in before}
    right = {r["p"]: r for r in after}
    return {"added": len(right.keys() - left.keys()), "removed": len(left.keys() - right.keys()),
            "updated": sum(left[p] != right[p] for p in left.keys() & right.keys())}


def scan(key, repo, ref):
    name, url, folder, license_path = SOURCES[key]
    sha = git(repo, "rev-parse", ref)
    date = git(repo, "show", "-s", "--format=%cI", sha)
    rows, skipped, ids = [], [], set()
    with subprocess.Popen(["git", "-C", str(repo), "archive", sha, folder], stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
            for entry in archive:
                path = entry.name
                if not entry.isfile() or not path.endswith(".md") or Path(path).name.lower() in ("index.md", "_template.md", "readme.md"):
                    continue
                try:
                    raw = archive.extractfile(entry).read()
                    row = parse(key, path, raw[:524288])
                    identity = path if key == "cann" else row["i"]
                    if not identity:
                        raise ValueError("missing card identity")
                    row["uid"] = hashlib.sha256((key + ":" + identity).encode()).hexdigest()
                    row["version"] = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
                    if key == "ie":
                        if row["i"] in ids:
                            raise ValueError("duplicate MindIE id")
                        ids.add(row["i"])
                    rows.append(row)
                except (ValueError, AttributeError, KeyError, TypeError, yaml.YAMLError) as exc:
                    skipped.append(path)
                    print("skipped", path, type(exc).__name__, flush=True)
        if proc.wait():
            raise RuntimeError("git archive failed")
    if not rows or len(skipped) > max(3, len(rows) * .02):
        raise ValueError("no valid cards or schema drift")
    rows.sort(key=lambda r: (not r["c"], r["p"]))
    data = json.dumps(rows, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    info = {"format": 2, "key": key, "name": name, "url": url, "folder": folder, "sha": sha, "date": date,
            "total": len(rows), "cases": sum(r["c"] for r in rows), "skipped": skipped,
            "types": dict(collections.Counter(r["k"] for r in rows)), "digest": hashlib.sha256(data).hexdigest()}
    if key == "ie":
        info["domains"] = dict(collections.Counter(r["p"].split("/")[2] for r in rows))
        info["levels"] = dict(collections.Counter(r["l"] for r in rows))
        evidence = git(repo, "ls-tree", "-r", "--name-only", sha, "--", "corpora/evidence")
        info["evidence_files"] = sum(path.endswith(".json") for path in evidence.splitlines())
    license_text = git(repo, "show", sha + ":" + license_path)
    (ROOT / (key + ".json")).write_bytes(data)
    (ROOT / (key + ".txt")).write_text(license_text + "\n", encoding="utf8")
    return info


def fetch(name):
    with urllib.request.urlopen(PUBLIC + name, timeout=20) as resp:
        return resp.read(30000000)


def compatible(key, record):
    return record.get("format") == 2 and (record.get("url"), record.get("folder")) == SOURCES[key][1:3]


def restore(key, old):
    """Recover the last deployed per-source snapshot when an upstream is unavailable."""
    last = next(x for x in json.loads(fetch("manifest.json"))["sources"] if x["key"] == key)
    if not compatible(key, last):
        raise ValueError("snapshot scope changed")
    if old and (last["sha"] == old["sha"] or last["date"] < old["date"]):
        return old
    data = fetch(key + ".json")
    license_data = fetch(key + ".txt")
    if hashlib.sha256(data).hexdigest() != last["digest"]:
        raise ValueError("invalid snapshot")
    (ROOT / (key + ".json")).write_bytes(data)
    (ROOT / (key + ".txt")).write_bytes(license_data)
    return last


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", type=Path, help="read FETCH_HEAD of the three sibling clones")
    args = parser.parse_args()
    manifest = ROOT / "manifest.json"
    ROOT.mkdir(parents=True, exist_ok=True)
    old = {r["key"]: r for r in json.loads(manifest.read_bytes())["sources"]} if manifest.exists() else {}
    old = {key: r for key, r in old.items() if key in SOURCES and compatible(key, r)}
    result = []
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    for key, (_, url, folder, _) in SOURCES.items():
        try:
            with tempfile.TemporaryDirectory() as temp:
                if args.local:
                    info = scan(key, args.local / url.split("/")[-1], "FETCH_HEAD")
                else:
                    head = git(temp, "ls-remote", url + ".git", "HEAD").split()[0]
                    if key not in old:
                        try:
                            old[key] = restore(key, None)
                        except Exception:
                            pass
                    if old.get(key, {}).get("sha") == head:
                        info = old[key]
                    else:
                        git(temp, "init", "-q")
                        git(temp, "fetch", "--quiet", "--depth=1", url + ".git", "HEAD")
                        previous = json.loads((ROOT / (key + ".json")).read_bytes()) if key in old else None
                        info = scan(key, temp, "FETCH_HEAD")
                        if previous is not None:
                            info["delta"] = changes(previous, json.loads((ROOT / (key + ".json")).read_bytes()))
                            info["prior"] = old[key]["sha"]
                info["ok"] = True
                info["checked"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        except Exception as exc:
            if args.local:
                raise
            print(f"::warning::{key} remote unavailable ({type(exc).__name__})")
            info = old.get(key)
            try:
                info = restore(key, info)
            except Exception as fallback_error:
                if not info:
                    print(f"::error::{key} no usable index ({type(fallback_error).__name__})")
                    continue
            info["ok"] = False
        result.append(info)
        print(key, info["sha"], info["total"], info["cases"], info["types"], flush=True)
    if len(result) != len(SOURCES):
        raise SystemExit("Incomplete index. Keep previous deployment.")
    manifest.write_text(json.dumps({"sources": result}, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()

