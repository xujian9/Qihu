"""No downloads, GPU activity, or optimizer updates in these checks."""

import json

import colab_runtime as runtime
import pytest
from build_notebook import build
from contract import (
    LABELS,
    ROOT,
    audit,
    clean_audit,
    dumps,
    load_rows,
    parse_output,
    score,
    sha,
)
from prepare import LEGACY_TEST, LEGACY_TEST_SHA, freeze


@pytest.fixture
def starter(tmp_path):
    for split in runtime.PARTS:
        (tmp_path / f"{split}.json").write_bytes((ROOT / f"development_{split}.json").read_bytes())
    freeze(tmp_path, None)
    return tmp_path


def test_data_coverage_and_smoke_sample_are_reproducible(starter):
    manifest, reviewed, rows, report = runtime.inspect_data(starter)
    assert not reviewed and manifest["review_status"] == "human_review_pending"
    assert clean_audit(report)
    assert all(set(item["labels"]) == set(LABELS) for item in report["splits"].values())
    smoke = runtime.balanced_smoke(rows["train"])
    assert len({row["id"] for row in smoke}) == 32
    assert smoke == runtime.balanced_smoke(rows["train"])
    assert {task["label"] for row in smoke for task in row["target"]["tasks"]} == set(LABELS)


def test_review_status_and_phases_gate_before_gpu(starter, monkeypatch):
    def fail():
        pytest.fail("只读路径不应探测 GPU")

    monkeypatch.setattr(runtime, "gpu_environment", fail)
    runtime.execute("inspect", starter, starter / "runs", starter / "cache")
    with pytest.raises(RuntimeError, match="人工审核"):
        runtime.execute("train", starter, starter / "runs", starter / "cache", approve_training=True)
    with pytest.raises(ValueError, match="独立保管人"):
        runtime.execute("test", starter, starter / "runs", starter / "cache")
    with pytest.raises(ValueError, match="审核"):
        freeze(starter, "synthetic-unit-test-record")
    assert not (starter / "runs").exists()


def test_sha_gate_rejects_edited_split(starter):
    with (starter / "train.json").open("a", encoding="utf-8") as file:
        file.write("\n")
    with pytest.raises(ValueError, match="哈希"):
        runtime.inspect_data(starter)


def test_legacy_freeze_bytes_match():
    assert sha(LEGACY_TEST) == LEGACY_TEST_SHA


def test_same_template_different_split_is_flagged(starter):
    _, _, rows, _ = runtime.inspect_data(starter)
    rows["validation"][0]["template_group"] = rows["train"][0]["template_group"]
    report = audit(rows)
    assert report["group_overlap"]["template_group"] == [rows["train"][0]["template_group"]]
    assert not clean_audit(report)


def test_json_no_duplicate_fields_or_guessed_spans():
    text = "我突然喘不过气。"
    assert parse_output('{"tasks":[],"tasks":[{"label":"safety","span":"喘不过气"}]}', text) is None
    assert parse_output('{"tasks":[{"label":"safety","span":"有胸痛"}]}', text) is None
    assert parse_output('{"tasks":[{"label":"safety","span":"喘不过气"}]}', text)


def test_prompt_mask_excludes_user_text_and_includes_eos():
    class Tokenizer:
        eos_token_id = 99

        def apply_chat_template(self, content, **options):
            assert options == {"tokenize": False, "add_generation_prompt": True, "enable_thinking": False}
            return "prompt"

        def __call__(self, text, **options):
            assert options == {"add_special_tokens": False}
            return {"input_ids": [1, 2] if text == "prompt" else [3, 4, 5]}

    row = load_rows(ROOT / "development_train.json", "train")[0]
    assert runtime.encode_row(Tokenizer(), row) == {"input_ids": [1, 2, 3, 4, 5, 99], "labels": [-100, -100, 3, 4, 5, 99]}


def test_task_coverage_matches_one_to_one_and_does_not_drop_invalid_json():
    row = next(r for r in load_rows(ROOT / "development_train.json", "train") if r["scenario_group"] == "speech_short")
    only_first = {"tasks": row["target"]["tasks"][:1]}
    predicted = {row["id"]: {"raw": dumps(only_first), "latency_ms": 2.0}}
    result = score([row], predicted)
    assert result["task_coverage"] == .5 and result["agent_route_exact_match"] == 1.0
    predicted[row["id"]]["raw"] = "invalid"
    result = score([row], predicted)
    assert result["valid_json_rate"] == result["task_coverage"] == result["agent_route_exact_match"] == 0.0


def test_trusted_resume_checks_latest_complete_checkpoint(tmp_path):
    for step in (2, 10):
        path = tmp_path / f"checkpoint-{step}"
        path.mkdir()
        for name in runtime.CHECKPOINT_FILES:
            (path / name).write_text(json.dumps({"global_step": step}), encoding="utf-8")
        runtime.write_new(path / "complete.json", runtime.checkpoint_manifest(path, "identity", step))
    with pytest.raises(RuntimeError, match="可信"):
        runtime.latest_checkpoint(tmp_path, "identity", False)
    latest = runtime.latest_checkpoint(tmp_path, "identity", True)
    assert latest.name == "checkpoint-10"
    with pytest.raises(RuntimeError, match="哈希"):
        runtime.latest_checkpoint(tmp_path, "wrong_run", True)
    (latest / "optimizer.pt").write_text("changed", encoding="utf-8")
    with pytest.raises(RuntimeError, match="哈希"):
        runtime.latest_checkpoint(tmp_path, "identity", True)


def test_notebook_is_cpu_inspect_by_default(tmp_path):
    artifact = tmp_path / "check.ipynb"
    build(artifact)
    notebook = json.loads(artifact.read_bytes())
    assert (notebook["nbformat"], notebook["nbformat_minor"]) == (4, 2)
    code = ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]
    for i, source in enumerate(code):
        compile(source, f"cell-{i}", "exec")
    assert 'ACTION = "inspect"' in code[0] and "APPROVE_TRAINING = False" in code[0]
    assert "ALLOW_OFFICIAL_DOWNLOAD = False" in code[0]
    assert "APPROVE_FINAL_TEST = False" in code[0]
