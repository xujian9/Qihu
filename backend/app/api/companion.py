from asyncio import CancelledError, create_task
from contextlib import suppress
from threading import Event
from time import perf_counter

from fastapi import APIRouter, Request, Response
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.agents.care_graph import RESULT, State, Tools, run_graph, safety
from app.api.knowledge import QueryBody, execute
from app.api.memory import conversation_access
from app.core.errors import Problem, forbidden
from app.dependencies.security import COOKIE, DB, Actor, rate_limit, redis_call, unauthorized
from app.models.entities import ConversationMessage, Elder, MemoryCandidate, MemoryFact, User
from app.rag.query_work import TurnCancelled
from app.repositories.ownership import audit, elder_access
from app.schemas.contracts import TextTurn
from app.services import video_session
from app.services.care_explanation import professional_passage
from app.services.care_planning import local_now, today_rows
from app.services.companion_context import TurnContext
from app.services.companion_fallback import HEALTH_FOLLOWUP, companionship_reply
from app.services.companion_preferences import Cue, settings_for, style_reply
from app.services.companion_quality import (
    STORY_ACTION,
    STORY_CHARACTER_QUERY,
    STORY_CONTEXT,
    STORY_NAME,
    boundary_reply,
    compact,
    new_story_passage,
    repeated_story_passage,
    reusable_fiction,
    unsupported_companionship,
    unsupported_details,
)
from app.services.companion_routing import COMPANION_CONTINUATION, PRONOUN_NAME, corrected_question, is_followup, route
from app.services.companion_text import ModelOutput, TextModelUnavailable
from app.services.grounded_reply import INJECTION, checked_claims, elder_memory_reply
from app.services.multimodal_context import TurnInput
from app.services.personal_memory import SENSITIVE, fact_scope, lookup, public_memory

router = APIRouter(prefix="/elders/{elder_id}/conversations", tags=["文字陪伴"])


@router.post("/{conversation_id}/turns")
async def turn(elder_id: str, conversation_id: str, body: TextTurn, request: Request, response: Response, db: DB, user: Actor):
    started = perf_counter()
    disconnected = Event()
    request.state.turn_disconnected = disconnected

    async def watch():
        while (await request.receive())["type"] != "http.disconnect":
            pass
        disconnected.set()

    watcher = create_task(watch())
    try:
        result = await run_in_threadpool(execute_turn, elder_id, conversation_id, body, request, db, user, disconnected)
        actor_id = result.pop("_video_actor", None)
        if actor_id and not disconnected.is_set():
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
        response.headers["Server-Timing"] = ", ".join(f"{name};dur={value:.2f}" for name, value in timing.items())
        return result
    except TurnCancelled:
        return Response(status_code=499)
    except CancelledError:
        disconnected.set()
        raise
    finally:
        watcher.cancel()
        with suppress(CancelledError):
            await watcher


@router.get("/model-status")
def model_status(elder_id: str, request: Request, db: DB, user: Actor):
    elder_access(db, user, elder_id, write=True, self_write=True)
    provider = request.app.state.companion_model
    permits = getattr(provider, "permits", None)
    enabled = bool(provider.configured and (permits is None or permits(user.id, elder_id)))
    return {"enabled": enabled, "grounded_enabled": enabled and request.app.state.settings.llm_grounded_enabled}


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
    try:
        with context.single_turn():
            return run_turn(elder_id, conversation_id, body, request, db, user, disconnected, context, role, actor_id)
    except Problem as problem:
        if problem.code != "turn_in_progress" or disconnected.is_set():
            raise
        reply = safety({"question": body.text, "previous": "", "dialect_original": body.dialect_original or ""}).get("reply")
        if reply and reply["status"] == "needs_clinician":
            return reply | {"model_status": "not_executed"}
        raise


def run_turn(elder_id, conversation_id, body, request, db, user, disconnected, context, role, actor_id):
    if disconnected.is_set():
        raise TurnCancelled()
    previous = body.previous_question
    asr = body.speech.model_dump() if body.speech else (
        {"original": body.dialect_original, "language": "zh-HK", "confirmed": True, "source": "unspecified",
         "confirmation_origin": "legacy_submission"}
        if body.dialect_original else None
    )
    if body.speech:
        asr["confirmation_origin"] = "client_confirmation" if asr["confirmed"] else "pending"
    input_context = TurnInput(request.state.request_id, request.state.sid, actor_id, elder_id, body.text,
                              conversation_id=conversation_id, modality="speech" if asr else "text", asr=asr)
    followup = is_followup(body.text, "available")
    verified_previous = context.read() if not body.propose_memory and (
        followup or HEALTH_FOLLOWUP.fullmatch(body.text) or COMPANION_CONTINUATION.fullmatch(body.text)
        or PRONOUN_NAME.fullmatch(body.text)
    ) else ""
    if COMPANION_CONTINUATION.fullmatch(body.text):
        previous = verified_previous
    if followup and (not previous or is_followup(previous, "available") or not any(route(previous, body.topic)[:2])):
        previous = verified_previous
    if not body.propose_memory:
        db.rollback()

    def recall(query, categories):
        try:
            current = validate_turn(request, db, actor_id, elder_id, conversation_id)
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
    if not body.propose_memory:
        records = [item for item in result["evidence"] if item["kind"] == "personal"]
        # A new snapshot inside the elder lock covers revocations committed during generation.
        db.rollback()
        pending_plan = result.get("plan_context", {}).get("status") == "read_pending"
        current = validate_turn(request, db, actor_id, elder_id, conversation_id, lock=bool(records or pending_plan))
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
        if pending_plan:
            plan_started = perf_counter()
            elder = db.get(Elder, elder_id, populate_existing=True)
            entries = today_rows(db, elder, local_now(), shared_only=role == "family")
            labels = {"pending": "待完成", "in_progress": "进行中", "completed": "已完成",
                      "cancelled": "已取消", "paused": "已暂停", "skipped": "已跳过", "failed": "未完成"}
            eligible = [row for row in entries if (row["active"] or row["status"] in {"completed", "skipped"})
                        and not SENSITIVE.search(row["title"])]
            items = [{"id": row["plan_id"], "revision": row["plan_revision"], "title": row["title"],
                      "at": row["at"].strftime("%H:%M"), "status": row["status"]} for row in eligible[:5]]
            plan = {"status": "read_only", "items": items, "more": len(eligible) > 5,
                    "confirmation_required": any(item["status"] == "confirmation_required" for item in result["subquestions"])}
            lines = [f'{row["at"]} {row["title"]}（{labels.get(row["status"], "状态待确认")}）' for row in items]
            overview = "今天的照护安排：\n" + "\n".join(lines) if lines else "今天没有可显示的已确认照护安排。"
            base_answer = result["answer"]
            result.update(answer="\n\n".join(filter(None, (base_answer, overview))), plan_context=plan)
            result["video_delivery"] = "screen_only"
            for step in result["agent_trace"]["steps"]:
                if step["tool"] == "read_today":
                    step.update(status="read_only", evidence_count=len(items),
                                elapsed_ms=round((perf_counter() - plan_started) * 1000, 2))
        tools.check()
        context.save(anchor)
        story_turn = anchor == "话题：虚构故事" and (
            STORY_ACTION.search(corrected_question(body.text)) or COMPANION_CONTINUATION.fullmatch(body.text)
        )
        if (story_turn and getattr(request.app.state.companion_model, "local", False)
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
    if role != "family" or not request.app.state.settings.companion_diagnostics:
        result.pop("agent_trace", None)
    return result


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
    result = RESULT.copy()
    question, previous = state["question"], state["previous"]
    care_query, memory_query, followup = state["care_query"], state["memory_query"], state["followup"]
    personal, professional, missing = state.get("personal", []), state.get("professional", []), list(state["missing"])
    intents = state.get("professional_intents", [])
    evidence = personal + professional
    mode = "mixed" if memory_query and care_query else "personal" if memory_query else "professional"
    grounded = bool(memory_query or care_query)
    story_parts, character = (context.story() if not grounded and role == "elder" and previous == "话题：虚构故事"
                              and COMPANION_CONTINUATION.fullmatch(question) else ([], ""))
    if not grounded and STORY_CHARACTER_QUERY.search(question) and COMPANION_CONTINUATION.fullmatch(question):
        names = {character} if character else set(STORY_NAME.findall("。".join(story_parts)))
        detail = f"刚才的虚构故事里，那个角色叫{next(iter(names))}。" if len(names) == 1 else (
            "刚才的故事里，我没有找到能确认的人物名字。您指的是哪一位？"
        )
        return result | {"status": "bounded_reply", "answer": detail, "model_status": "not_executed"}
    permits = getattr(provider, "permits", None)
    allowed = body.allow_model and provider.configured and (permits is None or permits(actor_id, elder_id))
    structured = request.app.state.settings.llm_grounded_enabled
    if state.get("plan_notice") and not grounded:
        return result | {"status": "bounded_reply", "model_status": "not_executed"}
    if getattr(provider, "local", False) and not state.get("plan_notice") and (notice := boundary_reply(question)):
        return result | {"status": "bounded_reply", "answer": notice, "model_status": "not_executed"}
    if grounded and (not evidence or not allowed or (permits is not None and not structured)):
        return evidence_reply(result, mode, evidence, missing, role, intents)
    if not allowed:
        return result | {"status": "model_unavailable", "answer": companionship_reply(question)}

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
    if (getattr(provider, "local", False) and not grounded and COMPANION_CONTINUATION.fullmatch(question)
            and previous in {"话题：虚构故事", "话题：音乐", "话题：花草"}):
        previous_model_question = STORY_CONTEXT + "\n".join(story_parts) if story_parts else previous
    elif permits is None and followup and not grounded and not any(route(previous, body.topic)[:2]):
        previous_model_question = previous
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
            current_actor = validate_turn(request, db, actor_id, elder_id, conversation_id)
            if not permitted <= personal_ids(db, current_actor, elder_id, personal, model=True):
                raise TextModelUnavailable("memory_changed", attempted=False)
        finally:
            db.rollback()

    attempted = True
    try:
        output = provider.generate(model_question, [
            {"id": item["id"], "text": item["text"], "kind": item["kind"],
             **({"supported_excerpts": item["supported_excerpts"]} if "supported_excerpts" in item else {})}
            for item in outgoing
        ], role=role, previous_question=previous_model_question, grounded=grounded and structured,
            actor_id=actor_id, elder_id=elder_id, cancelled=request.state.turn_disconnected,
            before_dispatch=before_dispatch)
    except TextModelUnavailable as exc:
        failure = {"model_error": exc.reason}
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
        result |= {"model": output.model, "model_latency_ms": output.latency_ms}
        if output.usage:
            result["model_usage"] = output.usage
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
        return result | failure | {"status": "model_error", "answer": companionship_reply(question)}
    if not isinstance(answer, str) or not answer.strip() or INJECTION.search(answer):
        return result | {"status": "model_error", "model_error": "invalid_output", "answer": "这次没有可显示的回复，请换一种问法。"}
    if getattr(provider, "local", False):
        verify_started = perf_counter()
        unsafe_story = bool(story_parts and not reusable_fiction(answer))
        repeated_story = bool(story_parts and repeated_story_passage(answer, story_parts))
        if story_parts and not unsafe_story and not repeated_story:
            answer = new_story_passage(answer, story_parts)
        rejection = ("unsupported_fiction" if unsafe_story else
                     "repeated_reply" if story_parts and (repeated_story or not answer) else
                     "unsupported_detail" if not story_parts and unsupported_details(model_question, answer) else
                     "unsupported_companionship" if unsupported_companionship(model_question, answer) else
                     "repeated_reply" if context.repeated_reply(compact(answer)) else "")
        request.state.model_timing = getattr(request.state, "model_timing", {}) | {
            "output_check": (perf_counter() - verify_started) * 1000,
        }
        if rejection:
            fallback = {
                "话题：虚构故事": "我们可以接着聊刚才的故事。您想听故事怎么往下讲？",
                "话题：音乐": "我们就接着聊音乐。您想聊哪一首曲子？",
                "话题：花草": "我们可以接着聊花草。您想聊哪一种？",
            }.get(previous if story_parts else previous_model_question, "我在这里陪您。您可以慢慢说，也可以安静坐一会儿。")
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
