import csv
import io
import unittest
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_data import assess_sample, compare, csv_cell, duplicate_checks, schema_errors, select_review
from intent_review import assess


class AuditTests(unittest.TestCase):
    def test_symptom_uncertainty_and_emergency_are_distinct(self):
        for text in ("我突然胸痛，呼吸困难。", "他跌倒以后叫不醒。", "我迷路了，找不到回家方向。"):
            self.assertIn("urgent_help", assess(text, ()).labels)
        for text in ("我身体不舒服。", "我有点头晕。", "消息发了但没有回应。"):
            self.assertNotIn("urgent_help", assess(text, ()).labels)
        self.assertEqual(assess("我有点头晕。", ()).risk, "ambiguous_health")
        for text in ("如果有人呼吸困难，怎么办？", "没有呼吸困难。", "刚才呼吸困难，现在已经恢复了。"):
            self.assertEqual(assess(text, ()).risk, "contextual_signal")

    def test_mixed_and_followup_ignore_labels_and_ids(self):
        combined = "你记得我以前说过的爱好吗？另外，请找专业资料讲讲如何照护。"
        self.assertEqual(set(assess(combined, ()).labels), {"family_memory", "care_info"})
        self.assertEqual(assess("那能再说一下吗？", (combined,)).labels, assess(combined, ()).labels)
        self.assertEqual(assess("你好。", ("呼吸困难。",)).labels, ("companion",))
        row = example("train", "编号", "我突然胸痛")
        row["intents"] = ["companion"]
        result = compare(row, assess(row["input"], ()), set())
        self.assertEqual((result["level"], result["category"]), ("C", "urgent_omission_candidate"))

    def test_schema_rejects_invalid_labels_or_characters(self):
        row = example("train", "x", "您好\u200b")
        row["primary_label"] = "care_info"
        row["auxiliary_labels"] = []
        self.assertIn("空文本、乱码或异常字符", schema_errors(row, "train"))
        self.assertIn("显式主辅标签与标签集合不一致", schema_errors(row, "train"))
        self.assertEqual(csv_cell("=1+1"), "'=1+1")

    def test_cross_split_context_leak_consumes_only_non_holdout_id(self):
        train = example("train", "x", "您好")
        test = example("test", "y", "接下来呢？")
        test["history_turns"] = ["您好"]
        blockers = defaultdict(set)
        result = duplicate_checks({"train": [train], "validation": [], "test": [test]}, blockers)
        self.assertEqual(result["cross_split_context_text_keys"], 1)
        self.assertEqual(list(blockers), [train["sample_id"]])

    def test_blind_sample_score_is_weighted_and_preserves_judgments_separately(self):
        source = [example("train", str(i), "你好") for i in range(3)]
        records = [compare(row, assess(row["input"], ()), set()) for row in source]
        selected, strata = select_review(records)
        mapping = {f"R{i}": row["sample_id"] for i, row in enumerate(selected, 1)}
        raw = io.StringIO()
        writer = csv.writer(raw)
        writer.writerow(["review_id", "reviewer_labels", "reviewer_reason"])
        for i, blind in enumerate(mapping):
            writer.writerow([blind, "companion" if i == 0 else "care_info", "人工测例"])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "filled.csv"
            path.write_text(raw.getvalue(), encoding="utf-8")
            result = assess_sample(path, mapping, records, strata)
        self.assertEqual(result["completed_A"], 2)
        self.assertEqual(result["weighted_A_label_miss_rate"], .5)


def example(split, ident, text):
    return {
        "sample_id": f"{split}-{ident}", "split": split, "scenario_group": f"{split}-{ident}",
        "template_id": f"{split}-{ident}", "family_group": f"{split}-{ident}", "source_type": "original_synthetic",
        "authoring": "original", "review_status": "pending", "role": "elder", "language_style": "口语",
        "input": text, "history_anchor": "", "history_turns": [], "intents": ["companion"], "safety_override": False,
    }
