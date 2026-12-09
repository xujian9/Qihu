import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from app.agents.care_graph import UNSUPPORTED_ADVICE, safety
from app.core.errors import Problem
from app.services.care_planning import ACTIVITIES

CLINICAL = re.compile(r"药|处方|剂量|治疗|诊断|注射|输液|胰岛素|停诊|复诊|\b(?:medicine|dose|medication|insulin)\b", re.I)


def guard_activity(title):
    decision = safety({"question": title, "previous": ""})
    if reply := decision.get("reply"):
        raise Problem(422, "care_plan_safety", reply["answer"])
    if CLINICAL.search(title) or UNSUPPORTED_ADVICE.search(title):
        raise Problem(422, "care_plan_clinical", "这里只安排日常活动。用药和治疗安排请向医疗专业人员确认。")


class PlanState(TypedDict):
    kind: str
    title: str
    trace: list[dict[str, str]]


def check_scope(state: PlanState):
    guard_activity(ACTIVITIES[state["kind"]])
    return {"trace": [{"agent": "safety", "action": "scope_checked"}]}


def care_activity(state: PlanState):
    return {"title": ACTIVITIES[state["kind"]],
            "trace": [*state["trace"], {"agent": "care", "action": "daily_activity_drafted"}]}


def cognitive_scope(state: PlanState):
    return {"title": "看看您愿意拿出来的熟悉照片",
            "trace": [*state["trace"], {"agent": "care", "action": "voluntary_activity_scoped"}]}


def companionship_activity(state: PlanState):
    title = state["title"] + "，说说您记得的一件事" if state["title"] else ACTIVITIES[state["kind"]]
    return {"title": title,
            "trace": [*state["trace"], {"agent": "companion", "action": "social_activity_drafted"}]}


def await_confirmation(state: PlanState):
    guard_activity(state["title"])
    return {"trace": [*state["trace"], {"agent": "care_plan", "action": "awaiting_confirmation"}]}


def route_activity(state: PlanState):
    return {"family": "companion", "cognitive": "cognitive_scope"}.get(state["kind"], "care")


workflow = StateGraph(PlanState)
workflow.add_node("check_scope", check_scope)
workflow.add_node("care", care_activity)
workflow.add_node("cognitive_scope", cognitive_scope)
workflow.add_node("companion", companionship_activity)
workflow.add_node("await_confirmation", await_confirmation)
workflow.add_edge(START, "check_scope")
workflow.add_conditional_edges("check_scope", route_activity, ["care", "cognitive_scope", "companion"])
workflow.add_edge("care", "await_confirmation")
workflow.add_edge("cognitive_scope", "companion")
workflow.add_edge("companion", "await_confirmation")
workflow.add_edge("await_confirmation", END)
GRAPH = workflow.compile(checkpointer=False, name="qihu-care-planning")


def propose_activity(kind):
    with tracing_context(enabled=False):
        return GRAPH.invoke({"kind": kind, "title": "", "trace": []}, config={"recursion_limit": 8})
