"""Freeze approved inputs without replacing existing manifests or old P5 data."""

import argparse
import json
from pathlib import Path

from contract import (
    FORMAT,
    LABELS,
    audit,
    clean_audit,
    grams,
    load_rows,
    normalized,
    sha,
    similarity,
)

LEGACY_TEST = Path(__file__).resolve().parents[1] / "p51/data/test.jsonl"
LEGACY_TEST_SHA = "6d13543d86b62985bddfa5699f46f1228819a41abd93b791b87268c0c1978ec0"


def store_new(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as out:
        json.dump(value, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")


def prior_overlap(test_rows, legacy=LEGACY_TEST):
    if sha(legacy) != LEGACY_TEST_SHA:
        raise ValueError("旧冻结集哈希异常，停止检查新测试集")
    signatures = set()
    with legacy.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            signatures.update(normalized(text) for text in (row["input"], *row["history_turns"]))
    previous = [grams(text) for text in signatures]
    return sum(any(key in signatures or any(similarity(grams(key), other) >= .78 for other in previous)
                   for key in (normalized(text) for text in (row["text"], *row["history"]))) for row in test_rows)


def freeze(folder, review_id, test=False, custodian=None):
    folder = Path(folder)
    reviewed = bool(review_id)
    if test and (not reviewed or not custodian):
        raise ValueError("冻结独立题需要实际独立审核记录及保管人编号")
    names = ("train", "validation", "test") if test else ("train", "validation")
    sources = {split: folder / f"{split}.json" for split in names}
    rows = {split: load_rows(path, split, reviewed=reviewed) for split, path in sources.items()}
    report = audit(rows)
    if not clean_audit(report) or any(set(item["labels"]) != set(LABELS) for item in report["splits"].values()):
        raise ValueError(json.dumps(report, ensure_ascii=False))
    manifest = {"format": FORMAT, "files": {split: {"sha256": sha(path), "rows": len(rows[split])}
                                           for split, path in sources.items()}}
    if test:
        if count := prior_overlap(rows["test"]):
            raise ValueError(f"新旧测试集发现 {count} 个跨版本重合或近似项，由独立保管人核查")
        manifest.update(kind="independent_test", custodian=custodian, review_record=review_id)
    else:
        manifest.update(kind="training", review_status="human_reviewed" if reviewed else "human_review_pending",
                        review_record=review_id)
    store_new(folder / ("test_manifest.json" if test else "data_manifest.json"), manifest)
    return {"manifest": manifest, "audit": report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--review-record", help="实际审核记录编号，留空生成开发清单")
    parser.add_argument("--freeze-test", action="store_true")
    parser.add_argument("--custodian", help="独立测试集保管人匿名编号")
    args = parser.parse_args()
    result = freeze(args.folder, args.review_record, args.freeze_test, args.custodian)
    if args.freeze_test:
        print("独立测试文件及分组已锁定。")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
