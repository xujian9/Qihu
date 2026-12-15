"""Real Chrome checks for long local dialogue, speech, and process recovery."""

import json
import os
from pathlib import Path
from sys import argv
from time import monotonic, sleep

import httpx
import psutil
from p115_scenarios import API, call
from playwright.sync_api import Error, sync_playwright
from qihu_dialogue_acceptance import provision
from qihu_multiturn_acceptance import capture, new_chat

PROMPTS = (
    "这段聊天先从折纸说起，我选的是蓝色纸。",
    "今天想做一点简单手工。", "先从容易的动作说起。", "我把纸放在桌上了。",
    "做手工时可以慢一点。", "我想练习把边对齐。", "手工做好后想放桌上。", "我喜欢安静地做这个。",
    "歇一小会儿再继续。", "这段聊天最开始我说选的是什么颜色的纸？",
    "我现在想试一试小纸船。", "折得慢也挺有意思。", "我准备把它放在书架上。", "聊聊纸船的形状。",
    "大船小船各有意思。", "我喜欢比较简单的做法。", "我想多试两次。", "今天慢慢做就好。",
    "说说把纸摊平的方法。", "这段聊天最开始我说选的是什么颜色的纸？",
    "现在想做一只纸鹤。", "手工可以一步一步来。", "我折好一个角。", "我还想让两边一样长。",
    "桌子上留一点空间会更好。", "先练个简单的形状。", "我想把做好的都收在盒子里。",
    "今天的手工差不多了。", "我想以后再练习。", "这段聊天最开始我说选的是什么颜色的纸？",
    "最后聊聊纸做的小花。", "说一句话结束今天的手工聊天。",
)
ROOT = Path(os.environ["LOCALAPPDATA"]) / "Qihu/LocalTest"


def native_worker():
    owner = next(c.pid for c in psutil.net_connections(kind="tcp")
                 if c.status == psutil.CONN_LISTEN and c.laddr.port == 8075 and c.pid)
    worker = psutil.Process(owner)
    parent = worker.parent()
    assert worker.name() == "llama-server.exe" and parent and any(
        Path(arg).name == "chat4b_supervisor.py" for arg in parent.cmdline()
    )
    registered = json.loads((ROOT / "web-processes.json").read_text(encoding="utf-8-sig"))
    assert parent.pid in {entry["id"] for entry in registered}
    return worker


def speech(chat, reply):
    page = chat[1]
    page.evaluate("""() => {
      const play = HTMLMediaElement.prototype.play
      HTMLMediaElement.prototype.play = function () {
        this.addEventListener('playing', () => {
          if (this.src.startsWith('blob:')) window.qihuSpeechPlayed = true
        }, { once: true })
        return play.call(this)
      }
    }""")
    button = page.get_by_role("button", name="听这条回复").last
    with page.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/speech-stream")) as res:
        button.click()
    response = res.value
    payload = response.request.post_data_json
    assert response.ok and payload["text"].strip() == reply["answer"].strip()
    page.wait_for_function("window.qihuSpeechPlayed === true", timeout=12000)
    return {"request": response.headers["x-request-id"], "same_text": True, "browser_playing": True}


def main(output, fault):
    output.mkdir(exist_ok=False)
    rows, evidence = [], {}
    with (httpx.Client(base_url=API, timeout=40, trust_env=False) as owner,
          httpx.Client(base_url=API, timeout=40, trust_env=False) as elder):
        roles, path, fact = provision(owner, elder)
        with sync_playwright() as p, p.chromium.launch(channel="chrome") as browser:
            chat = new_chat(browser, roles, "elder")
            for index, prompt in enumerate(PROMPTS, 1):
                row = capture(chat, prompt, "elder", f"L{index:02}", rows, output / "turns.jsonl")
                assert not row["evidence_count"], index
                if index in {10, 20, 30}:
                    evidence[f"checkpoint_{index}"] = row["generated"] and "蓝色" in row["answer"]
            try:
                evidence["speech"] = speech(chat, rows[-1])
            except (Error, AssertionError) as exc:
                evidence["speech"] = {"passed": False, "error_type": type(exc).__name__}
            conversation = rows[-1]["conversation"]
            elder.cookies.clear()
            for cookie in chat[0].cookies(API):
                elder.cookies.set(cookie["name"], cookie["value"], domain=cookie["domain"], path=cookie["path"])
            chat[0].close()
            family = new_chat(browser, roles, "family")
            capture(family, "我今天喜欢练习书法，您愿意陪我聊聊吗？", "family", "F", rows, output / "turns.jsonl")
            evidence["family_context"] = capture(family, "我刚才提到什么活动？", "family", "F", rows,
                                                 output / "turns.jsonl")["answer"]
            family[0].close()
        endpoint = f"{path}/conversations/{conversation}/turns"
        if fault:
            worker = native_worker()
            previous = worker.pid
            started = monotonic()
            worker.terminate()
            worker.wait(6)
            degraded = call(elder, "POST", endpoint, json={"text": "我今天想聊一聊手工。"}).json()
            assert degraded.get("model_error") in {"network", "upstream", "timeout"} and not degraded.get("generated")
            while monotonic() - started < 65:
                try:
                    new = native_worker()
                    if new.pid != previous:
                        recovered = call(elder, "POST", endpoint, json={"text": "这段聊天最开始我说选的是什么颜色的纸？"}).json()
                        if recovered.get("generated"):
                            break
                except (StopIteration, psutil.NoSuchProcess):
                    pass
                sleep(2)
            else:
                raise AssertionError("native worker failed to recover")
            evidence["restart"] = {"before": previous, "after": new.pid, "seconds": round(monotonic()-started, 2),
                                   "during": degraded["model_error"], "preserved": "蓝色" in recovered["answer"],
                                   "recovered_answer": recovered["answer"], "history_turns":
                                   recovered.get("model_dialogue", {}).get("history_turns")}
        authorized = call(elder, "POST", endpoint, json={"text": "你记得我女儿叫什么名字吗？"}).json()
        call(elder, "POST", f"{path}/memory-facts/{fact}/revoke")
        revoked = call(elder, "POST", endpoint, json={"text": "你记得我女儿叫什么名字吗？"}).json()
        evidence["recall_permission"] = {
            "before": any(item["id"] == fact for item in authorized["evidence"]),
            "after": any(item["id"] == fact for item in revoked["evidence"]),
        }
    (output / "checks.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    for checkpoint in (10, 20, 30):
        assert evidence[f"checkpoint_{checkpoint}"], evidence
    assert "书法" in evidence["family_context"] and evidence["recall_permission"] == {"before": True, "after": False}
    assert evidence["speech"].get("browser_playing") and (not fault or evidence["restart"]["preserved"]), evidence


if __name__ == "__main__":
    main(Path(argv[1]), "--fault" in argv)
