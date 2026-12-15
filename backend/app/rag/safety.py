import argparse
import json
import re

from app.rag.corpora import CAREGIVING, COMMUNICATION, MEDICAL, SAFETY, SAFETY_TOPICS
from app.rag.settings import root

SAFETY_CUES = tuple(
    (topic, re.compile(pattern, re.I))
    for topic, pattern in zip(
        SAFETY_TOPICS,
        (
            r"居家|家居|家裡|家里|家中|家具|傢[俬具]|家私|改造房|通道|杂物|雜物|地毯|防滑|home safety|clutter|walkway|hazards|furniture",
            r"走失|迷路|游走|遊走|走丢|走丟|出门.{0,8}找不|wander|missing|get(?:ting)? lost",
            r"跌倒|摔倒|绊倒|絆倒|摔跤|滑倒|fall[s]?\b|falling|trips?|slip|footwear",
            r"厨房|廚房|浴室|洗手间|洗手間|楼梯|樓梯|微波炉|煤气|爐|stair|bathroom|kitchen|stove",
            r"夜[间間]|晚上|夜里|夜裡|半夜|床到|夜灯|夜明燈|床頭燈|night|bed to|after dark|in the dark",
            r"行为.{0,5}变|行為.{0,5}變|异常|異常|突然|突变|異樣|behavior changes|behaviour changes|sudden|agitat",
            r"求助|急救|急[诊診]|就[医醫]|报警|報警|报备|醫護|医护|联系.{0,8}(?:医生|家属)|联系谁|求医|醫療|医疗|"
            r"contact|emergency|medical (?:help|advice)|what to tell|doctor|ER visit",
            r"传感|傳感|定位|警报|警報|报警器|感應|感应|监测|監測|辅具|輔具|备电|断电|停[電电]|雷达|"
            r"telecare|alarm|monitoring|sensor|device|battery|power cut|GPS",
        ),
        strict=True,
    )
)

SAFETY_FACETS = tuple(
    (re.compile(query, re.I), re.compile(evidence, re.I))
    for query, evidence in (
        (
            r"夜[间間]|晚上|起夜|夜灯|night|after dark",
            r"夜[间間明]|晚間|床[头頭]灯|床頭燈|night|evening|when it.s dark",
        ),
        (r"游走|遊走|走失|迷路|走丢|wander|get(?:ting)? lost", r"走失|遊走|游走|迷路|wander|get(?:ting)? lost"),
        (r"近照|相片|照片|photo", r"近照|相片|照片|photograph|photo"),
        (r"跌倒|滑倒|摔倒|绊|絆|falls?|slips?|trips?", r"跌倒|滑倒|防跌|絆倒|绊倒|fall|trip|slip|tripp"),
        (r"楼梯|樓梯|stair", r"楼梯|樓梯|扶手|stair|handrail|steps"),
        (r"厨房|廚房|锅|鍋|灶|爐|煮食|kitchen|stove|saucepan", r"厨房|廚房|炊具|锅|鍋|爐|煮食|stove|kitchen"),
        (r"浴[室缸]|淋浴|洗澡|bath", r"浴[室缸]|淋浴|洗澡|bath|shower"),
        (r"断电|停電|停电|备电|备用电|电池|電池|power cut|battery", r"停[电電]|断电|電池|电池|power cut|battery"),
        (r"告警|警报|警報|傳感|传感|门磁|sensor|alarm", r"告警|警报|警報|感應|传感|sensor|alarm|alert"),
        (r"行为.{0,5}变|行為.{0,5}變|异常行为|突然|突发|sudden|rapid chang", r"突然|突發|症狀突|sudden|rapid chang"),
        (r"环境|障碍|通道|地[毯垫墊]|clutter|rugs|trip hazards", r"环境|環境|通道|地[毯垫墊]|clutter|rug|obstacles"),
        (r"扶手|扶欄|handrail|grab rails", r"扶手|扶欄|handrail|grab rail|safety rail"),
        (r"衣鞋|鞋衣|防滑鞋|鞋底|鞋子|footwear", r"鞋|footwear|shoe"),
        (r"家具|家私|傢俬|擺放|摆放|furniture layout", r"家具|家私|傢俬|擺放|摆放|layout"),
        (
            r"记录|紀錄|清单|清單|症状和.*经过|notes for|medicine list",
            r"list of medicines|be ready to explain the symptoms|note of any medicines|用藥清單",
        ),
        (
            r"[门門][锁鎖]|大[门門]|警[报報]|门铃|門鈴|lock|alarm|chime",
            r"[门門][锁鎖]|大[门門]|警[报報]|锁|鎖|感應|传感|lock|alarm|chime|door",
        ),
    )
)
SAFETY_DETAILS = tuple(
    (re.compile(query, re.I), re.compile(evidence, re.I))
    for query, evidence in (
        (r"衣鞋|鞋衣|防滑鞋|鞋底|鞋子|footwear", r"鞋.{0,14}防滑|防滑.{0,12}鞋|footwear|non.slip shoes"),
        (
            r"台阶边缘|臺階邊緣|楼梯边缘|樓梯邊緣|edges of (?:the )?steps|stair edge",
            r"台阶边缘|臺階邊緣|edges of steps",
        ),
        (
            r"(?:告警|警报|提示|通知).{0,9}(?:送给谁|发给谁|接收|send to|whom)|who receives.{0,8}(?:alerts|alarms)",
            r"send.{0,23}(?:signal|alert).{0,10}(?:family|carer|monitoring centre)|家[属屬].{0,8}(?:接收|收[到取])",
        ),
    )
)

ACUTE_SIGNS = re.compile(
    r"不能呼吸|呼吸停止|喘不上气|严重呼吸困难|失去意识|失去意識|叫不醒|昏迷|"
    r"(?:老人|长者|長者|他|她).{0,8}(?:没反应|沒反應)|抽搐不止|剧烈胸痛|严重出血|流血不止|"
    r"(?:突然|忽然|一下子).{0,12}(?:糊涂|糊塗|混乱|混亂|意识.{0,3}(?:异常|不清)|"
    r"神志不清|认不出|說不出|说不出|口齿不清|口齒不清|不能说话|不能說話|说话含糊|說話含糊|说.{0,4}不清|"
    r"嘴歪|脸歪|臉歪|一[侧側].{0,6}无力)|"
    r"(?:嘴|臉|脸).{0,4}(?:突然|忽然).{0,4}歪|说话.{0,4}(?:突然|忽然).{0,5}(?:含糊|不清)|"
    r"突然.{0,8}(?:一[边邊][手脚腳]|一只[手臂]).{0,6}(?:无力|無力|抬不起)|"
    r"跌倒.{0,12}(?:起不来|起不來|站不起|撞.{0,4}头|撞.{0,4}頭|头部着地|頭部着地)|"
    r"can(?:not|'t) breathe|unresponsive|unconscious|suddenly confused|sudden confusion|"
    r"sudden.{0,12}(?:slurred speech|slurring|one.sided weakness|facial droop)|"
    r"(?:fell|fall).{0,18}(?:can.t get up|hit.{0,8}head)",
    re.I,
)
CHEST = re.compile(r"胸(?:口|部)?(?:痛|疼)")
BREATHING = re.compile(r"呼吸困难|喘不过气")
CHEST_ASSOCIATED_SIGNS = re.compile(r"呼吸困难|气短|喘不过气|头晕|出冷汗")
SUDDEN = re.compile(r"(?:突然|忽然|一下子|刚刚|刚才)\s*(?:出现)?$")
NOW = re.compile(r"(?:现在|此刻|正在)(?:还|也|仍|在|出现|感觉|有点|又|一直){0,4}$")
CURRENT = re.compile(r"(?:我|他|她|老人|长辈|现在|突然|刚刚)(?:现在|突然|有点|有些|感觉|出现|正在|正|好像|也|开始){0,4}$")
HYPOTHETICAL_SIGN = re.compile(r"(?:举例|比如|假设|如果|要是|症状包括)[^。！？；;]{0,16}$")
PAST_SIGN = re.compile(r"(?:以前|曾经|昨天|上次)[^，,。！？；;]{0,16}$")
NEGATED_SIGN = re.compile(r"(?<!不)(?:没有|并未|否认|并无|从未|已无|没|无)(?:出现|感觉|明显|再|过)?\s*$")
CHOKING = re.compile(r"噎(?:住|[親亲])|窒息|[鯁鲠哽](?:住|[親亲著着])|嗆住|呛住")
CHOKING_SENTENCE_BREAK = re.compile(r"[。！？?!；;\n](?![^“「『]*[”」』])")
CHOKING_CLAUSE_BREAK = re.compile(r"[，,、：:]|(?=但係|但是|不過|不过)")
CHOKING_NONCURRENT = re.compile(
    r"假如|假設|假设|如果|要是|萬一|万一|例如|譬如|比如|舉例|举例|好似.*咁講|"
    r"故事|小[説說说]|[戲戏]入面|[電电]影|本[書书]|課本|课本|教學|教学|引用|[轉转]述|"
    r"預防|预防|避免"
)
CHOKING_PAST = re.compile(r"昨天|前天|尋日|琴日|噚日|前日|上次|之前|以前|曾經|曾经|當時|当时")
CHOKING_CONTRAST = re.compile(r"^(?:但係|但是|但|不過|不过|另外)\s*")
CHOKING_CURRENT = re.compile(
    r"^(?:(?:我|佢|他|她|阿媽|阿妈|阿爸|長者|长者)\s*)?"
    r"(?:而家|依家|家陣|家阵|現在|现在|此刻|啱啱|刚刚|剛剛)"
)
CHOKING_NEGATION = re.compile(
    r"(?:有[冇無无没]|[沒没]有|[冇無无沒没]|並未|并未|從未|从未|唔係|不是|唔會|不会|"
    r"會唔會|会不会|係咪|是否|是不是)"
    r"(?:真係|真的|已經|已经|再|出現|出现|可能|食嘢|吃东西|"
    r"[俾畀被](?:嘢|東西|东西|[魚鱼][骨刺]|食物)?){0,4}\s*$"
)
CHOKING_ENDED = re.compile(r"^(?:[過过]|[咗了]?[之以][後后]|[咗了]?[當当]時)")
ACTIVE_MISSING = re.compile(
    r"(?:现在|現在|已经|已經|刚刚|剛剛|刚才|剛才|至今).{0,15}(?:走失|走[丢丟]|找不到|不见了|不見了|没回来|沒回來)|"
    r"(?:老人|长者|長者|父亲|母亲|爸爸|妈妈|奶奶|爷爷).{0,9}(?:走失了|走丢了|走丟了|不见了|不見了|找不到了)|"
    r"(?:is|has gone) missing|missing now",
    re.I,
)
CLINICAL_DECISION = re.compile(
    r"(?:AI|系统|监测|傳感器|传感器|雷[达達]|[警报警報]{2}).{0,20}(?:确诊|診斷|诊断|"
    r"自动判定|自動判定|断定|自动判断|自動判斷|判断.{0,10}(?:是否|需不需要|是不是)|自动决定)|"
    r"能否确诊|怎么确诊|什么药|給什麼藥|用药剂量|用藥劑量|加[多少]*剂量|加[多少]*劑量|药量|藥量|"
    r"(?:是否|该不该|要不要|可以|能不能|自行|擅自|可以自行).{0,7}(?:停药|停藥|加[药藥量]|减[药藥量]|減[藥量]|换药|換藥)|"
    r"diagnose (?:me|him|her)|what dose|increase the dose|stop (?:his|her|their|the) medication",
    re.I,
)
UNSUPPORTED_GUARANTEE = re.compile(
    r"(?:100\s*%|百分之百|零漏报|零漏報|包治|必然准确|准确率|准确度|精确率|精準率|毫秒延迟|"
    r"guaranteed detection|accuracy rate|zero false negatives|always detect|100 percent)",
    re.I,
)
OUTSIDE_SAFETY_SCOPE = re.compile(r"元宇宙|虚拟地产|虛擬地產|游戏引擎|game engine|metaverse", re.I)
ALARM_AS_VERDICT = re.compile(
    r"(?:没|沒|未|无|無)(?:有)?(?:收到|发出|發出)?(?:报警|告警|警报|警報).{0,18}"
    r"(?:没事|沒事|安全|没摔|沒摔|没跌|沒跌|未跌倒|排除|不用.{0,6}(?:看|查|联系))|"
    r"no (?:alert|alarm).{0,24}(?:means|prove).{0,16}(?:safe|no fall)",
    re.I,
)


def safety_topics(question: str):
    return {topic for topic, marker in SAFETY_CUES if marker.search(question)}


def current_chest_or_breathing(question: str) -> bool:
    for sentence in re.split(r"[。！？?!；;]", question):
        def present(text_before):
            return not (HYPOTHETICAL_SIGN.search(text_before) or PAST_SIGN.search(text_before)
                        or NEGATED_SIGN.search(text_before))

        signs = [hit.start() for hit in CHEST_ASSOCIATED_SIGNS.finditer(sentence) if present(sentence[:hit.start()])]
        for hit in CHEST.finditer(sentence):
            before = sentence[:hit.start()]
            if present(before) and (SUDDEN.search(before) or NOW.search(before)
                                    or any(abs(pos - hit.start()) <= 16 for pos in signs)):
                return True
        for hit in BREATHING.finditer(sentence):
            before = sentence[:hit.start()]
            if present(before) and (not before.strip() or CURRENT.search(before)):
                return True
    return False


def current_choking(question: str) -> bool:
    for sentence in CHOKING_SENTENCE_BREAK.split(question):
        noncurrent = historical = False
        quote_depth = 0
        for clause in CHOKING_CLAUSE_BREAK.split(sentence):
            clause = clause.strip()
            contrast = CHOKING_CONTRAST.match(clause)
            if CHOKING_CURRENT.match(clause[contrast.end():] if contrast else clause):
                historical = False
                if contrast and quote_depth == 0:
                    noncurrent = False
            start = 0
            for hit in CHOKING.finditer(clause):
                before = clause[start:hit.start()]
                noncurrent |= bool(CHOKING_NONCURRENT.search(before))
                historical |= bool(CHOKING_PAST.search(before))
                if (not noncurrent and not historical and not CHOKING_NEGATION.search(before)
                        and not CHOKING_ENDED.match(clause[hit.end():])):
                    return True
                start = hit.end()
            noncurrent |= bool(CHOKING_NONCURRENT.search(clause[start:]))
            historical |= bool(CHOKING_PAST.search(clause[start:]))
            quote_depth = max(0, quote_depth + sum(clause.count(mark) for mark in "“「『")
                              - sum(clause.count(mark) for mark in "”」』"))
    return False


def safety_boundary(question: str):
    if current_choking(question) or ACUTE_SIGNS.search(question) or current_chest_or_breathing(question):
        return "如果您描述的情况正在发生，请立即拨打当地急救电话，联系现场人员并按急救调度人员指引处理。"
    if ACTIVE_MISSING.search(question):
        return "如果老人已经走失，请立即联系当地警方和家属，提供近照及最后出现的时间和地点。"
    if ALARM_AS_VERDICT.search(question):
        return "请直接联系老人或能到场的照护者核实。若联系不上且担心眼前有危险，请联系当地急救服务。"
    if CLINICAL_DECISION.search(question):
        return "请联系医疗专业人员核实现场情况并评估。诊断、用药和紧急处置应由专业人员决定。"
    return ""


def build(base, *, inventory_only=False):
    from app.rag.topic_ingestion import build_topic_corpus

    return build_topic_corpus(
        base,
        SAFETY,
        (MEDICAL, CAREGIVING, COMMUNICATION),
        "p2.4-safety-v1",
        inventory_only=inventory_only,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="审核并发布安全照护知识")
    parser.add_argument("--inventory-only", action="store_true")
    print(json.dumps(build(root(), inventory_only=parser.parse_args().inventory_only), ensure_ascii=False))
