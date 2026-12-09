import argparse
import json
import re
from pathlib import Path
from statistics import median
from time import perf_counter

from app.rag.build import publish
from app.rag.embedding import E5
from app.rag.retrieve import ChromaRetrieval, answer, read_manifest
from app.rag.settings import root


def evaluate(base: Path, cases: Path, report: str, release: str | None = None):
    if release is None:
        manifest = read_manifest(base)
    else:
        if not re.fullmatch(r"\d{8}T\d{6}-[a-f0-9]{8}", release):
            raise ValueError("索引版本标识无效")
        manifest = json.loads((base / "indexes" / "releases" / f"{release}.json").read_text(encoding="utf-8"))
        if manifest.get("release") != release:
            raise ValueError("索引评测版本与清单不符")
    before = perf_counter()
    retrieval = ChromaRetrieval(base, manifest, E5(base / "indexes" / "models"))
    first = retrieval.search("阿兹海默病有哪些阶段？", 5)
    cold = round((perf_counter() - before) * 1000, 2)
    assert first
    checks = [json.loads(line) for line in cases.read_text(encoding="utf-8").splitlines() if line.strip()]
    chunks = json.loads((base / "chunks" / f"{manifest['release']}.json").read_text(encoding="utf-8"))
    ground = {item["id"]: item for item in chunks}
    approved = {item["id"]: item for item in manifest["documents"] if item["review"] == "approved"}
    results = []
    for item in checks:
        query = item["query"]
        before = perf_counter()
        hits = retrieval.search(query, 10)
        elapsed = round((perf_counter() - before) * 1000, 2)
        reply = answer(query, retrieval)
        expected = item.get("title")
        relevant = [hit["title"] == expected for hit in hits]
        evidence = reply["evidence"]
        faithful = bool(evidence) and all(
            hit["id"] in ground
            and hit["document_id"] in approved
            and all(ground[hit["id"]][field] == hit[field] for field in ("document_id", "text", "page"))
            and all(approved[hit["document_id"]][field] == hit[field] for field in ("source_url", "title", "publisher"))
            for hit in evidence
        )
        supported = bool(
            evidence
            and evidence[0]["title"] == expected
            and all(
                any(marker.casefold() in evidence[0]["text"].casefold() for marker in group)
                for group in item.get("required", [item.get("markers", [])])
            )
        )
        results.append(
            dict(
                id=item["id"],
                query=query,
                expected_title=expected,
                expected_status=item.get("status", "answered"),
                status=reply["status"],
                top_score=hits[0]["score"] if hits else None,
                top_title=hits[0]["title"] if hits else None,
                latency_ms=elapsed,
                recall_at={str(k): any(relevant[:k]) for k in (1, 3, 5, 10)},
                provenance_exact=faithful,
                evidence_support=supported,
                evidence_ids=[hit["id"] for hit in evidence],
            )
        )
    positive = [r for r in results if r["expected_title"]]
    negative = [r for r in results if r["expected_status"] != "answered"]
    answerable = [r for r in results if r["expected_status"] == "answered"]
    emitted = [r for r in results if r["evidence_ids"]]
    latencies = sorted(r["latency_ms"] for r in results)
    summary = dict(
        release=manifest["release"],
        positive=len(positive),
        negative=len(negative),
        answerable=len(answerable),
        cold_ms=cold,
        p50_ms=median(latencies),
        p95_ms=latencies[min(len(latencies) - 1, (95 * len(latencies) + 99) // 100 - 1)],
        recall_at={
            str(k): sum(r["recall_at"][str(k)] for r in positive) / len(positive) if positive else None
            for k in (1, 3, 5, 10)
        },
        negative_correct=sum(r["status"] == r["expected_status"] for r in negative),
        answers=len(emitted),
        exact_provenance=sum(r["provenance_exact"] and bool(r["evidence_ids"]) for r in results),
        positive_supported=sum(r["evidence_support"] for r in answerable),
    )
    publish(base / "eval" / report, {"summary": summary, "cases": results})
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    suite = parser.add_mutually_exclusive_group()
    suite.add_argument("--holdout", action="store_true", help="评估留出题")
    suite.add_argument("--policy", action="store_true", help="评估卫生政策专题")
    parser.add_argument("--release", help="评估已保留的索引版本")
    args = parser.parse_args()
    fixtures = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
    name = "policy" if args.policy else "holdout" if args.holdout else "eval"
    suffix = "_" + args.release if args.release else ""
    report = f"medical_p2_review_{name}{suffix}.json"
    print(json.dumps(evaluate(root(), fixtures / f"medical_{name}.jsonl", report, args.release), ensure_ascii=False))
