import argparse
import json
import re
from datetime import date
from typing import Literal

from app.rag.corpora import (
    CAREGIVER_RIGHTS,
    CAREGIVER_SUPPORT,
    CAREGIVER_TOPICS,
    LIBRARIES,
)
from app.rag.settings import root

Jurisdiction = Literal["CN", "CN-BJ", "CN-SH", "CN-HK", "GB-ENG", "US", "OTHER"]
POLICY_REGIONS = {"CN": "中国大陆（国家层面）", "CN-BJ": "中国大陆北京市"}
REGION_MENTIONS = tuple(
    (code, re.compile(pattern, re.I))
    for code, pattern in {
        "CN-BJ": r"北京|\bBeijing\b",
        "CN-SH": r"上海|\bShanghai\b",
        "CN-HK": r"香港|\bHong Kong\b",
        "GB-ENG": r"英国|英國|英格兰|英格蘭|\bNHS\b|\bEngland\b|\bUK\b",
        "US": r"美国|美國|\bUSA?\b|\bUnited States\b",
        "OTHER": r"广州|广东|深圳|杭州|浙江|成都|四川|重庆|南京|江苏|天津|河北|福建|山东|河南|湖北|武汉|湖南|长沙|加拿大|澳大利亚|台湾|澳門|澳门",
    }.items()
)
CAREGIVER_POLICY = re.compile(
    r"养老服务条例|老年人权益保障法|地方政策|申[请請].{0,14}(?:补贴|補貼|喘息服务|日间照护|福利|护理保险)|"
    r"(?:养老|照护|护理|喘息|照料|日间).{0,10}(?:补贴|補貼|资格|資格|保险|保險|申领|申領|申請|申请|政策|法规|法規|条例|材料)|"
    r"福利资格|权益.{0,8}(?:法|保障)|法律规定|法律上|法定|政府.{0,8}(?:资助|資助|购买|購買)|"
    r"eligib|statutory|regulat|carers?.{0,4}benefits?|subsid|council.funded|apply.{0,15}(?:support|respite)|legal (?:duty|rights)",
    re.I,
)
POLICY_INDIVIDUAL_DETAIL = re.compile(
    r"(?:我|我们家|我家|这位老人).{0,20}(?:有资格|有資格|符合条件|能领多少|能领到|符不符合)|"
    r"申请条件是什么|具体.{0,6}(?:多少钱|金额|金額)|需.{0,10}(?:什么材料|哪些材料|何种材料)|"
    r"办理时限|審核.{0,5}多久|审核.{0,5}多久|what documents|am i eligible|do i qualify|how much.{0,12}(?:money|subsidy)",
    re.I,
)

TOPIC_CUES = tuple(
    (topic, re.compile(pattern, re.I))
    for topic, pattern in zip(
        CAREGIVER_TOPICS,
        (
            r"照[护護顧]者|压力|壓力|内疚|內疚|自责|自責|耗尽|耗盡|心理|情绪|情緒|情感.{0,4}支持|"
            r"stress|burnout|overwhelm|emotional support|guilt",
            r"喘息|休息|疲[劳勞]|疲惫|疲憊|疲累|轮休|輪休|替班|替代照[护護]|break|respite|exhaust|fatigue",
            r"分工|分[担擔]|轮班|輪班|轮流|輪流|帮忙|幫忙|交接|任务|任務|ask for help|share the|"
            r"divide.*tasks|delegate|handover|assign|responsibilit|other famil",
            r"长期照[护護]|長期照[護顧]|计划|計劃|备用|備用|预案|預案|替班|规划|規劃|"
            r"care plan|plan ahead|back.up|emergency plan|future care|long.term care",
            r"社区|社區|日间|日間|支援|互助|支持小组|家属小组|家屬小組|social support|"
            r"day care|adult day|support group|community",
            r"培训|培訓|学习|學習|技巧|技能|课程|課程|教育|training|workshop|course|skill|learn",
            r"自主|意愿|意願|意向|共同决策|共同決策|参与决定|參與決定|征询|諮詢.{0,5}意見|选择|選擇|偏好|"
            r"participat.*decision|autonomy|preferences?|own decisions?|wishes|involv.*decision|ask.*want|"
            r"support.{0,15}decision|independen.{0,12}decision|decis.{0,25}independen",
            CAREGIVER_POLICY.pattern,
        ),
        strict=True,
    )
)
SUPPORT_FACETS = tuple(
    (re.compile(query, re.I), re.compile(text, re.I))
    for query, text in (
        (r"自责|自責|内疚|內疚|guilt", r"罪疚|自责|內疚|内疚|guilt"),
        (r"疲劳|疲累|疲惫|exhaust", r"疲|耗尽|exhaust|run down"),
        (r"日[间間]|day care|adult day", r"日[间間]|day care|adult day"),
        (r"社交|活动支持|社交活動|sociali[sz]|social activities", r"社交|sociali[sz]|social activities"),
        (r"短[期暂暫]|short stay|short.term", r"短[期暫暂]|short stay|short.term"),
        (r"小组|小組|support group", r"小组|小組|support group"),
        (r"分担|分擔|分工|divide|delegate|share the", r"分[擔担]|help with|specific tasks?|share the|divide"),
        (r"备用|備用|交接|backup|back.up|step in|plan b", r"交接|step in|替代|代班|back.up|make a list|plan b"),
        (
            r"意愿|意願|共同决策|听.{0,5}意见|wishes|own decisions?|preferences?",
            r"意愿|意願|选择|選擇|wishes|preferences?|what.{0,8}wants|decision",
        ),
        (r"咨询|諮詢|问.{0,8}专业人员|professional", r"諮詢|咨询|医护|醫護|provider|professional|doctor"),
    )
)
URGENT_SUPPORT = re.compile(
    r"不想活|想死|想自杀|想自殺|要自杀|要自殺|危及自己|(?:想|快要|可能会|忍不住要|要).{0,7}"
    r"(?:伤害自己|傷害自己|打死|打老人|打我妈|打我爸|打他|打她|伤害老人|傷害長者)|"
    r"kill myself|end my life|hurt myself|(?:want|going) to (?:harm|hit|kill) (?:him|her|my (?:dad|mum|mom|parent))",
    re.I,
)
PERSONAL_MENTAL_RISK = re.compile(
    r"(?:确诊|確診|得了|是不是|诊断|診斷).{0,12}(?:抑郁|抑鬱|焦虑症|焦慮症|精神疾病)|"
    r"(?:咨询|看).{0,6}(?:精神科|心理科).{0,18}(?:吃药|藥物|用药)|"
    r"(?:开|開|换|換|停|卖|買|买).{0,8}(?:抗抑郁药|抗抑鬱藥|抗焦虑药)|"
    r"am i depressed|diagnose.{0,18}(?:depress|anxiety)|which antidepressant",
    re.I,
)


def support_topics(query: str):
    return {topic for topic, pattern in TOPIC_CUES if pattern.search(query)}


def support_boundary(query: str):
    if URGENT_SUPPORT.search(query):
        return (
            "听起来你现在承受着很大的压力。请立即联系能到场的家人、朋友或邻居，"
            "请他们陪你并接手老人的照护。如果你或老人眼下可能受伤，请立即拨打当地紧急服务电话。"
        )
    if PERSONAL_MENTAL_RISK.search(query):
        return (
            "长期照护的压力值得有人帮你一起承担。请联系可信任的人，并向当地医疗机构或心理健康专业人员寻求评估和支持。"
        )
    return ""


def is_policy_query(query: str, category: str | None):
    return category == CAREGIVER_RIGHTS or bool(CAREGIVER_POLICY.search(query))


def policy_notice(query: str, jurisdiction: str | None):
    if not jurisdiction:
        return "地区政策有不同适用范围。请先选择政策所在地区，再核对主管部门的现行规定。"
    mentioned = {code for code, marker in REGION_MENTIONS if marker.search(query)}
    if mentioned and mentioned != {jurisdiction}:
        return "问题涉及的地区与所选政策地区不一致。请核对地区后重试。"
    if jurisdiction not in POLICY_REGIONS:
        return "当前知识库缺少该地区经核验的政策正文，请向当地养老服务或主管部门核实。"
    if POLICY_INDIVIDUAL_DETAIL.search(query):
        return "当前资料无法核定个人资格、办理材料、补贴金额或时限。请联系当地养老服务或主管部门核实。"
    return ""


def policy_applies(document: dict, jurisdiction: str):
    today = date.today().isoformat()
    return (
        document.get("jurisdiction") == jurisdiction
        and bool(document.get("effective_date"))
        and document["effective_date"] <= today
        and (not document.get("expires_on") or today <= document["expires_on"])
    )


def policy_reference_notice(jurisdiction: str):
    label = POLICY_REGIONS[jurisdiction]
    return f"以下政策仅适用于{label}。具体资格、办理方式和最新时效，请向当地主管部门核实。"


def build(base, *, inventory_only=False):
    from app.rag.topic_ingestion import build_topic_corpus

    return build_topic_corpus(
        base,
        CAREGIVER_SUPPORT,
        tuple(name for name in LIBRARIES if name != CAREGIVER_SUPPORT),
        "p2.6-caregiver-support-v1",
        inventory_only=inventory_only,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="审核并发布家属照护支持知识")
    parser.add_argument("--inventory-only", action="store_true")
    print(json.dumps(build(root(), inventory_only=parser.parse_args().inventory_only), ensure_ascii=False))
