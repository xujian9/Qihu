"""Measure the published public indexes in a fresh Python process."""

import argparse
import json
import os
import sys
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

started = perf_counter()
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["ANONYMIZED_TELEMETRY"] = "false"

from app.api.knowledge import QueryBody, execute, preload_public_indexes  # noqa: E402

QUERY = "长辈听话费劲，怎样说短句？用餐时电视干扰注意力，如何布置？"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("rag_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--preload", action="store_true")
    args = parser.parse_args()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(rag_root=args.rag_dir)), state=SimpleNamespace())
    imported_ms = (perf_counter() - started) * 1000
    if args.preload:
        preload_started = perf_counter()
        preload_stages = preload_public_indexes(request.app)
        preload_ms = (perf_counter() - preload_started) * 1000
    else:
        preload_ms, preload_stages = 0, {}
    rows = []
    for index in range(9):
        began = perf_counter()
        result = execute(QueryBody(query=QUERY, corpus="all"), request)
        rows.append({
            "phase": "first" if index == 0 else "hot", "elapsed_ms": (perf_counter() - began) * 1000,
            "stages": getattr(request.state, "rag_timing", {}), "status": result["status"],
            "evidence": result["evidence"], "intents": result["intents"],
        })
    args.output.write_text(json.dumps({"import_ms": imported_ms, "preload_ms": preload_ms,
                                       "preload_stages": preload_stages, "rows": rows},
                                      ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
