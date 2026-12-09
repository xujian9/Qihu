"""Send real browser notifications to temporary profiles using fictional plans."""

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


def run(playwright, family, base, channel):
    with TemporaryDirectory(prefix="qihu-push-") as directory:
        with playwright.chromium.launch_persistent_context(directory, channel=channel, permissions=["notifications"]) as context:
            login(context, "elder")
            control = context.pages[0]
            control.goto("about:blank")
            page = context.new_page()
            page.goto(ROOT + "/elder/chat?view=today")
            page.get_by_role("button", name="开启本机系统通知").click(timeout=12_000)
            page.get_by_role("button", name="关闭本机系统通知").wait_for(timeout=15_000)
            page.close()
            start = perf_counter()
            plan = check(family.post(base + "/plans", data={"kind": "water", "at": "00:00",
                "start_day": datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat(), "repeat": "once",
                "reminder": True, "source": "user", "title": "通知演练喝杯水", "request_key": str(uuid4())}))
            endpoint = f"{base}/plans/{plan['id']}"
            timeline = []
            try:
                for _ in range(110):
                    result = check(family.get(endpoint + "/delivery"))
                    if result and (not timeline or result["state"] != timeline[-1]["state"]):
                        timeline.append(result | {"observed_s": round(perf_counter() - start, 3)})
                    if result and result["state"] in {"displayed", "failed", "in_site"}:
                        break
                    sleep(.5)
                return {"site_tab_closed": True, "timeline": timeline}
            finally:
                cleanup = context.new_page()
                cleanup.goto(ROOT + "/elder/chat?view=today")
                cleanup.get_by_role("button", name="关闭本机系统通知").click(timeout=10_000)
                cleanup.get_by_role("button", name="开启本机系统通知").wait_for(timeout=10_000)
                check(family.post(endpoint + "/transition", data={"revision": plan["revision"], "action": "cancel"}))


def main():
    with sync_playwright() as playwright:
        family = playwright.request.new_context()
        login_result = check(family.post(API + "/auth/login", data={"username": os.environ["QIHU_TEST_USER"],
                             "password": os.environ["QIHU_TEST_PASS"], "role": "family"}))
        base = f"{API}/elders/{login_result['elderId']}/care-planning"
        results = {}
        for channel in ("chrome", "msedge"):
            try:
                results[channel] = run(playwright, family, base, channel)
            except Exception as error:
                results[channel] = {"error": str(error).splitlines()[0]}
            path = (Path(sys.argv[1]) if len(sys.argv) > 1 else
                    Path(os.environ["LOCALAPPDATA"]) / "Qihu/LocalTest/p86/push-delivery.json")
            path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
