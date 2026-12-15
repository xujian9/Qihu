"""Check that a family plan and elder-controlled completion sharing work in Chrome."""

import json
from pathlib import Path
from sys import argv

import httpx
from p115_scenarios import API, ROOT, enroll
from playwright.sync_api import expect, sync_playwright
from qihu_dialogue_acceptance import provision

TITLE = "验收活动：午后整理纸船"


def main(output):
    with (httpx.Client(base_url=API, timeout=20, trust_env=False) as owner,
          httpx.Client(base_url=API, timeout=20, trust_env=False) as older,
          httpx.Client(base_url=API, timeout=20, trust_env=False) as stranger,
          sync_playwright() as playwright, playwright.chromium.launch(channel="chrome") as browser):
        roles, path, _ = provision(owner, older)
        enroll(stranger, "family")
        assert stranger.get(path + "/care-planning/history").status_code in {403, 404}
        family_context, elder_context = browser.new_context(), browser.new_context()
        assert family_context.request.post(API + "/auth/login", data=roles["family"]).ok
        assert elder_context.request.post(API + "/auth/login", data=roles["elder"]).ok
        family, elder = family_context.new_page(), elder_context.new_page()
        family.goto(ROOT + "/family/care-plans")
        family.get_by_role("button", name="新建计划").click()
        form = family.get_by_role("dialog")
        form.get_by_label("活动名称").fill(TITLE)
        form.get_by_label("安排时间").fill("00:00")
        form.get_by_label("到点在老人端显示提醒").check()
        with family.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/plans")) as evidence:
            form.get_by_role("button", name="保存安排").click()
        assert evidence.value.status == 201
        plan = evidence.value.json()
        elder.goto(ROOT + "/elder/companion")
        elder.get_by_role("link", name="今日安排", exact=False).click()
        item = elder.locator("article").filter(has=elder.get_by_role("heading", name=TITLE))
        expect(item.get_by_text("到时间了", exact=True)).to_be_visible()
        item.get_by_role("button", name="我做完了", exact=True).click()
        expect(item.get_by_role("button", name="告诉家人", exact=True)).to_be_visible()
        history = family.locator("section.panel").filter(has=family.get_by_role("heading", name="老人分享的执行记录"))
        expect(history.get_by_text(TITLE, exact=True)).to_have_count(0)
        item.get_by_role("button", name="告诉家人", exact=True).click()
        expect(item.get_by_role("button", name="撤回分享", exact=True)).to_be_visible()
        family.get_by_role("button", name="刷新", exact=True).click()
        expect(history.get_by_text(TITLE, exact=True)).to_be_visible()
        item.get_by_role("button", name="撤回分享", exact=True).click()
        expect(item.get_by_role("button", name="告诉家人", exact=True)).to_be_visible()
        family.get_by_role("button", name="刷新", exact=True).click()
        expect(history.get_by_text(TITLE, exact=True)).to_have_count(0)
        output.write_text(json.dumps({"request": evidence.value.headers["x-request-id"], "plan": plan["id"],
                                      "family_created": True, "elder_due_and_completed": True,
                                      "family_hidden_before_share": True, "family_read_after_share": True,
                                      "family_hidden_after_revoke": True, "other_elder_history_denied": True},
                                     ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main(Path(argv[1]))
