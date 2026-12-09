"""Run the frozen P4.8 evidence benchmark against the loopback test service."""

import argparse
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]


def catalog():
    result = {}
    for path in (ROOT / "data/rag/indexes").glob("*active.json"):
        manifest = json.loads(path.read_bytes())
        documents = {doc["id"]: doc for doc in manifest["documents"]}
        chunks, = (ROOT / "data/rag/chunks").glob(f"*{manifest['release']}.json")
        for chunk in json.loads(chunks.read_bytes()):
            doc = documents[chunk["document_id"]]
            result[chunk["id"]] = (manifest.get("corpus", "medical_knowledge"), doc["source_url"], chunk["page"],
                                   chunk.get("locator") or f"PDF 第 {chunk['page']} 页", chunk["text"])
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    path = ROOT / "backend/tests/fixtures/p48_rag_holdout.json"
    frozen = path.read_bytes()
    digest = hashlib.sha256(frozen).hexdigest()
    if digest != path.with_suffix(".sha256").read_text(encoding="ascii").split()[0]:
        raise RuntimeError("Frozen benchmark hash mismatch")
    corpus = catalog()
    rows, groups = [], defaultdict(list)
    with httpx.Client(base_url="http://127.0.0.1:4324/api/v1", timeout=30, trust_env=False) as api:
        api.post("/auth/login", json={
            "username": os.environ["QH_FAMILY_USER"], "password": os.environ["QH_FAMILY_PASS"], "role": "family",
        }).raise_for_status()
        status = api.get("/knowledge/status").raise_for_status().json()
        assert all(item["ready"] for item in status["libraries"].values())
        assert sum(item["chunks"] for item in status["libraries"].values()) == len(corpus) == 262
        for case in json.loads(frozen)["cases"]:
            gold = [set(item if isinstance(item, list) else [item]) for item in case["gold"]]
            assert all(group <= corpus.keys() for group in gold)
            labels = sorted({corpus[key][0] for group in gold for key in group})
            reply = api.post("/knowledge/agent-query", json={"query": case["query"], "corpus": "all", "top_k": 5})
            data = reply.raise_for_status().json()
            top = {item["id"] for item in data["items"]}
            evidence = {item["id"]: item for item in data["evidence"]}
            bindings = {item["id"]: set(item["evidence_ids"]) for item in data["intents"]}
            bound, traceable = set(), set()
            for claim in data["claims"]:
                key = claim["evidence_id"]
                if key not in evidence or key not in bindings.get(claim["intent_id"], set()):
                    continue
                bound.add(key)
                item = evidence[key]
                c, url, page, locator, text = corpus[key]
                if (item["corpus"], item["source_url"], item["page"], item["locator"], item["text"]) == (c, url, page, locator, text) and claim["text"] == text:
                    traceable.add(key)
            row = {
                "id": case["id"], "corpora": labels, "status": data["status"], "latency_ms": data["latency_ms"],
                "n": len(gold), "top_hits": sum(bool(group & top) for group in gold),
                "bound_hits": sum(bool(group & bound) for group in gold),
                "citation_hits": sum(bool(group & traceable) for group in gold),
                "top_ids": sorted(top), "bound_ids": sorted(bound), "traceable_ids": sorted(traceable),
                "expected_missing": [sorted(group) for group in gold if not group & traceable],
            }
            groups[" + ".join(labels)].append(row)
            rows.append(row)
    report = {"fixture_sha256": digest, "rows": rows, "groups": {
        group: {"n": len(items), "incomplete": sum(row["citation_hits"] != row["n"] for row in items)}
        for group, items in groups.items()
    }}
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
    print({key: sum(row[key] for row in rows) for key in ("n", "top_hits", "bound_hits", "citation_hits")})
    print({key: sum(row[key] == row["n"] for row in rows) for key in ("top_hits", "bound_hits", "citation_hits")})


if __name__ == "__main__":
    main()
