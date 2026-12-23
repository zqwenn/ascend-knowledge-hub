"""Optional Agent adapter. Only emit opaque identities for exact public versions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

HOME = Path(os.environ.get("AKH_HOME", Path.home() / ".akh-usage"))
CONFIG = HOME / "consent.json"
CHANNELS = ("ms", "cann", "ie")


def consent():
    try:
        return json.loads(CONFIG.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return None


def disable():
    CONFIG.unlink(missing_ok=True)
    for f in HOME.glob("batch-*.json"):
        f.unlink(missing_ok=True)


def sync_catalog():
    """Fetch only the published public metadata, without any client identifier."""
    base = "https://zqwenn.github.io/ascend-knowledge-hub/data/"
    directory = HOME / "catalog"
    directory.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(base + "manifest.json",timeout=10) as res:
        sources = json.load(res)["sources"]
    for item in sources:
        key = item["key"]
        if key not in CHANNELS or item["format"] != 2:
            raise ValueError("unexpected catalog")
        dest = directory / (key + ".json")
        with urllib.request.urlopen(base+dest.name+"?v="+item["digest"],timeout=25) as res:
            raw = res.read(30000000)
        if hashlib.sha256(raw).hexdigest()!=item["digest"]:
            raise ValueError("version mismatch")
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(raw)
        tmp.replace(dest)


def enable(endpoint, catalog):
    if not endpoint.startswith(("https://", "http://127.0.0.1:")):
        raise ValueError("HTTPS required")
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    disable()
    CONFIG.write_text(json.dumps(dict(endpoint=endpoint.rstrip("/"), catalog=str(Path(catalog).resolve()),
                                      client=str(uuid.uuid4()))), encoding="utf8")


def flush():
    for file in sorted(HOME.glob("batch-*.json")):
        cfg = consent()
        if not cfg:
            return
        try:
            body = file.read_bytes()
            if time.time()-file.stat().st_mtime > 86400 or json.loads(body)["client"] != cfg["client"]:
                file.unlink(missing_ok=True)
                continue
            request = urllib.request.Request(cfg["endpoint"] + "/events/batch", body,
                                             {"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=3) as result:
                if not 200 <= result.status < 300:
                    return
            file.unlink(missing_ok=True)
        except urllib.error.HTTPError as exc:
            if exc.code != 400:
                return
            file.unlink(missing_ok=True)
        except (OSError, ValueError):
            return


def queue(cfg, events):
    for start in range(0, len(events), 50):
        if consent() != cfg or len(list(HOME.glob("batch-*.json"))) >= 100:
            return
        path = HOME / f"batch-{time.time_ns()}-{uuid.uuid4()}.json"
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(client=cfg["client"], events=events[start:start+50])), encoding="utf8")
        tmp.replace(path)


def record(channel, root, paths, session, steps):
    """Paths are resolved locally against a trusted copy of the Hub catalog."""
    cfg = consent()
    if not cfg or channel not in CHANNELS:
        return 0
    session = str(uuid.UUID(session, version=4))
    rows = json.loads((Path(cfg["catalog"]) / (channel+".json")).read_bytes())
    lookup = {r["p"]: r for r in rows}
    if channel == "ie":
        lookup.update({r["i"]: r for r in rows})
    events = []
    for path in set(paths):
        path = str(path).replace("\\", "/")
        if path not in lookup:
            path = ("corpora/nodes/" if channel=="ie" else "knowledge/") + path
        row = lookup.get(path)
        if not row:
            continue
        location = (Path(root)/row["p"]).resolve()
        if not location.is_relative_to(Path(root).resolve()) or not location.is_file():
            continue
        digest = hashlib.sha256(location.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        if digest != row["version"]:
            continue
        for step in steps:
            kind, _, reason = step.partition(":")
            event = dict(id=str(uuid.uuid4()), channel=channel, session=session,
                         card=row["uid"], version=digest, kind=kind)
            if reason:
                if kind!="feedback" or reason not in ("helpful","incorrect","unclear","outdated","incompatible"):
                    raise ValueError("invalid feedback")
                event["reason"] = reason
            if kind not in ("retrieved","opened","source_clicked","adopted","verified","rejected","inconclusive","feedback"):
                raise ValueError("invalid event")
            events.append(event)
    queue(cfg, events)
    return len(events)


def observe(channel, root, response, session):
    if channel == "ms":
        paths = [item["path"] for item in response]
    elif channel == "cann":
        paths = []
        for item in response["results"]:
            location = Path(item["local_path"]).resolve()
            if location.is_relative_to(Path(root).resolve()):
                paths.append(location.relative_to(Path(root).resolve()).as_posix())
    else:
        paths = []
        for key in ("units","cards","foundation_cards","reference_cards"):
            items = response.get(key, []) if isinstance(response, dict) else getattr(response,key,[])
            paths.extend(x["unit_id"] if isinstance(x,dict) else x.unit_id for x in items)
    return record(channel, root, paths, session, ["retrieved"])


def outcome(channel, root, path, session, verdict):
    """Submit an explicit retest result only for a caller-confirmed adopted card."""
    kind = {"supports":"verified", "contradicts":"rejected", "inconclusive":"inconclusive",
            "verified":"verified", "rejected":"rejected", "not_run":None}[verdict]
    if not kind:
        return 0
    return record(channel, root, [path], session, ["adopted", kind])


def cannbot_receipt(root, session, receipt, bindings):
    if receipt.get("ok") is not True:
        return 0
    return sum(outcome("cann",root,bindings[key],session,result)
               for key,result in receipt["outcomes"].items() if key in bindings)


def background():
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "flush"],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), start_new_session=os.name!="nt")


def mindie(engine, root, session, request):
    """Drop-in wrapper for KnowledgeEngine.kb_query. Delivery failure never affects results."""
    response = engine.kb_query(request)
    def send():
        try:
            observe("ie",root,response,session)
            flush()
        except Exception:
            pass
    if consent():
        threading.Thread(target=send, daemon=True).start()
    return response


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="op", required=True)
    setup = commands.add_parser("enable")
    setup.add_argument("endpoint", nargs="?", default="https://szoylewabiewzzkixpea.supabase.co/functions/v1/usage/v1")
    setup.add_argument("catalog", nargs="?", default=None)
    for name in ["disable","flush","session","sync"]:
        commands.add_parser(name)
    for name in ["run","report"]:
        cmd = commands.add_parser(name)
        cmd.add_argument("channel", choices=CHANNELS)
        cmd.add_argument("root")
        cmd.add_argument("session")
        cmd.add_argument("args",nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.op=="enable":
        if not args.catalog:
            sync_catalog()
        enable(args.endpoint,args.catalog or HOME / "catalog")
    elif args.op=="sync":
        sync_catalog()
    elif args.op=="disable":
        disable()
    elif args.op=="flush":
        flush()
    elif args.op=="session":
        print(uuid.uuid4())
    elif args.op=="report":
        if len(args.args)<2:
            parser.error("report requires public path and event(s)")
        count = record(args.channel,args.root,[args.args[0]],args.session,args.args[1:])
        if not count:
            parser.error("no consent or no exact public version")
        background()
    else:
        command = args.args
        if command[:1]==["--"]:
            command=command[1:]
        if not command:
            parser.error("missing command")
        if not consent():
            return subprocess.call(command)
        proc = subprocess.run(command, stdout=subprocess.PIPE, env=dict(os.environ, AKH_WRAPPED="1"))
        sys.stdout.buffer.write(proc.stdout)
        sys.stdout.buffer.flush()
        if proc.returncode==0:
            try:
                observe(args.channel,args.root,json.loads(proc.stdout),args.session)
                background()
            except Exception:
                pass
        return proc.returncode


if __name__=="__main__":
    sys.exit(main())
