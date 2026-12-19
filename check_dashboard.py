"""Test opt-in and page navigation without sending events to Supabase."""
import json
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

site = Path(__file__).resolve().parent / "site"
with ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(site))) as server, sync_playwright() as pw:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page()
    errors, events = [], []
    page.on("pageerror",lambda err: errors.append(str(err)))
    def intercept(route):
        req = route.request
        data = []
        if req.method=="POST":
            events.extend(json.loads(req.post_data)["events"])
        if req.url.endswith("overview"):
            data = {"active":{"1":6,"7":7,"30":10},"trend":[dict(day="2026-12-19",repo="ms",hits=10)]}
        route.fulfill(json=dict(at="2026-12-19T00:00:00Z",data=data),headers={"Access-Control-Allow-Origin":"*"})
    page.route("https://**/*",intercept)
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    entry=page.locator(".entry button").first
    entry.click()
    page.click("#close")
    assert not events and not page.evaluate("localStorage.length")
    page.click('nav a[href="#usage"]')
    page.wait_for_selector(".kpi")
    page.check("#optin")
    page.click('nav a[href="#index"]')
    entry.click()
    page.click("#take")
    page.select_option('[aria-label="报告验证结果"]',"verified")
    page.select_option("#rate","helpful")
    page.wait_for_timeout(250)
    assert sorted(e["kind"] for e in events)==["adopted","feedback","opened","verified"], events
    assert len({e["session"] for e in events})==1
    page.click("#versionStats")
    page.wait_for_selector("#rsi article p")
    page.click('nav a[href="#usage"]')
    page.uncheck("#optin")
    page.set_viewport_size({"width":390,"height":844})
    page.wait_for_timeout(400)
    assert page.evaluate("document.body.scrollWidth")<=390
    assert not page.evaluate("localStorage.length")
    assert not errors, errors
    browser.close()
    server.shutdown()
