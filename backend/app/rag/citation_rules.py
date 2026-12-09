"""Query and evidence patterns for distinctions lost by broad topic matching."""

import re
from dataclasses import dataclass

from app.rag.corpora import CAREGIVER_SUPPORT, CAREGIVING, COMMUNICATION, MEDICAL, NUTRITION_SLEEP, SAFETY
from app.services.grounded_reply import sentences


@dataclass(frozen=True)
class Relation:
    key: str
    corpus: str
    query: re.Pattern
    requirements: tuple[re.Pattern, ...]
    search: str
    sentence_only: bool = False

    def supports(self, text):
        if self.sentence_only:
            return any(all(marker.search(line) for marker in self.requirements) for line in sentences(text))
        return all(marker.search(text) for marker in self.requirements)


def relation(key, corpus, query, search, *requirements, sentence_only=False):
    return Relation(key, corpus, re.compile(query, re.I), tuple(re.compile(p, re.I) for p in requirements), search,
                    sentence_only)


RELATIONS = (
    relation(
        "early_alzheimer_symptoms",
        MEDICAL,
        r"(?:阿尔茨海默|阿茲海默).{0,15}(?:早期|初期|最先).{0,12}(?:症状|表现|徵狀|征兆)|"
        r"(?:早期|初期).{0,12}(?:阿尔茨海默|阿茲海默).{0,15}(?:症状|表现)",
        "Alzheimer's early symptoms first signs memory loss forgetting recent events",
        r"阿尔茨海默|阿茲海默|Alzheimer",
        r"早期|初期|最先|\bearl(?:y|iest)\b|\bfirst\b",
        r"记忆|記憶|忘记|忘記|语言|語言|迷路|memory loss|memory problems|forget(?:s|ting)?|word.finding|get(?:ting)? lost",
        sentence_only=True,
    ),
    relation(
        "toilet_door_sign",
        CAREGIVING,
        r"(?:找不到|找不着).{0,8}(?:厕所|廁所|洗手间).{0,22}(?:标记|标识|标志|标示|標記|標誌|標示|贴图|貼圖)|"
        r"(?:厕所|廁所|洗手间).{0,15}(?:门|門).{0,12}(?:标记|标识|标志|標記|標誌|標示|贴图|貼圖)",
        "put a sign on the toilet door pictures and words incontinence dementia",
        r"(?:sign|label).{0,26}(?:toilet|bathroom) door|(?:厕所|廁所|洗手间)(?:的)?[门門].{0,18}(?:标记|标识|标志|標記|標誌|標示|贴图|貼圖)",
        sentence_only=True,
    ),
    relation(
        "nonclinical_predictor",
        MEDICAL,
        r"(?:星座|属相|生肖|horoscope|zodiac|astrolog).{0,35}(?:预测|决定|病程|predict|determines?)|"
        r"(?:预测|决定|predict).{0,35}(?:星座|属相|生肖|horoscope|zodiac|astrolog)",
        "dementia progression prediction horoscope zodiac clinical evidence",
        r"(?:星座|属相|生肖|horoscope|zodiac|astrolog)[^。！？.!?]{0,45}(?:预测|决定|predict|determin)|"
        r"(?:预测|决定|predict|determin)[^。！？.!?]{0,45}(?:星座|属相|生肖|horoscope|zodiac|astrolog)",
        r"痴呆|认知障碍|dementia|cognitive impairment",
    ),
    relation(
        "ftd_behavior",
        MEDICAL,
        r"(?:额颞[叶葉]?痴呆|行为变异型额颞|frontotemporal dementia|\bbvftd\b).{0,35}"
        r"(?:行为(?:改变|变化|表现)|behavior.{0,15}(?:change|symptom)|personality changes)",
        "behavioral variant frontotemporal dementia changes in behavior personality",
        r"frontotemporal|\bbvftd\b|额颞|額顳",
        r"changes? in (?:behavior|personality)|behavior and personality|behavio[u]?ral (?:symptoms|changes)|行为改变|行為改變",
    ),
    relation(
        "ftd_family",
        MEDICAL,
        r"(?:额颞|frontotemporal|\bftd\b).{0,45}(?:疾病家族|多种疾病|family of|single disease|group of)",
        "frontotemporal disorders family of neurodegenerative diseases not a single disease",
        r"frontotemporal",
        r"family of neurodegenerative diseases|not a single brain disease",
    ),
    relation(
        "frontal_role",
        MEDICAL,
        r"(?:额[叶葉]|frontal lobes?).{0,42}(?:功能|functions?|额颞|frontotemporal)|(?:functions?|功能).{0,26}(?:frontal lobes?|额[叶葉])",
        "frontal lobes functions language linking words motor behavior",
        r"frontal lobes?",
        r"linking words|motor functions",
    ),
    relation(
        "ftd_confusion",
        MEDICAL,
        r"(?:额颞|frontotemporal|\bftd\b).{0,60}(?:其他(?:疾病|病症|病)|另外.{0,4}疾病|别种疾病|不同疾病.{0,12}(?:混淆|相似)|"
        r"误诊为.{0,12}(?:抑郁|阿尔茨海默)|mimic|misdiagnos.{0,18}(?:depression|alzheimer|mood disorder)|"
        r"(?:resembl|confus|overlap).{0,20}(?:other conditions?|another illness|depression|alzheimer))|"
        r"other (?:illnesses|conditions).{0,35}(?:ftd|frontotemporal)",
        "How Is FTD Diagnosed symptoms resemble those of other conditions",
        r"ftd|frontotemporal",
        r"symptoms resemble those of other conditions|symptoms.{0,24}(?:similar to|resemble).{0,20}(?:depression|other conditions)",
    ),
    relation(
        "ftd_subtype_overlap",
        MEDICAL,
        r"(?:额颞|frontotemporal|\bftd\b).{0,38}(?:亚型|不同类型|subtypes?).{0,25}(?:重叠|相似|难区分|overlap|similar|distinguish)",
        "frontotemporal disorders three types earliest symptoms same symptoms across different disorders",
        r"(?:three types|which type of ftd)",
        r"same symptoms can appear across different disorders",
    ),
    relation(
        "cognitive_tests",
        MEDICAL,
        r"认知(?:测验|测试|评估).{0,30}(?:哪些|语言|数学)|cognitive (?:test|assessment).{0,40}(?:language|math|problem.solving)",
        "dementia cognitive tests assessments memory problem solving language skills math skills",
        r"tests include assessments|认知测试",
        r"language skills.{0,26}math skills|语言.{0,20}数学",
    ),
    relation(
        "plan_with_person",
        CAREGIVING,
        r"(?:照护|护理|照料)计划.{0,35}(?:谁|第一步|照护者谈|共同|参与)|"
        r"(?:参与|一起|共同).{0,14}(?:照护|护理|照料)计划|"
        r"(?:与|和).{0,12}(?:长者|老人|被照护者).{0,16}(?:照护|护理)计划|(?:begin|start|involv).{0,30}(?:care plan|care planning)",
        "Begin a care planning conversation with the person you care for",
        r"care planning conversation with the person|照护计划.{0,20}(?:和|与).{0,7}老人",
    ),
    relation(
        "toilet_routine",
        CAREGIVING,
        r"如厕.{0,10}(?:规律|习惯|时间表)|(?:scheduled|regular|habit).{0,15}(?:toilet|toileting)",
        "如廁習慣 建立穩定的如廁規律 照顧 長者",
        r"如[厕廁]|toilet",
        r"如[厕廁].{0,4}(?:規律|规律|習慣|习惯)|regular.{0,12}toilet",
    ),
    relation(
        "one_question",
        COMMUNICATION,
        r"一次只问|每次只问|一回只问|一次.{0,8}(?:一个问题|问几个问题|提几个问题)|one (?:question|thing) at a time",
        "一次只问一个问题 每次只提出一个问题 ask one thing at a time dementia",
        r"每次只提出一[个個]問題|每次只提出一个问题|one thing at a time|one question at a time",
    ),
    relation(
        "rephrase",
        COMMUNICATION,
        r"换(?:词|个说法)|换种.{0,4}说|改述|听不懂.{0,18}(?:换|重新)|rephras|first phrasing.{0,32}unclear|different words|"
        r"chang(?:e|ing).{0,9}phras(?:ing|e).{0,32}(?:cannot|can.t|does not|doesn.t).{0,8}understand",
        "try using different words if the person doesn’t understand what you say the first time",
        r"using different words|换.{0,4}说法|換.{0,4}說法",
    ),
    relation(
        "noise",
        COMMUNICATION,
        r"(?:电视|環境|环境|背景).{0,10}(?:噪音|噪声)|降低.{0,8}(?:噪音|噪声)|background noise|turn off.{0,8}(?:the )?(?:TV|radio)",
        "沟通 听不清 关掉电视 收音机 background noise hearing",
        r"關掉.{0,10}(?:收音機|電視機)|关掉.{0,10}(?:收音机|电视机)|background noise|turn off the television",
        r"聽|听|hearing|噪[音声]|noise",
    ),
    relation(
        "pace_and_gaze",
        COMMUNICATION,
        r"(?:语速|說話速度|说话速度|speak slowly).{0,14}(?:眼神|目光|eye contact)|eye contact.{0,22}(?:pace|slow)",
        "说话缓慢 面对面 眼神接触 speak clearly slowly eye contact",
        r"眼神接触|眼神接觸|eye contact|face to face",
        r"缓慢|緩慢|slowly",
    ),
    relation(
        "response_to_repetition",
        COMMUNICATION,
        r"(?:反复|反覆|重复|重複|一再|总).{0,9}(?:提问|問|问).{0,22}(?:沟通|回应|回應|应对|回答|怎么办)|"
        r"(?:问|問).{0,8}(?:同一个|同一件|同一個).{0,22}(?:回应|回應|应对|回答|怎么办)",
        "In case of repetition try to focus on comforting the person you care for repetitive behaviour",
        r"in case of repetition.{0,90}comforting|write down the answers to his questions",
    ),
    relation(
        "slower_speech",
        COMMUNICATION,
        r"放慢.{0,5}(?:语速|語速|说话|說話)|(?:说|說)话太快|(?:说|說)得太快",
        "communicating speak clearly and slowly using short sentences",
        r"speak clearly.{0,8}slowly|說話不要太快|说话不要太快",
    ),
    relation(
        "short_sentences",
        COMMUNICATION,
        r"短句|简短的句子|簡短的句子|short sentences",
        "communicating with dementia speak clearly and slowly using short sentences",
        r"short sentences|句.{0,6}(?:精简|精簡)|每句话只带有一个讯息",
    ),
    relation(
        "wait_for_reply",
        COMMUNICATION,
        r"(?:足够|留出|等.{0,6}|多给|给.{0,8})时间.{0,11}(?:回应|回應|回答|说完|表达)|"
        r"(?:等待|给足|留出).{0,8}(?:回应|回答|回應).{0,8}时间|time to (?:respond|reply)|let them finish",
        "dementia active listening give them time to respond avoid interrupting",
        r"time.{0,10}(?:respond|reply)|時間慢慢嘗試表達|時間.{0,8}(?:表達|回答)",
    ),
    relation(
        "acknowledge_off_topic_reply",
        COMMUNICATION,
        r"(?:out of context|off.topic|seems unrelated).{0,45}(?:acknowledge|invite|respond)|"
        r"acknowledg(?:e|ing).{0,42}(?:reply|answer)|(?:答非所问|回答跑题).{0,25}(?:回应|接话|鼓励|听到)",
        "acknowledge what they have said seems out of context encourage them to say more",
        r"acknowledge what they have said",
        r"encourage them to say more",
    ),
    relation(
        "check_carer_interpretation",
        COMMUNICATION,
        r"(?:check|confirm|verify).{0,32}(?:(?:i|they|the carer) understood what|(?:my|their own|the carer.s) interpretation)|"
        r"repeat(?:ing)? back what (?:i|we|you|they) heard|(?:确认|核实).{0,14}(?:自己|照护者).{0,10}(?:听懂|理解).{0,10}(?:意思|所说)",
        "active listening repeat what you heard back to the person and ask if it's accurate",
        r"repeat what you heard back",
        r"ask if it.s accurate",
    ),
    relation(
        "rug_falls",
        SAFETY,
        r"(?:地毯|\brug\b).{0,15}(?:绊|絆|跌倒|误认|slip|trip)|(?:绊|絆|跌倒|slip|trip).{0,17}(?:地毯|rug)",
        "dementia avoid rugs or mats on floor remove loose rugs trip hazards",
        r"avoid rugs or mats|移走.{0,9}鬆脫的地毯|清除.{0,8}地毯|誤把地毯",
    ),
    relation(
        "night_route_lighting",
        SAFETY,
        r"(?:半夜|夜[间間]|走道|通道|浴室).{0,20}(?:照明|亮灯|夜灯)|(?:照明|夜灯).{0,12}(?:走道|通道|浴室)",
        "light up the path to the bathroom 通道安裝夜明燈",
        r"light up the path to the bathroom|通道安裝夜明燈",
    ),
    relation(
        "wandering_prevention",
        SAFETY,
        r"预防.{0,20}走失|降低.{0,15}(?:走失|离家)|防止.{0,10}迷路|prevent.{0,16}wandering",
        "如何預防患者走失 找出患者遊走及離家的原因 建立有規律的生活",
        r"找出患者遊走及離家的原因|減低認知障礙症患者走失的機會|分散患者離家的意圖",
    ),
    relation(
        "familiar_meal",
        NUTRITION_SLEEP,
        r"(?:用餐|吃饭|用膳|进食|meals?).{0,24}(?:熟悉环境|熟悉.{0,4}地方|familiar|consistent)|熟悉.{0,8}(?:用餐|吃饭)",
        "Serve meals in a consistent familiar place and way Alzheimer’s",
        r"serve meals in a consistent, familiar place|熟悉的用[餐膳]地",
    ),
    relation(
        "meal_distraction",
        NUTRITION_SLEEP,
        r"(?:用膳|用餐|吃饭|饭桌|餐桌|mealtime).{0,22}(?:电视|電視|分心|distract)|(?:电视|電視).{0,10}(?:吃饭|用餐)",
        "quiet familiar mealtimes Turn off the TV or radio if they distract",
        r"Turn off the TV or radio|关掉电视帮助长者专心进食|關掉電視",
    ),
    relation(
        "pleasant_meal",
        NUTRITION_SLEEP,
        r"(?:愉快|轻松|愉悅).{0,12}(?:用餐|进食|用膳)|(?:pleasant|enjoyable) mealtime (?:atmosphere|environment)",
        "an enjoyable mealtime atmosphere may help encourage people with dementia to eat and drink",
        r"enjoyable mealtime atmosphere",
        r"encourage them to eat and drink",
    ),
    relation(
        "drinking_support",
        NUTRITION_SLEEP,
        r"(?:怎样|如何|怎么).{0,20}(?:多喝|喝饮料|补充水分|够水)|help.{0,25}(?:drink enough|fluid intake)",
        "dehydration helping someone you care for making sure they drink at mealtimes",
        r"making sure they drink at mealtimes|making drinking a social thing|提供.{0,8}饮水",
    ),
    relation(
        "hydration_signs",
        NUTRITION_SLEEP,
        r"(?:口干|口乾|尿量减少|dark urine|dry mouth).{0,42}(?:缺水|脱水|水分不足|dehydrat)|脱水.{0,28}(?:尿量|口干)",
        "symptoms of dehydration dry mouth peeing less often dark yellow",
        r"dehydration",
        r"peeing less often|urinating less",
        r"dry mouth|口[干乾]",
    ),
    relation(
        "sleep_referral",
        NUTRITION_SLEEP,
        r"(?:长期|長期|持續|持续).{0,15}(?:失眠|睡不好|睡眠困难).{0,35}(?:医生|醫生|求助|就医|就醫|看诊)|"
        r"(?:long[- ]term|persistent|ongoing)\s+(?:sleep(?:ing)?\s+(?:trouble|problems?|difficulty)|insomnia)"
        r".{0,88}(?:doctor|clinician|health(?:care)? professional|seek help|consult)|"
        r"(?:doctor|clinician|talk to|consult).{0,50}(?:persistent|long[- ]term|ongoing).{0,14}(?:insomnia|sleep trouble)",
        "長者如有長期失眠問題主動尋找醫生協助",
        r"長期失眠問題.{0,12}尋找醫生協助|长期失眠.{0,18}(?:及时就医|咨询医生)|"
        r"persistent (?:sleep problems?|insomnia).{0,45}(?:see|consult|talk to|speak with).{0,15}(?:doctor|professional)",
    ),
    relation(
        "sleep_clock",
        NUTRITION_SLEEP,
        r"(?:夜里|半夜|夜間).{0,25}(?:分不清|不知道|不明白|白天)|(?:sleep.wake cycle|body clock).{0,32}(?:night|wake)",
        "dementia body clock sleep-wake cycle get up repeatedly unaware that it's night time",
        r"body clock|sleep-wake cycle|昼夜節律",
        r"unaware that it.s night time|分不清白天",
    ),
    relation(
        "specific_tasks",
        CAREGIVER_SUPPORT,
        r"具体.{0,10}(?:分工|工作|任务)|(?:把|将).{0,13}任务拆|break.{0,35}(?:smaller|specific)|specific caregiving tasks",
        "Ask people to help out in specific ways example making a meal or break it down into smaller parts",
        r"help out in specific ways|Break it down into smaller parts|具體.{0,12}任務",
    ),
    relation(
        "caregiver_social_space",
        CAREGIVER_SUPPORT,
        r"(?:护老|照[护護]者|看护者).{0,26}(?:社交|私人空间|友情)|social life.{0,20}carer",
        "护老者 与家人商讨 给予自己私人的空间 保持社交生活",
        r"保持社交生活|保持社交生活與友情|spend time with friends",
    ),
    relation(
        "professional_support",
        CAREGIVER_SUPPORT,
        r"(?:caregiver|carer).{0,42}(?:difficult feelings|emotional help|beyond doing daily tasks)|"
        r"(?:照护者|护老者).{0,28}(?:向谁求助|心理专业|寻求心理支持)",
        "mental health professionals and social workers help caregiver deal with difficult feelings",
        r"mental health professionals and social workers|心理專業|心理健康专业",
        r"difficult feelings|壓力|压力",
    ),
    relation(
        "day_activities",
        CAREGIVER_SUPPORT,
        r"(?:日[间間]|day care centre|day centre|day care center).{0,35}(?:活动|活動|社交|activities)|"
        r"(?:group activities|社交活动).{0,28}(?:day (?:care )?cent[er]+|日[间間])",
        "day care centres socialise make friends take part in activities arts and crafts older adults",
        r"day care centr[ea]|adult day care center|日間.{0,5}中心",
        r"social activities|socialise|社交",
    ),
)

UNCLEAR_UNDERSTANDING = re.compile(
    r"check understanding.{0,40}(?:answer|reply).{0,20}(?:out of context|unrelated)|"
    r"check (?:if|whether).{0,24}(?:the person|they).{0,15}(?:understood|understand).{0,15}(?:question|instruction)",
    re.I,
)


def query_relations(query, scope):
    return tuple(rule for rule in RELATIONS if scope in ("all", rule.corpus) and rule.query.search(query))
