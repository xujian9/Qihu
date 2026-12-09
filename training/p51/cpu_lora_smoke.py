"""Bounded, offline CPU LoRA experiment. The default mode only plans the sample."""

import argparse
import gc
import hashlib
import json
import os
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from random import Random
from threading import Event, Thread
from time import perf_counter

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SEED = 42
MICRO_BATCHES = 8
STEPS = 4
MAX_TOKENS = 256
LEARNING_RATE = 1e-4
GIB = 1024 ** 3
SYSTEM = (
    "你是照护意图分类器。只输出JSON对象，键为intents，值为标签数组。"
    "标签为companion、family_memory、care_info、urgent_help、unknown。"
    "同时查询个人记忆和专业照护时依次保留family_memory与care_info。"
    "出现紧急求助时输出urgent_help，其他无法判断的请求输出unknown。"
)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def select_sample():
    source = DATA / "train.jsonl"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != load_json(DATA / "manifest.json")["sha256"]["train"]:
        raise ValueError("The training split does not match the frozen dataset")
    groups = defaultdict(lambda: defaultdict(list))
    for line in source.read_text("utf-8").splitlines():
        row = json.loads(line)
        if row["split"] != "train" or row["source_type"] != "original_synthetic":
            raise ValueError("Only the original synthetic training split can enter this smoke test")
        groups[tuple(row["intents"])][row["scenario_group"]].append(row)
    random = Random(SEED)
    selected = []
    for index, variants in enumerate(groups.values()):
        count = 6 if index < 2 else 5
        scenes = random.sample(list(variants.values()), count)
        for style_index, scene in enumerate(scenes):
            style = ("地域口语词", "省略追问", "口语")[style_index % 3]
            selected.append(random.choice([row for row in scene if row["language_style"] == style]))
    random.shuffle(selected)
    if len(selected) != STEPS * MICRO_BATCHES:
        raise ValueError("Unexpected smoke sample count")
    return selected, digest


def verify_model(directory, manifest):
    for name, expected in manifest["files"].items():
        path = directory / name
        if not path.is_file() or path.stat().st_size != expected["bytes"]:
            raise ValueError(f"Missing file or unexpected size: {name}")
        if "sha256" in expected:
            with path.open("rb") as source:
                actual = hashlib.file_digest(source, "sha256").hexdigest()
            check = expected["sha256"]
        else:
            header = f"blob {expected['bytes']}\0".encode()
            actual = hashlib.sha1(header + path.read_bytes(), usedforsecurity=False).hexdigest()
            check = expected["git_blob"]
        if actual != check:
            raise ValueError(f"Model snapshot hash mismatch: {name}")
    config = load_json(directory / "config.json")
    if config.get("model_type") != "qwen3" or manifest["architecture"] not in config.get("architectures", ()):
        raise ValueError("Unexpected model architecture")


def encode_rows(tokenizer, torch, rows):
    tokens = []
    for row in rows:
        user = {"role": row["role"], "question": row["input"], "history": row["history_turns"]}
        prompt = tokenizer.apply_chat_template(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(user, ensure_ascii=False)}],
            tokenize=False, add_generation_prompt=True, enable_thinking=False,
        )
        completion = json.dumps({"intents": row["intents"]}, ensure_ascii=False, separators=(",", ":"))
        prefix = tokenizer.encode(prompt, add_special_tokens=False)
        target = tokenizer.encode(completion, add_special_tokens=False) + [tokenizer.eos_token_id]
        if not prefix or len(prefix) + len(target) > MAX_TOKENS or tokenizer.eos_token_id is None:
            raise ValueError(f"Invalid prompt or token budget for {row['sample_id']}")
        tokens.append((torch.tensor([prefix + target]), torch.tensor(target)))
    return tokens


def offline():
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


@contextmanager
def track_process(psutil):
    process = psutil.Process()
    start_cpu = process.cpu_times()
    process.cpu_percent()
    started, stop = perf_counter(), Event()
    result = {"cpu_peak_rss_bytes": process.memory_info().rss, "peak_cpu_percent_one_core_base": 0.0}

    def measure():
        while not stop.wait(.10):
            result["cpu_peak_rss_bytes"] = max(result["cpu_peak_rss_bytes"], process.memory_info().rss)
            result["peak_cpu_percent_one_core_base"] = max(
                result["peak_cpu_percent_one_core_base"], process.cpu_percent(),
            )

    sampler = Thread(target=measure, daemon=True)
    sampler.start()
    try:
        yield result
    finally:
        stop.set()
        sampler.join()
        end_cpu = process.cpu_times()
        result["cpu_peak_rss_bytes"] = max(result["cpu_peak_rss_bytes"], process.memory_info().rss)
        result["cpu_seconds"] = end_cpu.user - start_cpu.user + end_cpu.system - start_cpu.system
        result["wall_seconds"] = perf_counter() - started
        result["mean_cpu_percent_one_core_base"] = 100 * result["cpu_seconds"] / result["wall_seconds"]


def preflight(model_dir, rows):
    offline()
    import psutil
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.set_num_threads(min(6, os.cpu_count() or 1))
    if psutil.virtual_memory().available < 6 * GIB:
        raise RuntimeError("Insufficient available RAM to load the FP32 model")
    with track_process(psutil) as resources:
        tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True, trust_remote_code=False)
        encoded = encode_rows(tokenizer, torch, rows)
        source, target = max(encoded, key=lambda pair: pair[0].size(-1))
        loaded = perf_counter()
        model = AutoModelForCausalLM.from_pretrained(
            str(model_dir), dtype=torch.float32, local_files_only=True, trust_remote_code=False,
        ).eval()
        load_seconds = perf_counter() - loaded
        forwarded = perf_counter()
        with torch.inference_mode():
            output = model(input_ids=source, logits_to_keep=len(target) + 1, use_cache=False)
            logits = output.logits[0, :-1]
            if logits.size(0) != len(target) or not torch.isfinite(logits).all():
                raise RuntimeError("Unexpected or non-finite CPU forward output")
        forward_seconds = perf_counter() - forwarded
        result = {
            "parameter_updates": 0, "precision": str(model.dtype), "device": str(model.device),
            "samples_encoded": len(encoded), "max_sample_tokens": source.size(-1),
            "target_tokens_for_forward": len(target), "logits_shape": list(output.logits.shape),
            "parameter_count": sum(p.numel() for p in model.parameters()),
            "load_seconds": load_seconds, "forward_seconds": forward_seconds,
        }
    print(json.dumps(result | resources, indent=2))


def verify_review(path):
    record = load_json(path)
    if record.get("outcome") != "passed" or not all(
        isinstance(record.get(field), str) and record[field].strip()
        for field in ("reviewer", "reviewed_at", "scope", "issue_disposition")
    ):
        raise ValueError("A passed independent human review with reviewer, date, scope and issue disposition is required")
    datetime.fromisoformat(record["reviewed_at"])
    expected = load_json(DATA / "manifest.json")["sha256"]
    actual = {split: hashlib.sha256((DATA / f"{split}.jsonl").read_bytes()).hexdigest() for split in expected}
    if actual != expected or record.get("dataset_sha256") != expected:
        raise ValueError("The reviewed data do not match the frozen dataset")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(model_dir, out, rows, plan, resume):
    offline()
    import psutil
    import torch
    from peft import (
        LoraConfig,
        PeftModel,
        TaskType,
        get_peft_model,
        get_peft_model_state_dict,
    )
    from safetensors.torch import load_file
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.set_num_threads(min(6, os.cpu_count() or 1))
    torch.manual_seed(SEED)
    if psutil.virtual_memory().available < 6 * GIB:
        raise RuntimeError("Insufficient available RAM for FP32 model loading and training")
    if resume:
        if load_json(out / "plan.json") != plan:
            raise ValueError("Resume config and original plan differ")
    else:
        out.mkdir(parents=True, exist_ok=False)
        write_json(out / "plan.json", plan)

    started = perf_counter()
    checkpoint = out / "checkpoint-step-2"
    attempt = "external_resume" if resume else "initial"
    lines = out / "updates.jsonl"
    status = {"status": "failed", "adapter_reloaded": False, "checkpoint_resumed": False}

    def cpu_base():
        base = AutoModelForCausalLM.from_pretrained(
            str(model_dir), dtype=torch.float32, local_files_only=True, trust_remote_code=False,
        )
        base.config.use_cache = False
        return base

    def load_adapter():
        marker = checkpoint / "complete.json"
        if not marker.is_file() or load_json(marker).get("step") != 2:
            raise ValueError("Checkpoint is incomplete")
        model = PeftModel.from_pretrained(cpu_base(), str(checkpoint), is_trainable=True, local_files_only=True)
        saved = load_file(checkpoint / "adapter_model.safetensors")
        actual = get_peft_model_state_dict(model)
        if saved.keys() != actual.keys() or not all(torch.equal(saved[name], actual[name].detach().cpu()) for name in saved):
            raise RuntimeError("Reloaded adapter differs from the checkpoint")
        return model

    def fit(model, first, last, state=None):
        model.train()
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        parameters = [param for param in model.parameters() if param.requires_grad]
        if not parameters or any(param.device.type != "cpu" for param in model.parameters()):
            raise RuntimeError("The experiment requires CPU adapter parameters")
        if any("lora_" not in name for name, param in model.named_parameters() if param.requires_grad):
            raise RuntimeError("Unexpected trainable base parameter")
        optimizer = torch.optim.AdamW(parameters, lr=LEARNING_RATE)
        if state is not None:
            optimizer.load_state_dict(state["optimizer"])
            torch.set_rng_state(state["rng"])
        for step in range(first, last + 1):
            clock = perf_counter()
            optimizer.zero_grad(set_to_none=True)
            losses = []
            for source, target in encoded[(step - 1) * MICRO_BATCHES:step * MICRO_BATCHES]:
                if psutil.virtual_memory().available < GIB:
                    raise RuntimeError("Memory pressure stopped the experiment")
                if perf_counter() - started > 1800:
                    raise TimeoutError("The small experiment exceeded the 30-minute time budget")
                output = model(input_ids=source, logits_to_keep=len(target) + 1)
                loss = torch.nn.functional.cross_entropy(output.logits[0, :-1], target)
                if not torch.isfinite(loss):
                    raise RuntimeError("Non-finite loss")
                losses.append(loss.item())
                (loss / MICRO_BATCHES).backward()
            grad = torch.nn.utils.clip_grad_norm_(parameters, 1.0, error_if_nonfinite=True)
            old = [value.detach().clone() for value in parameters]
            optimizer.step()
            change = max((result.detach() - before).abs().max().item() for result, before in zip(parameters, old, strict=True))
            if not change or not all(torch.isfinite(value).all() for value in parameters):
                raise RuntimeError("Adapter update is zero or non-finite")
            with lines.open("a", encoding="utf-8") as log:
                log.write(json.dumps({
                    "attempt": attempt, "step": step, "loss": sum(losses) / len(losses),
                    "grad_norm": grad.item(), "max_parameter_delta": change, "elapsed_seconds": perf_counter() - clock,
                }) + "\n")
        return optimizer

    def experiment():
        tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True, trust_remote_code=False)
        encoded.extend(encode_rows(tokenizer, torch, rows))
        if not resume:
            model = get_peft_model(cpu_base(), LoraConfig(
                task_type=TaskType.CAUSAL_LM, r=8, lora_alpha=16, lora_dropout=.05, target_modules=["q_proj", "v_proj"],
            ))
            initial = out / "adapter-initial"
            initial.mkdir()
            model.save_pretrained(initial, safe_serialization=True)
            optimizer = fit(model, 1, 2)
            checkpoint.mkdir()
            model.save_pretrained(checkpoint, safe_serialization=True)
            torch.save({"optimizer": optimizer.state_dict(), "rng": torch.get_rng_state()}, checkpoint / "optimizer.pt")
            write_json(checkpoint / "complete.json", {"step": 2})
            del optimizer, model
            gc.collect()
        model = load_adapter()
        status["adapter_reloaded"] = True
        state = torch.load(checkpoint / "optimizer.pt", weights_only=True, map_location="cpu")
        fit(model, 3, STEPS, state)
        status["checkpoint_resumed"] = True
        final = out / "adapter"
        final.mkdir(exist_ok=False)
        model.save_pretrained(final, safe_serialization=True)
        status["adapter_sha256"] = hashlib.sha256((final / "adapter_model.safetensors").read_bytes()).hexdigest()
        status["initial_adapter_sha256"] = hashlib.sha256(
            (out / "adapter-initial" / "adapter_model.safetensors").read_bytes(),
        ).hexdigest()
        if status["initial_adapter_sha256"] == status["adapter_sha256"]:
            raise RuntimeError("The final adapter equals the initial snapshot")
        status["status"] = "passed"
    encoded = []
    measured = {}
    try:
        with track_process(psutil) as measured:
            experiment()
    except BaseException as exc:
        status["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        write_json(out / "result.json", status | measured)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--verify-model", action="store_true")
    mode.add_argument("--preflight", action="store_true")
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--review-record", type=Path)
    args = parser.parse_args()
    if args.resume and not args.run:
        parser.error("--resume applies only to --run")
    manifest = load_json(HERE / "model_manifest.json")
    if args.run and not args.review_record:
        parser.error("--run requires a completed independent human --review-record")
    if args.run or args.verify_model or args.preflight:
        if not args.model_dir or args.run and not args.out:
            parser.error("Supply local --model-dir and, for training, --out")
        verify_model(args.model_dir.resolve(), manifest)
    if args.verify_model:
        print("Pinned model files and architecture verified")
        return
    rows, digest = select_sample()
    if args.preflight:
        preflight(args.model_dir.resolve(), rows)
        return
    plan = {
        "model_revision": manifest["revision"], "train_sha256": digest, "device": "cpu", "dtype": "float32",
        "sample_ids": [row["sample_id"] for row in rows], "seed": SEED, "max_tokens": MAX_TOKENS,
        "learning_rate": LEARNING_RATE, "steps": STEPS, "micro_batches_per_step": MICRO_BATCHES,
        "lora": {"rank": 8, "alpha": 16, "dropout": .05, "target_modules": ["q_proj", "v_proj"]},
    }
    if args.run:
        plan["review_record_sha256"] = verify_review(args.review_record)
        run(args.model_dir.resolve(), args.out.resolve(), rows, plan, args.resume)
    else:
        print(json.dumps(plan, indent=2))


if __name__ == "__main__":
    main()
