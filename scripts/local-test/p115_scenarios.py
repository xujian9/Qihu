"""Exercise the real isolated application with fictitious accounts and fixed audio."""

import json
from contextlib import ExitStack
from datetime import datetime
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe
from sys import argv
from time import perf_counter
from uuid import uuid4
from wave import open as open_wave

import httpx
from PIL import Image, ImageDraw
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import expect, sync_playwright

ROOT = "http://127.0.0.1:4324"
API = ROOT + "/api/v1"


def call(client, method, url, **kwargs):
    return client.request(method, url, **kwargs).raise_for_status()


def enroll(client, role):
    credentials = {"username": "p115-" + role + "-" + uuid4().hex[:8],
                   "password": token_urlsafe(22), "role": role}
    call(client, "POST", "/auth/register", json=credentials | {"name": "虚构验收用户"})
    call(client, "POST", "/auth/login", json=credentials)
    return credentials


def saved_turn(response, text, elapsed_ms):
    reply = response.json()
    context = reply["context"]
    assert response.headers["x-request-id"] == context["reply"]["id"]
    return {"input": text, "answer": reply["answer"], "status": reply["status"], "context": context,
            "evidence": reply.get("evidence", []), "elapsed_ms": round(elapsed_ms, 2)}


def measure(client, url, prompt, **kwargs):
    started = perf_counter()
    reply = call(client, "POST", url, json={"text": prompt}, **kwargs)
    return saved_turn(reply, prompt, (perf_counter() - started) * 1000)


def make_fact(elder, path, title, category, content):
    row = call(elder, "POST", path + "/memory-candidates", json={
        "title": title, "category": category, "content": content,
    }).json()
    return call(elder, "POST", f'{path}/memory-candidates/{row["id"]}/confirm').json()["id"]


def album_scenario(owner, elder, path, conversation, rows):
    story = make_fact(elder, path, "虚构的公园照片", "家庭故事", "我以前和家人在公园拍过照片。")
    relatives = call(elder, "GET", path + "/family").json()["items"]
    relation = next(item["id"] for item in relatives if item["linked"] and item["permission"] == "owner")
    call(elder, "POST", f"{path}/memory-facts/{story}/shares", json={"relation_id": relation})
    image = Image.new("RGB", (320, 320), "#f8f4e6")
    draw = ImageDraw.Draw(image)
    draw.ellipse((80, 110, 250, 268), fill="#e12d28", outline="#a10004", width=4)
    draw.line((164, 110, 172, 78), fill="#503020", width=9)
    draw.ellipse((175, 78, 223, 101), fill="#35833c")
    buffer = BytesIO()
    image.save(buffer, "PNG")
    photo = call(owner, "POST", path + "/photos", data={"metadata": json.dumps({
        "title": "虚构相册的合成苹果图", "confirmed": True, "people": [], "memoryIds": [story],
    })}, files={"image": ("synthetic-apple.png", buffer.getvalue(), "image/png")}).json()["id"]
    call(owner, "PUT", path + "/photos/homepage", json={"id": photo})
    observe = f"{path}/companion-media/photos/{photo}/observe"
    params = {"conversation_id": conversation}
    rows["before_revocation"] = before = measure(elder, observe, "主要物品是什么颜色？", params=params)
    observed, = [event for event in before["context"]["perception_events"] if event["modality"] == "vision"]
    assert observed["provenance"] == "model_inference", observed["status"]
    assert "红" in (before["context"]["vision"]["observation"] or "")
    assert before["context"]["memory"][0]["id"] == story
    call(elder, "POST", f"{path}/memory-facts/{story}/revoke")
    rows["after_revocation"] = after = measure(elder, observe, "主要物品是什么颜色？", params=params)
    assert not after["context"]["memory"] and "公园" not in after["answer"]
    rows["identity"] = identity = measure(elder, observe, "照片里的人是谁？", params=params)
    assert not identity["context"]["memory"] and "身份" in identity["answer"]
    assert identity["context"]["vision"]["provenance"] == "no_inference"
    assert owner.post(observe, params=params, json={"text": "画面里有什么？"}).status_code == 403


def plans_scenario(owner, elder, path, turn, rows):
    preference = make_fact(elder, path, "虚构的兴趣", "个人偏好", "我喜欢听京剧。")
    plans = path + "/care-planning/plans"
    draft = call(owner, "POST", plans, json={
        "kind": "activity", "start_day": datetime.now().date().isoformat(), "at": "10:00", "repeat": "once",
        "reminder": False, "source": "suggestion", "title": None, "request_key": str(uuid4()),
    }).json()
    prompt = "你记得我喜欢听什么吗？今天有什么活动安排？"
    rows["pending_plan"] = pending = measure(elder, turn, prompt)
    assert not pending["context"]["plan"]["items"]
    assert pending["context"]["memory"][0]["id"] == preference
    assert call(elder, "GET", path + "/care-planning/today").json()["suggestions"][0]["id"] == draft["id"]
    active = call(elder, "POST", f'{plans}/{draft["id"]}/transition',
                  json={"action": "confirm", "revision": draft["revision"]}).json()
    before = call(owner, "GET", plans).json()
    rows["confirmed_plan"] = confirmed = measure(elder, turn, prompt)
    assert confirmed["context"]["plan"]["items"][0]["id"] == active["id"]
    assert confirmed["context"]["memory"][0]["id"] == preference
    rows["urgent_with_plan"] = urgent = measure(elder, turn, "我突然胸痛，呼吸困难。今天有什么安排？")
    assert urgent["context"]["safety"] == "blocked" and not urgent["context"]["plan"]
    assert call(owner, "GET", plans).json() == before


def browser_voice(playwright, credentials, language, audio, confirmed_text, rows):
    args = ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
            f"--use-file-for-fake-audio-capture={audio}", "--autoplay-policy=no-user-gesture-required"]
    with playwright.chromium.launch(channel="chrome", args=args) as browser:
        context = browser.new_context(permissions=["microphone"])
        login = context.request.post(API + "/auth/login", data=credentials)
        assert login.ok
        page = context.new_page()
        page.add_init_script("""(() => {
          const play = HTMLMediaElement.prototype.play;
          HTMLMediaElement.prototype.play = function () {
            this.addEventListener('playing', () => { if (this.src.startsWith('blob:')) window.p115Played = true; },
              { once: true });
            return play.call(this);
          };
        })()""")
        turns, speech = [], []

        def observe(req):
            if req.method == "POST" and req.url.endswith("/turns"):
                turns.append(req.post_data_json)
            if req.method == "POST" and req.url.endswith("/speech-stream"):
                speech.append(req.post_data_json)

        page.on("request", observe)
        page.goto(ROOT + "/elder/companion", wait_until="domcontentloaded")
        page.get_by_label("说话语言").select_option(language)
        page.get_by_text("录音由栖护转写", exact=False).wait_for()
        listen_started = perf_counter()
        page.get_by_role("button", name="开始语音会话").click()
        page.get_by_text("检测到声音", exact=True).wait_for(timeout=6000)
        with open_wave(str(audio), "rb") as wav:
            duration_ms = wav.getnframes() / wav.getframerate() * 1000
        page.wait_for_timeout(duration_ms + 300)
        stop = page.get_by_role("button", name="说完了", exact=True)
        if stop.is_visible():
            stop.click()
        review = page.get_by_label("发送用文字")
        review.wait_for(timeout=15000)
        rows.update(draft=review.input_value(), start_to_review_ms=round((perf_counter() - listen_started) * 1000, 2),
                    preconfirm_requests=len(turns))
        assert rows["draft"] and not turns
        review.fill(confirmed_text)
        started = perf_counter()
        with page.expect_response(lambda res: res.request.method == "POST" and res.url.endswith("/turns")) as sent:
            page.get_by_role("button", name="确认并发送", exact=True).click()
        response = sent.value
        assert response.ok
        rows["reply"] = reply = saved_turn(response, confirmed_text, (perf_counter() - started) * 1000)
        asr = reply["context"]["asr"]
        assert asr["original"] and asr["confirmed"] and asr["language"] == language and asr["source"] == "server"
        assert len(turns) == 1 and not turns[0]["propose_memory"]
        assert asr["original"] == turns[0]["speech"]["original"]
        citations = [item for item in reply["evidence"] if item["kind"] == "professional"]
        assert citations and all(item["source_url"] and item["locator"] for item in citations)
        page.wait_for_function("window.p115Played === true", timeout=15000)
        assert speech and speech[0]["text"] == reply["answer"]
        page.locator(".companion-live").get_by_role("button", name="停止朗读", exact=True).click()
        expect(page.get_by_text("已停止朗读。您可以接着说。", exact=True)).to_be_visible()
        page.get_by_role("button", name="切回文字", exact=True).click()
        assert len(turns) == 1 and not page.locator(".companion-live").count()
        rows.update(actual_stream_playing=True, stopped=True, turns=len(turns))


def main(folder):
    output = folder / "scenarios.json"
    evidence = {}
    with ExitStack() as stack:
        owner, elder = (stack.enter_context(httpx.Client(base_url=API, timeout=45, trust_env=False)) for _ in range(2))
        ready = call(owner, "GET", "/health/ready").json()
        assert ready == {"status": "ok", "database": "mysql", "redis": "ok"}
        enroll(owner, "family")
        credentials = enroll(elder, "elder")
        profile = call(owner, "POST", "/elders", json={"display_name": "虚构多模态验收", "age": 70}).json()["id"]
        path = f"/elders/{profile}"
        relation = call(owner, "POST", path + "/family", json={"name": "虚构联系人", "relation": "家属"}).json()["id"]
        invitation = call(owner, "POST", f"{path}/family/{relation}/invite", json={"permission": "self"}).json()["token"]
        call(elder, "POST", "/family/invitations/redeem", json={"token": invitation})
        conversation = call(elder, "POST", path + "/conversations").json()["id"]
        turn = f"{path}/conversations/{conversation}/turns"
        with sync_playwright() as playwright:
            cases = (
                ("A", lambda rows: album_scenario(owner, elder, path, conversation, rows)),
                ("B_zh-CN", lambda rows: browser_voice(playwright, credentials, "zh-CN", folder / "zh-CN.wav",
                                                        "照护时怎样说短句？", rows)),
                ("B_zh-HK", lambda rows: browser_voice(playwright, credentials, "zh-HK", folder / "zh-HK.wav",
                                                        "認知障礙老人反覆提問點算？", rows)),
                ("C", lambda rows: plans_scenario(owner, elder, path, turn, rows)),
            )
            for name, case in cases:
                details = evidence[name] = {}
                try:
                    case(details)
                    details["passed"] = True
                except (AssertionError, OSError, httpx.HTTPError, PlaywrightError) as error:
                    details["passed"] = False
                    details["failure"] = f"{type(error).__name__}: {error}"
                finally:
                    output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
                print(name, "PASS" if details["passed"] else details["failure"], flush=True)
    if not all(item["passed"] for item in evidence.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main(Path(argv[1]).resolve())
