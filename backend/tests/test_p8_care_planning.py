from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from uuid import uuid4

from redis.exceptions import ConnectionError
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from test_p1 import enrolled, invite, request
from test_p31_memory import world  # noqa: F401

from app.api import care_planning
from app.services.clock import CARE_TZ


def clock(monkeypatch, *, hour=10):
    value = datetime(2026, 12, 6, hour, 0, tzinfo=CARE_TZ)
    monkeypatch.setattr(care_planning, "local_now", lambda: value)
    return value


def schedule(instant, **fields):
    return {"kind": "water", "start_day": instant.date().isoformat(), "at": "09:00", "repeat": "daily",
            "reminder": True, "source": "user", "title": "喝杯水", "request_key": str(uuid4()), **fields}


def create(client, path, data):
    return request(client, "POST", path + "/care-planning/plans", 201, json=data).json()


def today(client, path):
    return request(client, "GET", path + "/care-planning/today").json()


def act(client, path, row, action, status=200, key=None):
    return request(client, "POST", f"{path}/care-planning/plans/{row['plan_id']}/days/{row['day']}", status, json={
        "request_key": key or str(uuid4()), "plan_revision": row["plan_revision"], "revision": row["revision"], "action": action,
    }).json()


def test_confirmation_and_family_sharing(world, monkeypatch):  # noqa: F811
    _, model, factory, owner, elder, path = world
    instant = clock(monkeypatch)
    data = schedule(instant, kind="cognitive", source="suggestion", title=None)
    plan = create(owner, path, data)
    assert [node["agent"] for node in plan["trace"]] == ["safety", "care", "companion", "care_plan"]
    nomination = today(elder, path)
    assert not nomination["items"] and nomination["suggestions"][0]["id"] == plan["id"]
    uri = f"{path}/care-planning/plans/{plan['id']}/transition"
    request(elder, "POST", uri, json={"revision": 1, "action": "confirm"})
    row = today(elder, path)["items"][0]
    assert row["due"] and row["status"] == "pending" and not model.calls
    assert not today(owner, path)["items"]
    act(owner, path, row, "complete", 403)
    done = act(elder, path, row, "complete")
    assert not done["due"] and done["status"] == "completed"
    assert not request(owner, "GET", path + "/care-planning/history").json()["items"]
    with closing(enrolled(factory)) as outsider:
        request(outsider, "GET", path + "/care-planning/plans", 404)
    shared = act(elder, path, done, "share")
    assert today(owner, path)["items"][0]["status"] == "completed"
    reopened = act(elder, path, shared, "reopen")
    assert reopened["status"] == "pending" and not reopened["shared"]
    assert not request(owner, "GET", path + "/care-planning/history").json()["items"]


def test_due_quiet_snooze_repeat_and_restart(world, monkeypatch):  # noqa: F811
    app, _, factory, owner, elder, path = world
    instant = clock(monkeypatch, hour=23)
    monkeypatch.setattr(care_planning, "local_now", lambda: instant.replace(microsecond=8642))
    plan = create(owner, path, schedule(instant, repeat="weekly", at="22:30"))
    request(owner, "PUT", path + "/care-planning/quiet-hours", json={"start": "22:00", "end": "07:00"})
    assert not today(elder, path)["items"][0]["due"]
    request(owner, "PUT", path + "/care-planning/quiet-hours", json={"start": None, "end": None})
    row = today(elder, path)["items"][0]
    result = act(elder, path, row, "snooze")
    assert not result["due"] and result["snooze_until"] == "2026-12-06T23:15:00+08:00"
    app.state.engine.dispose()
    with closing(factory()) as new_client:
        new_client.cookies.update(elder.cookies)
        assert not today(new_client, path)["items"][0]["due"]
        monkeypatch.setattr(care_planning, "local_now", lambda: instant + timedelta(minutes=15))
        assert today(new_client, path)["items"][0]["due"]
        act(new_client, path, result, "skip")
        monkeypatch.setattr(care_planning, "local_now", lambda: instant + timedelta(days=1))
        assert not today(new_client, path)["items"]
        monkeypatch.setattr(care_planning, "local_now", lambda: instant + timedelta(days=7))
        next_row = today(new_client, path)["items"][0]
        assert next_row["due"] and next_row["plan_id"] == plan["id"] and next_row["revision"] == 0


def test_revision_conflicts_retry_and_idempotency(world, monkeypatch):  # noqa: F811
    _, _, factory, owner, elder, path = world
    instant = clock(monkeypatch)
    data = schedule(instant)

    def parallel_create(_index):
        with closing(factory()) as client:
            client.cookies.update(owner.cookies)
            return create(client, path, data)["id"]

    with ThreadPoolExecutor(max_workers=2) as workers:
        first, second = workers.map(parallel_create, range(2))
    assert first == second
    request(owner, "POST", path + "/care-planning/plans", 409, json=data | {"title": "不同活动"})
    row = today(elder, path)["items"][0]
    start = act(elder, path, row, "start")
    failed = act(elder, path, start, "fail")
    key = str(uuid4())
    resumed = act(elder, path, failed, "retry", key=key)
    assert resumed["status"] == "pending" and act(elder, path, failed, "retry", key=key) == resumed
    act(elder, path, start, "complete", 409)
    cancel = f"{path}/care-planning/plans/{first}/transition"
    request(owner, "POST", cancel, json={"action": "cancel", "revision": 1})
    assert today(elder, path)["items"][0]["status"] == "cancelled"
    act(elder, path, resumed, "complete", 409)


def test_revocation_stops_manager_tasks_and_viewer_cannot_write(world, monkeypatch):  # noqa: F811
    _, _, factory, owner, elder, path = world
    instant = clock(monkeypatch)
    with closing(enrolled(factory)) as manager, closing(enrolled(factory)) as viewer:
        elder_id = path.rsplit("/", 1)[-1]
        relation = invite(owner, manager, elder_id, "manager")
        invite(owner, viewer, elder_id, "viewer")
        request(viewer, "POST", path + "/care-planning/plans", 403, json=schedule(instant))
        assert not request(viewer, "GET", path + "/care-planning/plans").json()["can_edit"]
        create(manager, path, schedule(instant))
        row = act(elder, path, today(elder, path)["items"][0], "start")
        request(owner, "DELETE", f"{path}/family/{relation}", 204)
        request(manager, "GET", path + "/care-planning/plans", 404)
        assert today(elder, path)["items"][0]["status"] == "paused"
        act(elder, path, row, "complete", 409)
    own = create(elder, path, schedule(instant, title="本人私有安排"))
    assert own["id"] not in [row["id"] for row in request(owner, "GET", path + "/care-planning/plans").json()["items"]]


def test_risk_and_database_redis_recovery(world, monkeypatch):  # noqa: F811
    app, _, _, owner, elder, path = world
    instant = clock(monkeypatch)
    base = path + "/care-planning"
    high_risk = request(owner, "POST", base + "/plans", 422, json=schedule(instant, title="我突然胸痛，呼吸困难")).json()
    assert high_risk["error"]["code"] == "care_plan_safety"
    medical = request(owner, "POST", base + "/plans", 422, json=schedule(instant, title="整理处方剂量")).json()
    assert medical["error"]["code"] in {"care_plan_clinical", "care_plan_safety"}
    def database_failure(_conn, _cursor, statement, *_args):
        if statement.startswith("INSERT INTO care_task_events"):
            raise OperationalError("", (), RuntimeError("fixture outage"))

    create(owner, path, schedule(instant))
    row = today(elder, path)["items"][0]
    key = str(uuid4())
    event.listen(app.state.engine, "before_cursor_execute", database_failure)
    try:
        act(elder, path, row, "complete", 500, key=key)
    finally:
        event.remove(app.state.engine, "before_cursor_execute", database_failure)
    assert not request(elder, "GET", base + "/history").json()["items"]

    def redis_failure(*_args):
        raise ConnectionError("fixture outage")

    with monkeypatch.context() as failure:
        failure.setattr(app.state.cache, "get", redis_failure)
        act(elder, path, row, "complete", 503, key=key)
    assert act(elder, path, row, "complete", key=key)["status"] == "completed"
