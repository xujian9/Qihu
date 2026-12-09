import hashlib
import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from app.rag.caregiving import approved_passages, read_body
from app.rag.retrieve import CombinedRetrieval, answer, engine, read_manifest


def evaluate_topic_corpus(base: Path, fixtures: Path, suite: str, corpus, libraries, topics, answer_options):
    source = fixtures.read_bytes()
    cases = [json.loads(line) for line in source.decode("utf-8").splitlines() if line]
    manifests = {name: read_manifest(base, name) for name in libraries}
    retrievers = {name: engine(base, meta) for name, meta in manifests.items()}
    manifest = manifests[corpus]
    selected = retrievers[corpus]
    combined = CombinedRetrieval(retrievers)
    catalog = {row["id"]: row for row in json.loads((base / f"{corpus}_sources.json").read_text(encoding="utf-8"))}
    docs = {row["id"]: row for row in manifest["documents"] if row["review"] == "approved"}
    excerpts = {
        key: {
            (page, locator, content)
            for page, locator, content, _ in approved_passages(
                *read_body(base / "raw" / (row["file"] if row.get("original_corpus") else f"{corpus}/{row['file']}")),
                catalog[row["catalog_id"]],
                topics,
                min_chars=24,
            )
        }
        for key, row in docs.items()
    }
    for retriever in retrievers.values():
        retriever.search("认知障碍老人照护", 1)

    def match(case, hit):
        doc = docs.get(hit["document_id"])
        return bool(doc) and any(
            doc["catalog_id"] == identifier and marker.casefold() in hit["text"].casefold()
            for identifier, marker in case["gold"]
        )

    def faithful(hit):
        identifier = hit["document_id"]
        doc = docs.get(identifier)
        return (
            bool(doc)
            and (hit["page"], hit["locator"], hit["text"]) in excerpts[identifier]
            and all(
                hit[field] == doc[field] for field in ("file", "source_url", "publisher", "attribution", "license_url")
            )
        )

    results = []
    for case in cases:
        query = case["query"]
        context = {"jurisdiction": case["jurisdiction"]} if "jurisdiction" in case else {}
        category = case.get("category")
        expected = case.get("expected")
        if expected:
            reply = answer(query, selected, category, **answer_options, **context)
            results.append(
                case
                | {
                    "answer_status": reply["status"],
                    "passed": reply["status"] == expected
                    and not reply["evidence"]
                    and case.get("answer_contains", "") in reply["answer"],
                }
            )
            continue
        for identifier, marker in case["gold"]:
            if not any(
                docs[key]["catalog_id"] == identifier
                and any(marker.casefold() in item[2].casefold() for item in contents)
                for key, contents in excerpts.items()
            ):
                raise ValueError(f"{case['id']} 金标准文档和原文不匹配：{identifier} {marker!r}")
        start = perf_counter()
        hits = selected.search(query, 5, category, **context)
        elapsed = round((perf_counter() - start) * 1000, 3)
        filtered = selected.search(query, 5, case["topic"], **context)
        mixed = combined.search(query, 5, category, **context)
        assert all(case["topic"] in hit["topics"] for hit in filtered)
        result = answer(query, selected, category, **answer_options, **context)
        rank = next((i for i, hit in enumerate(hits, 1) if match(case, hit)), None)
        citations = result["evidence"]
        if region := context.get("jurisdiction"):
            for hit in hits + filtered + mixed + citations:
                assert hit["jurisdiction"] == region and hit["effective_date"] and hit["source_url"]
        results.append(
            case
            | {
                "rank": rank,
                "filtered_hit_at_5": any(match(case, hit) for hit in filtered),
                "mixed_hit_at_5": any(match(case, hit) for hit in mixed),
                "top_sources": [docs[hit["document_id"]]["catalog_id"] for hit in hits],
                "warm_ms": elapsed,
                "answer_status": result["status"],
                "answer_gold": any(match(case, hit) for hit in citations),
                "citations_valid": all(faithful(hit) for hit in citations) if citations else None,
                "citations": [
                    {k: hit[k] for k in ("file", "source_url", "locator", "page", "license_url")} for hit in citations
                ],
                **({"policy_scope_ok": bool(citations and result["notice"])} if "jurisdiction" in context else {}),
            }
        )
    positive = [row for row in results if "gold" in row]
    boundary = [row for row in results if "expected" in row]
    latency = [row["warm_ms"] for row in positive]
    return {
        "suite": suite,
        "fixtures_sha256": hashlib.sha256(source).hexdigest(),
        "releases": {name: meta["release"] for name, meta in manifests.items()},
        "positive": len(positive),
        "boundary": len(boundary),
        "hit_at": {k: sum(0 < (row["rank"] or 0) <= k for row in positive) for k in (1, 3, 5)},
        "filtered_hit_at_5": sum(row["filtered_hit_at_5"] for row in positive),
        "mixed_hit_at_5": sum(row["mixed_hit_at_5"] for row in positive),
        "answered": sum(row["answer_status"] == "answered" for row in positive),
        "answer_gold": sum(row["answer_gold"] for row in positive),
        "citations_valid": sum(row["citations_valid"] is True for row in positive),
        "boundary_passed": sum(row["passed"] for row in boundary),
        "warm_ms": {
            "p50": round(median(latency), 3),
            "p95": round(quantiles(latency, n=20, method="inclusive")[-1], 3),
        },
        "cases": results,
    }
