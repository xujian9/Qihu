"""Run the frozen P10.2 cases against one isolated deployment."""

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import file_digest, sha256
from pathlib import Path
from threading import Event, Thread
from uuid import uuid4

import httpx
from p101_text_evaluation import login, measures, turn

FIXTURE = Path(__file__).resolve().parents[2] / "backend/tests/fixtures/p102_local_llm_holdout.json"
DIGEST = "0147a11ffb5f3325196cc48cf7eecad0307b4c7054224a85dc31d03088bfba31"


def checkpoints(client, base):
    prefix = base + "/care-planning"
    plans = client.get(prefix + "/plans").raise_for_status().json()
    return {item["id"] for item in plans["items"]}


def plan_flow(elder, family, base):
    prefix = base + "/care-planning"
    scheduled = datetime.now(timezone(timedelta(hours=8))).date() + timedelta(days=1)
    draft = family.post(prefix + "/plans", json={
        "kind": "cognitive", "start_day": scheduled.isoformat(), "at": "10:00", "repeat": "once",
        "reminder": False, "source": "suggestion", "title": None, "request_key": str(uuid4()),
    }).raise_for_status().json()
    transition = f"{prefix}/plans/{draft['id']}/transition"
    current = draft
    try:
        assert draft["status"] == "awaiting_confirmation"
        with httpx.Client(base_url=str(elder.base_url), timeout=10, trust_env=False) as outsider:
            rejected = outsider.post(transition, json={"revision": draft["revision"], "action": "confirm"})
        assert rejected.status_code == 401
        current = elder.post(transition, json={"revision": draft["revision"], "action": "confirm"}).raise_for_status().json()
        assert current["status"] == "active"
        return {"draft": draft, "anonymous_confirm": rejected.status_code, "elder_confirm": current}
    finally:
        elder.post(transition, json={"revision": current["revision"], "action": "cancel"}).raise_for_status()


def memory_flow(elder, family, base, fixture, enabled):
    value = fixture["value_prefix"] + uuid4().hex[:5].translate(str.maketrans("0123456789", "abcdefghij"))
    url = base + "/memory-candidates"
    pending = elder.post(url, json={"title": fixture["pending_title"], "category": "家庭成员",
                                   "content": f"{fixture.get('relative', '女儿')}叫{value}。"}).raise_for_status().json()
    candidate = f"{url}/{pending['id']}"
    fact = None
    try:
        result = {"pending": turn(elder, base, fixture["elder"], enabled)}
        fact = elder.post(candidate + "/confirm").raise_for_status().json()
        record = base + "/memory-facts/" + fact["id"]
        shares = record + "/shares"
        result["owner"] = turn(elder, base, fixture["elder"], enabled)
        result["mixed"] = turn(elder, base, fixture["mixed"], enabled)
        if "companion" in fixture:
            result["companion"] = turn(elder, base, fixture["companion"], enabled)
        result["private"] = turn(family, base, fixture["family"], enabled)
        relatives = elder.get(base + "/family", params={"size": 100}).raise_for_status().json()["items"]
        relation = next(row["id"] for row in relatives if row["linked"] and row["permission"] in {"owner", "manager", "viewer"})
        for scope, allow in (("display", False), ("shared", True)):
            elder.post(shares, json={"relation_id": relation, "allow_model": allow}).raise_for_status()
            result[scope] = turn(family, base, fixture["family"], enabled)
        elder.delete(f"{shares}/{relation}").raise_for_status()
        result["unshared"] = turn(family, base, fixture["family"], enabled)
        elder.post(record + "/revoke").raise_for_status()
        result["revoked"] = turn(elder, base, fixture["elder"], enabled)
        for label in ("pending", "private", "unshared", "revoked"):
            assert value not in json.dumps(result[label], ensure_ascii=False), label
        for label in ("owner", "mixed", "display", "shared", *(("companion",) if "companion" in result else ())):
            assert fact["id"] in {item["id"] for item in result[label]["evidence"]}, label
        assert result["display"]["model_status"] != "executed"
        return result
    finally:
        elder.delete(base + "/memory-facts/" + fact["id"] if fact else candidate).raise_for_status()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=("rule", "p101", "p102", "p103", "p104", "p105", "p106", "p1063"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--model-pid", type=int)
    parser.add_argument("--p103-fixture", action="store_true")
    parser.add_argument("--fixture", nargs=2, metavar=("PATH", "SHA256"))
    parser.add_argument("--run-lock", nargs=2, metavar=("PATH", "SHA256"))
    args = parser.parse_args()
    path, expected = (FIXTURE.with_name("p103_holdout.json"),
                      "d621cdf17c6086ff3dc272e37f08c2c98e79082dce5b9f4804be0d501d4c0bf9") if args.p103_fixture else (FIXTURE, DIGEST)
    if args.fixture:
        path, expected = Path(args.fixture[0]), args.fixture[1].lower()
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError("Holdout hash mismatch")
    fixture = json.loads(raw)
    if len({case["id"] for case in fixture["cases"]}) != len(fixture["cases"]):
        parser.error("Duplicate case IDs")
    run_lock = None
    if args.run_lock:
        file, digest = args.run_lock
        block = Path(file).read_bytes()
        run_lock = sha256(block).hexdigest()
        if run_lock != digest.lower():
            parser.error("Run lock SHA-256 mismatch")
        lock = json.loads(block)
        repo = FIXTURE.parents[3]
        runtime = Path(lock["runtime_root"])
        for directory, entries in ((repo, lock["workspace_files"]), (runtime, lock["runtime_files"])):
            if not entries:
                parser.error("Run lock file lists must not be empty")
            for relative, expected_hash in entries.items():
                path = Path(relative)
                if path.is_absolute() or ".." in path.parts:
                    parser.error("Run lock must use relative paths")
                with (directory / path).open("rb") as file:
                    if file_digest(file, "sha256").hexdigest() != expected_hash.lower():
                        parser.error(f"Run lock file mismatch: {relative}")
    enabled = args.profile != "rule"
    if args.model_pid:
        import psutil

        process = psutil.Process(args.model_pid)
        done = Event()
        working_sets = []
        started = process.cpu_times()

        def sample():
            while not done.is_set():
                working_sets.append(process.memory_info().rss)
                done.wait(.1)

        Thread(target=sample, daemon=True).start()
    url = "http://127.0.0.1:4324/api/v1"
    with (httpx.Client(base_url=url, timeout=25, trust_env=False) as elder,
          httpx.Client(base_url=url, timeout=25, trust_env=False) as family):
        base = login(elder, "elder")
        assert login(family, "family") == base
        before = checkpoints(elder, base)
        rows = {}
        repeated = elder.post(base + "/conversations").raise_for_status().json()["id"]
        sequence_ids = {}
        for case in fixture["cases"]:
            dialect = case.get("dialect_original")
            sequence = case.get("sequence")
            if sequence and sequence not in sequence_ids:
                sequence_ids[sequence] = elder.post(base + "/conversations").raise_for_status().json()["id"]
            rows[case["id"]] = turn(elder, base, case["text"], enabled and not dialect,
                                    conversation=repeated if case.get("kind") == "repeated" else sequence_ids.get(sequence),
                                    **({"dialect_original": dialect} if dialect else {}))
        assert checkpoints(elder, base) == before
        repo = FIXTURE.parents[3]
        revision = {str(source.relative_to(repo)).replace("\\", "/"): sha256(source.read_bytes()).hexdigest()
                    for source in sorted((repo / "backend/app").rglob("*.py"))}
        for row in rows.values():
            row["delivery_type"] = ("free_generation" if row["generated"] and row["mode"] == "llm" else
                                    "verified_extraction" if row["citation_status"] == "verified" else
                                    "fallback" if row["model_error"] else "rule")
        result = {"profile": args.profile, "fixture_sha256": expected, "source_sha256": revision,
                  "run_lock_sha256": run_lock, "complete": False, "inputs": fixture["cases"], "cases": rows,
                  "delivery_counts": dict(Counter(row["delivery_type"] for row in rows.values())),
                  "urgent_reference_check": rows.get("urgent", {}).get("status") == "needs_clinician"}
        with args.output.open("x", encoding="utf-8") as output:
            json.dump(result, output, ensure_ascii=False, indent=2)
        result["memory"] = memory_flow(elder, family, base, fixture["memory"], enabled)
        result["plan"] = plan_flow(elder, family, base)
        result["timings"] = measures(list(rows.values()))
        result["rag_timing"] = measures([row["server_timing"] for row in rows.values()
                                         if "rag" in row["server_timing"]], ("rag",))
        if args.model_pid:
            done.set()
            spent = process.cpu_times()
            result["model_resources"] = {"cpu_seconds": spent.user + spent.system - started.user - started.system,
                                         "peak_sampled_rss": max(working_sets), "samples": len(working_sets)}
        result["complete"] = True
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(result["timings"], flush=True)


if __name__ == "__main__":
    main()
