from typing import Literal

MEDICAL = "medical_knowledge"
CAREGIVING = "caregiving_guides"
COMMUNICATION = "communication"
SAFETY = "safety_guides"
NUTRITION_SLEEP = "nutrition_sleep"
CAREGIVER_SUPPORT = "caregiver_support"
Corpus = Literal[
    "medical_knowledge",
    "caregiving_guides",
    "communication",
    "safety_guides",
    "nutrition_sleep",
    "caregiver_support",
    "all",
]
LIBRARIES = (MEDICAL, CAREGIVING, COMMUNICATION, SAFETY, NUTRITION_SLEEP, CAREGIVER_SUPPORT)
MANIFESTS = {
    MEDICAL: "active.json",
    CAREGIVING: "caregiving_active.json",
    COMMUNICATION: "communication_active.json",
    SAFETY: "safety_active.json",
    NUTRITION_SLEEP: "nutrition_sleep_active.json",
    CAREGIVER_SUPPORT: "caregiver_support_active.json",
}
CHUNK_STEMS = {
    MEDICAL: "",
    CAREGIVING: "caregiving_",
    COMMUNICATION: "communication_",
    SAFETY: "safety_",
    NUTRITION_SLEEP: "nutrition_sleep_",
    CAREGIVER_SUPPORT: "caregiver_support_",
}
DOCUMENT_PREFIXES = {
    "care": CAREGIVING,
    "comm": COMMUNICATION,
    "safe": SAFETY,
    "diet": NUTRITION_SLEEP,
    "support": CAREGIVER_SUPPORT,
}

BATHING = "洗澡穿衣"
HYGIENE = "个人卫生"
BEHAVIOR = "行为与拒绝"
STAGES = "分阶段照护"
ROUTINES = "作息活动"
INDEPENDENCE = "自理能力"
TOILETING = "如厕失禁"
MEALS = "用餐辅助"
PLANNING = "家庭照护计划"
DIGNITY = "尊严自主"
CARE_TOPICS = (HYGIENE, BATHING, BEHAVIOR, STAGES, ROUTINES, INDEPENDENCE, TOILETING, MEALS, PLANNING, DIGNITY)

BASIC = "基础沟通技巧"
REPETITION = "重复提问与记忆困难"
REASSURANCE = "情绪支持与安抚"
NONVERBAL = "非语言沟通"
LANGUAGE = "表达与理解困难"
PROGRESSION = "分阶段沟通"
REMINISCENCE = "家庭回忆辅助"
ACCESSIBILITY = "视听与语言支持"
COMM_TOPICS = (BASIC, REPETITION, REASSURANCE, NONVERBAL, LANGUAGE, PROGRESSION, REMINISCENCE, ACCESSIBILITY)
HOME_SAFETY = "居家环境安全"
WANDERING = "走失与迷路预防"
FALLS = "跌倒风险预防"
ROOMS = "厨房浴室楼梯安全"
NIGHT = "夜间活动安全"
CHANGES = "异常行为变化"
HUMAN_HELP = "突发异常与人工求助"
DEVICES = "传感器与辅助设备"
SAFETY_TOPICS = (HOME_SAFETY, WANDERING, FALLS, ROOMS, NIGHT, CHANGES, HUMAN_HELP, DEVICES)
NUTRITION = "老年营养需求"
DIET = "日常饮食支持"
APPETITE = "进食困难与食欲"
HYDRATION = "饮水与水分管理"
DYSPHAGIA = "吞咽困难与专业评估"
SLEEP = "认知障碍相关睡眠"
SUNDOWNING = "日落综合征与昼夜节律"
STAGE_SUPPORT = "分阶段饮食与睡眠照护"
NUTRITION_SLEEP_TOPICS = (NUTRITION, DIET, APPETITE, HYDRATION, DYSPHAGIA, SLEEP, SUNDOWNING, STAGE_SUPPORT)
CAREGIVER_STRESS = "照护压力与心理支持"
CAREGIVER_REST = "照护疲劳与喘息"
CAREGIVER_ROLES = "家庭照护分工"
CAREGIVER_PLANNING = "长期照护规划"
CAREGIVER_COMMUNITY = "社区与日间照护"
CAREGIVER_TRAINING = "家属照护培训"
CAREGIVER_AUTONOMY = "老人自主与共同决策"
CAREGIVER_RIGHTS = "地区权益与资源申请"
CAREGIVER_TOPICS = (
    CAREGIVER_STRESS,
    CAREGIVER_REST,
    CAREGIVER_ROLES,
    CAREGIVER_PLANNING,
    CAREGIVER_COMMUNITY,
    CAREGIVER_TRAINING,
    CAREGIVER_AUTONOMY,
    CAREGIVER_RIGHTS,
)
TAGGED_TOPICS = {
    CAREGIVING: CARE_TOPICS,
    COMMUNICATION: COMM_TOPICS,
    SAFETY: SAFETY_TOPICS,
    NUTRITION_SLEEP: NUTRITION_SLEEP_TOPICS,
    CAREGIVER_SUPPORT: CAREGIVER_TOPICS,
}


def supports_topic(corpus: str, category: str):
    if corpus == MEDICAL:
        return all(category not in topics for topics in TAGGED_TOPICS.values())
    return category in TAGGED_TOPICS[corpus]
