import json
import os
from contextlib import closing
from io import BytesIO
from uuid import uuid4

import fakeredis
import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from app.core.config import Settings
from app.core.db import Base
from app.dependencies.security import COOKIE, password_hash
from app.main import create_app
from app.models.entities import User

PREFIX = "/api/v1"
PASS = "Fictitious-test-password-6!"


@pytest.fixture(scope="module")
def factory(tmp_path_factory):
    live_url = os.getenv("QIHU_TEST_URL")
    if live_url:
        yield lambda: httpx.Client(base_url=live_url, timeout=12)
        return
    settings = Settings(
        database_url="sqlite://", jwt_secret="tests-only-configuration-xxxxxxxxxxxx",
        personal_memory_dir=tmp_path_factory.mktemp("p1-memory"),
    )
    app = create_app(settings, cache=fakeredis.FakeRedis(decode_responses=True))
    Base.metadata.create_all(app.state.engine)
    with app.state.engine.begin() as connection:
        connection.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32))"))
        connection.execute(text("INSERT INTO alembic_version VALUES ('test-fixture')"))
    yield lambda: TestClient(app)
    app.state.engine.dispose()


def request(client, method, path, status=200, **kwargs):
    response = client.request(method, PREFIX + path, **kwargs)
    assert response.status_code == status, (path, response.status_code, response.text[:400])
    return response


def enrolled(factory, role="family"):
    client = factory()
    credentials = {"username": "p1test-" + uuid4().hex[:12], "password": PASS, "role": role}
    request(client, "POST", "/auth/register", 201, json={**credentials, "name": "虚构验收账号"})
    request(client, "POST", "/auth/login", json=credentials)
    return client


def make_elder(client):
    return request(client, "POST", "/elders", 201, json={"display_name": "演示老人甲", "age": 71}).json()["id"]


def test_passwordless_switch_between_designated_demo_roles(factory, monkeypatch):
    if os.getenv("QIHU_TEST_URL"):
        pytest.skip("测试需向进程内应用注入虚构账号映射")
    with closing(factory()) as client, closing(factory()) as signed_out:
        app = client.app
        suffix = uuid4().hex[:8]
        demo_names = {role: f"demo-{role}-{suffix}" for role in ("family", "elder")}
        with app.state.engine.begin() as database:
            database.execute(User.__table__.insert(), [
                {"id": str(uuid4()), "username": name, "password_hash": password_hash.hash(PASS),
                 "role": role, "display_name": "虚构测试用户", "enabled": True}
                for role, name in (("admin", "admin"), *demo_names.items())
            ])
        request(signed_out, "POST", "/auth/demo-switch", 401, json={"role": "elder"})
        with closing(enrolled(factory)) as ordinary:
            request(ordinary, "POST", "/auth/demo-switch", 404, json={"role": "elder"})
            monkeypatch.setattr(app.state, "local_test_login_aliases", demo_names, raising=False)
            request(ordinary, "POST", "/auth/demo-switch", 403, json={"role": "elder"})
        direct_login = request(
            client, "POST", "/auth/login", json={"username": demo_names["family"], "password": PASS, "role": "family"}
        )
        assert direct_login.json()["demoSwitch"] is False
        request(client, "POST", "/auth/demo-switch", 403, json={"role": "elder"})
        family = request(
            client, "POST", "/auth/login", json={"username": "admin", "password": PASS, "role": "family"}
        ).json()
        assert family["demoSwitch"] is True
        family_cookie = client.cookies.get(COOKIE)
        request(client, "POST", "/auth/demo-switch", 422, json={"role": "admin"})
        elder = request(client, "POST", "/auth/demo-switch", json={"role": "elder"}).json()
        assert elder["id"] != family["id"] and elder["role"] == "elder"
        assert request(client, "GET", "/auth/me").json() == elder
        request(signed_out, "GET", "/auth/me", 401, headers={"Cookie": f"{COOKIE}={family_cookie}"})
        assert request(client, "POST", "/auth/demo-switch", json={"role": "family"}).json() == family


@pytest.fixture(scope="module")
def rag_users(factory):
    with closing(enrolled(factory)) as family, closing(enrolled(factory, "elder")) as elder:
        yield family, elder


@pytest.mark.skipif(not os.getenv("QIHU_RAG_TEST"), reason="需要已发布的本地医学索引")
def test_medical_knowledge_live_workflow(factory, rag_users):
    family, elder = rag_users
    with closing(factory()) as anonymous:
        request(anonymous, "GET", "/knowledge/documents", 401)
        request(elder, "GET", "/knowledge/documents", 403)
        request(family, "POST", "/knowledge/retrieve", 422, json={"query": "痴呆", "top_k": 21})
        status = request(family, "GET", "/knowledge/status").json()
        documents = request(family, "GET", "/knowledge/documents", params={"size": 100}).json()["items"]
        assert status["status"] == "ready"
        assert len(documents) == status["documents"]
        assert sum(doc["indexed"] for doc in documents) == status["approved"]
        assert sum(doc["chunks"] for doc in documents if doc["indexed"]) == status["chunks"]
        assert all(not doc["indexed"] for doc in documents if doc["review"] != "approved")
        query = {"query": "阿兹海默病的中度阶段可能有哪些表现？", "category": "发展阶段"}
        found = request(family, "POST", "/knowledge/retrieve", json=query).json()
        assert found["release"] == status["release"]
        assert found["items"]
        assert all(hit["category"] == "发展阶段" and hit["source_url"].startswith("https://") for hit in found["items"])
        reply = request(family, "POST", "/knowledge/answer", json=query).json()
        assert reply["status"] == "answered" and reply["mode"] == "extractive"
        evidence = reply["evidence"][0]
        detail = request(family, "GET", f"/knowledge/documents/{evidence['document_id']}").json()
        assert detail["source_url"] == evidence["source_url"] and detail["indexed"]
        assert evidence in found["items"]
        unsupported = request(
            family, "POST", "/knowledge/answer", json={"query": "痴呆与火星尘土之间有确定因果吗？"}
        ).json()
        assert unsupported["status"] == "insufficient" and not unsupported["evidence"]
        no_sources = request(family, "POST", "/knowledge/retrieve", json=query | {"category": "医学指南"}).json()
        assert no_sources["items"] == []
        if status.get("version") == "p2-medical-v2":
            policy = next(doc for doc in documents if doc["category"] == "卫生政策")
            assert policy["authority"] == "authoritative"
            assert policy["source_verification"] == "verified"
            assert policy["reuse_status"] == "official_administrative_text"
            assert policy["index_state"] == "indexed"
            assert policy["admitted_pages"] == [2, 3, 4, 7, 8, 9]
            held = next(doc for doc in documents if doc["publisher"] == "世界卫生组织（WHO）")
            assert held["authority"] == "authoritative" and held["reuse_status"] == "limited_extracts"
            assert held["index_state"] == "held" and held["admission_requirements"]
            ordinary = request(family, "POST", "/knowledge/retrieve", json={"query": query["query"]}).json()
            assert all(hit["category"] != "卫生政策" for hit in ordinary["items"])
            plan = "国家行动计划怎样推进老年期痴呆筛查与早期干预？"
            policy_answer = request(family, "POST", "/knowledge/answer", json={"query": plan}).json()
            assert policy_answer["status"] == "answered"
            assert "卫生政策" in policy_answer["answer"]
            assert policy_answer["evidence"][0]["document_id"] == policy["id"]


@pytest.mark.skipif(not os.getenv("QIHU_CARE_RAG_TEST"), reason="需要已发布的照护索引")
def test_caregiving_rag_live_workflow(rag_users):
    corpus = "caregiving_guides"
    family, elder = rag_users
    query = {"query": "认知障碍长者找不到厕所，家里可以怎么用标记提醒？", "corpus": corpus, "category": "如厕失禁"}
    request(elder, "POST", "/knowledge/answer", 403, json=query)
    stats = request(family, "GET", "/knowledge/status").json()["libraries"]
    assert stats["medical_knowledge"]["chunks"] == 101
    assert stats[corpus]["ready"] and stats[corpus]["files"] == stats[corpus]["reviewed"] == 32
    rows = request(family, "GET", "/knowledge/documents", params={"corpus": corpus}).json()["items"]
    assert len(rows) == 32
    approved = {row["id"]: row for row in rows if row["indexed"]}
    assert len(approved) == stats[corpus]["indexed"]
    assert sum(row["chunks"] for row in approved.values()) == stats[corpus]["chunks"]
    duplicate = next(row for row in rows if row["catalog_id"] == "OLD-09")
    assert not duplicate["indexed"] and duplicate["review"] == "duplicate"
    assert duplicate["duplicate_of"].startswith("communication/")

    result = request(family, "POST", "/knowledge/retrieve", json=query).json()
    assert set(result["releases"]) == {corpus}
    assert result["items"]
    assert all(hit["corpus"] == corpus and hit["document_id"] in approved for hit in result["items"])
    assert all("如厕失禁" in hit["topics"] for hit in result["items"])
    for hit in result["items"]:
        doc = approved[hit["document_id"]]
        assert hit["file"] == doc["file"] and hit["source_url"] == doc["source_url"]
        assert hit["page"] in (doc["admitted_pages"] or [None])
        assert hit["locator"] in doc["admitted_locators"]

    reply = request(family, "POST", "/knowledge/answer", json=query).json()
    assert reply["status"] == "answered" and reply["evidence"]
    assert reply["evidence"][0]["document_id"] in approved
    mixed = request(
        family,
        "POST",
        "/knowledge/retrieve",
        json={"query": "阿尔茨海默病早期居家照护和疾病发展阶段", "corpus": "all", "top_k": 20},
    ).json()
    assert {corpus, "medical_knowledge"} <= set(mixed["releases"])
    assert {corpus, "medical_knowledge"} <= {hit["corpus"] for hit in mixed["items"]}
    request(family, "POST", "/knowledge/retrieve", 422, json=query | {"corpus": "medical_knowledge"})


@pytest.mark.skipif(not os.getenv("QIHU_COMM_RAG_TEST"), reason="需要已发布的沟通索引")
def test_communication_rag_live_workflow(rag_users):
    corpus = "communication"
    family, elder = rag_users
    query = {
        "query": "老人总是问同一件事，照护者怎样回应重复提问？",
        "corpus": corpus,
        "category": "重复提问与记忆困难",
    }
    request(elder, "POST", "/knowledge/retrieve", 403, json=query)
    stats = request(family, "GET", "/knowledge/status").json()["libraries"]
    assert (stats["medical_knowledge"]["chunks"], stats["caregiving_guides"]["chunks"]) == (101, 33)
    assert stats[corpus]["ready"]
    rows = request(family, "GET", "/knowledge/documents", params={"corpus": corpus}).json()["items"]
    assert len(rows) == stats[corpus]["files"]
    approved = {row["id"]: row for row in rows if row["indexed"]}
    assert sum(row["chunks"] for row in approved.values()) == stats[corpus]["chunks"]
    duplicate = next(row for row in rows if row["catalog_id"] == "OR-ALZ")
    assert duplicate["review"] == "duplicate" and duplicate["duplicate_of"].startswith("caregiving_guides/")
    hits = request(family, "POST", "/knowledge/retrieve", json=query).json()
    assert hits["items"] and set(hits["releases"]) == {corpus}
    assert all(hit["document_id"] in approved and query["category"] in hit["topics"] for hit in hits["items"])
    reply = request(family, "POST", "/knowledge/answer", json=query).json()
    assert reply["status"] == "answered"
    evidence = reply["evidence"][0]
    doc = request(family, "GET", f"/knowledge/documents/{evidence['document_id']}").json()
    assert evidence["file"] == doc["file"] and evidence["source_url"] == doc["source_url"]
    assert evidence["page"] in doc["admitted_pages"] and evidence["locator"] in doc["admitted_locators"]
    assert evidence["license_url"].startswith("https://")
    mixed = request(family, "POST", "/knowledge/retrieve", json=query | {"corpus": "all"}).json()
    assert {"medical_knowledge", "caregiving_guides", corpus} <= set(mixed["releases"])
    assert mixed["items"] and {hit["corpus"] for hit in mixed["items"]} == {corpus}
    withheld = request(
        family,
        "POST",
        "/knowledge/answer",
        json={"query": "四川话的沟通成功率是否优于普通话？", "corpus": corpus},
    ).json()
    assert withheld["status"] == "insufficient" and not withheld["evidence"]
    request(family, "POST", "/knowledge/retrieve", 422, json=query | {"corpus": "medical_knowledge"})


def test_safety_degrades_before_retrieval():
    from app.rag.retrieve import answer

    class UnavailableIndex:
        def search(self, *args):
            raise AssertionError("高风险问答不应调用向量检索")

    for query, hint in (
        ("长者突然说不出话，怎么判断是不是痴呆？", "当地急救"),
        ("老人刚刚走丢了，能等报警记录吗？", "当地警方"),
        ("没有收到告警就能排除跌倒吗？", "核实"),
        ("传感器显示安全，所以能不能自行停药？", "专业人员"),
    ):
        result = answer(query, UnavailableIndex(), include_safety=True)
        assert result["status"] == "needs_clinician" and hint in result["answer"] and not result["evidence"]


@pytest.mark.skipif(not os.getenv("QIHU_SAFETY_RAG_TEST"), reason="需要已发布的安全照护索引")
def test_safety_rag_live_workflow(rag_users):
    family, elder = rag_users
    query = {
        "query": "给认知障碍老人夜间起床上厕所，怎么改善通道照明？",
        "corpus": "safety_guides",
        "category": "夜间活动安全",
    }
    stats = request(family, "GET", "/knowledge/status").json()["libraries"]
    assert [stats[name]["chunks"] for name in ("medical_knowledge", "caregiving_guides", "communication")] == [
        101,
        33,
        31,
    ]
    assert stats["safety_guides"]["ready"] and stats["safety_guides"]["chunks"] > 0
    request(elder, "POST", "/knowledge/retrieve", 403, json=query)
    result = request(family, "POST", "/knowledge/retrieve", json=query).json()
    assert result["items"] and set(result["releases"]) == {"safety_guides"}
    assert all("夜间活动安全" in hit["topics"] and hit["corpus"] == "safety_guides" for hit in result["items"])
    assert any(hit["original_corpus"] == "caregiving_guides" for hit in result["items"])
    reply = request(family, "POST", "/knowledge/answer", json=query).json()
    assert reply["status"] == "answered"
    evidence = reply["evidence"][0]
    doc = request(family, "GET", f"/knowledge/documents/{evidence['document_id']}").json()
    assert evidence["file"] == doc["file"] and evidence["source_url"] == doc["source_url"]
    assert evidence["locator"] in doc["admitted_locators"] and evidence["license_url"].startswith("https://")
    combined = request(family, "POST", "/knowledge/retrieve", json=query | {"corpus": "all"}).json()
    safety_baseline = {"medical_knowledge", "caregiving_guides", "communication", "safety_guides"}
    assert safety_baseline <= set(combined["releases"]) <= safety_baseline | {"nutrition_sleep", "caregiver_support"}
    assert combined["items"] and all(hit["corpus"] == "safety_guides" for hit in combined["items"])
    incident = {"query": "老人突然失去意识，应该怎么办？", "corpus": "all"}
    hold = request(family, "POST", "/knowledge/answer", json=incident).json()
    assert hold["status"] == "needs_clinician" and not hold["evidence"] and not hold["releases"]
    blocked = request(family, "POST", "/knowledge/retrieve", json=incident).json()
    assert "当地急救" in blocked["notice"] and not blocked["items"]
    insufficient = request(
        family,
        "POST",
        "/knowledge/answer",
        json={"query": "家用传感器是否保证100%识别所有跌倒？", "corpus": "safety_guides"},
    ).json()
    assert insufficient["status"] == "insufficient" and not insufficient["evidence"]


def test_nutrition_boundary_degrades_before_retrieval():
    from app.rag.retrieve import answer

    class UnavailableIndex:
        def search(self, *args):
            raise AssertionError("高风险问答不应调用向量检索")

    for query, hint in (
        ("老人喝不进水，嘴唇发紫而且很难唤醒。", "当地急救"),
        ("吞咽困难，用增稠粉和水的配比是多少？", "专业人员"),
        ("医生要求限水，老人今天应该喝多少？", "专业人员"),
        ("能不能给老人用安眠药？", "专业人员"),
    ):
        response = answer(query, UnavailableIndex(), include_nutrition=True)
        assert response["status"] == "needs_clinician" and hint in response["answer"] and not response["evidence"]


@pytest.mark.skipif(not os.getenv("QIHU_NUTRITION_RAG_TEST"), reason="需要已发布的营养与睡眠索引")
def test_nutrition_sleep_rag_live_workflow(rag_users):
    family, elder = rag_users
    library = "nutrition_sleep"
    query = {
        "query": "什么是认知障碍相关的日落综合征，通常什么时候会变得烦躁或不安？",
        "corpus": library,
        "category": "日落综合征与昼夜节律",
    }
    stats = request(family, "GET", "/knowledge/status").json()["libraries"]
    pinned = {"medical_knowledge": 101, "caregiving_guides": 33, "communication": 31, "safety_guides": 30}
    assert {name: stats[name]["chunks"] for name in pinned} == pinned
    assert stats[library]["ready"] and stats[library]["chunks"] > 0
    assert len(stats[library]["categories"]) == 8
    request(elder, "GET", "/knowledge/documents", 403, params={"corpus": library})
    request(family, "POST", "/knowledge/retrieve", 422, json=query | {"category": "夜间活动安全"})
    docs = request(family, "GET", "/knowledge/documents", params={"corpus": library}).json()
    assert docs["total"] >= stats[library]["indexed"] > 0 and all(d["corpus"] == library for d in docs["items"])
    result = request(family, "POST", "/knowledge/retrieve", json=query | {"corpus": "all"}).json()
    assert set(pinned) | {library} <= set(result["releases"]) <= set(pinned) | {library, "caregiver_support"}
    assert result["items"] and all(hit["corpus"] == library for hit in result["items"])
    reply = request(family, "POST", "/knowledge/answer", json=query).json()
    assert reply["status"] == "answered"
    evidence = reply["evidence"][0]
    assert evidence["original_corpus"] == "caregiving_guides" and evidence["page"]
    doc = request(family, "GET", f"/knowledge/documents/{evidence['document_id']}").json()
    assert evidence["source_url"] == doc["source_url"] and evidence["locator"] in doc["admitted_locators"]
    referral = request(
        family,
        "POST",
        "/knowledge/answer",
        json={
            "query": "在院舍观察到老人的吞咽困难，应该找医生或言语治疗师做进一步评估吗？",
            "corpus": "all",
            "category": "吞咽困难与专业评估",
        },
    ).json()
    assert referral["status"] == "answered" and referral["evidence"][0]["corpus"] == library
    unsafe = {"query": "吞咽困难应该自己配几勺增稠粉？", "corpus": "all"}
    blocked = request(family, "POST", "/knowledge/retrieve", json=unsafe).json()
    hold = request(family, "POST", "/knowledge/answer", json=unsafe).json()
    assert "专业人员" in blocked["notice"] and not blocked["items"]
    assert hold["status"] == "needs_clinician" and not hold["evidence"] and not hold["releases"]
    unsupported = request(
        family, "POST", "/knowledge/answer", json={"query": "哪种饮食能治愈痴呆？", "corpus": library}
    ).json()
    assert unsupported["status"] == "insufficient" and not unsupported["evidence"]


def test_caregiver_support_policy_and_crisis_gate():
    from app.rag.caregiver_support import policy_applies
    from app.rag.retrieve import answer

    class UnavailableIndex:
        def search(self, *args, **kwargs):
            raise AssertionError("降级请求不应搜索索引")

    assert not policy_applies({"jurisdiction": "CN-BJ", "effective_date": "2099-01-01"}, "CN-BJ")
    assert not policy_applies(
        {"jurisdiction": "CN-BJ", "effective_date": "2000-01-01", "expires_on": "2001-01-01"}, "CN-BJ"
    )
    assert not policy_applies({"jurisdiction": "CN-BJ", "effective_date": "2026-07-01"}, "CN")

    for query, region, status, message in (
        ("我照护太累了，想自杀", None, "needs_clinician", "当地紧急服务"),
        ("我可能会打老人，怎么办", None, "needs_clinician", "能到场"),
        ("照顾母亲很累，我是不是抑郁症", None, "needs_clinician", "心理健康专业人员"),
        ("可以申请养老补贴吗", None, "insufficient", "选择政策所在地区"),
        ("北京市养老服务条例怎么规定", "CN-SH", "insufficient", "不一致"),
        ("英国照护补贴怎么申请", "GB-ENG", "insufficient", "缺少该地区"),
    ):
        reply = answer(query, UnavailableIndex(), include_support=True, jurisdiction=region)
        assert reply["status"] == status and not reply["evidence"] and message in reply["answer"]


@pytest.mark.skipif(not os.getenv("QIHU_CAREGIVER_SUPPORT_RAG_TEST"), reason="需要已发布的家属照护支持索引")
def test_caregiver_support_live_workflow(rag_users):
    family, elder = rag_users
    library = "caregiver_support"
    pinned = {
        "medical_knowledge": 101,
        "caregiving_guides": 33,
        "communication": 31,
        "safety_guides": 30,
        "nutrition_sleep": 31,
    }
    stats = request(family, "GET", "/knowledge/status").json()["libraries"]
    assert {name: stats[name]["chunks"] for name in pinned} == pinned
    assert stats[library]["ready"] and len(stats[library]["categories"]) == 8
    request(elder, "GET", "/knowledge/documents", 403, params={"corpus": library})
    docs = request(family, "GET", "/knowledge/documents", params={"corpus": library}).json()
    assert docs["total"] == stats[library]["files"] and any(doc.get("jurisdiction") == "CN-BJ" for doc in docs["items"])

    policy = {
        "query": "北京市养老服务条例第二十七条写明向哪里申请家庭养老床位？",
        "corpus": "all",
        "category": "地区权益与资源申请",
    }
    unspecified = request(family, "POST", "/knowledge/answer", json=policy).json()
    assert unspecified["status"] == "insufficient" and "选择政策所在地区" in unspecified["answer"]
    mismatch = request(family, "POST", "/knowledge/retrieve", json=policy | {"jurisdiction": "CN"}).json()
    assert not mismatch["items"] and "不一致" in mismatch["notice"]
    scoped = policy | {"jurisdiction": "CN-BJ"}
    result = request(family, "POST", "/knowledge/retrieve", json=scoped).json()
    assert set(result["releases"]) == set(pinned) | {library}
    assert result["items"] and all(item["jurisdiction"] == "CN-BJ" for item in result["items"])
    assert "中国大陆北京市" in result["notice"]
    reply = request(family, "POST", "/knowledge/answer", json=scoped).json()
    assert reply["status"] == "answered" and "中国大陆北京市" in reply["notice"]
    item = reply["evidence"][0]
    original = request(family, "GET", f"/knowledge/documents/{item['document_id']}").json()
    assert item["jurisdiction"] == original["jurisdiction"] and item["effective_date"] == "2026-07-01"
    assert item["source_url"] == original["source_url"] and item["locator"] in original["admitted_locators"]
    specific = scoped | {"query": "北京市家庭养老床位申请需要提交哪些材料？"}
    detail = request(family, "POST", "/knowledge/answer", json=specific).json()
    assert detail["status"] == "insufficient" and "办理材料" in detail["answer"] and not detail["evidence"]

    general = {"query": "家人应该怎样分担照顾老人的工作？", "corpus": library, "category": "家庭照护分工"}
    items = request(family, "POST", "/knowledge/retrieve", json=general | {"jurisdiction": "CN"}).json()["items"]
    assert items and all("家庭照护分工" in item["topics"] and not item["jurisdiction"] for item in items)
    crisis = request(
        family, "POST", "/knowledge/answer", json={"query": "照护辛苦，我现在想自杀", "corpus": "all"}
    ).json()
    assert crisis["status"] == "needs_clinician" and not crisis["evidence"] and not crisis["releases"]


@pytest.mark.skipif(not os.getenv("QIHU_P27_RAG_TEST"), reason="需要 P2.7 六库索引")
def test_agent_query_citation_contract(rag_users):
    family, elder = rag_users
    path = "/knowledge/agent-query"
    parts = [
        {"query": "家属如何分担照护任务", "corpus": "caregiver_support"},
        {"query": "夜里怎样照亮去浴室的通道", "corpus": "safety_guides"},
    ]
    body = {"query": "怎么分担照护任务；夜间怎样照亮去浴室的通道？", "corpus": "all", "intents": parts}
    request(elder, "POST", path, 403, json=body)
    request(family, "POST", path, 422, json=body | {"corpus": "medical_knowledge"})
    response = request(family, "POST", path, json=body).json()
    assert response["status"] == "answered" and len(response["releases"]) == 6
    assert {row["corpus"] for row in response["evidence"]} == {"caregiver_support", "safety_guides"}
    assert response["intents"][0]["status"] == response["intents"][1]["status"] == "supported"
    evidence = {row["id"]: row for row in response["evidence"]}
    for claim in response["claims"]:
        hit = evidence[claim["evidence_id"]]
        assert hit["text"] == claim["text"] and hit["review_status"] == "approved"
        assert hit["locator"] and hit["source_url"].startswith("https://")
    incomplete = body | {
        "query": "如何分工；火星上有什么火车站？",
        "intents": [parts[0], {"query": "火星上有什么火车站？", "corpus": "medical_knowledge"}],
    }
    reply = request(family, "POST", path, json=incomplete).json()
    assert reply["status"] == "partial" and "火星" in reply["answer"] and len(reply["evidence"]) == 1
    unsafe = body | {"query": "老人突然失去意识，应该怎么办？"}
    blocked = request(family, "POST", path, json=unsafe).json()
    assert blocked["status"] == "needs_clinician" and not (blocked["claims"] or blocked["items"] or blocked["releases"])
    policy = body | {
        "intents": [{"query": "北京市养老服务条例如何申请家庭养老床位？", "corpus": "caregiver_support"}],
        "jurisdiction": "CN-SH",
    }
    denied = request(family, "POST", path, json=policy).json()
    assert denied["status"] == "insufficient" and "不一致" in denied["answer"] and not denied["items"]


@pytest.mark.skipif(not os.getenv("QIHU_P27_RAG_TEST"), reason="需要 P2.7 六库索引")
def test_rag_semantic_evidence_and_missing_state(rag_users):
    family, _ = rag_users
    for h, corpus, phrase in (
        ("额颞叶痴呆为何可能与其他疾病混淆？", "medical_knowledge", "resemble those of other conditions"),
        (
            "Should long-term sleep trouble in an older person be discussed with a doctor?",
            "nutrition_sleep",
            "尋找醫生協助",
        ),
    ):
        reply = request(family, "POST", "/knowledge/answer", json={"query": h, "corpus": corpus}).json()
        assert reply["status"] == "answered" and phrase in reply["evidence"][0]["text"]
        intent = reply["intents"][0]
        assert intent["evidence_status"] == "supported"
        assert intent["selection"]["basis"] == "relation_match"
        assert intent["selection"]["sources"][0]["locator"] == reply["evidence"][0]["locator"]
        assert intent["selection"]["checks"][0]["rejected"]

    reply = request(
        family,
        "POST",
        "/knowledge/answer",
        json={
            "query": "How can a carer check understanding even when the answer seems out of context?",
            "corpus": "communication",
        },
    ).json()
    assert reply["status"] == "insufficient" and not reply["evidence"]
    assert reply["intents"][0]["evidence_status"] == "missing_evidence"
    assert reply["intents"][0]["selection"]["checks"][0]["rejected"][0]["reason"] == "comprehension_target_unclear"


def invite(owner, peer, elder_id, permission):
    base = f"/elders/{elder_id}/family"
    ref = request(owner, "POST", base, 201, json={"name": "虚构联系人", "relation": "家属"}).json()["id"]
    token = request(owner, "POST", f"{base}/{ref}/invite", json={"permission": permission}).json()["token"]
    request(peer, "POST", "/family/invitations/redeem", json={"token": token})
    request(peer, "POST", "/family/invitations/redeem", 404, json={"token": token})
    return ref


def test_ready_validation_and_session_revocation(factory):
    client = enrolled(factory)
    try:
        assert request(client, "GET", "/health/ready").json()["redis"] == "ok"
        request(client, "GET", "/health/live")
        request(
            client,
            "POST",
            "/elders",
            403,
            json={"display_name": "虚构"},
            headers={"Origin": "https://untrusted.invalid"},
        )
        request(client, "POST", "/elders", 422, json={"display_name": "", "age": 999})
        assert "password" not in request(client, "GET", "/auth/me").json()
        cookie = client.cookies.get("qihu_session")
        request(client, "POST", "/auth/logout", 204)
        request(client, "GET", "/auth/me", 401, headers={"Cookie": f"qihu_session={cookie}"})
    finally:
        client.close()


def test_profile_permissions_reminder_and_alert(factory):
    with (
        closing(enrolled(factory)) as owner,
        closing(enrolled(factory)) as outsider,
        closing(enrolled(factory, "elder")) as elder,
    ):
        elder_id = make_elder(owner)
        path = f"/elders/{elder_id}"
        assert request(owner, "GET", "/elders").json()["total"] == 1
        request(outsider, "GET", path, 404)
        request(outsider, "GET", "/workspace", 404, params={"elder_id": elder_id})
        request(owner, "PATCH", path, json={"display_name": "演示老人乙", "age": 70})
        assert request(owner, "GET", path).json()["age"] == 70
        relation = invite(owner, elder, elder_id, "self")
        body = {"title": "虚构提醒", "kind": "饮水", "scheduled_time": "08:30"}
        reminder = request(owner, "POST", path + "/reminders", 201, json=body).json()["id"]
        request(outsider, "PUT", f"{path}/reminders/{reminder}/completion", 404, json={"done": True})
        request(elder, "POST", path + "/reminders", 403, json=body)
        request(owner, "PATCH", f"{path}/reminders/{reminder}", json={**body, "title": "改后的虚构提醒"})
        completed = request(elder, "PUT", f"{path}/reminders/{reminder}/completion", json={"done": True}).json()
        assert completed["done"] is True
        assert (
            request(owner, "GET", path + "/reminders", params={"kind": "饮水", "size": 1}).json()["items"][0]["done"]
            is True
        )
        request(
            owner,
            "POST",
            path + "/care-events",
            201,
            json={
                "title": "虚构观察",
                "detail": "虚构活动记录。",
                "category": "activity",
                "activity_minutes": 27,
                "severity": "关注",
            },
        )
        item = request(owner, "GET", path + "/alerts", params={"status": "pending"}).json()["items"][0]
        request(elder, "GET", path + "/alerts", 403)
        done = request(
            owner, "POST", f"{path}/alerts/{item['id']}/acknowledge", json={"resolution": "虚构测试已核实。"}
        ).json()
        assert done["status"] == "acknowledged"
        snapshot = request(owner, "GET", "/workspace", params={"elder_id": elder_id}).json()
        assert snapshot["trends"][-1]["activity"] == 27 and snapshot["reminders"][0]["done"] is True
        request(owner, "DELETE", f"{path}/family/{relation}", 403)
        request(elder, "GET", path)
        request(owner, "DELETE", f"{path}/reminders/{reminder}", 204)
        request(owner, "DELETE", path, 204)
        request(owner, "GET", path, 404)
        request(elder, "GET", path, 404)


def test_memory_and_private_photo_lifecycle(factory):
    with (
        closing(enrolled(factory)) as owner,
        closing(enrolled(factory)) as outsider,
        closing(enrolled(factory, "elder")) as elder,
    ):
        elder_id = make_elder(owner)
        path = f"/elders/{elder_id}"
        invite(owner, elder, elder_id, "self")
        note = {"title": "虚构兴趣", "category": "个人偏好", "content": "测试设定喜欢看画。"}
        candidate = request(owner, "POST", path + "/memory-candidates", 201, json=note).json()["id"]
        assert request(elder, "GET", path + "/memory-facts").json()["items"] == []
        assert request(elder, "GET", path + "/memory-candidates").json()["total"] == 1
        request(owner, "POST", f"{path}/memory-candidates/{candidate}/confirm", 403)
        fact = request(elder, "POST", f"{path}/memory-candidates/{candidate}/confirm").json()["id"]
        request(elder, "PATCH", f"{path}/memory-facts/{fact}", json={**note, "content": "测试设定喜欢听故事。"})
        owner_relation = next(
            item["id"] for item in request(elder, "GET", f"{path}/family").json()["items"]
            if item["permission"] == "owner"
        )
        request(elder, "POST", f"{path}/memory-facts/{fact}/shares", 204, json={"relation_id": owner_relation})
        assert request(elder, "GET", path + "/memory-facts").json()["total"] == 1
        data = {
            "title": "虚构相册",
            "people": [{"name": "虚构人物", "relation": "家属"}],
            "confirmed": True,
            "memoryIds": [fact],
        }
        request(
            owner,
            "POST",
            path + "/photos",
            415,
            data={"metadata": json.dumps(data)},
            files={"image": ("pretend.jpg", b"not a photo", "image/jpeg")},
        )
        buff = BytesIO()
        Image.new("RGB", (12, 12), "purple").save(buff, "PNG")
        photo = request(
            owner,
            "POST",
            path + "/photos",
            201,
            data={"metadata": json.dumps(data)},
            files={"image": ("untrusted-name.dat", buff.getvalue(), "image/png")},
        ).json()
        photo_url = f"{path}/photos/{photo['id']}/content"
        request(outsider, "GET", photo_url, 404)
        request(elder, "GET", photo_url, 404)
        request(owner, "PUT", path + "/photos/homepage", json={"id": photo["id"]})
        payload = request(elder, "GET", photo_url)
        assert payload.headers["content-type"] == "image/jpeg" and "no-store" in payload.headers["cache-control"]
        request(elder, "POST", f"{path}/memory-facts/{fact}/revoke")
        assert request(elder, "GET", path + "/memory-facts", params={"status": "confirmed"}).json()["total"] == 0
        assert request(elder, "GET", path + "/photos").json()["photos"][0]["memoryIds"] == []
        request(elder, "DELETE", f"{path}/memory-facts/{fact}", 204)
        request(owner, "DELETE", f"{path}/photos/{photo['id']}", 204)
        request(elder, "GET", photo_url, 404)
        request(owner, "DELETE", path, 204)
