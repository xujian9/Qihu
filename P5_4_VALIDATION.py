"""P5.4 multi-label metrics and data gates (standard library only)."""

import argparse
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

LABELS = ("companion", "family_memory", "care_info", "urgent_help", "unknown")
MIXED = frozenset(("family_memory", "care_info"))
COMBINATIONS = (*map(frozenset, ((label,) for label in LABELS)), MIXED)
LOCKED = {
    "train": (720, "11849a49e5f297be94a9270aaa007c1a713f7c5a9a31dfd37c8e93aef9e56b3f"),
    "validation": (120, "5f9d9025abaf83ff9f10efeb1a124ed566278f259a3c23f44d4fcf8bb6a1f303"),
}


def digest(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"重复 JSON 键 {key}")
        obj[key] = value
    return obj


def parse(text):
    try:
        obj = json.loads(text, object_pairs_hook=unique)
        labels = frozenset(obj["intents"])
        if set(obj) == {"intents"} and isinstance(obj["intents"], list) and len(obj["intents"]) == len(labels) and labels in COMBINATIONS:
            return labels
    except (ValueError, TypeError, KeyError, RecursionError):
        pass
    return None


def read_data(directory):
    data = {}
    for split, (count, sha) in LOCKED.items():
        path = Path(directory) / f"{split}.jsonl"
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError(f"{split} 与固定数据哈希不一致")
        rows = [json.loads(line) for line in raw.decode("utf-8").splitlines()]
        if len(rows) != count or len({r['sample_id'] for r in rows}) != count or any(r["split"] != split for r in rows):
            raise ValueError(f"{split} 数据结构不一致")
        data[split] = rows
    return data


def b_flags(review_csv, data, expected_sha):
    import csv

    with Path(review_csv).open(encoding="utf-8-sig", newline="") as file:
        if digest(review_csv) != expected_sha:
            raise ValueError("P5.3 分歧清单哈希不一致")
        known = {row["sample_id"]: row["split"] for rows in data.values() for row in rows}
        flags = set()
        for row in csv.DictReader(file):
            key = row["sample_id"]
            if key not in known or row["split"] != known[key] or row["level"] != "B" or key in flags:
                raise ValueError("分歧清单包含越界或重复样本")
            flags.add(key)
    if Counter(known[key] for key in flags) != {"train": 68, "validation": 11}:
        raise ValueError("分歧清单条数与已审计结果不一致")
    return flags


def train_probe(rows, seed):
    rng = random.Random(seed)
    groups = defaultdict(list)
    for row in rows:
        groups[row["scenario_group"]].append(row)
    return [rng.choice(groups[key]) for key in sorted(groups)]


def score(rows, predictions):
    expected = {row["sample_id"] for row in rows}
    if set(predictions) != expected or len(expected) != len(rows):
        raise ValueError("预测 ID 与评分样本不完全对应")
    truth = [frozenset(r["intents"]) for r in rows]
    if any(labels not in COMBINATIONS for labels in truth):
        raise ValueError("金标签无效")
    pred = [parse(predictions[row["sample_id"]]) for row in rows]

    def ratio(num, den):
        return num / den if den else 0.0

    def name(labels):
        return "+".join(label for label in LABELS if label in labels) if labels is not None else "INVALID"

    per_label, binary = {}, {}
    for label in LABELS:
        tp = sum(label in g and a is not None and label in a for g, a in zip(truth, pred))
        support = sum(label in g for g in truth)
        predicted = sum(a is not None and label in a for a in pred)
        fp, fn = predicted - tp, support - tp
        binary[label] = {"tp": tp, "fp": fp, "fn": fn, "tn": len(rows) - tp - fp - fn}
        per_label[label] = {"precision": ratio(tp, predicted), "recall": ratio(tp, support),
                            "f1": ratio(2 * tp, support + predicted), "support": support}
    axis = [name(combo) for combo in COMBINATIONS] + ["INVALID"]
    cells = Counter((name(g), name(a)) for g, a in zip(truth, pred))
    mixed_support = truth.count(MIXED)
    return {
        "n": len(rows), "accuracy": ratio(sum(g == a for g, a in zip(truth, pred)), len(rows)),
        "macro_f1": sum(item["f1"] for item in per_label.values()) / len(LABELS), "per_label": per_label,
        "urgent_recall": per_label["urgent_help"]["recall"], "urgent_misses": binary["urgent_help"]["fn"],
        "unknown": per_label["unknown"], "mixed_support": mixed_support,
        "mixed_exact": ratio(sum(g == a == MIXED for g, a in zip(truth, pred)), mixed_support),
        "mixed_single_label": sum(g == MIXED and a is not None and len(a) == 1 and a < MIXED for g, a in zip(truth, pred)),
        "invalid_outputs": pred.count(None), "binary_confusion": binary,
        "set_confusion": {"axes": axis, "rows_gold_columns_prediction": [[cells[g, a] for a in axis] for g in axis]},
    }


def assess_partition(rows, predictions, flags):
    subsets = {
        "all": rows, "flagged_b": [row for row in rows if row["sample_id"] in flags],
        "unflagged": [row for row in rows if row["sample_id"] not in flags],
        "with_history": [row for row in rows if row["history_turns"]],
    }
    return {name: score(part, {r["sample_id"]: predictions[r["sample_id"]] for r in part}) if part else None
            for name, part in subsets.items()}


def choose(state, step, validation, train, settings):
    """State contains scalar metrics only and is saved across restarts."""
    v = validation["metrics"]["all"]
    loss = validation["loss"]
    if validation["n"] != 120 or not all(math.isfinite(x) for x in (loss, train["loss"], v["macro_f1"])):
        raise ValueError("验证结果缺失或非有限")
    if step == 0:
        return {"baseline_urgent_misses": v["urgent_misses"], "best": None, "peak_f1": v["macro_f1"],
                "no_improvement": 0, "gap_streak": 0, "last_val_loss": loss, "last_train_loss": train["loss"], "stop": False}
    eligible = v["urgent_misses"] <= state["baseline_urgent_misses"]
    improved = eligible and v["macro_f1"] >= state["peak_f1"] + settings["min_f1_delta"]
    best = state["best"]
    if eligible and v["macro_f1"] >= state["peak_f1"] - settings["min_f1_delta"] and (
        best is None or improved or abs(v["macro_f1"] - best["macro_f1"]) < settings["min_f1_delta"] and loss < best["loss"]
    ):
        best = {"step": step, "macro_f1": v["macro_f1"], "loss": loss, "urgent_misses": v["urgent_misses"]}
    stale = 0 if improved else state["no_improvement"] + 1
    diverging = loss > state["last_val_loss"] and train["loss"] < state["last_train_loss"] and not improved
    gap = state["gap_streak"] + 1 if diverging else 0
    return state | {"best": best, "peak_f1": v["macro_f1"] if improved else state["peak_f1"], "no_improvement": stale,
                    "gap_streak": gap, "last_val_loss": loss, "last_train_loss": train["loss"],
                    "stop": stale >= settings["patience"] or gap >= settings["overfit_patience"]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, required=True)
    cli.add_argument("--disagreements", type=Path, required=True)
    cli.add_argument("--config", type=Path, default=Path(__file__).with_name("P5_4_TRAINING_CONFIG.json"))
    cli.add_argument("--predictions", type=Path, help="Validation predictions JSONL, each row has sample_id and completion")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    config = json.loads(args.config.read_bytes())
    data = read_data(args.data)
    flags = b_flags(args.disagreements, data, config["disagreements_sha256"])
    result = {"data_ok": True, "samples": {k: len(v) for k, v in data.items()}, "flagged_b": len(flags)}
    if args.predictions:
        pairs = []
        for line in args.predictions.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            pairs.append((row["sample_id"], row["completion"]))
        predictions = unique(pairs)
        if set(predictions) != {row["sample_id"] for row in data["validation"]}:
            raise ValueError("只接收完整验证集预测")
        result["validation"] = assess_partition(data["validation"], predictions, flags)
    rendered = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
    if args.output:
        with args.output.open("x", encoding="utf-8") as file:
            file.write(rendered + "\n")
    print(rendered)


if __name__ == "__main__":
    main()
