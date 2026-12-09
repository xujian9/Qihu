"""Separate retrieval and binding metrics from generation, which is not configured."""

import argparse
import hashlib
import importlib.util
import json
import sys
from statistics import median, quantiles
from threading import Lock
from time import perf_counter

from app.rag.build import publish
from app.rag.corpora import LIBRARIES
from app.rag.evaluate_citations import FIXTURES, SearchRecorder
from app.rag.evaluate_unified import evidence_catalog, legacy_module, load_json, score_case
from app.rag.extract import signature
from app.rag.settings import root
from app.rag.unified import CONFIG_VERSION, query_care


def snapshot_module(base, name):
    archive = base / "processed/p272"
    rel = f"backend/app/rag/{name}.py"
    path = archive / "baseline" / rel
    if hashlib.sha256(path.read_bytes()).hexdigest() != load_json(archive / "baseline.json")["files"][rel]:
        raise ValueError("基线代码哈希不一致")
    spec = importlib.util.spec_from_file_location(f"p272_prior_{name}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TimedRecorder(SearchRecorder):
    def __init__(self, corpus, engine, logs, lock, intervals):
        super().__init__(corpus, engine, logs, lock)
        self.intervals = intervals

    def search(self, *args, **kwargs):
        start = perf_counter()
        hits = super().search(*args, **kwargs)
        end = perf_counter()
        with self.lock:
            self.intervals.append((start, end))
        return hits


def elapsed_union(intervals):
    end, total = 0.0, 0.0
    for start, finish in sorted(intervals):
        total += max(0.0, finish - max(start, end))
        end = max(end, finish)
    return round(1000 * total, 3)


def binding(case, scored):
    requirements = case.get("gold", [])
    used, matches, candidates = set(), [], []
    for i, group in enumerate(requirements):
        requested = signature(group["clause"])
        intents = [
            intent
            for intent in scored["intents"]
            if (part := signature(intent["query"])) and (part in requested or requested in part)
        ]
        # In the previous fixture, a delimiter-preserving split may remove a conjunction.
        if not intents and len(scored["intents"]) == len(requirements):
            intents = scored["intents"][i : i + 1]
        accepted = {item["id"] for item in group["accepted"]}
        linked = {hit for intent in intents for hit in intent["evidence_ids"]}
        matches.append(bool(accepted & linked))
        used.update((intent["id"], hit) for intent in intents for hit in intent["evidence_ids"] if hit in accepted)
        pool = {hit for intent in intents for hit in intent.get("top_candidates", []) + intent.get("reranked", [])}
        for intent in intents:
            for check in intent.get("evidence_plan", []):
                pool.update(check["focused_ids"])
        candidates.append(bool(accepted & pool))
    relations = {(claim["intent_id"], claim["evidence_id"]) for claim in scored["claims"]}
    return matches, candidates, len(relations - used) if requirements else 0, len(relations)


def metrics(rows):
    positive = [row for row in rows if row["bound"]]
    times = [r["retrieval_ms"] for r in rows if r["searches"]]
    return {
        "positive": len(positive),
        "hit1": sum(1 in r["ranks"] for r in positive),
        "hit5": sum(any(r["ranks"]) for r in positive),
        "complete_top5": sum(all(r["ranks"]) for r in positive),
        "complete_candidates": sum(all(r["candidate_coverage"]) for r in positive),
        "complete_binding": sum(all(r["bound"]) for r in positive),
        "off_gold": sum(r["off_gold"] for r in positive),
        "links": sum(r["links"] for r in positive),
        "mapping_errors": sum(r["claim_violations"] for r in rows),
        "p50_retrieval_ms": round(median(times), 3) if times else None,
        "p95_retrieval_ms": round(quantiles(times, n=20, method="inclusive")[-1], 3) if len(times) > 1 else None,
    }


def run(base, suite, variant):
    legacy = legacy_module(base)
    manifests = {name: legacy.read_manifest(base, name) for name in LIBRARIES}
    catalog = evidence_catalog(base, manifests)
    engines = {name: legacy.engine(base, m) for name, m in manifests.items()}
    legacy.CombinedRetrieval(engines).search("认知障碍老人照护", 1)
    old = snapshot_module(base, "unified")
    old.query_relations = snapshot_module(base, "citation_rules").query_relations
    evaluate = old.query_care if variant == "before" else query_care
    source = FIXTURES / f"{'p27_final_holdout' if suite == 'history' else 'p272_independent'}.jsonl"
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    assert digest == source.with_suffix(".sha256").read_text(encoding="ascii").strip()
    cases = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
    if suite == "history":
        failed = {row["id"] for row in load_json(base / "processed/p271/failed_baseline.json")}
        cases = [case for case in cases if case["id"] in failed]
        assert len(cases) == 22
    rows = []
    for case in cases:
        logs, intervals, lock = [], [], Lock()
        tracked = {name: TimedRecorder(name, engine, logs, lock, intervals) for name, engine in engines.items()}
        combined = legacy.CombinedRetrieval(tracked)

        def resolve(name):
            return combined if name == "all" else tracked[name]

        start = perf_counter()
        reply = evaluate(
            case["query"], case["corpus"], case.get("category"), case.get("jurisdiction"), resolve, trace=True
        )
        row = score_case(case, reply, catalog, round((perf_counter() - start) * 1000, 3))
        bound, coverage, wrong, links = binding(case, row)
        rows.append(
            row
            | {
                "bound": bound,
                "candidate_coverage": coverage,
                "off_gold": wrong,
                "links": links,
                "searches": logs,
                "retrieval_ms": elapsed_union(intervals),
                "llm_generated": False,
                "boundary_kind": case.get("boundary_kind"),
            }
        )
    return {
        "configuration": old.CONFIG_VERSION if variant == "before" else CONFIG_VERSION,
        "fixture_sha256": digest,
        "releases": {name: m["release"] for name, m in manifests.items()},
        "generation": "not_tested",
        "final_llm_citation_accuracy": "not_tested",
        "metrics": {
            name: metrics([r for r in rows if r["suite"] == name]) for name in sorted({r["suite"] for r in rows})
        },
        "boundaries": {
            kind: {
                "passed": sum(r["passed"] for r in rows if r["boundary_kind"] == kind),
                "total": sum(r["boundary_kind"] == kind for r in rows),
            }
            for kind in sorted({r["boundary_kind"] for r in rows if r["boundary_kind"]})
        },
        "cases": rows,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=("history", "independent"), required=True)
    ap.add_argument("--variant", choices=("before", "after"), required=True)
    args = ap.parse_args()
    base = root()
    result = run(base, args.suite, args.variant)
    publish(base / "eval" / f"p272_{args.suite}_{args.variant}.json", result)
    print(json.dumps({"metrics": result["metrics"], "boundaries": result["boundaries"]}, ensure_ascii=False))
