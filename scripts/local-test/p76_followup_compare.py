"""Measure the P7.6 SmolVLM baseline on the new frozen fixtures."""

import hashlib
import json
import sys
from pathlib import Path

from p74_rag_performance import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.api.experience import clean_image
from app.services.local_vision import LocalVision


def compare(directory, output):
    manifest = (directory / "manifest.json").read_bytes()
    samples = json.loads(manifest)
    model = LocalVision()
    if not model.ready():
        raise RuntimeError("The isolated vision model is unavailable.")
    rows = []
    for item in samples:
        if item["category"] == "policy":
            continue
        source = (directory / item["file"]).read_bytes()
        if hashlib.sha256(source).hexdigest() != item["sha256"]:
            raise ValueError(item["file"])
        image, _ = clean_image(source, for_inference=True)
        row = dict(item)
        try:
            observed = model.analyze(image, item["question"], baseline=True)
        except (OSError, TimeoutError) as error:
            row["baseline"] = {"failed": True, "error": type(error).__name__}
        else:
            matches = [label in observed.description for label in item["expected"]]
            row["baseline"] = {"answer": observed.description, "refusal": observed.uncertain,
                               "reason": observed.reason, "ms": observed.elapsed_ms,
                               "correct": observed.uncertain if not matches else
                               (all(matches) if item["category"] == "multi" else any(matches))}
        rows.append(row)
        print(item["file"], flush=True)
        output.write_text(json.dumps({"rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    clear = [r["baseline"] for r in rows if r["expected"]]
    unclear = [r["baseline"] for r in rows if not r["expected"]]
    summary = {
        "clear_correct": sum(bool(i.get("correct")) for i in clear),
        "clear_refused": sum(bool(i.get("refusal")) for i in clear),
        "unclear_refused": sum(bool(i.get("refusal")) for i in unclear),
        "failures": sum(bool(i.get("failed")) for i in clear + unclear),
        "clear_latency_ms": stats([i["ms"] for i in clear if "ms" in i]),
    }
    output.write_text(json.dumps({"manifest_sha256": hashlib.sha256(manifest).hexdigest(),
                                 "rows": rows, "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    compare(Path(sys.argv[1]), Path(sys.argv[2]))
