"""Read-only P5.3 data audit. Outputs never include holdout examples or label advice."""

import argparse
import csv
import hashlib
import json
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from random import Random
from tempfile import NamedTemporaryFile

from intent_review import assess

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "training/p51/data"
FROZEN = {
    "train": (720, "11849a49e5f297be94a9270aaa007c1a713f7c5a9a31dfd37c8e93aef9e56b3f"),
    "validation": (120, "5f9d9025abaf83ff9f10efeb1a124ed566278f259a3c23f44d4fcf8bb6a1f303"),
    "test": (160, "6d13543d86b62985bddfa5699f46f1228819a41abd93b791b87268c0c1978ec0"),
}
LABELS = {"companion", "family_memory", "care_info", "urgent_help", "unknown"}
COMBINATIONS = {frozenset((label,)) for label in LABELS} | {frozenset(("family_memory", "care_info"))}
STRINGS = {
    "sample_id", "split", "scenario_group", "template_id", "family_group", "source_type", "authoring",
    "review_status", "role", "language_style", "input", "history_anchor",
}
FIELDS = STRINGS | {"history_turns", "intents", "safety_override"}
PII = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)|(?<!\d)\d{17}[\dXx](?!\w)|[\w.+-]+@[\w.-]+\.[A-Za-z]+")
THRESHOLD = .78
SEED = 5302026
REVIEW_FIELDS = ["sample_id", "split", "level", "status", "category", "scenario_group", "role", "input",
                 "history", "original_labels", "suggested_labels", "risk", "from_history", "issues", "reasons"]
BLIND_FIELDS = ["review_id", "level", "role", "input", "history", "reviewer_labels", "reviewer_reason", "reviewer_flags"]


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def object_from_pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("重复 JSON 键")
        obj[key] = value
    return obj


def invalid_number(_):
    raise ValueError("非法 JSON 数值")


def anomalous(text):
    return any(c == "\ufffd" or unicodedata.category(c) in {"Cc", "Cf", "Cs", "Co", "Cn"} for c in text) or bool(
        re.search(r"(?:Ã.|Â.|锟斤拷|烫烫烫|\?{4,})", text)
    )


def schema_errors(row, split):
    if not isinstance(row, dict) or (set(row) - {"primary_label", "auxiliary_labels"}) != FIELDS:
        return ["字段缺失、额外字段或 JSON 对象无效"]
    if any(type(row[key]) is not str for key in STRINGS) or any(
        type(row[key]) is not list or any(type(v) is not str for v in row[key]) for key in ("history_turns", "intents")
    ) or type(row["safety_override"]) is not bool:
        return ["字段类型不符合 Schema"]
    errors = []
    if (row["split"] != split or not re.fullmatch(re.escape(split) + r"-[a-z0-9_-]+", row["sample_id"])
            or row["role"] not in {"elder", "family"} or row["source_type"] != "original_synthetic"
            or any(not row[key].strip() for key in STRINGS - {"input", "history_anchor"})):
        errors.append("划分、角色、ID、来源或必要元数据异常")
    texts = [row["input"], *row["history_turns"]]
    if any(not normalize(item) or anomalous(item) for item in texts):
        errors.append("空文本、乱码或异常字符")
    if any(PII.search(item) for item in texts):
        errors.append("存在需核查的个人信息格式")
    if len(row["history_turns"]) > 2 or row["history_anchor"] != (row["history_turns"] or [""])[0]:
        errors.append("前情数量或锚点异常")
    labels = row["intents"]
    if frozenset(labels) not in COMBINATIONS or len(labels) != len(set(labels)):
        errors.append("标签非法、重复或组合超出 v1 约定")
    if row["safety_override"] != ("urgent_help" in labels):
        errors.append("紧急标签与安全标记冲突")
    # v1 has no primary label or auxiliary label fields. The list itself is an unordered intent set.
    if "primary_label" in row or "auxiliary_labels" in row:
        primary, auxiliary = row.get("primary_label"), row.get("auxiliary_labels")
        if not isinstance(primary, str) or not isinstance(auxiliary, list) or any(
            not isinstance(label, str) for label in auxiliary
        ) or primary in auxiliary or len(auxiliary) != len(set(auxiliary)) or set([primary, *auxiliary]) != set(labels):
            errors.append("显式主辅标签与标签集合不一致")
    return errors


def load_splits(data):
    rows, stats, errors = {}, {}, []
    try:
        manifest = json.loads((data / "manifest.json").read_bytes(), object_pairs_hook=object_from_pairs)
        locked = {split: digest for split, (_, digest) in FROZEN.items()}
        if not isinstance(manifest, dict) or manifest.get("sha256") != locked:
            errors.append("清单哈希与已锁定的 v1 不一致")
    except (OSError, ValueError):
        errors.append("无法读取冻结清单")
    for split, (expected_size, expected_hash) in FROZEN.items():
        try:
            raw = (data / f"{split}.jsonl").read_bytes()
        except OSError:
            raw = b""
        digest = hashlib.sha256(raw).hexdigest()
        accepted = []
        issues = []
        lines = raw.splitlines()
        for number, line in enumerate(lines, 1):
            try:
                row = json.loads(line.decode("utf-8"), object_pairs_hook=object_from_pairs, parse_constant=invalid_number)
            except (UnicodeError, ValueError, RecursionError):
                issues.append((number, "无法解析严格 UTF-8 JSONL"))
                continue
            if found := schema_errors(row, split):
                issues.extend((number, issue) for issue in found)
            else:
                accepted.append(row)
        if len(lines) != expected_size:
            errors.append(f"{split} 条数与冻结清单不一致")
        if digest != expected_hash:
            errors.append(f"{split} SHA-256 与冻结清单不一致")
        if issues:
            errors.append(f"{split} 存在 Schema 或内容完整性异常，共 {len({n for n, _ in issues})} 行")
        rows[split] = accepted
        size = sorted(len(row["input"]) for row in accepted)
        full_size = sorted(len(row["input"]) + sum(map(len, row["history_turns"])) for row in accepted)
        stats[split] = {
            "lines": len(lines), "accepted_schema": len(accepted), "sha256": digest,
            "matches_frozen_sha256": digest == expected_hash, "issue_count": len(issues),
            "input_characters": lengths(size), "input_and_context_characters": lengths(full_size),
            # Holdout errors are aggregate-only. No label statistics beyond its structural checks.
            "schema_issue_types": dict(Counter(reason for _, reason in issues)) if split == "test" else issues,
        }
        if split != "test":
            stats[split]["label_combinations"] = dict(Counter("+".join(sorted(row["intents"])) for row in accepted))
            stats[split]["individual_labels"] = dict(Counter(label for row in accepted for label in row["intents"]))
    return rows, stats, errors


def lengths(values):
    if not values:
        return {}
    return {"min": values[0], "median": statistics.median(values), "p95": values[(95 * len(values) + 99) // 100 - 1],
            "max": values[-1], "mean": round(statistics.mean(values), 2)}


def grams(text):
    return {text[i:i+3] for i in range(len(text)-2)} or {text}


def similarity(left, right):
    if min(len(left), len(right)) < THRESHOLD * max(len(left), len(right)):
        return 0.0
    return len(left & right) / len(left | right)


def duplicate_checks(rows, blockers):
    counts = Counter()
    by_id, scopes, text_scopes = defaultdict(list), defaultdict(list), defaultdict(list)
    all_rows = []
    for split_rows in rows.values():
        for row in split_rows:
            by_id[row["sample_id"]].append(row)
            for field in ("scenario_group", "template_id", "family_group"):
                scopes[field, row[field]].append(row)
            context = tuple(map(normalize, row["history_turns"]))
            question = normalize(row["input"])
            text_scopes[question].append((row, "question"))
            for prior in set(context):
                text_scopes[prior].append((row, "history"))
            all_rows.append((row, question, context, grams(question), grams("|".join((*context, question)))))

    def block(row, reason):
        if row["split"] != "test":
            blockers[row["sample_id"]].add(reason)

    for found in by_id.values():
        if len(found) > 1:
            counts["duplicate_ids"] += 1
            for row in found:
                block(row, "重复样本 ID")
    for (field, _), found in scopes.items():
        if len({row["split"] for row in found}) > 1:
            counts[f"cross_split_{field}"] += 1
            for row in found:
                block(row, f"同一 {field} 跨集出现")
    for found in text_scopes.values():
        if any(kind == "history" for _, kind in found) and len({row["split"] for row, _ in found}) > 1:
            counts["cross_split_context_text_keys"] += 1
            for row, _ in found:
                block(row, "前情原句与其他划分重复")
    for left, right in combinations(all_rows, 2):
        a, q1, c1, g1, f1 = left
        b, q2, c2, g2, f2 = right
        cross = a["split"] != b["split"]
        if q1 == q2 and (cross or c1 == c2):
            name = "cross_exact_pairs" if cross else "within_exact_pairs"
        elif q1 == q2:
            counts["within_same_question_distinct_context_pairs"] += 1
            continue
        elif max(similarity(g1, g2), similarity(f1, f2)) >= THRESHOLD:
            name = "cross_near_pairs" if cross else "within_near_pairs"
        else:
            continue
        counts[name] += 1
        if (cross or name == "within_exact_pairs"):
            for row in (a, b):
                block(row, "跨集完全或近似重复" if cross else "同集题面与完整前情重复")
    return {name: counts[name] for name in (
        "duplicate_ids", "cross_split_scenario_group", "cross_split_template_id", "cross_split_family_group",
        "cross_split_context_text_keys",
        "cross_exact_pairs", "cross_near_pairs", "within_exact_pairs", "within_near_pairs",
        "within_same_question_distinct_context_pairs",
    )}


def compare(row, opinion, blockers):
    original = set(row["intents"])
    suggested = set(opinion.labels)
    risk_conflict = ("urgent_help" in original) != ("urgent_help" in suggested)
    disagreement = original != suggested
    issues = list(sorted(blockers))
    if risk_conflict:
        category = "urgent_omission_candidate" if "urgent_help" in suggested else "urgent_overlabel_candidate"
    elif "urgent_help" in suggested and len(suggested) > 1:
        category = "urgent_mixed_candidate"
    elif disagreement:
        category = "semantic_disagreement"
    elif opinion.risk == "ambiguous_health" or opinion.risk == "contextual_signal":
        category = "ambiguous_health"
    elif opinion.risk == "help_without_signal":
        category = "help_without_signal"
    else:
        category = "agreement"
    risk_unresolved = category.startswith("urgent_") or opinion.risk in {"ambiguous_health", "contextual_signal", "help_without_signal"}
    level = "C" if issues or category.startswith("urgent_") else "B" if category != "agreement" else "A"
    if category != "agreement":
        issues.append(category)
    return {
        "sample_id": row["sample_id"], "split": row["split"], "level": level,
        "status": "automatic_pass_candidate" if level == "A" else "needs_review", "category": category,
        "scenario_group": row["scenario_group"], "role": row["role"], "input": row["input"],
        "history": " | ".join(row["history_turns"]), "original_labels": "+".join(sorted(original)),
        "suggested_labels": "+".join(sorted(suggested)), "risk": opinion.risk, "from_history": opinion.from_history,
        "issues": issues, "reasons": opinion.reasons,
        "risk_review_pending": risk_unresolved, "safety_inventory": risk_unresolved or "urgent_help" in original,
        "disagreement": disagreement,
        "confident_rule": opinion.confident,
    }


def select_review(records):
    rng = Random(SEED)
    selected = [row for row in records if row["level"] == "C"]
    pools = defaultdict(list)
    for row in records:
        if row["level"] == "A":
            key = ("A", row["split"], row["original_labels"])
            if row["original_labels"] == "urgent_help":
                key += (row["scenario_group"],)
        elif row["level"] == "B":
            key = ("B", row["split"], row["category"], row["original_labels"], row["suggested_labels"])
        else:
            continue
        pools[key].append(row)
    strata = []
    for key, pool in sorted(pools.items()):
        regular_a = key[0] == "A" and key[2] != "urgent_help"
        size = min(len(pool), max(2, (len(pool) + 19) // 20) if regular_a else 1)
        picked = rng.sample(pool, size)
        selected.extend(picked)
        strata.append({"stratum": key, "population": len(pool), "sampled": size,
                       "sample_ids": [row["sample_id"] for row in picked]})
    rng.shuffle(selected)
    return selected, strata


def assess_sample(review_path, mapping, records, strata):
    """Compare adjudicated blind forms against original tags, without changing acceptance status."""
    with review_path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    by_id = {row["sample_id"]: row for row in records}
    judgments = {}
    for row in rows:
        if not row.get("reviewer_labels", "").strip():
            continue
        blind_id = row.get("review_id")
        labels = [label for label in re.split(r"[+,，\s]+", row["reviewer_labels"].strip()) if label]
        if (blind_id not in mapping or blind_id in judgments or not row.get("reviewer_reason", "").strip()
                or len(labels) != len(set(labels)) or not labels or not set(labels) <= LABELS):
            raise ValueError("复核表须使用有效且唯一的抽样编号，填写合法标签和理由")
        judgments[blind_id] = set(labels)
    disagreements = {mapping[blind_id]: labels != set(by_id[mapping[blind_id]]["original_labels"].split("+"))
                     for blind_id, labels in judgments.items()}
    a_strata = [item for item in strata if item["stratum"][0] == "A"]
    a_ids = {key for item in a_strata for key in item["sample_ids"]}
    seen = a_ids & disagreements.keys()
    weighted = None
    if a_ids and seen == a_ids:
        weighted = sum(item["population"] * sum(disagreements[key] for key in item["sample_ids"]) / item["sampled"]
                       for item in a_strata) / sum(item["population"] for item in a_strata)
    return {"completed_all_levels": len(judgments), "completed_A": len(seen),
            "label_mismatches_A": sum(disagreements[key] for key in seen), "weighted_A_label_miss_rate": weighted,
            "scope": "人工填表对照统计，签核与问题裁决仍需独立记录"}


def atomic(path, writer, encoding="utf-8"):
    with NamedTemporaryFile("w", newline="", encoding=encoding, dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            writer(file)
        except BaseException:
            file.close()
            temporary.unlink(missing_ok=True)
            raise
    temporary.replace(path)


def csv_file(output, name, fields, rows):
    def write(file):
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: csv_cell(row.get(key, "")) for key in fields})
    atomic(output / f"P5_3_{name}.csv", write, "utf-8-sig")


def csv_cell(value):
    if isinstance(value, (tuple, list)):
        value = " | ".join(value)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def run(data, output, review_path=None):
    rows, integrity, issues = load_splits(data)
    blockers = defaultdict(set)
    duplicates = duplicate_checks(rows, blockers)
    critical_counts = {key: value for key, value in duplicates.items() if key.startswith("cross_") or key in {"duplicate_ids", "within_exact_pairs"}}
    if any(critical_counts.values()):
        issues.append("发现样本重复或跨集泄漏候选")
    reviewable = rows["train"] + rows["validation"]
    # Two separate passes: the classifier receives only text and its chronological context.
    opinions = [assess(row["input"], tuple(row["history_turns"])) for row in reviewable]
    records = [compare(row, opinion, blockers[row["sample_id"]]) for row, opinion in zip(reviewable, opinions, strict=True)]
    selected, strata = select_review(records)
    mapping = {f"R{number:03}": row["sample_id"] for number, row in enumerate(selected, 1)}
    sample = [{**row, "review_id": blind_id} for blind_id, row in zip(mapping, selected, strict=True)]
    levels = Counter(row["level"] for row in records)
    review_counts = Counter(row["level"] for row in selected)
    structural_ready = not issues
    bad_schema_rows = sum(len({line for line, _ in stats["schema_issue_types"]}) for split, stats in integrity.items()
                          if split != "test")
    report = {
        "format": "p53-local-audit-v1", "rules_sha256": hashlib.sha256(Path(__file__).with_name("intent_review.py").read_bytes()).hexdigest(),
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "human_status": "human_review_pending", "independent_human_blind_review": "pending",
        "data_integrity": integrity, "integrity_blockers": issues, "duplicates": duplicates, "near_threshold": THRESHOLD,
        "semantically_reviewed": len(records), "holdout_semantic_rows": 0,
        "level_counts": {level: levels[level] for level in "ABC"},
        "level_counts_by_split": {split: dict(Counter(row["level"] for row in records if row["split"] == split))
                                  for split in ("train", "validation")},
        "disagreements": sum(row["disagreement"] for row in records),
        "high_risk_to_review": sum(row["risk_review_pending"] for row in records),
        "high_risk_inventory": sum(row["safety_inventory"] for row in records),
        "review_categories": dict(Counter(row["category"] for row in records)),
        "clear_error_count": bad_schema_rows + sum(
            any(issue not in {row["category"]} for issue in row["issues"]) for row in records
        ),
        "structural_gate_passed": structural_ready, "engineering_gate_passed": structural_ready and not levels["C"],
        "formal_training_approved": False, "human_minimum_for_current_plan": len(selected),
        "human_minimum_by_level": {level: review_counts[level] for level in "ABC"}, "human_omission_rate": None,
        "sampling_seed": SEED, "sampling_strata": strata, "coordinator_only_sample_mapping": mapping,
        "row_audit_train_validation_only": records,
    }
    if review_path is not None:
        report["human_sample_results"] = assess_sample(review_path, mapping, records, strata)
        report["human_omission_rate"] = report["human_sample_results"]["weighted_A_label_miss_rate"]
    output.mkdir(parents=True, exist_ok=True)
    csv_file(output, "LABEL_DISAGREEMENTS", REVIEW_FIELDS, [row for row in records if row["disagreement"] or row["level"] == "C"])
    csv_file(output, "HIGH_RISK_REVIEW", [*REVIEW_FIELDS, "risk_review_pending"],
             sorted((row for row in records if row["safety_inventory"]), key=lambda row: not row["risk_review_pending"]))
    csv_file(output, "REVIEW_SAMPLE", BLIND_FIELDS, sample)
    atomic(output / "P5_3_DATA_QUALITY_REPORT.json", lambda file: json.dump(report, file, ensure_ascii=False, indent=2))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=ROOT)
    parser.add_argument("--review-results", type=Path, help="A separate completed copy of the generated blind CSV")
    args = parser.parse_args()
    if args.review_results and args.review_results.resolve() == (args.output / "P5_3_REVIEW_SAMPLE.csv").resolve():
        parser.error("请传入已填表的副本，避免原复核记录被空表覆盖")
    report = run(args.data, args.output, args.review_results)
    print(json.dumps({key: report[key] for key in (
        "level_counts", "disagreements", "high_risk_to_review", "review_categories", "duplicates",
        "human_minimum_by_level", "engineering_gate_passed", "integrity_blockers",
    )}, ensure_ascii=True))
    return 0 if report["structural_gate_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
