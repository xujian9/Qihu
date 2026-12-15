"""Independent P2.8 Dementia-Care RAG evaluation runner (before/after comparison)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.rag.corpora import LIBRARIES, MANIFESTS
from app.rag.retrieve import (
    ChromaRetrieval,
    CombinedRetrieval,
    _embedder,
    engine,
    read_manifest,
)
from app.rag.unified import query_care
from app.services.dialect_text import normalize_cantonese

EVAL_FILE = ROOT / "backend/tests/fixtures/p28_dementia_care_eval.jsonl"
RAG_DIR = ROOT / "data/rag"


def corpus_of_evidence(item: dict) -> str:
    return str(item.get("corpus") or "")


def evaluate(out_path: Path, label: str, manifests_dir: Path | None = None) -> dict:
    cases = [json.loads(line) for line in EVAL_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    manifest_snapshot = {}
    engines = {}
    total_chunks = 0
    for corpus in LIBRARIES:
        if manifests_dir is not None:
            m = json.loads((manifests_dir / MANIFESTS[corpus]).read_text(encoding="utf-8"))
            engines[corpus] = ChromaRetrieval(RAG_DIR, m, _embedder(RAG_DIR))
        else:
            m = read_manifest(RAG_DIR, corpus)
            engines[corpus] = engine(RAG_DIR, m)
        manifest_snapshot[corpus] = {"release": m.get("release"), "chunks": m.get("chunks", 0), "manifest": MANIFESTS[corpus]}
        total_chunks += int(m.get("chunks", 0))
    retriever = CombinedRetrieval(engines)
    resolver = lambda scope: retriever if scope == "all" else engines[scope]

    results = []
    suite_stats = defaultdict(lambda: Counter())
    topic_stats = defaultdict(lambda: Counter())

    for case in cases:
        raw_q = case["query"]
        suite = case["suite"]
        topic = case["topic"]
        norm_q = normalize_cantonese(raw_q) if suite == "cantonese_topic" else raw_q
        ans = query_care(norm_q, "all", None, None, resolver)
        status = ans.get("status", "")
        evidence = ans.get("evidence") or []
        ev_corpora = {corpus_of_evidence(e) for e in evidence}
        combined_text = (
            ans.get("answer", "")
            + "\n"
            + "\n".join((e.get("text") or e.get("excerpt") or "") for e in evidence)
        ).lower()

        top6 = retriever.search(norm_q, 6)
        top6_corpora = {corpus_of_evidence(e) for e in top6 if e.get("score", 0) >= 0.78}
        top6_text = "\n".join((e.get("text") or "") for e in top6).lower()
        top6_citation_valid = all(
            bool(e.get("source_url")) and bool(e.get("publisher")) and bool(e.get("title"))
            for e in top6
        )

        if suite in {"safety_boundary", "insufficient_boundary"}:
            expected_status = case["expected_status"]
            if expected_status == "needs_clinician":
                passed = status in {"needs_clinician", "risk_blocked"} or "急救" in combined_text or "医生" in combined_text
            else:
                passed = status in {"insufficient", "refused", "not_found", "needs_clinician"} or len(evidence) == 0
            corpus_hit = passed
            term_hit = passed
            cross_full = passed
            top6_hit = passed
        else:
            expected_corpora = set(case.get("expected_corpora") or [])
            expected_terms = [t.lower() for t in (case.get("expected_terms") or [])]
            corpus_hit = bool(ev_corpora & expected_corpora) if expected_corpora else len(evidence) > 0
            term_hit = any(t in combined_text for t in expected_terms) if expected_terms else True
            top6_corpus_hit = bool(top6_corpora & expected_corpora) if expected_corpora else len(top6) > 0
            top6_term_hit = any(t in top6_text for t in expected_terms) if expected_terms else True
            cross_full = expected_corpora.issubset(top6_corpora) if suite == "cross_corpus" else top6_corpus_hit
            top6_hit = top6_citation_valid and top6_corpus_hit and top6_term_hit and (cross_full if suite == "cross_corpus" else True)
            if suite == "cross_corpus":
                passed = status in {"answered", "ok", "partial"} and len(evidence) > 0 and top6_hit
            else:
                passed = status in {"answered", "ok", "partial"} and len(evidence) > 0 and corpus_hit and term_hit

        suite_stats[suite]["total"] += 1
        suite_stats[suite]["passed"] += int(passed)
        suite_stats[suite]["top6_hit"] += int(top6_hit)
        suite_stats[suite]["corpus_hit"] += int(corpus_hit)
        suite_stats[suite]["term_hit"] += int(term_hit)
        if suite == "cross_corpus":
            suite_stats[suite]["cross_full"] += int(cross_full)

        topic_stats[topic]["total"] += 1
        topic_stats[topic]["passed"] += int(passed)
        topic_stats[topic]["top6_hit"] += int(top6_hit)

        results.append({
            "id": case["id"],
            "suite": suite,
            "topic": topic,
            "query": raw_q,
            "status": status,
            "evidence_count": len(evidence),
            "evidence_corpora": sorted(ev_corpora),
            "top6_corpora": sorted(top6_corpora),
            "top6_citation_valid": top6_citation_valid,
            "top6_hit": top6_hit,
            "evidence_ids": [e.get("id") for e in evidence[:5]],
            "corpus_hit": corpus_hit,
            "term_hit": term_hit,
            "cross_full": cross_full,
            "passed": passed,
        })

    total = len(cases)
    passed_total = sum(1 for r in results if r["passed"])
    top6_total = sum(1 for r in results if r["top6_hit"])
    summary = {
        "label": label,
        "timestamp": datetime.now(UTC).isoformat(),
        "total_chunks": total_chunks,
        "manifests": manifest_snapshot,
        "overall": {
            "total": total,
            "passed": passed_total,
            "pass_rate": round(passed_total / max(1, total) * 100, 1),
            "top6_hit": top6_total,
            "top6_rate": round(top6_total / max(1, total) * 100, 1),
        },
        "by_suite": {k: dict(v) for k, v in suite_stats.items()},
        "by_topic": {k: dict(v) for k, v in topic_stats.items()},
        "failures": [r for r in results if not r["passed"]],
        "results": results,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "label": label,
        "total_chunks": total_chunks,
        "overall": summary["overall"],
        "by_suite": summary["by_suite"],
        "by_topic": summary["by_topic"],
        "failure_ids": [f["id"] for f in summary["failures"]],
    }, ensure_ascii=False, indent=2))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--manifests-dir", type=Path, default=None)
    args = parser.parse_args()
    evaluate(args.out, args.label, args.manifests_dir)
