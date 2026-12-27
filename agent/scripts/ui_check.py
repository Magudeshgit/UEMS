#!/usr/bin/env python
"""Crawl each role in a browser. Dev server must be running; DEBUG demo users seeded.
env: UEMS_DEMO_PASSWORD (required), UEMS_URL, AXE_JS (default node_modules/axe-core/axe.min.js)
setup: pip install playwright; playwright install chromium; npm i axe-core"""
import os, pathlib, sys
from urllib.parse import urljoin, urlparse
from playwright.sync_api import sync_playwright

BASE = os.environ.get("UEMS_URL", "http://127.0.0.1:8000")
AXE = pathlib.Path(os.environ.get("AXE_JS", "node_modules/axe-core/axe.min.js")).read_text(encoding="utf-8")
OUT = pathlib.Path("agent/ui-screens"); OUT.mkdir(parents=True, exist_ok=True)
ROLES = [None, "student", "external", "faculty", "creator", "delegate", "juror"]
problems = set()

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for role in ROLES:
        for width in (1366, 390):
            page = browser.new_context(viewport={"width": width, "height": 844}).new_page()
            page.on("request", lambda r: urlparse(r.url).hostname not in (urlparse(BASE).hostname, None)
                    and problems.add(f"external request: {urlparse(r.url).hostname}"))
            page.on("pageerror", lambda e: problems.add(f"js error: {e}"))
            if role:
                page.goto(BASE + "/identity/signin/")
                page.fill("input[name=email]", f"{role}.demo@uems.local")
                page.fill("input[name=password]", os.environ["UEMS_DEMO_PASSWORD"])
                page.press("input[name=password]", "Enter"); page.wait_for_load_state()
            queue, seen = [page.url if role else BASE + "/"], set()
            while queue and len(seen) < 40:
                url = queue.pop(0).split("#")[0]
                if url in seen: continue
                seen.add(url); path = urlparse(url).path; who = f"{role or 'anon'} {width} {path}"
                res = page.goto(url)
                if not res or res.status >= 400: problems.add(f"{who}: status {res and res.status}"); continue
                if "text/html" not in res.headers.get("content-type", ""):
                    problems.add(f"{who}: linked page is not HTML"); continue
                if page.evaluate("document.documentElement.scrollWidth > innerWidth + 1"): problems.add(f"{who}: sideways scroll")
                for a in page.query_selector_all("a"):
                    href = (a.get_attribute("href") or "").strip()
                    if href in ("", "#"): problems.add(f"{who}: dead link '{a.inner_text().strip()}'")
                    elif href.startswith("/") and not any(x in href for x in ("signout", "delete", "revoke", "download")):
                        queue.append(urljoin(BASE, href))
                page.add_script_tag(content=AXE)
                for v in page.evaluate("axe.run().then(r => r.violations.map(v => v.id))"): problems.add(f"{who}: axe {v}")
                page.screenshot(path=OUT / f"{role or 'anon'}-{width}{path.replace('/', '_')[:80]}.png", full_page=True)
    browser.close()

print("\n".join(sorted(problems)) or "UI CHECK PASS")
sys.exit(1 if problems else 0)
