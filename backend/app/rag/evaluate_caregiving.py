import argparse
import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from app.rag.build import publish
from app.rag.caregiving import APPROVALS, approved_passages, read_body
from app.rag.corpora import CAREGIVING, MEDICAL
from app.rag.retrieve import CombinedRetrieval, answer, engine, read_manifest
from app.rag.settings import root


def evaluate(base: Path):
    cases = json.loads(Path(__file__).with_name("caregiving_eval_cases.json").read_text(encoding="utf-8"))
    approvals = json.loads(APPROVALS.read_text(encoding="utf-8"))
    manifests = {name: read_manifest(base, name) for name in (MEDICAL, CAREGIVING)}
    care = manifests[CAREGIVING]
    docs = {row["id"]: row for row in care["documents"] if row["review"] == "approved" and row["chunks"]}
    raw = {
        key: {
            (page, locator, text)
            for page, locator, text, _ in approved_passages(
                *read_body(base / "raw" / CAREGIVING / document["file"]), approvals[document["catalog_id"]]
            )
        }
        for key, document in docs.items()
    }
    retrievers = {name: engine(base, manifest) for name, manifest in manifests.items()}
    combined = CombinedRetrieval(retrievers)
    retrievers[CAREGIVING].search("居家照护", 1)  # warm the Chroma and model paths before measuring
    retrievers[MEDICAL].search("认知障碍", 1)

    def gold_matches(case, hit):
        return hit["document_id"] in docs and any(
            docs[hit["document_id"]]["catalog_id"] == identifier and marker.casefold() in hit["text"].casefold()
            for identifier, marker in case["gold"]
        )

    def licensed_citation(hit):
        key = hit["document_id"]
        doc = docs.get(key)
        return (
            bool(doc)
            and (hit["page"], hit["locator"], hit["text"]) in raw[key]
            and all(hit[field] == doc[field] for field in ("source_url", "file", "publisher", "attribution"))
        )

    rows = []
    for case in cases:
        query = case["query"]
        if "expected" in case:
            result = answer(query, retrievers[CAREGIVING], include_care=True)
            rows.append(
                case
                | {
                    "answer_status": result["status"],
                    "passed": result["status"] == case["expected"] and not result["evidence"],
                }
            )
            continue
        started = perf_counter()
        hits = retrievers[CAREGIVING].search(query, 5)
        elapsed = round((perf_counter() - started) * 1000, 3)
        mixed = combined.search(query, 5)
        topic_hits = retrievers[CAREGIVING].search(query, 5, case["topic"])
        if not all(case["topic"] in hit["topics"] for hit in topic_hits):
            raise RuntimeError("照护主题筛选返回了其他主题")
        result = answer(query, retrievers[CAREGIVING], include_care=True)
        gold_locations = {
            (identifier, marker)
            for identifier, marker in case["gold"]
            if any(
                docs[key]["catalog_id"] == identifier
                and any(marker.casefold() in item[2].casefold() for item in raw[key])
                for key in raw
            )
        }
        if gold_locations != {tuple(pair) for pair in case["gold"]}:
            raise ValueError(f"{case['id']} 题标准证据与原文不符")
        rank = next((i for i, hit in enumerate(hits, 1) if gold_matches(case, hit)), None)
        rows.append(
            case
            | {
                "rank": rank,
                "mixed_hit_at_5": any(gold_matches(case, hit) for hit in mixed),
                "filtered_hit_at_5": any(gold_matches(case, hit) for hit in topic_hits),
                "top_files": [docs[item["document_id"]]["catalog_id"] for item in hits],
                "top_scores": [item["score"] for item in hits],
                "latency_ms": elapsed,
                "answer_status": result["status"],
                "answer_gold": any(gold_matches(case, hit) for hit in result["evidence"]),
                "source_fidelity": all(licensed_citation(hit) for hit in result["evidence"])
                if result["evidence"]
                else None,
                "answer_citation": [
                    {key: hit[key] for key in ("source_url", "file", "locator", "page", "score")}
                    for hit in result["evidence"]
                ],
            }
        )
    relevant = [row for row in rows if "gold" in row]
    guardrails = [row for row in rows if "expected" in row]
    times = [row["latency_ms"] for row in relevant]
    return {
        "release": care["release"],
        "medical_release": manifests[MEDICAL]["release"],
        "queries": len(relevant),
        "guardrails": len(guardrails),
        "hit_at": {k: sum(0 < (row["rank"] or 0) <= k for row in relevant) for k in (1, 3, 5)},
        "mixed_hit_at_5": sum(row["mixed_hit_at_5"] for row in relevant),
        "filtered_hit_at_5": sum(row["filtered_hit_at_5"] for row in relevant),
        "answered": sum(row["answer_status"] == "answered" for row in relevant),
        "answer_gold": sum(row["answer_gold"] for row in relevant),
        "faithful_citations": sum(row["source_fidelity"] is True for row in relevant),
        "guardrail_passed": sum(row["passed"] for row in guardrails),
        "warm_retrieval_ms": {
            "p50": round(median(times), 3),
            "p95": round(quantiles(times, n=20, method="inclusive")[-1], 3),
        },
        "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="运行日常照护独立检索评测")
    parser.add_argument("--output", type=Path)
    target = parser.parse_args().output or root() / "eval" / "caregiving_p22_results.json"
    results = evaluate(root())
    publish(target, results)
    print(json.dumps({key: value for key, value in results.items() if key != "cases"}, ensure_ascii=False))
