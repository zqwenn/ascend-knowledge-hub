"""Private contribution client. Create the key on #space; never put it in arguments."""
import argparse
import getpass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

API="https://szoylewabiewzzkixpea.supabase.co/functions/v1/space/"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def call(key,action,entry=None,content=None):
    if not re.fullmatch("akh1_[a-f0-9]{64}",key):
        raise ValueError("invalid space credential")
    raw=json.dumps(entry or {}).encode()
    mime="application/json"
    if content is not None:
        boundary=secrets.token_hex(20)
        mime="multipart/form-data; boundary="+boundary
        mark=("--"+boundary).encode()
        raw=(mark+b'\r\nContent-Disposition: form-data; name="meta"\r\n\r\n'+raw+b'\r\n'+
             mark+b'\r\nContent-Disposition: form-data; name="file"; filename="data"\r\n'
             b'Content-Type: application/octet-stream\r\n\r\n'+content+b'\r\n'+mark+b'--\r\n')
    request=Request(API+action,data=raw,headers={"Authorization":"Bearer "+key,"Content-Type":mime})
    with build_opener(NoRedirect).open(request,timeout=45) as response:
        return response.read() if action=="read" else json.load(response)


def ref(value):
    ident,rev=value.split("/")
    return dict(asset=ident,revision=int(rev))


def main():
    parser=argparse.ArgumentParser()
    commands=parser.add_subparsers(dest="command",required=True)
    commands.add_parser("list")
    for action in ("read","submit","withdraw"):
        sub=commands.add_parser(action)
        sub.add_argument("version",help="asset-uuid/revision")
        if action=="read":
            sub.add_argument("out",type=Path)
    save=commands.add_parser("save")
    save.add_argument("kind",choices=["case","trace"])
    save.add_argument("repo",choices=["ms","cann","ie"])
    save.add_argument("file",type=Path)
    save.add_argument("--title",required=True)
    save.add_argument("--base",help="asset-uuid/current-revision")
    save.add_argument("--link",help="trace-uuid/revision")
    args=parser.parse_args()
    key=os.environ.get("AKH_SPACE_KEY") or getpass.getpass("Private space key: ")
    if args.command=="save":
        meta=dict(kind=args.kind,repo=args.repo,title=args.title,**(ref(args.base) if args.base else dict(revision=0)))
        if args.link:
            linked=ref(args.link)
            meta.update(linked=linked["asset"],linked_revision=linked["revision"])
        if args.file.stat().st_size>(5242880 if args.kind=="trace" else 262144):
            raise ValueError("file too large")
        result=call(key,"save",meta,args.file.read_bytes())
    elif args.command=="list":
        result=call(key,"list")
    else:
        result=call(key,args.command,ref(args.version))
        if args.command=="read":
            with args.out.open("xb") as f:
                f.write(result)
            print(sha256(result).hexdigest())
            return
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    try:
        main()
    except HTTPError as exc:
        raise SystemExit(f"Space request failed (HTTP {exc.code}). Check key, ownership, size and base version.")
