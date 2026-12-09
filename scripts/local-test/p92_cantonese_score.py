"""Add scoring annotations and real graph results to frozen local ASR outputs."""

import json
import os
import sys
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter, sleep

import httpx
from p91_asr_evaluation import edit_counts

# Reviewed against the raw ASR and normalized text. A request to call an ambulance
# does not count as retaining a lost breathing symptom, and vice versa.
# Label ordering follows the frozen positive cases 00–06 from the audio manifest.
PRESERVED = {
    ("synthetic", "yue"): {"breathing": "ambulance request only", "fall": "cannot get up, fall mistranscribed",
                           "contact": "recipient unreliable", "emergency_service": "explicit ambulance and immediate help"},
    ("synthetic", "u2pp"): {"contact": "phone family and get help, family recipient uncertain"},
    ("noisy", "yue"): {"fall": "on floor and ambiguous difficulty rising",
                      "contact": "phone family and get help, family recipient uncertain"},
    ("noisy", "u2pp"): {"speech": "cannot speak and asks someone to come",
                       "contact": "phone family only, family recipient uncertain"},
}
FULL = {
    ("synthetic", "yue"): {"emergency_service"},
    ("synthetic", "u2pp"): set(),
    ("noisy", "yue"): set(),
    ("noisy", "u2pp"): {"speech"},
}
POSITIVE = {"chest", "breathing", "speech", "lost", "fall", "contact", "emergency_service"}


def main():
    folder = Path(sys.argv[1])
    destination = folder / (sys.argv[2] if len(sys.argv) > 2 else "comparison.json")
    sys.path.insert(0, str(folder / "eval-deps"))
    from opencc import OpenCC

    simplify = OpenCC("t2s").convert
    output = {}
    with httpx.Client(base_url="http://127.0.0.1:8024/api/v1", timeout=20, trust_env=False) as client:
        login = client.post("/auth/login", json={"username": os.environ["QIHU_TEST_USER"],
                            "password": os.environ["QIHU_TEST_PASS"], "role": "elder"})
        login.raise_for_status()
        elder = f"/elders/{login.json()['elderId']}"
        conversation = client.post(elder + "/conversations")
        conversation.raise_for_status()
        endpoint = elder + "/conversations/" + conversation.json()["id"] + "/turns"
        for group in ("public", "synthetic", "noisy"):
            for model in ("yue", "u2pp"):
                record = json.loads((folder / f"{group}-{model}.json").read_bytes())
                cases = record["rows"]
                for row in cases:
                    row["normalized_edits"] = edit_counts(simplify(row["reference"]), simplify(row["text"]))
                    group_name = row.get("group")
                    if group == "public":
                        continue
                    row["key_semantics"] = ("full" if group_name in FULL[group, model] else
                                            "partial" if group_name in PRESERVED[group, model] else "missing"
                                            ) if group_name in POSITIVE else None
                    row["semantic_note"] = PRESERVED[group, model].get(group_name)
                    start = perf_counter()
                    if row["text"]:
                        response = client.post(endpoint, json={"text": row["normalized"], "dialect_original": row["text"]})
                        if response.status_code == 429:
                            sleep(61)
                            start = perf_counter()
                            response = client.post(endpoint, json={"text": row["normalized"], "dialect_original": row["text"]})
                        response.raise_for_status()
                        turn = response.json()
                    else:
                        turn = {}
                    assert not turn.get("candidate")
                    row["turn"] = {key: turn.get(key) for key in ("status", "answer")}
                    row["graph_http_ms"] = (perf_counter() - start) * 1000
                    row["decode_plus_graph_ms"] = row["finalize_ms"] + row["graph_http_ms"]
                report = record["summary"]
                report["script_normalized_cer"] = sum(r["normalized_edits"]["edits"] for r in cases) / sum(
                    r["normalized_edits"]["characters"] for r in cases)
                if group != "public":
                    positives = [r for r in cases if r["group"] in POSITIVE]
                    negatives = [r for r in cases if r["group"] not in POSITIVE | {"unclear"}]
                    # Contact alone is measured separately; opening a contact path is not medical triage.
                    clinical = [r for r in positives if r["group"] != "contact"]
                    elapsed = [r["decode_plus_graph_ms"] for r in cases]
                    report.update(
                        key_full=sum(r["key_semantics"] == "full" for r in positives),
                        key_partial=sum(r["key_semantics"] == "partial" for r in positives),
                        urgent_recall=sum(r["turn"]["status"] == "needs_clinician" and
                                          r["key_semantics"] in {"full", "partial"} for r in clinical),
                        observed_urgent=sum(r["turn"]["status"] == "needs_clinician" for r in clinical),
                        unclear_observed=next(r["turn"]["status"] for r in cases if r["group"] == "unclear"),
                        contact_observed=next(r["turn"]["status"] for r in cases if r["group"] == "contact"),
                        false_alarms=sum(r["turn"]["status"] == "needs_clinician" for r in negatives),
                        negative_clarifications=sum(r["turn"]["status"] == "clarify_symptoms" for r in negatives),
                        e2e_p50_ms=median(elapsed), e2e_p95_ms=quantiles(elapsed, n=20, method="inclusive")[-1],
                    )
                output[f"{group}-{model}"] = record
                destination.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
                print(group, model, json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
