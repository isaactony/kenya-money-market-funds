"""Capture Metabase dashboards (and each chart on them) as PNGs for the docs.

Drives headless Chrome over the DevTools protocol so it can wait for every query to
finish and the grid layout to settle, then crops each card exactly.

Each dashboard is opened as the viewer account (signed in through the API, the session handed to Chrome as a
cookie), so no public links are needed.

    python -I metabase/screenshots.py --out docs/images overview="Kenya money market funds/Industry overview"
"""

import argparse
import base64
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

import os

import requests
import websocket  # websocket-client
import yaml
from dotenv import load_dotenv

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PORT = 9333
WIDTH = 1400
SCALE = 2

# Skip layout transitions and hide Metabase's chrome around the dashboard.
CSS = """
*, *::before, *::after { transition: none !important; }  /* animations stay on: cards fade in from opacity 0 */
[data-testid="embed-frame-footer"], [data-testid="dashcard"] [data-testid="dashcard-menu"],
[data-testid="app-bar"], [data-testid="main-navbar-root"], [data-testid="toast-undo"], [role="dialog"],
[data-testid="dashboard-header"] button { display: none !important; }
"""

CARDS_JS = """
(() => {
  const sc = [...document.querySelectorAll('*')].find(e => e.scrollHeight > e.clientHeight + 50
             && /auto|scroll/.test(getComputedStyle(e).overflowY));
  const loading = document.querySelectorAll('[data-testid="loading-indicator"], .LoadingSpinner').length;
  const cards = [...document.querySelectorAll('[data-testid="dashcard"]')].map(el => {
    const r = el.getBoundingClientRect();
    const t = el.querySelector('[data-testid="legend-caption-title"]')?.textContent?.trim()
              || el.querySelector('h1,h2,h3')?.textContent?.trim() || 'text';
    return {title: t, x: r.left, y: r.top, w: r.width, h: r.height};
  });
  return JSON.stringify({height: Math.max(sc ? sc.scrollHeight : 0, document.body.scrollHeight), loading, cards});
})()
"""


class Tab:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=60, suppress_origin=True)
        self.n = 0

    def call(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def eval(self, js):
        return self.call("Runtime.evaluate", expression=js, returnByValue=True)["result"].get("value")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def capture(tab, name, url, out):
    tab.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=1200, deviceScaleFactor=SCALE, mobile=False)
    tab.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "light"}])
    tab.call("Page.navigate", url=url)
    for _ in range(40):  # wait for the dashboard grid to render its cards
        time.sleep(1)
        if json.loads(tab.eval(CARDS_JS))["cards"]:
            break
    else:
        sys.exit(f"{name}: no dashboard cards rendered at {url}; page says: {tab.eval('document.body.innerText.slice(0, 300)')!r}")
    tab.eval(f"document.head.insertAdjacentHTML('beforeend', `<style>{CSS}</style>`)")

    # Grow the viewport to the full dashboard height so nothing scrolls, then wait for queries.
    info = json.loads(tab.eval(CARDS_JS))
    tab.call("Emulation.setDeviceMetricsOverride", width=WIDTH, height=int(info["height"]) + 40,
             deviceScaleFactor=SCALE, mobile=False)
    for _ in range(30):
        time.sleep(1)
        info = json.loads(tab.eval(CARDS_JS))
        if not info["loading"]:
            break
    time.sleep(2)
    info = json.loads(tab.eval(CARDS_JS))

    def shot(path, clip):
        data = tab.call("Page.captureScreenshot", format="png", captureBeyondViewport=False, clip={**clip, "scale": 1})
        path.write_bytes(base64.b64decode(data["data"]))

    cards = info["cards"]
    left = min(c["x"] for c in cards) - 16
    right = max(c["x"] + c["w"] for c in cards) + 16
    top = max(0, min(c["y"] for c in cards) - 16)
    bottom = max(c["y"] + c["h"] for c in cards) + 16
    shot(out / f"{name}.png", {"x": left, "y": top, "width": right - left, "height": bottom - top})
    for c in cards:
        shot(out / name / f"{slug(c['title'])}.png", {"x": c["x"], "y": c["y"], "width": c["w"], "height": c["h"]})
    print(f"{name}: dashboard + {len(cards)} cards")


def sign_in(base_url, collection_name, dashboard_name):
    """Sign in as the viewer account and find the dashboard in the project's collection."""
    session = requests.post(f"{base_url}/api/session", json={"username": "viewer@moneymarketfunds.test",
                                                            "password": os.environ["MB_VIEWER_PASSWORD"]}).json()["id"]
    headers = {"X-Metabase-Session": session}
    coll = next(c for c in requests.get(f"{base_url}/api/collection", headers=headers).json()
                if c.get("name") == collection_name and isinstance(c.get("id"), int))
    items = requests.get(f"{base_url}/api/collection/{coll['id']}/items?models=dashboard", headers=headers).json()["data"]
    return session, next(i["id"] for i in items if i["name"] == dashboard_name)


def main():
    load_dotenv(pathlib.Path(__file__).resolve().parent.parent / ".env")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("dashboards", nargs="+", help='name="Audience/Dashboard name"')
    p.add_argument("--out", default="docs/images")
    p.add_argument("--base-url", default="http://localhost:3000")
    args = p.parse_args()

    profile = tempfile.mkdtemp(prefix="mb-shots-")
    chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT}", "--hide-scrollbars",
                               f"--user-data-dir={profile}", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                page = next(t for t in targets if t["type"] == "page")
                break
            except Exception:  # noqa: BLE001 — Chrome still starting
                time.sleep(0.2)
        tab = Tab(page["webSocketDebuggerUrl"])
        tab.call("Page.enable")
        tab.call("Network.enable")
        for spec in args.dashboards:
            name, target = spec.split("=", 1)
            audience, dashboard = target.split("/", 1)
            session, dashboard_id = sign_in(args.base_url, audience, dashboard)
            tab.call("Network.setCookie", name="metabase.SESSION", value=session, url=args.base_url)
            out = pathlib.Path(args.out)
            (out / name).mkdir(parents=True, exist_ok=True)
            capture(tab, name, f"{args.base_url}/dashboard/{dashboard_id}", out)
            requests.delete(f"{args.base_url}/api/session", headers={"X-Metabase-Session": session})
    finally:
        chrome.terminate()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    main()
