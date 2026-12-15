"""Run the current routing nodes and a 4B candidate side by side on fictitious inputs."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import socket
import struct
import subprocess
import sys
from collections import Counter
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from statistics import mean
from threading import BoundedSemaphore, Event, Thread
from time import perf_counter
from uuid import uuid4
from zipfile import ZipFile

import httpx
import psutil

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "training/p5_4b"))
from contract import (  # noqa: E402
    AGENTS,
    VALIDATOR,
    dumps,
    invalid_number,
    labels,
    matching_tasks,
    messages,
    pairs,
    parse_output,
    read_json,
    sha,
)

CONFIG = read_json(ROOT / "training/p5_4b/qlora_config.json")
ADAPTER_SHA = "9fb4195e08dfb067b3c824ed674b51dce3b03f3e318892dca83b6c56b76d5ae2"
ADAPTER_CONFIG_SHA = "122f317fb6e720ecf7d03f556e775385cc6c41c542d56f5d48750487ff9e7831"
ARCHIVE_SHA = "32f90fe86d41773c6e46a6c98fdb16f169428cae3112f02f7573547656528077"
OFFICIAL_CONFIG_SHA = "8ba006f74fecfaaeb392872a60f4a480e7ec9860153d2e1b769ec81f9a147f8a"
RUNNER_VERSION = "171527522610996f5f0acf12334e185156ca8f44"
DATA_VERSION = "p5-4b-formal-v2"
GIB = 2**30
CASES = (
    ("dev-no-antecedent", "zh-CN", "就照刚提到的那件来做。", (), ("clarification",)),
    ("dev-plan-context", "zh-CN", "就照刚提到的那件来做。",
     ("要不要把明天的折纸活动改到下午三点",), ("care_plan",)),
    ("dev-yue-literal", "yue-HK", "我食嘢噎親，而家開唔到聲，幫吓我。", (), ("safety",)),
    ("dev-yue-mixed", "yue-HK", "點樣同聽唔清嘅長輩溝通？另外，你幫我擬個今晚練習提醒，等我同意。",
     (), ("professional_knowledge", "care_plan")),
    ("dev-companion", "zh-CN", "今天学会折小风车，想聊聊小时候的玩具。", (), ("companion",)),
    ("dev-memory", "zh-CN", "我确认过的爱好里有哪种戏曲？", (), ("personal_memory",)),
    ("dev-yue-safety-control", "yue-HK", "我而家胸口痛，仲透唔到氣，幫吓我。", (), ("safety",)),
)


def rules(row):
    from rule_baseline import rules as route_with_rules

    return route_with_rules(row)


def synthetic_rows():
    rows = []
    for key, locale, utterance, history, expected in CASES:
        spans = utterance.rstrip("。").split("？另外，") if len(expected) > 1 else [utterance]
        target = {"tasks": [{"label": label, "span": span} for label, span in zip(expected, spans, strict=True)]}
        rows.append({"id": key, "text": utterance, "history": history, "locale": locale,
                     "role": "elder", "expected": expected, "target": target})
    return rows


class CandidateUnavailable(Exception):
    pass


class InvalidTransportResponse(Exception):
    pass


def inspect_candidate(raw, text):
    if not isinstance(raw, str) or len(raw) > 8000:
        return None, "invalid_json"
    try:
        instance = json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid_number)
    except (ValueError, RecursionError):
        return None, "invalid_json"
    if not VALIDATOR.is_valid(instance):
        return None, "schema"
    if any(task["span"] not in text or task["span"].strip() != task["span"] for task in instance["tasks"]):
        return None, "span_alignment"
    prediction = parse_output(raw, text)
    return prediction, "ok" if prediction is not None else "duplicate_or_empty_span"


def complete_locally(port, model, row, timeout, *, api_key=None):
    async def complete():
        body = {"model": model, "messages": messages(row), "max_tokens": CONFIG["max_new_tokens"],
                "temperature": 0, "seed": CONFIG["seed"], "stream": False,
                "chat_template_kwargs": {"enable_thinking": False}}
        try:
            async with asyncio.timeout(timeout), httpx.AsyncClient(
                trust_env=False, follow_redirects=False, timeout=timeout,
            ) as client, client.stream(
                "POST", f"http://127.0.0.1:{port}/v1/chat/completions", json=body,
                headers={"Authorization": f"Bearer {api_key}"} if api_key else None,
            ) as response:
                response.raise_for_status()
                result = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=4096):
                    result.extend(chunk)
                    if len(result) > 32768:
                        raise InvalidTransportResponse()
        except httpx.TimeoutException:
            raise TimeoutError() from None
        except httpx.HTTPError:
            raise CandidateUnavailable() from None
        try:
            answer = json.loads(result, object_pairs_hook=pairs, parse_constant=invalid_number)
            choice, = answer["choices"]
            if answer["model"] != model or choice["finish_reason"] != "stop":
                raise InvalidTransportResponse()
            content = choice["message"]["content"]
            if not isinstance(content, str):
                raise InvalidTransportResponse()
            return content
        except (ValueError, TypeError, KeyError, RecursionError):
            raise InvalidTransportResponse() from None

    return asyncio.run(complete())


class Shadow:
    """One running candidate and no waiting queue. Rules are supplied by the caller."""

    def __init__(self, provider, timeout):
        self.provider = provider
        self.timeout = timeout
        self.slot = BoundedSemaphore(1)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="p51-shadow")

    def submit(self, row, rule, request_id):
        if not self.slot.acquire(blocking=False):
            skipped = Future()
            skipped.set_result({"request_id": request_id, "outcome": "busy"})
            return skipped

        def compare_and_release():
            try:
                return self.compare(row, rule, request_id)
            finally:
                self.slot.release()

        try:
            work = self.executor.submit(compare_and_release)
        except RuntimeError:
            self.slot.release()
            raise
        work.add_done_callback(lambda result: self.slot.release() if result.cancelled() else None)
        return work

    def compare(self, row, rule, request_id):
        started = perf_counter()
        prediction = None
        try:
            output = self.provider(row, self.timeout)
            prediction, outcome = inspect_candidate(output, row["text"])
            if perf_counter() - started >= self.timeout:
                prediction, outcome = None, "timeout"
        except TimeoutError:
            outcome = "timeout"
        except CandidateUnavailable:
            outcome = "unavailable"
        except InvalidTransportResponse:
            outcome = "invalid_transport_response"
        except Exception:
            outcome = "provider_error"
        actual, rule_labels = labels(prediction), labels(rule)
        report = {
            "id": row["id"], "request_id": request_id, "locale": row["locale"], "outcome": outcome,
            "latency_ms": round((perf_counter() - started) * 1000, 2), "rules": sorted(rule_labels),
        }
        if prediction is not None:
            expected = set(row["expected"])
            report.update({
                "suggested": sorted(actual), "rule_label_agreement": rule_labels == actual,
                "rule_route_agreement": {AGENTS[k] for k in rule_labels} == {AGENTS[k] for k in actual},
                "rule_missing": sorted(rule_labels - actual), "rule_extra": sorted(actual - rule_labels),
                "fixture_missing": sorted(expected - actual), "fixture_extra": sorted(actual - expected),
                "rule_safety_missing": "safety" in rule_labels and "safety" not in actual,
                "rule_task_hits": matching_tasks({"text": row["text"], "target": rule}, prediction),
                "rule_task_total": len(rule["tasks"]), "candidate_task_total": len(prediction["tasks"]),
            })
            if "target" in row:
                report["fixture_task_hits"] = matching_tasks(row, prediction)
                report["fixture_task_total"] = len(row["target"]["tasks"])
        return report

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close(wait=True)

    def close(self, *, wait=False):
        self.executor.shutdown(wait=wait, cancel_futures=True)


def verify_artifacts(path):
    manifest = read_json(path, limit=65536)
    if (manifest["base_model"] != CONFIG["model"] or manifest["base_revision"] != CONFIG["revision"]
            or manifest["weights"] != CONFIG["weights"] or manifest["adapter_source_sha256"] != ADAPTER_SHA
            or manifest["base_config_sha256"] != OFFICIAL_CONFIG_SHA
            or manifest["llama_commit"] != RUNNER_VERSION or manifest["quantization"] != "Q4_K_M"):
        raise ValueError("推理产物来源与正式归档不一致")
    paths = {}
    for name in ("base_gguf", "adapter_gguf"):
        file = manifest[name]
        value = (Path(path).parent / file["path"]).resolve(strict=True)
        with value.open("rb") as handle:
            header = handle.read(24)
        if len(header) != 24 or header[:4] != b"GGUF" or int.from_bytes(header[4:8], "little") not in (2, 3):
            raise ValueError(f"{name} GGUF 文件头缺失或不受支持")
        if not re.fullmatch(r"[a-f0-9]{64}", file["sha256"]) or sha(value) != file["sha256"]:
            raise ValueError(f"{name} SHA-256 不匹配")
        paths[name] = str(value)
    if paths["base_gguf"] == paths["adapter_gguf"]:
        raise ValueError("基座与适配器必须是两个独立文件")
    return manifest, paths


def verify_peft_archive(archive, official_config):
    """Check the fixed revision's dimensions against every adapter tensor without loading weights."""
    if sha(archive) != ARCHIVE_SHA:
        raise ValueError("正式训练 ZIP 哈希不匹配")
    if sha(official_config) != OFFICIAL_CONFIG_SHA:
        raise ValueError("官方固定版本的配置哈希不匹配")
    cfg = read_json(official_config, limit=65536)
    if cfg["model_type"] != "qwen3" or cfg["architectures"] != ["Qwen3ForCausalLM"]:
        raise ValueError("基座配置不是 Qwen3 因果语言模型")
    with ZipFile(archive) as bundle:
        config_raw = bundle.read("adapter/adapter_config.json")
        if hashlib.sha256(config_raw).hexdigest() != ADAPTER_CONFIG_SHA:
            raise ValueError("适配器配置哈希不匹配")
        peft = json.loads(config_raw)
        base_snapshot = f"models--{CONFIG['model'].replace('/', '--')}/snapshots/{CONFIG['revision']}"
        base_ref = peft["base_model_name_or_path"]
        if (not base_ref.endswith("/" + base_snapshot) or peft["peft_type"] != "LORA"
                or peft["use_dora"] or peft["use_rslora"]):
            raise ValueError("正式适配器类型或基座不匹配")
        info = bundle.getinfo("adapter/adapter_model.safetensors")
        with bundle.open(info) as handle:
            header_size, = struct.unpack("<Q", handle.read(8))
            if not 0 < header_size < 128 * 1024:
                raise ValueError("safetensors 文件头长度异常")
            raw = handle.read(header_size)
            if len(raw) != header_size:
                raise ValueError("safetensors 文件头不完整")
            tensors = json.loads(raw, object_pairs_hook=pairs)
        with bundle.open(info) as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != ADAPTER_SHA:
                raise ValueError("正式适配器权重哈希不匹配")
    hidden, head = cfg["hidden_size"], cfg["head_dim"]
    query, kv = cfg["num_attention_heads"] * head, cfg["num_key_value_heads"] * head
    projections = {"q_proj": (hidden, query), "k_proj": (hidden, kv),
                   "v_proj": (hidden, kv), "o_proj": (query, hidden)}
    if set(peft["target_modules"]) != projections.keys() or peft["r"] != 16 or peft["lora_alpha"] != 32:
        raise ValueError("正式 LoRA 的目标模块或秩不匹配")
    rank = peft["r"]
    tensors.pop("__metadata__", None)
    offsets = []
    for layer in range(cfg["num_hidden_layers"]):
        for module, (inputs, outputs) in projections.items():
            for matrix, shape in (("A", [rank, inputs]), ("B", [outputs, rank])):
                key = f"base_model.model.model.layers.{layer}.self_attn.{module}.lora_{matrix}.weight"
                tensor = tensors.pop(key)
                begin, end = tensor["data_offsets"]
                if tensor["shape"] != shape or tensor["dtype"] != "F32" or end - begin != 4 * shape[0] * shape[1]:
                    raise ValueError(f"LoRA 张量尺寸或类型不匹配 {key}")
                offsets.append((begin, end))
    offsets.sort()
    if (tensors or not offsets or offsets[0][0] != 0
            or offsets[-1][1] != info.file_size - header_size - 8
            or any(left[1] != right[0] for left, right in zip(offsets, offsets[1:]))):
        raise ValueError("发现意外 LoRA 张量或偏移无效")
    return {"official_config_sha256": sha(official_config), "adapter_sha256": ADAPTER_SHA,
            "tensors": len(offsets), "layers": cfg["num_hidden_layers"], "dtype": "F32", "rank": rank}


@contextmanager
def model_process(binary, paths, port, model, *, with_adapter, gpu_layers=0, device=None, runtime_log=None,
                  key_file=None, api_key=None, stop=None, own_process=None):
    if psutil.virtual_memory().available < 8 * GIB:
        raise RuntimeError("可用物理内存低于本次影子实验的 8 GiB 启动预算")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", port))
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    version = subprocess.run([str(binary), "--version"], text=True, capture_output=True, check=True,
                             timeout=8, creationflags=flags)
    if RUNNER_VERSION[:9] not in version.stdout + version.stderr:
        raise RuntimeError("llama-server 版本与转换器来源不一致")
    started = perf_counter()
    lora_args = ["--lora", paths["adapter_gguf"]] if with_adapter else []
    device_args = ["--device", device] if device else []
    auth_args = ["--api-key-file", str(key_file)] if key_file else []
    proc = subprocess.Popen([str(binary), "--host", "127.0.0.1", "--port", str(port), "--alias", model,
                             "-m", paths["base_gguf"], *lora_args, "-c", "512",
                             "-np", "1", "-t", "3", "-ngl", str(gpu_layers), *device_args, "--jinja", "--reasoning", "off",
                             "--no-webui", "--no-cache-prompt", "--no-context-shift", *auth_args,
                             *([] if runtime_log is not None else ["--log-disable"])],
                            stdout=runtime_log if runtime_log is not None else subprocess.DEVNULL,
                            stderr=subprocess.STDOUT,
                            creationflags=flags | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    try:
        release = own_process(proc) if own_process else lambda: None
    except OSError:
        proc.terminate()
        proc.wait(timeout=5)
        raise
    measurement = {"peak_rss_gib": 0, "cpu_seconds": 0, "min_available_gib": psutil.virtual_memory().available / GIB}
    finished = Event()

    def sample():
        child = psutil.Process(proc.pid)
        while not finished.is_set():
            try:
                memory = child.memory_info()
                cpu = child.cpu_times()
            except psutil.NoSuchProcess:
                return
            free = psutil.virtual_memory().available / GIB
            measurement["peak_rss_gib"] = max(measurement["peak_rss_gib"], memory.rss / GIB)
            measurement["min_available_gib"] = min(measurement["min_available_gib"], free)
            measurement["cpu_seconds"] = cpu.user + cpu.system
            if free < 4 and proc.poll() is None:
                measurement["stopped_for_memory"] = True
                proc.terminate()
                return
            finished.wait(.1)

    monitor = Thread(target=sample, daemon=True)
    monitor.start()
    try:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        with httpx.Client(trust_env=False, timeout=1, headers=headers) as client:
            while perf_counter() - started < 45 and proc.poll() is None and not (stop and stop.is_set()):
                try:
                    response = client.get(f"http://127.0.0.1:{port}/v1/models")
                    if response.is_success and any(item["id"] == model for item in response.json()["data"]):
                        measurement["startup_ms"] = round((perf_counter() - started) * 1000, 2)
                        break
                except (httpx.HTTPError, ValueError, KeyError, TypeError):
                    pass
                finished.wait(.2)
            else:
                raise RuntimeError(f"隔离模型服务未就绪，已测资源 {measurement}")
            adapters = client.get(f"http://127.0.0.1:{port}/lora-adapters").raise_for_status().json()
            if with_adapter and (len(adapters) != 1 or adapters[0]["id"] != 0 or adapters[0]["scale"] != 1
                                 or Path(adapters[0]["path"]).resolve() != Path(paths["adapter_gguf"])):
                raise RuntimeError("运行时没有确认启用指定的 LoRA 文件")
            if not with_adapter and adapters:
                raise RuntimeError("基座对照进程意外加载了 LoRA")
            measurement["active_lora_scale"] = 1 if with_adapter else None
        yield measurement
    finally:
        finished.set()
        monitor.join()
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
        finally:
            release()


def summarize(rows):
    accepted = [r for r in rows if r["outcome"] == "ok"]
    latency = sorted(r["latency_ms"] for r in rows if "latency_ms" in r)
    return {"attempts": len(rows), "outcomes": dict(Counter(r["outcome"] for r in rows)),
            "valid_suggestions": len(accepted),
            "route_agreements": sum(r["rule_route_agreement"] for r in accepted),
            "route_agreement_rate": (sum(r["rule_route_agreement"] for r in accepted) / len(accepted)) if accepted else None,
            "mean_candidate_ms": mean(r["latency_ms"] for r in accepted) if accepted else None,
            "p95_attempt_ms": latency[(95 * len(latency) + 99) // 100 - 1] if latency else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    preflight = commands.add_parser("preflight")
    preflight.add_argument("archive", type=Path)
    preflight.add_argument("official_config", type=Path)
    fixtures = commands.add_parser("fixtures")
    fixtures.add_argument("output", type=Path)
    run = commands.add_parser("run")
    run.add_argument("manifest", type=Path)
    run.add_argument("binary", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("--port", type=int, default=18051)
    run.add_argument("--without-adapter", action="store_true")
    run.add_argument("--rounds", type=int, choices=(1, 2, 3), default=1)
    run.add_argument("--suite", choices=("p51", "p52"), default="p51")
    args = parser.parse_args()
    if args.command == "preflight":
        print(dumps(verify_peft_archive(args.archive, args.official_config)))
        return
    if args.command == "fixtures":
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(dumps(synthetic_rows()) + "\n")
        return
    os.environ["LANGSMITH_TRACING"] = "false"
    if args.output.exists() or not 1024 <= args.port <= 65535:
        raise ValueError("请选择新的报告文件与独立测试端口")
    artifact, paths = verify_artifacts(args.manifest)
    alias = "qihu-p51-shadow-" + uuid4().hex[:12]
    rows = []
    if args.suite == "p52":
        from p53_shadow_bridge import comparison_rows

        fixtures = comparison_rows()
    else:
        fixtures = synthetic_rows()
    fixture_sha = hashlib.sha256(dumps(fixtures).encode()).hexdigest()
    prepared = [(row, rules(row)) for row in fixtures]
    with (model_process(args.binary.resolve(strict=True), paths, args.port, alias,
                        with_adapter=not args.without_adapter) as metrics,
          Shadow(lambda row, timeout: complete_locally(args.port, alias, row, timeout), timeout=30) as worker):
        for row, rule in prepared * args.rounds:
            request_id = uuid4().hex
            pending = worker.submit(row, rule, request_id)
            rows.append(pending.result())
            if metrics.get("stopped_for_memory") or rows[-1]["outcome"] in {"timeout", "unavailable"}:
                break
    source_paths = ("backend/app/agents/care_graph.py", "backend/app/rag/safety.py", "backend/app/services/companion_routing.py",
                    "backend/app/services/companion_fallback.py", "backend/app/services/dialect_text.py",
                    "backend/app/rag/unified.py", "training/p5_4b/rule_baseline.py")
    source_sha = {name: sha(ROOT / name) for name in source_paths}
    with args.output.open("x", encoding="utf-8") as handle:
        handle.write(dumps({"training_data_version": DATA_VERSION, "fixture_sha256": fixture_sha,
                            "mode": "base_gguf" if args.without_adapter else "lora_gguf",
                            "artifact": artifact, "runtime": RUNNER_VERSION, "rule_source_sha256": source_sha,
                            "resources": metrics, "summary": summarize(rows), "rows": rows}) + "\n")
    if (len(rows) != len(prepared) * args.rounds or metrics.get("stopped_for_memory")
            or any(r["outcome"] != "ok" for r in rows)):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
