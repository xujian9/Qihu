import logging
import re
from asyncio import CancelledError, create_task
from contextlib import suppress
from datetime import UTC, datetime, time, timedelta
from threading import Event
from time import perf_counter
from uuid import UUID

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as DatabaseTimeout
from starlette.concurrency import run_in_threadpool

from app.agents.care_graph import GRAPH_VERSION, RESULT, State, Tools, run_graph, safety, task_record
from app.api.knowledge import QueryBody, execute
from app.api.memory import conversation_access
from app.core.errors import Problem, forbidden
from app.dependencies.security import COOKIE, DB, Actor, rate_limit, redis_call, unauthorized
from app.models.entities import ConversationMessage, Elder, MemoryCandidate, MemoryFact, User
from app.rag.query_work import TurnCancelled
from app.repositories.ownership import audit, elder_access
from app.schemas.contracts import TextTurn
from app.services import session_trace, video_session
from app.services.care_explanation import professional_passage
from app.services.care_planning import local_now, today_rows
from app.services.companion_context import TOPIC_CHANGE, TurnContext, dialogue_window
from app.services.companion_fallback import (
    HEADACHE_ACK,
    HEALTH_FOLLOWUP,
    companionship_reply,
    unavailable_companionship,
)
from app.services.companion_preferences import Cue, persona_prompt, settings_for, style_reply
from app.services.companion_quality import (
    ORIGINAL_SONG,
    SONG_REQUEST,
    STORY_ACTION,
    STORY_CHARACTER_QUERY,
    STORY_CONTEXT,
    STORY_NAME,
    STORY_PREFERENCE,
    boundary_reply,
    compact,
    delivers_story,
    dialogue_story_mode,
    new_story_passage,
    repeated_story_passage,
    respectful_address,
    reusable_fiction,
    unsupported_companionship,
    unsupported_details,
)
from app.services.companion_routing import (
    COMPANION_CONTINUATION,
    DATED_RECALL,
    PRONOUN_NAME,
    STORY_PRONOUN,
    corrected_question,
    is_followup,
    route,
    story_character_change,
)
from app.services.companion_text import ModelOutput, OpenAICompatibleText, TextModelUnavailable
from app.services.grounded_reply import INJECTION, checked_claims, elder_memory_reply
from app.services.multimodal_context import TurnInput
from app.services.personal_memory import SENSITIVE, fact_scope, lookup, public_memory
from app.services.safety_escalation import record_safety_triage_event

router = APIRouter(prefix="/elders/{elder_id}/conversations", tags=["文字陪伴"])
log = logging.getLogger("uvicorn.error")
TIME_ORIENTATION_QUERY = re.compile(
    r"(?:今天|今日|现在|此刻|而家|依家|家[阵陣]).{0,6}"
    r"(?:星期[几幾]|周[几幾]|礼拜[几幾]|禮拜[几幾]|[几幾][号號]|[几幾]月[几幾]日|哪一天|什么日子|"
    r"[几幾][点點]|白天还是黑夜|日[头頭]定夜晚|早上还是晚上|上午还是下午)"
)
WEEKDAYS_ZH = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")


def time_orientation_reply(now: datetime) -> tuple[str, dict[str, str]]:
    hour = now.hour
    period = (
        "凌晨" if hour < 5 else
        "清晨" if hour < 8 else
        "上午" if hour < 12 else
        "中午" if hour < 14 else
        "下午" if hour < 18 else
        "傍晚" if hour < 20 else
        "晚上"
    )
    weekday = WEEKDAYS_ZH[now.weekday()]
    date_text = f"{now.year}年{now.month}月{now.day}日"
    time_text = now.strftime("%H:%M")
    reply = f"现在是{date_text}{weekday}{period}{time_text}。您随时都可以再问我，不用着急。"
    return reply, {"date": date_text, "weekday": weekday, "period": period, "time": time_text}


def active_turns(request):
    state = request.app.state
    if not hasattr(state, "companion_cancellations"):
        state.companion_cancellations = {}
    return state.companion_cancellations


@router.post("/{conversation_id}/turns/{client_turn_id}/cancel", status_code=204)
async def cancel_turn(elder_id: str, conversation_id: str, client_turn_id: UUID, request: Request, user: Actor):
    key = (request.state.sid, user.id, elder_id, conversation_id, client_turn_id.hex)
    if event := active_turns(request).get(key):
        event.set()
    else:
        raise Problem(404, "turn_not_active", "这一轮当前没有待处理的请求。")
    return Response(status_code=204)


@router.post("/{conversation_id}/turns")
async def turn(elder_id: str, conversation_id: str, body: TextTurn, request: Request, response: Response, db: DB, user: Actor):
    started = perf_counter()
    disconnected = Event()
    request.state.turn_disconnected = disconnected
    request.state.turn_stage = "preflight"
    key = None
    if body.client_turn_id and not body.propose_memory:
        key = (request.state.sid, user.id, elder_id, conversation_id, body.client_turn_id)
        registry = active_turns(request)
        if key in registry:
            raise Problem(409, "turn_in_progress", "这一轮仍在处理。请稍后再发送。")
        registry[key] = disconnected

    async def watch():
        while (await request.receive())["type"] != "http.disconnect":
            pass
        disconnected.set()

    watcher = create_task(watch())
    try:
        result = await run_in_threadpool(execute_turn, elder_id, conversation_id, body, request, db, user, disconnected)
        actor_id = result.pop("_video_actor", None)
        if actor_id and not disconnected.is_set():
            request.state.turn_stage = "video_delivery"
            provider = request.app.state.p7_video_provider

            async def authorize():
                return not disconnected.is_set() and await run_in_threadpool(
                    video_session.verify, request, request.cookies.get(COOKIE), actor_id, elder_id, body.video_session_id)

            try:
                if not await authorize():
                    raise OSError("Video authorization ended")
                result["video_turn"] = await provider.enqueue(body.video_session_id, result["answer"], authorize)
                result["video_delivery"] = "live"
            except (OSError, TimeoutError):
                result["video_delivery"] = "unavailable"
        timing = {"total": (perf_counter() - started) * 1000, **getattr(request.state, "care_timing", {})}
        if "context" in result:
            result["context"]["timing_ms"] = timing
        if model_dialogue := result.get("model_dialogue"):
            log.info("companion turn request=%s model=%s roles=%s history=%s tokens=%s truncated=%s quality=%s",
                     request.state.request_id, result.get("model", "unavailable"), model_dialogue["roles"],
                     model_dialogue["history_turns"], (result.get("model_usage") or {}).get("completion_tokens"),
                     model_dialogue["truncated"], result.get("model_error") or result["status"])
        response.headers["Server-Timing"] = ", ".join(f"{name};dur={value:.2f}" for name, value in timing.items())
        return result
    except TurnCancelled:
        log.info("care turn cancelled request=%s stage=%s", request.state.request_id, request.state.turn_stage)
        return Response(status_code=499)
    except CancelledError:
        disconnected.set()
        log.info("care turn cancelled request=%s stage=%s", request.state.request_id, request.state.turn_stage)
        raise
    finally:
        if key is not None:
            registry.pop(key, None)
        watcher.cancel()
        with suppress(CancelledError):
            await watcher


@router.get("/model-status")
def model_status(elder_id: str, request: Request, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, self_write=True)
    provider = request.app.state.companion_model
    permits = getattr(provider, "permits", None)
    enabled = bool(provider.configured and (permits is None or permits(user.id, elder_id)))
    local_default = enabled and request.app.state.settings.companion_local_first
    cloud = getattr(request.app.state, "companion_cloud_model", None)
    return {"enabled": enabled, "grounded_enabled": enabled and request.app.state.settings.llm_grounded_enabled,
            "local_default": local_default,
            "cloud_available": cloud.permits(user.id, elder_id) if cloud else enabled and not local_default}


def execute_turn(elder_id, conversation_id, body, request, db, user, disconnected):
    rate_limit(request, "companion_text", 35)
    elder_access(db, user, elder_id, write=True, self_write=True, lock_write=body.propose_memory)
    conversation_access(db, user, elder_id, conversation_id)
    role, actor_id = user.role, user.id
    if body.speech and (role != "elder" or body.propose_memory or body.allow_model
                        or (body.video_session_id and (not body.speech.confirmed or body.speech.language == "zh-HK"))):
        raise forbidden("语音转写仅用于本人当前对话，不能直接保存成记忆或启动其他操作。")
    if body.speech and body.dialect_original and (
        body.speech.language != "zh-HK" or body.dialect_original != body.speech.original
    ):
        raise Problem(422, "transcript_mismatch", "原始转写不一致，请重新确认。")
    if body.dialect_original and (role != "elder" or body.propose_memory or body.allow_model or body.video_session_id):
        raise forbidden("方言转写仅用于本人的本机对话。")
    if body.video_session_id:
        if role != "elder" or not video_session.active(request, actor_id, elder_id, body.video_session_id):
            raise forbidden("视频会话未开启或已关闭。")
        if body.propose_memory:
            raise forbidden("请在文字模式中提交要保存的记忆。")
    context = TurnContext(request, actor_id, elder_id, conversation_id)
    input_context = make_turn_input(request, actor_id, elder_id, conversation_id, body)
    try:
        with context.single_turn():
            return run_turn(elder_id, conversation_id, body, request, db, user, disconnected, context, role, actor_id,
                            input_context)
    except Problem as problem:
        if problem.code != "turn_in_progress" or disconnected.is_set():
            raise
        asr = input_context.asr
        original = body.dialect_original or (asr["original"] if asr and asr["language"] == "zh-HK" else "")
        gated = safety({"input": input_context, "question": body.text, "previous": "", "dialect_original": original})
        reply = gated.get("reply")
        if reply and reply["status"] == "needs_clinician":
            db.rollback()
            validate_turn(request, db, actor_id, elder_id, conversation_id, lock=False)
            result = reply | {
                "model_status": "not_executed",
                "subquestions": [task_record("safety", body.text, "safety_refused", "blocked")],
                "agent_trace": {"version": GRAPH_VERSION, "steps": gated["steps"]},
            }
            result["context"] = input_context.public(result)
            record_safety_triage_event(
                db, elder_id, actor_id, "voice" if (body.speech or original) else "text", request.state.request_id
            )
            if not disconnected.is_set():
                session_trace.record(request, db, actor_id, elder_id, conversation_id, result)
            result.pop("agent_trace")
            return result
        raise


def make_turn_input(request, actor_id, elder_id, conversation_id, body):
    asr = body.speech.model_dump() if body.speech else (
        {"original": body.dialect_original, "language": "zh-HK", "confirmed": True, "source": "unspecified",
         "confirmation_origin": "legacy_submission"}
        if body.dialect_original else None
    )
    if body.speech:
        asr["confirmation_origin"] = "client_confirmation" if asr["confirmed"] else "pending"
    return TurnInput(request.state.request_id, request.state.sid, actor_id, elder_id, body.text,
                     conversation_id=conversation_id, modality="speech" if asr else "text", asr=asr)


def run_turn(elder_id, conversation_id, body, request, db, user, disconnected, context, role, actor_id, input_context):
    if disconnected.is_set():
        raise TurnCancelled()
    previous = body.previous_question
    asr = input_context.asr
    followup = is_followup(body.text, "available")
    character_change = story_character_change(body.text)
    verified_previous = context.read() if not body.propose_memory and (
        followup or HEALTH_FOLLOWUP.fullmatch(body.text) or HEADACHE_ACK.fullmatch(body.text)
        or COMPANION_CONTINUATION.fullmatch(body.text)
        or PRONOUN_NAME.fullmatch(body.text) or character_change
    ) else ""
    if COMPANION_CONTINUATION.fullmatch(body.text) or character_change:
        previous = verified_previous
    if followup and (not previous or is_followup(previous, "available") or not any(route(previous, body.topic)[:2])):
        previous = verified_previous
    if not body.propose_memory:
        db.rollback()

    def recall(query, categories):
        try:
            current = validate_turn(request, db, actor_id, elder_id, conversation_id)
            if dated := DATED_RECALL.fullmatch(query):
                day = local_now().date() - timedelta(days=2 if dated["day"] == "前天" else 1)
                start = datetime.combine(day, time(18 if dated["day"] == "昨晚" else 0), local_now().tzinfo)
                end = datetime.combine(day + timedelta(days=1), time.min, start.tzinfo)
                records = [fact for fact in db.scalars(select(MemoryFact).join(
                    MemoryCandidate, MemoryFact.candidate_id == MemoryCandidate.id,
                ).where(
                    MemoryFact.elder_id == elder_id, MemoryFact.status == "confirmed", fact_scope(current),
                    MemoryCandidate.author_id == actor_id, MemoryCandidate.source_kind.in_(("self_statement", "family_statement")),
                    MemoryCandidate.source_at >= start.astimezone(UTC).replace(tzinfo=None),
                    MemoryCandidate.source_at < end.astimezone(UTC).replace(tzinfo=None),
                ).order_by(MemoryCandidate.source_at.desc()).limit(3)) if fact.revision == 1
                    and not SENSITIVE.search(fact.title + fact.content)]
            else:
                records = lookup(db, request.app.state.anima_index, current, elder_id, query, 3, categories)
            return [
                {"kind": "personal", "id": row.id, "revision": row.revision, "title": row.title,
                 "text": row.content, "confirmed_at": row.confirmed_at, "category": row.category}
                for row in records
            ]
        finally:
            db.rollback()

    def propose(proposal):
        category, title, content = proposal
        duplicate = db.scalar(select(MemoryCandidate).join(ConversationMessage).where(
            MemoryCandidate.elder_id == elder_id, MemoryCandidate.author_id == actor_id,
            MemoryCandidate.status == "pending", MemoryCandidate.category == category,
            MemoryCandidate.title == title, MemoryCandidate.content == content,
            ConversationMessage.conversation_id == conversation_id,
        ).limit(1))
        answer = "已留下这条待确认的记忆。您确认后，我才会在聊天中使用它。" if role == "elder" else (
            "这条记忆已提交。老人本人确认后，才会用于回忆。"
        )
        if duplicate:
            return {"status": "candidate_pending", "answer": answer, "candidate": public_memory(db, user, duplicate)}
        message = ConversationMessage(conversation_id=conversation_id, role=role, content=body.text)
        db.add(message)
        db.flush()
        candidate = MemoryCandidate(
            elder_id=elder_id, author_id=actor_id, source_message_id=message.id, source_at=message.created_at,
            source_excerpt=body.text, source_kind="self_statement" if role == "elder" else "family_statement",
            category=category, title=title, content=content,
        )
        db.add(candidate)
        db.flush()
        audit(db, user, elder_id, "memory.candidate.create", candidate.id)
        if disconnected.is_set():
            raise TurnCancelled()
        db.commit()
        return {"status": "candidate_pending", "answer": answer,
                "candidate": public_memory(db, user, candidate)}

    def retrieve(query):
        return execute(QueryBody(query=query, corpus="all"), request)

    def respond(state):
        if state.get("today_query") and not (state["memory_query"] or state["care_query"]):
            return RESULT.copy() | {"model_status": "not_executed"}
        reply = answer_turn(state, elder_id, conversation_id, body, request, db, actor_id, role, context)
        if role != "elder" or reply["mode"] != "system" or reply["status"] not in {"model_unavailable", "model_error"}:
            return reply
        # Only ordinary local companionship uses the cue. Safety and evidence replies
        # never enter this branch, and no preference or cue is sent to the external model.
        if state["memory_query"] or state["care_query"]:
            return reply
        current = validate_turn(request, db, actor_id, elder_id, conversation_id)
        if current.role != "elder":
            return reply
        elder = db.get(Elder, elder_id, populate_existing=True)
        settings = settings_for(elder)
        cue = None
        fresh = Cue.from_text(state["question"]) if settings.emotion_enabled else None
        if settings.emotion_enabled and not disconnected.is_set():
            cue = fresh or context.get_cue(settings.emotion_generation)
            if fresh:
                try:
                    context.set_cue(settings.emotion_generation, fresh)
                except Problem as exc:
                    if exc.code != "session_unavailable":
                        raise
                    cue = None
        topic = None
        if settings.preferences.familiar_topic == "none" and not cue and state["question"].rstrip("。！! ") in {
            "你好", "您好", "陪我聊聊", "和我聊聊天",
        }:
            preferences = db.scalars(select(MemoryFact).where(
                MemoryFact.elder_id == elder_id, MemoryFact.status == "confirmed", MemoryFact.category == "个人偏好",
            ).order_by(MemoryFact.confirmed_at.desc(), MemoryFact.id).limit(5))
            topics = {"music": ("听歌", "音乐", "京剧", "越剧"), "garden": ("种花", "养花", "花草")}
            for preference in preferences:
                if not SENSITIVE.search(preference.content):
                    topic = next((name for name, terms in topics.items()
                                  if any(term in preference.content for term in terms)), None)
                    if topic:
                        break
        result = reply | {"answer": style_reply(
            reply["answer"], state["question"], settings.preferences, cue, fresh=fresh is not None, familiar_topic=topic,
        )}
        if topic or (result["answer"] != reply["answer"] and not cue):
            result["private_context"] = True
        return result | {"emotion_cue": cue.public()} if cue else result

    shadow = getattr(request.app.state, "intent_shadow", None)
    observe = None
    if (shadow and request.app.state.settings.intent_shadow_enabled
            and actor_id in request.app.state.settings.intent_shadow_actor_ids):
        def observe(data, labels):
            shadow.submit(data, labels, request.state.request_id)

    tools = Tools(
        recall=recall, propose=propose, retrieve=retrieve,
        reply=respond,
        disconnected=disconnected,
        observe_intents=observe,
        read_today=True,
    )
    graph_started = perf_counter()
    request.state.turn_stage = "agent_graph"
    result = run_graph(
        {"input": input_context, "question": body.text, "previous": previous, "verified_previous": verified_previous,
         "dialect_original": body.dialect_original or (asr["original"] if asr and asr["language"] == "zh-HK" else ""),
         "role": role, "topic": body.topic,
         "remember": body.propose_memory, "missing": [], "steps": []},
        tools, request.state.request_id,
    )
    graph_ms = (perf_counter() - graph_started) * 1000
    trace_steps = result["agent_trace"]["steps"]
    timing = {"graph": graph_ms,
              "agent_schedule": max(0.0, graph_ms - sum(step["elapsed_ms"] for step in trace_steps
                                                        if step["tool"] != "confirmation_boundary"))}
    timing.update(getattr(request.state, "model_timing", {}))
    timing.update(getattr(request.state, "rag_timing", {}))
    for label, tool in (("rag", "p2_retrieval"), ("memory", "anima_recall")):
        calls = [step["elapsed_ms"] for step in result["agent_trace"]["steps"] if step["tool"] == tool]
        if calls:
            timing[label] = sum(calls)
    request.state.care_timing = timing
    tools.check()
    anchor = result.pop("_context_anchor")
    authorization_started = perf_counter()
    request.state.turn_stage = "delivery_check"
    if not body.propose_memory:
        records = [item for item in result["evidence"] if item["kind"] == "personal"]
        # A new snapshot inside the elder lock covers revocations committed during generation.
        db.rollback()
        pending_plan = result.get("plan_context", {}).get("status") == "read_pending"
        current = validate_turn(request, db, actor_id, elder_id, conversation_id, lock=bool(records or pending_plan))
        overview = None
        if pending_plan:
            plan_started = perf_counter()
            try:
                plan, overview = today_summary(db, elder_id, role)
            except (DatabaseTimeout, OperationalError, TimeoutError) as error:
                status = "timeout" if isinstance(error, (DatabaseTimeout, TimeoutError)) else "unavailable"
                log.warning("care plan read failed request=%s status=%s type=%s", request.state.request_id,
                            status, type(error).__name__)
                plan = {"status": "unavailable", "items": [], "more": False}
                overview = "暂时查不到今天的安排，您可以稍后再试。"
                for task in result["subquestions"]:
                    if task["intent"] == "plan" and task["status"] == "direct_answer":
                        task.update(status="insufficient_evidence", retrieval="unavailable")
                # An operational failure can end the transaction. Reacquire the lock
                # and recheck authorization before delivering any independent memory.
                db.rollback()
                current = validate_turn(request, db, actor_id, elder_id, conversation_id, lock=True)
            else:
                status = "read_only"
            for step in result["agent_trace"]["steps"]:
                if step["tool"] == "read_today":
                    step.update(status=status, evidence_count=len(plan["items"]),
                                elapsed_ms=round((perf_counter() - plan_started) * 1000, 2))
        model_records = [item for item in records if item["id"] in result.get("citation_ids", [])]
        if records and (len(personal_ids(db, current, elder_id, records, lock=True)) != len(records)
                        or len(personal_ids(db, current, elder_id, model_records, model=True, lock=True)) != len(model_records)):
            note = "记忆或分享权限已变更，请重新查询。"
            professional = [item for item in result["evidence"] if item["kind"] == "professional"]
            tasks = [item | {"status": "insufficient_evidence", "evidence_ids": []}
                     if item["intent"] == "memory" else item for item in result.get("subquestions", [])]
            if professional:
                result = evidence_reply(RESULT | {"agent_trace": result["agent_trace"], "model_status": result["model_status"]},
                                        "professional", professional, [note], role, result.get("professional_intents", []))
            else:
                result = RESULT | {"status": "memory_changed", "answer": note, "agent_trace": result["agent_trace"],
                                   "model_status": result["model_status"], "evidence_status": "insufficient_evidence"}
            result["subquestions"] = tasks
        if overview is not None:
            plan["confirmation_required"] = any(item["status"] == "confirmation_required" and item["intent"] == "plan"
                                                for item in result["subquestions"])
            base_answer = result["answer"]
            if plan["status"] == "unavailable" and result["status"] == "ok":
                result["status"] = "partial" if base_answer else "insufficient"
            result.update(answer="\n\n".join(filter(None, (base_answer, overview))), plan_context=plan)
            result["video_delivery"] = "screen_only"
        tools.check()
        context.save(anchor)
        chat = result.get("generated") and result["mode"] == "llm"
        context.save(body.text if chat and result.get("model_source") == "cloud" else "", channel="chat")
        if request.app.state.settings.companion_local_first:
            dialogue = result.get("model_dialogue", {})
            action = dialogue.get("story_action", "")
            local_attempt = result.get("model_attempt_source") == "local" and not body.propose_memory
            if (local_attempt and result.get("model_error") and action != "start"
                    and not body.text.startswith(TOPIC_CHANGE)):
                pass  # Withheld output does not replace delivered history.
            elif local_attempt and (chat or action or STORY_PREFERENCE.search(body.text)):
                reset = action == "start" or body.text.startswith(TOPIC_CHANGE)
                previous_turns = [] if reset else context.dialogue()
                context.save_dialogue([*previous_turns, {"user": body.text,
                    "assistant": result["answer"] if chat else "",
                    "story": ("delivered" if chat else "pending") if action else ""}])
            else:
                context.save_dialogue([])
        new_character = (character_change if anchor == "话题：虚构故事"
                         and result["status"] == "story_corrected" else "")
        story_turn = anchor == "话题：虚构故事" and (
            STORY_ACTION.search(corrected_question(body.text)) or COMPANION_CONTINUATION.fullmatch(body.text)
        )
        if new_character:
            context.save_story([f"故事设定：主角是{new_character}。"], new_character)
        elif (story_turn and (getattr(request.app.state.companion_model, "local", False)
                              or isinstance(request.app.state.companion_model, OpenAICompatibleText))
                and result.get("generated") and result["mode"] == "llm" and reusable_fiction(result["answer"])):
            if not STORY_CHARACTER_QUERY.search(body.text):
                past, character = context.story() if COMPANION_CONTINUATION.fullmatch(body.text) else ([], "")
                if not past and (named := STORY_NAME.search(body.text)) and named[1] in result["answer"]:
                    character = named[1]
                context.save_story([*past, result["answer"]], character)
        elif not story_turn or STORY_ACTION.search(corrected_question(body.text)):
            context.save_story([])
        if result.get("generated") and result["mode"] == "llm" and getattr(request.app.state.companion_model, "local", False):
            context.reply_digest(compact(result["answer"]))
    timing["delivery_check"] = (perf_counter() - authorization_started) * 1000
    if body.video_session_id:
        # Only ordinary companionship is eligible for external rendering.
        result["video_delivery"] = "screen_only"
        provider = getattr(request.app.state, "p7_video_provider", None)
        if (provider and result["mode"] == "system" and result["status"] in {"model_unavailable", "model_error"}
                and not result.get("emotion_cue") and not result.get("private_context") and not result.get("plan_context")
                and video_session.active(request, actor_id, elder_id, body.video_session_id)):
            if video_session.is_managed(provider):
                result["_video_actor"] = actor_id
            else:
                deliver_video(provider, body.video_session_id, result)
    if tasks := result.get("subquestions"):
        visible = {item["id"] for item in result["evidence"]}
        for task in tasks:
            if not set(task["evidence_ids"]) <= visible:
                task.update(status="insufficient_evidence", evidence_ids=[])
    for explanation in result.get("professional_explanations", []):
        explanation["subquestion_ids"] = [
            task["id"] for task in result.get("subquestions", [])
            if task["intent"] == "professional" and explanation["evidence_id"] in task["evidence_ids"]
        ]
    result["context"] = input_context.public(result)
    if result.get("status") == "needs_clinician" and role == "elder":
        record_safety_triage_event(
            db, elder_id, actor_id, "voice" if (body.speech or body.dialect_original) else "text", request.state.request_id
        )
    if not disconnected.is_set():
        session_trace.record(request, db, actor_id, elder_id, conversation_id, result)
    if role != "family" or not request.app.state.settings.companion_diagnostics:
        result.pop("agent_trace", None)
    return result


def today_summary(db, elder_id, role):
    elder = db.get(Elder, elder_id, populate_existing=True)
    entries = today_rows(db, elder, local_now(), shared_only=role == "family")
    labels = {"pending": "待完成", "in_progress": "进行中", "completed": "已完成",
              "cancelled": "已取消", "paused": "已暂停", "skipped": "已跳过", "failed": "未完成"}
    eligible = [row for row in entries if (row["active"] or row["status"] in {"completed", "skipped"})
                and not SENSITIVE.search(row["title"])]
    items = [{"id": row["plan_id"], "revision": row["plan_revision"], "title": row["title"],
              "at": row["at"].strftime("%H:%M"), "status": row["status"]} for row in eligible[:5]]
    lines = [f'{row["at"]} {row["title"]}（{labels.get(row["status"], "状态待确认")}）' for row in items]
    overview = "今天的照护安排：\n" + "\n".join(lines) if lines else "今天没有可显示的已确认照护安排。"
    return {"status": "read_only", "items": items, "more": len(eligible) > 5}, overview


def deliver_video(provider, session_id, result):
    try:
        cue = provider.deliver(session_id, result["answer"])
        result["video_delivery"] = "live" if video_session.is_live(provider) else "test_provider"
        if cue and 0 <= cue.start_ms < cue.end_ms <= video_session.VIDEO_TTL * 1000:
            result["video_cue"] = {"start_ms": cue.start_ms, "end_ms": cue.end_ms}
    except (OSError, TimeoutError):
        result["video_delivery"] = "unavailable"


def validate_turn(request, db, actor_id, elder_id, conversation_id, *, lock=True):
    if redis_call(request.app.state.cache.get, f"qihu:session:{request.state.sid}") != actor_id:
        raise unauthorized()
    current = db.scalar(select(User).where(User.id == actor_id, User.enabled.is_(True)).execution_options(populate_existing=True))
    if current is None:
        raise unauthorized()
    if current.role not in {"elder", "family"}:
        raise forbidden()
    elder_access(db, current, elder_id, write=True, self_write=True, lock_write=lock)
    conversation_access(db, current, elder_id, conversation_id)
    return current


def answer_turn(state: State, elder_id: str, conversation_id: str, body: TextTurn, request: Request, db: DB, actor_id, role,
                context):
    provider = request.app.state.companion_model
    local_first = request.app.state.settings.companion_local_first
    if local_first and body.allow_model:
        # Explicitly requested cloud is only used when available for this account.
        cloud = getattr(request.app.state, "companion_cloud_model", None)
        if cloud and cloud.permits(actor_id, elder_id):
            provider = cloud
    result = RESULT.copy()
    question, previous = state["question"], state["previous"]
    care_query, memory_query, followup = state["care_query"], state["memory_query"], state["followup"]
    personal, professional, missing = state.get("personal", []), state.get("professional", []), list(state["missing"])
    intents = state.get("professional_intents", [])
    evidence = personal + professional
    mode = "mixed" if memory_query and care_query else "personal" if memory_query else "professional"
    grounded = bool(memory_query or care_query)
    story_parts, character = (context.story() if not grounded and previous == "话题：虚构故事"
                              and COMPANION_CONTINUATION.fullmatch(question) else ([], ""))
    if not grounded and role == "elder" and not state.get("plan_notice"):
        if previous == "话题：虚构故事" and (new_character := story_character_change(question)):
            return result | {"status": "story_corrected", "answer": f"好，这个虚构故事的主角改成{new_character}。",
                             "model_status": "not_executed"}
        if STORY_PRONOUN.fullmatch(question) and not story_parts:
            return result | {"status": "bounded_reply", "answer": "您说的是哪个角色？可以说说名字，我再接着聊。",
                             "model_status": "not_executed"}
    if not grounded and STORY_CHARACTER_QUERY.search(question) and COMPANION_CONTINUATION.fullmatch(question):
        names = {character} if character else set(STORY_NAME.findall("。".join(story_parts)))
        detail = f"刚才的虚构故事里，那个角色叫{next(iter(names))}。" if len(names) == 1 else (
            "刚才的故事里，我没有找到能确认的人物名字。您指的是哪一位？"
        )
        return result | {"status": "bounded_reply", "answer": detail, "model_status": "not_executed"}
    permits = getattr(provider, "permits", None)
    requested = body.allow_model or local_first and getattr(provider, "local", False)
    allowed = requested and provider.configured and (permits is None or permits(actor_id, elder_id))
    structured = request.app.state.settings.llm_grounded_enabled
    if state.get("plan_notice") and not grounded:
        return result | {"status": "bounded_reply", "model_status": "not_executed"}
    if not grounded and TIME_ORIENTATION_QUERY.search(question):
        orientation_answer, orientation_meta = time_orientation_reply(local_now())
        return result | {
            "status": "bounded_reply",
            "answer": orientation_answer,
            "model_status": "not_executed",
            "orientation": orientation_meta,
        }
    if grounded and state.get("creative_tasks"):
        facts = evidence_reply(result, mode, evidence, missing, role, intents)
        creative_text = "。".join(state["creative_tasks"])
        created = answer_turn(
            state | {"question": creative_text, "previous": "", "followup": False, "care_query": "", "memory_query": "",
                     "personal": [], "professional": [], "professional_intents": [], "missing": [], "plan_notice": ""},
            elder_id, conversation_id, body, request, db, actor_id, role, context,
        )
        metadata = {key: created[key] for key in (
            "model_status", "model_error", "model_attempted", "model_attempt_source", "model_source", "model",
            "model_latency_ms", "model_usage", "model_attempts", "model_tokens_per_second",
        ) if key in created}
        return facts | metadata | {"answer": "\n\n".join(filter(None, (facts["answer"], created["answer"]))),
                                   "creative_generated": bool(created.get("generated"))}
    if getattr(provider, "local", False) and not state.get("plan_notice") and (notice := boundary_reply(question)):
        return result | {"status": "bounded_reply", "answer": notice, "model_status": "not_executed"}
    if grounded and (not evidence or not allowed or (permits is not None and not structured)):
        return evidence_reply(result, mode, evidence, missing, role, intents)
    if not allowed:
        return result | {"status": "model_unavailable", "model_status": "not_executed",
                         "model_error": "not_authorized" if provider.configured and not body.allow_model else "disabled",
                         "answer": companionship_reply(question)}

    current = validate_turn(request, db, actor_id, elder_id, conversation_id)
    permitted = personal_ids(db, current, elder_id, personal, model=True)
    outgoing = [item for item in evidence if (item["kind"] == "professional" or item["id"] in permitted)
                and not INJECTION.search(item["text"]) and not SENSITIVE.search(item["text"])]
    if grounded and not outgoing:
        return evidence_reply(result, mode, evidence, missing, role, intents)
    model_question = care_query if care_query and not memory_query else corrected_question(question)
    if mode == "personal" and permits is not None:
        model_question = "请根据已授权的个人记忆回答。"
    elif mode == "mixed" and permits is not None:
        # Send the already-separated, sanitized professional clause; never send the mixed personal question to the provider.
        model_question = care_query
        if any(item["kind"] == "personal" for item in outgoing):
            model_question += "；请补充与已授权个人记忆有关的回答。"
    elif mode == "mixed" and role == "family" and (not personal or len(permitted) != len(personal)):
        model_question = care_query
    previous_model_question = ""
    dialogue_options = {}
    if (getattr(provider, "local", False) and not grounded and COMPANION_CONTINUATION.fullmatch(question)
            and previous in {"话题：虚构故事", "话题：音乐", "话题：花草"}):
        previous_model_question = STORY_CONTEXT + "\n".join(story_parts) if story_parts else previous
    elif permits is None and followup and not grounded and not any(route(previous, body.topic)[:2]):
        previous_model_question = previous
    elif not grounded and isinstance(provider, OpenAICompatibleText) and not provider.local:
        previous_model_question = STORY_CONTEXT + "\n".join(story_parts) if story_parts else context.read(channel="chat")
        if INJECTION.search(previous_model_question) or SENSITIVE.search(previous_model_question):
            previous_model_question = ""
    if not grounded and local_first and isinstance(provider, OpenAICompatibleText) and provider.local:
        turns = context.dialogue()
        task = dialogue_story_mode(model_question, turns)
        preference = turns[-1]["user"] if turns else ""
        safe_turns = [entry for entry in turns if not any(
            INJECTION.search(entry[key]) or SENSITIVE.search(entry[key]) for key in ("user", "assistant")
        )]
        history = dialogue_window(safe_turns, model_question, task)
        persona_hint = ""
        if role == "elder" and not task:
            elder_row = db.get(Elder, elder_id, populate_existing=True)
            if elder_row is not None:
                persona_hint = persona_prompt(settings_for(elder_row).preferences)
        dialogue_options = {"history": history, "story_action": task,
                            "story_hint": "historical" if task == "start" and "历史故事" in preference else "",
                            "persona_hint": persona_hint}
        previous_model_question = ""
    if (INJECTION.search(model_question) or INJECTION.search(previous_model_question)
            or SENSITIVE.search(model_question) or SENSITIVE.search(previous_model_question)):
        return evidence_reply(result, mode, evidence, missing, role, intents) if grounded else result | {
            "status": "insufficient", "answer": "可以换一种问法。请说说您希望了解哪件事。",
        }
    db.rollback()
    if request.state.turn_disconnected.is_set():
        raise TurnCancelled()

    def before_dispatch():
        try:
            request.state.turn_stage = "model_inference"
            current_actor = validate_turn(request, db, actor_id, elder_id, conversation_id)
            if not permitted <= personal_ids(db, current_actor, elder_id, personal, model=True):
                raise TextModelUnavailable("memory_changed", attempted=False)
        finally:
            db.rollback()

    attempted = True
    if isinstance(provider, OpenAICompatibleText):
        if provider.queue:
            request.state.turn_stage = "model_queue"
        result["model_attempt_source"] = "local" if provider.local else "cloud"
        log.info("companion dispatch request=%s model=%s context=%s grounded=%s",
                 request.state.request_id, provider.model, bool(previous_model_question or dialogue_options.get("history")), grounded)
    try:
        output = provider.generate(model_question, [
            {"id": item["id"], "text": item["text"], "kind": item["kind"],
             **({"supported_excerpts": item["supported_excerpts"]} if "supported_excerpts" in item else {})}
            for item in outgoing
        ], role=role, previous_question=previous_model_question, grounded=grounded and structured,
            actor_id=actor_id, elder_id=elder_id, cancelled=request.state.turn_disconnected,
            before_dispatch=before_dispatch, **dialogue_options)
    except TextModelUnavailable as exc:
        failure = {"model_error": exc.reason}
        if exc.dialogue:
            result["model_dialogue"] = exc.dialogue
        if exc.usage:
            result["model_usage"] = exc.usage
        log.info("companion result request=%s outcome=%s http_attempted=%s",
                 request.state.request_id, exc.reason, exc.attempted)
        attempted = exc.attempted
        output = None
    else:
        failure = {}
    result = result | {"model_status": ("failed" if attempted else "not_executed") if failure else "executed"}
    if request.state.turn_disconnected.is_set():
        raise TurnCancelled()
    current = validate_turn(request, db, actor_id, elder_id, conversation_id)
    if isinstance(output, ModelOutput):
        answer = output.answer
        request.state.model_timing = dict(output.timings or {})
        if rate := request.state.model_timing.pop("decode_tokens_per_s", None):
            result["model_tokens_per_second"] = rate
        result |= {"model": output.model, "model_latency_ms": output.latency_ms}
        if isinstance(provider, OpenAICompatibleText):
            result["model_source"] = "local" if provider.local else "cloud"
        if output.usage:
            result["model_usage"] = output.usage
        if output.dialogue:
            result["model_dialogue"] = output.dialogue
        result["model_attempts"] = output.attempts
    else:
        answer = output
        if failure:
            result["model_attempted"] = attempted
    if grounded:
        if len(personal_ids(db, current, elder_id, personal)) != len(personal) or not permitted <= personal_ids(
            db, current, elder_id, personal, model=True,
        ):
            if professional:
                return evidence_reply(result, "professional", professional,
                                      [*missing, "记忆或分享权限已变更，请重新查询。"], role, intents)
            return result | {"status": "memory_changed", "answer": "记忆或分享权限已变更，请重新查询。"}
        if failure:
            return evidence_reply(result | failure, mode, evidence, missing, current.role, intents)
        if structured:
            verify_started = perf_counter()
            checked = checked_claims(answer, outgoing, intents, role=role, include_quote=True)
            request.state.model_timing = getattr(request.state, "model_timing", {}) | {
                "output_check": (perf_counter() - verify_started) * 1000,
            }
            if not checked:
                return evidence_reply(result | {"model_error": "citation_rejected"}, mode, evidence, missing, role, intents)
            claims, ids = checked
            if any(not set(keys).intersection(ids) and set(keys) <= permitted
                   for keys in state.get("memory_evidence", {}).values()):
                return evidence_reply(result | {"model_error": "citation_rejected"}, mode, evidence, missing, role, intents)
            selected = [item for item in evidence if item["id"] in ids]
            local_only = [item for item in evidence if item["kind"] == "personal" and item["id"] not in permitted]
            if local_only:
                missing.append("其余仅获准显示的记忆见下方来源。")
            # The local model selects evidence; displayed claim wording comes from the server.
            reply = evidence_reply(result | {"generated": not getattr(provider, "local", False)},
                                   mode + "_llm", selected + local_only, missing, role, intents)
            if not ids <= {item["id"] for item in reply["evidence"]}:
                return evidence_reply(result | {"model_error": "citation_rejected"}, mode, evidence, missing, role, intents)
            passages, explanations = [], []
            sources = {item["id"]: item for item in selected}
            for claim in claims:
                source = sources[claim["evidence_id"]]
                if source["kind"] == "professional":
                    passage, reviewed = professional_passage(source, claim["quote"])
                    passages.append(passage)
                    explanations.extend(reviewed)
                else:
                    passages.append(claim["text"])
            notes = missing or (["部分专业问题缺少足够证据。"] if reply["status"] == "partial" else [])
            return reply | {"answer": "\n".join(dict.fromkeys([*passages, *notes])),
                            "professional_explanations": explanations,
                            "citation_status": "verified", "citation_ids": [item["id"] for item in selected],
                            "cited_claims": claims}
        ids = {item["id"] for item in outgoing}
        if not isinstance(answer, list) or not all(isinstance(item, str) and item in ids for item in answer):
            return evidence_reply(result | {"model_error": "invalid_output", "model_status": "failed"}, mode, evidence, missing, current.role, intents)
        selected = [item for item in evidence if item["id"] in set(answer) or item["id"] not in ids]
        for kind, label in (("professional", "专业资料"), ("personal", "个人记忆")):
            if any(item["kind"] == kind for item in evidence) and not any(item["kind"] == kind for item in selected):
                missing.append(f"{label}中没有选出能直接回答的证据。")
        return evidence_reply(result, mode + "_llm", selected, missing, current.role, intents)
    if failure:
        return result | failure | {"status": "model_error",
                                   "answer": unavailable_companionship(question, failure["model_error"])}
    if not isinstance(answer, str) or not answer.strip() or INJECTION.search(answer):
        return result | {"status": "model_error", "model_error": "invalid_output", "answer": "这次没有可显示的回复，请换一种问法。"}
    if SONG_REQUEST.search(question):
        original = bool(ORIGINAL_SONG.search(question))
        delivered = answer.startswith("原创短歌") if original else (
            "《" in answer and "》" in answer and "原创" not in answer
        )
        if not delivered:
            return result | {"status": "model_error", "model_error": "song_not_delivered",
                             "answer": unavailable_companionship(question, "song_not_delivered")}
    if getattr(provider, "local", False):
        verify_started = perf_counter()
        task = dialogue_options.get("story_action")
        if role == "elder" and not story_parts:
            answer = respectful_address(answer)
        unsafe_story = bool(story_parts and not reusable_fiction(answer))
        repeated_story = bool(story_parts and repeated_story_passage(answer, story_parts))
        if story_parts and not unsafe_story and not repeated_story:
            answer = new_story_passage(answer, story_parts)
        history_story = [entry["assistant"] for entry in dialogue_options.get("history", ())]
        rejection = ("story_not_delivered" if task and not delivers_story(answer, continuation=task == "continue") else
                     "repeated_reply" if task == "continue" and repeated_story_passage(answer, history_story) else
                     "unsupported_fiction" if unsafe_story else
                     "repeated_reply" if story_parts and (repeated_story or not answer) else
                     "unsupported_detail" if not task and not story_parts and unsupported_details(model_question, answer) else
                     "unsupported_companionship" if unsupported_companionship(model_question, answer) else
                     "repeated_reply" if context.repeated_reply(compact(answer)) else "")
        request.state.model_timing = getattr(request.state, "model_timing", {}) | {
            "output_check": (perf_counter() - verify_started) * 1000,
        }
        if rejection:
            log.warning(
                "companion quality_rejected request=%s model=%s reason=%s latency_ms=%s",
                request.state.request_id,
                result.get("model", "local"),
                rejection,
                result.get("model_latency_ms"),
            )
            fallback = {
                "话题：虚构故事": "我们可以接着聊刚才的故事。您想听故事怎么往下讲？",
                "话题：音乐": "我们就接着聊音乐。您想聊哪一首曲子？",
                "话题：花草": "我们可以接着聊花草。您想聊哪一种？",
            }.get(previous if story_parts else previous_model_question) or unavailable_companionship(
                "讲个故事" if task else question, rejection,
            )
            return result | {"status": "model_error", "model_error": rejection,
                             "answer": fallback}
    return result | {"mode": "llm", "answer": answer, "generated": True}


def personal_ids(db, user, elder_id, records, *, model=False, lock=False):
    if not records:
        return set()
    expected = {item["id"]: item["revision"] for item in records}
    statement = select(MemoryFact.id, MemoryFact.revision).where(
        MemoryFact.elder_id == elder_id, MemoryFact.id.in_(expected), MemoryFact.status == "confirmed",
        fact_scope(user, model=model),
    )
    rows = db.execute(statement.with_for_update() if lock else statement)
    return {key for key, revision in rows if expected[key] == revision}


def evidence_reply(result, mode, evidence, missing, role, intents):
    limit = 1 if role == "elder" else 3
    personal = [row for row in evidence if row["kind"] == "personal"]
    professional = [row for row in evidence if row["kind"] == "professional"]
    required = {key for intent in intents for key in intent["evidence_ids"]}
    selected = personal + ([row for row in professional if row["id"] in required] if required else professional[:limit])
    visible = {row["id"] for row in selected}
    bindings = []
    for intent in intents:
        ids = [key for key in intent["evidence_ids"] if key in visible]
        supported = bool(ids) and len(ids) == len(intent["evidence_ids"])
        bindings.append(intent | {"evidence_ids": ids, "evidence_status": "supported" if supported else "missing_evidence"})
    if any(item["evidence_status"] == "missing_evidence" for item in bindings) and not missing:
        missing = ["部分专业问题缺少足够证据。"]
    passages, explanations = [], []
    for row in selected:
        if row["kind"] == "professional":
            passage, reviewed = professional_passage(row)
            passages.append(passage)
            explanations.extend(reviewed)
        elif role == "elder" and (excerpt := row["text"].strip()):
            passages.append(elder_memory_reply(excerpt))
    if not passages:
        passages.append("以下是与本次问题相关的核实资料。" if selected else "目前没有足够依据。")
    answer = "\n\n".join(dict.fromkeys([*passages, *missing]))
    return result | {
        "mode": mode, "status": "partial" if selected and missing else "ok" if selected else "insufficient",
        "evidence_status": ("partial" if missing else "supported") if selected else "insufficient_evidence",
        "professional_intents": bindings,
        "professional_explanations": explanations,
        "evidence": selected, "answer": answer,
    }
