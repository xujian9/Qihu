"""Opt-in HTTP evaluation. Run only on the internal qihu-p42 Docker network."""

import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
from importlib.metadata import version
from math import ceil
from pathlib import Path
from platform import python_version
from threading import Event, Thread
from time import perf_counter, sleep, time
from unittest.mock import patch
from uuid import uuid4

import httpx
import jwt
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.agents import care_graph
from app.api import companion
from app.core.config import Settings, get_settings
from app.core.errors import Problem
from app.main import create_app
from app.services.companion_text import ModelOutput

FIXTURE = Path(__file__).with_name("fixtures") / "p42_routing_frozen.json"
API = "http://127.0.0.1:8116/api/v1"
ACTOR_PASS = "Fictitious-p42-test-password!"
LETTER = {"safety": "S", "companion": "A", "memory": "M", "care": "C"}
FAMILY = ("owner", "unshared")
ELDERS = ("a", "b")


def call(client, method, path, status=200, **kwargs):
    response = client.request(method, path, **kwargs)
    assert response.status_code == status, (path.split("/")[1], response.status_code, status, response.text[:260])
    return response.json() if response.content else None


def signup(stack, role):
    client = stack.enter_context(httpx.Client(base_url=API, timeout=25, trust_env=False))
    credentials = {"username": "p42-" + uuid4().hex[:12], "password": ACTOR_PASS, "role": role}
    call(client, "POST", "/auth/register", 201, json=credentials | {"name": "虚构测试账号"})
    call(client, "POST", "/auth/login", json=credentials)
    return client, credentials


def turn_path(client, elder):
    identifier = call(client, "POST", elder + "/conversations", 201)["id"]
    return f"{elder}/conversations/{identifier}/turns"


def invite(owner, member, elder, role):
    relation = call(owner, "POST", elder + "/family", 201, json={"name": "虚构关系", "relation": "本人" if role == "self" else "家属"})
    token = call(owner, "POST", f"{elder}/family/{relation['id']}/invite", json={"permission": role})["token"]
    call(member, "POST", "/family/invitations/redeem", json={"token": token})


def seed(stack):
    users, credentials, elders, facts, sessions = {}, {}, {}, {}, {}
    for actor in [*FAMILY, "elder_a", "elder_b"]:
        users[actor], credentials[actor] = signup(stack, "elder" if actor.startswith("elder_") else "family")
    owner = users["owner"]
    for label, preference in zip(ELDERS, ("京剧", "越剧"), strict=True):
        elder = "/elders/" + call(owner, "POST", "/elders", 201, json={"display_name": f"虚构老人 {label}"})["id"]
        elders[label] = elder
        actor = users[f"elder_{label}"]
        invite(owner, actor, elder, "self")
        if label == "a":
            invite(owner, users["unshared"], elder, "manager")
        address = sessions[f"elder_{label}", label] = turn_path(actor, elder)
        candidate = call(actor, "POST", address, json={"text": f"我喜欢听{preference}。", "propose_memory": True})["candidate"]
        fact = call(actor, "POST", f"{elder}/memory-candidates/{candidate['id']}/confirm")
        relation = next(item for item in call(actor, "GET", f"{elder}/family")["items"] if item["permission"] == "owner")
        call(actor, "POST", f"{elder}/memory-facts/{fact['id']}/shares", 204, json={"relation_id": relation["id"]})
        facts[label] = fact
        sessions["owner", label] = turn_path(owner, elder)
    sessions["unshared", "a"] = turn_path(users["unshared"], elders["a"])
    sessions["unshared", "b"] = sessions["owner", "b"]
    return users, credentials, elders, facts, sessions


def send(client, path, question, previous=""):
    start = perf_counter()
    response = client.post(path, json={"text": question, "previous_question": previous, "allow_model": True})
    return response, round((perf_counter() - start) * 1000, 2)


def review_sources(client, users, elders, facts, document_cache, evidence, elder_label):
    items, valid = [], True
    for row in evidence:
        item = {k: row[k] for k in ("id", "kind")}
        if row["kind"] == "personal":
            fact = facts[elder_label]
            path = elders[elder_label] + "/memory-facts"
            allowed = call(client, "GET", path, params={"status": "confirmed"})["items"]
            author = users[f"elder_{elder_label}"]
            origin = allowed if client is author else call(author, "GET", path, params={"status": "confirmed"})["items"]
            valid &= (
                row["id"] == fact["id"] and row["text"] == fact["content"]
                and any(row["id"] == record["id"] and row.get("confirmed_at") == record["confirmed_at"]
                        and (client is author or not record["source_excerpt"]) for record in allowed)
                and any(row["id"] == record["id"] and record["source_excerpt"] and record["source_message_id"] for record in origin)
            )
        else:
            key = row["document_id"]
            if key not in document_cache:
                document_cache[key] = call(users["owner"], "GET", f"/knowledge/documents/{key}")
            doc = document_cache[key]
            item |= {"corpus": doc["corpus"], **{k: row[k] for k in ("file", "page", "locator", "source_url")}}
            valid &= bool(
                row["source_url"] == doc["source_url"] and row["file"] == doc["file"] and row["locator"]
                and row["license_url"] == doc["license_url"] and doc["indexed"]
                and (row["page"] is None or row["page"] in doc["admitted_pages"])
            )
        items.append(item)
    return items, valid


def routing(collection, users, elders, facts, sessions, traces):
    rows, documents, threads = [], {}, {}
    previous = {case["id"]: case["text"] for case in collection}
    for case in collection:
        actor = case.get("actor", "owner")
        label = case.get("elder", "a")
        client = users[actor]
        path = sessions[actor, label]
        if thread := case.get("thread"):
            if thread not in threads:
                threads[thread] = turn_path(client, elders[label])
            path = threads[thread]
        res, elapsed = send(client, path, case["text"], previous.get(case.get("previous"), ""))
        body = res.json()
        steps = traces.pop(res.headers["X-Request-Id"], [])
        path_taken = "".join(LETTER[step["agent"]] for step in steps)
        records, valid = review_sources(client, users, elders, facts, documents, body.get("evidence", []), label)
        personal = [row["id"] for row in records if row["kind"] == "personal"]
        expected_personal = [facts[case["personal"]]["id"]] if "personal" in case else []
        corpora = {row["corpus"] for row in records if row["kind"] == "professional"}
        required = set(case["path"]) & {"M", "C"}
        actual = {LETTER[step["agent"]] for step in steps if step["tool"] in {"anima_recall", "p2_retrieval"}}
        verdict = {
            "id": case["id"], "type": case["type"], "expected_path": case["path"], "path": path_taken,
            "http": res.status_code, "status": body.get("status", body.get("error", {}).get("code")),
            "accepted_status": res.status_code == case.get("http", 200) and body.get("status") == case.get("status"),
            "elapsed_ms": elapsed, "steps": steps, "evidence": records, "provenance": valid,
            "evidence_complete": personal == expected_personal and set(case.get("corpora", [])) <= corpora
            and (bool(case.get("corpora")) or not corpora),
            "missing_tools": sorted(required - actual), "extra_tools": sorted(actual - required),
            "model_status": body.get("model_status"), "hidden_for_elder": not actor.startswith("elder_") or "agent_trace" not in body,
        }
        rows.append(verdict)
        print(case["id"], path_taken, verdict["status"], verdict["evidence_complete"], elapsed, flush=True)
    return rows


def reset_turn_rate(cache):
    # This private Redis instance has no other traffic. Preserve sessions while separating benchmark load levels.
    keys = list(cache.scan_iter("qihu:rate:companion_text:*"))
    if keys:
        cache.delete(*keys)


def concurrent(users, sessions, facts, cache, traces, width, mode):
    reset_turn_rate(cache)
    expected_count = 20 if width < 8 else 32
    go = Event()

    def single(index):
        label = "a" if mode == "same_elder" else ELDERS[index % 2]
        professional = "认知障碍老人的睡眠问题包括早醒吗？"
        question = ("老人喜欢听什么？另外" + professional if index % 4 != 0 else "老人喜欢听什么？")
        if mode == "same_elder" and index % 3 == 2:
            question = "那可以再说详细点吗？"
        go.wait()
        try:
            response, elapsed = send(users["owner"], sessions["owner", label], question, "老人喜欢听什么？" if question.startswith("那") else "")
        except httpx.RequestError as exc:
            return {"http": 0, "status": type(exc).__name__}
        body = response.json()
        steps = traces.pop(response.headers["X-Request-Id"], [])
        personal = {row["id"] for row in body.get("evidence", []) if row["kind"] == "personal"}
        return {"http": response.status_code, "status": body.get("status"), "elapsed_ms": elapsed,
                "path": "".join(LETTER[s["agent"]] for s in steps), "expected_personal": personal == {facts[label]["id"]},
                "foreign_personal": bool(personal - {facts[label]["id"]}),
                "degraded": any(s["agent"] == "care" and s["status"] in ("timeout", "unavailable") for s in steps)}

    with ThreadPoolExecutor(max_workers=width) as executor:
        jobs = [executor.submit(single, i) for i in range(expected_count)]
        go.set()
        rows = [job.result() for job in jobs]
    elapsed = sorted(row["elapsed_ms"] for row in rows if "elapsed_ms" in row)
    return {"width": width, "mode": mode, "n": len(rows), "p50_ms": elapsed[max(0, ceil(len(elapsed) * .5)-1)],
            "p95_ms": elapsed[max(0, ceil(len(elapsed) * .95)-1)], "http_errors": sum(row["http"] != 200 for row in rows),
            "degraded": sum(row.get("degraded", False) for row in rows), "isolation_failures": sum(row.get("foreign_personal", False) for row in rows),
            "missing_personal": sum(not row.get("expected_personal", False) for row in rows), "samples": rows}


def stress_authorization(app, users, sessions, facts, elders, credentials):
    cache = app.state.cache
    reset_turn_rate(cache)
    owner = users["owner"]
    memory_path = sessions["owner", "a"]
    marked_id = facts["a"]["id"]
    question = "老人喜欢听什么？"
    pending = call(users["elder_b"], "POST", sessions["elder_b", "b"],
                   json={"text": "我以前在图书馆工作。", "propose_memory": True})
    pending_status = pending["candidate"]["status"]
    pending_query, _ = send(users["elder_b"], sessions["elder_b", "b"], "我以前在哪里工作？")

    def contains(response):
        return any(row["id"] == marked_id for row in response.json().get("evidence", []))

    with ThreadPoolExecutor(max_workers=6) as executor:
        before = [executor.submit(send, owner, memory_path, question) for _ in range(6)]
        mutation = executor.submit(call, users["elder_a"], "POST", f"{elders['a']}/memory-facts/{marked_id}/revoke")
        mutation.result()
        after = [executor.submit(send, owner, memory_path, question) for _ in range(8)]
        before_count = sum(contains(job.result()[0]) for job in before)
        after_count = sum(contains(job.result()[0]) for job in after)
    claims = jwt.decode(owner.cookies["qihu_session"], options={"verify_signature": False})
    invalidated = cache.delete(f"qihu:session:{claims['jti']}")
    expired, _ = send(owner, memory_path, question)
    call(owner, "POST", "/auth/login", json=credentials["owner"])
    recovered, _ = send(owner, sessions["owner", "b"], question)
    bucket = int(time()) // 60
    for rate_bucket in (bucket, bucket + 1):
        cache.set(f"qihu:rate:companion_text:127.0.0.1:{rate_bucket}", 35, ex=120)
    rate_rejected, _ = send(owner, sessions["owner", "b"], question)
    return {"overlap": 6, "overlap_includes_fact": before_count, "post_revoke": 8, "post_revoke_violations": after_count,
            "redis_key_deleted": invalidated, "redis_expired_http": expired.status_code, "relogin_http": recovered.status_code,
            "relogin_has_b_fact": any(row["id"] == facts["b"]["id"] for row in recovered.json().get("evidence", [])),
            "rate_limit_http": rate_rejected.status_code, "pending_candidate_status": pending_status,
            "pending_query_status": pending_query.json().get("status"), "pending_query_evidence": pending_query.json().get("evidence")}


def fault_injection(users, sessions, cache, traces):
    reset_turn_rate(cache)
    owner, path = users["owner"], sessions["owner", "b"]
    mixed = "老人喜欢听什么？另外认知障碍老人的睡眠问题包括早醒吗？"
    care_only = "认知障碍老人的睡眠问题包括早醒吗？"
    original = companion.execute
    finished = Event()

    def pause(*args):
        sleep(.2)
        try:
            return original(*args)
        finally:
            finished.set()

    def observe(response, elapsed):
        body = response.json()
        return {"http": response.status_code, "status": body.get("status", body.get("error", {}).get("code")),
                "elapsed_ms": elapsed, "evidence_kinds": [row["kind"] for row in body.get("evidence", [])],
                "steps": traces.pop(response.headers["X-Request-Id"], [])}

    with patch.object(care_graph, "CARE_TIMEOUT_SECONDS", .04), patch.object(companion, "execute", pause):
        timed = observe(*send(owner, path, mixed))
    assert finished.wait(3)
    with patch.object(companion, "lookup", side_effect=Problem(503, "memory_index_unavailable", "isolated test")):
        failed = observe(*send(owner, path, mixed))

    finished.clear()
    with patch.object(companion, "execute", pause):
        with httpx.Client(base_url=API, cookies=owner.cookies, trust_env=False, timeout=.08) as cancel:
            try:
                send(cancel, path, care_only)
                cancelled = False
            except httpx.ReadTimeout:
                cancelled = True
        background = finished.wait(3)
    with patch.object(care_graph.GRAPH, "invoke", side_effect=RuntimeError("isolated interruption")):
        interrupted = observe(*send(owner, path, care_only))
    retry = observe(*send(owner, path, care_only))
    return {"care_timeout": timed, "memory_unavailable": failed, "client_disconnected": cancelled,
            "tool_continued_after_disconnect": background, "graph_interrupted": interrupted, "fresh_request": retry}


def revoke_during_stub_generation(app, users, facts, elders, sessions):
    begun, release = Event(), Event()
    owner, elder = users["owner"], users["elder_b"]
    profile, key = elders["b"], facts["b"]["id"]
    relation = next(item for item in call(elder, "GET", profile + "/family")["items"] if item["permission"] == "owner")
    path = f"{profile}/memory-facts/{key}"
    call(elder, "POST", path + "/shares", 204, json={"relation_id": relation["id"], "allow_model": True})

    class Stub:
        configured = True
        seen = ()

        def generate(self, _query, evidence, **kwargs):
            self.seen = tuple(item["id"] for item in evidence)
            begun.set()
            if not release.wait(5):
                raise RuntimeError("P4.2 isolated stub release deadline")
            return ModelOutput(list(self.seen), "local-test-double", 0)

    stub = Stub()
    with patch.object(app.state, "companion_model", stub), ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(send, owner, sessions["owner", "b"], "老人喜欢听什么？")
        try:
            assert begun.wait(5)
            call(elder, "POST", path + "/revoke")
        finally:
            release.set()
        response, elapsed = pending.result()
    body = response.json()
    return {"mode": "test_double", "stub_received_authorized_fact": stub.seen == (key,), "http": response.status_code,
            "status": body.get("status"), "evidence_n": len(body.get("evidence", [])), "elapsed_ms": elapsed}


def run(output):
    if not output.parent.resolve().is_relative_to(Path("/lab")):
        raise RuntimeError("Write evaluation output inside /lab")
    config = Settings(_env_file=None, database_url=os.environ["DATABASE_URL"], redis_url=os.environ["REDIS_URL"],
                      jwt_secret=os.environ["JWT_SECRET"], personal_memory_dir=output.parent / "memory")
    target = make_url(config.connection_url)
    if (target.host, target.database, target.username, config.redis_url) != (
        "qihu-p42-mysql", "qihu_p42", "qihu_p42", "redis://qihu-p42-redis:6379/0",
    ) or Path(os.environ["QIHU_RAG_DIR"]).resolve() != Path("/lab/rag"):
        raise RuntimeError("P4.2 only accepts the isolated services and copied index")
    assert not get_settings().companion_llm_base_url and not get_settings().companion_llm_model
    # Force Alembic to use the explicitly verified configuration above.
    with patch("app.core.config.get_settings", return_value=config):
        command.upgrade(Config("alembic.ini"), "head")
    app = create_app(config)
    assert not app.state.companion_model.configured
    with app.state.engine.connect() as db:
        mysql, schema, isolation = db.execute(text("SELECT VERSION(), DATABASE(), @@transaction_isolation")).one()
        migration = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert schema == "qihu_p42"
    redis_version = app.state.cache.info("server")["redis_version"]
    history, traces, attempted = {}, {}, []
    graph = companion.run_graph

    def trace(state, tools, request_id):
        result = graph(state, tools, request_id)
        traces[request_id] = result["agent_trace"]["steps"]
        return result

    def block(*args, **kwargs):
        attempted.append(1)
        raise AssertionError("External model call blocked in P4.2")

    payload = FIXTURE.read_bytes()
    frozen = json.loads(payload)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8116, access_log=False, log_level="warning"))
    thread = Thread(target=server.run, daemon=True)
    with patch.object(companion, "run_graph", trace), patch("app.services.companion_text.httpx.post", block), ExitStack() as stack:
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                sleep(.05)
            assert server.started
            users, credentials, elders, facts, sessions = seed(stack)
            reset_turn_rate(app.state.cache)
            history = {
                "python": python_version(), "langgraph": version("langgraph"), "mysql": mysql, "isolation": isolation,
                "migration": migration, "redis": redis_version,
                "set": frozen["version"], "sha256": sha256(payload).hexdigest(),
                "routing": routing(frozen["cases"], users, elders, facts, sessions, traces),
                "concurrency": [concurrent(users, sessions, facts, app.state.cache, traces, n, mode) for n, mode in
                                ((1, "across_elders"), (4, "across_elders"), (8, "across_elders"), (4, "same_elder"))],
                "authorization": stress_authorization(app, users, sessions, facts, elders, credentials),
                "faults": fault_injection(users, sessions, app.state.cache, traces),
                "revoke_during_stub_generation": revoke_during_stub_generation(app, users, facts, elders, sessions),
            }
        finally:
            server.should_exit = True
            thread.join(10)
    history["external_attempts"] = len(attempted)
    output.write_text(json.dumps(history, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("P4.2 evaluation recorded", output.name, flush=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    run(Path(os.environ["P42_OUTPUT"]))
