"""Keep a separate, always-logged-in browser profile for BigSeller.

The profile lives in ./browser-profile (its own Chrome/Edge profile, apart from
your normal Chrome). The script reads the session cookie from it silently; only
when BigSeller has logged that profile out does a window open for you to log in.
"""
from __future__ import annotations

import time
from pathlib import Path

PROFILE = Path(__file__).resolve().parent.parent / "bigseller-browser-profile"
BASE = "https://www.bigseller.com"
HOME = f"{BASE}/web/order/index.htm?status=pickup"


def _launch(p, headless: bool):
    last = None
    for channel in ("chrome", "msedge"):
        try:
            return p.chromium.launch_persistent_context(
                str(PROFILE), channel=channel, headless=headless,
                args=["--disable-blink-features=AutomationControlled"],
                no_viewport=not headless,
            )
        except Exception as e:  # channel not installed
            last = e
    raise RuntimeError(f"Could not start Chrome or Edge: {last}")


def _logged_in(ctx) -> bool:
    try:
        r = ctx.request.get(f"{BASE}/api/v1/isLogin.json", timeout=30000)
        return bool(r.json().get("data"))
    except Exception:
        return False


def _cookie_header(ctx) -> str:
    return "; ".join(
        f"{c['name']}={c['value']}" for c in ctx.cookies() if "bigseller.com" in c["domain"]
    )


def get_browser_cookie(wait_minutes: int = 10) -> str:
    from playwright.sync_api import sync_playwright

    PROFILE.mkdir(exist_ok=True)
    with sync_playwright() as p:
        # 1. silent check: visit the site in the background (also keeps the session fresh)
        ctx = _launch(p, headless=True)
        try:
            page = ctx.new_page()
            page.goto(HOME, wait_until="domcontentloaded", timeout=60000)
            if _logged_in(ctx):
                return _cookie_header(ctx)
        finally:
            ctx.close()

        # 2. not logged in: show the window and wait for the user
        print("\nBigSeller needs you to log in. A browser window has opened —")
        print("log in there (tick 'remember me' if offered). It closes by itself.\n")
        ctx = _launch(p, headless=False)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(f"{BASE}/login.htm", wait_until="domcontentloaded", timeout=60000)
            deadline = time.time() + wait_minutes * 60
            while time.time() < deadline:
                time.sleep(3)
                if _logged_in(ctx):
                    print("Logged in. Carrying on...\n")
                    return _cookie_header(ctx)
            raise RuntimeError("Timed out waiting for BigSeller login.")
        finally:
            ctx.close()
