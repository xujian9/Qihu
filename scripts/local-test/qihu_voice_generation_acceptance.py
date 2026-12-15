"""Check local 4B and Windows playback in Chrome/Edge with fixed synthetic WAVs."""

import json
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter
from wave import open as open_wave

import httpx
from p115_scenarios import API, ROOT
from p115_voice_continuity import INSTRUMENT_MEDIA, observe_requests, wait_for_review
from playwright.sync_api import expect, sync_playwright
from qihu_dialogue_acceptance import provision
from qihu_multiturn_acceptance import capture, new_chat

PROMPTS = {"zh-CN": "我今天用蓝色纸折纸，想和您聊聊。", "zh-HK": "我今日用藍色紙摺紙，想同你傾下偈。"}


def read_fixture(path):
    with open_wave(str(path), "rb") as source:
        return source.getnframes() * 1000 / source.getframerate()


def local_result(response):
    assert response.ok, response.status
    body = response.json()
    assert body.get("generated") and body.get("model_source") == "local", body.get("model_error")
    assert body.get("model") == "qihu-qwen3-4b-base", body.get("model")
    return body


def elder_scenario(browser, credentials, language, duration, record):
    with browser.new_context(permissions=["microphone"]) as context:
        assert context.request.post(API + "/auth/login", data=credentials).ok
        page = context.new_page()
        page.add_init_script(INSTRUMENT_MEDIA)
        page.goto(ROOT + "/elder/companion", wait_until="domcontentloaded")
        page.wait_for_function("window.qihuAcceptance.authorized === true")
        page.get_by_label("说话语言").select_option(language)
        page.get_by_text("录音由栖护转写", exact=False).wait_for()
        turns, streams = observe_requests(page)
        started = perf_counter()
        page.get_by_role("button", name="开始语音会话", exact=True).click()
        review = wait_for_review(page, duration)
        record.update(initial_draft=review.input_value(), capture_to_review_ms=round((perf_counter() - started) * 1000, 2))
        assert review.input_value() and not turns
        review.fill(PROMPTS[language])
        sent = perf_counter()
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/turns"), timeout=35000) as event:
            page.get_by_role("button", name="确认并发送", exact=True).click()
        response = event.value
        body = local_result(response)
        asr = body["context"]["asr"]
        assert asr["source"] == "server" and asr["language"] == language and asr["confirmed"]
        assert not turns[0]["propose_memory"] and not turns[0]["allow_model"] and not body["evidence"]
        record.update(request=response.headers["x-request-id"], conversation=body["context"]["conversation_id"],
                      model=body["model"], source=body["model_source"], answer=body["answer"], asr=asr,
                      confirmed_to_reply_ms=round((perf_counter() - sent) * 1000, 2))
        page.wait_for_function("qihuAcceptance.played.some(player => !player.paused)", timeout=15000)
        assert streams[-1]["text"] == body["answer"] and len(turns) == 1
        record["playing_exact_reply"] = True
        page.get_by_role("button", name="打断并说话", exact=True).click()
        review = wait_for_review(page, duration)
        assert len(turns) == 1 and page.evaluate("qihuAcceptance.played.every(player => player.paused)")
        review.fill(PROMPTS[language] + " 给我讲一个小鸟遇见纸船的原创故事。")
        with page.expect_request(lambda r: r.method == "POST" and r.url.endswith("/turns")) as request:
            page.get_by_role("button", name="确认并发送", exact=True).click()
        assert request.value.post_data_json["client_turn_id"]
        with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/cancel")) as cancelled:
            page.get_by_role("button", name="切回文字", exact=True).click()
        assert cancelled.value.status == 204
        editor = page.get_by_role("textbox", name="输入想说的话")
        expect(editor).to_have_value(PROMPTS[language] + " 给我讲一个小鸟遇见纸船的原创故事。")
        expect(page.locator(".companion-message.assistant")).to_have_count(1)
        chat = (context, page, editor, page.get_by_role("button", name="发送", exact=True))
        followup = capture(chat, "我刚才说用什么颜色的纸？", "elder", language, [], record["raw_path"])
        assert followup["generated"] and ("蓝" in followup["answer"] or "藍" in followup["answer"])
        assert followup["conversation"] == record["conversation"] and len(turns) == 3
        record.update(cancel_http=cancelled.value.status, context_after_cancel=followup["answer"])


def main(fixtures, output):
    output.mkdir(exist_ok=False, parents=True)
    records = {}
    with (httpx.Client(base_url=API, timeout=40, trust_env=False) as owner,
          httpx.Client(base_url=API, timeout=40, trust_env=False) as elder,
          sync_playwright() as playwright):
        roles, _, _ = provision(owner, elder)
        for channel, language in (("chrome", "zh-CN"), ("msedge", "zh-HK")):
            wav = fixtures / (language + ".wav")
            record = records[f"{channel}/{language}"] = {"raw_path": output / "browser-turns.jsonl"}
            flags = ["--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={wav}",
                     "--autoplay-policy=no-user-gesture-required"]
            try:
                with playwright.chromium.launch(channel=channel, args=flags) as browser:
                    elder_scenario(browser, roles["elder"], language, read_fixture(wav), record)
                    family = new_chat(browser, roles, "family")
                    row = capture(family, "我今天想和你轻松聊聊书法。", "family", channel, [], record["raw_path"])
                    assert row["generated"] and row["source"] == "local" and row["conversation"] != record["conversation"]
                    record["family_model"] = row["model"]
                    record["passed"] = True
            finally:
                record.pop("raw_path")
                (output / "voice-generation.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.fixtures.resolve(), args.output.resolve())
