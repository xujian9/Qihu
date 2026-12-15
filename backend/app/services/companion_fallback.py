"""Local, non-diagnostic responses for conversational wellbeing and companionship."""

import re

from app.services.companion_quality import FICTION, SONG_REQUEST

HEALTH_CONCERN = re.compile(
    r"^(?:(?:你好|您好(?:呀)?|嗯+|唉+)[，,。\s]*)*(?:我|自己|老人|长辈)?"
    r"(?:今天|现在|这会儿|这会|刚才|刚刚|又|还是|有点儿?|有些|感觉|觉得|很|最近|本人|人|身上|身体|身子|有一点儿?){0,9}"
    r"(?P<symptom>不(?:太|大|怎么)?舒服|不适|不好受|难受|头晕|头昏|晕乎乎|晕晕的|头(?:有点儿?|有些|很)?(?:痛|疼))"
)
HEALTH_FOLLOWUP = re.compile(
    r"^(?:(?:是|我|大概)?(?:刚(?:刚|才)?|现在|今早|今天|昨晚|昨天|这两天|"
    r"[一二两三四五六七八九十半\d]+(?:个小时|分钟|小时|天)前)"
    r"(?:才|就)?(?:开始|有的|出现|这样的)?(?:了|的|吧)?"
    r"|(?:那[，、\s]*)?(?:该|现在)?怎么办(?:呢)?|(?:还|还是|现在还)没(?:好|缓解)(?:呢|啊)?)"
    r"[。！？!?\s]*$"
)
HEALTH_CONTEXT = "wellbeing-clarification"
HEADACHE_CONTEXT = "wellbeing-headache"
HEADACHE_ACK = re.compile(r"^(?:那[，,\s]*)?你(?:知道|听到了?)吗[。！？!?\s]*$")
COLLOQUIAL_BREATHING = re.compile(r"透不过气(?:来)?|喘不上来气|吸不上气")
UNWELL = re.compile(r"^(?:我这|我)(?:会儿|人|身体|身子)?(?:有点|很)?不得劲[。！!\s]*$")
SLEEP_CONCERN = re.compile(r"^(?:我|老人|长辈)?(?:今晚|昨晚|今天|现在|最近|还|总|一直|又|有点|怎么也){0,6}(?:睡不着|睡不著|睡不好|很难入睡)[啊呀了。！!？?\s]*$")
FAMILY_FEELING = re.compile(r"^我(?:今天|现在|有点|很|特别|好)?想(?:我的?)?(?:女儿|儿子|家人|孩子|孙子|孙女|妈妈|爸爸)(?:了|呀|啊)?[。！!\s]*$")
POSITIVE_FEELING = re.compile(r"^我(?:今天|现在|最近)?(?:也|很|挺|特别|真|好|非常|有点)?(?:开心|高兴|快乐|心情不错)[了呀啊。！!\s]*$")
LONELY = re.compile(
    r"^(?:我)?(?:今天|现在|最近|这会儿|这两天)?(?:感觉|觉得)?(?:有点儿?|有些|很|挺|好|特别)?"
    r"(?:孤单|寂寞|冷清|没人说话)[了呀啊。！!\s]*$"
)
GREETING = re.compile(r"^(?:你好(?:呀|啊|哇)?|您好|早上好|早安|中午好|下午好|晚上好|晚安)[，,。！!\s]*$")

WELLBEING_DANGER = "如果您现在胸痛、呼吸困难、快要晕倒，或突然说不清话，请立即拨打当地急救电话。"


def wellbeing_check(question: str) -> str:
    """Handle direct symptom statements before memory, retrieval or model dispatch."""
    match = HEALTH_CONCERN.match(question.strip())
    if not match and not UNWELL.fullmatch(question.strip()):
        return ""
    if match and match["symptom"].startswith("头") and match["symptom"].endswith(("痛", "疼")):
        return ("听到您说头有点疼。是从什么时候开始的？现在还疼吗？"
                "如果是突然出现的剧烈头痛，或同时说不清话、手脚无力，请立即拨打当地急救电话。")
    if match and match["symptom"] in ("头晕", "头昏", "晕乎乎", "晕晕的"):
        return (
            "您有点头晕。请先在安全的地方坐下，先别独自走动。"
            + WELLBEING_DANGER
            + "头晕是什么时候开始的？如果一直没缓解或反复出现，请请家人帮您联系医生。"
        )
    return "听到您说不舒服了。您哪里不舒服？什么时候开始的？" + WELLBEING_DANGER + "如果不舒服一直没缓解，请告诉家人并联系医生。"


def wellbeing_followup(question: str, previous: str) -> str:
    if previous == HEADACHE_CONTEXT and (HEADACHE_ACK.fullmatch(question.strip()) or HEALTH_FOLLOWUP.fullmatch(question.strip())):
        return "听到了，您刚才说头疼。现在比刚才更疼了吗？如果一直没缓解，可以请家人陪您联系医生。"
    if previous != HEALTH_CONTEXT or not HEALTH_FOLLOWUP.fullmatch(question.strip()):
        return ""
    return "我听到了。您现在最明显的是哪里不舒服？身边有人可以陪您吗？" + WELLBEING_DANGER


def companionship_reply(question: str) -> str:
    question = question.strip()
    if GREETING.fullmatch(question):
        return "您好！我在。您今天想聊些什么？"
    if POSITIVE_FEELING.fullmatch(question):
        return "很高兴听到您今天开心。愿意和我说说，发生了什么好事吗？"
    if FAMILY_FEELING.fullmatch(question):
        return "您想家人了。要是您愿意，可以用上方的「联系家人」，也可以和我聊聊您想念的人。"
    if SLEEP_CONCERN.fullmatch(question):
        return "睡不着会让人觉得难熬。您是刚躺下很久没睡着，还是醒来以后睡不回去？如果最近经常这样，或白天也受影响，可以请家人陪您咨询医生。"
    if LONELY.fullmatch(question):
        return "听到您觉得孤单，我在这里陪您。想和我说说今天的事，或者用上方的「联系家人」给家里人打个电话，都可以。"
    if re.search(r"陪我(?:聊|说)|和我聊聊|聊聊天|找人(?:聊|说)|想聊(?:两|几)句|说说话", question):
        return "好呀，我陪您聊一会儿。您想说说今天的事，还是聊聊平时爱做的事？"
    if re.search(r"^(?:我)?(?:以前|曾经|年轻时|从前).+", question) and not re.search(r"[？?]|吗|怎么|什么", question):
        return "谢谢您和我说起以前的事。那段日子里，有哪件事让您印象最深？"
    return "我在听。您愿意再说一点吗？可以先告诉我，您现在最想聊哪件事。"


def unavailable_companionship(question: str, reason: str) -> str:
    if reason in {"busy", "queue_timeout"}:
        return "本机还在处理其他对话，这条没有生成。请稍等再试。"
    if reason in {"call_limit", "token_budget"}:
        return "今天的文字模型用量已到上限。" + (
            "想听故事的话，您可以先和我聊聊喜欢哪类故事。" if FICTION.search(question) else
            "您也可以告诉我喜欢的歌手或曲风。" if SONG_REQUEST.search(question) else
            "您仍可查询照护资料和今日安排。"
        )
    if FICTION.search(question):
        return "这次没能讲完故事。您可以稍后再试，也可以先说说您喜欢哪类故事。"
    if SONG_REQUEST.search(question):
        return "这次没能给出歌曲推荐。您可以稍后再试，或告诉我喜欢的歌手。"
    return companionship_reply(question)
