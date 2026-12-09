"""Build and audit the P5.1 synthetic split without importing application services."""

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from holdout import TEST
from scenes import TRAIN, TRAIN_WORDING, VALIDATION, VALIDATION_WORDING

DIRECTORY = Path(__file__).resolve().parent
ROOT = DIRECTORY.parents[1]
DATA = DIRECTORY / "data"
SIZES = {"train": 720, "validation": 120, "test": 160}
LABELS = {
    **{kind: [kind] for kind in TRAIN if kind != "mixed"},
    "mixed": ["family_memory", "care_info"],
}
FOLLOWUP_POSITIONS = {4, 9}
NEAR_THRESHOLD = 0.78
PII = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)|(?<!\d)\d{17}[\dXx](?!\w)|[\w.+-]+@[\w.-]+\.[A-Za-z]+")


def record(split, group, source, style, index, role, text, history, kind):
    return {
        "sample_id": f"{split}-{group}-{index + 1:02}",
        "split": split,
        "scenario_group": group,
        "template_id": source,
        "family_group": "fictional-" + group,
        "source_type": "original_synthetic",
        "authoring": "agent_authored_case" if split == "test" else "agent_authored_scene_and_renderer",
        "review_status": "pending_independent_human_review",
        "role": role,
        "language_style": style,
        "input": text,
        "history_anchor": history[0] if history else "",
        "history_turns": history,
        "intents": LABELS[kind],
        "safety_override": kind == "urgent_help",
    }


def generated(split, bank, renderers):
    rows = []
    prefix = {"train": "tr", "validation": "va"}[split]
    for kind, scenes in bank.items():
        forms = renderers[kind]
        for scene_number, scene in enumerate(scenes, 1):
            group = f"{prefix}-{kind}-{scene_number:02}"
            for index, form in enumerate(forms):
                role = "elder" if (scene_number + index) % 2 == 0 else "family"
                params = {"owner": "我" if role == "elder" else "家里长辈"}
                if kind == "mixed":
                    params["a"], care = scene
                    params["b"] = care.removeprefix("怎样").removeprefix("如何")
                elif kind == "urgent_help":
                    params["event"] = scene[int(role == "elder")]
                else:
                    params["a"] = scene
                text = form.format(**params)
                history = [forms[0].format(**params)] if index in FOLLOWUP_POSITIONS else []
                if index == 9:
                    history.append(forms[4].format(**params))
                style = "省略追问" if history else "地域口语词" if index == 2 else "口语" if index in {1, 3, 6, 8} else "自然书面"
                rows.append(record(split, group, f"{prefix}-{kind}-form-{index + 1}", style,
                                   index, role, text, history, kind))
    return rows


def holdout():
    rows = []
    for group, kind, role, utterances in TEST:
        variants = [line.strip() for line in utterances.strip().splitlines() if line.strip()]
        if len(variants) != 10:
            raise ValueError(f"{group} must have ten authored cases")
        for index, line in enumerate(variants):
            history = []
            style = "口语"
            if line.startswith("> "):
                style, history, line = "省略追问", [variants[0]], line[2:]
                if index == 9:
                    history.append(next(item[2:] for item in variants[:index] if item.startswith("> ")))
            elif line.startswith("% "):
                style, line = "地域口语词", line[2:]
            rows.append(record("test", group, f"test-authored-{group}", style, index, role, line, history, kind))
    return rows


def normalize(text):
    return "".join(char for char in unicodedata.normalize("NFKC", text).casefold() if char.isalnum())


def grams(text):
    return {text[i:i + 3] for i in range(len(text) - 2)} or {text}


def historical():
    questions = set()
    for path in (ROOT / "backend" / "tests" / "fixtures").iterdir():
        if path.suffix == ".jsonl":
            records = [json.loads(line) for line in path.read_text("utf-8-sig").splitlines() if line.strip()]
        elif path.name in {"p42_routing_frozen.json", "p43_independent.json"}:
            records = json.loads(path.read_text("utf-8-sig"))["cases"]
        else:
            continue
        for item in records:
            value = item.get("query") or item.get("text") or item.get("question")
            if value:
                questions.add(normalize(value))
    return questions


def similarity(a, b):
    size = max(len(a), len(b))
    if min(len(a), len(b)) / size < NEAR_THRESHOLD:
        return 0.0
    return len(a & b) / len(a | b)


def audit(splits):
    historical_text = historical()
    historical_grams = {item: grams(item) for item in historical_text}
    seen, splits_of = defaultdict(list), defaultdict(set)
    previous_tests = []
    historical_near = []
    prepared = []
    errors = []
    metrics = {}
    for split, rows in splits.items():
        metrics[split] = {
            "rows": len(rows),
            "groups": len({item["scenario_group"] for item in rows}),
            "labels": Counter("+".join(item["intents"]) for item in rows),
            "roles": Counter(item["role"] for item in rows),
            "styles": Counter(item["language_style"] for item in rows),
            "earlier_turns": Counter(len(item["history_turns"]) for item in rows),
        }
        if len(rows) != SIZES[split]:
            errors.append(f"unexpected split size: {split}")
        for row in rows:
            key = (normalize(row["input"]), normalize(row["history_anchor"]))
            seen[key].append(row)
            if not key[0] or row["intents"] not in LABELS.values():
                errors.append(f"invalid text or label: {row['sample_id']}")
            if row["safety_override"] != (row["intents"] == ["urgent_help"]):
                errors.append(f"safety label conflict: {row['sample_id']}")
            if any(PII.search(part) for part in (row["input"], *row["history_turns"])):
                errors.append(f"PII-like sequence: {row['sample_id']}")
            history = [normalize(item) for item in row["history_turns"]]
            if (history[0] if history else "") != key[1] or len(history) > 2:
                errors.append(f"invalid history: {row['sample_id']}")
            if any(part and part in historical_text for part in (key[0], *history)):
                previous_tests.append(row["sample_id"])
            for field in ("scenario_group", "family_group", "template_id"):
                splits_of[field, row[field]].add(split)
            prepared.append((row, key, grams(key[0]), grams("|".join(key))))
            for part in (key[0], *history):
                if part:
                    source_grams = grams(part)
                    top = max(similarity(source_grams, other) for other in historical_grams.values())
                    if top >= NEAR_THRESHOLD:
                        historical_near.append((row["sample_id"], round(top, 3)))
    cross_groups = [key for key, values in splits_of.items() if len(values) > 1]
    duplicates = [items for items in seen.values() if len(items) > 1]
    conflicts = [items for items in duplicates if len({tuple(i["intents"]) for i in items}) > 1]
    near = []
    text_reuse = []
    for one, two in combinations(prepared, 2):
        left, left_key, left_grams, left_context = one
        right, right_key, right_grams, right_context = two
        if left["split"] == right["split"]:
            continue
        if left_key[0] == right_key[0]:
            text_reuse.append([left["sample_id"], right["sample_id"]])
        score = max(similarity(left_grams, right_grams), similarity(left_context, right_context))
        if score >= NEAR_THRESHOLD:
            near.append([left["sample_id"], right["sample_id"], round(score, 3)])
    if duplicates or cross_groups or previous_tests or text_reuse or near or historical_near:
        errors.append("duplicate, overlap or high-similarity candidates require review")
    if len({row["sample_id"] for row, *_ in prepared}) != sum(SIZES.values()):
        errors.append("duplicate sample ID")
    return {
        "metrics": metrics,
        "exact_context_duplicates": len(duplicates),
        "label_conflicts": len(conflicts),
        "historical_normalized_questions": len(historical_text),
        "historical_exact_overlap": previous_tests,
        "historical_near_overlap": historical_near,
        "cross_split_group_overlap": cross_groups,
        "cross_split_text_reuse": text_reuse,
        "cross_split_near_overlap": near,
        "near_threshold": NEAR_THRESHOLD,
        "errors": errors,
    }


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true", help="Verify published files without rewriting them")
    args = parser.parse_args()
    if args.verify:
        splits = {name: [json.loads(line) for line in (DATA / f"{name}.jsonl").read_text("utf-8").splitlines()]
                  for name in SIZES}
        saved = json.loads((DATA / "manifest.json").read_text("utf-8"))
        assert {name: digest(DATA / f"{name}.jsonl") for name in SIZES} == saved["sha256"]
        result = audit(splits)
        assert not result["errors"], result
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return
    if (DATA / "manifest.json").exists():
        parser.error("A frozen manifest already exists. Use --verify or prepare a separate data version.")
    splits = {
        "train": generated("train", TRAIN, TRAIN_WORDING),
        "validation": generated("validation", VALIDATION, VALIDATION_WORDING),
        "test": holdout(),
    }
    result = audit(splits)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    if result["errors"]:
        raise SystemExit(1)
    DATA.mkdir(exist_ok=True)
    for name, rows in splits.items():
        (DATA / f"{name}.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8", newline="\n",
        )
    result["sha256"] = {name: digest(DATA / f"{name}.jsonl") for name in SIZES}
    (DATA / "manifest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
