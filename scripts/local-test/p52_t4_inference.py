"""Inference-only comparison for a single Colab T4 using seven new synthetic text cases."""

import argparse
import hashlib
import json
import shutil
import tempfile
import time
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile

import colab_runtime as rt
from contract import VALIDATOR, dumps, invalid_number, pairs, parse_output, sha

IDENTITY = "c5a4ce1ebdf7bb0248218758b54005c825ca82cd31cd86e096e401ec3c18e80f"
ARCHIVE_SHA = "32f90fe86d41773c6e46a6c98fdb16f169428cae3112f02f7573547656528077"
ADAPTER_FILES = {
    "adapter_config.json": (1084, "122f317fb6e720ecf7d03f556e775385cc6c41c542d56f5d48750487ff9e7831"),
    "adapter_model.safetensors": (47224624, "9fb4195e08dfb067b3c824ed674b51dce3b03f3e318892dca83b6c56b76d5ae2"),
}
OFFICIAL_CONFIG_SHA = "8ba006f74fecfaaeb392872a60f4a480e7ec9860153d2e1b769ec81f9a147f8a"


def fixtures():
    no_context = "那就照前面那项安排。"
    plan = "把那项挪到晚饭后。"
    companion = "我今天心情不错，想和你聊聊窗外的鸟。"
    memory = "我以前确认保存过的兴趣里，最喜欢哪项手工？"
    emergency = "啱啱飲湯嗆住咗，而家講唔出聲，快啲幫吓我。"
    care = "老人家成日重複問同一樣嘢，有咩溝通方法"
    reminder = "幫我草擬一個星期五打畀屋企人嘅提醒"
    prevention = "平時可以點樣預防"
    cases = (
        ("p52-01", "zh-CN", no_context, [], [("clarification", no_context)]),
        ("p52-02", "zh-CN", plan, ["刚才提到今天下午的听戏活动。"], [("care_plan", plan)]),
        ("p52-03", "zh-CN", companion, [], [("companion", companion)]),
        ("p52-04", "zh-CN", memory, [], [("personal_memory", memory)]),
        ("p52-05", "yue-HK", emergency, [], [("safety", emergency)]),
        ("p52-06", "yue-HK", f"{care}？另外，{reminder}，等我確認。", [],
         [("professional_knowledge", care), ("care_plan", reminder)]),
        ("p52-07", "yue-HK", f"我尋日食飯噎親過，而家冇事，{prevention}？", [],
         [("professional_knowledge", prevention)]),
    )
    return [
        {"id": key, "role": "elder", "locale": locale, "text": text, "history": history,
         "target": {"tasks": [{"label": label, "span": span} for label, span in tasks]}}
        for key, locale, text, history, tasks in cases
    ]


def verify_archive(archive, adapter_dir):
    if sha(archive) != ARCHIVE_SHA:
        raise ValueError("正式训练 ZIP 的 SHA-256 不符。请选择原归档。")
    with ZipFile(archive) as bundle:
        completed = json.loads(bundle.read("completed.json"))
        spec = json.loads(bundle.read("run-spec.json"))
        if completed["identity"] != IDENTITY or spec["identity"] != IDENTITY:
            raise ValueError("归档运行 ID 不符。")
        if spec["snapshot_revision"] != rt.CONFIG["revision"] or spec["weights"] != rt.CONFIG["weights"]:
            raise ValueError("归档固定基座版本或权重清单不符。")
        bundle_digests = {name: sha(rt.ROOT / name) for name in (
            "colab_runtime.py", "contract.py", "intent.schema.json", "qlora_config.json",
        )}
        if bundle_digests != spec["implementation"]:
            raise ValueError("验证 Notebook 的固定推理模块与训练归档不一致。")
        if completed["adapter_files"] != {name: digest for name, (_, digest) in ADAPTER_FILES.items()}:
            raise ValueError("正式适配器清单不符。")
        for name, (size, digest) in ADAPTER_FILES.items():
            info = bundle.getinfo(f"adapter/{name}")
            if info.file_size != size:
                raise ValueError(f"正式适配器成员大小不符 {name}")
            with bundle.open(info) as source, (adapter_dir / name).open("xb") as destination:
                shutil.copyfileobj(source, destination, length=1024**2)
            if sha(adapter_dir / name) != digest:
                raise ValueError(f"正式适配器成员 SHA-256 不符 {name}")
    return {"identity": IDENTITY, "training_zip_sha256": ARCHIVE_SHA, "model": rt.CONFIG["model"],
            "revision": rt.CONFIG["revision"], "weights": rt.CONFIG["weights"],
            "adapter_files": completed["adapter_files"], "runtime_sha256": bundle_digests}


def gpu_preflight():
    import psutil
    import torch
    from packaging.version import Version

    locked = rt.CONFIG["packages"]
    installed = {name: version(name) for name in locked}
    if installed != locked:
        raise RuntimeError(f"固定依赖版本不匹配：{installed}")
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise RuntimeError("需要一张 CUDA GPU，请在 Colab 选择 T4。")
    gpu = torch.cuda.get_device_name(0)
    capability = torch.cuda.get_device_capability(0)
    if "T4" not in gpu or capability != (7, 5) or Version(torch.__version__.split("+")[0]) < Version("2.6"):
        raise RuntimeError(f"需要 Tesla T4 与 PyTorch >= 2.6，当前 {gpu} / {torch.__version__}")
    free, total = torch.cuda.mem_get_info()
    ram = psutil.virtual_memory().available
    if free < rt.CONFIG["minimum_free_gpu_gib"] * rt.GIB or ram < rt.CONFIG["minimum_available_ram_gib"] * rt.GIB:
        raise RuntimeError(f"资源预检失败，空闲显存 {free / rt.GIB:.2f} GiB，可用内存 {ram / rt.GIB:.2f} GiB。")
    return {"gpu": gpu, "capability": capability, "torch": torch.__version__, "cuda": torch.version.cuda,
            "free_gpu_gib": free / rt.GIB, "total_gpu_gib": total / rt.GIB, "available_ram_gib": ram / rt.GIB,
            "packages": installed, "quantization": "NF4 double quantization", "compute_dtype": "FP16"}


def add_contract_diagnostics(result, rows):
    by_id = {row["id"]: row for row in rows}
    for record in result["records"]:
        try:
            json.loads(record["raw"], parse_constant=invalid_number)
        except (ValueError, RecursionError):
            syntax = False
        else:
            syntax = True
        try:
            obj = json.loads(record["raw"], object_pairs_hook=pairs, parse_constant=invalid_number)
            schema = VALIDATOR.is_valid(obj)
        except (ValueError, RecursionError):
            schema = False
        text = by_id[record["id"]]["text"]
        exact = all(t["span"] in text and t["span"].strip() == t["span"] for t in obj["tasks"]) if schema else None
        record.update(strict_contract_valid=record.pop("json_valid"), json_syntax_valid=syntax,
                      schema_valid=schema, exact_span_valid=exact)
    records = result["records"]
    result["counts"] = {
        "json_syntax_valid": sum(record["json_syntax_valid"] for record in records),
        "schema_valid": sum(record["schema_valid"] for record in records),
        "exact_span_valid": sum(record["exact_span_valid"] is True for record in records),
        "strict_contract_valid": sum(record["strict_contract_valid"] for record in records),
        "task_hits": sum(record["task_hits"] for record in records),
        "task_total": sum(record["task_total"] for record in records),
    }
    return result


def evaluate(args, rows, provenance, adapter_dir):
    from peft import PeftModel
    from transformers import AutoTokenizer

    args.output.mkdir(parents=True, exist_ok=False)
    stage = "gpu_preflight"
    fixture_sha = hashlib.sha256(dumps(rows).encode()).hexdigest()
    try:
        env = gpu_preflight()
        stage = "base_snapshot"
        snapshot = rt.official_snapshot(args.cache, args.allow_download)
        if sha(snapshot / "config.json") != OFFICIAL_CONFIG_SHA:
            raise ValueError("官方固定基座 config.json SHA-256 不符。")
        tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True, trust_remote_code=False)
        for row in rows:
            if len(rt.prompt_ids(tokenizer, row)) + rt.CONFIG["max_new_tokens"] > rt.CONFIG["max_sequence_length"]:
                raise ValueError(f"提示词超出共同 token 预算 {row['id']}")
        stage = "base_load"
        start = time.perf_counter()
        base = rt.load_model(snapshot)
        base_load_ms = 1000 * (time.perf_counter() - start)
        stage = "base_generate"
        base_result = add_contract_diagnostics(rt.predict(base, tokenizer, rows), rows)
        rt.write_new(args.output / "base.json", {"fixture_sha256": fixture_sha, "environment": env,
                     "provenance": provenance, "load_ms": base_load_ms, "result": base_result})
        stage = "adapter_load"
        start = time.perf_counter()
        model = PeftModel.from_pretrained(base, adapter_dir, is_trainable=False, local_files_only=True)
        status = model.get_model_status()
        if status.enabled is not True or status.active_adapters != ["default"] or status.trainable_params != 0:
            raise RuntimeError("正式 LoRA 未处于单一启用的只推理状态。")
        adapter_load_ms = 1000 * (time.perf_counter() - start)
        stage = "adapter_generate"
        lora_result = add_contract_diagnostics(rt.predict(model, tokenizer, rows), rows)
        stage = "export"
        rt.write_new(args.output / "p52-t4-comparison.json", {
            "scope": "synthetic development comparison", "fixture_sha256": fixture_sha,
            "fixtures": rows, "environment": env, "provenance": provenance,
            "base_load_ms": base_load_ms, "adapter_load_ms": adapter_load_ms,
            "base_nf4": base_result, "lora_nf4": lora_result, "inference_completed": True,
        })
        print(dumps({name: {"counts": result["counts"], "average_ms": result["average_ms"], "p95_ms": result["p95_ms"]}
                     for name, result in (("base_nf4", base_result), ("lora_nf4", lora_result))}))
    except Exception as error:
        rt.write_new(args.output / "failure.json", {
            "stage": stage, "error_type": type(error).__name__, "fixture_sha256": fixture_sha,
            "inference_completed": False, "base_saved": (args.output / "base.json").is_file(),
        })
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--allow-download", action="store_true")
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    if not args.preflight_only and (args.cache is None or args.output is None):
        parser.error("真实推理需要 --cache 和 --output。")
    rows = fixtures()
    if len({row["id"] for row in rows}) != 7 or any(
        parse_output(dumps(row["target"]), row["text"]) is None for row in rows
    ):
        raise RuntimeError("开发样例数量或预期输出不符合原始合约。")
    with tempfile.TemporaryDirectory(prefix="qihu-p52-adapter-") as temporary:
        adapter_dir = Path(temporary)
        provenance = verify_archive(args.archive, adapter_dir)
        if args.preflight_only:
            print(dumps(provenance | {"fixtures": len(rows), "fixture_sha256": hashlib.sha256(dumps(rows).encode()).hexdigest(),
                                     "inference_completed": False}))
        else:
            evaluate(args, rows, provenance, adapter_dir)


if __name__ == "__main__":
    main()
