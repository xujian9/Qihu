"""情景分组保存事实编号及版本，正文读取时按当前权限查询。"""

import logging
import re
from datetime import timedelta
from hashlib import sha256
from json import dumps
from unicodedata import normalize

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.models.entities import Elder, EpisodeProjection, MemoryCandidate, MemoryFact, now

log = logging.getLogger("uvicorn.error")
CATEGORIES = ("家庭故事", "生活习惯")
MAX_ENTRIES = 500
GROUP_TERMS = {"家庭活动": ("家人", "一起", "全家"), "户外活动": ("公园", "花园", "散步"),
               "工作经历": ("教书", "职业", "工作", "钟表"), "音乐与表演": ("唱", "音乐", "京剧")}


def enqueue(db, elder_id):
    # 调用方持有老人档案行锁。事实更新和分组失效必须在同一事务提交。
    item = db.get(EpisodeProjection, elder_id, with_for_update=True)
    if item is None:
        db.add(EpisodeProjection(elder_id=elder_id))
    else:
        item.pending, item.attempts, item.next_attempt = True, 0, now()
        item.entries, item.digest = [], ""


def evidence_query(elder_id):
    return select(MemoryFact, MemoryCandidate.source_at).outerjoin(
        MemoryCandidate, MemoryFact.candidate_id == MemoryCandidate.id,
    ).where(MemoryFact.elder_id == elder_id, MemoryFact.status == "confirmed",
            MemoryFact.category.in_(CATEGORIES)).order_by(
        func.coalesce(MemoryCandidate.source_at, MemoryFact.confirmed_at).desc(), MemoryFact.id,
    )


def normalized(text):
    return re.sub(r"[\s，。！？,.!?]+", "", normalize("NFKC", text).casefold())


def build_entries(rows):
    # 同文事实可能有不同的分享对象，先保留来源，查询时按权限过滤后再去重。
    from app.services.personal_memory import SENSITIVE

    entries = []
    for fact, _ in rows:
        text = fact.content.strip()
        if SENSITIVE.search(fact.title + text):
            continue
        groups = [group for group, terms in GROUP_TERMS.items() if any(term in text or term in fact.title for term in terms)]
        entries.append({"id": fact.id, "revision": fact.revision, "groups": groups or [fact.category]})
    return entries


def consolidate(db, elder_id):
    if db.get(Elder, elder_id, with_for_update=True) is None:
        return False
    item = db.get(EpisodeProjection, elder_id, with_for_update=True, populate_existing=True)
    if item is None or not item.pending or item.next_attempt > now():
        return False
    rows = list(db.execute(evidence_query(elder_id).limit(MAX_ENTRIES)))
    try:
        entries = build_entries(rows)
        digest = sha256(dumps(entries, sort_keys=True).encode()).hexdigest()
    except (TypeError, ValueError) as exc:
        log.warning("episode consolidation failed type=%s", type(exc).__name__)
        item.attempts += 1
        item.next_attempt = now() + timedelta(seconds=min(900, 15 * 2 ** min(item.attempts, 6)))
    else:
        item.entries = entries
        item.digest = digest
        item.pending = False
        item.attempts = 0
    ready = not item.pending
    db.commit()
    return ready


def run_pending(sessions):
    with sessions() as db:
        ids = list(db.scalars(select(EpisodeProjection.elder_id).where(
            EpisodeProjection.pending.is_(True), EpisodeProjection.next_attempt <= now(),
        ).order_by(EpisodeProjection.next_attempt, EpisodeProjection.elder_id).limit(10)))
    for elder_id in ids:
        with sessions() as db:
            try:
                consolidate(db, elder_id)
            except SQLAlchemyError as exc:
                log.warning("episode worker retry type=%s", type(exc).__name__)


def summaries(db, user, elder_id, query=""):
    from app.services.personal_memory import SENSITIVE, fact_scope

    item = db.get(EpisodeProjection, elder_id)
    if item is None or item.pending:
        return {"status": "pending" if item else "empty", "items": []}
    entries = {entry["id"]: entry for entry in item.entries}
    if not entries:
        return {"status": "ready", "items": []}
    grouped = {}
    group_counts = {}
    seen = set()
    needle = normalized(query)
    for fact, observed in db.execute(evidence_query(elder_id).where(
        MemoryFact.id.in_(entries), fact_scope(user),
    )):
        entry = entries[fact.id]
        content_key = normalized(fact.content)
        if entry["revision"] != fact.revision or content_key in seen or SENSITIVE.search(fact.title + fact.content):
            continue
        searchable = (fact.title, fact.content, *entry["groups"])
        if query and (not needle or not any(needle in normalized(field) for field in searchable)):
            continue
        seen.add(content_key)
        for group in entry["groups"]:
            group_rows = grouped.setdefault(group, [])
            group_counts[group] = group_counts.get(group, 0) + 1
            if len(group_rows) < 5:
                group_rows.append({"id": fact.id, "revision": fact.revision, "title": fact.title,
                                   "excerpt": fact.content[:160], "observed_at": observed,
                                   "confirmed_at": fact.confirmed_at})
    return {"status": "ready", "items": [
        {"title": group, "summary": f"有 {group_counts[group]} 条已确认的相关记录。", "sources": rows}
        for group, rows in grouped.items()
    ]}
