"""Single-T4 QLoRA runner. The default notebook action only checks local data."""

import gc
import hashlib
import json
import math
import platform
import random
import shutil
import time
from collections import defaultdict, deque
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

from contract import (
    FORMAT,
    ROOT,
    audit,
    clean_audit,
    dumps,
    labels,
    load_rows,
    messages,
    read_json,
    score,
    sha,
)

CONFIG = read_json(ROOT / "qlora_config.json")
GIB = 1024**3
PARTS = ("train", "validation")
CHECKPOINT_FILES = {"adapter_config.json", "adapter_model.safetensors", "optimizer.pt", "scheduler.pt",
                    "scaler.pt", "rng_state.pth", "trainer_state.json"}


def write_new(path, value):
    # Link an already flushed file into place. Exclusive creation protects archived output.
    from os import fsync, link
    from uuid import uuid4

    path = Path(path)
    temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    with temp.open("x", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.flush()
        fsync(file.fileno())
    try:
        try:
            link(temp, path)
        except OSError:
            # Mounted Drive may not support hard links. Fail an existing output, including a partial record.
            with path.open("xb") as target, temp.open("rb") as source:
                shutil.copyfileobj(source, target)
                target.flush()
                fsync(target.fileno())
    finally:
        temp.unlink()


@contextmanager
def run_lock(directory):
    with (directory / "active.lock").open("x", encoding="utf-8") as record:
        record.write(f"{platform.node()} {time.time()}\n")
    try:
        yield
    finally:
        (directory / "active.lock").unlink()


def inspect_data(inputs, *, with_test=False):
    inputs = Path(inputs)
    manifest = read_json(inputs / "data_manifest.json")
    if (manifest["format"], manifest["kind"]) != (FORMAT, "training") or set(manifest["files"]) != set(PARTS):
        raise ValueError("训练清单版本和划分不匹配")
    reviewed = manifest["review_status"] == "human_reviewed" and bool(manifest["review_record"])
    rows = {}
    for split in PARTS:
        path = inputs / f"{split}.json"
        item = manifest["files"][split]
        if sha(path) != item["sha256"]:
            raise ValueError(f"哈希不匹配：{split}")
        rows[split] = load_rows(path, split, reviewed=reviewed)
        if len(rows[split]) != item["rows"]:
            raise ValueError(f"条数不匹配：{split}")
    if with_test:
        final = read_json(inputs / "test_manifest.json")
        if ((final["format"], final["kind"]) != (FORMAT, "independent_test") or not reviewed
                or not final["custodian"] or not final["review_record"] or set(final["files"]) != {*PARTS, "test"}
                or any(final["files"][split] != manifest["files"][split] for split in PARTS)):
            raise ValueError("独立测试清单缺少审核或与训练数据版本不匹配")
        if sha(inputs / "test.json") != final["files"]["test"]["sha256"]:
            raise ValueError("独立测试集哈希不匹配")
        rows["test"] = load_rows(inputs / "test.json", "test", reviewed=True)
        if len(rows["test"]) != final["files"]["test"]["rows"]:
            raise ValueError("独立测试集条数与冻结清单不一致")
    report = audit(rows)
    if not clean_audit(report):
        raise ValueError("检测到重复、冲突或跨分组重合，由数据管理员核对")
    return manifest, reviewed, rows, report


def gpu_environment():
    import importlib

    installed = {name: version(name) for name in CONFIG["packages"]}
    if installed != CONFIG["packages"]:
        raise RuntimeError(f"依赖与固定环境不一致：{installed}")
    torch = importlib.import_module("torch")
    import psutil
    from packaging.version import Version

    if Version(torch.__version__.split("+")[0]) < Version("2.6") or not torch.cuda.is_available():
        raise RuntimeError("需要支持 CUDA 的 PyTorch 2.6 或更新版本")
    if torch.cuda.device_count() != 1 or "T4" not in torch.cuda.get_device_name(0) or torch.cuda.get_device_capability(0) != (7, 5):
        raise RuntimeError("该配置以单张免费 Tesla T4 为验证目标")
    gc.collect()
    torch.cuda.empty_cache()
    free, total = torch.cuda.mem_get_info()
    available = psutil.virtual_memory().available
    if free < CONFIG["minimum_free_gpu_gib"] * GIB or available < CONFIG["minimum_available_ram_gib"] * GIB:
        raise RuntimeError(f"资源余量不足：空闲显存 {free/GIB:.2f} GiB，可用内存 {available/GIB:.2f} GiB")
    import bitsandbytes as bnb

    layer = bnb.nn.Linear4bit(64, 64, bias=False, compute_dtype=torch.float16, quant_type="nf4").requires_grad_(False).cuda()
    probe = torch.ones((1, 64), device="cuda", dtype=torch.float16, requires_grad=True)
    layer(probe).float().sum().backward()
    if probe.grad is None or not torch.isfinite(probe.grad).all().item():
        raise RuntimeError("NF4／FP16 反向预检失败")
    del layer, probe
    torch.cuda.empty_cache()
    return {"versions": installed | {"torch": torch.__version__, "python": platform.python_version()},
            "cuda": torch.version.cuda, "gpu": torch.cuda.get_device_name(0), "capability": [7, 5],
            "total_gpu_gib": round(total/GIB, 3), "free_gpu_gib": round(free/GIB, 3),
            "available_ram_gib": round(available/GIB, 3), "precision": "fp16", "quantization": "nf4_double"}


def official_snapshot(cache, allow_download):
    from huggingface_hub import snapshot_download

    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    allow = ["*.safetensors", "*.json", "merges.txt", "LICENSE"]
    options = {"repo_id": CONFIG["model"], "revision": CONFIG["revision"], "cache_dir": str(cache),
               "allow_patterns": allow, "token": False}
    if allow_download:
        if shutil.disk_usage(cache).free < 12 * GIB:
            raise RuntimeError("下载前请保留至少 12 GiB 磁盘空间，另留检查点目录空间")
        root = Path(snapshot_download(**options))
    else:
        root = Path(snapshot_download(**options, local_files_only=True))
    required = {"config.json", "tokenizer.json", "tokenizer_config.json", "model.safetensors.index.json", "LICENSE"}
    if not all((root / name).is_file() for name in required):
        raise RuntimeError("基座快照缺少配置文件，请用同一固定 Revision 补齐")
    if set(read_json(root / "model.safetensors.index.json")["weight_map"].values()) != set(CONFIG["weights"]):
        raise RuntimeError("官方模型分片索引和固定清单不一致")
    for filename, (size, digest) in CONFIG["weights"].items():
        path = root / filename
        if not path.is_file() or path.stat().st_size != size or sha(path) != digest:
            raise RuntimeError(f"权重分片未通过校验：{filename}")
    return root


def prompt_ids(tokenizer, row):
    prompt = tokenizer.apply_chat_template(messages(row), tokenize=False, add_generation_prompt=True, enable_thinking=False)
    return tokenizer(prompt, add_special_tokens=False)["input_ids"]


def encode_row(tokenizer, row):
    prompt = prompt_ids(tokenizer, row)
    completion = tokenizer(dumps(row["target"]), add_special_tokens=False)["input_ids"]
    output = [*completion, tokenizer.eos_token_id]
    if len(prompt) + len(output) > CONFIG["max_sequence_length"] or len(output) > CONFIG["max_new_tokens"]:
        raise ValueError(f"序列超出长度预算，请复核该条完整上下文：{row['id']}")
    return {"input_ids": [*prompt, *output], "labels": [-100] * len(prompt) + output}


def collate(tokenizer, examples):
    import torch

    length = max(len(row["input_ids"]) for row in examples)
    pad = [length - len(row["input_ids"]) for row in examples]
    return {name: torch.tensor(values, dtype=torch.long) for name, values in {
        "input_ids": [row["input_ids"] + [tokenizer.pad_token_id] * n for row, n in zip(examples, pad, strict=True)],
        "labels": [row["labels"] + [-100] * n for row, n in zip(examples, pad, strict=True)],
        "attention_mask": [[1] * len(row["input_ids"]) + [0] * n for row, n in zip(examples, pad, strict=True)],
    }.items()}


def load_model(snapshot):
    import torch
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig

    quantization = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                                     bnb_4bit_compute_dtype=torch.float16)
    return AutoModelForCausalLM.from_pretrained(snapshot, dtype=torch.float16, local_files_only=True,
                                               trust_remote_code=False, use_safetensors=True,
                                               device_map={"": 0}, quantization_config=quantization, attn_implementation="sdpa")


def resource_mark():
    import resource

    import psutil
    import torch

    return {"gpu_peak_allocated_gib": torch.cuda.max_memory_allocated()/GIB,
            "gpu_peak_reserved_gib": torch.cuda.max_memory_reserved()/GIB,
            "process_peak_rss_gib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024/GIB,
            "process_rss_gib": psutil.Process().memory_info().rss/GIB,
            "process_cpu_seconds": time.process_time()}


def predict(model, tokenizer, rows):
    import torch
    from transformers import GenerationConfig

    torch.cuda.reset_peak_memory_stats()
    baseline_cpu = time.process_time()
    config = GenerationConfig(max_new_tokens=CONFIG["max_new_tokens"], do_sample=False, use_cache=True,
                              eos_token_id=tokenizer.eos_token_id, pad_token_id=tokenizer.pad_token_id)
    predictions = {}
    started = time.perf_counter()
    model.eval()
    with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
        for row in rows:
            torch.cuda.synchronize()
            start = time.perf_counter()
            ids = torch.tensor([prompt_ids(tokenizer, row)], dtype=torch.long, device="cuda:0")
            budget = min(CONFIG["max_new_tokens"], CONFIG["max_sequence_length"] - ids.shape[-1])
            total = model.generate(ids, attention_mask=torch.ones_like(ids), generation_config=config, max_new_tokens=budget)
            raw = tokenizer.decode(total[0][ids.shape[-1]:], skip_special_tokens=True).strip()
            torch.cuda.synchronize()
            predictions[row["id"]] = {"raw": raw, "latency_ms": 1000*(time.perf_counter()-start)}
    resources = resource_mark() | {"elapsed_s": time.perf_counter()-started, "phase_cpu_s": time.process_time()-baseline_cpu}
    return score(rows, predictions) | {"resources": resources}


def checkpoint_manifest(directory, identity, step):
    files = {item.name: sha(item) for item in directory.iterdir() if item.is_file() and item.name != "complete.json"}
    if not CHECKPOINT_FILES <= files.keys() or read_json(directory / "trainer_state.json")["global_step"] != step:
        raise RuntimeError(f"检查点文件或步数不完整：{directory.name}")
    return {"identity": identity, "step": step, "files": files}


def latest_checkpoint(directory, identity, trusted_resume):
    paths = sorted(directory.glob("checkpoint-*"), key=lambda path: int(path.name.split("-")[-1]))
    if not paths:
        if trusted_resume:
            raise RuntimeError("没有可恢复的检查点")
        return None
    if not trusted_resume:
        raise RuntimeError("已有检查点，须显式选择恢复自己生成的可信快照")
    path = paths[-1]
    step = int(path.name.split("-")[-1])
    if read_json(path / "complete.json") != checkpoint_manifest(path, identity, step):
        raise RuntimeError("检查点哈希与运行配置不一致")
    return path


def balanced_smoke(rows):
    rng = random.Random(CONFIG["seed"])
    order = list(rows)
    rng.shuffle(order)
    bins = defaultdict(deque)
    for row in order:
        bins[tuple(sorted(labels(row["target"])))].append(row)
    sample = []
    while len(sample) < CONFIG["smoke_samples"]:
        if not any(bins.values()):
            raise ValueError("训练集不足 32 条，无法进行四步检查")
        for queue in bins.values():
            if queue and len(sample) < CONFIG["smoke_samples"]:
                sample.append(queue.popleft())
    return sample


def train(model, tokenizer, rows, directory, identity, *, smoke, trusted_resume):
    import torch
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (
        EarlyStoppingCallback,
        Trainer,
        TrainerCallback,
        TrainingArguments,
    )

    if (directory / "completed.json").exists() or (directory / "adapter").exists():
        raise RuntimeError("该运行已有最终输出，请保留原目录")
    resume = latest_checkpoint(directory, identity, trusted_resume)
    if not resume and (directory / "steps.jsonl").exists():
        raise RuntimeError("发现未形成有效检查点的训练记录，请保留原目录并新建运行")
    train_rows = balanced_smoke(rows["train"]) if smoke else rows["train"]
    encoded = [encode_row(tokenizer, row) for row in train_rows]
    holdout = None if smoke else [encode_row(tokenizer, row) for row in rows["validation"]]
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True,
                                            gradient_checkpointing_kwargs={"use_reentrant": False})
    torch.manual_seed(CONFIG["seed"])
    model = get_peft_model(model, LoraConfig(task_type="CAUSAL_LM", r=CONFIG["rank"], lora_alpha=CONFIG["alpha"],
                                           lora_dropout=CONFIG["dropout"], target_modules=CONFIG["target_modules"], bias="none"))
    parameters = {name: value for name, value in model.named_parameters() if value.requires_grad}
    if not parameters or any("lora_" not in name or value.dtype != torch.float32 for name, value in parameters.items()):
        raise RuntimeError("LoRA 参数冻结范围或 FP32 可训练参数不合规")
    before = {name: value.detach().cpu().clone() for name, value in parameters.items()} if smoke else {}
    start_step = read_json(resume / "trainer_state.json")["global_step"] if resume else 0

    class Evidence(TrainerCallback):
        def on_step_end(self, args, state, control, optimizer=None, **kwargs):
            if state.global_step <= start_step or (smoke and state.global_step > CONFIG["smoke_updates"]):
                raise RuntimeError("步数超出训练计划")
            if getattr(optimizer, "step_was_skipped", False):
                raise RuntimeError("FP16 梯度缩放器跳过了优化器更新")

        def on_log(self, args, state, control, logs=None, **kwargs):
            if any(isinstance(v, (float, int)) and not math.isfinite(v) for v in (logs or {}).values()):
                raise RuntimeError("训练发现非有限指标")
            from os import fsync

            with (directory / "steps.jsonl").open("a", encoding="utf-8") as out:
                out.write(dumps({"step": state.global_step, "metrics": logs or {}}) + "\n")
                out.flush()
                fsync(out.fileno())

        def on_save(self, args, state, control, **kwargs):
            path = directory / f"checkpoint-{state.global_step}"
            write_new(path / "complete.json", checkpoint_manifest(path, identity, state.global_step))

    interval = 2 if smoke else CONFIG["save_every_steps"]
    arguments = TrainingArguments(
        output_dir=str(directory), per_device_train_batch_size=CONFIG["micro_batch"], per_device_eval_batch_size=1,
        gradient_accumulation_steps=CONFIG["gradient_accumulation"], gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False}, fp16=True, bf16=False,
        optim="adamw_torch", learning_rate=CONFIG["learning_rate"], max_grad_norm=1.0,
        num_train_epochs=CONFIG["epochs"], max_steps=CONFIG["smoke_updates"] if smoke else -1,
        eval_strategy="no" if smoke else "steps", eval_steps=interval, save_strategy="steps", save_steps=interval,
        load_best_model_at_end=not smoke, metric_for_best_model="eval_loss", greater_is_better=False,
        logging_steps=1, logging_nan_inf_filter=False, save_safetensors=True, report_to="none",
        seed=CONFIG["seed"], data_seed=CONFIG["seed"], dataloader_num_workers=0, tf32=False,
        prediction_loss_only=True, disable_tqdm=True, restore_callback_states_from_checkpoint=True,
    )
    callbacks = [Evidence()]
    if not smoke:
        callbacks.append(EarlyStoppingCallback(early_stopping_patience=CONFIG["early_stopping_patience"], early_stopping_threshold=.001))
    trainer = Trainer(model=model, args=arguments, train_dataset=encoded, eval_dataset=holdout,
                      processing_class=tokenizer, data_collator=lambda batch: collate(tokenizer, batch), callbacks=callbacks)
    scaler = trainer.accelerator.scaler
    if scaler is None or not scaler.is_enabled():
        raise RuntimeError("FP16 梯度缩放器未启用")
    if not resume:
        state = scaler.state_dict()
        state["scale"] = CONFIG["initial_fp16_scale"]
        scaler.load_state_dict(state)
    torch.cuda.reset_peak_memory_stats()
    started = time.perf_counter()
    run = trainer.train(resume_from_checkpoint=str(resume) if resume else None)
    step = trainer.state.global_step
    if (not math.isfinite(run.training_loss) or (smoke and step != CONFIG["smoke_updates"])
            or any(not p.isfinite().all().item() for p in parameters.values())):
        raise RuntimeError("优化器步数、Loss 或 LoRA 参数未通过核验")
    change = max((float((p.detach().cpu() - before[name]).abs().max()) for name, p in parameters.items()), default=0.0) if smoke else None
    if smoke and not change:
        raise RuntimeError("没有检测到 LoRA 参数变化")
    adapter = directory / "adapter"
    adapter.mkdir(exist_ok=False)
    trainer.save_model(str(adapter))
    from safetensors import safe_open

    with safe_open(str(adapter / "adapter_model.safetensors"), framework="pt", device="cpu") as saved:
        if not saved.keys() or not all(saved.get_tensor(name).isfinite().all().item() for name in saved.keys()):
            raise RuntimeError("适配器保存结果无效")
    training_resources = resource_mark() | {"elapsed_s": time.perf_counter()-started}
    details = {"identity": identity, "steps": step, "resumed_from": start_step if resume else None,
               "loss": run.training_loss, "smoke_parameter_max_change": change, "training_resources": training_resources,
               "best_checkpoint": trainer.state.best_model_checkpoint, "metrics": run.metrics,
               "trainable_parameters": sum(value.numel() for value in parameters.values()),
               "sample_ids": [row["id"] for row in train_rows],
               "adapter_files": {name: sha(adapter / name) for name in ("adapter_config.json", "adapter_model.safetensors")}}
    return details


def identity_for(manifest, environment):
    implementation = {name: sha(ROOT / name) for name in ("colab_runtime.py", "contract.py", "intent.schema.json", "qlora_config.json")}
    spec = {"data": manifest, "implementation": implementation,
            "environment": {key: environment[key] for key in ("versions", "cuda", "gpu", "precision", "quantization")}}
    return hashlib.sha256(dumps(spec).encode()).hexdigest(), spec


def check_adapter(run_dir, identity):
    complete = read_json(run_dir / "completed.json")
    if complete["identity"] != identity or set(complete["adapter_files"]) != {"adapter_config.json", "adapter_model.safetensors"}:
        raise RuntimeError("适配器来源与冻结训练运行不一致")
    path = run_dir / "adapter"
    if any(sha(path / name) != digest for name, digest in complete["adapter_files"].items()):
        raise RuntimeError("适配器文件校验失败")
    return path


def execute(action, inputs, output, cache, *, allow_download=False, approve_training=False,
            trusted_resume=False, approve_final=False):
    if action not in {"inspect", "baseline", "smoke", "train", "test"}:
        raise ValueError("无效运行阶段")
    if action == "test" and not approve_final:
        raise ValueError("最终评测需独立保管人明确启用")
    manifest, reviewed, rows, report = inspect_data(inputs, with_test=action == "test")
    if action == "inspect":
        print(dumps({"review_status": manifest["review_status"], "audit": report}))
        return
    if action == "train" and (not approve_training or not reviewed):
        raise RuntimeError("正式训练需真实人工审核记录和单独训练确认")
    if action != "train" and trusted_resume:
        raise ValueError("该恢复开关仅作用于正式训练")

    environment = gpu_environment()
    import torch
    from peft import PeftModel
    from transformers import AutoTokenizer

    identity, spec = identity_for(manifest, environment)
    home = Path(output) / identity[:16]
    home.mkdir(parents=True, exist_ok=True)
    phase = home / action
    with run_lock(home):
        if action == "train":
            baseline = read_json(home / "baseline/evaluation.json")
            smoke = read_json(home / "smoke/completed.json")
            if baseline["identity"] != identity or smoke["identity"] != identity or smoke["steps"] != CONFIG["smoke_updates"]:
                raise RuntimeError("当前审核版数据需先完成同配置的基线与四步冒烟")
        if action == "test" and (phase / "final-test.started.json").exists():
            raise RuntimeError("该版本已开始最终评测；请保留原记录，由独立评审核对")
        if (phase / "run-spec.json").exists() and not trusted_resume:
            raise RuntimeError("阶段已存在，请保留或按指南显式恢复")
        if trusted_resume:
            if read_json(phase / "run-spec.json")["identity"] != identity:
                raise RuntimeError("当前运行版本与恢复记录不符")
            latest_checkpoint(phase, identity, True)
        adapter = check_adapter(home / "train", identity) if action == "test" else None
        snapshot = official_snapshot(cache, allow_download)
        tokenizer = AutoTokenizer.from_pretrained(snapshot, trust_remote_code=False, local_files_only=True)
        if tokenizer.eos_token_id is None or tokenizer.pad_token_id is None:
            raise RuntimeError("基座缺少终止或 padding 标记")
        for split in ("test",) if action == "test" else PARTS:
            for row in rows[split]:
                encode_row(tokenizer, row)
        rule_record = read_json(Path(inputs) / "rule_test.json") if action == "test" else None
        if rule_record is not None and (rule_record["mode"] != "A_rules"
                                        or rule_record["data_sha256"] != sha(Path(inputs) / "test.json")):
            raise ValueError("规则基线未使用同一冻结测试集")
        phase.mkdir(exist_ok=True)
        if not trusted_resume:
            write_new(phase / "run-spec.json", spec | {"identity": identity, "action": action, "environment_full": environment,
                                                         "snapshot_revision": CONFIG["revision"], "weights": CONFIG["weights"]})
        model = load_model(snapshot)
        if action == "baseline":
            result = {"identity": identity, "mode": "B_base_nf4", "validation": predict(model, tokenizer, rows["validation"])}
            write_new(phase / "evaluation.json", result)
        elif action in {"smoke", "train"}:
            result = train(model, tokenizer, rows, phase, identity, smoke=action == "smoke", trusted_resume=trusted_resume)
            del model
            gc.collect()
            torch.cuda.empty_cache()
            # Reload on a freshly loaded base to verify the saved artifact and use the same inference path as B.
            model = PeftModel.from_pretrained(load_model(snapshot), phase / "adapter", local_files_only=True, is_trainable=False)
            validation = rows["validation"] if action == "train" else rows["validation"][:2]
            write_new(phase / "evaluation.json", {"identity": identity, "mode": "C_adapter_nf4",
                                                   "validation": predict(model, tokenizer, validation)})
            write_new(phase / "completed.json", result | {"adapter_reloaded": True})
        else:
            write_new(phase / "final-test.started.json", {"test_sha256": rule_record["data_sha256"], "identity": identity})
            final_rows = rows["test"]
            rule_result = score(final_rows, rule_record["predictions"]) | {"resources": rule_record["resources"]}
            base_result = predict(model, tokenizer, final_rows)
            model = PeftModel.from_pretrained(model, adapter, local_files_only=True, is_trainable=False)
            fine_tuned = predict(model, tokenizer, final_rows)
            write_new(phase / "evaluation.json", {"identity": identity, "test_sha256": rule_record["data_sha256"],
                                                   "rule_source": {k: rule_record[k] for k in ("revision", "source_sha256")},
                                                   "A_rules": rule_result, "B_base_nf4": base_result, "C_adapter_nf4": fine_tuned})
        print(f"阶段 {action} 完成，输出目录 {phase}")
