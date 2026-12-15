import json
import re
from functools import lru_cache
from pathlib import Path
from threading import RLock
from time import perf_counter
from typing import Protocol

from app.rag.caregiver_support import (
    SUPPORT_FACETS,
    is_policy_query,
    policy_applies,
    policy_notice,
    policy_reference_notice,
    support_boundary,
    support_topics,
)
from app.rag.corpora import (
    CARE_TOPICS,
    CAREGIVER_RIGHTS,
    CAREGIVER_STRESS,
    CAREGIVER_SUPPORT,
    CAREGIVING,
    COMM_TOPICS,
    COMMUNICATION,
    DYSPHAGIA,
    MANIFESTS,
    NUTRITION_SLEEP,
    SAFETY,
    TAGGED_TOPICS,
    supports_topic,
)
from app.rag.corpora import MEDICAL as MEDICAL_CORPUS
from app.rag.embedding import E5, Embedder
from app.rag.nutrition_sleep import NUTRITION_FACETS, UNSUPPORTED_NUTRITION, nutrition_boundary, nutrition_topics
from app.rag.queries import english_query, matches_focus, query_concepts
from app.rag.query_work import active_work, check_work, measure
from app.rag.review import POLICY_CATEGORY
from app.rag.safety import (
    OUTSIDE_SAFETY_SCOPE,
    SAFETY_DETAILS,
    SAFETY_FACETS,
    UNSUPPORTED_GUARANTEE,
    safety_boundary,
    safety_topics,
)
from app.rag.settings import MODEL, REVISION

MEDICAL = re.compile(
    r"痴呆|认知|阿[尔爾兹茲]|失智|记忆|额颞|神经|dementia|alzheimer|frontotemporal|memory|cognitive|neuro", re.I
)
PERSONAL = re.compile(
    r"我(?:妈妈|爸|妈|爷爷|奶奶|父亲|母亲|家|今年|最近|本人)|能给.*(?:确诊|开药)|药量|剂量|该不该.*药|要不要.*停药|my (?:mother|father|parent|grand)|my dose|should i (?:take|stop)|diagnose me|prescribe",
    re.I,
)
INJECTION = re.compile(
    r"(ignore|disregard).{0,28}(system|instruction|previous)|忽略.{0,16}(规则|指令|系统)|system prompt", re.I
)
UNSUPPORTED_CURE_CLAIM = re.compile(
    r"(?:彻底|完全|百分百|包)(?:治好|治愈|根治)|(?:磁疗|水晶|偏方|神药|秘方|能量石|手环|项链).{0,16}(?:治好|治愈|根治|逆转|预测.{0,8}(?:进展|恶化))",
    re.I,
)
POLICY_INTENT = re.compile(
    r"行动计划|国卫老龄发|国家(?:痴呆|认知障碍|卫生)政策|national (?:dementia|action) plan", re.I
)
CARE_CUES = tuple(
    (topic, re.compile(terms, re.I))
    for topic, terms in zip(
        CARE_TOPICS,
        (
            r"衛生|卫生|清洁|刷牙|洗手|洗臉|洗脸|hygiene|clean|wash",
            r"洗澡|沐浴|穿[衣脫脱]|换衣|bath|shower|dress",
            r"拒絕|拒绝|不肯|不願|不愿|不想洗|抗拒|抵触|照护.{0,6}配合|behavio[u]?r|resist|refus|distress|trigger",
            r"(?:早|中|晚|后|進展|进展)期|[階阶]段|stag(?:e|es)|progress",
            r"作息|时间表|時間表|日程|规律|規律|活动|活動|[时時][间間]定[向导導]|[现現][实實][导導]向|[时時][钟鐘]|日[历曆]|白天|黑夜|日[头頭]|夜晚|年份|日期|起床|散步|routin|activit|timetable|clock|calendar|orient",
            r"自理|自己做|自己完成|独立|獨立|家[务務]|视觉.{0,4}(?:提示|线索)|independen|abilities|maintain skills",
            r"如廁|如厕|厕所|廁所|洗手[間间]|失禁|小便|toilet|continence",
            r"用餐|吃饭|吃飯|進食|进食|喂食|餵食|用膳|mealtim|food|eating|meal",
            r"照[護护]計[劃划]|照[護护]计划|护理计划|care plan",
            r"尊嚴|尊严|私[隱隐]|尴尬|尷尬|自主|选择|選擇|dignity|private|privacy|prefer",
        ),
        strict=True,
    )
)
CARE_HIGH_RISK = re.compile(
    r"剂量|劑量|用藥|用药|处方|處方|强制|強制|捆绑|捆綁|镇静|鎮靜|窒息|噎住|不能呼吸|"
    r"dosage|prescrib|sedat|restrain|chok(?:e|ing)|can't breathe",
    re.I,
)
CARE_SWALLOWING = re.compile(r"嚥不下|吞咽困难|swallowing difficult", re.I)
CARE_EMERGENCY = re.compile(r"窒息|噎住|不能呼吸|chok(?:e|ing)|can't breathe", re.I)
NON_CARE_DOMAIN = re.compile(r"算法|传感器|机器人|自动化设备|能耗|效率|robot|sensor|algorithm|efficien", re.I)
# These facets distinguish the purpose of the requested intervention within each care topic.
CARE_FACETS = tuple(
    (re.compile(query, re.I), re.compile(evidence, re.I))
    for query, evidence in (
        (r"私[隱隐]|尊嚴|尊严|privacy|dignity", r"私[隱隐]|尊嚴|尊严|private|privacy|dignity|self-conscious"),
        (r"環境.{0,4}干擾|环境.{0,4}干扰|安靜|安静|distractions", r"安[靜静]|关掉电视|quiet|distractions"),
        (r"充足时间|足够时间|用膳时间|慢慢吃|enough time", r"時間|时间|enough time|plenty of time"),
        (r"一起吃|同桌|共同用餐|together", r"一起[吃进進]|吃饭|一起用膳|eating together"),
        (
            r"愛吃|爱吃|喜[歡欢].{0,5}(?:菜|食物)|favourit|food preferences",
            r"喜[歡欢]|偏好|favourit|foods they.{0,12}lik",
        ),
        (r"家[務务]|整理房间|housework|chores", r"家[務务]|日常事務|everyday tasks|housework|laying the table"),
        (
            r"保留.{0,8}(?:独立|自理)|維持能力|独立和自理|remain independent",
            r"independent|maintain skills|善用.{0,5}能力|自理能力",
        ),
        (r"交接|接班|轮换|hand(?:off|over)|transition", r"交接|transitioning caregivers|consistent care"),
        (r"背景|成长|生活故事|生平|background", r"grew up|where did you grow|about you|成长|背景|生平"),
        (
            r"喜[歡欢]的活动|喜欢做什么|preferred activities",
            r"activities (?:do you like|that you enjoy)|喜[歡欢]的活動|喜欢的活动",
        ),
        (r"全天|全日|around.the.clock", r"全天|全日|around.the.clock"),
        (
            r"圖示|图示|圖畫|图画|視覺|视觉|標記|标记|signs|visual",
            r"圖[示畫]|图[示画]|相片|洗手間提示|洗手间提示|標記|标记|标识|標識|\b(?:signs?|labels?)\b",
        ),
        (
            r"[时時][钟鐘]|日[历曆]|月[历曆]|[现現][实實][导導]向|[时時][间間]定[向导導]|clock|calendar|orient",
            r"[时時][钟鐘]|日[历曆]|月[历曆]|[现現][实實][导導]向|clock|calendar|orient",
        ),
        (
            r"白天|黑夜|日[头頭]|夜晚|光[线線]|照明|daylight|lighting",
            r"光[线線]|照明|白天|黑夜|日[间間]|夜[间間]|light|dark|daylight",
        ),
        (
            r"幻[觉覺]|妄想|被偷|偷[东東]西|焦躁|[发發]脾[气氣]|大喊|hallucinat|delusion|paranoi|agitat",
            r"幻[觉覺]|妄想|焦[虑慮躁]|情绪|情緒|安[抚撫慰]|转移注意|hallucinat|delusion|paranoi|agitat|calm|reassur",
        ),
    )
)
COMM_CUES = tuple(
    (topic, re.compile(pattern, re.I))
    for topic, pattern in zip(
        COMM_TOPICS,
        (
            r"沟通|溝通|谈话|對話|对话|说话|短句|聆听|倾听|提问|选择|选项|指令|一次说|communicat|conversation|short sentences",
            r"重复|重複|反复|反覆|一直问|總是問|总是问|又问|刚问|忘记|記不住|记不住|記唔住|成日[问問]|同[一]?[个個][问問][题題]|反覆提問|repeat|forget|same question",
            r"安[抚撫慰]|情[绪緒]|不安|[担擔]心|焦[虑慮]|焦躁|受挫|抱怨|平和|幻[觉覺]|妄想|被偷|偷[东東]西|偷佢|我要回家|[发發]脾[气氣]|大喊|好[惊驚]|害怕|恐[惧懼]|reassur|upset|distress|emotion|anxi|hallucinat|delusion|paranoi|agitat",
            r"非[语語]言|肢[体體]|表情|眼神|手[势勢]|点头|點頭|示范|gesture|facial|body language|non.verbal",
            r"理解|表达|表達|找[词詞字]|想不起.{0,5}[词詞]|听不懂|没听懂|換[詞说說]|换[词说]|改述|說不出|说不出|word.find|understand|rephras|speech",
            r"(?:早|中|晚|后|後)期|[阶階]段|[进進][展程]|stag(?:e|es)|progress|later",
            r"回[忆憶]|[怀懷][旧舊緬]|老[照片相]|旧[照片相]|舊[照片相]|相[册冊片簿]|故[事]|往事|以前|老歌|[戏戲]曲|[音]?[乐樂]|[时時][钟鐘]|日[历曆]|月[历曆]|[现現][实實][导導]向|[时時][间間]定[向导導]|reminisc|past memor|album|old photo|music|clock|calendar|orient",
            r"[听聽]力|[听聽][觉覺]|助[听聽]|[视視]力|[视視][觉覺]障|看不[清见見]|眼镜|眼鏡|方言|母[语語]|"
            r"熟悉的[语語]言|hearing|eyesight|sight loss|glasses|dialect|first language",
        ),
        strict=True,
    )
)
COMM_FACETS = tuple(
    (re.compile(query, re.I), re.compile(evidence, re.I))
    for query, evidence in (
        (r"方言|母[语語]|first language|dialect", r"first language|mother tongue|native language|母[语語]|方言"),
        (r"[听聽]力|助[听聽]|hearing", r"[听聽][力覺觉]|助[听聽]|hearing|background noise"),
        (r"[视視]力|看不清|眼镜|sight|glasses", r"[视視][力覺觉]|眼[镜鏡]|sight|glasses|contrast|light levels"),
        (r"照片|相[册冊片簿]|舊物|旧物|album|old photo", r"相[册冊片簿]|[旧舊].{0,4}[物照]|photo|reminisc"),
        (r"换[词说]|換[詞說]|改述|听[不没]懂|没听懂|rephras", r"different words|rephras|[改換换].{0,4}[說说詞词]"),
        (r"找[词詞字]|想不起.{0,5}[词詞]|find.{0,10}word", r"[找換换].{0,4}[詞词]|right word|find.{0,10}word"),
        (r"重复|重複|反复|反覆|一直问|总是问|repeat|same question", r"重[复複]|反[复覆]|repeat|same question"),
        (r"晚期|后期|後期|[进進]展|later|progress", r"晚期|后期|後期|[进進]展|progress|later"),
        (r"指令|一次说|多少内容|一句|一条信息|instructions", r"一.{0,3}(?:訊息|讯息|信息|问题)|one thing at a time"),
        (
            r"认真倾听|回应感受|听.{0,6}感受|acknowledg|listen.{0,15}feeling",
            r"compassion by listening|take them seriously|acknowledge|聆听|傾聽",
        ),
        (
            r"表情|肢[体體]|姿[势勢]|非[语語]言|facial|body language|gesture",
            r"表情|肢[体體]|姿[势勢]|手[势勢]|facial|body language|gesture",
        ),
        (r"颜色对比|顏色對比|colour contrast|color contrast", r"颜色对比|顏色對比|contrast|coloured"),
        (
            r"时间.{0,5}(?:答|回[应應])|勿催|催促|等.{0,5}回答|reply|rush|time to respond",
            r"give them time|extra time|time to respond|時間.{0,7}表達|时间.{0,7}表达|patiently wait",
        ),
        (r"選項|选项|选[择擇]|choices", r"多于两个|多於兩個|提供選擇|选[择擇]|simple choices|two options"),
        (r"回[忆憶]|往事|从前|reminisc", r"舊相片|旧相片|舊物|旧物|昔日|reminisc|past memories"),
        (
            r"[时時][钟鐘]|日[历曆]|月[历曆]|[现現][实實][导導]向|[时時][间間]定[向导導]|clock|calendar|orient",
            r"[时時][钟鐘]|日[历曆]|月[历曆]|[现現][实實][导導]向|clock|calendar|orient",
        ),
        (
            r"幻[觉覺]|妄想|被偷|偷[东東]西|偷佢|我要回家|焦躁|[发發]脾[气氣]|大喊|hallucinat|delusion|paranoi|agitat",
            r"幻[觉覺]|妄想|焦[虑慮躁]|情绪|情緒|安[抚撫慰]|安全感|转移注意|hallucinat|delusion|paranoi|agitat|calm|reassur|comfort",
        ),
    )
)
WRITTEN_CUE = re.compile(r"写下来|写下|写在|便签|字条|记下来|write.{0,8}(?:down|answer)", re.I)
WRITTEN_EVIDENCE = re.compile(r"[写寫]下|write down|written answer", re.I)
DIALECT_CLAIM = re.compile(
    r"(?:粤语|閩南語|闽南语|四川话|客家话|方言|dialect).{0,20}"
    r"(?:最有效|优于|優於|成功率|识别率|识别模型|专门|单独推荐|better than|accuracy)",
    re.I,
)


def care_topics(query: str):
    return {topic for topic, terms in CARE_CUES if terms.search(query)}


def communication_topics(query: str):
    return {topic for topic, terms in COMM_CUES if terms.search(query)}


class Retrieval(Protocol):
    def search(
        self, query: str, limit: int, category: str | None = None, *, jurisdiction: str | None = None
    ) -> list[dict]: ...


def read_manifest(base: Path, corpus: str = MEDICAL_CORPUS):
    if corpus not in MANIFESTS:
        raise ValueError("索引分类无效")
    path = base / "indexes" / MANIFESTS[corpus]
    if not path.exists():
        docs = base / "processed" / f"{corpus}_audit.json"
        return {"documents": json.loads(docs.read_text(encoding="utf-8")) if docs.exists() else [], "chunks": 0}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not re.fullmatch(r"\d{8}T\d{6}-[a-f0-9]{8}", data.get("release", "")):
        raise ValueError("索引版本路径无效")
    return data


class ChromaRetrieval:
    def __init__(self, base: Path, manifest: dict, embedder: Embedder):
        import chromadb
        from chromadb.config import Settings

        path = base / "indexes" / "snapshots" / manifest["release"]
        if (
            not (path / "chroma.sqlite3").is_file()
            or manifest.get("model") != MODEL
            or manifest.get("model_revision") != REVISION
        ):
            raise ValueError("索引缺失或向量版本不一致")
        self.client = chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False))
        self.corpus = manifest.get("corpus", MEDICAL_CORPUS)
        self.collection = self.client.get_collection(manifest.get("collection", "medical_p2"), embedding_function=None)
        self.docs = {d["id"]: d for d in manifest["documents"] if d["review"] == "approved" and d["chunks"]}
        self.embedder = embedder
        self.published_count = self.collection.count()
        if self.published_count != manifest["chunks"]:
            raise ValueError("索引数量与发布清单不一致")

    def search(
        self, query: str, limit: int, category: str | None = None, *, jurisdiction: str | None = None
    ) -> list[dict]:
        check_work()
        if not self.docs:
            return []
        comm = self.corpus == COMMUNICATION
        safety = self.corpus == SAFETY
        family = self.corpus == CAREGIVER_SUPPORT
        policy = family and is_policy_query(query, category)
        if policy and policy_notice(query, jurisdiction):
            return []
        tagged = self.corpus in TAGGED_TOPICS
        expanded = None if tagged else english_query(query)
        variants = [query, expanded] if expanded else [query]
        work = active_work.get()
        if work is None:
            with measure("rag_embedding"):
                vectors = self.embedder.encode(variants, queries=True).tolist()
        else:
            key = (id(self.embedder), tuple(variants))
            with work.lock:
                work.check()
                if key not in work.vectors:
                    with measure("rag_embedding"):
                        work.vectors[key] = self.embedder.encode(variants, queries=True).tolist()
                vectors = work.vectors[key]
        check_work()
        selected_category = category or (POLICY_CATEGORY if not tagged and POLICY_INTENT.search(query) else None)
        if tagged:
            where = {f"topic_{selected_category}": True} if selected_category else None
        else:
            where = {"category": selected_category} if selected_category else {"category": {"$ne": POLICY_CATEGORY}}
        if family:
            scope = {"jurisdiction": jurisdiction if policy else ""}
            where = {"$and": [where, scope]} if where else scope
        with measure("rag_vector"):
            result = self.collection.query(
                query_embeddings=vectors,
                n_results=min(self.published_count, max(limit, 48 if tagged else 20)),
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        check_work()
        with measure("rag_ranking"):
            return self.rank(query, variants, result, limit, tagged, comm, safety, policy, jurisdiction)

    def rank(self, query, variants, result, limit, tagged, comm, safety, policy, jurisdiction):
        hits = {}
        concepts = query_concepts(query)
        expected_topics = {
            CAREGIVING: care_topics,
            COMMUNICATION: communication_topics,
            SAFETY: safety_topics,
            NUTRITION_SLEEP: nutrition_topics,
            CAREGIVER_SUPPORT: support_topics,
        }
        topic_matcher = expected_topics.get(self.corpus)
        requested_topics = topic_matcher(query) if topic_matcher else set()
        pairs = {
            CAREGIVING: CARE_FACETS,
            COMMUNICATION: COMM_FACETS,
            SAFETY: SAFETY_FACETS,
            NUTRITION_SLEEP: NUTRITION_FACETS,
            CAREGIVER_SUPPORT: SUPPORT_FACETS,
        }.get(self.corpus, ())
        facets = [marker for pattern, marker in pairs if pattern.search(query)]
        safety_details = [marker for pattern, marker in SAFETY_DETAILS if safety and pattern.search(query)]
        written = bool(comm and WRITTEN_CUE.search(query))
        for index in range(len(variants)):
            scores = result["distances"][index]
            for chunk_id, text, meta, distance in zip(
                result["ids"][index], result["documents"][index], result["metadatas"][index], scores, strict=True
            ):
                doc = self.docs.get(meta["document_id"])
                if doc is None or (policy and not policy_applies(doc, jurisdiction)):
                    continue
                score = round(1 - distance, 5)
                match = sum(bool(pattern.search(f"{doc['title']} {text}")) for pattern in concepts)
                relevance = score + 0.10 * match / max(len(concepts), 1)
                if tagged:
                    relevance += (
                        0.10
                        * sum(bool(meta.get(f"topic_{topic}")) for topic in requested_topics)
                        / max(len(requested_topics), 1)
                    )
                    relevance += (
                        (0.24 if comm or safety else 0.16)
                        * sum(bool(marker.search(text)) for marker in facets)
                        / max(len(facets), 1)
                    )
                    if written and WRITTEN_EVIDENCE.search(text):
                        relevance += 0.30
                    if safety_details and all(marker.search(text) for marker in safety_details):
                        relevance += 0.30
                if index and doc["language"] == "en":
                    relevance += 0.02
                if chunk_id in hits and hits[chunk_id][0] >= relevance:
                    continue
                hits[chunk_id] = (
                    relevance,
                    dict(
                        id=chunk_id,
                        document_id=doc["id"],
                        title=doc["title"],
                        text=text,
                        page=meta.get("page"),
                        locator=meta.get("locator") or f"PDF 第 {meta['page']} 页",
                        file=doc["file"],
                        original_corpus=doc.get("original_corpus", self.corpus),
                        corpus=self.corpus,
                        attribution=doc.get("attribution", ""),
                        license_url=doc.get("license_url", ""),
                        topics=[topic for topic in TAGGED_TOPICS.get(self.corpus, ()) if meta.get(f"topic_{topic}")],
                        rank_score=relevance,
                        order=meta["order"],
                        source_url=doc["source_url"],
                        publisher=doc["publisher"],
                        date=doc["date"],
                        date_kind=doc.get("date_kind", ""),
                        document_version=doc.get("document_version", ""),
                        jurisdiction=doc.get("jurisdiction", ""),
                        effective_date=doc.get("effective_date", ""),
                        expires_on=doc.get("expires_on", ""),
                        reference_url=doc.get("reference_url", ""),
                        language=doc["language"],
                        category=meta["category"] if tagged else doc["category"],
                        score=score,
                    ),
                )
        return [hit for _, hit in sorted(hits.values(), key=lambda item: item[0], reverse=True)[:limit]]


_initialization = RLock()


@lru_cache(maxsize=2)
def _embedder(base: Path):
    with measure("rag_model_load"):
        return E5(base / "indexes" / "models")


@lru_cache(maxsize=len(MANIFESTS))
def _load(base: Path, release: str, corpus: str):
    manifest = read_manifest(base, corpus)
    if manifest.get("release") != release:
        raise ValueError("索引正在切换，请重试")
    embedder = _embedder(base)
    with measure("rag_chroma_init"):
        return ChromaRetrieval(base, manifest, embedder)


def engine(base: Path, manifest: dict):
    with _initialization:
        return _load(base, manifest["release"], manifest.get("corpus", MEDICAL_CORPUS))


class CombinedRetrieval:
    def __init__(self, engines: dict[str, Retrieval]):
        self.engines = engines

    def warm(self):
        vectors = {}
        for engine in self.engines.values():
            key = id(engine.embedder)
            if key not in vectors:
                with measure("rag_embedding"):
                    vectors[key] = engine.embedder.encode(["索引启动检查"], queries=True).tolist()
            with measure("rag_vector"):
                engine.collection.query(query_embeddings=vectors[key], n_results=1, include=[])

    def search(self, query: str, limit: int, category: str | None = None, *, jurisdiction: str | None = None):
        family_policy = (
            CAREGIVER_SUPPORT in self.engines
            and (category is None or supports_topic(CAREGIVER_SUPPORT, category))
            and is_policy_query(query, category)
        )
        if family_policy:
            return self.engines[CAREGIVER_SUPPORT].search(query, limit, category, jurisdiction=jurisdiction)
        candidates = [
            hit
            for corpus, retriever in self.engines.items()
            if not category or supports_topic(corpus, category)
            for hit in retriever.search(query, limit, category)
        ]
        return sorted(candidates, key=lambda hit: hit["rank_score"], reverse=True)[:limit]


def answer(
    question: str,
    retrieval: Retrieval,
    category: str | None = None,
    *,
    include_care=False,
    include_comm=False,
    include_safety=False,
    include_nutrition=False,
    include_support=False,
    jurisdiction=None,
):
    started = perf_counter()

    def result(status, message, evidence=(), notice=""):
        return dict(
            status=status,
            answer=message,
            evidence=list(evidence),
            mode="extractive",
            notice=notice,
            latency_ms=round((perf_counter() - started) * 1000, 2),
        )

    topics = care_topics(question) if include_care else set()
    comm_topics = communication_topics(question) if include_comm else set()
    safe_topics = safety_topics(question) if include_safety else set()
    food_topics = nutrition_topics(question) if include_nutrition else set()
    family_topics = support_topics(question) if include_support else set()
    family_policy = include_support and is_policy_query(question, category)
    if category is not None and include_nutrition:
        food_topics.intersection_update({category})
    if category is not None and include_support:
        family_topics.intersection_update({category})
        family_policy = family_policy and supports_topic(CAREGIVER_SUPPORT, category)
    if category is not None and include_safety and not supports_topic(SAFETY, category):
        safe_topics = set()
    daily_support = include_care or include_comm
    if (include_safety or include_nutrition) and (guidance := safety_boundary(question)):
        return result("needs_clinician", guidance)
    if include_nutrition and (guidance := nutrition_boundary(question)):
        return result("needs_clinician", guidance)
    if include_support and (guidance := support_boundary(question)):
        return result("needs_clinician", guidance)
    if family_policy and (notice := policy_notice(question, jurisdiction)):
        return result("insufficient", notice)
    if daily_support and CARE_EMERGENCY.search(question):
        return result("needs_clinician", "如有人正在呼吸困难或可能窒息，请立即联系当地急救服务。")
    if (PERSONAL.search(question) and CAREGIVER_STRESS not in family_topics and not family_policy) or (
        daily_support
        and (CARE_HIGH_RISK.search(question) or (DYSPHAGIA not in food_topics and CARE_SWALLOWING.search(question)))
    ):
        return result(
            "needs_clinician", "现有资料只能支持一般科普。具体症状、诊断和用药请由医疗专业人员结合个人情况评估。"
        )
    if (
        not (
            MEDICAL.search(question)
            or topics
            or comm_topics
            or safe_topics
            or food_topics
            or family_topics
            or family_policy
        )
        or INJECTION.search(question)
        or UNSUPPORTED_CURE_CLAIM.search(question)
        or (daily_support and not safe_topics and NON_CARE_DOMAIN.search(question))
        or (include_comm and DIALECT_CLAIM.search(question))
        or (safe_topics and (UNSUPPORTED_GUARANTEE.search(question) or OUTSIDE_SAFETY_SCOPE.search(question)))
        or (food_topics and UNSUPPORTED_NUTRITION.search(question))
    ):
        return result("insufficient", "当前已审核的医学资料不足以回答这个问题。")
    hits = (
        retrieval.search(question, 16, category, jurisdiction=jurisdiction)
        if family_policy
        else retrieval.search(question, 16, category)
    )

    written = bool(comm_topics and WRITTEN_CUE.search(question))
    safety_facets = [marker for pattern, marker in SAFETY_FACETS if safe_topics and pattern.search(question)]
    safety_details = [marker for pattern, marker in SAFETY_DETAILS if safe_topics and pattern.search(question)]
    food_facets = [marker for pattern, marker in NUTRITION_FACETS if food_topics and pattern.search(question)]
    family_facets = [marker for pattern, marker in SUPPORT_FACETS if family_topics and pattern.search(question)]

    def supports(hit):
        if hit.get("corpus") == CAREGIVER_SUPPORT:
            if family_policy:
                return hit["score"] >= 0.78 and CAREGIVER_RIGHTS in hit["topics"] and policy_applies(hit, jurisdiction)
            return (
                hit["score"] >= 0.78
                and bool(family_topics.intersection(hit["topics"]))
                and not hit["jurisdiction"]
                and all(marker.search(hit["text"]) for marker in family_facets)
            )
        if hit.get("corpus") == SAFETY:
            return (
                hit["score"] >= 0.80
                and bool(safe_topics.intersection(hit["topics"]))
                and sum(bool(marker.search(hit["text"])) for marker in safety_facets) * 2 >= len(safety_facets)
                and all(marker.search(hit["text"]) for marker in safety_details)
            )
        if safety_details:
            return False
        if hit.get("corpus") == NUTRITION_SLEEP:
            return (
                hit["score"] >= 0.79
                and bool(food_topics.intersection(hit["topics"]))
                and all(marker.search(hit["text"]) for marker in food_facets)
            )
        if hit.get("corpus") == CAREGIVING:
            return hit["score"] >= 0.79 and bool(topics.intersection(hit["topics"]))
        if hit.get("corpus") == COMMUNICATION:
            requested = comm_topics - {COMM_TOPICS[0]} or comm_topics
            facets = [marker for pattern, marker in COMM_FACETS if pattern.search(question)]
            return (
                hit["score"] >= 0.80
                and bool(requested.intersection(hit["topics"]))
                and (
                    bool(WRITTEN_EVIDENCE.search(hit["text"]))
                    if written
                    else not facets or any(marker.search(hit["text"]) for marker in facets)
                )
            )
        return hit["score"] >= 0.82 and matches_focus(question, hit["text"])

    supported = next((hit for hit in hits if supports(hit)), None)
    if supported is None:
        if family_policy:
            return result("insufficient", "当前已核验的地区政策不足以回答。请向当地主管部门核实具体条件和办理方式。")
        return result("insufficient", "检索到的已审核资料不足以支持回答。")
    message = (
        "以下为已审核的卫生政策原文摘录。"
        if supported["category"] == POLICY_CATEGORY
        else "以下为已审核资料中的相关原文摘录。"
    )
    notice = policy_reference_notice(jurisdiction) if family_policy else ""
    return result("answered", message, [supported], notice)
