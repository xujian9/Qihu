"""Browser voice checks with fixed audio and real ASR, RAG and speech playback."""

import json
from os import environ
from pathlib import Path
from sys import argv
from time import perf_counter, sleep
from wave import open as open_wave

from p115_scenarios import API, ROOT, saved_turn
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import expect, sync_playwright

INSTRUMENT_MEDIA = """
(() => {
  const trackOpen = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
  const play = HTMLMediaElement.prototype.play;
  window.qihuAcceptance = {tracks: [], players: [], played: []};
  window.addEventListener('qihu-memory-view-invalidated', event => {
    window.qihuAcceptance.authorized = event.detail;
  });
  navigator.mediaDevices.getUserMedia = async function (options) {
    const stream = await trackOpen(options);
    window.qihuAcceptance.tracks.push(...stream.getAudioTracks());
    return stream;
  };
  HTMLMediaElement.prototype.play = function () {
    if (this.src.startsWith('blob:')) {
      window.qihuAcceptance.players.push(this);
      this.addEventListener('playing', () => window.qihuAcceptance.played.push(this), { once: true });
    }
    return play.call(this);
  };
})();
"""


def open_companion(context, language):
    login = context.request.post(API + "/auth/login", data={
        "username": environ["QIHU_P115_BROWSER_USER"], "password": environ["QIHU_P115_BROWSER_PASSWORD"],
        "role": "elder",
    })
    assert login.ok
    page = context.new_page()
    page.add_init_script(INSTRUMENT_MEDIA)
    page.goto(ROOT + "/elder/companion", wait_until="domcontentloaded")
    page.wait_for_function("window.qihuAcceptance.authorized === true")
    page.get_by_label("说话语言").select_option(language)
    page.get_by_text("录音由栖护转写", exact=False).wait_for()
    return page


def observe_requests(page):
    turns, speech = [], []

    def observe(request):
        if request.method != "POST":
            return
        if request.url.endswith("/turns"):
            turns.append(request.post_data_json)
        if request.url.endswith("/speech-stream"):
            speech.append(request.post_data_json)

    page.on("request", observe)
    return turns, speech


def wait_for_review(page, audio_ms):
    page.get_by_text("检测到声音", exact=True).wait_for(timeout=6000)
    # Give a fixed fixture time to reach the recorder before manual stop.
    page.wait_for_timeout(audio_ms + 150)
    stop = page.get_by_role("button", name="说完了", exact=True)
    if stop.is_visible():
        stop.click()
    review = page.get_by_label("发送用文字")
    review.wait_for(timeout=15000)
    page.wait_for_function("qihuAcceptance.tracks.every(track => track.readyState === 'ended')")
    return review


def run_turns(page, language, audio_ms, result):
    turns, streams = observe_requests(page)
    first = "照护时怎样说短句？" if language == "zh-CN" else "認知障礙老人反覆提問點算？"
    prompts = (first, "刚才的照护资料呢？", "今天有什么安排？")
    opened_by = "开始语音会话"
    conversation = None
    for number, prompt in enumerate(prompts, 1):
        clicked = perf_counter()
        page.get_by_role("button", name=opened_by, exact=True).click()
        if number == 2:
            page.wait_for_function("qihuAcceptance.played.every(player => player.paused)")
            result["interrupt_to_paused_ms"] = round((perf_counter() - clicked) * 1000, 2)
        review = wait_for_review(page, audio_ms)
        assert len(turns) == number - 1
        row = {"initial_draft": review.input_value(), "prior_submissions": len(turns),
               "capture_to_review_ms": round((perf_counter() - clicked) * 1000, 2)}
        result["rounds"].append(row)
        assert row["initial_draft"]
        review.fill(prompt)
        sent_at = perf_counter()
        with page.expect_response(lambda res: res.request.method == "POST" and res.url.endswith("/turns")) as sent:
            page.get_by_role("button", name="确认并发送", exact=True).click()
        response = sent.value
        assert response.ok, f"Round {number}: HTTP {response.status}"
        row["reply"] = reply = saved_turn(response, prompt, (perf_counter() - sent_at) * 1000)
        context = reply["context"]
        conversation = conversation or context["conversation_id"]
        assert context["conversation_id"] == conversation
        assert context["asr"]["source"] == "server" and context["asr"]["language"] == language
        assert context["asr"]["original"] == turns[-1]["speech"]["original"]
        assert len(turns) == number and not turns[-1]["propose_memory"]
        if number <= 2:
            assert context["professional"], f"Round {number} has no professional evidence"
        else:
            assert context["plan"]["status"] == "read_only"
        page.wait_for_function("number => qihuAcceptance.played.filter(player => !player.paused).length === 1"
                               " && qihuAcceptance.played.length >= number", arg=number, timeout=15000)
        assert streams[-1]["text"] == reply["answer"]
        row["played"] = True
        if number >= 2:
            page.get_by_role("button", name="停止朗读", exact=True).click()
            page.wait_for_function("qihuAcceptance.played.every(player => player.paused)")
        opened_by = "打断并说话" if number == 1 else "继续说话"
    assert len(turns) == 3 and len(streams) == 3


def run_offline(context, page, audio_ms, result):
    turns, _ = observe_requests(page)
    page.get_by_role("button", name="继续说话", exact=True).click()
    review = wait_for_review(page, audio_ms)
    corrected = "停一下，我想改成用文字继续。"
    original = page.locator(".companion-live-transcript").inner_text()
    review.fill(corrected)
    context.set_offline(True)
    try:
        page.wait_for_function("navigator.onLine === false")
        if page.get_by_role("button", name="切回文字", exact=True).is_visible():
            page.get_by_role("button", name="切回文字", exact=True).click()
        expect(page.get_by_label("输入想说的话")).to_have_value(corrected)
        assert not turns
    finally:
        context.set_offline(False)
    expect(page.get_by_role("button", name="发送", exact=True)).to_be_enabled()
    with page.expect_response(lambda res: res.request.method == "POST" and res.url.endswith("/turns")) as sent:
        page.get_by_role("button", name="发送", exact=True).click()
    assert sent.value.ok
    speech = sent.value.json()["context"]["asr"]
    assert len(turns) == 1 and turns[0]["text"] == corrected
    assert speech["source"] == "server" and speech["original"] in original
    result.update(preserved=True, original=speech["original"], corrected=corrected, after_reconnect_requests=len(turns))


def run_permission_denied(browser, context, page, result):
    context_id = context.new_cdp_session(page).send("Target.getTargetInfo")["targetInfo"]["browserContextId"]
    session = browser.new_browser_cdp_session()
    session.send("Browser.setPermission", {
        "permission": {"name": "microphone"}, "setting": "denied", "origin": ROOT, "browserContextId": context_id,
    })
    turns, _ = observe_requests(page)
    page.get_by_role("button", name="开始语音会话", exact=True).click()
    expect(page.get_by_text("未获麦克风权限，可以改用文字。", exact=True)).to_be_visible()
    page.get_by_role("button", name="切回文字", exact=True).click()
    expect(page.get_by_label("输入想说的话")).to_be_editable()
    assert not turns
    result.update(permission="denied", turn_requests=len(turns), typing_available=True)


def main(folder, selected=None):
    output = folder / "voice-continuity.json"
    results = {}
    last_started = None
    with sync_playwright() as playwright:
        for channel in ("chrome", "msedge"):
            for language in ("zh-CN", "zh-HK"):
                key = f"{channel}/{language}"
                if selected and key not in selected:
                    continue
                if last_started is not None:
                    # Each case opens five sockets. Space starts for the server's 12/minute limit.
                    sleep(max(0, 32 - (perf_counter() - last_started)))
                last_started = perf_counter()
                audio = folder / (language + ".wav")
                with open_wave(str(audio), "rb") as source:
                    duration = source.getnframes() / source.getframerate() * 1000
                result = results[key] = {"rounds": []}
                args = ["--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={audio}",
                        "--autoplay-policy=no-user-gesture-required"]
                try:
                    with playwright.chromium.launch(channel=channel, args=args) as browser:
                        live = browser.new_context(permissions=["microphone"])
                        page = open_companion(live, language)
                        result["stage"] = "consecutive_turns"
                        run_turns(page, language, duration, result)
                        result["stage"] = "offline_recovery"
                        run_offline(live, page, duration, result.setdefault("offline", {}))
                        live.close()
                        denied = browser.new_context()
                        page = open_companion(denied, language)
                        result["stage"] = "permission_denied"
                        run_permission_denied(browser, denied, page, result.setdefault("permission", {}))
                    result["stage"] = "done"
                    result["passed"] = True
                except (AssertionError, OSError, PlaywrightError) as error:
                    result["passed"] = False
                    result["failure"] = f"{type(error).__name__}: {error}"
                finally:
                    output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
                print(key, "PASS" if result["passed"] else result["failure"], flush=True)
    if not results or not all(result["passed"] for result in results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main(Path(argv[1]).resolve(), argv[2:])
