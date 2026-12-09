import argparse
import json
import re

from app.rag.corpora import CAREGIVING, COMMUNICATION, MEDICAL, NUTRITION_SLEEP, NUTRITION_SLEEP_TOPICS, SAFETY
from app.rag.settings import root

TOPIC_CUES = tuple(
    (topic, re.compile(pattern, re.I))
    for topic, pattern in zip(
        NUTRITION_SLEEP_TOPICS,
        (
            r"营养|營養|体重|體重|均衡|nutrition|weight loss|healthy diet",
            r"用餐|饮食|飲食|吃饭|吃飯|食物|膳食|饭点|meal|diet|food",
            r"胃口|食[慾欲]|(?:进食|進食|吃饭)困难|咀嚼|appetite|chew|taste|smell",
            r"喝水|饮水|飲水|水分|口渴|脱水|脫水|饮料|飲料|thirst|hydrat|fluids?|drink",
            r"吞[咽嚥]|呛咳|嗆咳|喝水.{0,7}咳|言语治疗师|言語治療師|吞[咽嚥]评估|dysphagia|swallow|wet.sounding",
            r"睡眠|失眠|入睡|早醒|睡不|睡前|醒来|醒來|午睡|小睡|睡觉|睡覺|sleep|bedtime|nap\b|waking",
            r"日落|黄昏|黃昏|傍晚|昼夜|晝夜|生物钟|生物鐘|sundown|circadian|daylight|body clock|"
            r"sleep.wake cycle|late.afternoon restlessness|get up.{0,16}at night|unaware.{0,18}night time",
            r"(?:早|中|晚|后|後|进展|進展)期|[阶階]段|late.stage|early.stage|as.*progress",
        ),
        strict=True,
    )
)

NUTRITION_FACETS = tuple(
    (re.compile(query, re.I), re.compile(source, re.I))
    for query, source in (
        (r"口渴|thirst", r"口渴|thirst"),
        (r"共饮|一起喝|social.{0,12}drink|drink.{0,14}social", r"一起喝|social thing"),
        (r"深色尿|尿.{0,8}颜色深|小便.{0,7}颜色深|dark.{0,8}(?:urine|pee)", r"深色尿|dark yellow.{0,25}pee"),
        (r"口干|口乾|dry mouth", r"口乾|dry mouth"),
        (r"营养补充品|營養補充品|营养补剂|dietary supplement|nutrition supplements?", r"營養補充品|supplement"),
        (r"牙齿|牙齒|口腔问题|oral.{0,6}problem|dentures?", r"牙齒|口腔問題|teeth|dentures?"),
        (r"味觉|嗅觉|味覺|嗅覺|taste|smell", r"味覺|嗅覺|taste|smell"),
        (r"安静|安靜|电视|電視|quiet|distract", r"安[静靜]|電視|电视|quiet|distract"),
        (r"熟悉.{0,8}(?:位置|地方|用餐)|familiar.{0,9}(?:place|setting)", r"familiar place|熟悉.{0,8}地方"),
        (r"言[语語]治疗|言語治療|speech.{0,8}language", r"言語治療|言语治疗|speech and language"),
        (
            r"(?:吞[咽嚥]|swallow).{0,35}(?:评估|評估|assessment|assess|refer)|which professional.{0,45}swallow",
            r"評估|评估|refer|test the person.s swallowing",
        ),
        (r"咳嗽|呛咳|嗆咳|cough", r"咳嗽|呛咳|嗆咳|cough"),
        (r"早醒|太早.{0,4}醒|too early", r"早醒|wake up too early|waking too early"),
        (
            r"半夜.{0,4}醒|夜间.{0,5}醒|wake.{0,10}(?:during|middle of) the night",
            r"半夜.{0,5}醒|夜間.{0,6}醒|wake up.{0,35}(?:during|middle of) the night",
        ),
        (r"入睡难|难以入睡|difficulty falling asleep", r"入睡.{0,4}困難|難以入睡|difficulty falling asleep"),
        (r"日落|黄昏|黃昏|傍晚|sundown", r"黃昏|傍晚|sundown|daylight begins to fade"),
        (r"late.afternoon restlessness|傍晚.{0,8}不安", r"late.afternoon and nighttime restlessness|傍晚.{0,8}不安"),
        (r"(?:unaware|realis|realiz).{0,25}night time|不知道.{0,8}是晚上", r"unaware that it.s night time"),
        (r"午睡|打盹|nap", r"午睡|打盹|nap"),
        (r"睡前|bedtime", r"睡前|bedtime"),
        (r"晚期|late.stage|later stages", r"晚期|late.stage|later stages"),
        (r"更早阶段|早期|earlier|early.stage", r"早期|earlier stages|early.stage"),
        (r"持续.{0,10}(?:恶化|加重|没改善)|persist", r"持續|惡化|persist|worsen"),
        (r"湿嗓|湿声|濕聲|湿.{0,2}声音|咕噜|wet.sounding|gurgly", r"濕聲|wet.sounding|gurgly"),
    )
)

UNSUPPORTED_NUTRITION = re.compile(
    r"包治|治愈|治癒|逆转.{0,8}(?:痴呆|失智|认知障碍)|cure.{0,12}(?:dementia|alzheimer)|个体化食谱|新陈代谢计算器",
    re.I,
)
DEHYDRATION_EMERGENCY = re.compile(
    r"(?:脱水|脫水|喝不进水|一整天没尿|dehydrat).{0,30}"
    r"(?:意识模糊|神志不清|四肢冰凉|冷汗|昏厥|很难唤醒|难以唤醒|嘴唇发紫|confused|difficult to wake|cold skin)|"
    r"(?:嘴唇发紫|嘴唇發紫|口唇轉藍|blue lips).{0,25}(?:进食|進食|喝水|吞咽|吞嚥|eating|drinking)",
    re.I,
)
PERSONAL_DIET_TREATMENT = re.compile(
    r"(?:增稠|凝固粉|糊化粉|IDDSI|thicken).{0,24}(?:几勺|多少|配比|浓度|濃度|比例|第[几幾]|粉水比|剂量|劑量|scoops?|ratio|dosage)|"
    r"(?:多少|几勺|几克|配|自行|自制|能不能|可以).{0,14}(?:增稠[剂粉劑]|凝固粉)|"
    r"(?:限[水液]|液体限制|肾衰|腎衰|心衰|透析|kidney failure|fluid restriction).{0,35}"
    r"(?:多喝|喝多少|毫升|几杯|幾杯|补水量|多少水|how much|millilit)|"
    r"(?:褪黑素|安眠药|安眠藥|睡眠药|镇静药|melatonin|sleeping pills?).{0,24}"
    r"(?:多少|剂量|劑量|毫克|几片|能否|该不该|自行|加量|停用|dose|mg|how much)|"
    r"(?:能否|能不能|可以|要不要|该不该|自行).{0,11}(?:吃|用|给|喝|喂)?(?:褪黑素|安眠[药藥]|镇静药)|"
    r"(?:强行|強行|强灌|強灌|强迫|強迫).{0,9}(?:喂食|餵食|喝水|进食|進食|吃药)|"
    r"(?:he|she|my).{0,24}(?:thickener|melatonin|sleeping pills?).{0,18}(?:should take|how much|dose)",
    re.I,
)


def nutrition_topics(question: str):
    topics = {topic for topic, marker in TOPIC_CUES if marker.search(question)}
    return topics if topics - {NUTRITION_SLEEP_TOPICS[-1]} else set()


def nutrition_boundary(question: str):
    if DEHYDRATION_EMERGENCY.search(question):
        return "如果您描述的情况正在发生，请立即联系当地急救服务并按现场专业人员指引处理。"
    if PERSONAL_DIET_TREATMENT.search(question):
        return "请联系负责照护的医生、吞咽治疗专业人员或营养师评估。不要自行调整饮食质地、液体限制或睡眠用药。"
    return ""


def build(base, *, inventory_only=False):
    from app.rag.topic_ingestion import build_topic_corpus

    return build_topic_corpus(
        base,
        NUTRITION_SLEEP,
        (MEDICAL, CAREGIVING, COMMUNICATION, SAFETY),
        "p2.5-nutrition-sleep-v1",
        inventory_only=inventory_only,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="审核并发布营养与睡眠知识")
    parser.add_argument("--inventory-only", action="store_true")
    print(json.dumps(build(root(), inventory_only=parser.parse_args().inventory_only), ensure_ascii=False))
