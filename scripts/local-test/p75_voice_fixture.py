"""Run real local ASR and TTS with a fixed virtual input, not a physical microphone."""

import argparse
import json
import tempfile
from pathlib import Path

from p75_browser_acceptance import ROOT, login
from playwright.sync_api import Error, sync_playwright


def run(browser, audio_path, reference):
    context = browser.new_context(permissions=["microphone"], accept_downloads=True)
    try:
        login(context, "elder")
        page = context.new_page()
        page.set_default_timeout(15_000)
        page.add_init_script("""window.addEventListener('qihu-memory-view-invalidated',
            (event) => { window.qihuMemoryChecked = event.detail; });
            document.addEventListener('DOMContentLoaded', () => {
              const notice = () => {
                if (document.querySelector('.companion-live')?.innerText.includes('检测到声音')) {
                  window.qihuPcmDetected = true;
                }
              };
              new MutationObserver(notice).observe(document.body, { subtree: true, childList: true, characterData: true });
            });""")
        turns, synth = [], []
        page.on("response", lambda r: turns.append(r.status) if r.url.endswith("/turns") else (
            synth.append(r.status) if "/tts" in r.url or "/speech" in r.url else None))
        page.goto(ROOT + "/elder/companion", wait_until="domcontentloaded")
        page.wait_for_function("window.qihuMemoryChecked === true")
        page.get_by_text("录音由栖护转写。", exact=False).wait_for()
        if reference:
            page.get_by_text("实体麦克风验收", exact=True).click()
            page.get_by_label("测试台词（选填，只填虚构文本）").fill(reference)
        page.get_by_role("button", name="开始语音会话").click()
        page.wait_for_function("window.qihuPcmDetected === true")
        page.wait_for_function("""() => document.querySelector('.companion-live-transcript')?.textContent?.trim().length > 5""")
        stop_capture = page.get_by_role("button", name="说完了", exact=True)
        if stop_capture.is_visible():
            stop_capture.click()
        page.get_by_role("button", name="更正识别文字").wait_for()
        page.get_by_text("正在朗读回复，麦克风已关闭。", exact=False).wait_for()
        page.get_by_role("button", name="停止朗读", exact=True).click()
        with page.expect_download() as download:
            page.get_by_role("button", name="导出语音验收指标").click()
        with tempfile.TemporaryDirectory() as temporary:
            copy = Path(temporary) / "metrics.json"
            download.value.save_as(copy)
            data = json.loads(copy.read_text(encoding="utf-8"))
        page.get_by_role("button", name="更正识别文字").click()
        draft = page.locator("form textarea").input_value()
        assert draft
        assert turns == [200]
        if reference:
            assert data[0]["asr"]["reference"] == reference
            assert data[0]["asr"]["recognized"] == draft
            assert data[0]["asr"]["cer"]["referenceLength"] > 0
        return {"fixture": audio_path.name, "pcm_input_detected": True, "turn_statuses": turns,
                "tts_responses": synth, "tts_playback_started": True, "draft_editable": True, "exported": data}
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reference", default="")
    args = parser.parse_args()
    results = {}
    with sync_playwright() as pw:
        for channel in ("chrome", "msedge"):
            with pw.chromium.launch(channel=channel, headless=True, args=[
                "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                f"--use-file-for-fake-audio-capture={args.audio.absolute()}", "--autoplay-policy=no-user-gesture-required",
            ]) as browser:
                try:
                    results[channel] = run(browser, args.audio, args.reference)
                except (Error, AssertionError, RuntimeError) as error:
                    results[channel] = {"error": str(error)}
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
