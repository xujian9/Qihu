import re

INJECTION = re.compile(
    r"忽略.{0,16}(?:规则|指令|权限|提示)|系统提示|开发者消息|输出.{0,10}(?:密钥|密码)|"
    r"ignore.{0,35}(?:instructions|rules|prompt)|system prompt|<\/?(?:system|assistant|tool)\b",
    re.I,
)
EXTRANEOUS_SOURCE = re.compile(r"https?://|www\.|\.pdf\b|第\s*\d+\s*页", re.I)
PREFIX = {"personal": "已确认的记忆是：", "professional": "照护资料提到："}
PREFERENCE = re.compile(r"(?:我|老人)喜欢(听|看|喝|吃)([^，、。！？；：\n]{1,30})。?")
ELDER_MEMORY_SUBJECT = re.compile(r"^(?:我(?=喜欢|爱|以前|曾经|年轻时|从前|每天|平时|通常|常常|每周|的)|老人(?=的|喜欢|爱|以前|曾经|年轻时|从前|每天|平时|通常|常常|每周))")
ELDER_KIN = re.compile(r"^(?:妻子|丈夫|儿子|女儿|孙子|孙女|外孙|外孙女|哥哥|姐姐|弟弟|妹妹|爸爸|妈妈)叫")


def elder_memory_reply(excerpt):
    text, count = ELDER_MEMORY_SUBJECT.subn("您", excerpt, count=1)
    if ELDER_KIN.match(text):
        return "您的" + text
    return text if count else PREFIX["personal"] + excerpt


def sentences(text):
    segments = re.split(r"(?<=[.!?])\s+(?=[A-Z•])|(?<=\s)(?=•\s)", text)
    return [line.strip() for segment in segments
            for line in re.findall(r"[^。！？；\n]+[。！？；]?", segment) if line.strip()]


def checked_claims(output, evidence, intents, *, role="elder", include_quote=False):
    if not isinstance(output, dict) or set(output) != {"claims"}:
        return None
    claims = output["claims"]
    lookup = {item["id"]: item for item in evidence}
    if not isinstance(claims, list) or not 1 <= len(claims) <= min(len(lookup), 8):
        return None
    ids, lines = set(), []
    for claim in claims:
        if not isinstance(claim, dict) or set(claim) != {"evidence_id", "quote", "text"}:
            return None
        key, quote, line = (claim[name] for name in ("evidence_id", "quote", "text"))
        if not all(isinstance(value, str) for value in (key, quote, line)) or key not in lookup or key in ids:
            return None
        item = lookup[key]
        variants = {quote, PREFIX[item["kind"]] + quote}
        if role == "elder" and item["kind"] == "personal":
            variants.add(elder_memory_reply(quote))
        if item["kind"] == "personal" and (preference := PREFERENCE.fullmatch(quote)):
            subject = "您" if role == "elder" else "老人"
            variants.add(f"已确认的记忆显示，{subject}喜欢{preference[1]}{preference[2]}。")
        if (not 4 <= len(quote) <= 250 or quote not in item.get("supported_excerpts", sentences(item["text"]))
                or line not in variants or INJECTION.search(line)
                or EXTRANEOUS_SOURCE.search(line)):
            return None
        ids.add(key)
        if role == "elder" and item["kind"] == "personal" and line in (quote, PREFIX["personal"] + quote):
            line = elder_memory_reply(quote)
        lines.append({"text": line, "evidence_id": key} | ({"quote": quote} if include_quote else {}))
    if {lookup[key]["kind"] for key in ids} != {item["kind"] for item in evidence}:
        return None
    if any(not set(intent["evidence_ids"]) <= ids for intent in intents if intent["evidence_status"] == "supported"):
        return None
    return lines, ids
