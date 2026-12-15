from asyncio import sleep
from typing import Annotated, Literal
from unicodedata import normalize

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.core.errors import Problem, forbidden, missing
from app.dependencies.security import COOKIE, DB, Actor, principal
from app.models.entities import (
    Conversation,
    ConversationMessage,
    FamilyRelation,
    MemoryCandidate,
    MemoryFact,
    MemoryShare,
    User,
    now,
)
from app.repositories.ownership import PageNo, PageSize, audit, elder_access, page_of, scoped
from app.schemas.contracts import (
    CandidateWrite,
    Category,
    ConversationRead,
    MemoryRead,
    MemorySearch,
    MemoryShareWrite,
    MemoryWrite,
    MessageRead,
    Note,
    Page,
)
from app.services import session_trace
from app.services.memory_revision import REVISION, invalidate_memory_view
from app.services.personal_memory import SENSITIVE, candidate_scope, dirty, fact_scope, lookup, public_memory, sync

router = APIRouter(prefix="/elders/{elder_id}", tags=["个人记忆与对话记录"])


@router.get("/memory-events")
def memory_events(elder_id: str, request: Request, db: DB, user: Actor):
    elder_access(db, user, elder_id)
    db.rollback()
    token = request.cookies.get(COOKIE)

    def revision():
        with request.app.state.sessions() as session:
            current = principal(request, session, token)
            return elder_access(session, current, elder_id).settings.get(REVISION, "initial")

    async def stream():
        previous = None
        for tick in range(1200):
            try:
                value = await run_in_threadpool(revision)
            except (Problem, SQLAlchemyError):
                yield "event: invalidate\ndata: unavailable\n\n"
                return
            if value != previous:
                yield f"event: invalidate\ndata: {value}\n\n"
                previous = value
            if tick % 4 == 0:
                yield "event: pulse\ndata: ok\n\n"
            await sleep(.5)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={
        "Cache-Control": "no-store", "X-Accel-Buffering": "no",
    })


@router.get("/conversations", response_model=Page[ConversationRead])
def list_conversations(elder_id: str, db: DB, user: Actor, page: PageNo = 1, size: PageSize = 20):
    elder_access(db, user, elder_id, serialize=True)
    query = (
        select(Conversation)
        .where(Conversation.elder_id == elder_id, Conversation.started_by == user.id)
        .order_by(Conversation.created_at.desc(), Conversation.id)
    )
    return page_of(db, query, page, size, ConversationRead.model_validate)


@router.post("/conversations", status_code=201, response_model=ConversationRead)
def open_conversation(elder_id: str, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, self_write=True)
    conversation = Conversation(elder_id=elder_id, started_by=user.id)
    db.add(conversation)
    db.flush()
    audit(db, user, elder_id, "conversation.create", conversation.id)
    db.commit()
    return conversation


def conversation_access(db: DB, user: Actor, elder_id: str, conversation_id: str):
    conversation = scoped(db, Conversation, elder_id, conversation_id)
    if conversation.started_by != user.id:
        raise missing()
    return conversation


@router.get("/conversations/{conversation_id}/traces")
def conversation_traces(
    elder_id: str, conversation_id: str, request: Request, db: DB, user: Actor,
    cursor: Annotated[str | None, Query(pattern=session_trace.CURSOR_PATTERN)] = None,
    size: Annotated[int, Query(ge=1, le=30)] = 10,
):
    elder_access(db, user, elder_id)
    conversation_access(db, user, elder_id, conversation_id)
    traces, next_cursor = session_trace.read(
        request.app.state.cache, user.id, elder_id, conversation_id, cursor, size,
    )
    # Re-authorize the Redis snapshot under the same elder lock used by memory changes.
    db.rollback()
    actor = principal(request, db, request.cookies.get(COOKIE))
    elder = elder_access(db, actor, elder_id, serialize=True)
    conversation_access(db, actor, elder_id, conversation_id)
    return {"items": session_trace.recheck(db, actor, elder, traces), "next_cursor": next_cursor}


@router.get("/conversations/{conversation_id}/messages", response_model=Page[MessageRead])
def get_messages(elder_id: str, conversation_id: str, db: DB, user: Actor, page: PageNo = 1, size: PageSize = 20):
    elder_access(db, user, elder_id)
    conversation_access(db, user, elder_id, conversation_id)
    return page_of(
        db,
        select(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation_id)
        .order_by(ConversationMessage.created_at, ConversationMessage.id),
        page,
        size,
        MessageRead.model_validate,
    )


@router.post("/conversations/{conversation_id}/messages", status_code=201, response_model=MessageRead)
def add_message(elder_id: str, conversation_id: str, body: Note, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, self_write=True)
    conversation_access(db, user, elder_id, conversation_id)
    if SENSITIVE.search(body.text):
        raise Problem(422, "conversation_sensitive", "请勿在陪伴会话中保存敏感资料。")
    message = ConversationMessage(conversation_id=conversation_id, role=user.role, content=body.text)
    db.add(message)
    db.flush()
    audit(db, user, elder_id, "conversation.message", message.id)
    db.commit()
    return message


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(elder_id: str, conversation_id: str, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, self_write=True)
    db.delete(conversation_access(db, user, elder_id, conversation_id))
    audit(db, user, elder_id, "conversation.delete", conversation_id)
    db.commit()


@router.get("/memory-candidates", response_model=Page[MemoryRead])
def candidates(
    elder_id: str,
    db: DB,
    user: Actor,
    page: PageNo = 1,
    size: PageSize = 20,
    status: Literal["pending", "confirmed"] = "pending",
):
    elder_access(db, user, elder_id)
    query = select(MemoryCandidate).where(
        MemoryCandidate.elder_id == elder_id, MemoryCandidate.status == status, candidate_scope(user)
    )
    return page_of(
        db, query.order_by(MemoryCandidate.created_at.desc(), MemoryCandidate.id), page, size,
        lambda item: public_memory(db, user, item),
    )


@router.post("/memory-candidates", status_code=201, response_model=MemoryRead)
def candidate_add(elder_id: str, body: CandidateWrite, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, self_write=True)
    memory_content(body)
    source = db.scalar(
        select(ConversationMessage)
        .join(Conversation)
        .where(
            ConversationMessage.id == body.source_message_id,
            Conversation.elder_id == elder_id,
            Conversation.started_by == user.id,
            ConversationMessage.source_type == "human",
        )
    ) if body.source_message_id else None
    if body.source_message_id and not source:
        raise missing("没有找到可关联的对话消息。")
    item = MemoryCandidate(
        elder_id=elder_id, author_id=user.id, **body.model_dump(),
        source_at=source.created_at if source else None,
    )
    db.add(item)
    db.flush()
    audit(db, user, elder_id, "memory.candidate.create", item.id)
    db.commit()
    return public_memory(db, user, item)


def accessible_candidate(db: DB, user: Actor, elder_id: str, candidate_id: str):
    item = scoped(db, MemoryCandidate, elder_id, candidate_id)
    if user.role != "elder" and item.author_id != user.id:
        raise missing()
    return item


def self_access(db: DB, user: Actor, elder_id: str):
    elder_access(db, user, elder_id, write=True, self_write=True)
    if user.role != "elder":
        raise forbidden("只有老人本人可以确认或管理已核实的记忆。")


def memory_content(body: MemoryWrite):
    if SENSITIVE.search(body.title + body.content):
        raise Problem(422, "memory_sensitive", "该信息涉及隐私，请勿保存在陪伴记忆中。")


def delete_proposal(db: DB, item: MemoryCandidate):
    source_id = item.source_message_id
    is_proposal = item.source_kind in {"self_statement", "family_statement"}
    db.delete(item)
    if source_id and is_proposal:
        message = db.get(ConversationMessage, source_id)
        if message:
            db.delete(message)


@router.patch("/memory-candidates/{candidate_id}", response_model=MemoryRead)
def candidate_edit(elder_id: str, candidate_id: str, body: MemoryWrite, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, self_write=True)
    item = accessible_candidate(db, user, elder_id, candidate_id)
    if item.status != "pending":
        raise Problem(409, "candidate_finalized", "请通过已核实记忆修改该条目。")
    memory_content(body)
    for key, value in body.model_dump().items():
        setattr(item, key, value)
    audit(db, user, elder_id, "memory.candidate.edit", item.id)
    db.commit()
    return public_memory(db, user, item)


def memory_key(value: str):
    return "".join(normalize("NFKC", value).casefold().split()).rstrip("。.!！")


def guard_conflict(elder_id: str, db: DB, title: str, content: str, category: str, fact_id: str | None = None):
    rows = db.scalars(
        select(MemoryFact).where(
            MemoryFact.elder_id == elder_id, MemoryFact.status == "confirmed"
        )
    )
    normalized = memory_key(title)
    generic = category in {"家庭故事", "生活习惯"} and normalized in {"过去的经历", "日常习惯", "生活中的一件事"}
    for item in rows:
        if item.id == fact_id:
            continue
        if memory_key(item.content) == memory_key(content):
            raise Problem(409, "memory_duplicate", "这件事已经确认过，可以在已确认记忆中查看。")
        if item.category == category and not generic and memory_key(item.title) == normalized:
            raise Problem(409, "memory_conflict", "与已有同名记忆冲突，请先更正或撤回原记录。")


@router.post("/memory-candidates/{candidate_id}/confirm", response_model=MemoryRead)
def confirm(elder_id: str, candidate_id: str, request: Request, db: DB, user: Actor):
    self_access(db, user, elder_id)
    item = scoped(db, MemoryCandidate, elder_id, candidate_id)
    existing = db.scalar(select(MemoryFact).where(MemoryFact.candidate_id == candidate_id))
    if existing:
        return public_memory(db, user, existing)
    if item.status != "pending":
        raise Problem(409, "candidate_finalized", "该条记忆已处理。")
    memory_content(MemoryWrite.model_validate(item, from_attributes=True))
    guard_conflict(elder_id, db, item.title, item.content, item.category)
    fact = MemoryFact(
        elder_id=elder_id,
        candidate_id=item.id,
        confirmed_by=user.id,
        title=item.title,
        content=item.content,
        category=item.category,
    )
    item.status = "confirmed"
    db.add(fact)
    dirty(db, elder_id)
    db.flush()
    audit(db, user, elder_id, "memory.confirm", fact.id)
    invalidate_memory_view(db, elder_id)
    db.commit()
    sync(db, request.app.state.anima_index, elder_id)
    return public_memory(db, user, fact)


@router.delete("/memory-candidates/{candidate_id}", status_code=204)
def candidate_delete(elder_id: str, candidate_id: str, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, self_write=True)
    item = accessible_candidate(db, user, elder_id, candidate_id)
    if item.status != "pending":
        raise Problem(409, "candidate_finalized", "请通过已核实记忆管理该条目。")
    delete_proposal(db, item)
    audit(db, user, elder_id, "memory.candidate.delete", candidate_id)
    db.commit()


@router.get("/memory-facts", response_model=Page[MemoryRead])
def facts(
    elder_id: str,
    db: DB,
    user: Actor,
    page: PageNo = 1,
    size: PageSize = 20,
    category: Category | None = None,
    status: Literal["confirmed", "revoked"] | None = None,
):
    elder_access(db, user, elder_id)
    query = select(MemoryFact).where(MemoryFact.elder_id == elder_id, fact_scope(user))
    if status:
        query = query.where(MemoryFact.status == status)
    if category:
        query = query.where(MemoryFact.category == category)
    return page_of(
        db, query.order_by(MemoryFact.created_at.desc(), MemoryFact.id), page, size,
        lambda item: public_memory(db, user, item),
    )


@router.patch("/memory-facts/{fact_id}", response_model=MemoryRead)
def fact_edit(elder_id: str, fact_id: str, body: MemoryWrite, request: Request, db: DB, user: Actor):
    self_access(db, user, elder_id)
    fact = scoped(db, MemoryFact, elder_id, fact_id)
    if fact.status != "confirmed":
        raise Problem(409, "memory_revoked", "已撤回的记忆不能修改。")
    memory_content(body)
    guard_conflict(elder_id, db, body.title, body.content, body.category, fact_id)
    for key, value in body.model_dump().items():
        setattr(fact, key, value)
    fact.confirmed_by = user.id
    fact.confirmed_at = now()
    fact.revision += 1
    db.execute(delete(MemoryShare).where(MemoryShare.fact_id == fact.id))
    dirty(db, elder_id)
    audit(db, user, elder_id, "memory.fact.edit", fact_id)
    invalidate_memory_view(db, elder_id)
    db.commit()
    sync(db, request.app.state.anima_index, elder_id)
    return public_memory(db, user, fact)


@router.post("/memory-facts/{fact_id}/revoke", response_model=MemoryRead)
def fact_revoke(elder_id: str, fact_id: str, request: Request, db: DB, user: Actor):
    self_access(db, user, elder_id)
    fact = scoped(db, MemoryFact, elder_id, fact_id)
    if fact.status != "revoked":
        fact.status = "revoked"
        fact.revoked_at = now()
        fact.revision += 1
        db.execute(delete(MemoryShare).where(MemoryShare.fact_id == fact.id))
        dirty(db, elder_id)
        audit(db, user, elder_id, "memory.fact.revoke", fact_id)
        invalidate_memory_view(db, elder_id)
        db.commit()
    sync(db, request.app.state.anima_index, elder_id)
    return public_memory(db, user, fact)


@router.delete("/memory-facts/{fact_id}", status_code=204)
def fact_delete(elder_id: str, fact_id: str, request: Request, db: DB, user: Actor):
    self_access(db, user, elder_id)
    fact = scoped(db, MemoryFact, elder_id, fact_id)
    source = db.get(MemoryCandidate, fact.candidate_id) if fact.candidate_id else None
    db.delete(fact)
    if source:
        delete_proposal(db, source)
    audit(db, user, elder_id, "memory.fact.delete", fact_id)
    invalidate_memory_view(db, elder_id)
    dirty(db, elder_id)
    db.commit()
    sync(db, request.app.state.anima_index, elder_id)


@router.post("/memory-search", response_model=list[MemoryRead])
def search(elder_id: str, body: MemorySearch, request: Request, db: DB, user: Actor):
    elder_access(db, user, elder_id, serialize=True)
    return [public_memory(db, user, item) for item in lookup(
        db, request.app.state.anima_index, user, elder_id, body.query, body.limit,
    )]


@router.post("/memory-index/sync")
def rebuild(elder_id: str, request: Request, db: DB, user: Actor):
    self_access(db, user, elder_id)
    dirty(db, elder_id)
    db.commit()
    if not sync(db, request.app.state.anima_index, elder_id):
        raise Problem(503, "memory_index_unavailable", "索引待同步，记忆访问权限仍然有效。")
    return {"status": "synced"}


@router.get("/memory-facts/{fact_id}/shares")
def list_shares(elder_id: str, fact_id: str, db: DB, user: Actor):
    self_access(db, user, elder_id)
    fact = scoped(db, MemoryFact, elder_id, fact_id)
    shares = list(db.scalars(select(MemoryShare).where(
        MemoryShare.fact_id == fact.id, MemoryShare.fact_revision == fact.revision,
    )))
    return {
        "relation_ids": [grant.relation_id for grant in shares],
        "model_relation_ids": [grant.relation_id for grant in shares if grant.allow_model],
    }


@router.post("/memory-facts/{fact_id}/shares", status_code=204)
def share(elder_id: str, fact_id: str, body: MemoryShareWrite, db: DB, user: Actor):
    self_access(db, user, elder_id)
    fact = scoped(db, MemoryFact, elder_id, fact_id)
    relation = scoped(db, FamilyRelation, elder_id, body.relation_id)
    recipient = db.get(User, relation.user_id) if relation.user_id else None
    if (fact.status != "confirmed" or relation.revoked_at or not recipient or not recipient.enabled
            or recipient.role != "family" or relation.permission not in {"owner", "manager", "viewer"}):
        raise Problem(409, "memory_share_unavailable", "请选择可接收此记忆的已绑定家属。")
    memory_content(MemoryWrite.model_validate(fact, from_attributes=True))
    grant = db.get(MemoryShare, (fact.id, relation.id))
    if grant is None:
        db.add(MemoryShare(fact_id=fact.id, relation_id=relation.id, fact_revision=fact.revision, allow_model=body.allow_model))
        audit(db, user, elder_id, "memory.share.grant", fact.id)
        if body.allow_model:
            audit(db, user, elder_id, "memory.share.model.grant", fact.id)
    elif grant.fact_revision != fact.revision:
        # 历史授权失效后，只有本人再次分享才能绑定新版本。
        grant.fact_revision = fact.revision
        grant.allow_model = body.allow_model
        audit(db, user, elder_id, "memory.share.grant", fact.id)
        if body.allow_model:
            audit(db, user, elder_id, "memory.share.model.grant", fact.id)
    elif grant.allow_model != body.allow_model:
        grant.allow_model = body.allow_model
        audit(db, user, elder_id, "memory.share.model.grant" if grant.allow_model else "memory.share.model.revoke", fact.id)
    if db.new or db.dirty:
        invalidate_memory_view(db, elder_id)
    db.commit()


@router.delete("/memory-facts/{fact_id}/shares/{relation_id}", status_code=204)
def unshare(elder_id: str, fact_id: str, relation_id: str, db: DB, user: Actor):
    self_access(db, user, elder_id)
    fact = scoped(db, MemoryFact, elder_id, fact_id)
    grant = db.get(MemoryShare, (fact.id, relation_id))
    if grant:
        db.delete(grant)
        audit(db, user, elder_id, "memory.share.revoke", fact.id)
        invalidate_memory_view(db, elder_id)
        db.commit()
