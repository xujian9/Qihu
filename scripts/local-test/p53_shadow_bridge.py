"""Compare verified T4 candidates with current rules without attaching the provider to FastAPI."""

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from queue import Empty, Full, Queue
from threading import Thread
from time import perf_counter
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from p51_shadow import (
    ROOT,
    CandidateUnavailable,
    InvalidTransportResponse,
    Shadow,
    dumps,
    invalid_number,
    pairs,
    read_json,
    rules,
    sha,
    summarize,
)

# isort: split
import p52_t4_inference as t4
from contract import labels, parse_output, score

MODES = ("base_nf4", "lora_nf4")
FIXTURE_SHA = hashlib.sha256(dumps(t4.fixtures()).encode()).hexdigest()
GENERATION = {"seed": 42, "do_sample": False, "max_new_tokens": t4.rt.CONFIG["max_new_tokens"],
              "context_tokens": t4.rt.CONFIG["max_sequence_length"], "thinking": False}
RULE_SOURCE = (
    "backend/app/agents/care_graph.py", "backend/app/rag/safety.py", "backend/app/rag/unified.py",
    "backend/app/services/companion_routing.py", "backend/app/services/companion_fallback.py",
    "backend/app/services/dialect_text.py", "training/p5_4b/rule_baseline.py",
)
BUNDLE_FILES = (
    "scripts/local-test/p51_shadow.py", "scripts/local-test/p53_shadow_bridge.py", "scripts/local-test/p52_t4_inference.py",
    "training/p5_4b/colab_runtime.py", "training/p5_4b/contract.py",
    "training/p5_4b/intent.schema.json", "training/p5_4b/qlora_config.json",
)


def comparison_rows():
    return [row | {"expected": sorted(labels(row["target"]))} for row in t4.fixtures()]


def export_bundle(path, archive=None):
    os.environ["LANGSMITH_TRACING"] = "false"
    snapshot = {"fixture_sha256": FIXTURE_SHA, "rule_sha256": {name: sha(ROOT / name) for name in RULE_SOURCE},
                "predictions": {row["id"]: rules(row) for row in comparison_rows()}}
    with ZipFile(path, "x", compression=ZIP_DEFLATED) as bundle:
        for name in BUNDLE_FILES:
            bundle.write(ROOT / name, name)
        bundle.writestr("p532-rules.json", dumps(snapshot))
        if archive is not None:
            with tempfile.TemporaryDirectory(prefix="qihu-p532-export-") as folder:
                provenance = t4.verify_archive(archive, Path(folder))
                bundle.writestr("p532-adapter/provenance.json", dumps(provenance))
                for name in t4.ADAPTER_FILES:
                    bundle.write(Path(folder) / name, "p532-adapter/" + name)


def verify_adapter_handoff(source):
    provenance = read_json(source / "provenance.json", limit=32768)
    expected = {
        "identity": t4.IDENTITY, "training_zip_sha256": t4.ARCHIVE_SHA, "model": t4.rt.CONFIG["model"],
        "revision": t4.rt.CONFIG["revision"], "weights": t4.rt.CONFIG["weights"],
        "adapter_files": {name: digest for name, (_, digest) in t4.ADAPTER_FILES.items()},
        "runtime_sha256": {Path(name).name: sha(ROOT / name) for name in BUNDLE_FILES if name.startswith("training/")},
    }
    if provenance != expected:
        raise ValueError("适配器交接清单、固定模型版本或运行模块不匹配")
    for name, (size, digest) in t4.ADAPTER_FILES.items():
        asset = source / name
        if asset.stat().st_size != size or sha(asset) != digest:
            raise ValueError("适配器交接文件不完整")
    return provenance


def load_rule_snapshot(path):
    snapshot = read_json(path, limit=32768)
    expected = {row["id"]: row["text"] for row in comparison_rows()}
    if (snapshot["fixture_sha256"] != FIXTURE_SHA or set(snapshot["rule_sha256"]) != set(RULE_SOURCE)
            or set(snapshot["predictions"]) != set(expected)
            or any(parse_output(dumps(snapshot["predictions"][key]), text) is None for key, text in expected.items())):
        raise ValueError("规则快照与固定开发样例不匹配")
    return snapshot


def verify_report(path, archive):
    report = read_json(path, limit=524288)
    rows = t4.fixtures()
    if (report["scope"] != "synthetic development comparison" or report["inference_completed"] is not True
            or report["fixtures"] != rows or report["fixture_sha256"] != FIXTURE_SHA):
        raise ValueError("T4 报告范围、样例内容或哈希不符")
    with tempfile.TemporaryDirectory(prefix="qihu-p53-verify-") as temporary:
        if t4.verify_archive(archive, Path(temporary)) != report["provenance"]:
            raise ValueError("T4 报告的模型或运行代码来源不符")
    env = report["environment"]
    if (env["gpu"] != "Tesla T4" or env["capability"] != [7, 5] or env["compute_dtype"] != "FP16"
            or env["quantization"] != "NF4 double quantization" or env["packages"] != t4.rt.CONFIG["packages"]):
        raise ValueError("T4 报告的设备或精度与实验设置不符")
    predictions = {}
    for mode in MODES:
        records = report[mode]["records"]
        if [record["id"] for record in records] != [row["id"] for row in rows]:
            raise ValueError(f"{mode} 样例顺序或覆盖不符")
        by_id = {}
        for record in records:
            latency = record["latency_ms"]
            if (type(latency) not in (float, int) or not math.isfinite(latency) or latency <= 0
                    or not isinstance(record["raw"], str) or len(record["raw"]) > 8000):
                raise ValueError(f"{mode} 原始输出或实测耗时无效")
            by_id[record["id"]] = {"raw": record["raw"], "latency_ms": latency}
        recomputed = t4.add_contract_diagnostics(score(rows, by_id), rows)
        if any(report[mode].get(key) != value for key, value in recomputed.items()):
            raise ValueError(f"{mode} 指标与逐条输出重算不一致")
        predictions[mode] = by_id
    return report, predictions


class T4Process:
    """Only a known synthetic case ID crosses the process boundary."""

    def __init__(self, command, mode):
        self.mode = mode
        self.measurement = {}
        environment = os.environ | {"PYTHONIOENCODING": "utf-8"}
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=environment,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.responses = Queue(maxsize=2)
        self.reader = Thread(target=self.receive, daemon=True)
        self.reader.start()

    def receive(self):
        try:
            for line in iter(lambda: self.process.stdout.readline(32769), ""):
                if len(line) > 32768 or not line.endswith("\n"):
                    self.responses.put_nowait(None)
                    return
                self.responses.put_nowait(line)
            self.responses.put_nowait("")
        except (OSError, UnicodeError, Full):
            self.stop()

    def read(self, timeout):
        try:
            line = self.responses.get(timeout=timeout)
        except Empty:
            self.stop()
            raise TimeoutError() from None
        if line == "":
            raise CandidateUnavailable()
        try:
            data = json.loads(line, object_pairs_hook=pairs, parse_constant=invalid_number)
            if not isinstance(data, dict):
                raise ValueError()
        except (TypeError, ValueError, RecursionError):
            self.stop()
            raise InvalidTransportResponse() from None
        return data

    def ready(self, timeout, *, verify_runtime=False):
        expected = {"status": "ready", "mode": self.mode, "fixture_sha256": FIXTURE_SHA, "identity": t4.IDENTITY}
        packet = self.read(timeout)
        evidence = packet.pop("evidence", None)
        if packet != expected:
            self.stop()
            raise CandidateUnavailable()
        if verify_runtime:
            core = evidence or {}
            provenance = core.get("provenance", {})
            environment = core.get("environment", {})
            if (provenance.get("revision") != t4.rt.CONFIG["revision"] or provenance.get("weights") != t4.rt.CONFIG["weights"]
                    or provenance.get("identity") != t4.IDENTITY or provenance.get("training_zip_sha256") != t4.ARCHIVE_SHA
                    or provenance.get("adapter_files") != {name: digest for name, (_, digest) in t4.ADAPTER_FILES.items()}
                    or core.get("generation") != GENERATION or core.get("pid") != self.process.pid
                    or environment.get("gpu") != "Tesla T4" or environment.get("capability") != [7, 5]
                    or environment.get("packages") != t4.rt.CONFIG["packages"]):
                self.stop()
                raise InvalidTransportResponse()
        self.verify_runtime = verify_runtime
        return evidence

    def __call__(self, row, timeout):
        self.measurement = {}
        if self.process.poll() is not None:
            raise CandidateUnavailable()
        try:
            request_id = uuid4().hex
            self.process.stdin.write(dumps({"request_id": request_id, "case_id": row["id"]}) + "\n")
            self.process.stdin.flush()
        except (OSError, ValueError):
            self.stop()
            raise CandidateUnavailable() from None
        data = self.read(timeout)
        if data.get("request_id") != request_id or not isinstance(data.get("raw"), str):
            self.stop()
            raise InvalidTransportResponse()
        if self.verify_runtime:
            values = data.get("measurement", {})
            if (data.get("case_id") != row["id"] or not isinstance(values, dict)
                    or any(type(values.get(key)) not in (int, float) or not math.isfinite(values[key]) or values[key] < 0
                           for key in ("model_ms", "gpu_peak_allocated_gib", "gpu_peak_reserved_gib",
                                       "process_peak_rss_gib", "output_tokens"))):
                self.stop()
                raise InvalidTransportResponse()
            self.measurement = values | {"worker_request_id": request_id,
                                         "candidate_sha256": hashlib.sha256(data["raw"].encode()).hexdigest()}
        return data["raw"]

    def stop(self):
        if self.process.poll() is None:
            try:
                self.process.terminate()
            except ProcessLookupError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.stop()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)
        self.reader.join(timeout=2)
        self.process.stdin.close()
        self.process.stdout.close()


def gpu_worker(archive, cache, mode, *, allow_download=False):
    import torch
    from peft import PeftModel
    from transformers import AutoTokenizer

    protocol = sys.stdout
    rows = {row["id"]: row for row in t4.fixtures()}
    with tempfile.TemporaryDirectory(prefix="qihu-p53-worker-") as temporary, redirect_stdout(sys.stderr):
        adapter_dir = archive if archive.is_dir() else Path(temporary)
        provenance = (verify_adapter_handoff(adapter_dir) if archive.is_dir()
                      else t4.verify_archive(archive, adapter_dir))
        environment = t4.gpu_preflight()
        snapshot = t4.rt.official_snapshot(cache, allow_download=allow_download)
        if sha(snapshot / "config.json") != t4.OFFICIAL_CONFIG_SHA:
            raise ValueError("官方基座配置哈希不符")
        tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True, trust_remote_code=False)
        if any(len(t4.rt.prompt_ids(tokenizer, row)) + t4.rt.CONFIG["max_new_tokens"]
               > t4.rt.CONFIG["max_sequence_length"] for row in rows.values()):
            raise ValueError("样例超出固定推理预算")
        started = perf_counter()
        torch.manual_seed(GENERATION["seed"])
        model = t4.rt.load_model(snapshot)
        if mode == "lora_nf4":
            model = PeftModel.from_pretrained(model, adapter_dir, is_trainable=False, local_files_only=True)
            status = model.get_model_status()
            if status.enabled is not True or status.active_adapters != ["default"] or status.trainable_params != 0:
                raise RuntimeError("正式适配器未启用")
        model.eval()
        evidence = {"provenance": provenance, "environment": environment, "generation": GENERATION, "pid": os.getpid(),
                    "active_adapter": "default" if mode == "lora_nf4" else None, "load_ms": (perf_counter() - started) * 1000}
        print(dumps({"status": "ready", "mode": mode, "fixture_sha256": FIXTURE_SHA, "identity": t4.IDENTITY,
                     "evidence": evidence}),
              file=protocol, flush=True)
        for line in iter(lambda: sys.stdin.readline(2049), ""):
            if len(line) > 2048 or not line.endswith("\n"):
                raise ValueError("影子请求过长或不完整")
            request = json.loads(line, object_pairs_hook=pairs, parse_constant=invalid_number)
            row = rows[request["case_id"]]
            torch.cuda.reset_peak_memory_stats()
            torch.cuda.synchronize()
            started = perf_counter()
            with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
                ids = torch.tensor([t4.rt.prompt_ids(tokenizer, row)], dtype=torch.long, device="cuda:0")
                generated = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), use_cache=True,
                                           max_new_tokens=GENERATION["max_new_tokens"], do_sample=False,
                                           temperature=None, top_k=None, top_p=None,
                                           pad_token_id=tokenizer.pad_token_id, eos_token_id=tokenizer.eos_token_id)
                tokens = generated[0][ids.shape[-1]:]
                raw = tokenizer.decode(tokens, skip_special_tokens=True).strip()
            torch.cuda.synchronize()
            measurement = t4.rt.resource_mark() | {"model_ms": (perf_counter() - started) * 1000,
                                                  "output_tokens": int(tokens.numel())}
            print(dumps({"request_id": request["request_id"], "case_id": row["id"], "raw": raw,
                         "measurement": measurement}), file=protocol, flush=True)


def compare(provider, timeout, *, archived=None, rule_predictions=None):
    records = []
    with Shadow(provider, timeout) as shadow:
        for row in comparison_rows():
            rule = rules(row) if rule_predictions is None else rule_predictions[row["id"]]
            record = shadow.submit(row, rule, uuid4().hex).result()
            if archived is not None:
                record["archived_t4_latency_ms"] = archived[row["id"]]["latency_ms"]
            if isinstance(provider, T4Process):
                record.update(provider.measurement)
            records.append(record)
    return {"summary": summarize(records), "rows": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    bundle = commands.add_parser("export-t4-bundle")
    bundle.add_argument("output", type=Path)
    bundle.add_argument("--archive", type=Path)
    replay = commands.add_parser("replay")
    replay.add_argument("report", type=Path)
    replay.add_argument("archive", type=Path)
    replay.add_argument("output", type=Path)
    for name in ("t4-live", "worker"):
        command = commands.add_parser(name)
        command.add_argument("archive", type=Path)
        command.add_argument("cache", type=Path)
        command.add_argument("--model-mode", choices=MODES, default="lora_nf4")
        command.add_argument("--allow-download", action="store_true")
        if name == "t4-live":
            command.add_argument("output", type=Path)
            command.add_argument("--rules", type=Path)
    args = parser.parse_args()
    if args.command == "export-t4-bundle":
        export_bundle(args.output, args.archive)
        return
    if args.command == "worker":
        gpu_worker(args.archive, args.cache, args.model_mode, allow_download=args.allow_download)
        return
    if args.output.exists():
        raise FileExistsError(args.output)
    os.environ["LANGSMITH_TRACING"] = "false"
    snapshot = load_rule_snapshot(args.rules) if getattr(args, "rules", None) else None
    evidence = {"mode": args.command, "fixture_sha256": FIXTURE_SHA,
                "rule_sha256": snapshot["rule_sha256"] if snapshot else {name: sha(ROOT / name) for name in RULE_SOURCE},
                "rule_snapshot_sha256": sha(args.rules) if snapshot else None,
                "bridge_sha256": sha(__file__)}
    if args.command == "replay":
        report, modes = verify_report(args.report, args.archive)
        evidence.update({"live_inference": False, "source_sha256": sha(args.report), "modes": {}})
        for mode, archive_rows in modes.items():
            result = compare(lambda row, _: archive_rows[row["id"]]["raw"], 12, archived=archive_rows)
            result["archived_t4_summary"] = {key: report[mode][key] for key in ("counts", "average_ms", "p95_ms")}
            evidence["modes"][mode] = result
    else:
        command = [sys.executable, __file__, "worker", str(args.archive), str(args.cache), "--model-mode", args.model_mode]
        if args.allow_download:
            command.append("--allow-download")
        try:
            with T4Process(command, args.model_mode) as provider:
                evidence["worker"] = provider.ready(180, verify_runtime=True)
                result = compare(provider, 15, rule_predictions=snapshot["predictions"] if snapshot else None)
                raw_received = {"ok", "invalid_json", "schema", "span_alignment", "duplicate_or_empty_span"}
                evidence.update({"live_inference": any(r["outcome"] in raw_received for r in result["rows"]),
                                 "startup": "ready", "modes": {args.model_mode: result}})
        except (CandidateUnavailable, InvalidTransportResponse, TimeoutError):
            evidence.update({"live_inference": False, "startup": "unavailable", "modes": {}})
    with args.output.open("x", encoding="utf-8") as handle:
        handle.write(dumps(evidence) + "\n")
    if args.command == "t4-live" and (not evidence["live_inference"] or any(
        row["outcome"] != "ok" for row in evidence["modes"][args.model_mode]["rows"]
    )):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
