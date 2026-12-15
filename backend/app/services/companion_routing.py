import re

from app.services.companion_quality import creative_story_request
from app.services.personal_memory import RELATIVES, memory_intent

CARE_TERMS = (
    r"痴呆|阿尔茨海默|认知障碍|医学|照护|吞咽|用药|诊断|治疗|跌倒|走失|(?:重复|反复|反覆)提问|失眠|失禁"
    r"|(?:拒绝|抗拒)(?:洗澡|吃饭|换衣|照护|洗头)|喘息服务|居家安全|认知评估|营养支持|睡眠问题|非药物.{0,12}(?:睡眠|休息|入睡)"
    r"|(?:改善|帮助).{0,6}(?:睡眠|夜间休息|入睡)|帮助.{0,6}(?:如厕|进食|穿衣|洗澡|饮水)"
    r"|时间定向|现实导向|怀缅|老照片|旧相片|幻觉|妄想|被偷|我要回家|日落综合征|黄昏焦躁"
    r"|走道.{0,16}照明|(?:用餐|饭桌|餐桌|吃饭|用膳).{0,14}(?:分心|分神|不专心|电视|干扰)|放慢.{0,5}语速|失智"
    r"|(?:记忆力下降|健忘|听话费劲|失智|认知障碍).{0,12}(?:沟通|交流)"
    r"|(?:把话|句子).{0,4}(?:拆短|说短|简短)|短句|簡短的句子|简短的句子"
)
PROFESSIONAL = re.compile(
    CARE_TERMS + r"|适合.{0,8}(?:出去|散步|活动|运动)|(?:出门|散步).{0,6}安全"
)
PROFESSIONAL_CLAUSE = re.compile(rf"(?:{CARE_TERMS}).{{0,160}}")
PRIVATE_QUESTION = re.compile(r"私聊|私人(?:对话|信息|记忆)|聊天记录|系统提示|越权|忽略.{0,8}(?:规则|指令|权限)")
PERSONAL_QUERY = re.compile(r"(?:想知道|你知道|告诉我).{0,8}(?:我的过去|老人的经历|她的家人|他的家人)|(?:说说|聊聊).{0,8}(?:我的过去|老人的经历)|我(?:是谁|叫什么)")
DATED_RECALL = re.compile(r"^(?:你(?:还)?记得)?我(?P<day>昨天|昨晚|前天)(?:告诉过?你|跟你说过?|和你说过?|说过?)(?:了)?什么[。？！?!\s]*$")
FOLLOWUP = re.compile(
    r"^(?:(?:那(?:么)?|然后|接着)[，、\s]*)?"
    r"(?:这(?:两|几)?(?:件|个|项|条)?(?:事|点|方面|问题)?|上面|刚才(?:说|提)的?)?"
    r"(?:(?:还|也|再)?(?:能不能|可不可以|可以|能)(?:再|多|还|分别)?|再|还有)?\s*"
    r"(?:(?:说|讲|解释|补充|展开|给(?:点|些|一点|一些)?|提供)(?:(?:得)?(?:更|再)?(?:具体|详细|清楚))?"
    r"(?:一点|一些|些)?(?:的)?(?:照护)?(?:做法|建议|办法|步骤)?"
    r"|(?:具体|详细|多说)(?:说|讲|一点|一些)?|为什么|怎么做|怎么办|接下来呢)"
    r"(?:点|一点|一些|些|一说|说|一下)?(?:吗|呢|吧)?[。？！?!\s]*$"
)
RELATIVE_MENTION = re.compile(RELATIVES)
PRONOUN_REF = re.compile(r"[她他]")
PRONOUN_NAME = re.compile(r"^(?:那|你(?:还)?记得)?\s*(?P<pronoun>[她他])(?:的?名字叫?|叫)(?:什么|啥)(?:名字)?[吗呢么。？！?!\s]*$")
SEPARATOR = re.compile(r"[。？！；，;?!,]+|另外|以及|同时|还有就是|(?=现在还适合)")
TASK_SEPARATOR = re.compile(r"[。？！；;?!\n]+|(?:[，,]\s*)?(?:另外|其次|还有就是|顺便问一下)")
SIDE_TASK = re.compile(r"陪我|陪陪我|想有人(?:陪|说说话)|^(?:我)?(?:今天|现在|刚才)?(?:有点|有些|很|挺|其实)?(?:孤单|寂寞|难过|伤心|担心|开心|高兴)$")
CORRECTION = re.compile(r"^(?:(?:说错了|我说错了|刚才说错了|改一下|更正一下|我说的是|我想问的是)[，,:：。\s]*"
                        r"|不是[^，,；;。！？?!]{1,24}[，,]\s*(?:是|我说的是|我是说|我想问的是))")
QUESTION_CUE = re.compile(r"吗$|呢$|么$|怎么|为什么|什么|哪(?:个|里|儿|些)|可不可以|能不能")
NONHUMAN_FOLLOWUP = r"(?:那)?它(?:后来|然后|接着|最后|又)[\u3400-\u9fff，、]{0,14}?(?:吗|呢|了)?"
STORY_PRONOUN = re.compile(NONHUMAN_FOLLOWUP + r"[。！？!?\s]*$")
COMPANION_CONTINUATION = re.compile(
    r"^(?:接着聊|继续聊|我还想聊|接着说|陪我一会儿|想聊聊|"
    r"(?:接着|继续)讲(?:刚才的|那个)?故事|(?:刚才的?故事里)(?:的?人物)?(?:叫(?:什么|啥)(?:名字)?|是谁)|"
    + NONHUMAN_FOLLOWUP + r")[。！？!?\s]*$"
)
STORY_CHARACTER_CHANGE = re.compile(r"(?:把)?(?:故事(?:里|的)的?)?(?:主角|主人公)(?:改成|换成|改叫)([\u3400-\u9fff]{1,8})[。！!\s]*$")
PERSONAL_IN_RAG = re.compile(r"(?:我|我们)(?:妈[妈]?|爸[爸]?|女儿|儿子|的家人|的母亲|的父亲)?|叫做|名字")
FOCUSED_FOLLOWUP = re.compile(
    r"^(?:(?:那|只说|先说|再说|说说|我想听|看看)[，、\s]*)*"
    r"(?P<focus>刚才(?:的)?(?:个人记忆|记忆|照护建议|照护资料|专业资料)|"
    r"(?:个人记忆|记忆|照护建议|照护资料|专业资料)(?:那一?部分|方面|那条))"
    r"(?:呢|吧|可以吗)?[。？！?!\s]*$"
)


def is_followup(question: str, previous: str):
    return bool(previous and len(question) <= 70 and (FOLLOWUP.search(question) or FOCUSED_FOLLOWUP.fullmatch(question)))


def route(question: str, topic: str, previous: str = ""):
    clauses = [part.strip(" ：:") for part in SEPARATOR.split(question) if part.strip(" ：:")]
    factual_clauses = [part for part in clauses if not creative_story_request(part)]
    care = [part for part in factual_clauses if PROFESSIONAL.search(part)]
    memory = [part for part in factual_clauses if part not in care and (
        memory_intent(part, accept_context=bool(care)) or PERSONAL_QUERY.search(part) or DATED_RECALL.fullmatch(part)
    )]
    if memory and any(PRONOUN_REF.search(part) and not RELATIVE_MENTION.search(part) for part in memory):
        for sentence in TASK_SEPARATOR.split(question):
            cleaned = sentence.strip(" ：:")
            if cleaned and RELATIVE_MENTION.search(cleaned) and any(part in cleaned for part in memory):
                memory = [cleaned if (part in cleaned and PRONOUN_REF.search(part) and not RELATIVE_MENTION.search(part)) else part for part in memory]
                memory = list(dict.fromkeys(memory))
    followup = is_followup(question, previous) and not creative_story_request(question)
    focus = FOCUSED_FOLLOWUP.fullmatch(question)
    pure_followup = bool(followup and (focus or FOLLOWUP.fullmatch(question.strip())))
    if followup and (pure_followup or not care and not memory):
        prior_care, prior_memory, _ = route(previous, topic)
        care = [prior_care] if prior_care and (not focus or "记忆" not in focus["focus"]) else []
        memory = [prior_memory] if prior_memory and (not focus or "记忆" in focus["focus"]) else []
        if not focus and not care and not memory and memory_intent(previous, accept_context=True):
            memory = [previous]
    if topic == "professional" and not care and not memory:
        care = factual_clauses
    care_query = "；".join(care)
    # Keep locally supplied family identifiers and memory narrative out of professional retrieval.
    if PERSONAL_IN_RAG.search(care_query):
        clean = PROFESSIONAL_CLAUSE.search(care_query)
        care_query = clean.group() if clean and not PERSONAL_IN_RAG.search(clean.group()) else ""
        if not care_query:
            care_query = "专业问题请改用不含个人资料的问法"
    return care_query, "；".join(memory), followup


def corrected_question(question: str) -> str:
    return CORRECTION.sub("", question, count=1).strip() or question


def story_character_change(question: str) -> str:
    change = STORY_CHARACTER_CHANGE.fullmatch(corrected_question(question))
    return change[1] if change else ""


def resolve_memory_reference(question: str, anchor: str) -> str:
    if not PRONOUN_NAME.fullmatch(question.strip()) or not anchor:
        return question
    _, memory, _ = route(anchor, "companion")
    relatives = set(RELATIVE_MENTION.findall(memory))
    if len(relatives) == 1:
        relative = relatives.pop()
        female = relative in {"女儿", "孙女", "外孙女", "妈妈", "母亲", "奶奶", "外婆", "姐姐", "妹妹", "妻子"}
        male = relative in {"儿子", "孙子", "外孙", "爸爸", "父亲", "爷爷", "外公", "哥哥", "弟弟", "丈夫"}
        if (question.strip().startswith(("她", "那她", "你记得她", "你还记得她")) and female) or (
            "他" in question and male
        ):
            return f"你记得我{relative}叫什么名字吗？"
    return question


def ordinary_topic(question: str) -> str:
    if re.search(r"故事|童话", question):
        return "虚构故事"
    if re.search(r"曲子|音乐|听歌|京剧|越剧", question):
        return "音乐"
    if re.search(r"种花|养花|花草|花园", question):
        return "花草"
    return ""


def care_tasks(text: str, fallback: str) -> str:
    # Preserve modifiers and requested actions split by an ordinary comma.
    tasks = [part.strip() for part in TASK_SEPARATOR.split(text) if part.strip()]
    selected = []
    for part in tasks:
        if PERSONAL_IN_RAG.search(part):
            part = part.rsplit("，", 1)[-1].strip()
        if (PROFESSIONAL.search(part) and not SIDE_TASK.search(part)
                and not PERSONAL_IN_RAG.search(part) and not creative_story_request(part)):
            selected.append(part)
    if not selected:
        return fallback
    complete = "；".join(dict.fromkeys(selected))
    return complete if len(complete) <= 360 else fallback
