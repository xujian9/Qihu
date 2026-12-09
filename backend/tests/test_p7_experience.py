from contextlib import closing
from datetime import timedelta
from io import BytesIO
from threading import Event, Thread
from wave import open as open_wave

from PIL import Image
from test_p1 import enrolled, invite, make_elder, request
from test_p31_memory import confirm, new_turn, propose
from test_p31_memory import world as world

from app.models.entities import EpisodeProjection, MemoryFact, now
from app.services import episodes
from app.services.clock import local_day
from app.services.companion_media import VoiceSample
from app.services.companion_preferences import Cue
from app.services.episodes import consolidate
from app.services.personal_memory import extract


def test_emotion_decay_and_explicit_cue_filter():
    cue = Cue.from_text("我今天很难过。", timestamp=1000)
    assert cue and cue.source == "expressed"
    assert cue.weight(timestamp=1240) == 0.5
    assert cue.weight(timestamp=1900) == 0
    assert all(Cue.from_text(text) is None for text in [
        "我可能难过。", "我不难过。", "我女儿很难过。", "假如我很难过。",
    ])
    episode = extract("我昨天和家人一起去了公园。", "elder")
    assert episode and episode[0] == "家庭故事" and "昨天" in episode[2]
    assert extract("我昨天和家人一起去了公园但不要把这件事记录下来。", "elder") is None


def test_short_term_cue_and_role_guard(world):
    app, model, _, owner, elder, path = world
    turn = new_turn(elder, path)
    settings = path + "/companion-preferences"
    correct = turn.removesuffix("/turns") + "/emotion"
    question = {"text": "我今天很孤单。"}
    baseline = request(elder, "POST", turn, json=question).json()
    assert "emotion_cue" not in baseline
    request(elder, "PUT", settings + "/emotion", json={"enabled": True})
    reply = request(elder, "POST", turn, json=question).json()
    assert reply["emotion_cue"]["mood"] == "lonely"
    assert reply["answer"] != baseline["answer"] and "孤单" in reply["answer"]
    assert request(elder, "POST", turn, json={"text": "嗯。"}).json()["emotion_cue"]["mood"] == "lonely"
    assert request(elder, "PUT", correct, json={"mood": "calm"}).json()["source"] == "corrected"
    assert request(elder, "POST", turn, json={"text": "嗯。"}).json()["emotion_cue"]["mood"] == "calm"
    request(elder, "DELETE", correct, 204)
    assert "emotion_cue" not in request(elder, "POST", turn, json={"text": "嗯。"}).json()
    request(owner, "PUT", correct, 403, json={"mood": "sad"})
    assert "emotion_cue" not in request(elder, "POST", new_turn(elder, path), json={"text": "嗯。"}).json()
    assert request(elder, "POST", turn, json={"text": "我突然胸痛，呼吸困难。"}).json()["status"] == "needs_clinician"
    request(elder, "POST", turn, json=question)
    request(elder, "PUT", settings + "/emotion", json={"enabled": False})
    request(elder, "PUT", settings + "/emotion", json={"enabled": True})
    assert "emotion_cue" not in request(elder, "POST", turn, json={"text": "嗯。"}).json()
    assert not model.calls
    assert request(elder, "GET", path + "/memory-candidates").json()["total"] == 0
    values = [app.state.cache.get(key) for key in app.state.cache.scan_iter("qihu:turn:*:cue:*")]
    assert values and not any("lonely" in value for value in values)


def test_preference_delegation_and_revocation(world):
    _, _, factory, owner, elder, path = world
    settings = path + "/companion-preferences"
    defaults = request(elder, "GET", settings).json()["preferences"]
    request(owner, "GET", settings, 403)
    with closing(enrolled(factory)) as helper:
        relation = invite(owner, helper, path.split("/")[-1], "viewer")
        request(elder, "PUT", settings + "/delegate", json={"relation_id": relation})
        assert request(helper, "GET", settings).json() == {"preferences": defaults}
        changed = defaults | {"form_of_address": "friendly", "length": "brief", "familiar_topic": "garden"}
        request(helper, "PUT", settings, json=changed)
        assert "聊聊花草" in request(elder, "POST", new_turn(elder, path), json={"text": "你好"}).json()["answer"]
        request(helper, "PUT", settings + "/emotion", 403, json={"enabled": True})
        processed = request(elder, "GET", "/workspace", params={"elder_id": path.split("/")[-1]}).json()
        assert "companion_preferences" not in processed["preferences"]
        request(elder, "DELETE", settings, 204)
        request(helper, "GET", settings, 403)
        assert request(elder, "GET", settings).json()["preferences"] == defaults


def test_story_timeline_keeps_current_authorized_revision(world):
    _, _, factory, owner, elder, path = world
    turn = new_turn(elder, path)
    first = confirm(elder, path, propose(elder, turn, "我以前在学校教书。"))
    ongoing = propose(elder, turn, "我以前在社区修钟表。")
    timeline = path + "/memory-timeline"
    assert [x["id"] for x in request(elder, "GET", timeline).json()["items"]] == [first["id"]]
    second = confirm(elder, path, ongoing)
    assert request(elder, "GET", timeline).json()["total"] == 2
    outing = confirm(elder, path, propose(elder, turn, "我昨天和家人一起去了公园。"))
    reply = request(elder, "POST", turn, json={"text": "你记得我昨天和家人一起去了公园的事吗？"}).json()
    assert [item["id"] for item in reply["evidence"]] == [outing["id"]]
    vague = request(elder, "POST", turn, json={"text": "那天我做了什么？"}).json()
    assert not vague["evidence"]
    identical = propose(elder, turn, "我以前在学校教书!")
    request(elder, "POST", path + f"/memory-candidates/{identical['id']}/confirm", 409)
    with closing(enrolled(factory)) as helper:
        relation = invite(owner, helper, path.split("/")[-1], "viewer")
        url = path + f"/memory-facts/{second['id']}"
        request(elder, "POST", url + "/shares", 204, json={"relation_id": relation})
        shared = request(helper, "GET", timeline).json()["items"]
        assert [item["id"] for item in shared] == [second["id"]]
        assert "source_excerpt" not in shared[0] and shared[0]["observed_at"]
        request(elder, "PATCH", url, json={"title": "时钟维修", "category": "家庭故事", "content": "我以前修的是挂钟。"})
        assert request(helper, "GET", timeline).json()["items"] == []
        updated = request(elder, "GET", timeline).json()["items"]
        assert next(item for item in updated if item["id"] == second["id"])["revision"] == 2
        unrelated = f"/elders/{make_elder(owner)}/memory-timeline"
        request(helper, "GET", unrelated, 404)


def test_episode_summary_follows_share_and_revision(world, monkeypatch):
    app, _, factory, owner, elder, path = world
    elder_id = path.split("/")[-1]
    turn = new_turn(elder, path)
    pending = propose(elder, turn, "我昨天去了公园。")
    url = path + "/memory-episodes"
    assert request(elder, "GET", url).json()["items"] == []
    fact = confirm(elder, path, pending)
    assert request(elder, "GET", url).json()["status"] == "pending"

    def invalidate(*_args):
        raise ValueError("虚构分组输入损坏")

    with monkeypatch.context() as scoped:
        scoped.setattr(episodes, "build_entries", invalidate)
        with app.state.sessions() as db:
            assert not consolidate(db, elder_id)
            entry = db.get(EpisodeProjection, elder_id)
            assert entry.pending and entry.attempts == 1 and entry.next_attempt > now()
            assert not entry.entries
            entry.next_attempt = now()
            db.commit()
    with app.state.sessions() as db:
        assert consolidate(db, elder_id)
        assert not consolidate(db, elder_id)
    assert request(elder, "GET", url, params={"query": "公园"}).json()["items"][0]["sources"][0]["id"] == fact["id"]
    with closing(enrolled(factory)) as helper:
        relation = invite(owner, helper, elder_id, "viewer")
        fact_url = path + f"/memory-facts/{fact['id']}"
        assert request(helper, "GET", url).json()["items"] == []
        request(elder, "POST", fact_url + "/shares", 204, json={"relation_id": relation})
        assert request(helper, "GET", url).json()["items"]
        request(elder, "DELETE", fact_url + "/shares/" + relation, 204)
        assert request(helper, "GET", url).json()["items"] == []
        request(elder, "PATCH", fact_url, json={
            "category": "家庭故事", "title": "昨日见闻", "content": "我昨天去了花园。",
        })
        assert request(elder, "GET", url).json() == {"items": [], "status": "pending"}
        with app.state.sessions() as db:
            assert consolidate(db, elder_id)
        assert request(elder, "GET", url, params={"query": "公园"}).json()["items"] == []
        request(elder, "POST", fact_url + "/revoke")
        assert request(elder, "GET", url).json()["items"] == []


def test_timeline_filters_sensitive_legacy_source_before_excerpt(world):
    app, _, _, _, elder, path = world
    record = confirm(elder, path, propose(elder, new_turn(elder, path), "我昨天去了公园。"))
    with app.state.sessions() as db:
        fact = db.get(MemoryFact, record["id"])
        fact.content = "我昨天去了公园。" + "旧版记忆" * 60 + "电话"
        db.commit()
    assert request(elder, "GET", path + "/memory-timeline").json()["items"] == []


def test_image_check_only_and_media_unconfigured(world):
    _, _, _, owner, elder, path = world
    photo = BytesIO()
    Image.new("RGB", (32, 20), "#336677").save(photo, "PNG")
    url = path + "/companion-image"
    body = {"file": ("synthetic.png", photo.getvalue(), "image/png")}
    checked = request(elder, "POST", url, files=body).json()
    assert checked == {"source": "image_file", "width": 32, "height": 20, "format": "PNG", "orientation": "横图"}
    request(elder, "POST", url, 422, files={"file": ("x.png", b"<html>", "image/png")})
    other = f"/elders/{make_elder(owner)}/companion-image"
    request(elder, "POST", other, 404, files=body)
    status = request(elder, "GET", path + "/companion-media").json()
    assert status == {"speech": "browser", "image": "local_inspection",
                      "authorized_voice": "unconfigured", "video": "unconfigured"}


def test_voice_preview_revoke_during_provider_request(world):
    app, _, factory, owner, elder, path = world
    entered, release = Event(), Event()
    audio = BytesIO()
    with open_wave(audio, "wb") as writer:
        writer.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        writer.writeframes(bytes(1600))

    class OfflinePreview:
        def accepts(self, _speaker, voice):
            return voice == "synthetic-tone"

        def preview(self, voice, text):
            assert voice == "synthetic-tone" and "合成语音" in text
            entered.set()
            assert release.wait(10)
            return VoiceSample(audio.getvalue())

    with closing(enrolled(factory)) as speaker:
        relation = invite(owner, speaker, path.split("/")[-1], "viewer")
        consent = request(owner, "POST", path + "/voice-consents", 201, json={
            "speaker": "虚构声音提供者", "scope": "AI标识试听",
            "expires": str(local_day() + timedelta(days=1)), "relation_id": relation,
        }).json()["id"]
        url = path + "/voice-consents/" + consent
        body = {"voice_id": "synthetic-tone", "agreed_to_ai_preview": True}
        request(owner, "PUT", url + "/voice-id", 403, json=body)
        request(speaker, "PUT", url + "/voice-id", 503, json=body)
        app.state.p7_voice_provider = OfflinePreview()
        request(speaker, "PUT", url + "/voice-id", 204, json=body)
        assert request(elder, "GET", path + "/companion-media/voices").json()[0]["id"] == consent
        release.set()
        response = request(elder, "POST", url + "/preview")
        assert response.headers["x-voice-type"] == "ai-synthesis"
        assert response.content == audio.getvalue()
        entered.clear()
        release.clear()
        status = []
        worker = Thread(target=lambda: status.append(elder.post("/api/v1" + url + "/preview").status_code))
        worker.start()
        try:
            assert entered.wait(10)
            request(speaker, "POST", url + "/revoke")
        finally:
            release.set()
            worker.join(10)
        assert status == [403]
        assert request(elder, "GET", path + "/companion-media/voices").json() == []
        request(elder, "POST", url + "/preview", 403)


def test_video_contract_accepts_only_checked_companionship(world):
    app, _, factory, owner, elder, path = world
    root = path + "/companion-media/video-sessions"
    delivered, stopped = [], []

    class OfflineVideo:
        def ready(self):
            return True

        def deliver(self, session_id, text):
            delivered.append((session_id, text))

        def stop(self, session_id):
            stopped.append(session_id)

    request(elder, "POST", root, 503)
    app.state.p7_video_provider = OfflineVideo()
    request(owner, "POST", root, 403)
    sid = request(elder, "POST", root, 201).json()["session_id"]
    turn = new_turn(elder, path)
    reply = request(elder, "POST", turn, json={"video_session_id": sid, "text": "你好。"}).json()
    assert delivered == [(sid, reply["answer"])]
    urgent = request(elder, "POST", turn, json={"video_session_id": sid, "text": "我突然胸痛，呼吸困难。"}).json()
    assert urgent["video_delivery"] == "screen_only" and len(delivered) == 1
    with closing(enrolled(factory, "elder")) as other:
        other_id = make_elder(owner)
        invite(owner, other, other_id, "self")
        other_turn = new_turn(other, f"/elders/{other_id}")
        request(other, "POST", other_turn, 403, json={"video_session_id": sid, "text": "你好。"})
    request(elder, "DELETE", root + "/" + sid, 204)
    assert stopped == [sid]
    request(elder, "POST", turn, 403, json={"video_session_id": sid, "text": "你好。"})
