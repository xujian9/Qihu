"""Measure Chrome push evidence while the isolated Chrome profile is shut down."""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from uuid import uuid4
from zoneinfo import ZoneInfo

from p75_browser_acceptance import API, ROOT, check, login
from playwright.sync_api import sync_playwright


def main():
    with sync_playwright() as playwright, TemporaryDirectory(prefix="qihu-exit-") as profile:
        family = playwright.request.new_context()
        account = check(family.post(API + "/auth/login", data={"username": os.environ["QIHU_TEST_USER"],
                        "password": os.environ["QIHU_TEST_PASS"], "role": "family"}))
        base = f"{API}/elders/{account['elderId']}/care-planning"
        with playwright.chromium.launch_persistent_context(profile, channel="chrome", permissions=["notifications"]) as browser:
            login(browser, "elder")
            page = browser.pages[0]
            page.goto(ROOT + "/elder/chat?view=today")
            page.get_by_role("button", name="开启本机系统通知").click(timeout=12_000)
            page.get_by_role("button", name="关闭本机系统通知").wait_for(timeout=15_000)
            device = page.evaluate("localStorage.getItem('qihu-care-device')")
        plan = check(family.post(base + "/plans", data={"kind": "water", "at": "00:00",
            "start_day": datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat(), "repeat": "once",
            "reminder": True, "source": "user", "title": "浏览器退出后提醒复查", "request_key": str(uuid4())}))
        endpoint = f"{base}/plans/{plan['id']}"
        start = perf_counter()
        timeline = []
        try:
            for _ in range(132):
                row = check(family.get(endpoint + "/delivery"))
                if row and (not timeline or row["state"] != timeline[-1]["state"]):
                    timeline.append(row | {"elapsed_s": round(perf_counter() - start, 3)})
                    print(json.dumps(timeline[-1]), flush=True)
                if row and row["state"] in {"failed", "displayed", "in_site"}:
                    break
                sleep(1)
            result = {"profile_closed_before_plan": True, "timeline": timeline,
                      "observed_seconds": round(perf_counter() - start, 2)}
            Path(sys.argv[1]).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        finally:
            check(family.post(endpoint + "/transition", data={"revision": plan["revision"], "action": "cancel"}))
            with playwright.chromium.launch_persistent_context(profile, channel="chrome", permissions=["notifications"]) as browser:
                login(browser, "elder")
                check(browser.request.delete(base + "/push/" + device))


if __name__ == "__main__":
    main()
