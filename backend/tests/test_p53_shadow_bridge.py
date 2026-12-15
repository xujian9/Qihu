import json
import sys
from threading import Event

import pytest
from test_p51_isolated_shadow import raw, row_at, shadow, task

# isort: split
import p53_shadow_bridge as bridge
from contract import score


@pytest.fixture
def t4_export(tmp_path, monkeypatch):
    rows = bridge.t4.fixtures()
    raw_predictions = {row["id"]: {"raw": json.dumps(row["target"], ensure_ascii=False), "latency_ms": 4000.0}
                       for row in rows}
    expected = bridge.t4.add_contract_diagnostics(score(rows, raw_predictions), rows)
    provenance = {"identity": bridge.t4.IDENTITY}
    monkeypatch.setattr(bridge.t4, "verify_archive", lambda *_: provenance)
    report = {
        "scope": "synthetic development comparison", "inference_completed": True, "fixture_sha256": bridge.FIXTURE_SHA,
        "fixtures": rows, "provenance": provenance, "environment": {"gpu": "Tesla T4", "capability": [7, 5],
            "compute_dtype": "FP16", "quantization": "NF4 double quantization", "packages": bridge.t4.rt.CONFIG["packages"]},
        "base_nf4": expected, "lora_nf4": expected,
    }
    path = tmp_path / "t4.json"
    return path, report


def test_verified_report_replays_through_strict_shadow_and_keeps_source_timing(t4_export):
    path, report = t4_export
    path.write_text(json.dumps(report), encoding="utf-8")
    _, archived = bridge.verify_report(path, None)
    archive = archived["lora_nf4"]
    result = bridge.compare(lambda row, _: archive[row["id"]]["raw"], 3, archived=archive)
    assert result["summary"]["valid_suggestions"] == 7
    assert len({row["request_id"] for row in result["rows"]}) == 7
    assert all(row["archived_t4_latency_ms"] == 4000 and row["latency_ms"] < 4000 for row in result["rows"])
    assert "raw" not in json.dumps(result)


@pytest.mark.parametrize(("mutate", "reason"), [
    (lambda report: report.update(fixture_sha256="0"), "样例"),
    (lambda report: report["base_nf4"].update(average_ms=1), "重算"),
    (lambda report: report["lora_nf4"]["records"][0].update(latency_ms=-5), "耗时"),
])
def test_export_rejects_tampering(t4_export, mutate, reason):
    path, report = t4_export
    mutate(report)
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        bridge.verify_report(path, None)


def child_command(action, row):
    ready = {"status": "ready", "mode": "lora_nf4", "fixture_sha256": bridge.FIXTURE_SHA, "identity": bridge.t4.IDENTITY}
    actions = {
        "slow": "time.sleep(30)",
        "gone": "sys.exit(1)",
        "malformed": "print('not json', flush=True)",
        "wrong_span": f"print(json.dumps(dict(request_id=req['request_id'], raw={raw(task('safety', '不在原文'))!r})), flush=True)",
        "stale": f"print(json.dumps(dict(request_id='stale', raw={raw(task('safety', row['text']))!r})), flush=True)",
    }
    code = f"""import json, sys, time
print(json.dumps({ready!r}), flush=True)
req = json.loads(input())
assert set(req) == {{'request_id', 'case_id'}} and req['case_id'] == {row['id']!r}
{actions[action]}
"""
    return [sys.executable, "-c", code]


@pytest.mark.parametrize(("action", "outcome"), [
    ("slow", "timeout"),
    ("gone", "unavailable"),
    ("malformed", "invalid_transport_response"),
    ("stale", "invalid_transport_response"),
    ("wrong_span", "span_alignment"),
])
def test_child_failures_never_displace_safety(action, outcome):
    row = row_at(2)
    rule = shadow.rules(row)
    with bridge.T4Process(child_command(action, row), "lora_nf4") as provider:
        provider.ready(5)
        with shadow.Shadow(provider, timeout=.3 if action == "slow" else 3) as worker:
            result = worker.submit(row, rule, "safety-turn").result(timeout=5)
        assert result["request_id"] == "safety-turn"
        assert result["outcome"] == outcome
        assert result["rules"] == ["safety"] and "suggested" not in result
        if action == "slow":
            provider.process.wait(timeout=3)


def test_unexpected_provider_failure_releases_slot_and_preserves_rule():
    entered, release = Event(), Event()
    row = row_at(2)
    rule = shadow.rules(row)

    def broken_provider(*_):
        entered.set()
        assert release.wait(3)
        raise RuntimeError("private provider detail")

    with shadow.Shadow(broken_provider, timeout=4) as worker:
        running = worker.submit(row, rule, "first")
        try:
            assert entered.wait(2)
            assert worker.submit(row, rule, "second").result(timeout=0)["outcome"] == "busy"
        finally:
            release.set()
        result = running.result(timeout=5)
        retry = worker.submit(row, rule, "retry").result(timeout=5)
    assert result["outcome"] == "provider_error" and result["rules"] == ["safety"]
    assert retry["outcome"] == "provider_error" and retry["request_id"] == "retry"
    assert "private provider detail" not in json.dumps(result)
