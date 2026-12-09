"""Public Chinese explanations keyed by fragment and exact source sentence."""

import re

from app.services.care_explanation_drafts import DRAFT_VERSION, DRAFTS
from app.services.grounded_reply import sentences

EXPLANATION_VERSION = "p106-zh-v1"
REVIEWED = {
    "comm-efebdb519b3f9b7ff521:3fc16b5ff4837dda": {
        "speak clearly and slowly, using short sentences": "跟长辈说话时，放慢一点，吐字清楚，尽量用短句。",
        "give them time to respond, because they may feel pressured if you try to speed up their answers":
            "说完后等一等，给长辈时间回答。催得太急，可能让对方觉得有压力。",
    },
    "diet-5dcf72086a6b840e34e2:7d7f9d7f1d275c4b": {
        "Turn off the TV or radio if they distract the person from eating.":
            "如果电视或收音机让长辈吃饭分心，可以先关掉。",
        "Make the eating area quiet.": "尽量让吃饭的地方安静一些。",
    },
}
PENDING_NOTICE = "已找到相关资料，中文说明待审核。您可以在「查看依据」中打开原文。"
LATIN_WORDS = re.compile(r"[A-Za-z]{2,}")
HAN = re.compile(r"[\u3400-\u9fff]")


def mostly_english(text):
    words = len(LATIN_WORDS.findall(text))
    return words >= 3 and len(HAN.findall(text)) < words * 2


def explanation_record(source, line, text, version, status):
    return {
        "evidence_id": source["id"], "original_text": line, "text": text, "review_version": version,
        "review_status": status, "source_url": source.get("source_url"), "locator": source.get("locator"),
    }


def professional_passage(source, quote=None):
    """Return display text and provenance using only sentences actually delivered as evidence."""
    original = sentences(source.get("text", ""))
    excerpts = source.get("supported_excerpts", original)
    if quote is not None:
        excerpts = [quote] if quote in excerpts else []
    excerpts = [line for line in dict.fromkeys(excerpts) if line in original]
    approved = REVIEWED.get(source["id"], {})
    drafts = DRAFTS.get(source["id"], {})
    records = [explanation_record(source, line, approved[line], EXPLANATION_VERSION, "reviewed")
               for line in excerpts if line in approved]
    pending = [line for line in excerpts if line in drafts and line not in approved]
    if not records and not pending and source.get("source_url"):
        # An unseen English fragment carries an explicit pending record without any draft text.
        pending = [line for line in excerpts if mostly_english(line)][:1]
    chinese = [line for line in excerpts if HAN.search(line) and not mostly_english(line)]
    passages = [record["text"] for record in records]
    records.extend(explanation_record(source, line, None, DRAFT_VERSION if line in drafts else None, "pending_review")
                   for line in pending)
    if chinese:
        passages.append(f"您可以参考这条照护资料：{' '.join(chinese)}")
    if pending or not passages:
        passages.append(PENDING_NOTICE)
    return "\n".join(passages), records
