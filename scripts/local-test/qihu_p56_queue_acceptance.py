"""Verify real browser queue timing, pending cancellation, and retained draft."""

import json
from pathlib import Path
from sys import argv
from time import sleep

import httpx
from p115_scenarios import API
from playwright.sync_api import expect, sync_playwright
from qihu_dialogue_acceptance import provision
from qihu_multiturn_acceptance import capture, new_chat


def start(chat, text):
    _, page, editor, button = chat
    editor.fill(text)
    with page.expect_request(lambda req: req.method == "POST" and req.url.endswith("/turns")):
        button.click()


def main(output):
    output.mkdir(exist_ok=False)
    rows = []
    with (httpx.Client(base_url=API, timeout=20, trust_env=False) as owner,
          httpx.Client(base_url=API, timeout=20, trust_env=False) as elder,
          sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser):
        roles, _, _ = provision(owner, elder)
        family, older = (new_chat(browser, roles, role) for role in ("family", "elder"))
        start(family, "给我讲一个关于小鸟的原创故事。")
        queued = capture(older, "今天我想聊聊折纸，愿意陪我吗？", "elder", "queue", rows, output / "turns.jsonl")
        assert queued["generated"] and queued["timing"]["model_queue"] > 100, queued
        expect(family[2]).to_have_value("")
        start(family, "讲一个小纸船寻找朋友的原创故事。")
        draft = "我今天想聊聊画一只小狐狸。"
        count = older[1].locator(".companion-message").count()
        start(older, draft)
        sleep(.35)
        older[1].get_by_role("button", name="停止等待").click()
        expect(older[1].get_by_text("已停止等待回复。", exact=False)).to_be_visible()
        expect(older[2]).to_have_value(draft)
        expect(family[2]).to_have_value("")
        expect(older[1].locator(".companion-message")).to_have_count(count)
        after = capture(older, "我刚才说想聊什么？", "elder", "after_cancel", rows, output / "turns.jsonl")
        assert after["generated"] and "折纸" in after["answer"] and "小狐狸" not in after["answer"]
    (output / "checks.json").write_text(json.dumps({"queue_ms": queued["timing"]["model_queue"],
                                                    "cancelled_draft_retained": True, "no_phantom_turn": True,
                                                    "context_preserved": True}), encoding="utf-8")


if __name__ == "__main__":
    main(Path(argv[1]))
