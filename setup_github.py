"""One-time GitHub App manifest handshake for the Hub owner. No tokens in logs."""
from http.server import HTTPServer,BaseHTTPRequestHandler
import argparse
import html
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import time
from urllib.parse import parse_qs,urlsplit
from urllib.request import Request,urlopen

HUB="https://zqwenn.github.io/ascend-knowledge-hub/"
PROJECT="szoylewabiewzzkixpea"
OWNER=57853132
STATE=secrets.token_urlsafe(32)


def configure(cli,client,secret):
    if not all(isinstance(v,str) and re.fullmatch("[a-zA-Z0-9_.-]{10,160}",v) for v in (client,secret)):
        raise ValueError("invalid OAuth client")
    with tempfile.TemporaryDirectory() as tmp:
        env=Path(tmp)/"auth.env"
        with env.open('x',encoding='ascii') as f:
            f.write(f"AKH_GITHUB_CLIENT_ID={client}\nAKH_GITHUB_CLIENT_SECRET={secret}\n")
        subprocess.run([cli,"secrets","set","--remote="+PROJECT,"--env-file",str(env)],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=90,check=True)


class Setup(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def page(self,text,status=200):
        data=('<!doctype html><meta charset="utf-8"><title>Ascend Knowledge Hub</title>'
              '<main style="max-width:620px;margin:12vh auto;font:18px/1.7 system-ui">'
              '<h1>Ascend Knowledge Hub</h1>'+text+'</main>').encode()
        self.send_response(status)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        addr="127.0.0.1:"+str(self.server.server_port)
        if self.headers.get("Host")!=addr:
            return self.page("Invalid host",403)
        u=urlsplit(self.path)
        if u.path=="/":
            manifest=dict(name="Ascend Knowledge Hub Login",url=HUB,public=True,
                description="Sign in to Ascend Knowledge Hub with your GitHub account.",
                redirect_url="http://"+addr+"/finish",callback_urls=[HUB],
                hook_attributes={"active":False,"url":HUB},default_permissions={},default_events=[])
            return self.page('<p>请使用 zqwenn 注册 GitHub 登录应用。不请求仓库内容、写入或邮箱权限。无需安装到任何仓库。</p>'
               '<p>完成后将自动配置 Supabase Edge Secrets。无需复制或发送密钥。</p>'
               '<form method="post" action="https://github.com/settings/apps/new?state='+STATE+'">'
               '<input type="hidden" name="manifest" value="'+html.escape(json.dumps(manifest))+'">'
               '<button style="padding:14px;font:inherit">在 GitHub 注册登录应用</button></form>')
        if u.path!="/finish":
            return self.page("Not found",404)
        q=parse_qs(u.query)
        code=q.get("code",[""])[0]
        if not secrets.compare_digest(q.get("state",[""])[0],STATE) or not re.fullmatch("[a-zA-Z0-9_-]{10,256}",code):
            return self.page("Invalid state or code",403)
        try:
            req=Request("https://api.github.com/app-manifests/"+code+"/conversions",data=b"",
                        headers={"Accept":"application/vnd.github+json","User-Agent":"Ascend-Knowledge-Hub"})
            with urlopen(req,timeout=25) as r:
                app=json.load(r)
            if app["owner"]["id"]!=OWNER:
                return self.page("Only zqwenn may configure this Hub.",403)
            print("GitHub App registered for zqwenn",app["id"],flush=True)
            configure(self.server.cli,app["client_id"],app["client_secret"])
        except Exception as exc:
            print("Setup error",type(exc).__name__,flush=True)
            return self.page("配置未完成，请检查应用设置。无需向聊天发送密钥。",502)
        self.server.done=True
        print("Configured OAuth client",flush=True)
        self.page('<p>已配置 GitHub 登录。</p><a href="'+HUB+'#space">打开我的贡献</a>')


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--cli",default="supabase")
    p.add_argument("--port",type=int,default=18764)
    p.add_argument("--existing",action="store_true")
    args=p.parse_args()
    if args.existing:
        import getpass
        configure(args.cli,input("Client ID: ").strip(),getpass.getpass("Client secret: ").strip())
    else:
        with HTTPServer(("127.0.0.1",args.port),Setup) as server:
            server.done=False
            server.cli=args.cli
            server.timeout=4
            end=time.monotonic()+3600
            print(f"http://127.0.0.1:{server.server_port}/",flush=True)
            while not server.done and time.monotonic()<end:
                server.handle_request()
