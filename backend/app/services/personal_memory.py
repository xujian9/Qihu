import logging
import re
import sqlite3
from unicodedata import normalize
from uuid import uuid4

from companion_engine import NotFound
from pydantic import ValidationError
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.errors import Problem
from app.models.entities import (
    AuditLog,
    Elder,
    FamilyRelation,
    MemoryCandidate,
    MemoryFact,
    MemoryShare,
    PersonalMemoryIndex,
    User,
)
from app.schemas.contracts import MemoryRead
from app.services.anima_index import AnimaIndex
from app.services.episodes import enqueue

log = logging.getLogger("uvicorn.error")
SENSITIVE = re.compile(
    r"密码|身份证|银行卡|账号|住址|地址|电话|手机|诊断|病历|病史|用药|剂量|患有|门牌|收入|存款|遗嘱|隐私"
    r"|\d[\d\s-]{3,}"
)
OUT_OF_SCOPE = re.compile(
    r"假如|如果|假设|要是|也许|可能|好像|听说|据说|开玩笑|笑话|扮演|角色|演戏|虚构|据我猜|我猜|我想象|不是|不喜欢"
    r"|[？?]|[吗么呢](?:[。！!]|$)|是不是真的|对不对|不知道|记不清|不确定|不记得|其实不|才怪"
    r"|(?:别|不要|不用|不必|暂不|不想)(?:再|帮我|替我|把(?:这件事|这段话|这句话|它)){0,3}(?:记|保存)"
)
PREFERENCE = re.compile(r"(?:(?:以前|曾经|一直|平时|年轻时)?(?:特别|非常|一直|最|很)?)?(?:喜欢|爱听|爱看|爱做|爱去|爱吃|爱喝)(?P<value>.+)")
EXPERIENCE = re.compile(r"(?:以前|曾经|年轻时|从前)(?P<value>.+)")
EPISODE = re.compile(r"(?:昨天|前天|上周|去年|那年)(?P<value>.{0,88}(?:去了|参加了|见到了|过了|一起|吃了|拍了).{1,48})")
FOLLOW_UP = re.compile(r"(?:下次|改天|回头)(?:还想|想|希望|再)?(?:继续|接着)?(?:聊|说|听|看|问)(?P<value>.+)")
CORRECTION_NOTE = re.compile(r"(?:上次|之前|刚才)(?:记错了|写错了|说错了)[，,：:\s]*(?:其实|应该是|是)?(?P<value>.+)")
EPISODE_QUERY = re.compile(r"(?:记得|回忆|说说).{0,16}(?:的事|一起去|参加|见到|那次|照片)|(?:那次|那天)我.{0,12}(?:做了|去了|见了)")
OPEN_PREFERENCE_QUERY = re.compile(
    r"(?:最近|今天|现在|这几天|平时|闲着)?(?:不知道|不知|想不到|拿不定主意)(?:该|要)?(?:听|看|喝|吃|做)(?:什么|啥|点什么)"
)
RELATIVES = r"老伴|妻子|丈夫|儿子|女儿|孙子|孙女|外孙女|外孙|哥哥|姐姐|弟弟|妹妹|爸爸|妈妈|爷爷|奶奶|外公|外婆"
RELATIONSHIP = re.compile(rf"(?:的)?(?P<relation>{RELATIVES})(?:的名字)?叫(?P<value>[\u3400-\u9fff·]{{1,12}})")
RELATION_QUERY = re.compile(rf"(?P<relation>{RELATIVES})(?:的名字)?(?:叫(?:做)?什么|叫什么样的名字|名字(?:是什么|叫什么|呢))")
MEMORY_REQUEST = re.compile(
    r"帮我(?:回忆|想起)|你(?:还)?记得|想知道|说说|告诉我|了解一下|知道|什么|哪[个种里些儿位年]|几[岁次个]|谁|"
    r"[吗么呢？?](?:[。！!]|$)"
)
WORK_QUERY = re.compile(r"(?:哪里|哪儿|做什么|什么|以前|曾经).{0,10}(?:工作|职业|上班)|(?:工作|职业).{0,8}(?:哪|什么)")
WORK_EVIDENCE = re.compile(r"工作|职业|上班|任教|教书|修理|当过|务农|开店|做过|从事")
SELF_NAME_QUERY = re.compile(r"我(?:的名字是|自己)?(?:叫(?:做)?什么|是谁)|我自己的名字")
HABIT = re.compile(r"(?P<value>(?:每天|平时|通常|常常|每周|(?:早上|早晨|晚上|午后|饭后)(?:习惯|爱|会)).+)")
INTENT = re.compile(r"喜欢|爱好|兴趣|回忆|记得|想起|叫什么|名字|以前|曾经|工作|职业|习惯|平时|故事|京剧|粤剧|戏曲|越剧|听什么|看什么|喝什么|吃什么|照片")
PERSONAL_SCOPE = re.compile(
    r"我的|我们(?:家|以前|平时)|(?:我|老人|长辈|爸爸|妈妈|家人|本人|他|她)(?:以前|曾经|年轻时|平时|通常|最爱|喜欢|爱好|的经历|的名字|怎么称呼)"
    r"|(?:我|我们|家里)(?:那年|那次|那天|工作过|在哪里工作|在哪里上班)"
    r"|(?:我(?:的)?|老人(?:的)?)(?:" + RELATIVES + r")|(?:已经|已)(?:确认|保存|分享)的(?:记忆|偏好)"
)
RECALL_ACT = re.compile(r"回忆(?:一下)?|帮我想起|(?:你(?:还)?记得|我记得|我不记得)|(?:已确认|已保存|已分享)的记忆")
SUBJECTS = {"elder": r"我", "family": r"(?:我妈妈|我爸爸|我母亲|我父亲|我妈|我爸|老人)"}
DECLARATIONS = {
    role: re.compile(subject + r'(?P<rest>[^，,、；;。:"“”\r\n]+)') for role, subject in SUBJECTS.items()
}
FUTURE_OR_NEGATION = re.compile(r"想(?:去|学|试)|打算|准备|将来|希望|后来不|(?:没(?:有)?|未曾|并未)(?:和|跟|一起|去|参加|见到|过)")
EPISODE_PROMPT = re.compile(r"^(?:(?:你(?:还)?记得|(?:帮我)?回忆(?:一下)?|说说)\s*)?(?:那次|那天)?(?:我)?")


def extract(text: str, role: str) -> tuple[str, str, str] | None:
    """从一条明确陈述提取待确认候选。"""
    text = text.strip()
    declaration = DECLARATIONS.get(role)
    if declaration is None or len(text) > 250 or SENSITIVE.search(text) or OUT_OF_SCOPE.search(text):
        return None
    statement = text.rstrip("。！!")
    if role == "elder" and statement.startswith("我"):
        corr = CORRECTION_NOTE.fullmatch(statement[1:])
        if corr and len(corr["value"]) <= 100 and not MEMORY_REQUEST.search(statement) and not FUTURE_OR_NEGATION.search(statement):
            return "纠错记录", "记忆纠错", f"老人{statement[1:]}"
    matched = declaration.fullmatch(statement)
    if not matched:
        return None
    rest = matched["rest"]
    for expression, category, title in (
        (RELATIONSHIP, "家庭成员", "家人"),
        (CORRECTION_NOTE, "纠错记录", "记忆纠错"),
        (FOLLOW_UP, "跟进事项", "跟进事项"),
        (PREFERENCE, "个人偏好", "个人偏好"),
        (EPISODE, "家庭故事", "生活中的一件事"),
        (EXPERIENCE, "家庭故事", "过去的经历"),
        (HABIT, "生活习惯", "日常习惯"),
    ):
        match = expression.fullmatch(rest)
        if match and len(match["value"]) <= 100:
            if MEMORY_REQUEST.search(rest):
                return None
            if expression is not FOLLOW_UP and FUTURE_OR_NEGATION.search(rest):
                return None
            if expression is FOLLOW_UP and re.search(r"后来不|(?:没(?:有)?|未曾|并未|不想|别)", rest):
                return None
            if expression is RELATIONSHIP:
                if re.search(r"那[个位]|这么|这样|全名|[什么谁]|啊|吧|以后|今天", match["value"]):
                    return None
                return category, match["relation"], f"{match['relation']}叫{match['value']}"
            item_title = f"偏好 · {match['value'][:60]}" if expression is PREFERENCE else title
            return category, item_title, f"老人{rest}"
    return None


def candidate_scope(user: User):
    return MemoryCandidate.elder_id.is_not(None) if user.role == "elder" else and_(
        MemoryCandidate.author_id == user.id, MemoryCandidate.status == "pending",
    )


def memory_intent(question: str, *, accept_context=False):
    if OPEN_PREFERENCE_QUERY.search(question):
        return ("个人偏好", "兴趣爱好")
    scoped = PERSONAL_SCOPE.search(question) or RECALL_ACT.search(question) or RELATION_QUERY.search(question)
    if EPISODE_QUERY.search(question) and (scoped or re.search(r"那次|那天|照片", question)):
        return ("家庭故事", "生活事件")
    if not scoped or not INTENT.search(question) or not (accept_context or MEMORY_REQUEST.search(question)):
        return ()
    if re.search(r"喜欢|爱好|兴趣|京剧|粤剧|戏曲|越剧|听什么|看什么|喝什么|吃什么", question):
        return ("个人偏好", "兴趣爱好")
    if re.search(r"习惯|平时", question):
        return ("生活习惯", "个人偏好")
    if re.search(r"叫.?什么|名字", question):
        return ("家庭成员",)
    if re.search(r"以前|曾经|工作|职业|故事|照片", question):
        return ("家庭故事", "生活事件")
    return ("家庭故事", "生活事件", "家庭信息", "生活习惯", "个人偏好", "兴趣爱好", "家庭成员", "个人事实", "跟进事项")


def fact_scope(user: User, *, model=False):
    if user.role == "elder":
        return MemoryFact.status.in_(("confirmed", "revoked"))
    return and_(
        MemoryFact.status == "confirmed",
        select(MemoryShare.fact_id).join(FamilyRelation, FamilyRelation.id == MemoryShare.relation_id).where(
            MemoryShare.fact_id == MemoryFact.id,
            MemoryShare.fact_revision == MemoryFact.revision,
            MemoryShare.allow_model.is_(True) if model else True,
            FamilyRelation.elder_id == MemoryFact.elder_id,
            FamilyRelation.user_id == user.id,
            FamilyRelation.revoked_at.is_(None),
            FamilyRelation.permission.in_(("owner", "manager", "viewer")),
        ).exists(),
    )


def public_memory(db: Session, user: User, item: MemoryFact | MemoryCandidate):
    if isinstance(item, MemoryCandidate):
        source = item
    else:
        source = db.get(MemoryCandidate, item.candidate_id) if item.candidate_id else None
    owns_source = source is not None and source.author_id == user.id
    return MemoryRead.model_validate(item).model_copy(update={
        "source_kind": source.source_kind if source else "manual",
        "source_at": source.source_at if source else None,
        "source_excerpt": source.source_excerpt if owns_source else None,
        "source_message_id": source.source_message_id if owns_source else None,
    })


def dirty(db: Session, elder_id: str, *, deleted=False):
    if not deleted:
        enqueue(db, elder_id)
    item = db.get(PersonalMemoryIndex, elder_id, with_for_update=True)
    if item is None:
        item = PersonalMemoryIndex(elder_id=elder_id, vault_id=str(uuid4()), dirty=True)
        db.add(item)
    else:
        item.dirty = True
    return item


def sync(db: Session, index: AnimaIndex, elder_id: str):
    # 与记忆写入保持相同的加锁顺序，避免旧投影覆盖较新的修订。
    elder = db.get(Elder, elder_id, with_for_update=True)
    item = db.get(PersonalMemoryIndex, elder_id, with_for_update=True)
    if item is None or not item.dirty:
        db.commit()
        return True
    confirmed = list(db.scalars(select(MemoryFact).where(
        MemoryFact.elder_id == elder_id, MemoryFact.status == "confirmed",
    ))) if elder else []
    approved = [fact for fact in confirmed if not SENSITIVE.search(fact.title + fact.content)]
    try:
        index.rebuild(item.vault_id, approved)
    except (OSError, sqlite3.Error, ValidationError, NotFound) as exc:
        db.rollback()
        log.warning("personal memory sync failed type=%s", type(exc).__name__)
        return False
    if elder is None:
        db.delete(item)
    else:
        item.dirty = False
    db.commit()
    return True


def lookup(
    db: Session, index: AnimaIndex, user: User, elder_id: str, query: str, limit: int, categories: tuple[str, ...] = (),
) -> list[MemoryFact]:
    item = db.get(PersonalMemoryIndex, elder_id)
    if item and item.dirty:
        raise Problem(503, "memory_index_unavailable", "个人记忆索引正在等待同步，请稍后重试。")
    try:
        keys = index.search(item.vault_id, query) if item else None
        if item and keys is not None and OPEN_PREFERENCE_QUERY.search(query):
            merged = list(keys)
            for cue in ("喜欢", "偏好", "爱好", "爱听", "爱看", "爱喝", "爱吃"):
                for key in index.search(item.vault_id, cue) or ():
                    if key not in merged:
                        merged.append(key)
            keys = merged
    except (OSError, sqlite3.Error, ValidationError, NotFound) as exc:
        log.warning("personal memory search failed type=%s", type(exc).__name__)
        raise Problem(503, "memory_index_unavailable", "个人记忆暂不可检索，请稍后重试。") from exc
    statement = select(MemoryFact).where(
        MemoryFact.elder_id == elder_id, MemoryFact.status == "confirmed", fact_scope(user),
    )
    if keys is None:
        if db.scalar(statement.with_only_columns(MemoryFact.id).limit(1)) is None:
            return []
        raise Problem(503, "memory_index_unavailable", "个人记忆索引尚未同步，请在我的记忆中重试。")
    if not keys:
        return []
    statement = statement.where(MemoryFact.id.in_(keys))
    if categories:
        statement = statement.where(MemoryFact.category.in_(categories))
    records = {fact.id: fact for fact in db.scalars(statement)}
    candidates = [records[key] for key in keys if key in records
                  and not SENSITIVE.search(records[key].title + records[key].content)]
    # Direct search must match the current confirmed text, beyond the SDK's lexical candidate pool.
    if not categories and not MEMORY_REQUEST.search(query):
        keyword = normalize("NFKC", query).casefold()
        candidates = [row for row in candidates if any(
            keyword in normalize("NFKC", value).casefold() for value in (row.title, row.content)
        )]
    # The SDK returns a lexical candidate pool. A related record about another
    # family member or a non-work story cannot answer a specific question.
    if categories and (relative := RELATION_QUERY.search(query)):
        requested = relative["relation"]
        candidates = [row for row in candidates if row.category == "家庭成员" and (
            row.title == requested or re.search(rf"(?<![外表堂]){requested}(?:的名字)?叫", row.content)
        )]
    elif categories and SELF_NAME_QUERY.search(query):
        candidates = [row for row in candidates if row.title in {"本人姓名", "我的名字"}]
    elif categories and WORK_QUERY.search(query):
        candidates = [row for row in candidates if WORK_EVIDENCE.search(row.title + row.content)]
    elif categories and EPISODE_QUERY.search(query):
        # Do not infer which occasion "that day" means from a loosely related biography.
        topic = EPISODE_PROMPT.sub("", query.strip()).rstrip("。！？?!\t ")
        topic = re.sub(r"(?:的事|照片的事)?[吗么呢]?$", "", topic)
        if "照片" in query:
            tokens = [tok for tok in re.findall(r"[\u3400-\u9fff]{2,}", topic) if tok not in {"之前", "以前", "那张", "这张", "照片", "拍的"}]
            candidates = [
                row for row in candidates
                if ("照片" in row.title + row.content)
                and (not tokens or any(tok in row.title + row.content for tok in tokens))
            ]
        else:
            candidates = [row for row in candidates if len(topic) >= 2 and topic in row.content]
    return candidates[:limit]


def restrict_family_activity(user: User):
    return or_(AuditLog.actor_id == user.id, and_(
        ~AuditLog.action.like("memory.%"),
        ~AuditLog.action.like("conversation.%"),
        ~AuditLog.action.like("companion.%"),
        ~AuditLog.action.like("voice.preview"),
    ))
