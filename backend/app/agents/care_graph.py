import logging
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from hashlib import sha256
from operator import add
from threading import BoundedSemaphore, Event
from time import monotonic, perf_counter
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context

from app.agents.contracts import IntentRouter
from app.core.errors import Problem
from app.rag.citation_rules import query_relations
from app.rag.query_work import QueryWork, TurnCancelled, active_work
from app.rag.unified import planned_parts, preflight
from app.services.companion_fallback import (
    COLLOQUIAL_BREATHING,
    HEADACHE_CONTEXT,
    HEALTH_CONTEXT,
    wellbeing_check,
    wellbeing_followup,
)
from app.services.companion_quality import PLAN_COMMAND, STORY_CHARACTER_QUERY, boundary_reply, creative_story_request
from app.services.companion_routing import (
    COMPANION_CONTINUATION,
    FOCUSED_FOLLOWUP,
    PRIVATE_QUESTION,
    PRONOUN_NAME,
    QUESTION_CUE,
    SIDE_TASK,
    TASK_SEPARATOR,
    care_tasks,
    corrected_question,
    is_followup,
    ordinary_topic,
    resolve_memory_reference,
    route,
    story_character_change,
)
from app.services.dialect_asr import transcript_warning
from app.services.dialect_text import (
    CONTACT_REQUEST,
    UNCLEAR_HELP,
    UNCLEAR_HELP_REPLY,
    dialect_safety,
    normalize_cantonese,
)
from app.services.grounded_reply import sentences
from app.services.intent_shadow import IntentInput, IntentLabel
from app.services.multimodal_context import TurnInput
from app.services.personal_memory import OPEN_PREFERENCE_QUERY, SENSITIVE, extract, memory_intent

log = logging.getLogger("uvicorn.error")
CARE_TIMEOUT_SECONDS = 15
CARE_WORKERS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="care-rag")
CARE_SLOTS = BoundedSemaphore(4)
CARE_PENDING = BoundedSemaphore(8)
GRAPH_VERSION = "p10.6"
rule_based_intent_router: IntentRouter = route
RESULT = {"status": "ok", "mode": "system", "answer": "", "candidate": None, "evidence": []}
UNSUPPORTED_ADVICE = re.compile(
    r"(?:建议|应该|请|务必|可以|直接|自行).{0,12}(?:停药|换药|加量|减量|加药|确诊)"
    r"|不用.{0,6}(?:就医|叫救护车|打急救电话)|(?:给|让).{0,12}(?:服用|吃).{0,16}\d+\s*(?:mg|毫克|片)"
    r"|\b(?:stop|double|increase|decrease)\s+(?:the |your |their )?(?:medication|dose)\b",
    re.I,
)
TODAY_QUERY = re.compile(r"(?:今天|今日).{0,10}(?:安排|计划|有什么活动|做什么活动)")


class Step(TypedDict):
    agent: str
    tool: str
    status: str
    elapsed_ms: float
    evidence_count: int


class State(TypedDict, total=False):
    input: TurnInput
    today_query: str
    question: str
    dialect_original: str
    previous: str
    verified_previous: str
    role: str
    topic: str
    remember: bool
    image_turn: bool
    steps: Annotated[list[Step], add]
    reply: dict
    memory_query: str
    care_query: str
    followup: bool
    plan_notice: str
    companionship_notice: str
    social_tasks: list[str]
    creative_tasks: list[str]
    clarification_tasks: list[str]
    plan_tasks: list[str]
    memory_evidence: dict[str, list[str]]
    context_anchor: str
    personal: list[dict]
    professional: list[dict]
    professional_intents: list[dict]
    missing: Annotated[list[str], add]


@dataclass(frozen=True)
class Tools:
    recall: Callable[[str, tuple[str, ...]], list[dict]]
    propose: Callable[[tuple[str, str, str]], dict]
    retrieve: Callable[[str], dict]
    reply: Callable[[State], dict]
    disconnected: Event
    observe_intents: Callable[[IntentInput, tuple[IntentLabel, ...]], None] | None = None
    describe_image: Callable[[], dict] | None = None
    read_today: bool = False

    def check(self):
        if self.disconnected.is_set():
            raise TurnCancelled()


def step(agent, tool, status, start, count=0):
    return [{"agent": agent, "tool": tool, "status": status,
             "elapsed_ms": round((perf_counter() - start) * 1000, 2), "evidence_count": count}]


def task_record(kind, query, status, retrieval, evidence_ids=()):
    canonical = "".join(char for char in query.casefold() if char.isalnum())
    key = sha256(canonical.encode()).hexdigest()[:16]
    agent = {"professional": "care", "clarification": "companion", "plan": "care_plan"}.get(kind, kind)
    return {"id": f"{kind}-{key}", "intent": kind, "agent": agent, "status": status,
            "retrieval": retrieval, "evidence_ids": list(evidence_ids)}


def subquestion_results(state):
    reply = state["reply"]
    if reply["status"] == "needs_clinician":
        return [task_record("safety", state["question"], "safety_refused", "blocked")]
    blocked = state["steps"] and state["steps"][0]["status"] == "blocked"
    if blocked or reply["status"] in {"clarify_symptoms", "clarify_transcript", "private_content", "contact_family"}:
        refused = reply["status"] == "private_content" or bool(blocked and reply["status"] != "contact_family")
        return [task_record("safety", state["question"], "safety_refused" if refused else "needs_clarification", "blocked")]
    if reply["status"] == "candidate_pending":
        return [task_record("memory", state["question"], "confirmation_required", "not_needed")]
    tasks = []
    for item in reply.get("professional_intents", []):
        ids = item["evidence_ids"]
        tasks.append(task_record("professional", item.get("query", item["id"]),
                                 "direct_answer" if ids and item.get("support_level") == "direct" else
                                 "reference_only" if ids else "insufficient_evidence",
                                 item.get("retrieval", "complete"), ids))
    if not tasks and state.get("care_query"):
        for part in planned_parts(state["care_query"]):
            tasks.append(task_record("professional", part, "needs_clarification" if "不含个人资料" in part
                                     else "insufficient_evidence", "unavailable"))
    if query := state.get("memory_query"):
        personal = {item["id"] for item in reply["evidence"] if item["kind"] == "personal"}
        failed = any(step["tool"] == "anima_recall" and step["status"] in {"unavailable", "timeout"}
                     for step in state["steps"])
        for part in dict.fromkeys(query.split("；")):
            ids = [key for key in state.get("memory_evidence", {}).get(part, []) if key in personal]
            tasks.append(task_record("memory", part, "direct_answer" if ids else "insufficient_evidence",
                                     "unavailable" if failed and not ids else "complete", ids))
    tasks.extend(task_record("plan", part, "confirmation_required", "not_needed") for part in state.get("plan_tasks", []))
    if state.get("today_query") and (plan := reply.get("plan_context")):
        tasks.append(task_record("plan", state["today_query"], "direct_answer" if plan["status"] != "unavailable"
                                 else "insufficient_evidence", "complete" if plan["status"] != "unavailable" else "unavailable"))
    tasks.extend(task_record("clarification", part, "needs_clarification", "not_needed")
                 for part in state.get("clarification_tasks", []))
    social = state.get("social_tasks") or ([state["question"]] if not tasks and not state.get("remember") else [])
    social_status = "fallback" if reply["status"] in {"model_unavailable", "model_error"} else "direct_answer"
    tasks.extend(task_record("companion", part, social_status, "not_needed") for part in social)
    return list({item["id"]: item for item in tasks}.values())


def safety(state: State):
    start = perf_counter()
    question, previous = state["question"], state["previous"]
    previous = "" if SENSITIVE.search(previous) or PRIVATE_QUESTION.search(previous) else previous
    turn_input = state.get("input")
    asr_original = turn_input.asr["original"] if turn_input and turn_input.asr else ""
    original = state.get("dialect_original", "")
    from_dialect = normalize_cantonese(original) if original else ""
    cantonese_text = normalize_cantonese(question)
    normalized = COLLOQUIAL_BREATHING.sub("呼吸困难", cantonese_text)
    if notice := (dialect_safety(original) if original else "") or dialect_safety(question):
        return {"reply": RESULT | {"answer": notice, "mode": "professional", "status": "needs_clinician"},
                "steps": step("safety", "dialect_risk_preflight", "blocked", start)}
    for value in dict.fromkeys((original, from_dialect, normalized,
                                COLLOQUIAL_BREATHING.sub("呼吸困难", asr_original),
                                previous if is_followup(question, previous) else "")):
        if value and (gate := preflight(value, "all", None, None, ())):
            return {"reply": RESULT | {"answer": gate[1], "mode": "professional", "status": gate[0]},
                    "steps": step("safety", "p2_risk_preflight", "blocked", start)}
    guidance = wellbeing_check(question)
    continuation = "" if guidance else wellbeing_followup(question, state.get("verified_previous", ""))
    if any(PRIVATE_QUESTION.search(value) for value in (question, original, from_dialect)):
        reply = {"status": "insufficient", "answer": "仅可查看本人会话和明确分享的记忆。"}
    elif original and any(CONTACT_REQUEST.search(value) for value in (original, question)) and not any(
        SENSITIVE.search(re.sub(r"打[電电][話话]", "", value)) for value in (original, question)
    ):
        return {"reply": RESULT | {"status": "contact_family",
                                    "answer": "请点「联系家人」并选您要联系的人。如果现在有危险，请直接联系当地急救。"},
                "steps": step("safety", "dialect_contact", "clarify", start)}
    elif any(SENSITIVE.search(value) for value in (question, asr_original, original, from_dialect)):
        reply = {"status": "private_content", "answer": "这句话可能包含敏感资料，本次未保存或发送。"}
    elif original and any(UNCLEAR_HELP.search(value) for value in (original, question)):
        return {"reply": RESULT | {"status": "clarify_symptoms", "answer": UNCLEAR_HELP_REPLY},
                "context_anchor": HEALTH_CONTEXT,
                "steps": step("safety", "dialect_clarification", "clarify", start)}
    elif guidance or continuation:
        anchor = HEADACHE_CONTEXT if "头有点疼" in guidance or continuation and state.get("verified_previous") == HEADACHE_CONTEXT else HEALTH_CONTEXT
        return {"reply": RESULT | {"status": "clarify_symptoms", "answer": guidance or continuation},
                "context_anchor": anchor,
                "steps": step("safety", "wellbeing_check", "clarify", start)}
    elif original and question == from_dialect and transcript_warning(original, {}):
        return {"reply": RESULT | {"status": "clarify_transcript",
                                    "answer": "刚才的话没听清。您可以重新说一遍，或打字告诉我。如果需要帮助，请直接联系家人。"},
                "steps": step("safety", "dialect_transcript", "clarify", start)}
    elif turn_input and turn_input.asr and not turn_input.asr["confirmed"]:
        return {"reply": RESULT | {"status": "clarify_transcript", "answer": "请先核对识别出的文字，再确认发送。"},
                "steps": step("safety", "transcript_confirmation", "clarify", start)}
    else:
        return {"previous": previous, "steps": step("safety", "p2_risk_preflight", "clear", start)}
    return {"reply": RESULT | reply, "steps": step("safety", "privacy_filter", "blocked", start)}


def classify(state: State, runtime: Runtime[Tools]):
    question = corrected_question(state["question"])
    keep_context = question == state["question"]
    previous = state["previous"] if keep_context else ""
    if state.get("dialect_original"):
        question = normalize_cantonese(question)
    tasks = list(dict.fromkeys(part.strip() for part in TASK_SEPARATOR.split(question) if part.strip()))
    plans = [part for part in tasks if PLAN_COMMAND.search(part)]
    today = [part for part in tasks if part not in plans and TODAY_QUERY.search(part)]
    social = [part for part in tasks if part not in plans and SIDE_TASK.search(part)]
    combined = bool(plans or today) or bool(social and len(social) < len(tasks))
    routed = "；".join(part for part in tasks if part not in plans and part not in social and part not in today) if combined else question
    routed = resolve_memory_reference(routed, state.get("verified_previous", "") if keep_context else "")
    care, memory, followup = rule_based_intent_router(routed, state["topic"], previous)
    creative = [part for part in tasks if creative_story_request(part)] if care or memory else []
    if STORY_CHARACTER_QUERY.search(question) and COMPANION_CONTINUATION.fullmatch(question):
        # Fictional characters are resolved solely from the transient story, never personal facts.
        care, memory, followup = "", "", False
    if care:
        care = care_tasks(previous if followup else routed, care) if not FOCUSED_FOLLOWUP.fullmatch(question) else care
    unclear_reference = PRONOUN_NAME.fullmatch(routed)
    clarify = [routed] if unclear_reference else []
    if unclear_reference:
        memory = ""
    if (care or memory or plans) and len(tasks) > 1:
        for part in tasks:
            if (part not in plans and part not in today and part not in social and part not in creative and QUESTION_CUE.search(part)
                    and not is_followup(part, previous) and not any(route(part, "companion")[:2])):
                clarify.append(part)
    observer = runtime.context.observe_intents
    if observer and not state["remember"] and len(state["question"]) <= 300 and not SENSITIVE.search(state["question"]):
        runtime.context.check()
        labels: list[IntentLabel] = []
        if memory:
            labels.append("family_memory")
        if care:
            labels.append("care_info")
        if plans or today:
            labels.append("care_plan")
        if clarify:
            labels.append("unknown")
        if social:
            labels.append("companion")
        observer(IntentInput(text=state["question"], role=state["role"], has_followup_context=followup,
                             locale="yue-HK" if state.get("dialect_original") else "zh-CN"),
                 tuple(labels or ["companion"]))
    anchor = routed if care or memory else ""
    if followup:
        if FOCUSED_FOLLOWUP.fullmatch(state["question"]):
            anchor = care or memory
        elif not any(route(state["question"], state["topic"])[:2]):
            anchor = previous if anchor else ""
    if not anchor and not plans and not state["remember"]:
        if state["previous"] == "话题：虚构故事" and story_character_change(question):
            anchor = state["previous"]
        elif COMPANION_CONTINUATION.fullmatch(question) and previous.startswith("话题："):
            anchor = previous
        elif topic := ordinary_topic(question):
            anchor = "话题：" + topic
    return {"care_query": care, "memory_query": memory, "followup": followup, "context_anchor": anchor,
            "today_query": "；".join(today),
            "plan_tasks": plans, "social_tasks": list(dict.fromkeys([*(social if combined else []), *creative])),
            "creative_tasks": creative, "clarification_tasks": clarify,
            "plan_notice": boundary_reply(plans[0]) if plans else "",
            "companionship_notice": "我在这里陪您，可以慢慢说。" if combined and social else "",
            "missing": (["您说的是哪位家人？可以直接告诉我。"] if unclear_reference else
                        ["还有一项我没听明白。您能单独说一下那件事吗？"] if clarify else [])}


def memory_agent(state: State, runtime: Runtime[Tools]):
    runtime.context.check()
    start = perf_counter()
    if state["remember"]:
        proposal = extract(state["question"], state["role"])
        reply = runtime.context.propose(proposal) if proposal else {
            "status": "no_candidate", "answer": "这句话没有形成记忆。可以试着只说一件确定的事。",
        }
        return {"reply": RESULT | reply, "steps": step("memory", "p3_candidate", reply["status"], start)}
    entries, bindings, missing = {}, {}, []
    outcome = "ok"
    parts = list(dict.fromkeys(state["memory_query"].split("；")))
    for number, query in enumerate(parts, 1):
        found = recall_part(query, runtime)
        if isinstance(found, str):
            outcome = found
            explanation = {"unavailable": "个人记忆暂不可用，请稍后再试。", "timeout": "个人记忆查询超时，请稍后再试。",
                           "conflict": "相关记忆有冲突，请先核对已确认的记录。",
                           "insufficient": "我还没有找到相关的已确认、可访问记忆。"}[found]
            missing.append(f"第 {number} 项回忆：{explanation}" if len(parts) > 1 else explanation)
        else:
            limit = 3 if OPEN_PREFERENCE_QUERY.search(query) else 1
            selected = found[:limit] if len(parts) > 1 or state["role"] == "elder" else found
            bindings[query] = [item["id"] for item in selected]
            entries.update((item["id"], item) for item in selected)
    return {"personal": list(entries.values()), "memory_evidence": bindings, "missing": missing,
            "steps": step("memory", "anima_recall", outcome, start, len(entries))}


def recall_part(query, runtime):
    runtime.context.check()
    try:
        entries = runtime.context.recall(query, memory_intent(query, accept_context=True))
    except (Problem, TimeoutError) as exc:
        if isinstance(exc, Problem) and exc.status != 503:
            raise
        return "timeout" if isinstance(exc, TimeoutError) else "unavailable"
    # Existing confirmation rejects same-title conflicts. Guard legacy confirmed records as well.
    texts: dict[tuple[str, str], set[str]] = {}
    for item in entries:
        key = (item["category"], "".join(item["title"].casefold().split()))
        texts.setdefault(key, set()).add(item["text"])
    if any(len(values) > 1 for values in texts.values()):
        return "conflict"
    return entries or "insufficient"


def bounded_retrieval(retrieve, query, disconnected):
    if not CARE_PENDING.acquire(blocking=False):
        raise Problem(503, "care_busy", "专业知识库繁忙。")
    context = QueryWork(disconnected, monotonic() + CARE_TIMEOUT_SECONDS)

    def run():
        token = active_work.set(context)
        try:
            context.check()
            return retrieve(query)
        finally:
            active_work.reset(token)

    try:
        while not CARE_SLOTS.acquire(timeout=.025):
            context.check()
        try:
            context.check()
            work = CARE_WORKERS.submit(run)
        except BaseException:
            CARE_SLOTS.release()
            raise
    finally:
        CARE_PENDING.release()
    work.add_done_callback(lambda _: CARE_SLOTS.release())
    try:
        while True:
            context.check()
            done, _ = wait([work], timeout=min(.025, max(0, context.deadline - monotonic())))
            if done:
                context.check()
                return work.result()
    except (TimeoutError, TurnCancelled):
        work.cancel()
        raise


def care_agent(state: State, runtime: Runtime[Tools]):
    runtime.context.check()
    start = perf_counter()
    query = state["care_query"]
    if query == "专业问题请改用不含个人资料的问法" or len(query) < 2:
        return {"missing": ["请把专业问题单独写出来，并省去个人资料。"],
                "steps": step("care", "none", "insufficient", start)}
    try:
        result = bounded_retrieval(runtime.context.retrieve, query, runtime.context.disconnected)
    except (Problem, TimeoutError) as exc:
        if isinstance(exc, Problem) and exc.status != 503:
            raise
        status = "timeout" if isinstance(exc, TimeoutError) else "unavailable"
        return {"missing": ["专业知识库暂不可用，请稍后再试。"],
                "steps": step("care", "p2_retrieval", status, start)}
    if result["status"] == "needs_clinician":
        return {"reply": RESULT | {"mode": "professional", "status": result["status"], "answer": result["answer"]},
                "steps": step("care", "p2_retrieval", "blocked", start)}
    fields = ("id", "title", "text", "file", "page", "locator", "source_url", "license_url", "document_id")
    evidence = [{"kind": "professional", **{key: item[key] for key in fields}} for item in result["evidence"]]
    intents = [
        {key: item[key] for key in ("id", "corpus", "evidence_status", "evidence_ids", "query", "selection") if key in item}
        for item in result.get("intents", [])
    ]
    for item in intents:
        checks = item.get("selection", {}).get("checks", [])
        if len(intents) > 1 and not checks and item["evidence_ids"]:
            item["candidate_evidence_ids"] = item["evidence_ids"]
            item["evidence_ids"] = []
            item["evidence_status"] = "missing_evidence"
        item["support_level"] = ("direct" if checks and item["evidence_ids"] else
                                 "background" if item["evidence_ids"] or item.get("candidate_evidence_ids")
                                 or item.get("selection", {}).get("background_sources") else "insufficient")
        item["retrieval"] = "complete"
    for hit in evidence:
        constraints = [tuple(rule for rule in query_relations(item.get("query", ""), item["corpus"])
                             if any(check["relation"] == rule.key and check["supported_by"] == hit["id"]
                                    for check in item.get("selection", {}).get("checks", [])))
                       for item in intents if hit["id"] in item["evidence_ids"]]
        if bound := [rule for group in constraints for rule in group]:
            # A cited extract must carry the relation itself, not a different line of that fragment.
            hit["supported_excerpts"] = [line for line in sentences(hit["text"])
                                         if all(rule.supports(line) for rule in bound)]
            if not hit["supported_excerpts"] and any(rule.sentence_only for rule in bound):
                for item in intents:
                    if hit["id"] in item["evidence_ids"]:
                        item["evidence_ids"] = [key for key in item["evidence_ids"] if key != hit["id"]]
                        item["support_level"] = "insufficient"
                        item["evidence_status"] = "missing_evidence"
    if intents:
        approved = {key for item in intents for key in item["evidence_ids"]}
        evidence = [hit for hit in evidence if hit["id"] in approved]
    missing = ["部分来源的建议可能不一致，需要人工核对。"] if result.get("source_reviews") else []
    if result["status"] in {"insufficient", "partial"} or any(item["evidence_status"] != "supported" for item in intents):
        uncovered = [item["query"] for item in intents if item["evidence_status"] != "supported" and "query" in item]
        missing.extend(f"这一项缺少直接依据：{query}" for query in uncovered)
        if not uncovered:
            missing.append("部分专业问题缺少足够证据。" if evidence else "没有足够的专业证据。")
    return {"professional": evidence, "professional_intents": intents, "missing": missing,
            "steps": step("care", "p2_retrieval", result["status"], start, len(evidence))}


def companion_agent(state: State, runtime: Runtime[Tools]):
    runtime.context.check()
    start = perf_counter()
    visual = runtime.context.describe_image if state.get("image_turn") else None
    if visual:
        reply = RESULT | visual()
    elif state.get("clarification_tasks") and not any(state.get(key) for key in ("memory_query", "care_query", "plan_tasks")):
        reply = RESULT | {"status": "insufficient", "answer": "\n".join(state["missing"])}
    else:
        reply = runtime.context.reply(state)
    notices = [state[key] for key in ("companionship_notice", "plan_notice") if state.get(key)]
    if notices and reply["status"] != "needs_clinician":
        answer = reply["answer"] if state["care_query"] or state["memory_query"] else "\n".join(state["missing"])
        reply = reply | {"answer": "\n\n".join(filter(None, (state.get("companionship_notice"), answer, state.get("plan_notice"))))}
    model_status = reply.get("model_status", "not_executed")
    tool = "image_observation" if visual else "local_response" if model_status == "not_executed" else "companion_provider"
    status = reply.get("model_error") or reply["status"]
    steps = step("companion", tool, status, start, len(reply["evidence"]))
    if state.get("plan_notice"):
        steps += step("care_plan", "confirmation_boundary", "confirmation_required", start)
        reply["plan_context"] = {"status": "confirmation_required", "items": []}
    if state.get("today_query") and runtime.context.read_today:
        reply = reply | {"plan_context": {"status": "read_pending", "items": []}}
        steps += step("care_plan", "read_today", "read_pending", perf_counter())
    return {"reply": reply, "steps": steps}


def safety_output(state: State):
    start = perf_counter()
    reply = state["reply"]
    if (reply["mode"] == "llm" or reply.get("generated") or reply.get("creative_generated")
            or reply.get("citation_status") == "verified") and (
        preflight(reply["answer"], "all", None, None, ()) or UNSUPPORTED_ADVICE.search(reply["answer"])
    ):
        reply = RESULT | {
            "status": "needs_clinician", "mode": "professional", "model_status": reply.get("model_status", "not_executed"),
            "model_error": "safety_rejected",
            "answer": "这条回答无法安全核实。请联系家人、现场照护者或医疗专业人员求助。",
        }
        status = "blocked"
    else:
        status = "clear"
    return {"reply": reply, "steps": step("safety", "response_boundary", status, start)}


def after_safety(state: State):
    if "reply" in state:
        return END
    return "companion" if state.get("image_turn") else "classify"


def after_classify(state: State):
    if state["remember"] or state["memory_query"]:
        return "memory"
    return "care" if state["care_query"] else "companion"


def after_memory(state: State):
    if "reply" in state:
        return END
    return "care" if state["care_query"] else "companion"


def after_care(state: State):
    return "safety_output" if "reply" in state else "companion"


def compile_graph():
    builder = StateGraph(State, context_schema=Tools)
    builder.add_node("safety", safety)
    builder.add_node("classify", classify)
    builder.add_node("memory", memory_agent)
    builder.add_node("care", care_agent)
    builder.add_node("companion", companion_agent)
    builder.add_node("safety_output", safety_output)
    builder.add_edge(START, "safety")
    builder.add_conditional_edges("safety", after_safety, [END, "classify", "companion"])
    builder.add_conditional_edges("classify", after_classify, ["memory", "care", "companion"])
    builder.add_conditional_edges("memory", after_memory, [END, "care", "companion"])
    builder.add_conditional_edges("care", after_care, ["companion", "safety_output"])
    builder.add_edge("companion", "safety_output")
    builder.add_edge("safety_output", END)
    return builder.compile(checkpointer=False, name="qihu-care")


GRAPH = compile_graph()


def run_graph(state: State, tools: Tools, request_id: str):
    # Do not export State to LangSmith, even when tracing is enabled in the parent environment.
    with tracing_context(enabled=False):
        output = GRAPH.invoke(state, config={"recursion_limit": 12}, context=tools)
    for event in output["steps"]:
        log.info("care agent request=%s agent=%s tool=%s status=%s latency_ms=%.2f evidence_count=%d",
                 request_id, event["agent"], event["tool"], event["status"], event["elapsed_ms"], event["evidence_count"])
    return {"model_status": "not_executed", **output["reply"], "subquestions": subquestion_results(output),
            "_context_anchor": output.get("context_anchor", ""),
            "agent_trace": {"version": GRAPH_VERSION, "steps": output["steps"]}}
