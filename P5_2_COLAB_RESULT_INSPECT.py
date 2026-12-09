"""P5.2 只读检查。整份粘贴到 Colab 代码单元格即可运行。"""

import hashlib
import io
import json
import math
import re
import stat
import struct
import zipfile
import zlib
from array import array
from pathlib import Path, PurePosixPath

ZIP_PATH = Path("/content/qihu-p52-fixed-a2c6963a54-results-3eab92ed.zip")
RUN_DIR = Path("/content/qihu-p52-fixed-a2c6963a54")
EXPECTED_SHA256 = "3007190ab5fefd9fe1b237bb296b42e25558b05bcd433d5da59b1e7149425cfd"
REVISION = "c1899de289a04d12100db370d81485cdf75e47ca"
MODEL_SHA = "f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b"
PAYLOAD_SHA = "820cdb1e09adc839137cc2e35f8d4abc9c154c3dba1b8269de5a914351761bbe"
SAMPLE_IDS_SHA = "dd2060be2271a158e60dbff594ad2206102f3c62be2887d13316f006728df78b"
SOURCE_SHA = {
    "train": "11849a49e5f297be94a9270aaa007c1a713f7c5a9a31dfd37c8e93aef9e56b3f",
    "validation": "5f9d9025abaf83ff9f10efeb1a124ed566278f259a3c23f44d4fcf8bb6a1f303",
    "test": "6d13543d86b62985bddfa5699f46f1228819a41abd93b791b87268c0c1978ec0",
}
MIB = 1024**2
GIB = 1024**3
ARCHIVE_LIMIT = 96 * MIB
MEMBER_LIMIT = 32 * MIB
TEXT_LIMIT = 256 * 1024
ENTRY_LIMIT = 150
TENSOR_FILE = "adapter_model.safetensors"
CHECKPOINT = "checkpoint-step-2"
REPAIRED_FORMAT = "qihu-p52-t4-repaired-v2"
STEP_NAMES = {f"step-{n}.{kind}.json" for n in range(1, 5) for kind in ("intent", "done")}
KNOWN_NAMES = STEP_NAMES | {
    "SHA256SUMS", "plan.json", "result.json", "environment.json", "phase.json", "updates.jsonl",
    "resume-loaded.json", "initial-adapter.json", "stage-1-2-resources.json",
    f"{CHECKPOINT}/complete.json", f"{CHECKPOINT}/state.pt",
} | {
    f"{folder}/{name}" for folder in (CHECKPOINT, "adapter-final")
    for name in ("adapter_config.json", TENSOR_FILE, "README.md")
}


class InspectionError(Exception):
    pass


def require(condition, code):
    if not condition:
        raise InspectionError(code)


def hex_sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def digest(data):
    return hashlib.sha256(data).hexdigest()


def hash_zip_file(path):
    require(path.is_file(), "zip_missing")
    require(path.stat().st_size <= ARCHIVE_LIMIT, "zip_too_large")
    return digest_stream(path)


def digest_stream(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        total = 0
        while part := stream.read(MIB):
            total += len(part)
            require(total <= ARCHIVE_LIMIT, "file_too_large")
            h.update(part)
    return h.hexdigest()


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate_json_key")
        result[key] = value
    return result


def strict_json(data):
    def reject(_value):
        raise InspectionError("nonfinite_json")

    return json.loads(data, object_pairs_hook=unique_keys, parse_constant=reject)


def number(value, minimum=0):
    return type(value) in (int, float) and math.isfinite(value) and value >= minimum


def same_number(a, b):
    return number(a) and number(b) and math.isclose(a, b, rel_tol=1e-7, abs_tol=1e-9)


def safe_stage(value):
    stages = ("initializing", "training", "completed_2", "completed_4", "interrupted")
    return value if value in stages else None


def bounded_entries(archive, entry_limit=ENTRY_LIMIT):
    entries = archive.infolist()
    require(len(entries) <= entry_limit, "too_many_zip_entries")
    names = set()
    total = 0
    for entry in entries:
        name = entry.orig_filename
        path = PurePosixPath(name)
        require(name == entry.filename and not path.is_absolute() and not re.search(r"[\\:\x00-\x1f\x7f]", name)
                and not any(part in ("", ".", "..") for part in name.rstrip("/").split("/"))
                and name not in names, "unsafe_or_duplicate_member")
        require(not entry.flag_bits & 1 and not stat.S_ISLNK(entry.external_attr >> 16), "encrypted_or_symlink_member")
        require(entry.file_size <= MEMBER_LIMIT, "member_too_large")
        total += entry.file_size
        require(total <= ARCHIVE_LIMIT, "uncompressed_zip_too_large")
        names.add(name)
    return entries


class ResultFiles:
    def __init__(self, zip_file, entries, run_dir):
        self.zip_file = zip_file
        self.entries = {row.filename: row for row in entries if not row.is_dir()}
        self.run_dir = run_dir

    def read(self, name, limit=TEXT_LIMIT, *, sibling=False):
        if name in self.entries:
            require(self.entries[name].file_size <= limit, "member_read_limit")
            with self.zip_file.open(name) as stream:
                raw = stream.read(limit + 1)
        elif sibling:
            root = self.run_dir
            require(root.is_dir() and not root.is_symlink() and root.resolve() == root.absolute(), "run_directory_unavailable")
            path = root / name
            require(path.is_file(), "sibling_file_missing")
            require(not path.is_symlink() and path.resolve() == path.absolute()
                    and path.resolve().is_relative_to(root.resolve()), "unsafe_sibling_file")
            require(path.stat().st_size <= limit, "sibling_read_limit")
            with path.open("rb") as stream:
                raw = stream.read(limit + 1)
        else:
            raise InspectionError("zip_member_missing")
        require(len(raw) <= limit, "file_read_limit")
        return raw

    def json(self, name, *, sibling=False):
        value = strict_json(self.read(name, sibling=sibling))
        require(isinstance(value, dict), "expected_json_object")
        return value


def check_manifest(files):
    raw = files.read("SHA256SUMS").decode("utf-8")
    expected = {}
    for line in raw.splitlines():
        sha, sep, name = line.partition("  ")
        require(bool(sep) and hex_sha(sha) and name not in expected, "bad_sha256_manifest")
        expected[name] = sha
    require(set(expected) == set(files.entries) - {"SHA256SUMS"}, "manifest_entry_set_mismatch")
    for name, sha in expected.items():
        with files.zip_file.open(name) as stream:
            h = hashlib.sha256()
            while part := stream.read(MIB):
                h.update(part)
        require(h.hexdigest() == sha, "member_sha256_mismatch")
    return len(expected)


def check_plan(files, report):
    plan = files.json("plan.json")
    env = files.json("environment.json")
    report["model_config_matches"] = (
        plan.get("format") in ("qihu-p52-t4-fixed-v1", REPAIRED_FORMAT) and plan.get("model") == "Qwen/Qwen3-0.6B"
        and plan.get("revision") == REVISION and plan.get("model_sha256") == MODEL_SHA
        and plan.get("precision") == "fp16" and plan.get("adapter_dtype") == "float32"
        and plan.get("device") == "cuda:0" and env.get("capability") == plan.get("capability") == [7, 5]
        and env.get("gpu") in ("Tesla T4", "NVIDIA Tesla T4", "NVIDIA T4")
        and isinstance(env.get("cuda"), str) and re.fullmatch(r"\d{1,2}\.\d{1,2}", env["cuda"]) is not None
        and env.get("cuda") == plan.get("cuda") and number(env.get("total_vram_bytes"), 1)
    )
    if report["model_config_matches"]:
        report["device"] = {"gpu": "Tesla T4", "cuda": env["cuda"], "precision": "fp16",
                            "total_gib": round(env["total_vram_bytes"] / GIB, 3), "revision": REVISION}
    ids = plan.get("sample_ids")
    report["fixed_train_plan_matches"] = (
        plan.get("payload_sha256") == PAYLOAD_SHA and plan.get("dataset_sha256") == SOURCE_SHA
        and isinstance(ids, list) and len(ids) == 32
        and all(isinstance(item, str) and item.startswith("train-") for item in ids)
        and digest(json.dumps(ids, separators=(",", ":")).encode()) == SAMPLE_IDS_SHA
        and plan.get("micro_batch") == 1 and plan.get("grad_accumulation") == 8
        and plan.get("max_steps") == 4 and plan.get("seed") == 42
    )
    report["holdout_evidence"] = (
        "only_32_original_train_ids_in_plan; per_sample_runtime_log_not_available"
        if report["fixed_train_plan_matches"] else "unable_to_verify_training_scope"
    )
    review = plan.get("review")
    report["review_pending_confirmed"] = (isinstance(review, dict) and review.get("kind") == "engineering smoke"
                                           and review.get("independent_blind_review") == "pending"
                                           and review.get("formal_data_acceptance") == "pending")
    return plan


def check_journal(files, report, plan=None):
    log = [strict_json(line) for line in files.read("updates.jsonl").splitlines() if line.strip()]
    require(len(log) <= 4 and all(isinstance(row, dict) for row in log), "bad_update_log_length")
    require(all(not name.startswith("step-") or name in STEP_NAMES for name in files.entries), "unexpected_step_file")
    started, verified, rows = [], [], []
    for step in range(1, 5):
        intent, done = f"step-{step}.intent.json", f"step-{step}.done.json"
        if intent in files.entries:
            require(files.json(intent).get("step") == step, "bad_step_intent")
            started.append(step)
            report["attempted_steps"] = started.copy()
        if done not in files.entries:
            continue
        row = files.json(done)
        if plan and plan.get("format") == REPAIRED_FORMAT:
            sample_ids = plan.get("sample_ids")
            require(isinstance(sample_ids, list) and len(sample_ids) == 32
                    and row.get("global_step") == step
                    and row.get("sample_ids") == sample_ids[(step - 1) * 8:step * 8]
                    and same_number(row.get("learning_rate"), row.get("lr"))
                    and same_number(row.get("loss"), row.get("loss_mean"))
                    and number(row.get("allocated_bytes")) and number(row.get("reserved_bytes")),
                    "repaired_step_metrics_or_sample_ids_mismatch")
        numeric = ("loss_mean", "grad_norm", "max_lora_delta", "seconds", "peak_allocated_bytes", "peak_reserved_bytes")
        micro = row.get("micro_losses")
        require(all(number(row.get(name)) for name in numeric)
                and isinstance(micro, list) and len(micro) == 8 and all(number(value) for value in micro),
                "nonfinite_or_missing_step_metric")
        require(intent in files.entries and row.get("step") == step and row.get("optimizer_calls") == 1
                and row.get("adamw_step") == row.get("scheduler_step") == step and row.get("micro_batches") == 8
                and row["max_lora_delta"] > 0 and row["seconds"] > 0
                and row["peak_reserved_bytes"] >= row["peak_allocated_bytes"] > 0
                and same_number(row["loss_mean"], sum(micro) / 8)
                and len(log) > len(verified) and row == log[len(verified)], "step_evidence_mismatch")
        verified.append(step)
        report["verified_log_steps"] = verified.copy()
        rows.append(row)
    require(started == list(range(1, len(started) + 1)) and verified == list(range(1, len(verified) + 1))
            and len(verified) == len(log) and len(started) - len(verified) in (0, 1), "journal_sequence_mismatch")
    report["journal_consistent"] = True
    if plan and plan.get("format") == REPAIRED_FORMAT and verified == [1, 2, 3, 4] and report["fixed_train_plan_matches"]:
        report["holdout_evidence"] = "all_32_runtime_logged_ids_match_frozen_train_order"
    if rows:
        report["metrics_logged"] = {
            "losses": [row["loss_mean"] for row in rows],
            "max_lora_delta_per_step": [row["max_lora_delta"] for row in rows],
            "optimizer_loop_seconds": round(sum(row["seconds"] for row in rows), 6),
            "step_peak_allocated_gib": round(max(row["peak_allocated_bytes"] for row in rows) / GIB, 6),
            "step_peak_reserved_gib": round(max(row["peak_reserved_bytes"] for row in rows) / GIB, 6),
        }
        report["sample_consumption_logged"] = sum(row["micro_batches"] for row in rows)
        report["recorded_losses_finite"] = True
    return rows


def lora_config(files, name, *, sibling=False):
    config = files.json(name, sibling=sibling)
    require(config.get("peft_type") == "LORA" and config.get("task_type") == "CAUSAL_LM"
            and config.get("r") == 8 and config.get("lora_alpha") == 16
            and config.get("lora_dropout") == 0.05 and config.get("bias") == "none"
            and isinstance(config.get("target_modules"), list)
            and sorted(config["target_modules"]) == ["q_proj", "v_proj"], "unexpected_lora_config")


def tensors(blob):
    require(len(blob) >= 8, "truncated_safetensors")
    (header_size,) = struct.unpack_from("<Q", blob)
    require(0 < header_size <= TEXT_LIMIT and 8 + header_size < len(blob), "bad_safetensors_header")
    header = strict_json(blob[8:8 + header_size])
    require(isinstance(header, dict), "bad_safetensors_header")
    header.pop("__metadata__", None)
    data = memoryview(blob)[8 + header_size:]
    entries = {}
    ranges = []
    for name, info in header.items():
        match = re.fullmatch(
            r"base_model\.model\.model\.layers\.(\d+)\.self_attn\.(q_proj|v_proj)\.lora_([AB])\.weight", name)
        require(match is not None, "unexpected_tensor_key")
        layer, target, part = int(match[1]), match[2], match[3]
        require(layer in range(28), "unexpected_lora_layer")
        shape = [8, 1024] if part == "A" else [2048 if target == "q_proj" else 1024, 8]
        require(info["dtype"] == "F32" and info["shape"] == shape, "unexpected_lora_shape_or_dtype")
        lo, hi = info["data_offsets"]
        require(type(lo) is int and type(hi) is int and 0 <= lo < hi <= len(data)
                and hi - lo == 4 * math.prod(shape), "bad_safetensors_offsets")
        values = array("f")
        values.frombytes(data[lo:hi])
        # Safetensors stores little-endian IEEE-754; Colab is little-endian.
        if struct.pack("=f", 1.0) != struct.pack("<f", 1.0):
            values.byteswap()
        require(all(math.isfinite(value) for value in values), "nonfinite_adapter_weight")
        ranges.append((lo, hi))
        entries[layer, target, part] = data[lo:hi]
    require(len(entries) == 28 * 2 * 2, "missing_lora_tensors")
    end = 0
    for lo, hi in sorted(ranges):
        require(lo == end, "noncontiguous_tensor_data")
        end = hi
    require(end == len(data), "extra_tensor_data")
    return entries


def changed_tensors(before, after):
    require(before.keys() == after.keys(), "adapter_tensor_keys_differ")
    return sum(before[key] != after[key] for key in before)


def optimizer_container(raw):
    # Inspect the torch.save container only. Never unpickle data.pkl or run torch.load.
    with zipfile.ZipFile(io.BytesIO(raw)) as inner:
        # AdamW may place three storages per trainable tensor, plus RNG state.
        entries = bounded_entries(inner, entry_limit=512)
        names = [row.filename.split("/") for row in entries if not row.is_dir()]
        require(bool(names) and len({parts[0] for parts in names}) == 1
                and any(parts[1:] == ["data.pkl"] for parts in names)
                and any(len(parts) == 3 and parts[1] == "data" and parts[2].isdigit() for parts in names),
                "invalid_optimizer_container")
        require(inner.testzip() is None, "optimizer_container_crc_mismatch")


def final_adapter(files, report, summary):
    lora_config(files, "adapter-final/adapter_config.json")
    raw = files.read(f"adapter-final/{TENSOR_FILE}", MEMBER_LIMIT)
    final_tensors = tensors(raw)
    report["final_adapter_tensor_count"] = len(final_tensors)
    report["final_adapter_sha256"] = digest(raw)
    require(report["final_adapter_sha256"] == summary.get("final_adapter_sha256"), "final_adapter_hash_mismatch")
    return final_tensors


def check_checkpoint(files, plan, report, summary, final_tensors):
    resume = files.json("resume-loaded.json")
    marker = resume.get("checkpoint")
    require(isinstance(marker, dict) and marker.get("step") == resume.get("step") == 2
            and marker.get("next_sample_index") == resume.get("next_sample_index") == 16
            and resume.get("next_step") == 3
                and marker.get("plan_sha256") == digest(json.dumps(plan, sort_keys=True).encode()),
            "resume_log_does_not_bind_checkpoint")
    report["resume_log_matches_plan"] = True
    expected = {
        "plan.json", "stage-1-2-resources.json", "initial-adapter.json",
        "step-1.intent.json", "step-1.done.json", "step-2.intent.json", "step-2.done.json",
        f"{CHECKPOINT}/adapter_config.json", f"{CHECKPOINT}/{TENSOR_FILE}", f"{CHECKPOINT}/state.pt",
    }
    hashes = marker.get("sha256")
    require(isinstance(hashes, dict) and set(hashes) == expected and all(map(hex_sha, hashes.values())),
            "invalid_checkpoint_checksum_table")
    require(files.json(f"{CHECKPOINT}/complete.json", sibling=True) == marker, "checkpoint_marker_mismatch")
    checkpoint_data = {}
    for name, sha in hashes.items():
        raw = files.read(name, MEMBER_LIMIT if name.startswith(CHECKPOINT + "/") else TEXT_LIMIT, sibling=True)
        require(digest(raw) == sha, "checkpoint_file_hash_mismatch")
        if name.startswith(CHECKPOINT + "/"):
            checkpoint_data[name] = raw
    lora_config(files, f"{CHECKPOINT}/adapter_config.json", sibling=True)
    checkpoint_raw = checkpoint_data[f"{CHECKPOINT}/{TENSOR_FILE}"]
    checkpoint_tensors = tensors(checkpoint_raw)
    optimizer_container(checkpoint_data[f"{CHECKPOINT}/state.pt"])
    report["checkpoint_files_verified"] = True
    report["optimizer_state_check"] = "sha256_and_torch_zip_crc_only; no_pickle_load"
    report["resume_evidence"] = "verified_step2_files_and_matching_runtime_log; no_resume_replay"
    require(digest(checkpoint_raw) == summary.get("checkpoint_adapter_sha256"), "checkpoint_result_hash_mismatch")
    if final_tensors is not None:
        report["changed_tensors_step2_to_final"] = changed_tensors(checkpoint_tensors, final_tensors)
        require(report["changed_tensors_step2_to_final"] > 0, "no_change_since_step2")
    return checkpoint_tensors


def check_initial(files, report, summary, checkpoint_tensors):
    initial = files.json("initial-adapter.json")
    folder = initial.get("path")
    require(isinstance(folder, str) and re.fullmatch(r"initial-adapter-[a-f0-9]{12}", folder) is not None
            and hex_sha(initial.get("sha256")) and initial["sha256"] == summary.get("initial_adapter_sha256"),
            "initial_adapter_marker_mismatch")
    report["initial_adapter_marker_consistent"] = True
    raw = files.read(f"{folder}/{TENSOR_FILE}", MEMBER_LIMIT, sibling=True)
    require(digest(raw) == initial["sha256"], "initial_adapter_hash_mismatch")
    before = tensors(raw)
    report["initial_adapter_verified"] = True
    if checkpoint_tensors is not None:
        report["changed_tensors_initial_to_step2"] = changed_tensors(before, checkpoint_tensors)
        require(report["changed_tensors_initial_to_step2"] > 0, "no_change_before_step2")


def check_summary(files, report, summary, rows, stage):
    report["reload_declared"] = summary.get("final_adapter_loaded") is True
    report["resume_declared"] = summary.get("step_2_restored") is True
    require(summary.get("status") == "engineering_smoke_passed" and summary.get("optimizer_steps") == 4
            and summary.get("samples") == 32 and len(rows) == 4 and stage == "completed_4",
            "final_summary_not_supported_by_journal")
    require(report["reload_declared"] and report["resume_declared"], "missing_reload_or_resume_declaration")
    losses = summary.get("losses")
    require(isinstance(losses, list) and len(losses) == 4
            and all(same_number(loss, row["loss_mean"]) for loss, row in zip(losses, rows))
            and same_number(summary.get("optimizer_loop_seconds"), sum(row["seconds"] for row in rows)),
            "summary_loss_or_time_mismatch")
    stages = summary.get("stages")
    require(isinstance(stages, list) and len(stages) == 2 and all(isinstance(item, dict) for item in stages)
            and stages[0] == files.json("stage-1-2-resources.json"), "bad_stage_resource_reports")
    resources = ("wall_seconds", "peak_allocated_bytes", "peak_reserved_bytes")
    for idx, item in enumerate(stages):
        require(all(number(item.get(field), 1 if field != "wall_seconds" else 0) for field in resources)
                and item["peak_reserved_bytes"] >= item["peak_allocated_bytes"]
                and item["wall_seconds"] >= sum(row["seconds"] for row in rows[idx * 2:idx * 2 + 2])
                and all(item[field] >= max(row[field] for row in rows[idx * 2:idx * 2 + 2]) for field in resources[1:]),
                "invalid_stage_metrics")
    allocated = max(stage["peak_allocated_bytes"] for stage in stages) / GIB
    reserved = max(stage["peak_reserved_bytes"] for stage in stages) / GIB
    require(same_number(summary.get("peak_allocated_gib"), allocated)
            and same_number(summary.get("peak_reserved_gib"), reserved), "summary_vram_mismatch")
    report["metrics_logged"].update(stage_wall_seconds=[round(stage["wall_seconds"], 6) for stage in stages],
                                     peak_allocated_gib=round(allocated, 6), peak_reserved_gib=round(reserved, 6))
    report["final_summary_consistent"] = True


def inspect_result(zip_path, run_dir, expected_sha):
    report = {
        "schema": "p52_result_inspection_v1", "assessment": "unable_to_confirm", "errors": {},
        "archive_hash_matches": False, "archive_crc_ok": False, "manifest_verified": False,
        "attempted_steps": [], "verified_log_steps": [], "journal_consistent": False,
        "checkpoint_files_verified": False, "final_adapter_tensor_count": None,
        "independent_gpu_replay": "not_tested", "prior_failures_outside_archive": "unknown",
    }

    def check(label, function, *args):
        try:
            return function(*args)
        except InspectionError as exc:
            # Only script-defined codes are printed. No archive text or external exception messages.
            report["errors"][label] = exc.args[0]
        except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError,
                RuntimeError, zipfile.BadZipFile, EOFError, zlib.error):
            report["errors"][label] = "missing_malformed_or_unreadable"
        return None

    def inspect_zip():
        actual = hash_zip_file(zip_path)
        report["archive_sha256"] = actual
        report["archive_hash_matches"] = hex_sha(expected_sha) and expected_sha == actual
        require(report["archive_hash_matches"], "archive_sha256_mismatch")
        with zipfile.ZipFile(zip_path) as archive:
            entries = bounded_entries(archive)
            for idx, entry in enumerate(entries, 1):
                known = entry.filename in KNOWN_NAMES or bool(re.fullmatch(
                    r"initial-adapter-[0-9a-f]{12}/adapter_model\.safetensors|"
                    r"qihu-p52-repaired-[a-z0-9-]+-failure-[0-9a-f]{8}\.json|failure-resources\.json",
                    entry.filename,
                ))
                name = entry.filename if known else f"[文件名已脱敏 #{idx}]"
                print(f"  {name}  {entry.file_size:,} 字节")
            require(archive.testzip() is None, "zip_crc_mismatch")
            report["archive_crc_ok"] = True
            report["archive_entries"] = len(entries)
            files = ResultFiles(archive, entries, run_dir)
            report["holdout_file_in_result_zip"] = any(
                PurePosixPath(name).name.lower() in {"test.jsonl", "test.json", "test.csv", "holdout.jsonl"}
                for name in files.entries
            )
            report["manifest_verified"] = check("manifest", check_manifest, files) is not None
            plan = check("plan", check_plan, files, report)
            rows = check("journal", check_journal, files, report, plan)
            phase = check("phase", files.json, "phase.json") or {}
            stage = safe_stage(phase.get("phase"))
            report["stage_logged"] = stage
            # Classify known failures without echoing logs that could contain private text or tokens.
            error = phase.get("error")
            error = error.lower() if isinstance(error, str) else ""
            report["oom_logged"] = phase.get("error_type") == "OutOfMemoryError" or "out of memory" in error or "oom" in error
            report["nonfinite_loss_logged"] = bool("非有限" in error or re.search(r"\b(?:nan|inf|non.?finite)\b", error))
            summary = check("result", files.json, "result.json") or {}
            report["final_adapter_files_present"] = {"adapter-final/adapter_config.json", f"adapter-final/{TENSOR_FILE}"} <= set(files.entries)
            final_tensors = check("final_adapter", final_adapter, files, report, summary)
            if plan is not None:
                midpoint = check("checkpoint", check_checkpoint, files, plan, report, summary, final_tensors)
                check("initial_adapter", check_initial, files, report, summary, midpoint)
            if rows is not None:
                check("summary", check_summary, files, report, summary, rows, stage)

    print("P5.2 只读检查。ZIP 条目与大小")
    check("archive", inspect_zip)
    if (report["archive_hash_matches"] and report["archive_crc_ok"] and report["manifest_verified"]
            and report.get("model_config_matches") and report.get("fixed_train_plan_matches")
            and report.get("review_pending_confirmed") and report["verified_log_steps"] == [1, 2, 3, 4]
            and report.get("final_summary_consistent") and report["checkpoint_files_verified"]
            and report.get("changed_tensors_step2_to_final", 0) > 0
            and report.get("changed_tensors_initial_to_step2", 0) > 0 and not report["errors"]
            and not report["holdout_file_in_result_zip"]
            and not report.get("oom_logged") and not report.get("nonfinite_loss_logged")):
        report["assessment"] = "artifact_evidence_complete; gpu_reload_and_resume_are_runtime_log_claims"
    print("\nZIP 哈希匹配", "是" if report["archive_hash_matches"] else "否或未核实")
    print("有一致证据的更新日志", f"{len(report['verified_log_steps'])}/4",
          "（运行日志记录，逐步 GPU 更新未独立复跑）")
    print("第 2 步检查点文件与哈希", "匹配" if report["checkpoint_files_verified"] else "待核查")
    print("最终适配器已核对张量数", report["final_adapter_tensor_count"])
    if report["errors"]:
        print("缺失或异常代码", report["errors"])
    print("结论", "工程产物证据完整，实际加载和恢复由运行日志记录"
          if report["assessment"].startswith("artifact_evidence_complete") else "暂无法确认完整四步工程验收")
    print("=== P5.2 验收摘要开始 ===")
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    print("=== P5.2 验收摘要结束 ===")
    return report


if __name__ == "__main__":
    inspect_result(ZIP_PATH, RUN_DIR, EXPECTED_SHA256)
