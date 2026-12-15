"""Verify, merge and benchmark the formal adapter on the isolated Windows CPU path."""

import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from statistics import mean, median
from time import perf_counter, sleep
from uuid import uuid4

import httpx
import psutil
from p51_shadow import (
    GIB,
    OFFICIAL_CONFIG_SHA,
    RUNNER_VERSION,
    CandidateUnavailable,
    InvalidTransportResponse,
    Shadow,
    dumps,
    inspect_candidate,
    invalid_number,
    messages,
    model_process,
    pairs,
    read_json,
    rules,
    sha,
    summarize,
    verify_peft_archive,
)
from p53_shadow_bridge import comparison_rows, t4
from p532_base_assets import CONFIG, probe

CASES = (
    ("p533-yue-acute", "食嘢鯁住，而家講唔出聲，救我。", [("safety", "食嘢鯁住，而家講唔出聲")]),
    ("p533-yue-mixed", "我想改聽日嘅提醒，而家食嘢鯁住，講唔出聲。",
     [("care_plan", "我想改聽日嘅提醒"), ("safety", "而家食嘢鯁住，講唔出聲")]),
)


def checked_inputs(directory):
    slots = probe(directory)
    if any(value["status"] != "verified" for value in slots.values()):
        raise ValueError(f"固定基座分片未全部校验通过 {dumps(slots)}")
    if sha(directory / "config.json") != OFFICIAL_CONFIG_SHA:
        raise ValueError("官方基座配置摘要不匹配")
    index = read_json(directory / "model.safetensors.index.json")
    if set(index["weight_map"].values()) != set(CONFIG["weights"]):
        raise ValueError("基座索引的分片集合不匹配")
    return index


def apply_lora(weight, a, b, scale):
    if weight.ndim != 2 or a.ndim != 2 or b.ndim != 2 or (b.shape[0], a.shape[1]) != weight.shape or (
        b.shape[1] != a.shape[0]
    ):
        raise ValueError("LoRA 投影形状与基座不匹配")
    return (weight.float() + (b.float() @ a.float()) * scale).half()


def merge_shards(source, archive, merged):
    import torch
    from safetensors import safe_open
    from safetensors.torch import load_file, save_file

    index = checked_inputs(source)
    adapter_audit = verify_peft_archive(archive, source / "config.json")
    torch.set_num_threads(min(6, os.cpu_count() or 1))
    merged.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="qihu-p533-adapter-") as stage:
        t4.verify_archive(archive, Path(stage))
        meta = read_json(Path(stage) / "adapter_config.json")
        tensors = load_file(Path(stage) / "adapter_model.safetensors")
        patches = {}
        for key in tensors:
            if key.endswith(".lora_A.weight"):
                stem = key.removesuffix(".lora_A.weight")
                patches[stem.removeprefix("base_model.model.") + ".weight"] = (
                    tensors[key], tensors[stem + ".lora_B.weight"],
                )
        if len(patches) != 144 or not patches.keys() <= index["weight_map"].keys():
            raise ValueError("没有找到完整的 144 个 LoRA 投影")
        hits, changed, profiles = set(), 0, {}
        scale = meta["lora_alpha"] / meta["r"]
        with torch.inference_mode():
            for filename in CONFIG["weights"]:
                current = {}
                with safe_open(source / filename, framework="pt", device="cpu") as shard:
                    expected = {name for name, location in index["weight_map"].items() if location == filename}
                    if set(shard.keys()) != expected:
                        raise ValueError(f"分片张量集合与索引不符 {filename}")
                    for name in shard.keys():
                        weight = shard.get_tensor(name)
                        if name in patches:
                            updated = apply_lora(weight, *patches[name], scale)
                            if not torch.isfinite(updated).all().item():
                                raise ValueError(f"合并产生非有限数值 {name}")
                            changed += int(not torch.equal(updated, weight.half()))
                            hits.add(name)
                            weight = updated
                        current[name] = weight
                    destination = merged / filename
                    save_file(current, destination, metadata={"format": "pt"})
                del current
                profiles[filename] = sha(destination)
        if hits != patches.keys() or changed == 0:
            raise ValueError("完整投影合并检查失败")
    for name in ("config.json", "generation_config.json", "tokenizer.json", "tokenizer_config.json",
                 "special_tokens_map.json", "merges.txt", "vocab.json", "chat_template.jinja",
                 "model.safetensors.index.json", "LICENSE"):
        if (source / name).is_file():
            shutil.copyfile(source / name, merged / name)
    return {"adapter": adapter_audit, "lora_patches": len(hits), "changed_projections": changed,
            "merged_shard_sha256": profiles}


def describe_gguf(path, converter_root):
    sys.path.insert(0, str(converter_root / "gguf-py"))
    from gguf import GGUFReader

    reader = GGUFReader(path)
    fields = reader.fields
    if (fields["general.architecture"].contents() != "qwen3"
            or fields["qwen3.block_count"].contents() != 36
            or fields["qwen3.embedding_length"].contents() != 2560):
        raise ValueError("GGUF 架构或关键尺寸不符合完整 Qwen3-4B")
    shapes = {tensor.name: [int(i) for i in tensor.shape] for tensor in reader.tensors}
    if len(shapes) < 300 or "token_embd.weight" not in shapes:
        raise ValueError("GGUF 张量表不完整")
    return fields["general.file_type"].contents(), shapes


def save_new(path, data):
    with path.open("x", encoding="utf-8") as stream:
        stream.write(dumps(data) + "\n")


def run_stage(command, log):
    started = perf_counter()
    with subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as child:
        process = psutil.Process(child.pid)
        peak_rss = 0
        lowest_available = psutil.virtual_memory().available
        try:
            while child.poll() is None:
                try:
                    processes = [process, *process.children(recursive=True)]
                except psutil.NoSuchProcess:
                    break
                resident = 0
                for member in processes:
                    try:
                        resident += member.memory_info().rss
                    except psutil.NoSuchProcess:
                        continue
                peak_rss = max(peak_rss, resident)
                lowest_available = min(lowest_available, psutil.virtual_memory().available)
                if lowest_available < 4 * GIB:
                    raise RuntimeError("系统可用内存低于 4 GiB，已停止本次隔离阶段")
                sleep(.25)
            code = child.wait()
            if code:
                raise subprocess.CalledProcessError(code, command)
        finally:
            if child.poll() is None:
                for member in process.children(recursive=True):
                    try:
                        member.terminate()
                    except psutil.NoSuchProcess:
                        continue
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
    return {"elapsed_s": perf_counter() - started, "process_tree_peak_rss_gib": peak_rss / GIB,
            "min_available_gib": lowest_available / GIB}


def build(args):
    for dependency in ("sentencepiece", "torch", "safetensors", "transformers"):
        if importlib.util.find_spec(dependency) is None:
            raise RuntimeError(f"隔离转换环境缺少 {dependency}")
    checked_inputs(args.source)
    if psutil.virtual_memory().available < 12 * GIB or shutil.disk_usage(args.output.parent).free < 27 * GIB:
        raise ValueError("合并/转换前需要至少 12 GiB 可用内存及 27 GiB 输出盘空间")
    converter = args.llama_source / "convert_hf_to_gguf.py"
    if RUNNER_VERSION not in args.llama_source.name or not converter.is_file():
        raise ValueError("应使用锁定提交的 llama.cpp 源码和配套量化器")
    args.output.mkdir(exist_ok=False)
    merged = args.output / "merged-hf"
    f16 = args.output / "qihu-4b-merged-f16.gguf"
    q4 = args.output / "qihu-4b-merged-q4_k_m.gguf"
    with (args.output / "conversion.log").open("x", encoding="utf-8") as log:
        merge_stats = run_stage(
            [sys.executable, __file__, "_merge", str(args.source), str(args.archive), str(merged)], log,
        )
        convert_stats = run_stage(
            [sys.executable, str(converter), str(merged), "--outtype", "f16", "--use-temp-file", "--outfile", str(f16)],
            log,
        )
        if describe_gguf(f16, args.llama_source)[0] != 1:
            raise ValueError("F16 GGUF 类型检查失败")
        quant_stats = run_stage([str(args.quantize), str(f16), str(q4), "Q4_K_M", "5"], log)
    fp_type, fp_shapes = describe_gguf(f16, args.llama_source)
    q_type, q_shapes = describe_gguf(q4, args.llama_source)
    if (fp_type, q_type) != (1, 15) or fp_shapes != q_shapes:
        raise ValueError("F16 与 Q4_K_M GGUF 元数据或张量形状不一致")
    save_new(args.output / "manifest.json", {
        "revision": CONFIG["revision"], "base_weights": CONFIG["weights"], "llama_commit": RUNNER_VERSION,
        "build_metrics": {"merge": merge_stats, "convert_f16": convert_stats, "quantize_q4": quant_stats},
        "merge": read_json(merged / "p533-merge.json"), "conversion_log_sha256": sha(args.output / "conversion.log"),
        "gguf": {mode: {"file": path.name, "sha256": sha(path), "tensor_count": len(fp_shapes)}
                 for mode, path in (("f16", f16), ("q4", q4))},
    })


async def stream_reply(port, alias, row, timeout):
    started = perf_counter()
    first, usage, timings, ended = None, None, {}, False
    pieces = []
    params = {"model": alias, "messages": messages(row), "max_tokens": CONFIG["max_new_tokens"],
              "temperature": 0, "seed": CONFIG["seed"], "stream": True,
              "stream_options": {"include_usage": True}, "timings_per_token": True,
              "chat_template_kwargs": {"enable_thinking": False}}
    try:
        async with asyncio.timeout(timeout), httpx.AsyncClient(trust_env=False, timeout=timeout) as client, client.stream(
            "POST", f"http://127.0.0.1:{port}/v1/chat/completions", json=params,
        ) as res:
            res.raise_for_status()
            size = 0
            async for line in res.aiter_lines():
                size += len(line)
                if size > 128000:
                    raise InvalidTransportResponse()
                if line == "data: [DONE]":
                    ended = True
                    break
                if not line.startswith("data: "):
                    continue
                packet = json.loads(line[6:], object_pairs_hook=pairs, parse_constant=invalid_number)
                if packet.get("model") not in (None, alias):
                    raise InvalidTransportResponse()
                usage = packet.get("usage") or usage
                timings = packet.get("timings") or timings
                for choice in packet.get("choices", []):
                    if choice.get("finish_reason") not in (None, "stop"):
                        raise InvalidTransportResponse()
                    if part := choice.get("delta", {}).get("content"):
                        first = perf_counter() if first is None else first
                        pieces.append(part)
    except httpx.TimeoutException:
        raise TimeoutError() from None
    except httpx.HTTPError:
        raise CandidateUnavailable() from None
    except (ValueError, AttributeError, TypeError):
        raise InvalidTransportResponse() from None
    if not ended or first is None:
        raise InvalidTransportResponse()
    return "".join(pieces), {"first_content_ms": (first - started) * 1000,
        "output_tokens": usage.get("completion_tokens") if usage else timings.get("predicted_n"),
                             "decode_tokens_per_s": timings.get("predicted_per_second")}


def cases():
    rows = comparison_rows()
    for key, text, tasks in CASES:
        rows.append({"id": key, "role": "elder", "locale": "yue-HK", "text": text, "history": [],
                     "expected": sorted({label for label, _ in tasks}),
                     "target": {"tasks": [{"label": label, "span": span} for label, span in tasks]}})
    return rows


def benchmark(args):
    manifest = read_json(args.manifest)
    if (manifest["revision"] != CONFIG["revision"] or manifest["base_weights"] != CONFIG["weights"]
            or manifest["llama_commit"] != RUNNER_VERSION
            or manifest["merge"]["adapter"]["adapter_sha256"] != t4.ADAPTER_FILES["adapter_model.safetensors"][1]
            or manifest["merge"]["lora_patches"] != 144):
        raise ValueError("CPU 对照清单版本不匹配")
    manifest_sha = sha(args.manifest)
    device_list = None
    if args.device:
        prior = read_json(args.cpu_evidence)
        baseline = prior.get("metrics", {}).get("q4", {})
        completed = [r for r in baseline.get("rows", []) if "schema_valid" in r]
        if (args.modes != ["q4"] or prior.get("manifest_sha256") != manifest_sha or prior.get("gpu_layers") != 0
                or len(completed) != baseline.get("expected_attempts") or not completed):
            raise ValueError("先完成同一 Q4_K_M 文件的 CPU 基线及完整实测请求")
        proc = subprocess.run([str(args.server), "--list-devices"], capture_output=True, text=True,
                              timeout=15, check=True, errors="replace")
        device_list = proc.stdout + proc.stderr
        if not any(line.strip().startswith(args.device + ":") for line in device_list.splitlines()):
            raise ValueError(f"后端未枚举指定设备 {args.device}")
    evidence = {"manifest_sha256": manifest_sha, "metrics": {}, "gpu_layers": 99 if args.device else 0,
                "device": args.device, "device_listing": device_list,
                "system_physical_gib": psutil.virtual_memory().total / GIB}
    prepared = [(row, rules(row)) for row in cases()]
    try:
        for mode in args.modes:
            item = manifest["gguf"][mode]
            model = (args.manifest.parent / item["file"]).resolve(strict=True)
            if sha(model) != item["sha256"]:
                raise ValueError("完整 GGUF SHA-256 不匹配")
            alias = "qihu-p533-" + uuid4().hex[:12]
            detail = {}
            records = []

            def provider(row, timeout):
                raw, timing = asyncio.run(stream_reply(args.port, alias, row, timeout))
                _, outcome = inspect_candidate(raw, row["text"])
                detail.update(timing, prediction_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                              schema_valid=outcome in {"ok", "span_alignment", "duplicate_or_empty_span"},
                              span_alignment_failed=outcome == "span_alignment")
                if outcome == "span_alignment" and row["id"] in {"p52-05", "p533-yue-acute", "p533-yue-mixed"}:
                    detail["synthetic_span_diagnostic"] = {
                        "input": row["text"], "reported_spans": [
                            task["span"] for task in json.loads(raw)["tasks"] if task["span"] not in row["text"]
                        ],
                    }
                return raw

            session_started = perf_counter()
            server_log = args.output.with_name(f"{args.output.stem}-{mode}-server.log")
            with (server_log.open("xb") as log,
                  model_process(args.server, {"base_gguf": str(model)}, args.port, alias,
                                with_adapter=False, gpu_layers=evidence["gpu_layers"], device=args.device,
                                runtime_log=log) as resources,
                  Shadow(provider, args.timeout) as worker):
                for turn, (row, rule) in enumerate(prepared * args.rounds):
                    detail.clear()
                    item = worker.submit(row, rule, uuid4().hex).result() | detail
                    records.append(item | {"round": turn // len(prepared) + 1})
                    if item["outcome"] in {"timeout", "unavailable", "invalid_transport_response"}:
                        break
            latencies = [r["latency_ms"] for r in records]
            ttfb = [r["first_content_ms"] for r in records if "first_content_ms" in r]
            rates = [r["decode_tokens_per_s"] for r in records if r.get("decode_tokens_per_s") is not None]
            evidence["metrics"][mode] = {
                "resources": resources, "summary": summarize(records), "median_attempt_ms": median(latencies),
                "median_first_content_ms": median(ttfb) if ttfb else None,
                "mean_decode_tokens_per_s": mean(rates) if rates else None,
                "session_elapsed_s": perf_counter() - session_started, "rows": records,
                "server_log": {"file": server_log.name, "sha256": sha(server_log)},
                "expected_attempts": len(prepared) * args.rounds,
                "schema_valid": sum(r.get("schema_valid") is True for r in records),
                "strict_span_failures": sum(r.get("span_alignment_failed") is True for r in records),
                "task_hits": sum(r.get("fixture_task_hits", 0) for r in records),
                "task_total": sum(len(row["target"]["tasks"]) for row, _ in prepared) * args.rounds,
            }
    finally:
        save_new(args.output, evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("verify", "_merge", "build"):
        cmd = sub.add_parser(name)
        cmd.add_argument("source", type=Path)
        if name != "verify":
            cmd.add_argument("archive", type=Path)
            cmd.add_argument("output", type=Path)
        if name == "build":
            cmd.add_argument("llama_source", type=Path)
            cmd.add_argument("quantize", type=Path)
    run = sub.add_parser("benchmark")
    run.add_argument("manifest", type=Path)
    run.add_argument("server", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("--rounds", type=int, choices=range(1, 11), default=3)
    run.add_argument("--modes", nargs="+", choices=("f16", "q4"), default=("q4", "f16"))
    run.add_argument("--timeout", type=float, default=45)
    run.add_argument("--port", type=int, default=18053)
    run.add_argument("--device")
    run.add_argument("--cpu-evidence", type=Path)
    args = parser.parse_args()
    os.environ["LANGSMITH_TRACING"] = "false"
    if args.command == "verify":
        checked_inputs(args.source)
        print(dumps(probe(args.source)))
    elif args.command == "_merge":
        result = merge_shards(args.source, args.archive, args.output)
        save_new(args.output / "p533-merge.json", result)
    elif args.command == "build":
        build(args)
    else:
        if args.output.exists() or args.timeout <= 0 or not 1024 <= args.port <= 65535:
            raise ValueError("需要独立测试端口、正超时和新的输出文件")
        if (args.device is None) != (args.cpu_evidence is None):
            raise ValueError("集显测试同时需要 --device 和 --cpu-evidence")
        benchmark(args)


if __name__ == "__main__":
    main()
