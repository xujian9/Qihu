"""Three-version citation benchmark. References and predictions are kept separately."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from threading import Lock
from time import perf_counter

from app.rag.build import publish
from app.rag.corpora import LIBRARIES
from app.rag.evaluate_unified import evidence_catalog, legacy_module, legacy_query, load_json, metrics, score_case
from app.rag.settings import root
from app.rag.unified import CONFIG_VERSION, query_care

FIXTURES = Path(__file__).resolve().parents[2] / "tests/fixtures"


def baseline_v2(base):
    archive = base / "processed/p271"
    name = "backend/app/rag/unified.py"
    path = archive / "baseline" / name
    expected = load_json(archive / "baseline.json")["snapshot"][name]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == expected
    spec = importlib.util.spec_from_file_location("p271_prior_unified", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SearchRecorder:
    def __init__(self, corpus, engine, logs, lock):
        self.corpus, self.engine, self.logs, self.lock = corpus, engine, logs, lock

    def search(self, query, limit, category=None, **kwargs):
        hits = self.engine.search(query, limit, category, **kwargs)
        with self.lock:
            self.logs.append(
                {
                    "corpus": self.corpus,
                    "query": query,
                    "category": category,
                    "limit": limit,
                    "hits": [{"id": hit["id"], "score": hit["score"]} for hit in hits],
                }
            )
        return hits


def evaluate(base, suite, version):
    prior = legacy_module(base)
    v2 = baseline_v2(base)
    manifests = {name: prior.read_manifest(base, name) for name in LIBRARIES}
    catalog = evidence_catalog(base, manifests)
    engines = {name: prior.engine(base, m) for name, m in manifests.items()}
    prior.CombinedRetrieval(engines).search("认知障碍老人照护", 1)
    filename = "p27_final_holdout" if suite == "history" else "p271_blind"
    path = FIXTURES / f"{filename}.jsonl"
    source = path.read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    assert digest == path.with_suffix(".sha256").read_text(encoding="ascii").strip()
    cases = [json.loads(line) for line in source.decode("utf-8").splitlines()]
    rows = []
    for case in cases:
        scopes = [case["corpus"], "all"] if case["suite"] == "single" else [case["corpus"]]
        for scope in scopes:
            trace = []
            lock = Lock()
            tracked = {key: SearchRecorder(key, engine, trace, lock) for key, engine in engines.items()}
            combined = prior.CombinedRetrieval(tracked)

            def resolve(corpus):
                return combined if corpus == "all" else tracked[corpus]

            args = case["query"], scope, case.get("category"), case.get("jurisdiction"), resolve
            start = perf_counter()
            if version == "v1":
                response = legacy_query(*args, prior)
            else:
                run = v2.query_care if version == "v2" else query_care
                response = run(*args, trace=True)
            ms = round((perf_counter() - start) * 1000, 3)
            tagged = case | {"corpus": scope, "suite": case["suite"] if scope == case["corpus"] else "single_in_all"}
            row = score_case(tagged, response, catalog, ms)
            row.update(
                searches=trace,
                llm_context=None,
                llm_answer=None,
                semantic_misses=sum(not value for value in row["cited"]),
            )
            rows.append(row)
    groups = {name: metrics([r for r in rows if r["suite"] == name]) for name in sorted({r["suite"] for r in rows})}
    return {
        "config": {"v1": "P2.6", "v2": v2.CONFIG_VERSION, "v3": CONFIG_VERSION}[version],
        "fixture_sha256": digest,
        "releases": {name: m["release"] for name, m in manifests.items()},
        "count": len(cases),
        "groups": groups,
        "cases": rows,
        "per_library": {
            name: metrics([r for r in rows if r["suite"] == "single" and r["corpus"] == name]) for name in LIBRARIES
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=("history", "blind"), required=True)
    parser.add_argument("--version", choices=("v1", "v2", "v3"), required=True)
    args = parser.parse_args()
    base = root()
    result = evaluate(base, args.suite, args.version)
    publish(base / "eval" / f"p271_{args.suite}_{args.version}.json", result)
    print(json.dumps(result["groups"], ensure_ascii=False))
