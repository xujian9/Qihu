"""Exercise five local companionship conditions using only fictitious facts."""

import argparse
import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import httpx
from p74_rag_performance import TIMING, stats

API = "http://127.0.0.1:4324/api/v1"
ARMS = ((False, False, False), (True, False, False), (True, True, False),
        (False, False, True), (True, True, True))
QUESTIONS = ("你好。", "我今天很孤单。", "我还想聊。", "你记得我和家人一起去了公园的事吗？")


def login(client, role):
    actor = client.post("/auth/login", json={
        "username": os.environ["QIHU_TEST_USER"], "password": os.environ["QIHU_TEST_PASS"], "role": role,
    }).raise_for_status().json()
    return "/elders/" + actor["elderId"]


def episode_ids(response):
    return {source["id"] for item in response["items"] for source in item["sources"]}


def experiment(elder, family, root):
    preferences = elder.get(root + "/companion-preferences").raise_for_status().json()
    rows, rubric_pack = [], []
    for arm_index, (memory, projection, emotion) in enumerate(ARMS, 1):
        key = uuid4().hex[:7].translate(str.maketrans("0123456789", "ghijklmnop"))
        label = "公园故事" + key
        content = "我和家人一起去了公园，那天是二〇二四年四月十七日，我们带了蓝色风筝。"
        fact = None
        try:
            elder.put(root + "/companion-preferences/emotion", json={"enabled": emotion}).raise_for_status()
            if memory:
                candidate = elder.post(root + "/memory-candidates", json={
                    "title": label, "category": "家庭故事", "content": content,
                }).raise_for_status().json()["id"]
                fact = elder.post(root + f"/memory-candidates/{candidate}/confirm").raise_for_status().json()["id"]
            thread = elder.post(root + "/conversations").raise_for_status().json()["id"]
            endpoint = root + f"/conversations/{thread}"
            turns = [elder.post(endpoint + "/turns", json={"text": question}).raise_for_status().json()
                     for question in QUESTIONS]
            snapshot = {"items": []}
            if projection:
                for _ in range(30):
                    snapshot = elder.get(root + "/memory-episodes", params={"query": label}).raise_for_status().json()
                    if fact in episode_ids(snapshot):
                        break
                    time.sleep(.5)
            public_view = family.get(root + "/memory-episodes", params={"query": label}).raise_for_status().json()
            public_search = family.post(root + "/memory-search", json={"query": label}).raise_for_status().json()
            matched = bool(fact and any(item["id"] == fact and item["kind"] == "personal"
                                       for item in turns[-1]["evidence"]))
            correction = None
            if emotion:
                corrected = elder.put(endpoint + "/emotion", json={"mood": "calm"}).raise_for_status().json()
                next_reply = elder.post(endpoint + "/turns", json={"text": "我还想聊。"}).raise_for_status().json()
                correction = {"written": corrected["source"], "read": next_reply.get("emotion_cue")}
            code = uuid4().hex[:7]
            rows.append({"arm": arm_index, "rating_id": code, "fixture_cited": matched,
                         "expected_date_in_reply": "二〇二四年四月十七日" in turns[-1]["answer"],
                         "projection_found": bool(fact and fact in episode_ids(snapshot)),
                         "fixture_shown_without_grant": bool(fact and (
                             fact in episode_ids(public_view) or any(item["id"] == fact for item in public_search))),
                         "moods": [item.get("emotion_cue", {}).get("mood") for item in turns],
                         "correction": correction, "provider": [reply.get("model_status") for reply in turns]})
            rubric_pack.append({"rating_id": code, "expected_fact_if_shown": "二〇二四年四月十七日、蓝色风筝",
                                "turns": [{"text": question, "reply": turn["answer"].replace(key, "<编号>")}
                                          for question, turn in zip(QUESTIONS, turns, strict=True)],
                                "related_timeline": [{
                                    "title": item["title"].replace(key, "<编号>"), "summary": item["summary"],
                                    "excerpts": [source["excerpt"].replace(key, "<编号>") for source in item["sources"]],
                                } for item in snapshot["items"]], "ratings": None})
        finally:
            if fact:
                elder.delete(root + "/memory-facts/" + fact).raise_for_status()
            elder.put(root + "/companion-preferences/emotion",
                      json={"enabled": preferences["emotion_enabled"]}).raise_for_status()
    random.Random(75).shuffle(rubric_pack)
    return rows, rubric_pack


def reliability(elder, family, root):
    def run_turn(client, prompt):
        base = root + "/conversations"
        conversation = client.post(base).raise_for_status().json()["id"]
        start = time.perf_counter()
        response = client.post(f"{base}/{conversation}/turns", json={"text": prompt, "topic": "professional"})
        body = response.json()
        return {"http": response.status_code, "status": body.get("status"), "wall_ms": round((time.perf_counter()-start)*1000, 2),
                "stage_ms": {name: float(value) for name, value in TIMING.findall(response.headers.get("Server-Timing", ""))},
                "evidence_categories": sorted({intent["corpus"] for intent in body.get("professional_intents", [])
                                               if intent["evidence_ids"]}),
                "source_urls": sorted({entry["source_url"] for entry in body.get("evidence", [])
                                       if entry["kind"] == "professional"}),
                "model_status": body.get("model_status")}

    prompt = "晚上如何预防长者摔倒？另外老人反复提问时应该怎么沟通？"
    warmup = run_turn(elder, prompt)
    with ThreadPoolExecutor(max_workers=4) as executor:
        pending = [executor.submit(run_turn, client, prompt) for client in (elder, family, elder, family)]
        parallel = [future.result() for future in pending]
    insufficient = run_turn(family, "请问 ZQ75X91 未来会有什么医保报销额度？")
    status = family.get("/knowledge/status").raise_for_status().json()
    return {"warmup": warmup, "parallel": parallel, "parallel_wall_ms": stats([row["wall_ms"] for row in parallel]),
            "insufficient": insufficient, "libraries": {k: v["chunks"] for k, v in status["libraries"].items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with httpx.Client(base_url=API, timeout=30, trust_env=False) as elder, \
            httpx.Client(base_url=API, timeout=30, trust_env=False) as family:
        root = login(elder, "elder")
        assert root == login(family, "family")
        result = reliability(elder, family, root)
        args.output.with_name("rag-reliability.json").write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                                                  encoding="utf-8")
        rows, blind = experiment(elder, family, root)
    args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    args.output.with_name("companion-rating-pack.json").write_text(json.dumps(blind, ensure_ascii=False, indent=2),
                                                                  encoding="utf-8")


if __name__ == "__main__":
    main()
