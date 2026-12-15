import logging
from threading import Event

import pytest
from pydantic import ValidationError
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import select
from test_p1 import request
from test_p31_memory import new_turn, world  # noqa: F401

from app.models.entities import User
from app.rag.source_review import cross_source_review
from app.rag.unified import query_care
from app.services.intent_shadow import IntentInput, IntentPrediction, IntentShadow, LocalIntentArtifact


class FakeProvider:
    artifact = LocalIntentArtifact(base_model="Qwen/Qwen3-0.6B", base_revision="0" * 40, adapter_sha256="1" * 64,
                                   model_version="fixture", data_version="synthetic")

    def __init__(self):
        self.calls = []
        self.entered = Event()
        self.release = Event()
        self.block = False
        self.fail = False

    def predict(self, data, *, timeout_seconds):
        self.calls.append(data)
        self.entered.set()
        if self.block:
            self.release.wait(4)
        if self.fail:
            raise ValueError(data.text)
        return {"intents": [{"label": "family_memory", "confidence": 0.92}, {"label": "urgent_help", "confidence": 0.91}],
                "latency_ms": 1}


def test_shadow_cannot_change_answer_or_receive_safety_blocked_turn(world, caplog):  # noqa: F811
    app, _, _, _, elder, path = world
    conversation = new_turn(elder, path)
    body = {"text": "最近很开心。"}
    def outcome():
        result = request(elder, "POST", conversation, json=body).json()
        context = result["context"]
        for key in ("request_id", "timing_ms"):
            context.pop(key)
        context["reply"].pop("id")
        for step in context["trace"]:
            step.pop("elapsed_ms")
        for event in context["perception_events"]:
            for key in ("event_id", "occurred_at", "valid_until"):
                event.pop(key)
        for task in context["tasks"]:
            task.pop("request_event_ids")
        return result

    before = outcome()
    provider = FakeProvider()
    provider.block = True
    shadow = IntentShadow(provider, confidence=.8, timeout=2)
    with app.state.sessions() as db:
        app.state.settings.intent_shadow_actor_ids = list(db.scalars(select(User.id).where(User.role == "elder")))
    app.state.intent_shadow = shadow
    app.state.settings.intent_shadow_enabled = True
    try:
        with caplog.at_level(logging.INFO, "uvicorn.error"):
            after = outcome()
            assert before == after
            assert provider.entered.wait(2)
            urgent = request(elder, "POST", conversation, json={"text": "我突然胸痛，呼吸困难。"}).json()
            assert urgent["status"] == "needs_clinician"
            request(elder, "POST", conversation, json={"text": "我的身份证号是虚构号码"})
            request(elder, "POST", conversation, json={"text": "我喜欢听京剧。", "propose_memory": True})
            assert len(provider.calls) == 1
            app.state.settings.intent_shadow_enabled = False
            assert outcome() == before
            assert len(provider.calls) == 1
            provider.release.set()
            shadow.executor.shutdown(wait=True)
        log = "\n".join(line.message for line in caplog.records if "intent shadow" in line.message)
        assert "suggested=family_memory,urgent_help" in log
        assert "rules=companion" in log and body["text"] not in log
    finally:
        provider.release.set()
        shadow.close()


def test_redis_failure_on_turn_lease_fails_closed_then_recovers(world, monkeypatch):  # noqa: F811
    app, model, _, _, elder, path = world
    conversation = new_turn(elder, path)
    cache = app.state.cache
    original = cache.set

    def service_fault(key, *args, **kwargs):
        if key.startswith("qihu:turn:active:"):
            raise RedisConnectionError("private transport detail")
        return original(key, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(cache, "set", service_fault)
        result = request(elder, "POST", conversation, 503, json={"text": "你好", "allow_model": True}).json()
        assert result["error"]["code"] == "session_unavailable"
        assert "private transport detail" not in str(result) and not model.calls
    assert request(elder, "POST", conversation, json={"text": "你好"}).json()["status"] == "model_unavailable"


def test_prediction_validation_and_private_provider_errors(caplog):
    with pytest.raises(ValidationError):
        IntentPrediction.model_validate({"intents": [{"label": "urgent_help", "confidence": float("nan")}], "latency_ms": 1})
    provider = FakeProvider()
    provider.fail = True
    shadow = IntentShadow(provider, confidence=.8, timeout=.5)
    try:
        with caplog.at_level(logging.INFO, "uvicorn.error"):
            shadow.compare(IntentInput(text="虚构私密内容", role="elder"), ("companion",), "test")
        assert "provider_error" in caplog.text and "虚构私密内容" not in caplog.text
    finally:
        shadow.close()


def test_low_confidence_timeout_and_saturation(caplog, monkeypatch):
    provider = FakeProvider()
    shadow = IntentShadow(provider, confidence=.98, timeout=.02)
    data = IntentInput(text="虚构话语", role="elder")
    try:
        with caplog.at_level(logging.INFO, "uvicorn.error"):
            shadow.compare(data, ("companion",), "short")
            monkeypatch.setattr(provider, "predict", lambda *_args, **_kwargs: (_ for _ in ()).throw(TimeoutError()))
            shadow.compare(data, ("companion",), "timed")
            assert shadow.slots.acquire() and shadow.slots.acquire()
            shadow.submit(data, ("companion",), "busy")
        assert all(value in caplog.text for value in ("low_confidence", "outcome=timeout", "outcome=busy"))
        assert "虚构话语" not in caplog.text
    finally:
        shadow.close()


def test_cross_source_review_requires_distinct_sources_and_explicit_disagreement():
    source = {"id": "one", "document_id": "doc-one", "source_url": "https://example.org/a", "locator": "第 2 页",
              "date": "2024", "text": "建议每天午睡。", "topics": ["睡眠"]}
    other = source | {"id": "two", "document_id": "doc-two", "source_url": "https://example.org/b", "date": "2025",
                      "text": "建议避免午睡。"}
    review = cross_source_review("照护时要不要午睡", [source, other])
    assert [(item["id"], item["published_or_updated"]) for item in review] == [("one", "2024"), ("two", "2025")]
    assert not cross_source_review("照护时要不要午睡", [source, other | {"text": "避免午睡过长。"}])
    assert not cross_source_review("照护时要不要午睡", [source, other | {"source_url": source["source_url"]}])


def test_cross_document_conflict_withholds_claim_and_preserves_review_sources(monkeypatch):
    left = {"id": "one", "document_id": "doc-one", "source_url": "https://example.org/a", "locator": "第 1 页",
            "corpus": "nutrition_sleep", "text": "建议每天午睡。"}
    right = left | {"id": "two", "document_id": "doc-two", "source_url": "https://example.org/b",
                    "text": "建议避免午睡。", "date": "2025"}
    monkeypatch.setattr("app.rag.unified.retrieve_part", lambda *_args, **_kw: (
        [left, right], [left, right], {"status": "answered", "evidence": [left], "notice": "", "answer": "旧回答"}, [],
    ))
    result = query_care("老人要不要午睡？", "nutrition_sleep", None, None, None)
    assert result["status"] == "insufficient" and result["claims"] == []
    assert result["intents"][0]["selection"]["basis"] == "cross_document_review"
    assert result["source_reviews"][0]["sources"][1]["published_or_updated"] == "2025"
