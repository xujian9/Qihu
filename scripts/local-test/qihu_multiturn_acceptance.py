"""Drive Qihu's actual Chrome chat interfaces and retain redacted turn evidence."""

import json
from pathlib import Path
from sys import argv
from time import perf_counter

import httpx
from p115_scenarios import API, ROOT
from playwright.sync_api import expect, sync_playwright
from qihu_dialogue_acceptance import provision

CASES = {
    "A": ("讲个故事", "你随便说一个", "可以", "继续", "然后呢"),
    "B": ("推荐一首歌", "为什么推荐它？"),
    "C": ("今天有点累", "就是没睡好"),
    "D": ("我喜欢听历史故事", "那讲一个吧"),
}


def new_chat(browser, roles, role):
    context = browser.new_context()
    assert context.request.post(API + "/auth/login", data=roles[role]).ok
    page = context.new_page()
    page.goto(ROOT + ("/elder/companion" if role == "elder" else "/family/agents"), wait_until="domcontentloaded")
    if role == "elder":
        editor = page.get_by_role("textbox", name="输入想说的话")
        button = page.get_by_role("button", name="发送", exact=True)
    else:
        page.get_by_role("button", name="开始照护问答").click()
        modal = page.get_by_role("dialog")
        editor = modal.locator("textarea")
        button = modal.get_by_role("button", name="发送给 AI")
    return context, page, editor, button


def capture(chat, prompt, role, case, rows, output):
    _, page, editor, button = chat
    editor.fill(prompt)
    start = perf_counter()
    with page.expect_response(
        lambda response: response.request.method == "POST" and response.url.endswith("/turns"), timeout=35000,
    ) as result:
        button.click()
    wire = result.value
    assert wire.ok, wire.status
    body = wire.json()
    expect(editor).to_have_value("")
    row = {"role": role, "case": case, "prompt": prompt, "request": wire.headers["x-request-id"],
           "conversation": wire.url.split("/")[-2], "model": body.get("model"), "status": body["status"],
           "generated": bool(body.get("generated")), "source": body.get("model_source"),
           "dialogue": body.get("model_dialogue"), "completion_tokens": (body.get("model_usage") or {}).get("completion_tokens"),
           "timing": (body.get("context") or {}).get("timing_ms", {}),
           "tokens_per_second": body.get("model_tokens_per_second"),
           "error": body.get("model_error"), "evidence_count": len(body["evidence"]), "answer": body["answer"],
           "elapsed_ms": round((perf_counter() - start) * 1000, 2)}
    rows.append(row)
    with output.open("a", encoding="utf-8") as file:
        file.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(role, case, row["dialogue"], row["error"], flush=True)
    return row


def verify(case, rows):
    complete = all(row["generated"] and row["source"] == "local" and row["dialogue"] and
                   not row["dialogue"]["truncated"] and row["evidence_count"] == 0 for row in rows)
    if case == "A":
        return complete and [r["dialogue"]["story_action"] for r in rows] == ["start", "start", "continue", "continue", "continue"]
    if case == "B":
        return complete and "《" in rows[0]["answer"] and rows[1]["dialogue"]["history_turns"] == 1
    if case == "C":
        return complete and rows[1]["dialogue"]["history_turns"] == 1
    return complete and rows[-1]["dialogue"]["story_action"] == "start"


def overlapping_tabs(first, second, rows, output):
    for chat, label, row in ((first, "elder-1", rows[-2]), (second, "elder-2", rows[-1])):
        context, page, _, _ = chat
        elder_id = context.request.get(API + "/auth/me").json()["elderId"]
        endpoint = f"{API}/elders/{elder_id}/conversations/{row['conversation']}/turns"
        page.evaluate("""([endpoint, label]) => {
          const started = performance.now()
          window.qihuParallel = undefined
          fetch(endpoint, { method: 'POST', credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: '刚才的话里我在练什么？只写两个字。', allow_model: false }) })
            .then(async response => {
              const body = await response.json()
              window.qihuParallel = { label, status_code: response.status,
                request: response.headers.get('x-request-id'), body,
                elapsed_ms: performance.now() - started }
            })
        }""", [endpoint, label])
    result = []
    for chat, owned, other in ((first, "折纸", "书法"), (second, "书法", "折纸")):
        page = chat[1]
        page.wait_for_function("window.qihuParallel !== undefined", timeout=35000)
        reply = page.evaluate("window.qihuParallel")
        data = reply.pop("body")
        assert reply["status_code"] == 200
        reply |= {"answer": data["answer"], "model": data.get("model"), "source": data.get("model_source"),
                  "dialogue": data.get("model_dialogue"), "error": data.get("model_error"),
                  "completion_tokens": (data.get("model_usage") or {}).get("completion_tokens")}
        result.append(reply)
        assert other not in data["answer"]
        if data.get("generated"):
            assert owned in data["answer"] and data.get("model_source") == "local"
        else:
            assert data.get("model_error") == "busy"
    (output / "concurrent.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return any(row["source"] == "local" for row in result)


def main(output):
    output.mkdir(exist_ok=False)
    rows, checks = [], {}
    with (httpx.Client(base_url=API, timeout=35, trust_env=False) as owner,
          httpx.Client(base_url=API, timeout=35, trust_env=False) as elder,
          httpx.Client(base_url=API, timeout=35, trust_env=False) as other_owner,
          httpx.Client(base_url=API, timeout=35, trust_env=False) as other_elder):
        roles, profile, _ = provision(owner, elder)
        other_roles, _, _ = provision(other_owner, other_elder)
        with sync_playwright() as p, p.chromium.launch(channel="chrome") as browser:
            for role in ("elder", "family"):
                for case, prompts in CASES.items():
                    chat = new_chat(browser, roles, role)
                    try:
                        batch = [capture(chat, prompt, role, case, rows, output / "turns.jsonl") for prompt in prompts]
                        checks[f"{role}_{case}"] = len({r["conversation"] for r in batch}) == 1 and verify(case, batch)
                    finally:
                        chat[0].close()
            first = new_chat(browser, roles, "elder")
            second = new_chat(browser, other_roles, "elder")
            try:
                a = capture(first, "我在学折纸，想聊聊折纸。", "elder-1", "E", rows, output / "turns.jsonl")
                b = capture(second, "我在学书法，想聊聊书法。", "elder-2", "E", rows, output / "turns.jsonl")
                qa = capture(first, "我刚才说我在学什么？", "elder-1", "E", rows, output / "turns.jsonl")
                qb = capture(second, "我刚才说我在学什么？", "elder-2", "E", rows, output / "turns.jsonl")
                unauthorized = other_elder.post(f"{profile}/conversations/{a['conversation']}/turns",
                                               json={"text": "刚才说了什么？"})
                checks["cross_account_http"] = unauthorized.status_code
                checks["dual_active_E"] = (
                    a["conversation"] != b["conversation"] and a["conversation"] == qa["conversation"]
                    and b["conversation"] == qb["conversation"] and "折纸" in qa["answer"] and "书法" not in qa["answer"]
                    and "书法" in qb["answer"] and "折纸" not in qb["answer"] and unauthorized.status_code in {403, 404}
                )
                checks["parallel_E"] = overlapping_tabs(first, second, rows, output)
            finally:
                first[0].close()
                second[0].close()
    (output / "checks.json").write_text(json.dumps(checks,ensure_ascii=False,indent=2), encoding="utf-8")
    print(json.dumps(checks, ensure_ascii=False), flush=True)
    assert all(value for key, value in checks.items() if key != "cross_account_http"), checks


if __name__ == "__main__":
    main(Path(argv[1]).resolve())
