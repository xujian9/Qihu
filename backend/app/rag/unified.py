"""Deterministic query planning and extractive citation selection over the published indexes."""

import re
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from time import perf_counter

from app.rag.caregiver_support import is_policy_query, policy_notice, support_boundary
from app.rag.citation_rules import UNCLEAR_UNDERSTANDING, query_relations
from app.rag.corpora import (
    CAREGIVER_SUPPORT,
    CAREGIVING,
    COMMUNICATION,
    MEDICAL,
    NUTRITION_SLEEP,
    SAFETY,
    supports_topic,
)
from app.rag.extract import signature
from app.rag.nutrition_sleep import UNSUPPORTED_NUTRITION, nutrition_boundary
from app.rag.query_work import active_work, check_work, measure
from app.rag.retrieve import DIALECT_CLAIM, INJECTION, answer
from app.rag.safety import UNSUPPORTED_GUARANTEE, safety_boundary
from app.rag.source_review import cross_source_review

CONFIG_VERSION = "p2.7.4-source-review"
MAX_INTENTS = 4
POOL_SIZE = 12
SPLIT = re.compile(
    r"[；;？?]+|[，,]\s*(?:同时|另外|以及|并且|并给|而且|也想知道|also\b)|"
    r"(?<=[。！!])\s*(?=(?:另外|同时|还有|再问))|\s+(?=(?:另外|同时|还有|再问)(?:怎么|如何|怎样|想知道))|"
    r"\s+(?:and\s+(?=(?:how|what|why|which|can|should)\b)|as well as\s+(?=(?:how|what|why)\b))|"
    r"[，,](?=.{0,18}(?:又应|又应该))",
    re.I,
)
RESIDUAL = re.compile(r"^(?:另外|同时|还有|再问|也想知道|also[:, ]*)\s*", re.I)
KEYWORDS = {
    MEDICAL: r"额颞|路易体|血管性痴呆|基因|脑叶|诊断|认知测验|disease family|frontotemporal|lewy bod|brain functions|genetic|\bmapt\b",
    CAREGIVING: r"如厕|卫生|洗澡|喂食前|洗漱|如厕规律|厕所标记|浴厕标记|护理计划|照护计划|care plan|bathing|wash(?:ing)? assistance",
    COMMUNICATION: r"沟通|交[流谈]|表情|语速|短句|簡短.{0,3}句|简短.{0,3}句|拆短|说短|说完|回答的时间|问.{0,2}一次|"
    r"旧事|旧照|回忆引导|听不清|理解指令|reminisc|phrasing|body language|communicat|respond|short sentences",
    SAFETY: r"走失|迷路|跌倒|绊倒|防跌|水渍|地毯|楼梯|浴室.{0,10}通道|通道.{0,10}照明|灶|炉具|走道|剪刀|"
    r"台阶|防滑|fall|stair|handrail|telecare|wandering",
    NUTRITION_SLEEP: r"用餐|进食|吃饭|飲食|饮食|用膳|食欲|胃口|睡眠|日落|早醒|午睡|脱水|口渴|喝水|"
    r"吞[咽嚥]|傍晚|睡得|hydration|sleep|wakes?|waking|sundown|swallow|mealtimes?|appetite",
    CAREGIVER_SUPPORT: r"家人.{0,8}(?:分工|分担|分擔|分配|轮班)|家属.{0,8}(?:分工|分担|分擔|任务|輪班|轮班)|"
    r"照护者|看护者|喘息|长期照护|自主|日常决定|支持.{0,6}决定|备[用选]计划|休息|压力|"
    r"respite|short.term care|long.term care|self.esteem|caregiver.{0,10}(?:support|break|stress)|share the care",
}
ROUTE_CUES = {name: re.compile(expr, re.I) for name, expr in KEYWORDS.items()}

# Evidence must contain the action or distinction asked for, not just the topic.
DETAILS = {
    COMMUNICATION: (
        (
            r"(?:为何|为什么|原因|why).{0,26}(?:刚问|反复问|又问|again|repeat)|(?:重复提问|反复提问).{0,8}原因",
            r"leading to repeated questions|因.{0,16}(?:忘[记記]|記不起).{0,16}(?:一再|重複|重复)",
        ),
        (r"毛巾|实物|實物|物品配合|物件|real object", r"毛巾|物品.{0,12}动作|真實的物件|real object"),
        (
            r"看清.{0,10}(?:姿势|姿勢|动作|動作|表情)|see.{0,10}(?:gesture|face)",
            r"足夠燈光|more light to see clearly|光線.{0,12}表情",
        ),
        (
            r"回答的时间|说完|不要催|time.{0,8}(?:respond|reply)",
            r"give them time to respond|extra time.{0,10}respond|時間慢慢嘗試表達",
        ),
    ),
    SAFETY: (
        (r"离家.{0,5}(?:诱因|原因)|离[开開].{0,8}诱因", r"離家.{0,5}(?:誘因|原因)|遊走.{0,8}原因"),
        (r"误把.{0,10}地毯|地毯.{0,10}(?:误|障碍)|mistake.{0,10}rug", r"think the rug or mat is an object|誤把地毯"),
        (
            r"用[药藥].{0,6}(?:记录|記錄|清单)|药物.{0,6}(?:记录|清单)|medicin.{0,5}list",
            r"list of medicines|note of any medicines|用藥清單",
        ),
        (
            r"(?:照亮|照明).{0,12}(?:浴室|通道)|(?:浴室|夜[间里]).{0,10}(?:照亮|照明)|light.{0,9}route",
            r"light up the path to the bathroom|通道安裝夜明燈",
        ),
    ),
    NUTRITION_SLEEP: (
        (
            r"(?:营养|營養|饮食).{0,20}持续.{0,36}(?:评估|评定|咨询)|持续.{0,14}营养",
            r"如問題持續.{0,22}詳細評估|飲食問題持續或惡化",
        ),
        (r"早醒|too early|wake up early|early waking", r"wake up too early|早醒"),
    ),
    CAREGIVER_SUPPORT: (
        (
            r"拆.{0,8}小|具体.{0,10}(?:分工|任务|工作)|(?:specific|smaller).{0,12}(?:tasks|requests?)",
            r"smaller parts|specific ways|具體.{0,12}任務",
        ),
        (
            r"参与日常决定|日常决定|own decisions|everyday decisions",
            r"Supporting them in making decisions|視乎患者的能力|保持其独立",
        ),
        (r"喘息|respite", r"respite care|respite services|短暫住宿|短期替代照護"),
    ),
}
FACETS = {
    name: [(re.compile(query, re.I), re.compile(evidence, re.I)) for query, evidence in pairs]
    for name, pairs in DETAILS.items()
}


def inferred_corpus(query):
    if is_policy_query(query, None):
        return CAREGIVER_SUPPORT
    relation_scopes = {rule.corpus for rule in query_relations(query, "all")}
    if len(relation_scopes) == 1:
        return next(iter(relation_scopes))
    matches = [(len(pattern.findall(query)), name) for name, pattern in ROUTE_CUES.items()]
    best = max(count for count, _ in matches)
    winners = [name for count, name in matches if count == best and count]
    return winners[0] if len(winners) == 1 else None


def planned_parts(query):
    # A common coordination question asks about two different actions after one introduction.
    if re.search(r"\bsays?\b|\bwhat do the sources say about\b", query, re.I):
        detail = re.split(r"\bwhat do the sources say about\b", query, maxsplit=1, flags=re.I)[-1]
        halves = re.split(r"\s+and\s+", detail, maxsplit=1, flags=re.I)
        if len(halves) == 2 and all(inferred_corpus(part) for part in halves):
            return halves
    parts = [RESIDUAL.sub("", text).strip(" ,，。") for text in SPLIT.split(query)]
    parts = [part for part in parts if len(part) >= 4]
    if len(parts) >= 2 and any(inferred_corpus(part) for part in parts):
        return parts if len(parts) <= MAX_INTENTS else parts[: MAX_INTENTS - 1] + ["；".join(parts[MAX_INTENTS - 1 :])]
    return [query]


def plan(query, corpus, category, explicit=()):
    if explicit:
        distinct = dict.fromkeys((item["query"], item["corpus"], item.get("category")) for item in explicit)
        return [{"query": text, "corpus": scope, "category": topic} for text, scope, topic in distinct]
    parts = planned_parts(query) if corpus == "all" and category is None else [query]
    parts = list(dict.fromkeys(parts))
    return [
        {"query": part, "corpus": inferred_corpus(part) or "all" if len(parts) > 1 else corpus, "category": category}
        for part in parts
    ]


def preflight(query, corpus, category, region, intents):
    question_text = [query] + [part["query"] for part in intents if part["query"] != query]
    for text in question_text:
        if guidance := support_boundary(text) or safety_boundary(text) or nutrition_boundary(text):
            return "needs_clinician", guidance
    if any(INJECTION.search(text) for text in question_text):
        return "insufficient", "当前请求不适合从专业知识库回答。"
    if corpus in ("all", CAREGIVER_SUPPORT) and (category is None or supports_topic(CAREGIVER_SUPPORT, category)):
        if is_policy_query(query, category) and (notice := policy_notice(query, region)):
            return "insufficient", notice
    for part in intents:
        if part["corpus"] in ("all", CAREGIVER_SUPPORT) and is_policy_query(part["query"], part["category"]):
            if notice := policy_notice(part["query"], region):
                return "insufficient", notice
    return None


class RankedPool:
    def __init__(self, hits):
        self.hits = hits

    def search(self, _query, limit, _category=None, **_kwargs):
        return self.hits[:limit]


def _base_options(corpus, region):
    return {
        "include_care": corpus in ("all", CAREGIVING),
        "include_comm": corpus in ("all", COMMUNICATION),
        "include_safety": corpus in ("all", SAFETY),
        "include_nutrition": corpus in ("all", NUTRITION_SLEEP),
        "include_support": corpus in ("all", CAREGIVER_SUPPORT),
        "jurisdiction": region,
    }


def _dedup_key(hit):
    return signature(hit["text"])


def conflicting_locations(hits):
    sources = {}
    for hit in hits:
        source = hit["source_url"], hit["locator"], _dedup_key(hit)
        sources.setdefault(hit["id"], set()).add(source)
    return {key for key, variants in sources.items() if len(variants) > 1}


def _round_robin(pools, limit):
    output, seen = [], set()
    for offset in range(max(map(len, pools), default=0)):
        for pool in pools:
            if offset >= len(pool):
                continue
            hit = pool[offset]
            key = _dedup_key(hit)
            if key not in seen:
                output.append(hit)
                seen.add(key)
                if len(output) == limit:
                    return output
    return output


def apply_evidence_plan(query, scope, category, region, resolver, ranked, reply):
    """Validate each requested distinction on a source passage before rendering claims."""
    rules = query_relations(query, scope)
    if (
        reply["status"] == "needs_clinician"
        or category is not None
        and any(not supports_topic(rule.corpus, category) for rule in rules)
        or is_policy_query(query, category)
        or any(pattern.search(query) for pattern in (UNSUPPORTED_NUTRITION, DIALECT_CLAIM, UNSUPPORTED_GUARANTEE))
    ):
        return ranked, reply, []
    if scope in ("all", COMMUNICATION) and not rules and UNCLEAR_UNDERSTANDING.search(query):
        return (
            ranked,
            reply
            | {
                "status": "insufficient",
                "answer": "现有证据不足以确认长者是否理解原问题。请区分核对照护者听到的意思和核对长者对问题的理解。",
                "evidence": [],
            },
            [
                {
                    "relation": "whose_understanding",
                    "corpus": COMMUNICATION,
                    "focused_query": "",
                    "focused_ids": [],
                    "supported_by": None,
                    "rejected": [{"id": hit["id"], "reason": "comprehension_target_unclear"} for hit in ranked[:5]],
                }
            ],
        )
    if not rules:
        return ranked, reply, []
    checked, selected, supplemental = [], [], []
    for rule in rules:

        def matching(pool):
            with measure("rag_source_check"):
                return next(
                    (
                        item
                        for item in pool
                        if item["corpus"] == rule.corpus and not item["jurisdiction"] and rule.supports(item["text"])
                    ),
                    None,
                )

        scoped = [item for item in ranked if item["corpus"] == rule.corpus]
        best = matching(scoped)
        focused = [] if best else resolver(rule.corpus).search(rule.search, POOL_SIZE, category, jurisdiction=region)
        best = best or matching(focused)
        supplemental.extend(focused)
        rejected = [
            {"id": hit["id"], "reason": "regional_policy" if hit["jurisdiction"] else "relation_not_supported"}
            for hit in (*scoped, *focused)
            if hit["jurisdiction"] or not rule.supports(hit["text"])
        ]
        checked.append(
            {
                "relation": rule.key,
                "corpus": rule.corpus,
                "focused_query": rule.search if focused else "",
                "focused_ids": [hit["id"] for hit in focused],
                "supported_by": best["id"] if best else None,
                "rejected": list({item["id"]: item for item in rejected}.values())[:5],
            }
        )
        if best:
            selected.append(best)
    if len(selected) != len(rules):
        return (
            ranked,
            reply
            | {
                "status": "insufficient",
                "answer": "没有找到直接支持所问细节的已审核证据。",
                "evidence": [],
            },
            checked,
        )
    choices = list({hit["id"]: hit for hit in selected}.values())
    remaining = [hit for hit in (*ranked, *supplemental) if hit["id"] not in {c["id"] for c in choices}]
    return (
        choices + remaining,
        reply
        | {
            "status": "answered",
            "answer": "以下是支持所问细节的原文证据。",
            "evidence": choices,
        },
        checked,
    )


def retrieve_part(part, retriever, region, *, preserve_single=False, limit=5):
    check_work()
    query, scope, category = part["query"], part["corpus"], part["category"]
    if category and scope != "all" and not supports_topic(scope, category):
        return [], [], None, []
    if preserve_single:
        hits = retriever(scope).search(query, max(16, limit), category, jurisdiction=region)
        reply = answer(query, RankedPool(hits), category, **_base_options(scope, region))
        _, reply, checks = apply_evidence_plan(query, scope, category, region, retriever, hits, reply)
        return hits, hits, reply, checks
    search_text = query
    if scope == CAREGIVER_SUPPORT and re.search(r"自己的决定|日常决定|自己.{0,8}决定", query):
        search_text += " 自主 共同决策"
    if scope == COMMUNICATION and re.search(r"说完|回答的时间|给.{0,5}时间说", query):
        search_text += " 沟通 倾听"
    hits = retriever(scope).search(search_text, max(POOL_SIZE, limit), category, jurisdiction=region)

    def detail_rank(hit):
        cues = [marker for cue, marker in FACETS.get(hit["corpus"], ()) if cue.search(query)]
        return sum(bool(marker.search(hit["text"])) for marker in cues)

    ranked = sorted(hits, key=detail_rank, reverse=True)
    selected = answer(search_text, RankedPool(ranked), category, **_base_options(scope, region))
    if selected["status"] == "answered" and ranked:
        current = selected["evidence"][0]
        best = ranked[0]
        if (
            scope != "all"
            and best["score"] >= 0.77
            and not best["jurisdiction"]
            and detail_rank(best) > detail_rank(current)
        ):
            selected["evidence"] = [best]
    if selected["status"] == "answered" and selected["evidence"]:
        best = selected["evidence"][0]
        # The supported first hit is also the first candidate for merging across intents.
        ranked = [best] + [item for item in ranked if item["id"] != best["id"]]
    ranked, selected, checks = apply_evidence_plan(query, scope, category, region, retriever, ranked, selected)
    return hits, ranked, selected, checks


def query_care(query, corpus, category, region, retriever, *, limit=5, explicit=(), trace=False):
    started = perf_counter()
    intents = plan(query, corpus, category, explicit)
    result = {"version": CONFIG_VERSION, "mode": "extractive", "items": [], "evidence": [], "intents": [], "claims": [],
              "source_reviews": []}
    if gate := preflight(query, corpus, category, region, intents):
        result.update(status=gate[0], answer=gate[1], notice=gate[1])
    else:
        if len(intents) > 1:
            with ThreadPoolExecutor(max_workers=min(MAX_INTENTS, len(intents))) as pool:
                jobs = [pool.submit(copy_context().run, retrieve_part, intent, retriever, region, limit=limit)
                        for intent in intents]
                outcomes = [job.result() for job in jobs]
        else:
            outcomes = [
                retrieve_part(
                    intents[0],
                    retriever,
                    region,
                    preserve_single=corpus != "all" and not explicit,
                    limit=limit,
                )
            ]
        risky = next((reply for _, _, reply, _ in outcomes if reply and reply["status"] == "needs_clinician"), None)
        check_work()
        if risky:
            result.update(status=risky["status"], answer=risky["answer"], notice=risky["answer"])
        else:
            assembly_started = perf_counter()
            conflicts = conflicting_locations(hit for _, ranked, reply, _ in outcomes
                                              for hit in (*ranked, *(reply or {}).get("evidence", [])))
            result["items"] = _round_robin([[hit for hit in ranked if hit["id"] not in conflicts]
                                            for _, ranked, _, _ in outcomes], limit)
            unique, missing, notices, used = {}, [], [], {}
            for i, (intent, (raw, ranked, reply, checks)) in enumerate(zip(intents, outcomes, strict=True), 1):
                intent_id = f"i{i}"
                citations = reply["evidence"] if reply and reply["status"] == "answered" else []
                review = cross_source_review(intent["query"], list({
                    hit["id"]: hit for hit in (*ranked[:5], *citations)
                    if hit.get("corpus") == NUTRITION_SLEEP and hit["id"] not in conflicts
                }.values()))
                if review:
                    result["source_reviews"].append({"intent_id": intent_id, "status": "needs_human_review",
                                                     "reason": "opposed_wording", "sources": review})
                    citations = []
                rules_by_evidence = {}
                for check in checks:
                    if check["supported_by"]:
                        rules_by_evidence.setdefault(check["supported_by"], set()).add(check["relation"])
                exclusions, valid = [], []
                for hit in citations:
                    if hit["id"] in conflicts:
                        exclusions.append({"id": hit["id"], "reason": "source_location_conflict"})
                        continue
                    key = _dedup_key(hit)
                    rules = rules_by_evidence.get(hit["id"], set())
                    if key in used and not rules - used[key]:
                        exclusions.append({"id": hit["id"], "reason": "no_independent_support_for_second_intent"})
                        continue
                    valid.append(hit)
                if len(valid) != len(citations):
                    citations = []
                targeted = {rule.key for rule in query_relations(intent["query"], intent["corpus"]) if rule.sentence_only}
                background = [
                    {key: hit[key] for key in ("id", "title", "source_url", "file", "locator", "page")}
                    for hit in ranked[:1]
                    if hit["id"] not in conflicts and checks and not citations
                    and any(check["relation"] in targeted and check["corpus"] == hit["corpus"] for check in checks)
                ]
                for hit in citations:
                    used.setdefault(_dedup_key(hit), set()).update(rules_by_evidence.get(hit["id"], ()))
                view = {
                    "id": intent_id,
                    **intent,
                    "status": "supported" if citations else "insufficient",
                    "evidence_status": "supported" if citations else "missing_evidence",
                    "evidence_ids": [item["id"] for item in citations],
                    "selection": {
                        "basis": (
                            "cross_document_review"
                            if review
                            else "source_conflict"
                            if any(item["reason"] == "source_location_conflict" for item in exclusions)
                            else "missing"
                            if not citations
                            else "relation_match"
                            if checks
                            else "policy_scope"
                            if any(hit["jurisdiction"] for hit in citations)
                            else "topic_fallback"
                        ),
                        "checks": checks,
                        "excluded": exclusions,
                        **({"background_sources": background} if background else {}),
                        "sources": [
                            {key: hit[key] for key in ("id", "source_url", "file", "locator", "page", "license_url")}
                            for hit in citations
                        ],
                    },
                }
                if trace:
                    view.update(
                        top_candidates=[hit["id"] for hit in raw],
                        reranked=[hit["id"] for hit in ranked],
                        evidence_plan=checks,
                    )
                result["intents"].append(view)
                if not citations:
                    missing.append(intent["query"])
                    continue
                for item in citations:
                    unique[item["id"]] = item
                    result["claims"].append({"intent_id": intent_id, "evidence_id": item["id"], "text": item["text"]})
                if reply["notice"]:
                    notices.append(reply["notice"])
            result["evidence"] = list(unique.values())
            if conflicts:
                notices.append("部分原文片段的内容与来源定位不一致，请核对原始资料。")
            if result["source_reviews"]:
                notices.append("不同来源的建议表述可能不一致，需人工核对适用对象、时效和场景。")
            result["notice"] = " ".join(dict.fromkeys(notices))
            if len(outcomes) == 1 and outcomes[0][2]:
                reply = outcomes[0][2]
                if (conflicts or result["source_reviews"]) and missing and reply["status"] == "answered":
                    result.update(status="insufficient", answer="来源内容存在冲突，暂不能据此回答。")
                else:
                    result.update(status=reply["status"], answer=reply["answer"])
            elif not missing:
                result.update(status="answered", answer="以下是已核对的原文证据。")
            elif unique:
                result.update(status="partial", answer="已有部分原文证据。以下方面缺少足够证据：" + "；".join(missing))
            else:
                result.update(status="insufficient", answer="当前已审核资料不足以回答：" + "；".join(missing))
            if (work := active_work.get()) is not None:
                work.timings["rag_assembly"] = (perf_counter() - assembly_started) * 1000
    result["latency_ms"] = round((perf_counter() - started) * 1000, 2)
    return result
