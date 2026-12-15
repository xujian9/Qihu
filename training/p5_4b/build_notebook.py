"""Build a Colab notebook from source and a synthetic, inspect-only starter bundle."""

import base64
import json

from contract import FORMAT, ROOT, audit, clean_audit, load_rows, sha
from prepare import store_new


def markdown(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip().splitlines(keepends=True)}


def code(text):
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [],
            "source": text.strip().splitlines(keepends=True)}


def build(path):
    splits = {name: ROOT / f"development_{name}.json" for name in ("train", "validation")}
    rows = {name: load_rows(file, name) for name, file in splits.items()}
    if not clean_audit(audit(rows)):
        raise ValueError("开发数据未通过冻结前检查")
    payload = {name: (ROOT / name).read_bytes() for name in (
        "colab_runtime.py", "contract.py", "qlora_config.json", "intent.schema.json",
    )}
    payload.update({f"{name}.json": file.read_bytes() for name, file in splits.items()})
    manifest = {"format": FORMAT, "kind": "training", "review_status": "human_review_pending", "review_record": None,
                "files": {name: {"rows": len(rows[name]), "sha256": sha(file)} for name, file in splits.items()}}
    payload["data_manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode() + b"\n"
    encoded = {name: base64.b64encode(data).decode() for name, data in payload.items()}
    cells = [markdown("""
# 栖护 Qwen3-4B｜Colab T4 QLoRA 意图路由

本 Notebook 的默认阶段是 `inspect`。它只检查随 Notebook 提供的 43 条开发训练种子、18 条开发验证题和哈希。样本是原创虚构文字，粤语包含模拟确认，人工复核待完成。独立测试题未包含在 Notebook 中。

全部运行不会下载基座、挂载 Drive 或启动训练。要执行下一阶段，先读操作指南，再修改第 1 节所需开关，从顶部按顺序运行。使用 Colab 免费 T4，有且仅有一张 CUDA 卡。日志写入所选的隔离目录。
"""), markdown("## 1. 选择阶段与存储"""), code('''
from pathlib import Path

ACTION = "inspect"   # inspect / baseline / smoke / train / test
INSTALL_PINNED_DEPS = False
ALLOW_OFFICIAL_DOWNLOAD = False
APPROVE_TRAINING = False
TRUSTED_RESUME = False
APPROVE_FINAL_TEST = False
MOUNT_PRIVATE_DRIVE = False

WORKSPACE = Path("/content/qihu-p5-4b")
INPUT_DIR = WORKSPACE / "starter"   # 改为另一独立目录以使用审核版训练与验证集
MODEL_CACHE = WORKSPACE / "hf-cache"
RUNS = WORKSPACE / "runs"          # 持久恢复可用 /content/drive/MyDrive/私有目录/运行编号
EXPORT_RUN = None                   # 例 Path("/content/qihu-p5-4b/runs/<版本>/smoke")
'''), markdown("## 2. 写入内置实验文件与配置依赖\n\n开启安装后只调整 Colab 临时运行时。安装完成若提示重启，重连并把安装开关关掉再按顺序运行。"), code(f'''
import base64
import json
import os
import subprocess
import sys

embedded = {encoded!r}
code_dir = WORKSPACE / "runtime"
starter = WORKSPACE / "starter"
for name, data in embedded.items():
    destination = (code_dir if name.endswith(".py") or name in {{"qlora_config.json", "intent.schema.json"}} else starter) / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    content = base64.b64decode(data, validate=True)
    if destination.exists():
        if destination.read_bytes() != content:
            raise RuntimeError(f"已有文件不同，请选择新 WORKSPACE：{{destination}}")
    else:
        with destination.open("xb") as stream:
            stream.write(content)

package_spec = json.loads((code_dir / "qlora_config.json").read_bytes())["packages"]
if INSTALL_PINNED_DEPS:
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                    "--index-url", "https://pypi.org/simple", *[f"{{k}}=={{v}}" for k, v in package_spec.items()]], check=True)
    print("依赖已安装。如 Colab 提示重启，请先重启运行时，再把安装开关关闭。")

os.environ.update({{"HF_HUB_DISABLE_TELEMETRY": "1", "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1",
                   "DO_NOT_TRACK": "1", "LANGSMITH_TRACING": "false"}})
if MOUNT_PRIVATE_DRIVE:
    from google.colab import drive
    drive.mount("/content/drive")
elif str(RUNS).startswith("/content/drive/") and ACTION != "inspect":
    raise RuntimeError("需先显式允许挂载私有 Drive，再使用持久运行目录。")
'''), markdown("""
## 3. 检查或执行所选阶段

| 阶段 | 行为 |
| --- | --- |
| `inspect` | 验证数据哈希、任务结构、来源与跨集重复。可在 CPU 运行。 |
| `baseline` | 用官方固定修订的 NF4 基座在验证集记录训练前结果。 |
| `smoke` | 从训练集抽取 32 条，至多 4 个真实优化器步，保存第 2、4 步并重载适配器。 |
| `train` | 需人工核查数据、同版本的 baseline／smoke 记录及单独确认。只训练训练集，验证集 loss 选权重并早停，另按同一标准生成验证指标。 |
| `test` | 需正式适配器、独立数据保管人的冻结清单和本地导出的 A 规则预测。固定同一份题评估 A／B／C。 |

正式恢复时选择 `train`，用相同已审核数据、环境、基座和运行目录。仅当目录来自你自己的可信运行时，将 `TRUSTED_RESUME=True`。如最新检查点缺少 `complete.json` 或哈希异常，保留现场，按指南从先前已验证的可信副本恢复。
"""), code('''
if str(code_dir) not in sys.path:
    sys.path.insert(0, str(code_dir))
from colab_runtime import execute

execute(ACTION, INPUT_DIR, RUNS, MODEL_CACHE,
        allow_download=ALLOW_OFFICIAL_DOWNLOAD, approve_training=APPROVE_TRAINING,
        trusted_resume=TRUSTED_RESUME, approve_final=APPROVE_FINAL_TEST)
'''), markdown("## 4. 导出一次当前运行阶段\n\n将 `EXPORT_RUN` 指向实际阶段目录再运行。导出前确认范围。中途恢复可以导出带 `complete.json` 的自有断点，最终分析优先导出适配器与 JSON 指标。"), code('''
import hashlib
import zipfile

if EXPORT_RUN is not None:
    export = EXPORT_RUN.resolve(strict=True)
    if RUNS.resolve() not in export.parents or not (export / "run-spec.json").is_file():
        raise ValueError("导出目录须属于配置中的隔离运行，并包含运行记录。")
    destination = WORKSPACE / f"{export.parent.name}-{export.name}.zip"
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        names = []
        for item in sorted(export.rglob("*")):
            if item.is_file() and not item.is_symlink():
                relative = item.relative_to(export).as_posix()
                if item.name.startswith(".") or (relative.startswith("checkpoint-")
                        and not (export / relative.split("/")[0] / "complete.json").is_file()):
                    continue
                with item.open("rb") as stream:
                    names.append((relative, hashlib.file_digest(stream, "sha256").hexdigest()))
                archive.write(item, relative)
        archive.writestr("SHA256SUMS.json", json.dumps(dict(names), ensure_ascii=False, indent=2))
    print(destination)
    print("通过 Colab 文件栏下载。请将含独立测试答案或优化器快照的归档限制在授权范围内。")
''')]
    store_new(path, {"cells": cells, "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3"}, "colab": {"provenance": []},
        "accelerator": "GPU",
    }, "nbformat": 4, "nbformat_minor": 2})


if __name__ == "__main__":
    build(ROOT / "P5_QWEN3_4B_COLAB_T4_QLORA.ipynb")
