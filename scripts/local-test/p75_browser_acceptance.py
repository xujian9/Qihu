"""Use two isolated browser profiles with fictitious local fixtures."""

import argparse
import io
import json
from pathlib import Path
from secrets import token_urlsafe
from time import perf_counter
from uuid import uuid4

from PIL import Image
from playwright.sync_api import Error, sync_playwright

ROOT = "http://127.0.0.1:4324"
API = ROOT + "/api/v1"


def login(context, role):
    credentials = {"username": "p75-" + role + "-" + uuid4().hex[:10], "password": token_urlsafe(22), "role": role}
    check(context.request.post(API + "/auth/register", data=credentials | {"name": "隔离照片测试"}))
    return check(context.request.post(API + "/auth/login", data=credentials))


def check(response):
    if not response.ok:
        raise RuntimeError(f"HTTP {response.status} at {response.url}: {response.text()[:250]}")
    return response.json() if response.status != 204 else None


def run(browser):
    elderly, household = browser.new_context(), browser.new_context()
    for context in (elderly, household):
        context.add_init_script(
            """window.addEventListener('qihu-memory-view-invalidated',
            (event) => { window.qihuMemoryChecked = event.detail; });"""
        )
    elderly.add_init_script("""(() => {
      window.qihuNarration = 'idle';
      // 模拟播放器，以便确定页面在撤销时调用取消。实体扬声器另测。
      window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
      Object.defineProperties(window.speechSynthesis, {
        getVoices: { value: () => [{ name: 'QA', lang: 'zh-CN', localService: true }] },
        speak: { value: () => { window.qihuNarration = 'speaking'; } },
        cancel: { value: () => { window.qihuNarration = 'cancelled'; } },
      });
    })();""")
    login(elderly, "elder")
    login(household, "family")
    ereq, freq = elderly.request, household.request
    profile = check(freq.post(API + "/elders", data={"display_name": "隔离照片验收", "age": 70}))["id"]
    endpoint = API + "/elders/" + profile
    self_relation = check(freq.post(endpoint + "/family", data={"name": "照片验收本人", "relation": "本人"}))["id"]
    invitation = check(freq.post(endpoint + f"/family/{self_relation}/invite", data={"permission": "self"}))["token"]
    check(ereq.post(API + "/family/invitations/redeem", data={"token": invitation}))
    relatives = check(ereq.get(endpoint + "/family?size=100"))["items"]
    relation = next(row["id"] for row in relatives if row["linked"] and row["permission"] in {"owner", "manager", "viewer"}
                    and not row["revoked_at"])
    page, relative_page = elderly.new_page(), household.new_page()
    page.set_default_timeout(7000)
    relative_page.set_default_timeout(7000)
    identity = uuid4().hex[:7].translate(str.maketrans("0123456789", "ghijklmnop"))
    title = "验收虚构家庭故事" + identity
    old_text = "这个虚构家庭曾在四月去公园拍照。" + identity
    new_text = "这个虚构家庭在六月去公园拍照。" + identity
    fields = {"title": title, "category": "家庭故事", "content": old_text}
    rows = {}
    fact = photo = None
    previous = check(freq.get(endpoint + "/photos"))["homepageId"]
    try:
        candidate = check(ereq.post(endpoint + "/memory-candidates", data=fields))["id"]
        fact = check(ereq.post(endpoint + f"/memory-candidates/{candidate}/confirm"))["id"]
        fact_url = endpoint + f"/memory-facts/{fact}"
        share_url = fact_url + "/shares"

        def grant():
            check(ereq.post(share_url, data={"relation_id": relation}))

        def revoke():
            check(ereq.delete(share_url + "/" + relation))

        grant()
        buffer = io.BytesIO()
        Image.new("RGB", (240, 180), "#7ab1c6").save(buffer, format="PNG")
        photo = check(freq.post(endpoint + "/photos", multipart={
            "metadata": json.dumps({"title": "隔离合成图片", "confirmed": True, "memoryIds": [fact]}),
            "image": {"name": "test.png", "mimeType": "image/png", "buffer": buffer.getvalue()},
        }))["id"]
        check(freq.put(endpoint + "/photos/homepage", data={"id": photo}))
        page.goto(ROOT + "/elder/companion", wait_until="domcontentloaded")
        relative_page.goto(ROOT + "/family/memories", wait_until="domcontentloaded")
        page.wait_for_function("window.qihuMemoryChecked === true")
        relative_page.wait_for_function("window.qihuMemoryChecked === true")
        page.get_by_role("button", name="看故事", exact=True).click()
        page.get_by_text(old_text, exact=True).wait_for()
        locator = relative_page.locator(".memory-content").filter(has_text=old_text)
        locator.wait_for()
        print("Both devices displayed original story", flush=True)
        check(ereq.patch(fact_url, data=fields | {"content": new_text}))
        start = perf_counter()
        page.get_by_text(old_text, exact=True).wait_for(state="hidden", timeout=4500)
        rows["elder_photo_edit_clear_ms"] = round((perf_counter() - start) * 1000, 2)
        locator.wait_for(state="hidden", timeout=4500)
        updated = check(ereq.post(endpoint + f"/companion-media/photos/{photo}/question", data={"text": "看照片故事"}))
        assert updated["answer"] == new_text
        assert not relative_page.get_by_text(new_text, exact=True).count()
        rows["edit_old_share_invalidated"] = True
        print("Edit revoked earlier share and served the new version", flush=True)
        rows["family_share_clear_ms"] = []
        for _ in range(3):
            grant()
            locator = relative_page.locator(".memory-content").filter(has_text=new_text)
            locator.wait_for()
            revoke()
            start = perf_counter()
            locator.wait_for(state="hidden", timeout=4500)
            rows["family_share_clear_ms"].append(round((perf_counter() - start) * 1000, 2))
            fresh = check(freq.post(endpoint + "/memory-search", data={"query": title}))
            assert all(row["id"] != fact for row in fresh)
        print("Share removed on screen and from the API (three trials)", flush=True)
        grant()
        locator.wait_for()
        household.set_offline(True)
        relative_page.evaluate("window.dispatchEvent(new Event('offline'))")
        locator.wait_for(state="hidden", timeout=4500)
        relative_page.wait_for_function("window.qihuMemoryChecked === false")
        print("Offline cleared browser view", flush=True)
        revoke()
        household.set_offline(False)
        relative_page.evaluate("window.dispatchEvent(new Event('online'))")
        relative_page.wait_for_function("window.qihuMemoryChecked === true", timeout=14000)
        assert not locator.count()
        rows["offline_clear_reconnect_no_restore"] = True
        print("Reconnected and rechecked, without restoring revoked material", flush=True)
        page.goto(ROOT + "/elder/chat", wait_until="domcontentloaded")
        page.wait_for_function("window.qihuMemoryChecked === true")
        page.locator("button.elder-photo-open").click()
        page.get_by_role("button", name="查看已确认的回忆").click()
        page.get_by_text(new_text, exact=True).wait_for()
        print("Narration test opened the photo story", flush=True)
        page.get_by_role("button", name="听 AI 介绍这张照片").click()
        page.wait_for_function("window.qihuNarration === 'speaking'")
        check(ereq.post(fact_url + "/revoke"))
        start = perf_counter()
        page.wait_for_function("window.qihuNarration === 'cancelled'", timeout=4500)
        assert not page.get_by_text(new_text, exact=True).count()
        rows["elder_photo_revoke_clear_ms"] = round((perf_counter() - start) * 1000, 2)
        rows["narration_mock_cancelled"] = True
        photo_url = endpoint + f"/companion-media/photos/{photo}/observe"
        identity_result = check(ereq.post(photo_url, data={"text": "这张照片里的人是谁？"}))
        assert identity_result["status"] == "unsupported"
        forbidden = freq.post(photo_url, data={"text": "这里有什么物品？"})
        assert forbidden.status in (403, 404)
        rows["identity_induction_status"] = identity_result["status"]
        rows["wrong_role_photo_observe_http"] = forbidden.status
        rows["providers"] = check(ereq.get(endpoint + "/companion-media"))
        return rows
    finally:
        if photo:
            check(freq.put(endpoint + "/photos/homepage", data={"id": previous}))
            check(freq.delete(endpoint + f"/photos/{photo}"))
        if fact:
            check(ereq.delete(endpoint + f"/memory-facts/{fact}"))
        elderly.close()
        household.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    results = {}
    with sync_playwright() as pw:
        for channel in ("chrome", "msedge"):
            with pw.chromium.launch(channel=channel, headless=True) as browser:
                try:
                    results[channel] = run(browser)
                except (AssertionError, RuntimeError, Error) as error:
                    results[channel] = {"error": str(error)}
                args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=True))


if __name__ == "__main__":
    main()
