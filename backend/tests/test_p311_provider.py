import asyncio
import json
from threading import Event, Timer

import fakeredis
import httpx
import pytest

from app.core.config import Settings
from app.rag.query_work import TurnCancelled
from app.services.companion_fallback import companionship_reply, unavailable_companionship
from app.services.companion_quality import (
    boundary_reply,
    delivers_story,
    dialogue_story_mode,
    respectful_address,
    unsupported_companionship,
    unsupported_details,
)
from app.services.companion_routing import COMPANION_CONTINUATION, route
from app.services.companion_text import OpenAICompatibleText, TextModelUnavailable


def test_short_story_turns_continue_only_with_story_context():
    delivered = {"user": "说个童话", "assistant": "从前，小猫遇见了月亮。", "story": "delivered"}
    pending = delivered | {"assistant": "", "story": "pending"}
    ordinary = {"user": "我今天很高兴", "assistant": "愿意听您说说。", "story": ""}
    assert dialogue_story_mode("你随便说一个", [delivered]) == "start"
    assert dialogue_story_mode("可以", [delivered]) == "continue"
    assert dialogue_story_mode("可以", [pending]) == "start"
    assert dialogue_story_mode("然后呢", [ordinary]) == ""
    assert not delivers_story("我可以为您讲一个关于星星的童话。", continuation=False)
    assert delivers_story(
        "从前，一只小猫在屋檐下躲雨。它遇见一只折了翅膀的小鸟，便把干草送过去。最后雨停了，小鸟也找到了回家的路。",
        continuation=False,
    )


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


@pytest.mark.parametrize(("question", "instruction"), [
    ("我想听故事", "第三人称原创童话"),
    ("你能给我分享一首歌吗", "不引用已有歌曲歌词"),
])
def test_creative_companionship_uses_plain_text_and_keeps_quota(question, instruction):
    requests = []

    def handler(request):
        requests.append(json.loads(request.content))
        return reply()

    model = provider(handler, llm_daily_calls=1)
    assert model.generate(question, actor_id="test-person", elder_id="test-elder").answer == "早上好。"
    assert instruction in requests[0]["messages"][0]["content"]
    assert "response_format" not in requests[0]
    with pytest.raises(TextModelUnavailable, match="call_limit") as blocked:
        model.generate(question, actor_id="test-person", elder_id="test-elder")
    assert not blocked.value.attempted and len(requests) == 1
    assert unavailable_companionship(question, "call_limit") != unavailable_companionship(question, "timeout")


def test_provider_discriminates_truncation():
    model = provider(lambda _: httpx.Response(200, json={
        "choices": [{"finish_reason": "length", "message": {"content": "没有讲完的故事"}}],
    }))
    with pytest.raises(TextModelUnavailable, match="response_truncated") as error:
        generate(model)
    assert error.value.attempted


@pytest.mark.parametrize("question", [
    "可以给我讲一个故事吗", "能不能给我讲个童话？", "我想听一个小故事。",
    "能推荐一本关于园艺的故事书吗？", "您喜欢听歌吗？", "这个游戏的名字是什么？",
])
def test_general_questions_never_inherit_a_personal_story_lookup(question):
    care, memory, followup = route(question, "companion", "你记得我女儿叫什么名字吗？")
    assert (care, memory, followup) == ("", "", False)


def test_creative_and_grounded_clauses_keep_their_own_routes():
    assert route("您能说说我以前的故事吗？", "companion")[1]
    care, memory, _ = route(
        "请编一个养老院里的虚构故事。另外认知障碍老人反复提问怎么处理？", "companion",
    )
    assert care == "认知障碍老人反复提问怎么处理" and not memory


def test_local_first_does_not_reserve_paid_budget_or_send_cloud_requests():
    calls = []

    def handler(request):
        calls.append(request)
        assert request.url.host == "127.0.0.1" and request.url.port == 8075
        assert json.loads(request.content)["stream"]
        packets = [
            {"model": "fixture-model", "choices": [{"delta": {"content": "我愿意听您说。"}, "finish_reason": None}]},
            {"model": "fixture-model", "choices": [{"delta": {}, "finish_reason": "stop"}],
             "timings": {"predicted_per_second": 18.0}},
        ]
        return httpx.Response(200, text="".join(f"data: {json.dumps(packet)}\n\n" for packet in packets)
                              + "data: [DONE]\n\n")

    model = provider(handler, companion_llm_backend="llama_cpp", companion_local_first=True,
                     companion_llm_base_url="http://127.0.0.1:8075/v1", llm_isolated_test=False,
                     llm_test_actor_ids=[], llm_test_elder_ids=[], llm_daily_calls=1, llm_daily_token_budget=1)
    for _ in range(2):
        output = generate(model)
        assert output.answer == "我愿意听您说。"
        assert output.timings["first_content_ms"] >= 0 and output.timings["decode_tokens_per_s"] == 18
    assert len(calls) == 2 and not model.cache.keys("qihu:llm:*")
    model.generate("可以", actor_id="test-person", elder_id="test-elder",
                   history=({"user": "讲个故事", "assistant": "从前，有一只小猫。"},), story_action="continue")
    payload = json.loads(calls[-1].content)
    messages = payload["messages"]
    assert [message["role"] for message in messages] == ["system", "user", "assistant", "user"]
    assert [message["content"] for message in messages[1:]] == ["讲个故事", "从前，有一只小猫。", "可以"]
    assert payload["chat_template_kwargs"]["enable_thinking"] is False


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


def test_p1063_empathy_address_and_fallbacks_are_not_over_blocked():
    lonely = "我今天感觉有些孤单。"
    answer = respectful_address("我理解你的感受，今天是否有什么可以帮到你的呢？")
    assert "你" not in answer and not unsupported_companionship(lonely, answer)
    assert respectful_address("你们好") == "你们好"
    # Real personal claims stay blocked even next to an empathetic phrase.
    assert unsupported_companionship(lonely, "我理解您的感受，您的女儿很快就来。")
    assert unsupported_companionship(lonely, "我理解您的感受是因为女儿很少来看您。")
    assert unsupported_companionship(lonely, "您的心情因为女儿回来变好了。")
    assert unsupported_companionship(lonely, "院子里这条狗是您的。")
    assert unsupported_companionship(lonely, "我一直在旁边为您。")
    assert unsupported_companionship("下午想找人聊两句。", "您下午有事吗？需要我陪伴您吗？")
    assert "联系家人" in companionship_reply(lonely)
    assert "陪您聊" in companionship_reply("下午想找人聊两句。")


def test_p1063_story_pronoun_continues_only_for_non_human_it():
    assert COMPANION_CONTINUATION.fullmatch("它后来和谁碰面了？")
    assert COMPANION_CONTINUATION.fullmatch("那它最后回家了吗")
    assert not COMPANION_CONTINUATION.fullmatch("他后来和谁碰面了？")
    assert not COMPANION_CONTINUATION.fullmatch("它后来和谁碰面了，我儿子叫什么名字，还有今天的安排？")


def test_free_reply_cannot_add_observed_details_or_ai_memoirs():
    assert unsupported_details("房间安静。", "阳光照进来，鸟鸣真好听。")
    assert unsupported_details("我听了一个故事。", "从前，我常在巷口借伞。")
    assert not unsupported_details("听见雨声了。", "雨声有时很舒缓。")
    assert not unsupported_details("请编个小故事。", "从前，有只麻雀听见了雨声。")
