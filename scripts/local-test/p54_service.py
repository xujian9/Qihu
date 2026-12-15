"""Managed Qwen3-4B shadow process for the Windows local stack."""
import logging
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter

import httpx
from pydantic import BaseModel, ConfigDict, Field

from p51_shadow import (
    ADAPTER_SHA, CONFIG, RUNNER_VERSION, CandidateUnavailable, Shadow,
    complete_locally, model_process, read_json, sha,
)
from p54_windows_job import own_worker

log = logging.getLogger("uvicorn.error")
MODEL_SHA = "7dd94f9d9cad4733f339bafaa5134bac8d7a548d8baee07afd5cee4624fd77f8"
LABELS = {"family_memory": "personal_memory", "care_info": "professional_knowledge",
          "urgent_help": "safety", "unknown": "clarification"}


class ServiceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    manifest: Path
    cpu_server: Path
    vulkan_server: Path | None = None
    vulkan_device: str = "Vulkan0"
    port: int = Field(default=18053, ge=1024, le=65535)
    timeout_seconds: float = Field(default=12, ge=8, le=25)
    actor_ids: list[str] = Field(default_factory=list, max_length=32)


class ManagedShadow:
    def __init__(self, config: ServiceConfig):
        self.config = config
        self.stop = Event()
        self.endpoint = None
        self.state = {"state": "starting", "backend": None, "restarts": 0}
        self.worker = Shadow(self.predict, config.timeout_seconds)
        self.thread = Thread(target=self.run, name="managed-4b", daemon=True)
        self.started = False

    def start(self):
        self.thread.start()
        self.started = True

    def close(self):
        self.stop.set()
        self.worker.close()
        if self.started:
            self.thread.join(timeout=9)

    def status(self):
        return self.state.copy()

    def run(self):
        try:
            manifest = read_json(self.config.manifest, limit=65536)
            entry = manifest["gguf"]["q4"]
            if (manifest["revision"] != CONFIG["revision"] or manifest["llama_commit"] != RUNNER_VERSION
                    or manifest["merge"]["adapter"]["adapter_sha256"] != ADAPTER_SHA
                    or entry["sha256"] != MODEL_SHA or Path(entry["file"]).name != entry["file"]):
                raise ValueError("Model identity mismatch")
            model = self.config.manifest.parent / entry["file"]
            if sha(model) != MODEL_SHA:
                raise ValueError("Model hash mismatch")
        except (OSError, TypeError, KeyError, ValueError) as exc:
            log.error("local_4b asset_error type=%s", type(exc).__name__)
            self.state = self.state | {"state": "asset_error"}
            return
        backend = "vulkan" if self.config.vulkan_server else "cpu"
        while not self.stop.is_set():
            self.state = self.state | {"state": "starting", "backend": backend}
            started = perf_counter()
            try:
                self.serve(model, backend)
            except (OSError, ValueError, RuntimeError, httpx.HTTPError) as exc:
                log.warning("local_4b stopped backend=%s type=%s", backend, type(exc).__name__)
            finally:
                self.endpoint = None
            if self.stop.is_set():
                break
            self.state = {"state": "recovering", "backend": None, "restarts": self.state["restarts"] + 1}
            backend = "cpu"
            self.stop.wait(min(30, 2 ** min(5, self.state["restarts"])) if perf_counter() - started < 60 else 2)

    def serve(self, model, backend):
        gpu = backend == "vulkan"
        server = self.config.vulkan_server if gpu else self.config.cpu_server
        key = token_urlsafe(32)
        with TemporaryDirectory(prefix="qihu-shadow-") as folder:
            key_file = Path(folder) / "key"
            key_file.write_text(key, encoding="ascii")
            with model_process(
                server, {"base_gguf": str(model)}, self.config.port, "qihu-p54-shadow",
                with_adapter=False, gpu_layers=99 if gpu else 0,
                device=self.config.vulkan_device if gpu else None,
                key_file=key_file, api_key=key, stop=self.stop, own_process=own_worker,
            ) as resources, httpx.Client(
                trust_env=False, timeout=2, headers={"Authorization": f"Bearer {key}"},
            ) as client:
                self.endpoint = key
                failures = 0
                while not self.stop.is_set():
                    try:
                        response = client.get(f"http://127.0.0.1:{self.config.port}/v1/models")
                        healthy = response.is_success and any(
                            row["id"] == "qihu-p54-shadow" for row in response.json()["data"]
                        )
                    except (httpx.HTTPError, KeyError, TypeError, ValueError):
                        healthy = False
                    failures = 0 if healthy else failures + 1
                    self.state = self.state | {
                        "state": "ready" if healthy else "checking", "backend": backend,
                        "startup_ms": resources["startup_ms"],
                        "peak_rss_gib": round(resources["peak_rss_gib"], 3),
                        "cpu_seconds": round(resources["cpu_seconds"], 2),
                        "min_available_gib": round(resources["min_available_gib"], 3),
                    }
                    if failures >= 2 or resources.get("stopped_for_memory"):
                        return
                    self.stop.wait(3)

    def predict(self, row, timeout):
        key = self.endpoint
        if not key or self.state["state"] != "ready":
            raise CandidateUnavailable()
        return complete_locally(self.config.port, "qihu-p54-shadow", row, timeout, api_key=key)

    def submit(self, data, rule_labels, request_id):
        if self.state["state"] != "ready" or "family_memory" in rule_labels or data.has_followup_context:
            return
        row = {"id": "live", "text": data.text, "role": data.role, "locale": data.locale,
               "history": [], "expected": []}
        rule = {"tasks": [{"label": LABELS.get(label, label), "span": data.text} for label in rule_labels]}
        result = self.worker.submit(row, rule, request_id)

        def record(finished):
            if not finished.cancelled():
                item = finished.result()
                log.info("local_4b request=%s outcome=%s latency_ms=%s rules=%s candidate=%s",
                         request_id, item["outcome"], item.get("latency_ms"),
                         item.get("rules"), item.get("suggested"))

        result.add_done_callback(record)
