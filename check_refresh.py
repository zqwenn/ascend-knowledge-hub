"""Run after sync.py with Playwright and Chrome installed: python check_refresh.py."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

site = Path(__file__).resolve().parent / "site"
with ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(site))) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever, daemon=True).start()
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/?repo=ie")
    page.wait_for_selector(".entry")
    page.select_option("#domain", "infer-core")
    count = page.inner_text("#count")
    requests = []
    page.on("request", lambda req: requests.append(req.url.split("/")[-1].split("?")[0]))
    button = page.locator("#refresh")
    manifest = json.loads((site / "data/manifest.json").read_bytes())
    for source in manifest["sources"]:
        if source["key"] == "ie":
            source["digest"] = "changed"

    for pattern, timeout in [("manifest", 10000), ("ie", 25000)]:
        requests.clear()
        if pattern == "ie":
            page.route("**/manifest.json*", lambda route: route.fulfill(json=manifest))
        pending = []
        page.route(f"**/{pattern}.json*", lambda route: pending.append(route))
        button.click()
        page.wait_for_selector("#refresh:enabled", timeout=timeout + 3000)
        assert len(pending) == 1 and "超时" in page.inner_text("#message")
        assert requests == (["manifest.json"] if pattern == "manifest" else ["manifest.json", "ie.json"])
        assert page.inner_text("#count") == count
        page.unroute_all()
        button.click()
        page.wait_for_selector("#refresh:enabled")
        assert "索引无变化" in page.inner_text("#lastRead")
        assert page.input_value("#domain") == "infer-core"
    browser.close()
    server.shutdown()
