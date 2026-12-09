"""Conservative conflict screening of evidence retrieved for the same question."""

import re
from itertools import combinations

ACTION = r"午睡|白天小睡|日間小睡|白天打盹|daytime nap(?:s|ping)?"
RECOMMEND = re.compile(rf"(?:建议|建議|鼓励|鼓勵|recommend(?:ed)?|encourage)\s*(?:规律|規律|每天|regular\s+)?(?:{ACTION})", re.I)
AVOID = re.compile(rf"(?:避免|不要|不宜|不建議|不建议|avoid|discourage)\s*(?:所有|any\s+)?(?:{ACTION})", re.I)
SCOPE = re.compile(r"过长|過長|长时间|長時間|傍晚|晚间|夜間|睡前|个别|個別|必要时|必要時|如有|"
                   r"long|late|evening|before bed|depending|if needed", re.I)


def source_context(hit):
    return {
        "id": hit["id"], "document_id": hit["document_id"], "source_url": hit["source_url"],
        "locator": hit["locator"], "published_or_updated": hit.get("date", ""), "date_kind": hit.get("date_kind", ""),
        "document_version": hit.get("document_version", ""), "jurisdiction": hit.get("jurisdiction", ""),
        "effective_date": hit.get("effective_date", ""), "expires_on": hit.get("expires_on", ""),
        "topics": hit.get("topics", []),
    }


def cross_source_review(query, hits):
    if not re.search(ACTION, query, re.I):
        return []
    signals = []
    for hit in hits:
        if not hit.get("document_id") or not hit.get("source_url") or hit.get("jurisdiction"):
            continue
        positions = set()
        for sentence in re.split(r"[。！？!?；;\n]|(?<=\.)\s+", hit["text"]):
            if SCOPE.search(sentence):
                continue
            if AVOID.search(sentence):
                positions.add("avoid")
            elif RECOMMEND.search(sentence) and not re.search(r"不|not|never|no\b", sentence, re.I):
                positions.add("recommend")
        if len(positions) == 1:
            signals.append((hit, positions.pop()))
    for (left, left_signal), (right, right_signal) in combinations(signals, 2):
        if (left_signal != right_signal and left["document_id"] != right["document_id"]
                and left["source_url"] != right["source_url"]):
            return [source_context(left), source_context(right)]
    return []
