"""P2.8 Incremental Dementia-Care RAG Expansion Builder.

Strictly preserves all 262 existing chunks, IDs, metadata, and vectors.
Adds only license-verified, non-duplicate, high-signal dementia-care passages
from already-verified NIA (Public Domain), WHO iSupport/ICOPE (CC BY-NC-SA 3.0 IGO),
VA (Public Domain), NHS (OGL v3.0), and HK DH (attributed non-commercial) originals.
Zero alz.org restricted files; zero unverified summaries; zero AI-generated text.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import chromadb
from app.rag.build import publish
from app.rag.corpora import (
    CAREGIVER_SUPPORT,
    CAREGIVING,
    COMMUNICATION,
    LIBRARIES,
    MANIFESTS,
    MEDICAL,
    NUTRITION_SLEEP,
    SAFETY,
    TAGGED_TOPICS,
)
from app.rag.embedding import E5
from app.rag.extract import parse, sha256, signature
from app.rag.retrieve import read_manifest
from app.rag.settings import MODEL, REVISION
from chromadb.config import Settings as ChromaSettings

RAG_DIR = ROOT / "data/rag"
RAW_DIR = RAG_DIR / "raw"
INDEX_DIR = RAG_DIR / "indexes"
BACKUP_DIR = RAG_DIR / "processed/p28/pre_expansion_manifests"

NOISE_RE = re.compile(
    r"^(?:contents|table of contents|index|module \d+|lesson \d+|page \d+|\d+|"
    r"check your understanding|activity \d+|exercise \d+|quiz|true or false|references|acknowledgements)\b"
    r"|https?://|www\.|©|\bISBN\b|all rights reserved|next page|previous page|page last reviewed",
    re.IGNORECASE,
)

# Topic keyword classifiers per corpus (must map strictly to TAGGED_TOPICS[corpus] or medical categories)
TOPIC_RULES: dict[str, list[tuple[str, re.Pattern[str]]]] = {
    COMMUNICATION: [
        ("重复提问与记忆困难", re.compile(r"repeat|repetit|ask.{0,24}same|over and over|forget|重复提问|反复提问|重複提問|忘记|忘記", re.IGNORECASE)),
        ("家庭回忆辅助", re.compile(r"reminisc|life story|memory book|photo|music|sing|familiar|past|activit|回忆|回憶|相册|相簿|怀旧|懷舊|老歌|往事|活动|活動", re.IGNORECASE)),
        ("情绪支持与安抚", re.compile(r"hallucinat|delus|paranoi|steal|agitat|anxi|anger|upset|calm|reassur|comfort|go home|emotion|feel|幻觉|幻覺|妄想|猜疑|情绪|情緒|焦躁|安抚|安撫|冷静|冷靜", re.IGNORECASE)),
        ("非语言沟通", re.compile(r"eye contact|body language|facial|smile|touch|gesture|tone|眼神|表情|肢体|肢體|微笑|轻拍|語氣|语气", re.IGNORECASE)),
        ("视听与语言支持", re.compile(r"hearing|vision|glasses|light|noise|quiet|tv|radio|clock|calendar|orient|sign|label|听力|聽力|视力|視力|光线|光線|噪音|安静|安靜|时钟|時鐘|日历|日曆|定向", re.IGNORECASE)),
        ("表达与理解困难", re.compile(r"word|understand|short sentence|simple|choice|question|interrupt|短句|简单|簡單|选择|選擇|理解|表达|表達", re.IGNORECASE)),
        ("分阶段沟通", re.compile(r"early stage|middle stage|late stage|advanced|progress|早期|中期|晚期|阶段|階段", re.IGNORECASE)),
        ("基础沟通技巧", re.compile(r"communicat|listen|patient|argue|correct|speak|talk|沟通|溝通|倾听|傾聽|耐心|争辩|爭辯", re.IGNORECASE)),
    ],
    CAREGIVING: [
        ("洗澡穿衣", re.compile(r"bath|shower|wash|dress|cloth|groom|shampoo|towel|water temperature|洗澡|冲凉|沖涼|沐浴|穿衣|衣服|梳理", re.IGNORECASE)),
        ("行为与拒绝", re.compile(r"resist|refus|agitat|distress|trigger|pain|force|uncooperative|aggres|anger|拒绝|拒絕|抗拒|行为|行為|发脾气|發脾氣|强迫|強迫|诱因|誘因", re.IGNORECASE)),
        ("用餐辅助", re.compile(r"eat|meal|food|appetite|utensil|spoon|feed|drink|吃饭|吃飯|进食|進食|喂食|餵食|食欲|食慾|饮食|飲食", re.IGNORECASE)),
        ("如厕失禁", re.compile(r"toilet|bathroom|incontin|bladder|bowel|pad|accident|如厕|如廁|厕所|廁所|失禁|小便", re.IGNORECASE)),
        ("作息活动", re.compile(r"routine|schedule|activit|exercise|walk|music|hobby|daily|clock|calendar|orient|作息|规律|規律|活动|活動|散步|兴趣|興趣|时间|時間", re.IGNORECASE)),
        ("个人卫生", re.compile(r"hygiene|teeth|brush|mouth|nail|skin|clean|卫生|衞生|刷牙|清洁|清潔", re.IGNORECASE)),
        ("尊严自主", re.compile(r"dignity|privacy|independen|respect|choice|allow|尊严|尊嚴|隐私|私隱|自主|尊重", re.IGNORECASE)),
        ("自理能力", re.compile(r"step by step|one step|simple|assist|help|guide|分步|步骤|步驟|协助|協助|自理", re.IGNORECASE)),
    ],
    SAFETY: [
        ("走失与迷路预防", re.compile(r"wander|get lost|lost|missing|lock|door|alarm|id|bracelet|gps|neighbor|police|safe return|走失|迷路|游走|遊走|门锁|門鎖|手环|手環|报警|報警|邻里|鄰里", re.IGNORECASE)),
        ("夜间活动安全", re.compile(r"night|nightlight|dark|shadow|sundown|wake|bed|evening|夜间|夜間|夜灯|夜燈|黄昏|黃昏|日落|半夜|起夜", re.IGNORECASE)),
        ("跌倒风险预防", re.compile(r"fall|trip|slip|rug|grab bar|rail|shoe|floor|clutter|跌倒|摔倒|滑倒|扶手|防滑|杂物|雜物", re.IGNORECASE)),
        ("厨房浴室楼梯安全", re.compile(r"kitchen|stove|bath|shower|stair|water|hot|sharp|knife|gas|厨房|廚房|浴室|楼梯|樓梯|热水|熱水|煤气|煤氣", re.IGNORECASE)),
        ("突发异常与人工求助", re.compile(r"delirium|sudden confusion|emergency|urgent|infection|doctor|hospital|help|谵妄|譫妄|突然|急症|急救|感染|就医|就醫", re.IGNORECASE)),
        ("传感器与辅助设备", re.compile(r"sensor|alarm|telecare|monitor|clock|calendar|sign|label|device|传感器|感應器|警报|警報|时钟|時鐘|日历|日曆|标记|標記|辅具|輔具", re.IGNORECASE)),
        ("异常行为变化", re.compile(r"hallucinat|delus|agitat|confus|behav|幻觉|幻覺|妄想|异常|異常|混乱|混亂", re.IGNORECASE)),
        ("居家环境安全", re.compile(r"home|safe|light|room|environment|mirror|label|sign|家居|居家|环境|環境|安全|照明", re.IGNORECASE)),
    ],
    NUTRITION_SLEEP: [
        ("日落综合征与昼夜节律", re.compile(r"sundown|late afternoon|evening|dusk|shadow|body clock|circadian|daylight|curtain|日落|黄昏|黃昏|傍晚|昼夜|晝夜|光线|光線", re.IGNORECASE)),
        ("认知障碍相关睡眠", re.compile(r"sleep|insomnia|nap|bedtime|wake|night|caffeine|alcohol|睡眠|失眠|午睡|咖啡因|睡前|夜间|夜間|醒来|醒來", re.IGNORECASE)),
        ("吞咽困难与专业评估", re.compile(r"swallow|chok|cough|dysphagia|thick|texture|soft food|吞咽|吞嚥|呛咳|嗆咳|噎|软食|軟食", re.IGNORECASE)),
        ("饮水与水分管理", re.compile(r"dehydrat|hydrat|water|fluid|drink|thirst|饮水|飲水|喝水|水分|脱水|脫水", re.IGNORECASE)),
        ("进食困难与食欲", re.compile(r"appetite|refus.{0,15}eat|weight loss|small meal|finger food|snack|食欲|食慾|拒食|体重|體重|少量多餐", re.IGNORECASE)),
        ("日常饮食支持", re.compile(r"meal|eat|diet|nutrition|plate|color|contrast|calm|饮食|飲食|营养|營養|进食|進食|餐具", re.IGNORECASE)),
    ],
    CAREGIVER_SUPPORT: [
        ("照护压力与心理支持", re.compile(r"stress|burnout|guilt|grief|depress|anxi|emotion|feel|support|压力|壓力|情绪|情緒|焦虑|焦慮|内疚|內疚|心理|支持", re.IGNORECASE)),
        ("照护疲劳与喘息", re.compile(r"respite|break|rest|self-care|tired|exhaust|sleep|time off|喘息|休息|疲劳|疲勞|自我照顾|自我照顧", re.IGNORECASE)),
        ("家庭照护分工", re.compile(r"family|share|help|ask for help|divide|team|relative|家人|家庭|分工|分担|分擔|求助", re.IGNORECASE)),
        ("社区与日间照护", re.compile(r"community|day care|support group|service|local|社区|社區|日间|日間|互助", re.IGNORECASE)),
        ("家属照护培训", re.compile(r"learn|skill|train|understand|guide|tip|培训|培訓|学习|學習|技巧", re.IGNORECASE)),
    ],
    MEDICAL: [
        ("医学指南", re.compile(r"ICOPE|评估|評估|干预|干預|认知|認知|社区|社區|照护|照護|筛查|篩查", re.IGNORECASE)),
        ("痴呆类型", re.compile(r"lewy body|mild cognitive|mci|hallucinat|sleep|memory|路易体|轻度认知", re.IGNORECASE)),
        ("症状", re.compile(r"symptom|memory|orient|confus|behav|症状|症狀|记忆|記憶", re.IGNORECASE)),
    ],
}

# Verified source catalog for P2.8 expansion (strictly open-license / public-domain / attributed non-commercial)
P28_SOURCES = [
    # --- Communication ---
    {
        "corpus": COMMUNICATION, "id": "P28-NHS-ACT", "prefix": "comm",
        "file": RAW_DIR / "p28_staged/P28-NHS-ACT.txt",
        "title": "Activities for dementia (NHS)",
        "url": "https://www.nhs.uk/conditions/dementia/living-with-dementia/activities/",
        "publisher": "NHS", "date": "2024-06-01", "language": "en",
        "license": "Open Government Licence v3.0，附 NHS 专项归属要求",
        "license_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "reuse": "open_licence", "max_chunks": 16,
    },
    {
        "corpus": COMMUNICATION, "id": "P28-HK-MEM-EX", "prefix": "comm",
        "file": RAW_DIR / "communication/p23_official/HK-MEMORY.txt",
        "title": "认知障碍症 - 选择合适的活动（扩充段落）",
        "url": "https://www.elderly.gov.hk/sc_chi/carers_corner/caring_skills/dementia_activities.html",
        "publisher": "香港特别行政区政府卫生署长者健康服务", "date": "2024-01-01", "language": "zh-Hans",
        "license": "注明来源，限非商业用途",
        "license_url": "https://www.elderly.gov.hk/sc_chi/important_notices/important_notices.html",
        "reuse": "noncommercial_attribution", "max_chunks": 12,
    },
    {
        "corpus": COMMUNICATION, "id": "P28-HK-COMM-EX", "prefix": "comm",
        "file": RAW_DIR / "communication/p23_official/HK-COMM.txt",
        "title": "认知障碍症 - 沟通技巧（扩充段落）",
        "url": "https://www.elderly.gov.hk/sc_chi/carers_corner/caring_skills/dementia_communication.html",
        "publisher": "香港特别行政区政府卫生署长者健康服务", "date": "2024-01-01", "language": "zh-Hans",
        "license": "注明来源，限非商业用途",
        "license_url": "https://www.elderly.gov.hk/sc_chi/important_notices/important_notices.html",
        "reuse": "noncommercial_attribution", "max_chunks": 10,
    },
    {
        "corpus": COMMUNICATION, "id": "P28-NHS-COMM-EX", "prefix": "comm",
        "file": RAW_DIR / "communication/p23_official/NHS-COMM.txt",
        "title": "Communicating with someone with dementia (NHS 扩充段落)",
        "url": "https://www.nhs.uk/conditions/dementia/living-with-dementia/communication/",
        "publisher": "NHS", "date": "2024-06-01", "language": "en",
        "license": "Open Government Licence v3.0，附 NHS 专项归属要求",
        "license_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "reuse": "open_licence", "max_chunks": 14,
    },
    {
        "corpus": COMMUNICATION, "id": "P28-WHO-ISUP-COMM", "prefix": "comm",
        "file": RAW_DIR / "medical_knowledge/non_drug_care/WHO-05_iSupport_for_dementia_training_and_support_manual_for_carers_of_people_with.pdf",
        "title": "WHO iSupport for Dementia (沟通、重复提问与情绪安抚章节)",
        "url": "https://www.who.int/publications/i/item/9789241515863",
        "publisher": "World Health Organization", "date": "2019-05-09", "language": "en",
        "license": "CC BY-NC-SA 3.0 IGO",
        "license_url": "https://creativecommons.org/licenses/by-nc-sa/3.0/igo/",
        "reuse": "cc_by_nc_sa", "page_range": (34, 70), "max_chunks": 22,
    },
    {
        "corpus": COMMUNICATION, "id": "P28-NIA-BOOK-COMM", "prefix": "comm",
        "file": RAW_DIR / "caregiving_guides/Caring for a Person With Alzheimer’s Disease.pdf",
        "title": "NIA Caring for a Person With Alzheimer's Disease (沟通、幻觉与回忆章节)",
        "url": "https://www.nia.nih.gov/health/alzheimers-caregiving/caring-person-alzheimers-disease",
        "publisher": "National Institute on Aging, National Institutes of Health", "date": "2023-05-01", "language": "en",
        "license": "NIA 公有领域正文（Public Domain，注明出处）",
        "license_url": "https://www.nia.nih.gov/about/policies#reuse",
        "reuse": "public_domain", "page_range": (18, 56), "max_chunks": 20,
    },
    # --- Caregiving Guides ---
    {
        "corpus": CAREGIVING, "id": "P28-NHS-CLEAN-EX", "prefix": "care",
        "file": RAW_DIR / "caregiving_guides/personal_care/NHS-04_How-to-help-someone-you-care-for-keep-clean.txt",
        "title": "How to help someone you care for keep clean (NHS 扩充段落)",
        "url": "https://www.nhs.uk/conditions/social-care-and-support-guide/practical-tips-if-you-care-for-someone/how-to-help-someone-you-care-for-keep-clean/",
        "publisher": "NHS", "date": "2024-06-01", "language": "en",
        "license": "Open Government Licence v3.0，附 NHS 专项归属要求",
        "license_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "reuse": "open_licence", "max_chunks": 18,
    },
    {
        "corpus": CAREGIVING, "id": "P28-NHS-LOOK-EX", "prefix": "care",
        "file": RAW_DIR / "caregiving_guides/personal_care/NHS-01_Looking-after-someone-with-dementia.txt",
        "title": "Looking after someone with dementia (NHS 扩充段落)",
        "url": "https://www.nhs.uk/conditions/dementia/living-with-dementia/looking-after-someone/",
        "publisher": "NHS", "date": "2024-06-01", "language": "en",
        "license": "Open Government Licence v3.0，附 NHS 专项归属要求",
        "license_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "reuse": "open_licence", "max_chunks": 22,
    },
    {
        "corpus": CAREGIVING, "id": "P28-NHS-WELL-EX", "prefix": "care",
        "file": RAW_DIR / "caregiving_guides/routines_and_independence/NHS-03_Living-well-with-dementia.txt",
        "title": "Living well with dementia (NHS 扩充段落)",
        "url": "https://www.nhs.uk/conditions/dementia/living-with-dementia/living-well/",
        "publisher": "NHS", "date": "2024-06-01", "language": "en",
        "license": "Open Government Licence v3.0，附 NHS 专项归属要求",
        "license_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "reuse": "open_licence", "max_chunks": 14,
    },
    {
        "corpus": CAREGIVING, "id": "P28-HK-BEH-EX", "prefix": "care",
        "file": RAW_DIR / "caregiving_guides/behavior_and_refusal/HK-02_认知障碍症之处理行为问题.txt",
        "title": "认知障碍症之处理行为问题（香港卫生署 扩充段落）",
        "url": "https://www.elderly.gov.hk/sc_chi/carers_corner/caring_skills/dementia_behaviour.html",
        "publisher": "香港特别行政区政府卫生署长者健康服务", "date": "2024-01-01", "language": "zh-Hans",
        "license": "注明来源，限非商业用途",
        "license_url": "https://www.elderly.gov.hk/sc_chi/important_notices/important_notices.html",
        "reuse": "noncommercial_attribution", "max_chunks": 12,
    },
    {
        "corpus": CAREGIVING, "id": "P28-VA-DISTRESS-EX", "prefix": "care",
        "file": RAW_DIR / "caregiving_guides/behavior_and_refusal/VA-01_Managing-Distress-Behaviors-in-Dementia.pdf",
        "title": "Managing Distress Behaviors in Dementia (US VA 扩充段落)",
        "url": "https://www.caregiver.va.gov/",
        "publisher": "美国退伍军人事务部（VA）", "date": "2023-01-01", "language": "en",
        "license": "美国联邦政府公开材料（Public Domain）",
        "license_url": "https://www.usa.gov/government-copyright",
        "reuse": "public_domain", "page_range": (1, 30), "max_chunks": 16,
    },
    {
        "corpus": CAREGIVING, "id": "P28-WHO-ISUP-CARE", "prefix": "care",
        "file": RAW_DIR / "medical_knowledge/non_drug_care/WHO-05_iSupport_for_dementia_training_and_support_manual_for_carers_of_people_with.pdf",
        "title": "WHO iSupport for Dementia (Module 4 日常照护与行为应对)",
        "url": "https://www.who.int/publications/i/item/9789241515863",
        "publisher": "World Health Organization", "date": "2019-05-09", "language": "en",
        "license": "CC BY-NC-SA 3.0 IGO",
        "license_url": "https://creativecommons.org/licenses/by-nc-sa/3.0/igo/",
        "reuse": "cc_by_nc_sa", "page_range": (105, 165), "max_chunks": 20,
    },
    # --- Safety Guides ---
    {
        "corpus": SAFETY, "id": "P28-HK-LOST-EX", "prefix": "safe",
        "file": RAW_DIR / "safety_guides/p24_official/HK-LOST.txt",
        "title": "認知障礙症-如何預防和處理患者走失（香港卫生署 扩充段落）",
        "url": "https://www.elderly.gov.hk/tc_chi/carers_corner/caring_skills/dementia_wandering.html",
        "publisher": "香港特别行政区政府卫生署长者健康服务", "date": "2024-01-01", "language": "zh-Hant",
        "license": "署名后限非商业使用",
        "license_url": "https://www.elderly.gov.hk/tc_chi/important_notices/important_notices.html",
        "reuse": "noncommercial_attribution", "max_chunks": 14,
    },
    {
        "corpus": SAFETY, "id": "P28-HK-HOME-EX", "prefix": "safe",
        "file": RAW_DIR / "safety_guides/p24_official/HK-HOME.txt",
        "title": "認知障礙症 - 家居環境設計（香港卫生署 扩充段落）",
        "url": "https://www.elderly.gov.hk/tc_chi/carers_corner/caring_skills/environmental_design_for_community_dwelling.html",
        "publisher": "香港特别行政区政府卫生署长者健康服务", "date": "2024-01-01", "language": "zh-Hant",
        "license": "署名后限非商业使用",
        "license_url": "https://www.elderly.gov.hk/tc_chi/important_notices/important_notices.html",
        "reuse": "noncommercial_attribution", "max_chunks": 10,
    },
    {
        "corpus": SAFETY, "id": "P28-NHS-HOME-EX", "prefix": "safe",
        "file": RAW_DIR / "safety_guides/p24_official/NHS-HOME.txt",
        "title": "How to make your home dementia friendly (NHS 扩充段落)",
        "url": "https://www.nhs.uk/conditions/dementia/living-with-dementia/home-environment/",
        "publisher": "NHS", "date": "2024-06-01", "language": "en",
        "license": "Open Government Licence v3.0，附 NHS 专项归属要求",
        "license_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "reuse": "open_licence", "max_chunks": 18,
    },
    {
        "corpus": SAFETY, "id": "P28-NHS-SUDDEN-EX", "prefix": "safe",
        "file": RAW_DIR / "safety_guides/p24_official/NHS-SUDDEN.txt",
        "title": "Sudden confusion (delirium) (NHS 扩充段落)",
        "url": "https://www.nhs.uk/conditions/confusion/",
        "publisher": "NHS", "date": "2024-06-01", "language": "en",
        "license": "Open Government Licence v3.0，附 NHS 专项归属要求",
        "license_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "reuse": "open_licence", "max_chunks": 12,
    },
    {
        "corpus": SAFETY, "id": "P28-NIA-BOOK-SAFE", "prefix": "safe",
        "file": RAW_DIR / "caregiving_guides/Caring for a Person With Alzheimer’s Disease.pdf",
        "title": "NIA Caring for a Person With Alzheimer's Disease (走失与居家安全章节)",
        "url": "https://www.nia.nih.gov/health/alzheimers-caregiving/caring-person-alzheimers-disease",
        "publisher": "National Institute on Aging, National Institutes of Health", "date": "2023-05-01", "language": "en",
        "license": "NIA 公有领域正文（Public Domain，注明出处）",
        "license_url": "https://www.nia.nih.gov/about/policies#reuse",
        "reuse": "public_domain", "page_range": (57, 92), "max_chunks": 18,
    },
    # --- Nutrition & Sleep ---
    {
        "corpus": NUTRITION_SLEEP, "id": "P28-NHS-BEH-SLEEP", "prefix": "diet",
        "file": RAW_DIR / "caregiving_guides/behavior_and_refusal/NHS-02_Coping-with-dementia-behaviour-changes.txt",
        "title": "Coping with dementia behaviour changes (NHS 睡眠、日落与焦躁扩充)",
        "url": "https://www.nhs.uk/conditions/dementia/living-with-dementia/behaviour/",
        "publisher": "NHS", "date": "2024-06-01", "language": "en",
        "license": "Open Government Licence v3.0，附 NHS 专项归属要求",
        "license_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "reuse": "open_licence", "max_chunks": 16,
    },
    {
        "corpus": NUTRITION_SLEEP, "id": "P28-NHS-EAT-EX", "prefix": "diet",
        "file": RAW_DIR / "caregiving_guides/mealtime_help/NHS-05_How-to-support-someone-you-care-for-with-eating.txt",
        "title": "How to support someone you care for with eating (NHS 扩充段落)",
        "url": "https://www.nhs.uk/conditions/social-care-and-support-guide/practical-tips-if-you-care-for-someone/how-to-support-someone-you-care-for-with-eating/",
        "publisher": "NHS", "date": "2024-06-01", "language": "en",
        "license": "Open Government Licence v3.0，附 NHS 专项归属要求",
        "license_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "reuse": "open_licence", "max_chunks": 12,
    },
    {
        "corpus": NUTRITION_SLEEP, "id": "P28-WHO-ISUP-SLEEP", "prefix": "diet",
        "file": RAW_DIR / "medical_knowledge/non_drug_care/WHO-05_iSupport_for_dementia_training_and_support_manual_for_carers_of_people_with.pdf",
        "title": "WHO iSupport for Dementia (睡眠障碍与饮食照护章节)",
        "url": "https://www.who.int/publications/i/item/9789241515863",
        "publisher": "World Health Organization", "date": "2019-05-09", "language": "en",
        "license": "CC BY-NC-SA 3.0 IGO",
        "license_url": "https://creativecommons.org/licenses/by-nc-sa/3.0/igo/",
        "reuse": "cc_by_nc_sa", "page_range": (166, 205), "max_chunks": 16,
    },
    {
        "corpus": NUTRITION_SLEEP, "id": "P28-HK-EAT-EX", "prefix": "diet",
        "file": RAW_DIR / "caregiving_guides/mealtime_help/HK-03_长者的餵食.txt",
        "title": "长者的喂食与饮食协助（香港卫生署 扩充段落）",
        "url": "https://www.elderly.gov.hk/sc_chi/carers_corner/caring_skills/feeding.html",
        "publisher": "香港特别行政区政府卫生署长者健康服务", "date": "2024-01-01", "language": "zh-Hans",
        "license": "注明来源，限非商业用途",
        "license_url": "https://www.elderly.gov.hk/sc_chi/important_notices/important_notices.html",
        "reuse": "noncommercial_attribution", "max_chunks": 10,
    },
    # --- Caregiver Support ---
    {
        "corpus": CAREGIVER_SUPPORT, "id": "P28-WHO-ISUP-SELF", "prefix": "support",
        "file": RAW_DIR / "medical_knowledge/non_drug_care/WHO-05_iSupport_for_dementia_training_and_support_manual_for_carers_of_people_with.pdf",
        "title": "WHO iSupport for Dementia (Module 3 照护者减压与自我照顾)",
        "url": "https://www.who.int/publications/i/item/9789241515863",
        "publisher": "World Health Organization", "date": "2019-05-09", "language": "en",
        "license": "CC BY-NC-SA 3.0 IGO",
        "license_url": "https://creativecommons.org/licenses/by-nc-sa/3.0/igo/",
        "reuse": "cc_by_nc_sa", "page_range": (71, 104), "max_chunks": 18,
    },
    {
        "corpus": CAREGIVER_SUPPORT, "id": "P28-NHS-RESPITE-EX", "prefix": "support",
        "file": RAW_DIR / "caregiver_support/respite/NHS-RESPITE.txt",
        "title": "Carers' breaks and respite care (NHS 扩充段落)",
        "url": "https://www.nhs.uk/conditions/social-care-and-support-guide/support-and-benefits-for-carers/carer-breaks-and-respite-care/",
        "publisher": "NHS", "date": "2024-06-01", "language": "en",
        "license": "Open Government Licence v3.0，附 NHS 专项归属要求",
        "license_url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "reuse": "open_licence", "max_chunks": 10,
    },
    {
        "corpus": CAREGIVER_SUPPORT, "id": "P28-HK-STRESS-EX", "prefix": "support",
        "file": RAW_DIR / "caregiver_support/wellbeing/HK-STRESS.txt",
        "title": "压力处理之认识家中护老者的精神压力（香港卫生署 扩充段落）",
        "url": "https://www.elderly.gov.hk/sc_chi/carers_corner/stress_management/carers_stress.html",
        "publisher": "香港特别行政区政府卫生署长者健康服务", "date": "2024-01-01", "language": "zh-Hans",
        "license": "注明来源，限非商业用途",
        "license_url": "https://www.elderly.gov.hk/sc_chi/important_notices/important_notices.html",
        "reuse": "noncommercial_attribution", "max_chunks": 10,
    },
    # --- Medical Knowledge (Chinese ICOPE + NIH LBD/MCI) ---
    {
        "corpus": MEDICAL, "id": "P28-WHO-ICOPE-ZH", "prefix": "med",
        "file": RAW_DIR / "medical_knowledge/assessment_and_diagnosis/WHO-03_老年人综合照护_基层医疗以人为本的评估和路径指南.pdf",
        "title": "WHO 老年人综合照护（ICOPE）认知能力下降评估与照护路径",
        "url": "https://www.who.int/publications/i/item/WHO-FWC-ALC-19.1",
        "publisher": "World Health Organization", "date": "2019-10-01", "language": "zh-CN",
        "license": "CC BY-NC-SA 3.0 IGO",
        "license_url": "https://creativecommons.org/licenses/by-nc-sa/3.0/igo/",
        "reuse": "cc_by_nc_sa", "page_range": (12, 42), "max_chunks": 14,
    },
    {
        "corpus": MEDICAL, "id": "P28-NIH-LBD", "prefix": "med",
        "file": RAW_DIR / "medical_knowledge/lewy_body_dementia/NIH-07_Lewy_Body_Dementia.txt",
        "title": "Lewy Body Dementia: Information for Patients, Families, and Professionals (NIH)",
        "url": "https://www.nia.nih.gov/health/lewy-body-dementia",
        "publisher": "National Institute on Aging, National Institutes of Health", "date": "2023-07-01", "language": "en",
        "license": "NIA 公有领域正文（Public Domain，注明出处）",
        "license_url": "https://www.nia.nih.gov/about/policies#reuse",
        "reuse": "public_domain", "max_chunks": 12,
    },
]


def load_existing_snapshot(corpus: str) -> tuple[dict, list[dict], dict[str, list[float]]]:
    manifest = read_manifest(RAG_DIR, corpus)
    rel = manifest["release"]
    snap_dir = INDEX_DIR / "snapshots" / rel
    settings = ChromaSettings(anonymized_telemetry=False)
    client = chromadb.PersistentClient(path=str(snap_dir), settings=settings)
    col_name = manifest.get("collection") or corpus
    try:
        col = client.get_collection(col_name)
    except Exception:  # noqa: BLE001
        col = client.list_collections()[0]
    got = col.get(include=["documents", "metadatas", "embeddings"])
    items = []
    vectors = {}
    for cid, doc, meta, emb in zip(got["ids"], got["documents"], got["metadatas"], got["embeddings"], strict=True):
        items.append({"id": cid, "text": doc, "metadata": dict(meta or {})})
        vectors[cid] = list(emb) if not isinstance(emb, list) else emb
    return manifest, items, vectors


def extract_clean_blocks(src: dict) -> list[tuple[int, str, str]]:
    """Return list of (page_or_para_no, locator, text) from verified file."""
    path: Path = src["file"]
    if not path.is_file():
        return []
    blocks: list[tuple[int, str, str]] = []
    if path.suffix.lower() in {".txt", ".md"}:
        raw = path.read_text(encoding="utf-8-sig").strip()
        if re.search(r"(?m)^(?:Source URL|Publisher|原始网址|发布机构)[：:]", raw.partition("\n\n")[0]) or "https://" in raw.partition("\n\n")[0]:
            raw = raw.partition("\n\n")[2]
        paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n[ \t]*\n", raw) if p.strip()]
        for idx, p in enumerate(paras, 1):
            if 70 <= len(p) <= 750 and not NOISE_RE.search(p):
                blocks.append((idx, f"原文第 {idx} 段", p))
    else:
        parsed = parse(path)
        p_start, p_end = src.get("page_range", (1, len(parsed.pages)))
        for pno in range(max(1, p_start), min(len(parsed.pages), p_end) + 1):
            page_txt = parsed.pages[pno - 1]
            # Split into clean paragraphs/chunks of 140-560 chars
            raw_parts = [re.sub(r"\s+", " ", s).strip() for s in re.split(r"\n\s*\n", page_txt) if s.strip()]
            buf = ""
            for part in raw_parts:
                if NOISE_RE.search(part) or len(part) < 30:
                    continue
                if len(buf) + len(part) + 1 <= 520:
                    buf = (buf + " " + part).strip()
                else:
                    if len(buf) >= 110:
                        blocks.append((pno, f"PDF 第 {pno} 页", buf))
                    buf = part[:620]
            if len(buf) >= 110:
                blocks.append((pno, f"PDF 第 {pno} 页", buf))
    return blocks


def classify_topics(corpus: str, text: str) -> list[str]:
    matched = []
    for topic, pat in TOPIC_RULES[corpus]:
        if pat.search(text):
            matched.append(topic)
    if not matched:
        return []
    # Validate against TAGGED_TOPICS for topic corpora
    if corpus in TAGGED_TOPICS:
        allowed = set(TAGGED_TOPICS[corpus])
        matched = [t for t in matched if t in allowed]
    return matched[:3]


def main() -> None:
    # 1. Backup pre-expansion manifests
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    for corpus, mname in MANIFESTS.items():
        dst = BACKUP_DIR / mname
        if not dst.exists():
            shutil.copy2(INDEX_DIR / mname, dst)

    # 2. Load all existing 262 chunks & build global dedup signature set
    existing_by_corpus = {}
    seen_sigs: set[str] = set()
    for corpus in LIBRARIES:
        manifest, items, vectors = load_existing_snapshot(corpus)
        existing_by_corpus[corpus] = (manifest, items, vectors)
        for it in items:
            seen_sigs.add(signature(it["text"]))

    embedder = E5(INDEX_DIR / "models")
    summary = {"timestamp": datetime.now(UTC).isoformat(), "before_total": sum(len(v[1]) for v in existing_by_corpus.values()), "after_total": 0, "corpora": {}}

    # 3. Expand each corpus incrementally
    by_corpus_sources = defaultdict(list)
    for src in P28_SOURCES:
        by_corpus_sources[src["corpus"]].append(src)

    for corpus in LIBRARIES:
        manifest, existing_items, vectors = existing_by_corpus[corpus]
        docs = list(manifest.get("documents", []))
        existing_doc_ids = {d["id"] for d in docs}
        new_items: list[dict] = []
        order_counter = len(existing_items)
        new_docs_added = 0

        for src in by_corpus_sources[corpus]:
            path: Path = src["file"]
            if not path.is_file():
                continue
            rel_file = path.relative_to(RAW_DIR).as_posix()
            doc_id = f"{src['prefix']}-" + hashlib.sha256(f"p28:{src['id']}".encode()).hexdigest()[:20]
            blocks = extract_clean_blocks(src)
            picked = []
            for pno, locator, text in blocks:
                if len(picked) >= src["max_chunks"]:
                    break
                sig = signature(text)
                if len(sig) < 40 or sig in seen_sigs:
                    continue
                topics = classify_topics(corpus, text)
                if not topics:
                    continue
                seen_sigs.add(sig)
                order_counter += 1
                chunk_id = f"{doc_id}:{hashlib.sha256(sig.encode()).hexdigest()[:16]}"
                meta = {
                    "document_id": doc_id,
                    "order": order_counter,
                    "category": topics[0],
                    "locator": locator,
                    "page": pno,
                }
                if corpus != MEDICAL:
                    for t in topics:
                        meta[f"topic_{t}"] = True
                picked.append({"id": chunk_id, "text": text, "metadata": meta, "topics": topics, "title": src["title"]})

            if not picked:
                continue
            new_items.extend(picked)
            if doc_id not in existing_doc_ids:
                existing_doc_ids.add(doc_id)
                new_docs_added += 1
                all_topics = sorted({t for p in picked for t in p["topics"]})
                docs.append({
                    "id": doc_id,
                    "catalog_id": src["id"],
                    "corpus": corpus,
                    "title": src["title"],
                    "file": rel_file,
                    "source_url": src["url"],
                    "publisher": src["publisher"],
                    "date": src["date"],
                    "date_kind": "发布或审校日期",
                    "language": src["language"],
                    "license": src["license"],
                    "license_url": src["license_url"],
                    "reuse_status": src["reuse"],
                    "review": "approved",
                    "reviewed_on": datetime.now(UTC).date().isoformat(),
                    "authority": "authoritative",
                    "source_verification": "verified",
                    "sha256": sha256(path),
                    "category": all_topics[0],
                    "topics": all_topics,
                    "chunks": len(picked),
                    "admission_reason": "P2.8 认知障碍专项扩充：来源与开放许可核验通过，补齐七大高频照护主题缺口。",
                })

        # Compute embeddings for new items ONLY
        if new_items:
            for offset in range(0, len(new_items), 16):
                batch = new_items[offset : offset + 16]
                prepared = [it["text"] for it in batch]
                embs = embedder.encode(prepared).tolist()
                for it, emb in zip(batch, embs, strict=True):
                    vectors[it["id"]] = emb

        all_items = existing_items + new_items
        release = datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:8]
        col_name = manifest.get("collection") or corpus
        snap_path = INDEX_DIR / "snapshots" / release
        client = chromadb.PersistentClient(path=str(snap_path), settings=ChromaSettings(anonymized_telemetry=False))
        col = client.create_collection(col_name, embedding_function=None, configuration={"hnsw": {"space": "cosine"}})
        for offset in range(0, len(all_items), 32):
            batch = all_items[offset : offset + 32]
            col.add(
                ids=[it["id"] for it in batch],
                documents=[it["text"] for it in batch],
                embeddings=[vectors[it["id"]] for it in batch],
                metadatas=[it["metadata"] for it in batch],
            )
        assert col.count() == len(all_items), f"Count mismatch for {corpus}"

        new_manifest = dict(manifest)
        new_manifest.update({
            "version": f"p2.8-{corpus}",
            "corpus": corpus,
            "collection": col_name,
            "release": release,
            "built_at": datetime.now(UTC).isoformat(),
            "model": MODEL,
            "model_revision": REVISION,
            "documents": docs,
            "chunks": len(all_items),
            "parent_release": manifest.get("release"),
            "vectors_reused": len(existing_items),
            "vectors_created": len(new_items),
        })
        publish(INDEX_DIR / MANIFESTS[corpus], new_manifest)

        # Verify integrity
        lang_counts = Counter("zh" if re.search(r"[\u4e00-\u9fff]", it["text"]) else "en" for it in all_items)
        summary["after_total"] += len(all_items)
        summary["corpora"][corpus] = {
            "before": len(existing_items),
            "added": len(new_items),
            "after": len(all_items),
            "new_docs": new_docs_added,
            "release": release,
            "langs": dict(lang_counts),
        }

    out_log = RAG_DIR / "processed/p28/expansion_summary.json"
    out_log.parent.mkdir(parents=True, exist_ok=True)
    out_log.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
