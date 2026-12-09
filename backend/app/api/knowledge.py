import logging
from threading import Event
from time import monotonic, perf_counter
from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field, field_validator

from app.core.errors import Problem, forbidden, missing
from app.dependencies.security import Actor
from app.rag.build import CATEGORIES
from app.rag.caregiver_support import Jurisdiction
from app.rag.corpora import (
    DOCUMENT_PREFIXES,
    LIBRARIES,
    MEDICAL,
    TAGGED_TOPICS,
    Corpus,
    supports_topic,
)
from app.rag.query_work import QueryWork, TurnCancelled, active_work, check_work
from app.rag.retrieve import CombinedRetrieval, engine, read_manifest
from app.rag.settings import root
from app.rag.unified import MAX_INTENTS, preflight, query_care

router = APIRouter(prefix="/knowledge", tags=["专业医学知识库"])
log = logging.getLogger("uvicorn.error")


class IntentBody(BaseModel):
    query: str = Field(min_length=2, max_length=360)
    category: str | None = None
    corpus: Corpus = MEDICAL

    @field_validator("query")
    @classmethod
    def trim(cls, value):
        if len(value.strip()) < 2:
            raise ValueError("请输入检索内容")
        return value.strip()

    @field_validator("category")
    @classmethod
    def known(cls, value):
        if (
            value is not None
            and value not in CATEGORIES
            and not any(value in topics for topics in TAGGED_TOPICS.values())
        ):
            raise ValueError("不支持的分类")
        return value


class QueryBody(IntentBody):
    top_k: int = Field(default=5, ge=1, le=20)
    jurisdiction: Jurisdiction | None = None


class AgentQueryBody(QueryBody):
    intents: list[IntentBody] = Field(default_factory=list, max_length=MAX_INTENTS)


class Evidence(BaseModel):
    id: str
    document_id: str
    title: str
    text: str
    page: int | None
    locator: str
    file: str
    corpus: Corpus
    original_corpus: Corpus | None = None
    attribution: str = ""
    license_url: str = ""
    topics: list[str] = Field(default_factory=list)
    order: int
    source_url: str
    publisher: str
    date: str
    date_kind: str = ""
    document_version: str = ""
    jurisdiction: str = ""
    effective_date: str = ""
    expires_on: str = ""
    reference_url: str = ""
    language: str
    category: str
    score: float
    review_status: Literal["approved"] = "approved"


class IntentResult(BaseModel):
    id: str
    query: str
    corpus: Corpus
    category: str | None
    status: Literal["supported", "insufficient"]
    evidence_ids: list[str]
    evidence_status: Literal["supported", "missing_evidence"]
    selection: dict


class Claim(BaseModel):
    intent_id: str
    evidence_id: str
    text: str


class ReviewSource(BaseModel):
    id: str
    document_id: str
    source_url: str
    locator: str
    published_or_updated: str
    date_kind: str
    document_version: str
    jurisdiction: str
    effective_date: str
    expires_on: str
    topics: list[str]


class SourceReview(BaseModel):
    intent_id: str
    status: Literal["needs_human_review"]
    reason: Literal["opposed_wording"]
    sources: list[ReviewSource]


QueryStatus = Literal["answered", "partial", "insufficient", "needs_clinician"]


class RetrievalResponse(BaseModel):
    release: str | None
    releases: dict[str, str]
    latency_ms: float
    items: list[Evidence]
    notice: str = ""
    status: QueryStatus
    version: str


class AnswerResponse(BaseModel):
    release: str | None
    releases: dict[str, str]
    latency_ms: float
    status: QueryStatus
    answer: str
    evidence: list[Evidence]
    mode: Literal["extractive"]
    notice: str = ""
    intents: list[IntentResult]
    claims: list[Claim]
    source_reviews: list[SourceReview] = Field(default_factory=list)
    version: str


class AgentResponse(AnswerResponse):
    items: list[Evidence]


def allow(user: Actor):
    if user.role not in {"family", "admin"}:
        raise forbidden("请通过家属或管理工作台访问专业知识库。")


def snapshot(request: Request, corpus: str = MEDICAL):
    base = getattr(request.app.state, "rag_root", None) or root()
    try:
        return base, read_manifest(base, corpus)
    except (OSError, ValueError) as error:
        log.warning("rag manifest unavailable type=%s", type(error).__name__)
        raise Problem(503, "rag_unavailable", "知识索引清单不可用。") from error


def selected(corpus: Corpus):
    return LIBRARIES if corpus == "all" else (corpus,)


def search_engine(request: Request, corpus: Corpus, category: str | None):
    if category and corpus != "all" and not supports_topic(corpus, category):
        raise Problem(422, "rag_category_mismatch", "当前知识库不包含所选主题。")
    releases, engines = {}, {}
    try:
        for name in selected(corpus):
            check_work()
            base, manifest = snapshot(request, name)
            if manifest.get("release"):
                engines[name] = engine(base, manifest)
                releases[name] = manifest["release"]
        if not releases:
            raise Problem(503, "rag_not_built", "所选知识索引尚未建立。")
        combined = CombinedRetrieval(engines)

        def resolve(scope):
            if scope != "all" and scope not in engines:
                raise Problem(503, "rag_not_built", "所选知识索引尚未建立。")
            return combined if scope == "all" else engines[scope]

        return {"release": next(iter(releases.values())), "releases": releases}, resolve
    except (Problem, TurnCancelled, TimeoutError):
        raise
    except Exception as error:
        log.warning("rag index unavailable type=%s", type(error).__name__)
        raise Problem(503, "rag_unavailable", "索引或本地向量模型暂不可用。") from error


@router.get("/status")
def status(request: Request, user: Actor):
    allow(user)
    base, manifest = snapshot(request)
    version = manifest.get("release")
    libraries = {MEDICAL: library_stats(base, manifest, CATEGORIES)}
    for name, topics in TAGGED_TOPICS.items():
        _, extra = snapshot(request, name)
        libraries[name] = library_stats(base, extra, topics)
    return {k: v for k, v in manifest.items() if k != "documents"} | {
        "status": "ready" if libraries[MEDICAL]["ready"] else "unavailable" if version else "not_built",
        "documents": len(manifest["documents"]),
        "approved": sum(item["review"] == "approved" and item["chunks"] > 0 for item in manifest["documents"]),
        "categories": CATEGORIES,
        "libraries": libraries,
    }


def library_stats(base, manifest, topics):
    rows = manifest["documents"]
    release = manifest.get("release")
    return {
        "files": len(rows),
        "reviewed": sum(bool(row.get("reviewed_on")) for row in rows),
        "approved": sum(row["review"] == "approved" for row in rows),
        "indexed": sum(bool(release and row["review"] == "approved" and row["chunks"]) for row in rows),
        "chunks": manifest["chunks"],
        "release": release,
        "ready": bool(
            release
            and (base / "indexes" / "snapshots" / release / "chroma.sqlite3").is_file()
            and (base / "indexes" / "models" / "onnx" / "model_quantized.onnx").is_file()
            and (base / "indexes" / "models" / "tokenizer.json").is_file()
        ),
        "categories": topics,
    }


def present(row, release):
    indexed = bool(release.get("release") and row["review"] == "approved" and row["chunks"])
    return {k: v for k, v in row.items() if k not in {"sha256", "parse_error"}} | {
        "indexed": indexed,
        "corpus": row.get("corpus", MEDICAL),
        "index_state": "indexed" if indexed else "eligible" if row["review"] == "approved" else "held",
    }


@router.get("/documents")
def documents(
    request: Request,
    user: Actor,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
    category: str | None = None,
    review: str | None = None,
    corpus: Corpus = MEDICAL,
):
    allow(user)
    rows = []
    for name in selected(corpus):
        _, release = snapshot(request, name)
        rows.extend(
            present(d, release)
            for d in release["documents"]
            if (not category or category in d.get("topics", [d["category"]])) and (not review or d["review"] == review)
        )
    return {"items": rows[(page - 1) * size : page * size], "total": len(rows), "page": page, "size": size}


@router.get("/documents/{document_id}")
def detail(document_id: str, request: Request, user: Actor):
    allow(user)
    corpus = DOCUMENT_PREFIXES.get(document_id.partition("-")[0], MEDICAL)
    _, release = snapshot(request, corpus)
    row = next((item for item in release["documents"] if item["id"] == document_id), None)
    if row is None:
        raise missing("找不到知识来源。")
    return present(row, release)


@router.post("/retrieve", response_model=RetrievalResponse)
def retrieve(body: QueryBody, request: Request, user: Actor):
    allow(user)
    return execute(body, request)


@router.post("/answer", response_model=AnswerResponse)
def ask(body: QueryBody, request: Request, user: Actor):
    allow(user)
    return execute(body, request)


@router.post("/agent-query", response_model=AgentResponse)
def agent_query(body: AgentQueryBody, request: Request, user: Actor):
    allow(user)
    if any(
        (body.corpus != "all" and item.corpus != body.corpus)
        or (body.category and item.category != body.category)
        or (item.category and item.corpus != "all" and not supports_topic(item.corpus, item.category))
        for item in body.intents
    ):
        raise Problem(422, "rag_intent_scope_mismatch", "子问题分类超出请求的知识范围。")
    return execute(body, request, [item.model_dump() for item in body.intents])


def preload_public_indexes(app):
    from types import SimpleNamespace

    work = QueryWork(Event(), monotonic() + 30)
    token = active_work.set(work)
    try:
        _, resolve = search_engine(SimpleNamespace(app=app), "all", None)
        resolve("all").warm()
        return dict(work.timings)
    finally:
        active_work.reset(token)


def execute(body, request, explicit=()):
    work = active_work.get() or QueryWork(Event(), monotonic() + 30)
    token = active_work.set(work)
    try:
        return execute_query(body, request, explicit)
    finally:
        request.state.rag_timing = dict(work.timings)
        active_work.reset(token)


def execute_query(body, request, explicit):
    started = perf_counter()
    scope = body.corpus, body.category, body.jurisdiction
    if preflight(body.query, *scope, explicit):
        releases, resolve = {"release": None, "releases": {}}, None
    else:
        releases, resolve = search_engine(request, body.corpus, body.category)
    result = query_care(body.query, *scope, resolve, limit=body.top_k, explicit=explicit)
    return releases | result | {"latency_ms": round((perf_counter() - started) * 1000, 2)}
