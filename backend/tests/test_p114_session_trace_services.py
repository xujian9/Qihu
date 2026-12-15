"""Opt-in checks against disposable MySQL and Redis instances on loopback."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from math import ceil
from os import environ
from pathlib import Path
from secrets import token_hex, token_urlsafe
from threading import Event
from time import perf_counter
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic.command import upgrade
from alembic.config import Config
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import inspect
from test_p1 import enrolled, invite, make_elder, request
from test_p31_memory import confirm, new_turn, propose

from app.core import config
from app.core.config import Settings
from app.main import create_app
from app.services import session_trace


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    password = environ.get("QIHU_P114_MYSQL_PASSWORD")
    if not password:
        pytest.skip("Requires disposable MySQL and Redis on loopback ports 34461 and 36461")
    settings = Settings(
        _env_file=None, database_url=None, mysql_host="127.0.0.1", mysql_port=34461,
        mysql_database="qihu_p114_validation", mysql_user="qihu_p114", mysql_password=password,
        redis_url="redis://127.0.0.1:36461/0", jwt_secret=token_urlsafe(32),
        personal_memory_dir=tmp_path_factory.mktemp("p114-memory"),
        llm_enabled=False, vidu_video_enabled=False, intent_shadow_enabled=False, care_push_key=None,
    )
    app = create_app(settings)
    try:
        assert not inspect(app.state.engine).get_table_names(), "Use an empty test database"
        assert not app.state.cache.info("keyspace"), "Use a fresh, dedicated Redis instance"
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(config, "get_settings", lambda: settings)
            upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
        print("P114 services: MySQL", app.state.engine.dialect.server_version_info,
              "Redis", app.state.cache.info("server")["redis_version"])
        yield app
    finally:
        app.state.engine.dispose()
        app.state.cache.close()


@pytest.fixture
def actors(stack):
    with (
        closing(enrolled(lambda: TestClient(stack))) as owner,
        closing(enrolled(lambda: TestClient(stack), "elder")) as elder,
    ):
        elder_id = make_elder(owner)
        invite(owner, elder, elder_id, "self")
        yield owner, elder, f"/elders/{elder_id}"


def test_mysql_rechecks_a_redis_snapshot_after_share_is_revoked(actors, monkeypatch):
    owner, elder, path = actors
    fact = confirm(elder, path, propose(elder, new_turn(elder, path), "我喜欢听京剧。"))
    relation = next(row["id"] for row in request(elder, "GET", path + "/family").json()["items"]
                    if row["linked"] and row["permission"] == "owner")
    shares = f"{path}/memory-facts/{fact['id']}/shares"
    request(elder, "POST", shares, 204, json={"relation_id": relation})
    turn = new_turn(owner, path)
    reply = request(owner, "POST", turn, json={"text": "老人喜欢听什么？"}).json()
    assert reply["evidence"][0]["id"] == fact["id"]
    history = turn.removesuffix("/turns") + "/traces"
    assert fact["id"] in request(owner, "GET", history).text
    request(elder, "GET", history, 404)

    snapshot_taken, release_read = Event(), Event()
    read = session_trace.read

    def pause_after_read(*args):
        snapshot = read(*args)
        assert fact["id"] in snapshot[0][0]["memory_refs"]
        snapshot_taken.set()
        assert release_read.wait(10)
        return snapshot

    with monkeypatch.context() as patch:
        patch.setattr(session_trace, "read", pause_after_read)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(request, owner, "GET", history)
            try:
                assert snapshot_taken.wait(10)
                request(elder, "DELETE", shares + f"/{relation}", 204)
            finally:
                release_read.set()
            delivered = pending.result(timeout=10)

    item, = delivered.json()["items"]
    assert fact["id"] not in delivered.text
    assert item["authorization"] == "changed" and item["tasks"][0]["status"] == "restricted"
    request(elder, "POST", shares, 204, json={"relation_id": relation})
    assert fact["id"] not in request(owner, "GET", history).text


def test_redis_keeps_bounded_history_under_concurrent_writes(stack, actors):
    owner, elder, path = actors
    turn = new_turn(elder, path)
    history = turn.removesuffix("/turns") + "/traces"
    seed = request(elder, "POST", turn, json={"text": "你好。"}).json()
    context = seed["context"]
    actor_id = request(elder, "GET", "/auth/me").json()["id"]
    elder_id, conversation_id = path.split("/")[-1], turn.split("/")[-2]
    key = session_trace._key(actor_id, elder_id, conversation_id)
    cache = stack.state.cache
    assert cache.zcard(key) == 1

    def write(_):
        reply_id = uuid4().hex
        data = seed | {"context": context | {"reply": context["reply"] | {"id": reply_id}}}
        with stack.state.sessions() as db:
            session_trace.record(SimpleNamespace(app=stack), db, actor_id, elder_id, conversation_id, data)
        return reply_id

    start = perf_counter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        added = set(pool.map(write, range(120)))
    writes_ms = (perf_counter() - start) * 1000
    assert cache.zcard(key) == session_trace.MAX_HISTORY
    assert 0 < cache.ttl(key) <= session_trace.RETENTION_SECONDS
    request(owner, "GET", history, 404)
    collected = []
    cursor = None
    while True:
        page = request(elder, "GET", history, params={"cursor": cursor} if cursor else {}).json()
        collected.extend(item["id"] for item in page["items"])
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert len(collected) == len(set(collected)) == session_trace.MAX_HISTORY
    assert set(collected) <= added
    elapsed = []
    for _ in range(20):
        start = perf_counter()
        request(elder, "GET", history)
        elapsed.append((perf_counter() - start) * 1000)
    p95 = sorted(elapsed)[ceil(len(elapsed) * .95) - 1]
    print(f"P114 batch={writes_ms:.2f}ms memory={cache.memory_usage(key)}B p95={p95:.2f}ms",
          f"history_ms={[round(value, 2) for value in elapsed]}")


def test_redis_trace_command_failures_fail_safely(stack, actors):
    _, elder, path = actors
    turn = new_turn(elder, path)
    history = turn.removesuffix("/turns") + "/traces"
    request(elder, "POST", turn, json={"text": "你好。"})
    cache = stack.state.cache
    password = token_hex(24)
    name = "p114-trace-fault-" + token_hex(6)
    cache.acl_setuser(name, enabled=True, passwords=["+" + password], keys=["*"], commands=["+@all", "-zadd"])
    with Redis.from_url(stack.state.settings.redis_url, username=name, password=password, decode_responses=True,
                        socket_timeout=2, socket_connect_timeout=2) as limited:
        try:
            stack.state.cache = limited
            assert request(elder, "POST", turn, json={"text": "下午好。"}).json()["answer"]
            assert len(request(elder, "GET", history).json()["items"]) == 1
            cache.acl_setuser(name, commands=["-zrevrangebylex"])
            failure = request(elder, "GET", history, 503).json()["error"]
            assert failure["code"] == "session_unavailable"
            assert "zrevrangebylex" not in failure["message"] and name not in failure["message"]
        finally:
            stack.state.cache = cache
            cache.acl_deluser(name)
