import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from sqlalchemy import select
from test_p1 import enrolled, invite, request
from test_p8_care_planning import act, clock, create, schedule, today
from test_p31_memory import world  # noqa: F401

from app.api import care_notifications
from app.models.care_notifications import CareNotice
from app.services.care_notifications import run_notice_cycle
from app.services.web_push import b64


class Provider:
    public_key = "fixture"

    def __init__(self, *codes):
        self.codes = iter(codes)
        self.calls = []

    def send(self, device, payload, topic):
        self.calls.append((device.device_id, json.loads(payload), topic))
        return next(self.codes, 201)


def register(app, owner, elder, path, provider):
    app.state.care_push = provider
    device = str(uuid4())
    key = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    url = path + "/care-planning/push/" + device
    body = {"endpoint": "https://fcm.googleapis.com/fcm/send/fixture", "auth": b64(bytes(16)), "p256dh": b64(key)}
    request(owner, "PUT", url, 403, json=body)
    request(elder, "PUT", url, 422, json=body | {"endpoint": "https://127.0.0.1/fixture"})
    request(elder, "PUT", url, 204, json=body)
    return device, url


def test_background_dedup_device_reassignment_and_display_receipt(world, monkeypatch):  # noqa: F811
    app, _, _, owner, elder, path = world
    when = clock(monkeypatch)
    monkeypatch.setattr(care_notifications, "local_now", lambda: when)
    plan = create(owner, path, schedule(when))
    provider = Provider()
    first, first_url = register(app, owner, elder, path, provider)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: run_notice_cycle(app.state.sessions, provider, instant=when), range(2)))
    assert len(provider.calls) == 1 and provider.calls[0][0] == first
    _, stale, _ = provider.calls[0]
    second, second_url = register(app, owner, elder, path, provider)
    assert request(elder, "GET", first_url).json()["other_device"]
    assert request(elder, "GET", second_url).json()["enabled"]
    endpoint = "/care-reminder-display"
    assert not request(elder, "POST", endpoint, json=stale).json()["display"]
    row = today(elder, path)["items"][0]
    act(elder, path, row, "snooze")
    when += timedelta(minutes=15)
    run_notice_cycle(app.state.sessions, provider, instant=when)
    assert len(provider.calls) == 2 and provider.calls[-1][0] == second
    _, valid, _ = provider.calls[-1]
    assert request(elder, "POST", endpoint, json=valid).json()["display"]
    assert not request(elder, "POST", endpoint, json=valid).json()["display"]
    request(elder, "POST", endpoint, json=valid | {"displayed": True})
    request(elder, "DELETE", second_url, 204)
    delivery = f"{path}/care-planning/plans/{plan['id']}/delivery"
    with app.state.sessions() as db:
        statuses = {row.slot: row.status for row in db.scalars(select(CareNotice))}
    assert "displayed" in statuses.values()
    assert request(owner, "GET", delivery).json() is None
    assert not request(owner, "GET", path + "/care-planning/history").json()["items"]


def test_quiet_retry_restart_redis_and_expiration(world, monkeypatch):  # noqa: F811
    app, _, _, owner, elder, path = world
    when = clock(monkeypatch)
    plan = create(owner, path, schedule(when, repeat="weekly"))
    provider = Provider(503, 410)
    _, url = register(app, owner, elder, path, provider)
    request(owner, "PUT", path + "/care-planning/quiet-hours", json={"start": "09:00", "end": "12:00"})
    run_notice_cycle(app.state.sessions, provider, instant=when)
    assert not provider.calls
    app.state.engine.dispose()
    request(owner, "PUT", path + "/care-planning/quiet-hours", json={"start": None, "end": None})
    run_notice_cycle(app.state.sessions, provider, instant=when + timedelta(seconds=31))
    app.state.engine.dispose()
    with monkeypatch.context() as m:
        m.setattr(app.state.cache, "get", lambda *_: (_ for _ in ()).throw(AssertionError("scheduler used Redis")))
        run_notice_cycle(app.state.sessions, provider, instant=when + timedelta(minutes=2))
    assert len(provider.calls) == 2
    assert not request(elder, "GET", url).json()["enabled"]
    uri = f"{path}/care-planning/plans/{plan['id']}/delivery"
    assert request(owner, "GET", uri).json()["reason"] == "subscription_expired"
    next_week = when + timedelta(weeks=54)
    request(owner, "PUT", path + "/care-planning/quiet-hours", json={"start": "09:00", "end": "12:00"})
    run_notice_cycle(app.state.sessions, provider, instant=next_week)
    run_notice_cycle(app.state.sessions, provider, instant=next_week + timedelta(days=1))
    assert request(owner, "GET", uri).json()["state"] == "expired"


def test_family_revocation_cancels_queued_notice(world, monkeypatch):  # noqa: F811
    app, _, factory, owner, elder, path = world
    when = clock(monkeypatch)
    provider = Provider()
    register(app, owner, elder, path, provider)
    with closing(enrolled(factory)) as manager:
        invite(owner, manager, path.split("/")[-1], "manager")
        plan = create(manager, path, schedule(when))
        request(owner, "PUT", path + "/care-planning/quiet-hours", json={"start": "09:00", "end": "12:00"})
        run_notice_cycle(app.state.sessions, provider, instant=when)
        member = next(row for row in request(owner, "GET", path + "/family").json()["items"] if row["permission"] == "manager")
        request(owner, "DELETE", f"{path}/family/{member['id']}", 204)
        request(manager, "GET", path + "/care-planning/plans", 404)
        run_notice_cycle(app.state.sessions, provider, instant=when + timedelta(hours=3))
        assert not provider.calls
        assert request(owner, "GET", path + "/care-planning/plans").json()["items"][0]["status"] == "paused"
        changes = request(owner, "GET", f"{path}/care-planning/plans/{plan['id']}/changes").json()["items"]
        assert any(row["action"] == "care_plan.authorization_revoked" for row in changes)
