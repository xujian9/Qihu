"""Check scheduling without browsers and synchronize two real browser profiles."""

import json
import os
from datetime import datetime
from pathlib import Path
from time import perf_counter, sleep
from uuid import uuid4
from zoneinfo import ZoneInfo

from p75_browser_acceptance import API, ROOT, check, login
from playwright.sync_api import sync_playwright


def windows(playwright, title=None):
    browsers, pages = [], []
    for channel in ("chrome", "msedge"):
        browser = playwright.chromium.launch(channel=channel)
        context = browser.new_context()
        login(context, "elder")
        page = context.new_page()
        page.goto(ROOT + "/elder/chat?view=today")
        page.get_by_role("region", name="照护安排").wait_for()
        if title:
            page.get_by_role("heading", name=title).wait_for()
        browsers.append(browser)
        pages.append(page)
    return browsers, pages


def main():
    with sync_playwright() as playwright:
        family = playwright.request.new_context()
        elder_id = check(family.post(API + "/auth/login", data={"username": os.environ["QIHU_TEST_USER"],
                         "password": os.environ["QIHU_TEST_PASS"], "role": "family"}))["elderId"]
        base = f"{API}/elders/{elder_id}/care-planning"
        day = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
        title = "隔离演练现在准备喝杯水"
        browsers, _ = windows(playwright)
        for browser in browsers:
            browser.close()
        start = perf_counter()
        plan = check(family.post(base + "/plans", data={"kind": "water", "start_day": day, "at": "00:00",
                     "repeat": "once", "reminder": True, "source": "user", "title": title,
                     "request_key": str(uuid4())}))
        plan_id = plan["id"]
        try:
            result = None
            for _ in range(60):
                result = check(family.get(f"{base}/plans/{plan_id}/delivery"))
                if result and result["state"] not in ("queued", "sending"):
                    break
                sleep(.5)
            closed = perf_counter() - start
            assert result and result["state"] == "in_site", result
            _, (chrome, edge) = windows(playwright, title)
            start = perf_counter()
            chrome.locator("article").filter(has=chrome.get_by_role("heading", name=title)).get_by_role(
                "button", name="我做完了").click()
            edge.locator("article").filter(has=edge.get_by_role("heading", name=title)).get_by_text(
                "已完成", exact=True).wait_for(timeout=35_000)
            sync = perf_counter() - start
            assert not any(row["plan_id"] == plan_id for row in check(family.get(base + "/history?size=100"))["items"])
            observed = {"closed_browser_processes": True, "closed_release_observed_s": round(closed, 3),
                        "delivery": result, "two_device_sync_s": round(sync, 3), "family_private_outcome_hidden": True}
            print(json.dumps(observed, ensure_ascii=False))
            directory = Path(os.environ["LOCALAPPDATA"]) / "Qihu/LocalTest/p86"
            (directory / "site-acceptance.json").write_text(json.dumps(observed, ensure_ascii=False, indent=2), encoding="utf-8")
        finally:
            check(family.post(f"{base}/plans/{plan_id}/transition", data={"revision": plan["revision"], "action": "cancel"}))


if __name__ == "__main__":
    main()
