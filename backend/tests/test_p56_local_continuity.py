from asyncio import run
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.api.companion import active_turns, cancel_turn
from app.core.errors import Problem
from app.rag.query_work import TurnCancelled
from app.services.companion_context import dialogue_window
from app.services.companion_text import LocalTurnQueue, TextModelUnavailable


def test_raw_history_window_adds_opening_only_for_explicit_reference():
    turns = [{"user": f"第 {n} 条普通聊天", "assistant": "收到。", "story": ""} for n in range(32)]
    assert dialogue_window(turns, "怎么做", "") == tuple(turns[-3:])
    assert dialogue_window(turns, "记得这次聊天开头说了什么吗", "") == (turns[0], *turns[-3:])
    assert not dialogue_window(turns, "换个话题，聊聊音乐", "")
    assert not dialogue_window(turns, "讲个故事", "start")
    assert not dialogue_window(turns, "继续", "continue")


def test_explicit_cancellation_only_signals_the_matching_login_and_conversation():
    app = SimpleNamespace(state=SimpleNamespace())
    user = SimpleNamespace(id="actor")
    own = SimpleNamespace(app=app, state=SimpleNamespace(sid="own"))
    other = SimpleNamespace(app=app, state=SimpleNamespace(sid="other"))
    token, event = uuid4(), Event()
    active_turns(own)[("own", "actor", "elder", "conversation", token.hex)] = event
    for request, elder, conversation in ((other, "elder", "conversation"), (own, "another", "conversation"),
                                         (own, "elder", "another")):
        with pytest.raises(Problem) as failure:
            run(cancel_turn(elder, conversation, token, request, user))
        assert failure.value.code == "turn_not_active" and not event.is_set()
    assert run(cancel_turn("elder", "conversation", token, own, user)).status_code == 204
    assert event.is_set()


@pytest.mark.parametrize("action", ["release", "cancel", "expire"])
def test_queue_has_one_waiter_and_releases_capacity(action):
    queue = LocalTurnQueue(wait_seconds=.35)
    first = Event()
    second = Event()
    queue.acquire(first)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(queue.acquire, second)
        until = monotonic() + .25
        while not queue.waiting and monotonic() < until:
            sleep(.005)
        assert queue.waiting
        with pytest.raises(TextModelUnavailable, match="busy"):
            queue.acquire(None)
        if action == "release":
            queue.release()
            pending.result(timeout=1)
        elif action == "cancel":
            second.set()
            with pytest.raises(TurnCancelled):
                pending.result(timeout=1)
        else:
            with pytest.raises(TextModelUnavailable, match="queue_timeout") as failure:
                pending.result(timeout=1)
            assert not failure.value.attempted
    queue.release()
    queue.acquire(None)
    queue.release()
