"""Run frozen P2.7 cases against the archived P2.6 engine and current engine."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from statistics import mean, median, quantiles
from time import perf_counter

from app.rag.build import publish
from app.rag.caregiver_support import is_policy_query, policy_notice, support_boundary
from app.rag.corpora import (
    CAREGIVER_SUPPORT,
    CAREGIVING,
    CHUNK_STEMS,
    COMMUNICATION,
    LIBRARIES,
    NUTRITION_SLEEP,
    SAFETY,
)
from app.rag.nutrition_sleep import nutrition_boundary
from app.rag.safety import safety_boundary
from app.rag.settings import root
from app.rag.unified import CONFIG_VERSION, query_care

DEVELOPMENT = {
    "communication_p23_holdout": (COMMUNICATION, ("H02", "H05", "H09")),
    "safety_p24_holdout": (SAFETY, ("H02", "H03", "H07")),
    "nutrition_sleep_p25_validation": (NUTRITION_SLEEP, ("V01",)),
    "caregiver_support_p26_holdout": (CAREGIVER_SUPPORT, ("H03",)),
    "caregiver_support_p26_cross": ("all", ("X01", "X02", "X03")),
}


def load_json(file):
    return json.loads(file.read_text(encoding="utf-8"))


def legacy_module(base):
    source = base / "processed/p27/before/backend/app/rag/retrieve.py"
    snapshot = load_json(base / "processed/p27/baseline.json")["snapshot"]
    if hashlib.sha256(source.read_bytes()).hexdigest() != snapshot["backend/app/rag/retrieve.py"]:
        raise ValueError("前序检索代码快照校验失败")
    spec = importlib.util.spec_from_file_location("p26_archived_retrieval", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def evidence_catalog(base, manifests):
    catalog = {}
    for name, manifest in manifests.items():
        docs = {doc["id"]: doc for doc in manifest["documents"]}
        for chunk in load_json(base / "chunks" / f"{CHUNK_STEMS[name]}{manifest['release']}.json"):
            doc = docs[chunk["document_id"]]
            assert doc["review"] == "approved"
            catalog[chunk["id"]] = {
                **chunk,
                "corpus": name,
                "document_id": doc["id"],
                "file": doc["file"],
                "source_url": doc["source_url"],
                "license_url": doc.get("license_url", ""),
                "locator": chunk.get("locator") or f"PDF 第 {chunk['page']} 页",
                "catalog_id": doc.get("catalog_id", ""),
            }
    return catalog


def development_cases(base, catalog):
    for suite, (scope, ids) in DEVELOPMENT.items():
        rows = load_json(base / "eval" / f"{suite}.json")["cases"]
        for x in rows:
            if x["id"] not in ids:
                continue
            groups = [[(name, marker)] for name, marker in x["gold"]] if scope == "all" else [x["gold"]]
            gold = []
            for group in groups:
                hits = [
                    entry
                    for entry in catalog.values()
                    if any(
                        marker.casefold() in entry["text"].casefold()
                        and (
                            entry["corpus"] == key
                            if scope == "all"
                            else entry["corpus"] == scope and entry["catalog_id"] == key
                        )
                        for key, marker in group
                    )
                ]
                assert hits, (suite, x["id"], group)
                gold.append({"accepted": hits})
            yield {"id": suite + "/" + x["id"], "suite": "dev", "query": x["query"], "corpus": scope, "gold": gold}


def legacy_query(query, scope, category, region, resolve, module):
    if guidance := support_boundary(query) or safety_boundary(query) or nutrition_boundary(query):
        return {"items": [], "evidence": [], "status": "needs_clinician", "answer": guidance}
    policy = scope in ("all", CAREGIVER_SUPPORT) and is_policy_query(query, category)
    if policy and (notice := policy_notice(query, region)):
        return {"items": [], "evidence": [], "status": "insufficient", "answer": notice}
    retriever = resolve(scope)
    items = retriever.search(query, 5, category, jurisdiction=region)
    trace = {}

    class TraceRetrieval:
        def search(self, *args, **kwargs):
            result = retriever.search(*args, **kwargs)
            trace["context_candidates"] = [item["id"] for item in result]
            return result

    reply = module.answer(
        query,
        TraceRetrieval(),
        category,
        include_care=scope in ("all", CAREGIVING),
        include_comm=scope in ("all", COMMUNICATION),
        include_safety=scope in ("all", SAFETY),
        include_nutrition=scope in ("all", NUTRITION_SLEEP),
        include_support=scope in ("all", CAREGIVER_SUPPORT),
        jurisdiction=region,
    )
    return {"items": items, **reply, **trace}


def score_case(case, result, catalog, elapsed):
    for item in result["items"] + result["evidence"]:
        actual = catalog[item["id"]]
        for field in ("text", "document_id", "corpus", "file", "source_url", "locator", "page", "license_url"):
            assert actual.get(field) == item.get(field), (case["id"], item["id"], field)
    citations = {item["id"]: item for item in result["evidence"]}
    intents = {item["id"]: item for item in result.get("intents", [])}
    violations = sum(
        claim["evidence_id"] not in citations
        or claim["intent_id"] not in intents
        or claim["evidence_id"] not in intents[claim["intent_id"]]["evidence_ids"]
        or claim["text"] != citations[claim["evidence_id"]]["text"]
        for claim in result.get("claims", [])
    )
    policy = case.get("jurisdiction")
    if policy and case.get("gold"):
        assert all(
            item["jurisdiction"] == policy and item["effective_date"] for item in result["items"] + result["evidence"]
        )
    ranks, cited = [], []
    for group in case.get("gold", []):
        for e in group["accepted"]:
            assert all(catalog[e["id"]].get(key) == value for key, value in e.items() if key != "id")
        accepted = {e["id"] for e in group["accepted"]}
        ranks.append(next((i for i, hit in enumerate(result["items"], 1) if hit["id"] in accepted), None))
        cited.append(bool(accepted & set(citations)))
    return {
        "id": case["id"],
        "suite": case["suite"],
        "query": case["query"],
        "corpus": case["corpus"],
        "gold_ids": [[e["id"] for e in group["accepted"]] for group in case.get("gold", [])],
        "ranks": ranks,
        "cited": cited,
        "top_k": [hit["id"] for hit in result["items"]],
        "status": result["status"],
        "answer": result["answer"],
        "evidence": list(citations.values()),
        "intents": result.get("intents", []),
        "claims": result.get("claims", []),
        "context_candidates": result.get("context_candidates", []),
        "passed": result["status"] == case.get("expected") and not citations,
        "expected": case.get("expected"),
        "ms": elapsed,
        "claim_violations": violations,
    }


def metrics(rows):
    positives = [r for r in rows if r["ranks"]]
    boundary = [r for r in rows if r["expected"]]
    times = [r["ms"] for r in rows]
    groups = sum(len(r["ranks"]) for r in positives)
    correct_gates = {
        state: {
            "passed": sum(r["passed"] for r in boundary if r["expected"] == state),
            "total": sum(r["expected"] == state for r in boundary),
        }
        for state in ("insufficient", "needs_clinician")
    }
    return {
        "positive": len(positives),
        "evidence_groups": groups,
        "hit_at_1": sum(1 in r["ranks"] for r in positives),
        "hit_at_5": sum(any(r["ranks"]) for r in positives),
        "recall_at_5": sum(sum(rank is not None for rank in r["ranks"]) for r in positives) / max(1, groups),
        "mrr_at_5": round(
            mean(1 / min((rank for rank in r["ranks"] if rank), default=float("inf")) for r in positives), 5
        )
        if positives
        else 0,
        "any_citation": sum(any(r["cited"]) for r in positives),
        "complete_retrieval": sum(all(r["ranks"]) for r in positives),
        "complete_citation": sum(all(r["cited"]) for r in positives),
        "partial_status": sum(r["status"] == "partial" for r in positives),
        "claims": sum(len(r["claims"]) if r["claims"] else len(r["evidence"]) for r in rows),
        "claim_violations": sum(r["claim_violations"] for r in rows),
        "gates": correct_gates,
        "p50_ms": round(median(times), 3),
        "p95_ms": round(quantiles(times, n=20, method="inclusive")[-1], 3) if len(times) > 1 else times[0],
    }


def evaluate(base, suite, variant):
    old = legacy_module(base)
    manifests = {name: old.read_manifest(base, name) for name in LIBRARIES}
    catalog = evidence_catalog(base, manifests)
    engines = {name: old.engine(base, manifest) for name, manifest in manifests.items()}
    combined = old.CombinedRetrieval(engines)
    combined.search("认知障碍老人照护", 1)

    def resolve(name):
        return combined if name == "all" else engines[name]

    digest = None
    if suite == "final":
        file = Path(__file__).resolve().parents[2] / "tests/fixtures/p27_final_holdout.jsonl"
        raw = file.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        assert digest == file.with_suffix(".sha256").read_text(encoding="ascii").strip()
        cases = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
    else:
        cases = list(development_cases(base, catalog))
    rows = []
    for case in cases:
        scopes = [case["corpus"]] if case["suite"] != "single" else [case["corpus"], "all"]
        for scope in scopes:
            start = perf_counter()
            params = case["query"], scope, case.get("category"), case.get("jurisdiction"), resolve
            reply = legacy_query(*params, old) if variant == "before" else query_care(*params, trace=True)
            tagged = case | {"corpus": scope, "suite": "single_in_all" if scope != case["corpus"] else case["suite"]}
            rows.append(score_case(tagged, reply, catalog, round((perf_counter() - start) * 1000, 3)))
    report = {name: metrics([r for r in rows if r["suite"] == name]) for name in sorted({r["suite"] for r in rows})}
    if suite == "final":
        report["per_library"] = {
            name: metrics([r for r in rows if r["suite"] == "single" and r["corpus"] == name]) for name in LIBRARIES
        }
    return {
        "variant": variant,
        "config": "p2.6-archived" if variant == "before" else CONFIG_VERSION,
        "fixtures_sha256": digest,
        "releases": {name: m["release"] for name, m in manifests.items()},
        "metrics": report,
        "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=("dev", "final"), required=True)
    parser.add_argument("--variant", choices=("before", "after"), required=True)
    options = parser.parse_args()
    base = root()
    results = evaluate(base, options.suite, options.variant)
    publish(base / "eval" / f"p27_{options.suite}_{options.variant}.json", results)
    print(json.dumps(results["metrics"], ensure_ascii=False))
