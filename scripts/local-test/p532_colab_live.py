"""Run the verified P5.3 handoff in a Colab T4 runtime."""

import hashlib
import importlib.metadata as metadata
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

CONTENT = Path("/content")
BUNDLE = CONTENT / "p532-t4-handoff.zip"
BUNDLE_SHA = "aa60b1ee04f7c71e154dd7116a8b6d39390a6961205dd51b42fc6101e69e8c11"
CACHE = CONTENT / "qihu-p5-4b/hf-cache"


def main():
    with BUNDLE.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != BUNDLE_SHA:
            raise ValueError("运行包 SHA-256 不匹配")
    root = Path(tempfile.mkdtemp(prefix="p532-live-", dir=CONTENT))
    with ZipFile(BUNDLE) as bundle:
        bundle.extractall(root)
    config = json.loads((root / "training/p5_4b/qlora_config.json").read_bytes())
    installed = {dist.metadata["Name"].lower().replace("_", "-"): dist.version
                 for dist in metadata.distributions() if dist.metadata["Name"]}
    packages = [f"{name}=={version}" for name, version in config["packages"].items()
                if installed.get(name) != version]
    if packages:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", *packages], check=True)
    evidence = {}
    for mode in ("lora_nf4", "base_nf4"):
        output = root / f"{mode}.json"
        cmd = [sys.executable, str(root / "scripts/local-test/p53_shadow_bridge.py"), "t4-live",
               str(root / "p532-adapter"), str(CACHE), str(output), "--rules", str(root / "p532-rules.json"),
               "--model-mode", mode]
        if mode == "lora_nf4":
            cmd.append("--allow-download")
        completed = subprocess.run(cmd, check=False)
        if output.is_file():
            report = json.loads(output.read_bytes())
            evidence[mode] = report
            print(mode, completed.returncode, report.get("startup"),
                  {key: value["summary"] for key, value in report.get("modes", {}).items()}, flush=True)
        else:
            print(mode, completed.returncode, "no evidence file", flush=True)
    final = root / "p532-t4-live-evidence.json"
    final.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(final, flush=True)
    if len(evidence) != 2 or any(not report.get("live_inference") for report in evidence.values()):
        raise RuntimeError(f"T4 验收未完成，诊断文件 {final}")
    from google.colab import files

    files.download(str(final))


if __name__ == "__main__":
    main()
