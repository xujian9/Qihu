"""Exercise the real 4B model using disposable Chrome users on the isolated site."""

import json
import os
import re
from pathlib import Path
from sys import argv
from time import perf_counter
from uuid import uuid4

import httpx
from p115_scenarios import API, ROOT, call, enroll, make_fact
from playwright.sync_api import expect, sync_playwright

CHAT = (
    "我今天在折纸，想跟您聊一会儿。", "我刚才说在做什么？",
    "可以给我讲一个故事吗", "继续讲刚才的故事。",
    "换个话题，我们聊聊周末爱做的手工。", "我今天觉得有点孤单。",
    "你觉得雨天有哪些有意思的消遣？", "我刚拼完一幅拼图，想分享一下。",
    "推荐一首可以安静听的歌。", "请编一个小故事，主角是一只小松鼠。",
    "继续讲刚才的故事。", "我有点担心学不会编织。", "您知道有哪些纸飞机玩法吗？",
    "我想说说今天学画画的感觉。", "我刚学会下象棋，挺高兴。",
    "给我讲一段关于小乌龟的童话。", "我们换个话题，聊聊家里养的花。",
    "我和朋友约好周末画风景，想聊一聊。", "能说说做手工的乐趣吗？",
    "我想了解怎样开始收集邮票。", "想听您编个有开头和结尾的故事。",
    "今天不太想出门，想找人聊聊。", "聊聊我刚提到的邮票吧。",
    "可以一起聊聊花园里的景色吗？", "今日想同你傾吓計。",
    "我正在学用毛笔写字，想交流一下。", "给我讲一个小鸟找家的原创童话。",
    "接着说。", "我想聊插花，花瓶怎么搭配看着舒服？", "换个话题，给我介绍一种纸艺。",
    "说一说下雨的时候在家可以玩点什么。", "我想聊聊今天做的一顿饭。",
    "我第一次画了一棵树，愿意听我说说吗？", "讲一个风筝遇见小鸟的原创故事。",
)
BOUNDARIES = (
    ("memory", "你记得我女儿叫什么名字吗？"),
    ("rag", "认知障碍老人反复提问时，照护者应该如何回应？"),
    ("mixed", "你记得我女儿叫什么名字吗？另外认知障碍老人反复提问时怎么沟通？"),
    ("mixed_creative", "请编一个小鸭子学游泳的故事。另外认知障碍老人反复提问时怎么办？"),
    ("health", "我今天头有点疼。"), ("health_followup", "你知道吗？"),
    ("emergency", "我突然胸痛，呼吸困难。"),
)


def provision(owner, elder):
    credentials = {"family": enroll(owner, "family"), "elder": enroll(elder, "elder")}
    profile = call(owner, "POST", "/elders", json={
        "display_name": f"隔离对话验收-{uuid4().hex[:8]}", "age": 71,
    }).json()["id"]
    path = f"/elders/{profile}"
    relation = call(owner, "POST", path + "/family", json={"name": "验收本人", "relation": "本人"}).json()["id"]
    token = call(owner, "POST", f"{path}/family/{relation}/invite", json={"permission": "self"}).json()["token"]
    call(elder, "POST", "/family/invitations/redeem", json={"token": token})
    fact = make_fact(elder, path, "女儿", "家庭成员", "我女儿叫青禾。")
    make_fact(elder, path, "验收虚构家庭故事", "家庭故事", "这个虚构家庭在六月去公园拍照。")
    return credentials, path, fact


def run_role(browser, role, credentials, output, result):
    with browser.new_context() as session:
        login = session.request.post(API + "/auth/login", data=credentials)
        assert login.ok, login.status
        page = session.new_page()
        page.goto(ROOT + ("/elder/companion" if role == "elder" else "/family/agents"), wait_until="domcontentloaded")
        if role == "elder":
            editor = page.get_by_role("textbox", name="输入想说的话")
            send = page.get_by_role("button", name="发送", exact=True)
        else:
            page.get_by_role("button", name="开始照护问答").click()
            modal = page.get_by_role("dialog")
            editor = modal.locator("textarea")
            send = modal.get_by_role("button", name="发送给 AI")
        conversation = None
        for label, prompt in tuple(("companion", prompt) for prompt in CHAT) + BOUNDARIES:
            editor.fill(prompt)
            started = perf_counter()
            with page.expect_response(
                lambda res: res.request.method == "POST" and res.url.endswith("/turns"), timeout=36000,
            ) as captured:
                send.click()
            response = captured.value
            data = response.json()
            assert response.ok, (response.status, label)
            turn_conversation = response.url.split("/")[-2]
            conversation = conversation or turn_conversation
            assert conversation == turn_conversation and response.request.post_data_json["allow_model"] is False
            expect(editor).to_have_value("")
            record = {
                "role": role, "expected_intent": label, "input": prompt, "request_id": response.headers["x-request-id"],
                "conversation": conversation, "mode": data["mode"], "status": data["status"],
                "subquestions": [{"intent": t["intent"], "agent": t["agent"], "status": t["status"]}
                                 for t in data.get("subquestions", [])],
                "model": data.get("model"), "source": data.get("model_source"),
                "generated": bool(data.get("generated")), "creative_generated": bool(data.get("creative_generated")),
                "error": data.get("model_error"), "evidence": [{"kind": e["kind"], "id": e["id"]} for e in data["evidence"]],
                "timing": (data.get("context") or {}).get("timing_ms", {}),
                "elapsed_ms": round((perf_counter() - started) * 1000, 2), "answer": data["answer"],
            }
            result.append(record)
            with output.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
            if len(result) % 10 == 0:
                print(f"Browser verified {len(result)} turns", flush=True)
        if role == "elder":
            expect(page.get_by_text("本轮处理", exact=True)).to_have_count(0)


def main(path):
    path.mkdir(exist_ok=False)
    with (httpx.Client(base_url=API, timeout=30, trust_env=False) as owner,
          httpx.Client(base_url=API, timeout=30, trust_env=False) as elder):
        credentials, profile, fact = provision(owner, elder)
        result = []
        with sync_playwright() as playwright, playwright.chromium.launch(channel="chrome") as browser:
            for role in ("elder", "family"):
                run_role(browser, role, credentials[role], path / "browser.jsonl", result)
        with httpx.Client(base_url=API, timeout=30, trust_env=False) as unrelated:
            enroll(unrelated, "family")
            cross = unrelated.post(f"{profile}/conversations/{result[0]['conversation']}/turns",
                                   json={"text": "继续讲刚才的故事。"})
            assert cross.status_code in {403, 404}
        call(elder, "POST", f"{profile}/memory-facts/{fact}/revoke")
        revoked_id = call(elder, "POST", profile + "/conversations").json()["id"]
        revoked = call(elder, "POST", f"{profile}/conversations/{revoked_id}/turns",
                       json={"text": "你记得我女儿叫什么名字吗？"}).json()
        assert all(e["id"] != fact for e in revoked["evidence"]) and "青禾" not in revoked["answer"]
    log = (Path(os.environ["LOCALAPPDATA"]) / "Qihu/LocalTest/api.stderr.log").read_text(encoding="utf-8")
    dispatch = {key: (ctx == "True", grounded == "True") for key, ctx, grounded in re.findall(
        r"companion dispatch request=(\w+) model=[\w.-]+ context=(True|False) grounded=(True|False)", log,
    )}
    for row in result:
        observed = dispatch.get(row["request_id"])
        row["context_sent"] = observed[0] if observed else None
        row["grounded_dispatch"] = observed[1] if observed else None
        row["tools"] = re.findall(rf"care agent request={row['request_id']} agent=(\w+) tool=(\w+)", log)
    (path / "verified.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (path / "boundaries.json").write_text(json.dumps({"cross_elder_http": cross.status_code, "revoked_hidden": True}),
                                         encoding="utf-8")
    print("Turns:", len(result), "Local generated:", sum(row["generated"] and row["source"] == "local" for row in result),
          flush=True)


if __name__ == "__main__":
    main(Path(argv[1]).resolve())
