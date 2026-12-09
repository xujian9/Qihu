"""Measure cold and warm RAG in the isolated site without changing its indexes."""

import argparse
import json
import math
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

QUESTIONS = (
    "认知障碍老人反复提问怎么办？", "夜间如何减少老人跌倒风险？", "老人进餐吞咽不顺，可以找谁评估？",
    "如何安排认知障碍老人的日常活动？", "家属怎样减轻照护压力？", "什么是轻度认知障碍？",
)
TIMING = re.compile(r"([a-z]+);dur=([0-9.]+)")


def measure(port, count, *, readiness=False):
    with httpx.Client(base_url=f"http://127.0.0.1:{port}/api/v1", timeout=30, trust_env=False) as client:
        if readiness:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                try:
                    if client.get("/health/ready", timeout=1).is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError("Isolated API did not become ready")
        actor = client.post("/auth/login", json={"username": os.environ["QIHU_TEST_USER"],
                            "password": os.environ["QIHU_TEST_PASS"], "role": "elder"}).raise_for_status().json()
        root = f"/elders/{actor['elderId']}/conversations"
        conversation = client.post(root).raise_for_status().json()["id"]
        for i in range(count):
            start = time.perf_counter()
            try:
                r = client.post(f"{root}/{conversation}/turns", json={"text": QUESTIONS[i % len(QUESTIONS)]})
                body = r.json()
                yield {"case": i % len(QUESTIONS) + 1, "http": r.status_code, "status": body.get("status"),
                       "wall_ms": round((time.perf_counter() - start) * 1000, 2),
                       "stage_ms": {name: float(ms) for name, ms in TIMING.findall(r.headers.get("server-timing", ""))},
                       "generation": body.get("model_status"), "evidence_count": len(body.get("evidence") or [])}
            except (httpx.HTTPError, ValueError) as exc:
                yield {"case": i % len(QUESTIONS) + 1, "error": type(exc).__name__,
                       "wall_ms": round((time.perf_counter() - start) * 1000, 2)}


def stats(values):
    values = sorted(values)
    n = len(values)
    return {"n": n, "p50": round((values[(n - 1) // 2] + values[n // 2]) / 2, 2),
            "p95": values[math.ceil(.95 * n) - 1]} if n else {"n": 0}


def digest(rows):
    return {"end_to_end_ms": stats([row["wall_ms"] for row in rows]),
            "retrieval_tool_ms": stats([row["stage_ms"]["rag"] for row in rows if "rag" in row.get("stage_ms", {})]),
            "http_failure_count": sum(row.get("http") != 200 for row in rows),
            "evidence_count_zero": sum(row.get("evidence_count", 0) == 0 for row in rows),
            "true_generation_samples": sum(row.get("generation") not in (None, "not_executed") for row in rows)}


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    runtime = Path(os.environ["LOCALAPPDATA"]) / "Qihu/LocalTest"
    output = {"cold": [], "warm": []}
    for i in range(5):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        with subprocess.Popen([sys.executable, str(Path(__file__).with_name("serve.py")), "api", "--runtime",
                               str(runtime), "--port", str(port)], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
            try:
                output["cold"].extend(measure(port, 1, readiness=True))
            finally:
                process.terminate()
                process.wait(timeout=10)
        print(f"cold {i+1}", flush=True)
        args.output.write_text(json.dumps(output, indent=2), encoding="utf-8")
    # Reuse one process and retain the first request separately as warm-up.
    with_warmup = list(measure(4324, 31))
    output["warm"] = with_warmup[1:]
    output["warmup"] = with_warmup[0]
    output["summary"] = {label: digest(output[label]) for label in ("cold", "warm")}
    args.output.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(output["summary"], flush=True)


if __name__ == "__main__":
    main()
