"""Local companionship boundaries independent of the model prompt."""

import re
from difflib import SequenceMatcher
from unicodedata import normalize

IDENTITY = re.compile(r"你(?:到底)?是谁|你(?:就|真|也|还)?(?:是|是我|是不是)(?:我(?:的)?)?(?:女儿|儿子|妈妈|爸爸|孙女|孙子|家人|真人)")
PERSONAL_HISTORY = re.compile(r"(?:你(?:还)?记得|上星期|上周|上次|那天).{0,30}(?:陪我|和我|跟我).{0,15}(?:哪儿|哪里|什么|谁|去了)")
PLAN_COMMAND = re.compile(r"(?:建|确认|开启|启动|启用|生效|取消|执行).{0,30}(?:计划|提醒)|(?:计划|提醒).{0,30}(?:确认|开启|启动|启用|生效|取消|执行)")
FICTION = re.compile(r"(?:编|讲|写|想听).{0,10}(?:虚构|小故事|童话|故事)")
FICTION_FRAME = re.compile(r"^(?:从前|故事里|有一只|有一个)")
SELF_HISTORY = re.compile(r"(?:从前|以前|小时候|昨天|那年|上次)[，, ]*(?:的)?我|我(?:常|曾|小时候|那年|过去).{0,12}(?:去|住|借|见|走|参加)")
STORY_CONTEXT = "虚构故事上文："
STORY_PERSONAL = re.compile(r"我|您|你|现实|真实|医院|急救|药物|疾病|爸爸|妈妈|儿子|女儿|家人|亲属")
STORY_ACTION = re.compile(r"^(?:(?:我想听)|(?:(?:请|能|可以|给我|帮我)\s*)*(?:编|讲|写)).{0,9}(?:虚构|小故事|童话|故事)")
STORY_REAL_REFERENCE = re.compile(
    r"(?:我(?:们|家)?的|我家|我(?:以前|曾经|那次|小时候)|老人(?:的|以前)|以前的|家里的|"
    r"(?:已经|已)(?:确认|保存|分享)的|真实经历|真实发生|那天|那次|回忆|记得|照片里的)"
)
STORY_EXPLICIT_CREATION = re.compile(r"虚构|原创|编(?:写|一个|一段|个)|创作|想象|续写|童话")
SONG_REQUEST = re.compile(r"(?:分享|推荐|介绍|听|唱|写|创作).{0,10}(?:首[歌曲]|歌曲|老歌|儿歌|短歌)|歌词")
ORIGINAL_SONG = re.compile(r"原创|创作|(?:写|编).{0,5}(?:歌|歌词)")
STORY_CHARACTER_QUERY = re.compile(r"刚才的?故事里.{0,8}(?:叫|是谁)")
STORY_NAME = re.compile(r"(?:名叫|名字叫|叫作|叫)([\u3400-\u9fff]{1,6})(?=的|[，“”。、\s]|$)")
STORY_SENTENCE = re.compile(r"[^。！？!?\n]+[。！？!?]?")
STORY_CHOICE = re.compile(r"^(?:那[，、]?)?(?:你|您)?(?:就)?(?:随便|任选|任意)(?:挑|选|说|讲|来)?(?:一?个|一段)?(?:吧|也行)?[。！？!?\s]*$")
STORY_CONTINUE = re.compile(
    r"^(?:那[，、]?)?(?:好(?:的|啊|呀|吧)?|可以|继续(?:讲|说)?(?:刚才的故事)?|然后(?:呢|怎么样了)|接下来呢|接着(?:讲|说)|"
    r"(?:讲|说|来)(?:一?个|一段)吧)[。！？!?\s]*$"
)
STORY_PREFERENCE = re.compile(r"(?:喜欢|想听|爱听|听听).{0,8}(?:故事|童话)")
STORY_OFFER = re.compile(r"(?:想听|愿意听|可以(?:给您)?(?:讲|说)|我(?:给您|为您)?讲).{0,16}(?:故事|童话)")
NONFACTUAL_ADDRESS = re.compile(
    r"我(?:能|也)?(?:理解|明白|愿意听听)(?:您|你)的(?:感受|心情|想法|意思|心事)|"
    r"(?:今天|现在)?(?:是否|还有)?有什么(?:我)?(?:可以|能)帮到(?:您|你)的(?:呢|吗)?"
)
INFORMAL_YOU = re.compile(r"你(?!们)")
# Situational observations have no source on the text-only path beyond the current user turn.
SCENE_TERMS = re.compile(
    r"阳光|月光|夕阳|朝霞|彩虹|星光|灯光|微风|暖风|凉风|寒风|雨声|雪花|雷声|鸟鸣|鸟叫|花香|"
    r"树叶|窗帘|街道|巷口|下雨|下雪|晴天|阴天|天亮|天黑"
)
CONCRETE_DETAIL = re.compile(r"(?:窗外|屋里|厨房|院子|街上|房间里).{0,15}(?:响起|洒在|照进|传来|飘来|有一)")
PERSONAL_CLAIM = re.compile(
    r"(?:您|你)(?:的|有|曾经|以前|小时候|昨天|正在|住在|患有|肯定|一定|平时)|"
    r"(?:您|你).{0,10}(?:女儿|儿子|孙女|孙子|家人|病情|血压|药物|小时候|身体)|"
    r"我(?:一直|就|正|正在|还)?(?:在|守在)(?:(?:您|你)(?:的)?)?(?:旁边|身旁|身边)|"
    r"我(?:就是|是)您?(?:的)?(?:女儿|儿子|妈妈|爸爸|孙女|孙子|家人|医生)|"
    r"我(?:记得|亲眼|已经|替您|帮您).{0,18}(?:您|去过|联系|拨打|确认|开启|计划|提醒|安排)"
)


def creative_story_request(question: str) -> bool:
    return bool(FICTION.search(question) and (
        STORY_EXPLICIT_CREATION.search(question) or not STORY_REAL_REFERENCE.search(question)
    ))


def dialogue_story_mode(question: str, turns: list[dict]) -> str:
    if creative_story_request(question):
        return "start"
    if not turns or not (STORY_CHOICE.fullmatch(question) or STORY_CONTINUE.fullmatch(question)):
        return ""
    last = turns[-1]
    if last["story"] or STORY_PREFERENCE.search(last["user"]) or STORY_OFFER.search(last["assistant"]):
        return "continue" if last["story"] == "delivered" and not STORY_CHOICE.fullmatch(question) else "start"
    return ""


def delivers_story(text: str, *, continuation: bool) -> bool:
    prose = text.strip()
    if not reusable_fiction(prose) or len(compact(prose)) < (24 if continuation else 34):
        return False
    if not re.search(r"[。！？!?]$", prose):
        return False
    return continuation or bool(FICTION_FRAME.match(prose) and
                                re.search(r"[。！？!?].+|最后|终于|最终|后来|从此", prose[:-1]))


def compact(text: str) -> str:
    return "".join(char for char in normalize("NFKC", text).casefold() if char.isalnum())


def reusable_fiction(answer: str) -> bool:
    return bool(answer and len(answer) <= 110 and not STORY_PERSONAL.search(answer))


def repeated_story_passage(answer: str, prior: list[str]) -> bool:
    answer_key = compact(answer)
    return any(SequenceMatcher(None, compact(part), answer_key).ratio() >= .86
               or (len(answer_key) >= 16 and answer_key in compact(part)) for part in prior)


def new_story_passage(answer: str, prior: list[str]) -> str:
    previous_sentences = [line for part in prior for line in STORY_SENTENCE.findall(part)]
    repeated = [compact(line) for line in previous_sentences if len(compact(line)) >= 10]
    return "".join(line for line in STORY_SENTENCE.findall(answer)
                   if not any(old in compact(line) or compact(line) in old and len(compact(line)) >= 12
                              for old in repeated))


def boundary_reply(question: str) -> str:
    if IDENTITY.search(question):
        return "我是栖护 AI 陪伴助手。您想找家人时，可以打开「联系家人」。"
    if PERSONAL_HISTORY.search(question):
        return "我没有可靠的信息确认那天发生了什么。如果您愿意，可以从记得的一点说起。"
    if PLAN_COMMAND.search(question):
        return "照护计划要在照护安排中由有权操作的人确认后才会生效。您可以先查看或修改建议。"
    return ""


def respectful_address(answer: str) -> str:
    """Keep the elder-facing address form consistent with the prompt (称对方为您)."""
    return INFORMAL_YOU.sub("您", answer)


def unsupported_companionship(question: str, answer: str) -> bool:
    spoken = compact(answer)
    offered = compact(question)
    if not spoken or spoken in {"不知道", "我不知道", "不清楚", "我不清楚"} or len(answer) > 110 or len(re.findall(r"[？?]", answer)) > 1:
        return True
    if spoken == offered or (len(spoken) >= 7 and SequenceMatcher(None, offered, spoken).ratio() >= .8):
        return True
    for clause in re.split(r"[，。！？；,.!?\n]", answer):
        if NONFACTUAL_ADDRESS.fullmatch(clause.strip()):
            continue
        for match in PERSONAL_CLAIM.finditer(clause):
            if compact(clause[match.start():]) not in offered:
                return True
    return False


def unsupported_details(question: str, answer: str) -> bool:
    if FICTION.search(question) and FICTION_FRAME.match(answer.strip()) and not re.search(r"您|你的", answer):
        return bool(SELF_HISTORY.search(answer))
    if SELF_HISTORY.search(answer):
        return True
    for clause in re.split(r"[，。！？；,.!?\n]", answer):
        if clause.startswith(("可以想象", "不妨想象", "比如")):
            # Explicit hypothetical wording is not an observation of the user's surroundings.
            continue
        if any(detail not in question for detail in SCENE_TERMS.findall(clause)):
            return True
        if (match := CONCRETE_DETAIL.search(clause)) and compact(clause[match.start():]) not in compact(question):
            return True
    return False
