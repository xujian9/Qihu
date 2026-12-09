import argparse
import hashlib
import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from app.rag.build import publish
from app.rag.corpora import CAREGIVER_SUPPORT, CAREGIVER_TOPICS, CHUNK_STEMS, LIBRARIES
from app.rag.evaluate_tagged import evaluate_topic_corpus
from app.rag.retrieve import CombinedRetrieval, answer, engine, read_manifest
from app.rag.settings import root

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"


def evaluate_cross_topics(base, source):
    manifests = {corpus: read_manifest(base, corpus) for corpus in LIBRARIES}
    retrieval = CombinedRetrieval({corpus: engine(base, m) for corpus, m in manifests.items()})
    retrieval.search("认知障碍居家家庭照护", 1)
    evidence = {}
    for corpus, manifest in manifests.items():
        filename = f"{CHUNK_STEMS[corpus]}{manifest['release']}.json"
        chunks = json.loads((base / "chunks" / filename).read_text(encoding="utf-8"))
        evidence[corpus] = {row["id"]: row for row in chunks}

    def match(items, corpus, marker):
        return any(hit["corpus"] == corpus and marker.casefold() in hit["text"].casefold() for hit in items)

    rows = []
    for line in source.decode("utf-8").splitlines():
        case = json.loads(line)
        for corpus, marker in case["gold"]:
            if not any(marker.casefold() in chunk["text"].casefold() for chunk in evidence[corpus].values()):
                raise ValueError(f"{case['id']} 金标准片段不在发布清单：{corpus} {marker}")
        started = perf_counter()
        hits = retrieval.search(case["query"], 5)
        elapsed = round((perf_counter() - started) * 1000, 3)
        reply = answer(
            case["query"],
            retrieval,
            include_care=True,
            include_comm=True,
            include_safety=True,
            include_nutrition=True,
            include_support=True,
        )
        citations = reply["evidence"]
        for citation in citations:
            chunk = evidence[citation["corpus"]][citation["id"]]
            assert citation["text"] == chunk["text"] and citation["page"] == chunk["page"]
        rows.append(
            case
            | {
                "hit_at_1": any(match(hits[:1], corpus, marker) for corpus, marker in case["gold"]),
                "hit_at_5": [match(hits, corpus, marker) for corpus, marker in case["gold"]],
                "answer_matches": [match(citations, corpus, marker) for corpus, marker in case["gold"]],
                "answer_status": reply["status"],
                "top_sources": [hit["corpus"] for hit in hits],
                "citations": [
                    {key: hit[key] for key in ("corpus", "file", "source_url", "locator")} for hit in citations
                ],
                "warm_ms": elapsed,
            }
        )
    latency = [row["warm_ms"] for row in rows]
    return {
        "fixtures_sha256": hashlib.sha256(source).hexdigest(),
        "releases": {name: m["release"] for name, m in manifests.items()},
        "queries": len(rows),
        "hit_at_1": sum(row["hit_at_1"] for row in rows),
        "hit_at_5_any": sum(any(row["hit_at_5"]) for row in rows),
        "hit_at_5_both": sum(all(row["hit_at_5"]) for row in rows),
        "answer_any": sum(any(row["answer_matches"]) for row in rows),
        "answer_both": sum(all(row["answer_matches"]) for row in rows),
        "warm_ms": {
            "p50": round(median(latency), 3),
            "p95": round(quantiles(latency, n=20, method="inclusive")[-1], 3),
        },
        "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="评测家属照护支持专库和六库联合检索")
    parser.add_argument("--suite", choices=("dev", "holdout", "cross"), required=True)
    suite = parser.parse_args().suite
    base = root()
    fixtures = FIXTURES / f"caregiver_support_{suite}.jsonl"
    if suite == "cross":
        result = evaluate_cross_topics(base, fixtures.read_bytes())
    else:
        result = evaluate_topic_corpus(
            base, fixtures, suite, CAREGIVER_SUPPORT, LIBRARIES, CAREGIVER_TOPICS, {"include_support": True}
        )
    publish(base / "eval" / f"caregiver_support_p26_{suite}.json", result)
    print(json.dumps({key: value for key, value in result.items() if key != "cases"}, ensure_ascii=False))
