"""Verify active-recording permission changes and recovery on isolated Chromium profiles."""

import json
from pathlib import Path
from sys import argv
from time import perf_counter, sleep
from wave import open as open_wave

from p115_scenarios import ROOT, saved_turn
from p115_voice_continuity import observe_requests, open_companion, wait_for_review
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import expect, sync_playwright

REVOKED = "麦克风权限已撤销。您可以重新允许后重试，或改用文字。"
ENDED = "麦克风收音已中断。请检查连接或权限，确认后再试。"


def exercise(browser, language, duration_ms, result, *, omit_track_notification=False):
    context = browser.new_context()
    page = open_companion(context, language)
    context_id = context.new_cdp_session(page).send("Target.getTargetInfo")["targetInfo"]["browserContextId"]
    session = browser.new_browser_cdp_session()

    def permission(setting):
        session.send("Browser.setPermission", {
            "permission": {"name": "microphone"}, "setting": setting, "origin": ROOT, "browserContextId": context_id,
        })
        page.wait_for_function("async expected => (await navigator.permissions.query({name: 'microphone'})).state === expected",
                               arg=setting)

    turns, _ = observe_requests(page)
    sockets = []

    def tap_socket(socket):
        if "/asr-stream?" in socket.url:
            sockets.append(socket)

    page.on("websocket", tap_socket)

    def start(name):
        page.get_by_role("button", name=name, exact=True).click()
        page.get_by_text("检测到声音", exact=True).wait_for(timeout=7000)

    def interrupted(expected, socket_count, since):
        expect(page.get_by_text(expected, exact=True)).to_be_visible(timeout=5000)
        page.wait_for_function("qihuAcceptance.tracks.every(track => track.readyState === 'ended')")
        assert len(sockets) == socket_count and all(socket.is_closed() for socket in sockets)
        assert not turns, "The interrupted recording reached the chat endpoint"
        assert not page.get_by_label("发送用文字").count()
        return round((perf_counter() - since) * 1000, 2)

    permission("granted")
    start("开始语音会话")
    if omit_track_notification:
        # Exercise the permission watcher when the application never receives a track-ended callback.
        page.evaluate("qihuAcceptance.tracks.at(-1).onended = null")
    changed_at = perf_counter()
    with sockets[-1].expect_event("close", timeout=5000):
        permission("denied")
    result["permission_revoked"] = {
        "cleanup_observed_ms": interrupted(REVOKED, 1, changed_at),
        "tracks_released": True, "socket_closed": True, "turns": 0, "track_callback_omitted": omit_track_notification,
    }
    permission("granted")
    expect(page.get_by_role("button", name="重试语音", exact=True)).to_be_visible()
    assert len(sockets) == 1

    start("重试语音")
    assert len(sockets) == 2
    ended_at = perf_counter()
    # Inject the track-ended notification with a live virtual input so we can observe the application's cleanup.
    with sockets[-1].expect_event("close", timeout=5000):
        page.evaluate("qihuAcceptance.tracks.at(-1).dispatchEvent(new Event('ended'))")
    result["injected_device_ended"] = {
        "cleanup_observed_ms": interrupted(ENDED, 2, ended_at),
        "tracks_released": True, "socket_closed": True, "turns": 0,
    }

    page.get_by_role("button", name="重试语音", exact=True).click()
    review = wait_for_review(page, duration_ms)
    assert review.input_value() and not turns
    confirmed = "照护时怎样说短句？" if language == "zh-CN" else "認知障礙老人反覆提問點算？"
    review.fill(confirmed)
    sent_at = perf_counter()
    with page.expect_response(lambda res: res.request.method == "POST" and res.url.endswith("/turns")) as sent:
        page.get_by_role("button", name="确认并发送", exact=True).click()
    response = sent.value
    assert response.ok
    reply = saved_turn(response, confirmed, (perf_counter() - sent_at) * 1000)
    assert reply["context"]["asr"]["source"] == "server" and reply["context"]["asr"]["language"] == language
    assert reply["context"]["professional"] and len(turns) == 1 and not turns[0]["propose_memory"]
    result["manual_retry"] = reply
    page.get_by_role("button", name="切回文字", exact=True).click()
    expect(page.get_by_label("输入想说的话")).to_be_editable()
    context.close()


def main(folder):
    output = folder / "voice-device-interruptions.json"
    results = {}
    last_started = None
    with sync_playwright() as playwright:
        for channel in ("chrome", "msedge"):
            for language in ("zh-CN", "zh-HK"):
                key = f"{channel}/{language}"
                if last_started is not None:
                    sleep(max(0, 22 - (perf_counter() - last_started)))
                last_started = perf_counter()
                result = results[key] = {}
                audio = folder / (language + ".wav")
                with open_wave(str(audio), "rb") as source:
                    duration = source.getnframes() / source.getframerate() * 1000
                args = ["--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={audio}",
                        "--autoplay-policy=no-user-gesture-required"]
                try:
                    with playwright.chromium.launch(channel=channel, args=args) as browser:
                        exercise(browser, language, duration, result, omit_track_notification=key == "chrome/zh-CN")
                    result["passed"] = True
                except (AssertionError, OSError, PlaywrightError) as error:
                    result["passed"] = False
                    result["failure"] = f"{type(error).__name__}: {error}"
                finally:
                    output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
                print(key, "PASS" if result["passed"] else result["failure"], flush=True)
    if not all(result["passed"] for result in results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main(Path(argv[1]).resolve())
