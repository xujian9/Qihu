"""Reviewed Chinese explanations keyed by public fragment and exact source sentence."""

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


def professional_passage(source, quote=None):
    """Return display text and provenance using only sentences actually delivered as evidence."""
    original = sentences(source.get("text", ""))
    excerpts = source.get("supported_excerpts", original)
    if quote is not None:
        excerpts = [quote] if quote in excerpts else []
    reviewed = REVIEWED.get(source["id"], {})
    records = [
        {"evidence_id": source["id"], "original_text": line, "text": reviewed[line], "review_version": EXPLANATION_VERSION}
        for line in dict.fromkeys(excerpts) if line in original and line in reviewed
    ]
    chinese = [line for line in excerpts if line in original and any("\u3400" <= char <= "\u9fff" for char in line)]
    if records:
        return "\n".join(record["text"] for record in records), records
    if chinese:
        return f"您可以参考这条照护资料：{' '.join(chinese)}", []
    return "找到了相关原文。这段资料暂时没有核对过的中文说明，请在「查看依据」中查看原文。", []
