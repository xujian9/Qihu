"""Phase 4 tests: dementia-care time orientation, routing, and local model stability."""

from __future__ import annotations

from datetime import datetime
from threading import Event, Thread
from time import sleep

import httpx
import pytest

from app.agents.care_graph import safety
from app.api.companion import TIME_ORIENTATION_QUERY, time_orientation_reply
from app.core.config import Settings
from app.services.companion_routing import route
from app.services.companion_text import LocalTurnQueue, OpenAICompatibleText, TextModelUnavailable


def test_cantonese_plain_text_emergency_triggers_safety_triage():
    for phrase in (
        "我心口翳悶抖唔到氣，快啲叫白車！",
        "我而家抖唔到氣，心口好痛",
        "我啱啱跌親撞親個頭流好多血",
    ):
        gated = safety({"question": phrase, "previous": "", "dialect_original": ""})
        assert gated.get("reply", {}).get("status") == "needs_clinician", f"Missed Cantonese safety: {phrase}"

    # Reported speech / negated help must not falsely trigger ambulance emergency.
    safe_neg = safety({"question": "唔使叫白車，我只係睇緊電影講救護車", "previous": "", "dialect_original": ""})
    assert safe_neg.get("reply") is None


def test_time_orientation_mandarin_and_cantonese():
    for phrase in (
        "今天星期几？",
        "今天几号？",
        "现在几点了？",
        "现在是白天还是黑夜？",
        "今日星期幾？",
        "而家幾點？",
    ):
        assert TIME_ORIENTATION_QUERY.search(phrase), f"Missed orientation phrase: {phrase}"

    reply, meta = time_orientation_reply(datetime(2026, 12, 15, 14, 30))
    assert "2026年12月15日" in reply
    assert "星期二" in reply
    assert "下午" in reply
    assert "14:30" in reply
    assert meta == {"date": "2026年12月15日", "weekday": "星期二", "period": "下午", "time": "14:30"}


def test_dementia_care_topics_route_to_rag():
    for query in (
        "老人出现幻觉和妄想说东西被偷了怎么办",
        "家里怎么用日历和时钟做时间定向和现实导向",
        "长辈黄昏焦躁日落综合征晚上不肯睡",
        "老人拒绝换衣和抗拒洗澡怎么温和应对",
        "用老照片做怀缅活动有什么技巧",
    ):
        care_query, _, _ = route(query, "companion")
        assert care_query, f"Expected dementia care routing for: {query}"


def test_local_turn_queue_bounded_concurrency():
    queue = LocalTurnQueue(wait_seconds=2)
    cancel = Event()
    queue.acquire(cancel)

    acquired_second = Event()

    def worker_two():
        queue.acquire(cancel)
        acquired_second.set()
        queue.release()

    t2 = Thread(target=worker_two)
    t2.start()
    sleep(0.05)

    # Third concurrent request must immediately fail with "busy" (1 running + 1 waiting max).
    with pytest.raises(TextModelUnavailable) as exc_info:
        queue.acquire(cancel)
    assert exc_info.value.reason == "busy"
    assert exc_info.value.attempted is False

    queue.release()
    t2.join(timeout=2)
    assert acquired_second.is_set()


def test_local_client_retries_transient_connect_error():
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise httpx.ConnectError("worker restarting", request=request)
        body = (
            'data: {"model":"qihu-qwen3-4b-base","choices":[{"index":0,"delta":{"content":"我在听。"},"finish_reason":null}]}\n\n'
            'data: {"model":"qihu-qwen3-4b-base","choices":[{"index":0,"delta":{},"finish_reason":"stop"}],"usage":{"prompt_tokens":10,"completion_tokens":4,"total_tokens":14}}\n\n'
            "data: [DONE]\n\n"
        )
        return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})

    settings = Settings(
        llm_enabled=True,
        companion_llm_backend="llama_cpp",
        companion_local_first=True,
        companion_llm_base_url="http://127.0.0.1:8075/v1",
        companion_llm_model="qihu-qwen3-4b-base",
    )
    client = OpenAICompatibleText(settings, cache=object(), transport=httpx.MockTransport(handler))
    output = client.generate("你好", role="elder", actor_id="u1", elder_id="e1")
    assert attempts["count"] == 2
    assert output.answer == "我在听。"
    assert output.attempts == 2
