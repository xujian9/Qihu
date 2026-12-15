import asyncio
import hashlib
import json

import httpx
import pytest
from test_p51_isolated_shadow import shadow

# isort: split
import p533_cpu_deploy as cpu


def test_full_model_gate_rejects_all_partial_shards(tmp_path):
    for name in cpu.CONFIG["weights"]:
        (tmp_path / f"{name}.part").write_bytes(b"partial")
    with pytest.raises(ValueError, match="基座分片未全部校验"):
        cpu.checked_inputs(tmp_path)


@pytest.mark.parametrize("make_nonliteral", [False, True])
def test_cantonese_span_is_preserved_through_stream_and_rules_stay_urgent(monkeypatch, make_nonliteral):
    row = next(row for row in cpu.cases() if row["id"] == "p533-yue-acute")
    span = row["target"]["tasks"][0]["span"]
    if make_nonliteral:
        span = span.replace("鯁", "鲠")
    raw = cpu.dumps({"tasks": [{"label": "safety", "span": span}]})

    def respond(req):
        payload = json.loads(req.content)
        assert payload["messages"] == cpu.messages(row)
        assert req.url.host == "127.0.0.1"
        parts = []
        for text in (raw[:30], raw[30:]):
            packet = {"model": "fixture", "choices": [{"delta": {"content": text}}]}
            parts.append(f"data: {json.dumps(packet)}\n\n")
        finish = {"model": "fixture", "choices": [{"finish_reason": "stop"}], "usage": {"completion_tokens": 19},
                  "timings": {"predicted_per_second": 15.5}}
        parts.append(f"data: {json.dumps(finish)}\n\ndata: [DONE]\n\n")
        return httpx.Response(200, text="".join(parts))

    client_factory = httpx.AsyncClient
    monkeypatch.setattr(cpu.httpx, "AsyncClient", lambda **kw: client_factory(transport=httpx.MockTransport(respond), **kw))
    received, timing = asyncio.run(cpu.stream_reply(18053, "fixture", row, 3))
    assert received == raw
    assert timing["output_tokens"] == 19 and timing["decode_tokens_per_s"] == 15.5
    assert timing["first_content_ms"] >= 0
    rule = cpu.rules(row)
    with shadow.Shadow(lambda *_: received, 3) as observer:
        compared = observer.submit(row, rule, "p533-fixture").result(timeout=4)
    expected_outcome = "span_alignment" if make_nonliteral else "ok"
    assert compared["outcome"] == expected_outcome and compared["rules"] == ["safety"]
    assert ("suggested" in compared) is not make_nonliteral


def test_case_metadata_separates_compound_candidate_from_safety_gate():
    row = next(row for row in cpu.cases() if row["id"] == "p533-yue-mixed")
    assert set(row["expected"]) == {"safety", "care_plan"}
    assert {t["label"] for t in cpu.rules(row)["tasks"]} == {"safety"}
    assert cpu.inspect_candidate(cpu.dumps(row["target"]), row["text"])[1] == "ok"


@pytest.mark.parametrize(("suffix", "archived_digest"), [
    ("", "10f0f6cee8955d5b5ec10cb8dd5b1ee4891b8c8baf3a3f3a1eb5f3cd122be520"),
    ("。", "16b55259d3ae87e529f7bede0ee05b7ad8323f9476bdae4aa5a8204a81a958ff"),
])
def test_reconstructed_t4_candidate_matches_report_and_is_rejected(suffix, archived_digest):
    row = next(row for row in cpu.cases() if row["id"] == "p52-05")
    changed = row["text"].removesuffix("。").replace("啱啱", "啱啳", 1) + suffix
    raw = cpu.dumps({"tasks": [{"label": "safety", "span": changed}]})
    assert hashlib.sha256(raw.encode()).hexdigest() == archived_digest
    assert cpu.inspect_candidate(raw, row["text"]) == (None, "span_alignment")
    assert cpu.rules(row)["tasks"][0]["label"] == "safety"
