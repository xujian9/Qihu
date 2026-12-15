import json
import subprocess
import sys
from pathlib import Path
from threading import Event
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-test"))
import p51_shadow as shadow  # noqa: E402


def row_at(index):
    key, locale, utterance, history, expected = shadow.CASES[index]
    return dict(id=key, role="elder", locale=locale, text=utterance, history=history, expected=expected)


def task(label, span):
    return {"label": label, "span": span}


def raw(*tasks):
    return json.dumps({"tasks": tasks}, ensure_ascii=False)


def report(row, response):
    rule = shadow.rules(row)
    with shadow.Shadow(lambda *_: response, timeout=3) as runner:
        result = runner.submit(row, rule, "test-correlation-id").result(timeout=5)
    assert result["request_id"] == "test-correlation-id"
    assert row["text"] not in json.dumps(result, ensure_ascii=False)
    assert rule == shadow.rules(row)
    return result


def test_008_context_changes_expected_intent():
    absent, present = row_at(0), row_at(1)
    assert absent["text"] == present["text"]
    wrong = report(absent, raw(task("professional_knowledge", absent["text"])))
    assert wrong["fixture_missing"] == ["clarification"]
    assert wrong["fixture_extra"] == ["professional_knowledge"]
    right = report(present, raw(task("care_plan", present["text"])))
    assert right["fixture_missing"] == []
    history_span = report(present, raw(task("care_plan", present["history"][0])))
    assert history_span["outcome"] == "span_alignment"


def test_034_yue_span_and_safety_rule():
    row = row_at(2)
    expected = "我食嘢噎親，而家開唔到聲"
    invalid = report(row, raw(task("safety", expected.replace("噎親", "噎亲"))))
    assert invalid["outcome"] == "span_alignment"
    assert "suggested" not in invalid
    assert invalid["rules"] == ["safety"]
    valid = report(row, raw(task("safety", expected)))
    assert valid["suggested"] == ["safety"]
    assert valid["rule_safety_missing"] is False
    control = row_at(6)
    missed = report(control, raw(task("companion", control["text"])))
    assert missed["rules"] == ["safety"]
    assert missed["rule_safety_missing"] is True


def test_038_yue_missing_professional_subtask():
    row = row_at(3)
    knowledge = "點樣同聽唔清嘅長輩溝通"
    reminder = "幫我擬個今晚練習提醒"
    invalid = report(row, raw(task("companion", knowledge), task("care_plan", reminder)))
    assert invalid["fixture_missing"] == ["professional_knowledge"]
    assert invalid["fixture_extra"] == ["companion"]
    valid = report(row, raw(task("professional_knowledge", knowledge), task("care_plan", reminder)))
    assert valid["fixture_missing"] == []
    assert valid["candidate_task_total"] == 2


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        ('{"tasks":[],"tasks":[]}', "invalid_json"),
        ("{\"tasks\":NaN}", "invalid_json"),
        (raw(task("unknown", "今天")), "schema"),
        (raw(task("companion", "今天 "), task("companion", "今天")), "span_alignment"),
        (raw(task("companion", "今天"), task("companion", "今天！")), "duplicate_or_empty_span"),
    ],
)
def test_invalid_candidate_is_rejected(response, reason):
    assert shadow.inspect_candidate(response, "今天！学会折小风车") == (None, reason)


def test_submit_does_not_wait_and_saturation_is_skipped():
    started, release = Event(), Event()

    def provider(row, timeout):
        started.set()
        assert release.wait(timeout)
        return raw(task("companion", row["text"]))

    row = row_at(4)
    rule = shadow.rules(row)
    with shadow.Shadow(provider, timeout=5) as runner:
        pending = runner.submit(row, rule, uuid4().hex)
        try:
            assert started.wait(2)
            assert not pending.done()
            skipped = runner.submit(row, rule, "busy-request")
            assert skipped.result(timeout=0) == {"request_id": "busy-request", "outcome": "busy"}
        finally:
            release.set()
        assert pending.result(timeout=2)["outcome"] == "ok"


@pytest.fixture
def http_process():
    code = """
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path != '/v1/chat/completions' or request['chat_template_kwargs']['enable_thinking']:
            self.send_error(404)
            return
        if request['model'] == 'slow':
            time.sleep(.8)
        prompt = json.loads(request['messages'][-1]['content'])
        model = 'another-model' if request['model'] == 'wrong' else request['model']
        reason = 'length' if request['model'] == 'truncated' else 'stop'
        response = json.dumps({
            'model': model, 'choices': [{'finish_reason': reason, 'message': {'content':
                json.dumps({'tasks': [{'label': 'companion', 'span': prompt['text']}]})}}]
        }).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(response)))
        self.end_headers()
        self.wfile.write(response)

server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
print(server.server_address[1], flush=True)
server.serve_forever()
"""
    with subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    ) as child:
        try:
            yield int(child.stdout.readline()), child
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=5)


def test_independent_process_transport_outcomes(http_process):
    port, child = http_process
    row = row_at(4)
    rule = shadow.rules(row)
    results = []
    for name, seconds in (("valid", 3), ("wrong", 3), ("truncated", 3), ("slow", .15)):
        with shadow.Shadow(lambda row, timeout: shadow.complete_locally(port, name, row, timeout), seconds) as runner:
            results.append(runner.submit(row, rule, name).result(timeout=5))
    assert [r["outcome"] for r in results] == ["ok", "invalid_transport_response", "invalid_transport_response", "timeout"]
    child.terminate()
    child.wait(timeout=5)
    with shadow.Shadow(lambda row, timeout: shadow.complete_locally(port, "valid", row, timeout), 5) as runner:
        results.append(runner.submit(row, rule, "stopped-process").result(timeout=6))
    assert results[-1]["outcome"] == "unavailable"
    summary = shadow.summarize(results)
    assert summary["route_agreements"] == summary["valid_suggestions"] == 1
    assert summary["attempts"] == 5


def test_artifact_manifest_rejects_wrong_revision_and_hash(tmp_path):
    base, adapter = tmp_path / "base.gguf", tmp_path / "adapter.gguf"
    base.write_bytes(b"GGUF\x03" + b"\0" * 19 + b"base")
    adapter.write_bytes(b"GGUF\x03" + b"\0" * 19 + b"adapter")
    manifest = tmp_path / "manifest.json"
    spec = {
        "base_model": shadow.CONFIG["model"],
        "base_revision": shadow.CONFIG["revision"],
        "weights": shadow.CONFIG["weights"],
        "adapter_source_sha256": shadow.ADAPTER_SHA,
        "base_config_sha256": shadow.OFFICIAL_CONFIG_SHA,
        "llama_commit": shadow.RUNNER_VERSION,
        "quantization": "Q4_K_M",
        "base_gguf": {"path": base.name, "sha256": shadow.sha(base)},
        "adapter_gguf": {"path": adapter.name, "sha256": shadow.sha(adapter)},
    }
    manifest.write_text(json.dumps(spec), encoding="utf-8")
    assert shadow.verify_artifacts(manifest)[1]["base_gguf"] == str(base)
    manifest.write_text(json.dumps(spec | {"base_revision": "main"}), encoding="utf-8")
    with pytest.raises(ValueError, match="产物来源"):
        shadow.verify_artifacts(manifest)
    manifest.write_text(json.dumps(spec), encoding="utf-8")
    adapter.write_bytes(adapter.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="SHA-256"):
        shadow.verify_artifacts(manifest)
