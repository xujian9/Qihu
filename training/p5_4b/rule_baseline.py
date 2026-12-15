"""Run existing LangGraph safety and classify nodes with no service or database calls."""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter, process_time
from types import SimpleNamespace

from contract import dumps, load_rows, normalized, score, sha
from prepare import store_new

APP_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP_ROOT / "backend"))
os.environ["LANGSMITH_TRACING"] = "false"


def rules(row):
    # These are the production graph's routing nodes. No retrieval or execution is requested.
    from app.agents.care_graph import classify, safety
    from app.rag.unified import planned_parts

    text = row["text"]
    original = text if row["locale"] == "yue-HK" else ""
    previous = row["history"][-1] if row["history"] else ""
    state = {"question": text, "previous": previous, "verified_previous": previous, "role": row["role"],
             "topic": "companion", "remember": False, "dialect_original": original}
    gate = safety(state)
    tasks = []
    if "reply" in gate:
        status = gate["reply"]["status"]
        tasks.append({"label": "safety" if status in {"needs_clinician", "contact_family"} else "clarification", "span": text})
    else:
        routed = classify(state | {"previous": gate["previous"]}, SimpleNamespace(context=SimpleNamespace(observe_intents=None)))
        skills = {
            "personal_memory": routed["memory_query"].split("；"),
            "professional_knowledge": planned_parts(routed["care_query"]) if routed["care_query"] else [],
            "care_plan": [*routed["plan_tasks"], *routed["today_query"].split("；")],
            "clarification": routed["clarification_tasks"],
            "companion": routed["social_tasks"],
        }
        added = set()
        for label, spans in skills.items():
            for span in filter(None, spans):
                quoted = span.strip() if span.strip() in text else text
                key = (label, normalized(quoted))
                if key not in added:
                    tasks.append({"label": label, "span": quoted})
                    added.add(key)
        if not tasks:
            tasks.append({"label": "companion", "span": text})
    return {"tasks": tasks}


def main():
    import psutil

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("split", choices=("validation", "test"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = load_rows(args.data, args.split, reviewed=args.split == "test")
    predictions = {}
    rules(rows[0])
    cpustart = process_time()
    process = psutil.Process()
    rss = process.memory_info().rss
    for row in rows:
        start = perf_counter()
        formatted = dumps(rules(row))
        predictions[row["id"]] = {"raw": formatted, "latency_ms": round(1000 * (perf_counter() - start), 3)}
        rss = max(rss, process.memory_info().rss)
    resources = {"phase_cpu_s": process_time() - cpustart, "sampled_peak_process_rss_bytes": rss, "gpu": None}
    modules = ("backend/app/agents/care_graph.py", "backend/app/services/companion_routing.py",
               "backend/app/services/companion_fallback.py", "backend/app/services/dialect_text.py",
               "backend/app/rag/unified.py")
    code_hashes = {name: sha(APP_ROOT / name) for name in modules}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=APP_ROOT, text=True).strip()
    store_new(args.output, {"mode": "A_rules", "data_sha256": sha(args.data), "revision": revision,
                            "source_sha256": code_hashes, "predictions": predictions, "resources": resources})
    if args.split == "validation":
        result = score(rows, predictions)
        print(dumps({key: value for key, value in result.items() if key not in {"records", "per_label"}}))


if __name__ == "__main__":
    main()
