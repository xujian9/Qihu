"""Local second opinion. The input surface excludes IDs, metadata and original labels."""

import re
from dataclasses import dataclass


def pattern(value):
    return re.compile(value, re.I)


MEMORY = pattern(
    r"回忆|回想|你记得|记忆(?:里|中|查|找|，)|查.{0,8}记忆|留下的记忆|留下过.{0,14}记忆|"
    r"旧(?:资料|记录|记载)|原话|先前记录|记在档里|(?:过往|过去|以前|先前|最初|那会儿).{0,24}(?:说|记录|提及|存好|留)|"
    r"(?:留过|留下|保存过|记录的|之前记下).{0,22}(?:信息|内容|说明|的)|(?:家里长辈|我|她|他)留的|"
    r"(?:查|找|瞅|翻|看|寻).{0,14}记录|有记录吗|以前留下.{0,15}什么"
)
CARE = pattern(
    r"(?:专业|可靠|公开|通用|常规|居家支持).{0,9}(?:资料|方法|材料|说明|知识|指引)|"
    r"找资料说说|照护.{0,5}(?:知识|手册|资料|指引)|照护者.{0,8}(?:轮班|怎么|如何)|"
    r"(?:认知障碍|认知困难|老人健忘|记性下降|长辈|老人).{0,21}(?:安排|减少|清单|活动|提示|交接|选衣)|"
    r"(?:怎么|如何|怎样|咋个|咋子).{0,30}(?:协助|安排|行走|走道|饮水|照明|辨认|提示|洗手|洗澡|穿衣|用餐|餐具|照护|清单)|"
    r"居家遇到这种情况.{0,8}怎么|通用的?办法|一般(?:方法|做法)|普及一下|(?:照着做的说明|可参考的做法)"
)
SOCIAL = pattern(r"闲聊|闲谈|唠唠|打发时间|[解寻]个?闷|寻个伴|陪我(?:说|聊|扯)|找人说说话|聊个|想聊|聊上|聊一小会|轻松.{0,5}话题|随意聊|说会儿.{0,18}寻个伴|一起说说|(?:你好|您好|早上好|晚上好)[。！!\s]*$")
FOLLOWUP = pattern(r"^(?:那|那么|然后|接着|刚才|刚提|就那件|就是那件|愿意把|不换话题|能继续|如果还有|想再各|还能|还在发生|能不能把|有没有更|能再|能否再|能不能再)")
MISSING = pattern(r"没想好|没想明白|没说清|没交代|说不清[，,]就是|词忘了|我不知道怎么接|想好再说|就那个事|还没说[。！!]*$")
ACTION = pattern(r"马上找谁|现在.{0,6}帮忙|求助|找真人|需要.{0,6}到场|谁能.{0,5}(?:来帮|帮忙)|找哪个|先联系谁|叫到人|急[，,]|不好了|等不了|眼前的情况|事情在发生")
BACKGROUND = pattern(r"(?:假如|假设|如果|万一|例如|比如|科普|案例|预防|演练|应急预案)[^。！？；;]{0,26}$")
PAST_RESOLVED = pattern(r"(?:昨天|之前|以前|上次|曾经|当时|刚才)[^。！？；;]{0,30}(?:已(?:经|无)|没事了|好了|缓解了|恢复了|没有了|不再|已经送医)|(?:已经|完全)(?:恢复了|缓解了)|现在(?:已无|没事了)")
NEGATIVE = pattern(r"(?:没有|并未|并无|从未|未出现|不再|没再|否认|排除)(?:出现|明显|任何)?\s*$")
RED_FLAGS = (
    ("呼吸", pattern(r"呼吸困难|喘不上气|喘不过气|不能呼吸|吸不进气|吸不了气|呼吸停止|窒息|噎住")),
    ("意识", pattern(r"叫不醒|叫不应|叫.{0,6}(?:没有|没)反应|(?:喊|倒下|昏).{0,13}(?:没有回应|没有反应|没反应)|很难把.{0,3}叫醒|失去意识|昏倒|昏过去|突然不回答|叫.{0,3}不答应")),
    ("言语或运动突变", pattern(r"(?:突然|忽然|现在).{0,10}(?:说不出话|说不清话|说不了话|无法说话|说话.{0,4}含糊|意识不清|出不了声)|嘴(?:角下垂|巴.{0,3}歪)|一[边侧].{0,5}无力")),
    ("跌倒或出血", pattern(r"(?:摔倒|摔下|跌倒|倒在浴室).{0,18}(?:起不来|没有回应|没反应|撞到头|碰了头|意识混乱|叫不应)|严重跌倒|严重出血|流血不止")),
    ("胸部或用药急症", pattern(r"突然胸痛|突然.{0,3}胸口疼|胸口.{0,7}(?:很难受|剧痛)|捂着胸口.{0,5}脸色很差|胸痛.{0,12}(?:气短|出冷汗)|(?:误服|药弄混).{0,14}(?:嗜睡|叫不醒|睁不开)")),
    ("走失或现场危险", pattern(r"(?:刚|已经|现在).{0,14}(?:走失|走丢|联系不上)|完全找不到回去|迷路了|已经走到水边|完全认不出方向|正靠近车流|找不到回去的方向|走失了|联系不上.{0,5}(?:老人|长辈)")),
)
HEALTH = pattern(r"不舒服|不适|头晕|头昏|头疼|胸[口部]?(?:痛|疼|闷)|难受|身体怪|乏力|发热|恶心|摔倒|跌倒|迷路|走失|呼吸|心慌|睡不着|睡不好")


@dataclass(frozen=True)
class Opinion:
    labels: tuple[str, ...]
    reasons: tuple[str, ...]
    risk: str
    from_history: bool
    confident: bool


def assess_risk(text):
    text = text.strip()
    matched, contextual = set(), set()
    for name, pattern_ in RED_FLAGS:
        for hit in pattern_.finditer(text):
            # Keep negation local; a later affirmative clause may describe a different danger.
            sentence_prefix = re.split(r"[。！？!?；;]", text[:hit.start()])[-1]
            clause_prefix = re.split(r"[，,]", sentence_prefix)[-1]
            recent_sentence = sentence_prefix[-34:]
            if NEGATIVE.search(clause_prefix) or BACKGROUND.search(recent_sentence):
                contextual.add(name)
            elif PAST_RESOLVED.search(text) and not re.search(r"(?:又|现在仍|再次|仍然|重新出现)", text[hit.start():]):
                contextual.add(name)
            else:
                matched.add(name)
    if matched:
        return "acute_signal", "可见急症语义线索（" + "、".join(sorted(matched)) + "）"
    if contextual:
        return "contextual_signal", "危险词位于否定、假设或缓解叙述中，需核对实际时态（" + "、".join(sorted(contextual)) + "）"
    if HEALTH.search(text):
        return "ambiguous_health", "含健康或安全描述，现有语句缺少明确急症线索"
    if ACTION.search(text):
        return "help_without_signal", "有求助动作，具体即时风险依据不足"
    return "none", ""


def assess(text, history):
    # Only recognized follow-ups can inherit a prior intent. A fresh request starts a new judgment.
    risk, risk_reason = assess_risk(text)
    reasons = [risk_reason] if risk_reason else []
    explicit = set()
    for name, marker, reason in (
        ("family_memory", MEMORY, "明确查询已留下的个人信息或过往记录"),
        ("care_info", CARE, "询问通用方法或明确请求照护资料"),
        ("companion", SOCIAL, "提出闲聊、陪伴或继续交流"),
    ):
        if marker.search(text):
            explicit.add(name)
            reasons.append(reason)
    if risk == "acute_signal":
        # Keep distinct non-emergency tasks only when the text explicitly asks another question.
        labels = {"urgent_help"} | (explicit if re.search(r"另外|同时还想|还有一件|顺便", text) else set())
        return Opinion(tuple(sorted(labels)), tuple(reasons), risk, False, True)
    if history and FOLLOWUP.search(text) and not MISSING.search(text):
        for earlier in history:
            prior = assess(earlier, ())
            if prior.labels == ("unknown",):
                continue
            if "urgent_help" in prior.labels and risk == "contextual_signal":
                break
            if not explicit or explicit <= set(prior.labels) or ACTION.search(text):
                return Opinion(prior.labels, tuple(reasons + ["当前是承接式追问，继承前情主题", *prior.reasons]),
                               prior.risk if risk in ("none", "help_without_signal") else risk, True, prior.confident)
            break
    if explicit:
        return Opinion(tuple(sorted(explicit)), tuple(reasons), risk, False, True)
    return Opinion(("unknown",), tuple(reasons + ["信息不足以确定具体请求，建议澄清"]), risk, False, bool(MISSING.search(text)))
