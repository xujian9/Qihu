import re

HAN = re.compile(r"[\u3400-\u9fff]")

# Retrieval vocabulary only. These terms do not supply evidence or medical claims.
CONCEPTS = (
    ("阿尔茨海默病|阿兹海默病|阿茲海默病|alzheimer", "Alzheimer's disease"),
    ("额颞(?:叶)?|frontotemporal|\\bftd\\b", "frontotemporal dementia FTD"),
    ("路易体|lewy bod", "Lewy body dementia"),
    ("混合性痴呆|mixed dementia", "mixed dementia"),
    ("血管性痴呆|vascular dementia", "vascular dementia"),
    ("痴呆|失智|dementia", "dementia"),
    ("记忆|memory", "memory"),
    ("生活自理|日常生活|日常活动|daily (?:life|function|activit|task)", "daily life daily activities"),
    ("年龄|老化|衰老|\\baging\\b|\\bage\\b", "age aging"),
    ("遗传|家族史|基因|genetic|family history|APOE", "genetics inherited genes"),
    ("风险|risk", "risk factors"),
    ("诊断|确诊|diagnos", "diagnosis"),
    ("测试|医学检测|认知测验|assessments?|tests?", "clinical tests assessment"),
    ("语言|讲话|说话|说不出|想说的话|沟通|交流|language|speech", "speech language communication word finding"),
    ("睡眠|睡不着|昼夜|sleep|insomnia", "sleep disturbances"),
    ("非药物|非用药|non-drug|nonpharmac", "non-drug approaches"),
    ("行为|behavior", "behavior behavioral symptoms"),
    ("中期|中度|moderate|middle stage", "moderate middle stage"),
    ("晚期|重度|severe|late stage", "severe late stage"),
    ("早期|轻度|early stage|mild", "mild early stage"),
    ("重复提问|反复问|重复同一|成日问|repetitive|repeat", "repetitive questioning repeating questions comfort reassure"),
    ("时间定向|现实导向|时钟|日历|白天|黑夜|昼夜|年份|clock|calendar|orient", "orientation clock calendar day night routine"),
    ("回忆|怀缅|怀旧|相片|相册|相簿|老歌|戏曲|reminisc", "reminiscence life story photo album music memories"),
    ("拒绝|抗拒|不肯|不愿|抵触|resist|refus", "refusing care bathing dressing eating resistance"),
    ("幻觉|妄想|被偷|我要回家|焦躁|发脾气|大喊|agitat|hallucinat|delusion|paranoi", "hallucinations delusions paranoia agitation distress go home"),
    ("走失|迷路|游走|踱步|门锁|wandering|getting lost", "wandering getting lost door locks pacing safe walking"),
    ("日落|黄昏|夜间|半夜|sundowning|nighttime", "sundowning evening agitation nighttime sleep"),
)
VOCABULARY = tuple((re.compile(pattern, re.I), term) for pattern, term in CONCEPTS)
CLAIM = re.compile(
    r"^(?:does|do|can|will|could)\s+(?P<treatment>.+?)\s+(?:cure|reverse|prevent|treat)\s+"
    r"|(?:与|和)(?P<subject>[\u3400-\u9fffA-Za-z0-9 ]{2,30}?)(?:之间|有[无没]?关|是否有关)"
    r"|(?P<therapy>[\u3400-\u9fffA-Za-z0-9 ]{2,20}?)(?:能否|是否可以|能不能|可以|能)(?:治愈|逆转|治好|预防)",
    re.I,
)
STAGE = (
    (re.compile(r"重度|晚期|severe|late stage", re.I), re.compile(r"重度|晚期|severe|late stage", re.I)),
    (re.compile(r"中期|中度|moderate|middle stage", re.I), re.compile(r"中期|中度|moderate|middle stage", re.I)),
)
FOCUS = tuple(
    (re.compile(cue, re.I), re.compile(evidence, re.I))
    for cue, evidence in (
        (r"路易体|lewy bod", r"路易体|lewy bod"),
        (r"额颞(?:叶)?|frontotemporal|\bFTD\b", r"额颞|frontotemporal|\bFTD\b|\bPPA\b|primary progressive aphasia"),
        (r"混合性痴呆|mixed dementia", r"混合性痴呆|mixed dementia"),
        (r"血管性痴呆|vascular dementia", r"血管性痴呆|vascular dementia"),
        (r"迷路|走失|get(?:s|ting)? lost|wandering", r"迷路|走失|游走|gets? lost|getting lost|wander"),
        (
            r"说不出|想说的话|find(?:ing)? the right words",
            r"找词困难|无法说话|find(?:ing)? the right words|difficulty (?:using|speaking)|unable to speak",
        ),
        (r"身[体體]活动|运动表现|motor (?:signs|symptoms)", r"行动困难|运动症状|movement|motor"),
        (r"轻度认知障碍|mild cognitive impairment|\bMCI\b", r"轻度认知障碍|mild cognitive impairment|\bMCI\b"),
        (r"晒太阳|日照|阳光|sunlight|daylight", r"日照|太阳|阳光|sunlight|daylight"),
        (r"锻炼|运动处方|\bexercise\b", r"锻炼|体育活动|运动|exercise|physical activit"),
        (r"早发|early.onset", r"早发|early.onset"),
        (r"晚发|late.onset", r"晚发|late.onset"),
    )
)


def english_query(query: str):
    if not HAN.search(query):
        return ""
    terms = [term for pattern, term in VOCABULARY if pattern.search(query)]
    return " ".join(dict.fromkeys(terms)) if len(terms) >= 2 else ""


def query_concepts(query: str):
    return [pattern for pattern, _ in VOCABULARY if pattern.search(query)]


def matches_focus(question: str, text: str):
    specific = CLAIM.search(question)
    if specific:
        entity = next(value for value in specific.groups() if value).strip().casefold()
        if entity not in text.casefold():
            return False
    stages = [target for cue, target in STAGE if cue.search(question)]
    focus = [pattern for cue, pattern in FOCUS if cue.search(question)]
    return (not stages or any(target.search(text) for target in stages)) and all(
        pattern.search(text) for pattern in focus
    )
