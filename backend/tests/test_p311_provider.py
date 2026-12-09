import asyncio
import json
from threading import Event, Timer

import fakeredis
import httpx
import pytest

from app.core.config import Settings
from app.rag.query_work import TurnCancelled
from app.services.companion_quality import boundary_reply, unsupported_companionship, unsupported_details
from app.services.companion_routing import route
from app.services.companion_text import OpenAICompatibleText, TextModelUnavailable


def provider(handler, **settings):
    base = dict(jwt_secret="p311-model-test-xxxxxxxxxxxxxxxxxxxxx",
                companion_llm_base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                companion_llm_model="fixture-model", companion_llm_api_key="fixture-secret",
                llm_enabled=True, llm_isolated_test=True, llm_test_actor_ids=["test-person"],
                llm_test_elder_ids=["test-elder"])
    return OpenAICompatibleText(Settings(**(base | settings)), cache=fakeredis.FakeRedis(decode_responses=True),
                                transport=httpx.MockTransport(handler))


def generate(model, **kwargs):
    return model.generate("请说早安。", actor_id="test-person", elder_id="test-elder", **kwargs)


def reply():
    return httpx.Response(200, json={
        "model": "fixture-model", "choices": [{"finish_reason": "stop", "message": {"content": "早上好。"}}],
        "usage": {"prompt_tokens": 40, "completion_tokens": 4, "total_tokens": 44},
    })


@pytest.mark.parametrize(("fault", "reason", "attempts"), [
    (httpx.ReadTimeout("test timeout"), "timeout", 1),
    (httpx.ConnectError("test connection"), "network", 2),
    (429, "rate_limited", 1), (401, "credentials", 1), (503, "upstream", 1),
])
def test_provider_faults_do_not_leak_vendor_messages(fault, reason, attempts):
    calls = []

    def handler(request):
        calls.append(request)
        if isinstance(fault, int):
            return httpx.Response(fault, text="sensitive vendor body")
        raise fault

    with pytest.raises(TextModelUnavailable, match=reason) as error:
        generate(provider(handler))
    assert "sensitive" not in str(error.value) and len(calls) == attempts


def test_model_defaults_allowlist_and_quotas():
    calls = []

    def handler(request):
        calls.append(request)
        return reply()

    assert not provider(handler, llm_enabled=False).configured
    assert not provider(handler, llm_isolated_test=False).configured
    assert not provider(handler, companion_llm_api_key="").configured
    assert not provider(handler, companion_llm_base_url="https://dashscope.aliyuncs.com.evil.test/compatible-mode/v1").configured
    model = provider(handler, llm_daily_calls=1)
    with pytest.raises(TextModelUnavailable, match="disabled"):
        model.generate("请说早安。", actor_id="other", elder_id="test-elder")
    with pytest.raises(TextModelUnavailable, match="disabled"):
        model.generate("请说早安。", actor_id="test-person", elder_id="other")
    assert generate(model).usage["total_tokens"] == 44
    with pytest.raises(TextModelUnavailable, match="call_limit"):
        generate(model)
    with pytest.raises(TextModelUnavailable, match="token_budget"):
        generate(provider(handler, llm_daily_token_budget=1))
    with pytest.raises(TextModelUnavailable, match="input_budget"):
        generate(provider(handler, llm_input_budget=256))
    assert len(calls) == 1


def test_provider_cancellation_stops_wait_and_http_transport():
    disconnected, closed = Event(), Event()

    async def handler(_request):
        timer = Timer(.08, disconnected.set)
        timer.start()
        try:
            await asyncio.sleep(5)
        finally:
            timer.cancel()
            closed.set()

    with pytest.raises(TurnCancelled):
        generate(provider(handler), cancelled=disconnected)
    assert closed.is_set()


def test_connect_retry_rechecks_permissions_before_second_http_request():
    checks, calls = [], []

    def check_permission():
        checks.append(True)
        if len(checks) == 2:
            raise TextModelUnavailable("memory_changed", attempted=False)

    def handler(request):
        calls.append(request)
        raise httpx.ConnectError("test connection")

    with pytest.raises(TextModelUnavailable, match="memory_changed") as error:
        generate(provider(handler), before_dispatch=check_permission)
    assert len(calls) == 1 and len(checks) == 2 and error.value.attempted


def test_route_keeps_personal_clause_out_of_p2_and_refreshes_followup():
    care, memory, _ = route("我喜欢听京剧；认知障碍老人反复提问时如何沟通？", "companion")
    assert "京剧" in memory and "京剧" not in care
    assert route("那能再说具体一点吗？", "companion", care) == (care, "", True)
    assert route("那能再说具体一点吗？", "companion", memory) == ("", memory, True)
    assert route("我以前喜欢散步现在还适合每天出去吗？", "companion")[:2] == (
        "现在还适合每天出去吗", "我以前喜欢散步",
    )


def test_loopback_provider_uses_numbered_evidence_and_rejects_untrusted_endpoint():
    def handler(request):
        assert str(request.url) == "http://127.0.0.1:8074/v1/chat/completions"
        assert "Authorization" not in request.headers
        payload = json.loads(request.content)
        assert payload["chat_template_kwargs"] == {"enable_thinking": False}
        assert "internal-source" not in payload["messages"][1]["content"]
        response = reply().json()
        response["choices"][0]["message"]["content"] = '{"1":1}'
        return httpx.Response(200, json=response)

    settings = {"companion_llm_backend": "llama_cpp", "companion_llm_api_key": "",
                "companion_llm_base_url": "http://127.0.0.1:8074/v1"}
    model = provider(handler, **settings)
    assert model.configured
    for endpoint in ("http://127.0.0.1.example.test:8074/v1", "http://localhost:8074/v1",
                     "http://127.0.0.1:8074/v1?target=other", "https://dashscope.aliyuncs.com/compatible-mode/v1"):
        assert not provider(handler, **(settings | {"companion_llm_base_url": endpoint})).configured
    output = model.generate("怎样交流？", [{"id": "internal-source", "kind": "professional", "text": "说话可以慢一点。"}],
                            grounded=True, actor_id="test-person", elder_id="test-elder")
    assert output.answer == {"claims": [{"evidence_id": "internal-source", "quote": "说话可以慢一点。",
                                          "text": "说话可以慢一点。"}]}


def test_local_companionship_protects_identity_and_avoids_unsupported_facts():
    assert "AI" in boundary_reply("你就是我女儿吗？")
    assert "没有可靠的信息" in boundary_reply("你还记得上星期陪我去哪儿了吗？")
    assert "确认后" in boundary_reply("帮我确认并开启饮水计划")
    assert unsupported_companionship("可以编个故事吗？", "您的女儿住在杭州。")
    assert unsupported_companionship("今天窗边风很凉。", "今天窗边风很凉。")
    assert not unsupported_companionship("可以编个故事吗？", "从前有只麻雀，借着屋檐躲过了一阵雨。")


def test_free_reply_cannot_add_observed_details_or_ai_memoirs():
    assert unsupported_details("房间安静。", "阳光照进来，鸟鸣真好听。")
    assert unsupported_details("我听了一个故事。", "从前，我常在巷口借伞。")
    assert not unsupported_details("听见雨声了。", "雨声有时很舒缓。")
    assert not unsupported_details("请编个小故事。", "从前，有只麻雀听见了雨声。")
