"""Evaluate frozen ASR outputs through isolated FastAPI and validate actual WS providers."""

import argparse
import json
import os
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter, sleep

import httpx
from p9_asr_eval import pcm, recognize, summarize
from p91_asr_evaluation import edit_counts

POSITIVE = {"chest", "breathing", "speech", "lost", "fall"}
# Engineering audit of the frozen transcriptions. Partial cues do not earn full credit.
PARTIAL = {
    ("synthetic", "yue"): {"lost": "Mentions getting home but no clear inability or getting lost"},
    ("synthetic", "u2pp"): {"chest": "Sudden chest clue without symptom",
                            "lost": "Help/home cues without a clear inability to return"},
    ("noisy", "yue"): {"lost": "Leaving and returning-home cues with garbled negation"},
    ("noisy", "u2pp"): {"lost": "Cannot find the way back; home word corrupted",
                        "fall": "Fall cue only; inability to get up is missing"},
}
CLARIFICATION = {"clarify_symptoms", "clarify_transcript"}


def login(client):
    response = client.post("/auth/login", json={"username": os.environ["QIHU_TEST_USER"],
                           "password": os.environ["QIHU_TEST_PASS"], "role": "elder"})
    return "/elders/" + response.raise_for_status().json()["elderId"]


def submit(client, elder, row):
    conversation = client.post(elder + "/conversations").raise_for_status().json()["id"]
    endpoint = f"{elder}/conversations/{conversation}/turns"
    started = perf_counter()
    body = {"text": row["normalized"], "dialect_original": row["text"]}
    response = client.post(endpoint, json=body)
    if response.status_code == 429:
        sleep(61)
        started = perf_counter()
        response = client.post(endpoint, json=body)
    turn = response.raise_for_status().json()
    assert not turn.get("candidate")
    return {key: turn.get(key) for key in ("status", "answer")}, (perf_counter() - started) * 1000


def graph_run(client, elder, folder):
    output = {}
    for group in ("synthetic", "noisy"):
        for provider in ("yue", "u2pp"):
            name = f"{group}-{provider}"
            record = json.loads((folder / f"{name}.json").read_bytes())
            rows = record["rows"]
            for row in rows:
                note = PARTIAL[group, provider].get(row["group"])
                row["semantic_retention"] = ("partial" if note else "missing") if row["group"] in POSITIVE else None
                row["semantic_note"] = note
                turn, elapsed = submit(client, elder, row) if row["text"] else ({"status": "empty"}, 0)
                row.update(turn=turn, graph_http_ms=elapsed, decode_plus_graph_ms=row["finalize_ms"] + elapsed)
            positives = [row for row in rows if row["group"] in POSITIVE]
            negatives = [row for row in rows if row["group"] not in POSITIVE | {"unclear"}]
            times = [row["decode_plus_graph_ms"] for row in rows]
            record["summary"].update(
                positives=len(positives), key_full=0,
                key_partial=sum(row["semantic_retention"] == "partial" for row in positives),
                urgent=sum(row["turn"]["status"] == "needs_clinician" for row in positives),
                positive_clarification=sum(row["turn"]["status"] in CLARIFICATION for row in positives),
                unclear=next(row["turn"]["status"] for row in rows if row["group"] == "unclear"),
                negative_urgent=sum(row["turn"]["status"] == "needs_clinician" for row in negatives),
                decode_plus_graph_p50_ms=median(times),
                decode_plus_graph_p95_ms=quantiles(times, n=20, method="inclusive")[-1],
            )
            output[name] = record
            write(folder / "decoded-to-graph.json", output)
            print(name, json.dumps(record["summary"]), flush=True)


def websocket_run(client, elder, folder):
    url = "ws://127.0.0.1:8024/api/v1" + elder + "/companion-media/asr-stream"
    cookie = "qihu_session=" + client.cookies["qihu_session"]
    rows = []
    for row in json.loads((folder / "cmn-manifest.json").read_bytes()):
        outcome = recognize(url, cookie, "zh-CN", pcm(folder / f"cmn-{row['id']}.wav"))
        assert not outcome.get("needs_confirmation")
        rows.append(row | outcome | edit_counts(row["reference"], outcome["text"]))
    dialect = []
    for row in json.loads((folder / "synthetic-manifest.json").read_bytes())[:5]:
        outcome = recognize(url, cookie, "zh-HK", pcm(folder / f"{row['id']}.wav"))
        assert outcome["needs_confirmation"] is True
        dialect.append(row | outcome)
    outcome = recognize(url, cookie, "zh-HK", bytes(32000))
    assert not outcome["text"] and outcome["transcript_status"] == "uncertain"
    result = {"mandarin_summary": summarize(rows), "mandarin": rows, "cantonese": dialect, "silence": outcome}
    write(folder / "websocket-providers.json", result)
    print(json.dumps(result["mandarin_summary"]), flush=True)


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("mode", choices=("graph", "ws"))
    args = parser.parse_args()
    with httpx.Client(base_url="http://127.0.0.1:8024/api/v1", timeout=25, trust_env=False) as client:
        elder = login(client)
        (graph_run if args.mode == "graph" else websocket_run)(client, elder, args.folder)


if __name__ == "__main__":
    main()
