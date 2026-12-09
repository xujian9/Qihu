"""Opt-in P4.3 HTTP benchmark instrumentation, reused for both versions."""

import json
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from threading import Event, Lock
from time import perf_counter, sleep
from unittest.mock import patch

import httpx
from fastapi.responses import JSONResponse
from p42_evaluation import run
from redis import Redis
from redis.client import Pipeline
from sqlalchemy import event

from app.agents import care_graph as graph
from app.api import companion
from app.dependencies import security

current = ContextVar("p43_request", default=None)
samples = []
serial = Lock()


def measure(bucket, name, tick):
    if bucket is not None:
        with serial:
            bucket[name].append(round((perf_counter() - tick) * 1000, 4))


def stage(function, name):
    @wraps(function)
    def timed(*args, **kwargs):
        tick = perf_counter()
        try:
            return function(*args, **kwargs)
        finally:
            measure(current.get(), name, tick)
    return timed


class Observe:
    def __init__(self, app, **_kwargs):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].endswith("/turns"):
            return await self.app(scope, receive, send)
        bucket = defaultdict(list)
        token = current.set(bucket)
        tick = perf_counter()

        async def captured(message):
            flag = scope.get("state", {}).get("turn_disconnected")
            if flag is not None and flag.is_set():
                bucket["outgoing_after_disconnect"].append(message["type"])
            if message["type"] == "http.response.body" and message.get("body"):
                payload = json.loads(message["body"])
                if "evidence_status" in payload:
                    bucket["evidence_status"] = payload["evidence_status"]
                    bucket["professional_intents"] = payload["professional_intents"]
            await send(message)

        try:
            return await self.app(scope, receive, captured)
        finally:
            measure(bucket, "server_total", tick)
            flag = scope.get("state", {}).get("turn_disconnected")
            bucket["disconnected"] = flag is not None and flag.is_set()
            samples.append(dict(bucket))
            current.reset(token)


def app_factory(create, *args, **kwargs):
    app = create(*args, **kwargs)
    app.add_middleware(Observe)

    @event.listens_for(app.state.engine, "before_cursor_execute")
    def sql_start(_db, _cursor, _stmt, _params, ctx, _many):
        ctx.p43_tick = perf_counter()

    @event.listens_for(app.state.engine, "after_cursor_execute")
    def sql_end(_db, _cursor, stmt, _params, ctx, _many):
        measure(current.get(), "mysql", ctx.p43_tick)
        if "FOR UPDATE" in stmt:
            measure(current.get(), "mysql_lock_query", ctx.p43_tick)

    return app


def main():
    import p42_evaluation as evaluate

    create = evaluate.create_app
    retrieve = graph.bounded_retrieval

    def measured_retrieval(callback, query, *args, **kwargs):
        bucket = current.get()

        def execute(query_text):
            tick = perf_counter()
            try:
                return callback(query_text)
            finally:
                measure(bucket, "rag", tick)

        return retrieve(execute, query, *args, **kwargs)

    # Compile a measurement-only copy so the wrapped classifier is captured as a graph node.
    with patch.object(graph, "classify", stage(graph.classify, "route")):
        measured_graph = graph.compile_graph()
    output = Path(os.environ["P42_OUTPUT"])
    fixture = evaluate.FIXTURE.with_name(os.environ.get("P43_FIXTURE", evaluate.FIXTURE.name))
    faults = evaluate.fault_injection

    def cancellation_probes(users, sessions, cache, traces):
        results = faults(users, sessions, cache, traces)
        if not os.getenv("P43_FIXTURE"):
            return results
        client = users["elder_b"]
        address = sessions["elder_b", "b"]
        path = address.split("/conversations", 1)[0] + "/memory-candidates"
        message_path = address.removesuffix("/turns") + "/messages"
        before = evaluate.call(client, "GET", path)["total"]
        messages_before = evaluate.call(client, "GET", message_path)["total"]
        entered, finished = Event(), Event()
        audit = companion.audit

        def delayed_audit(*args):
            audit(*args)
            entered.set()
            sleep(.25)
            finished.set()

        with patch.object(companion, "audit", delayed_audit):
            with httpx.Client(base_url=evaluate.API, cookies=client.cookies, trust_env=False, timeout=.12) as cancelled:
                try:
                    cancelled.post(address, json={"text": "我喜欢听二胡。", "propose_memory": True})
                except httpx.ReadTimeout:
                    results["candidate_disconnected"] = True
            results["candidate_entered_before_commit"] = entered.wait(2) and finished.wait(2)
            sleep(.1)
        after = evaluate.call(client, "GET", path)["total"]
        results["cancelled_candidate_count_change"] = after - before
        results["cancelled_message_count_change"] = evaluate.call(client, "GET", message_path)["total"] - messages_before

        profile = address.split("/conversations", 1)[0]
        fact = evaluate.call(client, "GET", profile + "/memory-facts", params={"status": "confirmed"})["items"][0]
        relation = next(row for row in evaluate.call(client, "GET", profile + "/family")["items"] if row["permission"] == "owner")
        share = f"{profile}/memory-facts/{fact['id']}/shares"
        started, release = Event(), Event()
        original = companion.execute

        def hold(*args):
            started.set()
            assert release.wait(5)
            return original(*args)

        with patch.object(companion, "execute", hold), ThreadPoolExecutor(max_workers=1) as pool:
            job = pool.submit(evaluate.send, users["owner"], sessions["owner", "b"],
                              "老人喜欢听什么？另外认知障碍老人的睡眠问题包括早醒吗？")
            try:
                assert started.wait(5)
                evaluate.call(client, "DELETE", f"{share}/{relation['id']}", 204)
            finally:
                release.set()
            response, elapsed = job.result()
        data = response.json()
        results["local_revoke_in_flight"] = {"http": response.status_code, "status": data.get("status"),
                                             "evidence": len(data.get("evidence", [])), "elapsed_ms": elapsed}
        evaluate.call(client, "POST", share, 204, json={"relation_id": relation["id"]})
        return results

    with (
        patch.object(evaluate, "create_app", lambda *a, **k: app_factory(create, *a, **k)),
        patch.object(evaluate, "FIXTURE", fixture),
        patch.object(evaluate, "fault_injection", cancellation_probes),
        patch.object(graph, "GRAPH", measured_graph),
        patch.object(graph, "bounded_retrieval", measured_retrieval),
        patch.object(companion, "elder_access", stage(companion.elder_access, "elder_access")),
        patch.object(companion, "conversation_access", stage(companion.conversation_access, "conversation_access")),
        patch.object(companion, "lookup", stage(companion.lookup, "anima")),
        patch.object(companion, "evidence_reply", stage(companion.evidence_reply, "merge")),
        patch.object(Redis, "execute_command", stage(Redis.execute_command, "redis")),
        patch.object(Pipeline, "execute", stage(Pipeline.execute, "redis_pipeline")),
        patch.object(JSONResponse, "render", stage(JSONResponse.render, "json_render")),
        patch.object(security, "redis_call", stage(security.redis_call, "session_and_rate_redis")),
    ):
        run(output)
    output.with_name(output.stem + "_profile.json").write_text(json.dumps(samples, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
