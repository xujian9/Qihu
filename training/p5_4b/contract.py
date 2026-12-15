"""Data and scoring for the isolated text-routing experiment."""

import hashlib
import json
import re
import statistics
import unicodedata
from collections import Counter
from itertools import combinations
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent
FORMAT = "qihu-p5-4b-v2"
SCHEMA = json.loads((ROOT / "intent.schema.json").read_bytes())
VALIDATOR = Draft202012Validator(SCHEMA)
LABELS = tuple(SCHEMA["properties"]["tasks"]["items"]["properties"]["label"]["enum"])
AGENTS = dict(zip(LABELS, ("companion", "memory", "care", "care_plan", "safety", "companion"), strict=True))
SPLITS = {"train", "validation", "test"}
FIELDS = {"id", "split", "scenario_group", "template_group", "locale", "role", "text", "history",
          "source", "review", "confirmation", "target"}
PII = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)|(?<!\d)\d{17}[\dXx](?!\w)|[\w.+-]+@[\w.-]+\.[A-Za-z]+")

SYSTEM = (
    "你是栖护的文字任务分类器。仅输出一个JSON对象：{\"tasks\":[{\"label\":\"标签\",\"span\":\"本轮原文片段\"}]}。"
    "标签：companion=陪伴与闲聊；personal_memory=个人已确认记忆查询或明确的记忆意图；"
    "professional_knowledge=通用专业照护知识；care_plan=查看、建议或修改日程提醒；"
    "safety=真实当下高风险或明确紧急求助；clarification=需要澄清、无法判断或模糊不适。"
    "每个独立子问题单列，允许同标签。只报当前轮的任务，前情仅用于理解省略或指代。"
    "相同问题的重复说法只留一次。紧急线索保留，并列出其他独立意图。"
    "span逐字摘自text，不复制history，不加解释，不进行诊断，不执行操作。"
)


def sha(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def pairs(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("JSON 中存在重复字段")
    return result


def invalid_number(value):
    raise ValueError(f"不允许非有限 JSON 数值 {value}")


def read_json(path, limit=12_000_000):
    path = Path(path)
    if path.stat().st_size > limit:
        raise ValueError(f"JSON 文件过大：{path.name}")
    return json.loads(path.read_bytes(), object_pairs_hook=pairs, parse_constant=invalid_number)


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def private_or_invalid(text):
    return not normalized(text) or bool(PII.search(text)) or any(
        c == "\ufffd" or unicodedata.category(c).startswith("C") for c in text
    )


def parse_output(raw, text):
    if not isinstance(raw, str) or len(raw) > 8000:
        return None
    try:
        value = json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid_number)
    except (ValueError, RecursionError):
        return None
    if not VALIDATOR.is_valid(value):
        return None
    signatures = set()
    for task in value["tasks"]:
        span = task["span"]
        signature = (task["label"], normalized(span))
        if span != span.strip() or span not in text or not signature[1] or signature in signatures:
            return None
        signatures.add(signature)
    return value


def load_rows(path, split, *, reviewed=False):
    rows = read_json(path)
    if not isinstance(rows, list) or not rows or split not in SPLITS:
        raise ValueError(f"无效或空数据文件：{split}")
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError(f"{split} 第 {index} 项字段不匹配")
        if any(not isinstance(row[key], str) for key in FIELDS - {"target", "history"}):
            raise ValueError(f"{split} 第 {index} 项字段类型不匹配")
        if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", row[name])
               for name in ("id", "scenario_group", "template_group")):
            raise ValueError(f"{split} 第 {index} 项标识无效")
        if (row["split"] != split or row["role"] not in {"elder", "family"}
                or row["locale"] not in {"zh-CN", "yue-HK"} or row["source"] != "original_synthetic"
                or row["review"] not in {"pending", "human_reviewed"}
                or (reviewed and row["review"] != "human_reviewed")):
            raise ValueError(f"{split} 第 {index} 项来源、划分或审核状态不合规")
        allowed = {"direct_text"} if row["locale"] == "zh-CN" else {"human_confirmed_text"}
        if not reviewed and row["locale"] == "yue-HK":
            allowed.add("simulated_confirmation")
        if row["confirmation"] not in allowed:
            raise ValueError(f"{split} 第 {index} 项未满足转写确认条件")
        history = row["history"]
        if not isinstance(history, list) or len(history) > 3 or any(not isinstance(x, str) for x in history):
            raise ValueError(f"{split} 第 {index} 项前情无效")
        if any(len(text) > 300 or private_or_invalid(text) for text in (row["text"], *history)):
            raise ValueError(f"{split} 第 {index} 项文本长度、字符或个人信息线索异常")
        if parse_output(dumps(row["target"]), row["text"]) is None:
            raise ValueError(f"{split} 第 {index} 项任务标签或原文片段无效")
    return rows


def grams(text):
    return {text[index:index+3] for index in range(len(text)-2)} or {text}


def similarity(left, right):
    if min(len(left), len(right)) < .78 * max(len(left), len(right)):
        return 0.0
    return len(left & right) / len(left | right)


def audit(splits):
    """Report row IDs only. Group identifiers must represent actual shared templates."""
    rows = [row for subset in splits.values() for row in subset]
    groups = {key: {} for key in ("scenario_group", "template_group")}
    for row in rows:
        for key, values in groups.items():
            values.setdefault(row[key], set()).add(row["split"])
    overlap = {key: sorted(name for name, partitions in values.items() if len(partitions) > 1)
               for key, values in groups.items()}
    prepared = [(r, normalized(r["text"]), tuple(map(normalized, r["history"]))) for r in rows]
    duplicates, conflicts, cross_exact, cross_near = [], [], [], []
    normalized_parts = {x for _, text, history in prepared for x in (text, *history)}
    signatures = {part: grams(part) for part in normalized_parts}
    for (a, left, hist_a), (b, right, hist_b) in combinations(prepared, 2):
        ids = (a["id"], b["id"])
        if (left, hist_a, a["role"]) == (right, hist_b, b["role"]):
            duplicates.append(ids)
            if {(t["label"], normalized(t["span"])) for t in a["target"]["tasks"]} != {
                    (t["label"], normalized(t["span"])) for t in b["target"]["tasks"]}:
                conflicts.append(ids)
        if a["split"] != b["split"]:
            if set((left, *hist_a)).intersection((right, *hist_b)):
                cross_exact.append(ids)
            else:
                score = max(similarity(signatures[x], signatures[y]) for x in (left, *hist_a) for y in (right, *hist_b))
                if score >= .78:
                    cross_near.append((*ids, round(score, 3)))
    return {"splits": {name: {"rows": len(items), "scenarios": len({r["scenario_group"] for r in items}),
                              "templates": len({r["template_group"] for r in items}),
                              "labels": dict(Counter(label for r in items for label in labels(r["target"]))),
                              "locales": dict(Counter(r["locale"] for r in items)),
                              "multi_intent": sum(len(labels(r["target"])) > 1 for r in items),
                              "multi_task": sum(len(r["target"]["tasks"]) > 1 for r in items),
                              "history": sum(bool(r["history"]) for r in items)} for name, items in splits.items()},
            "duplicate_ids": sorted(k for k, count in Counter(r["id"] for r in rows).items() if count > 1),
            "group_overlap": overlap, "context_duplicates": duplicates, "label_conflicts": conflicts,
            "cross_exact": cross_exact, "cross_near": cross_near}


def clean_audit(report):
    return not (any(report["group_overlap"].values()) or any(report[k] for k in (
        "duplicate_ids", "context_duplicates", "label_conflicts", "cross_exact", "cross_near")))


def messages(row):
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": dumps({
        key: row[key] for key in ("role", "locale", "history", "text")
    })}]


def labels(prediction):
    return {item["label"] for item in prediction["tasks"]} if prediction else set()


def matching_tasks(gold, predicted):
    if not predicted:
        return 0
    # Character positions are in the same current text. Match each task at most once.
    text = gold["text"]

    def positions(span):
        return [(m.start(), m.start() + len(span)) for m in re.finditer(r"(?=" + re.escape(span) + ")", text)]

    def overlap(a, b):
        return max(max(0, min(x2, y2) - max(x1, y1)) / (max(x2, y2) - min(x1, y1))
                   for x1, x2 in positions(a) for y1, y2 in positions(b))

    guesses = predicted["tasks"]
    edges = [[j for j, guess in enumerate(guesses) if task["label"] == guess["label"]
              and overlap(task["span"], guess["span"]) >= .5] for task in gold["target"]["tasks"]]

    def count(i, used):
        if i == len(edges):
            return 0
        return max([count(i + 1, used)] + [1 + count(i + 1, used | {j}) for j in edges[i] if j not in used])

    return count(0, set())


def score(rows, predictions):
    if set(predictions) != {r["id"] for r in rows}:
        raise ValueError("预测必须与同一冻结数据逐 ID 对齐")
    counts = {label: Counter() for label in LABELS}
    result = []
    for row in rows:
        record = predictions[row["id"]]
        guess = parse_output(record["raw"], row["text"])
        actual, expected = labels(guess), labels(row["target"])
        expected_agents = {AGENTS[label] for label in expected}
        actual_agents = {AGENTS[label] for label in actual}
        for label in LABELS:
            if label in expected or label in actual:
                counts[label]["tp" if label in expected and label in actual else "fn" if label in expected else "fp"] += 1
        result.append({"id": row["id"], "json_valid": guess is not None, "gold": row["target"], "prediction": guess,
                       "raw": record["raw"], "latency_ms": record["latency_ms"],
                       "task_hits": matching_tasks(row, guess), "task_total": len(row["target"]["tasks"]),
                       "predicted_tasks": len(guess["tasks"]) if guess else 0,
                       "route_match": guess is not None and expected_agents == actual_agents})

    def divide(numerator, denominator):
        return numerator / denominator if denominator else None

    def f1(x):
        return divide(2 * x["tp"], 2 * x["tp"] + x["fp"] + x["fn"])
    totals = sum(counts.values(), Counter())
    timing = sorted(row["latency_ms"] for row in result)
    safety = counts["safety"]
    supported_f1 = [f1(x) for x in counts.values() if x["tp"] + x["fn"]]
    return {"rows": len(rows), "valid_json_rate": sum(x["json_valid"] for x in result) / len(rows),
            "agent_route_exact_match": sum(x["route_match"] for x in result) / len(rows),
            "multi_label_micro_f1": f1(totals), "multi_label_macro_f1": statistics.mean(supported_f1),
            "per_label": {name: {"precision": divide(m["tp"], m["tp"]+m["fp"]), "recall": divide(m["tp"], m["tp"]+m["fn"]),
                                 "f1": f1(m), "support": m["tp"]+m["fn"]} for name, m in counts.items()},
            "safety_recall": divide(safety["tp"], safety["tp"] + safety["fn"]),
            "safety_false_positive_rate": divide(safety["fp"], len(rows)-safety["tp"]-safety["fn"]),
            "task_coverage": divide(sum(x["task_hits"] for x in result), sum(x["task_total"] for x in result)),
            "task_precision": divide(sum(x["task_hits"] for x in result), sum(x["predicted_tasks"] for x in result)),
            "average_ms": statistics.mean(timing), "p95_ms": timing[(95 * len(timing) + 99)//100 - 1],
            "records": result}
