"""Regenerate the Colab notebook from its reviewed source and lock files."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def main():
    cells = []

    def markdown(text):
        cells.append(dict(cell_type="markdown", id=f"p54-{len(cells)}", metadata={}, source=text.splitlines(keepends=True)))

    def code(text):
        compile(text, f"cell {len(cells)}", "exec")
        cells.append(dict(cell_type="code", id=f"p54-{len(cells)}", metadata={}, source=text.splitlines(keepends=True),
                          execution_count=None, outputs=[]))

    def sha(filename):
        return hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()

    markdown("# 栖护 P5.4 · Colab Tesla T4\n\n当前 `human_review_pending`。批准前只执行本机准备及第 1–3 节预检。Notebook 不包含训练数据或冻结测试。详细步骤见 `P5_4_RUN_GUIDE.md`。")
    markdown("## 1 · 配置路径\n\n上传五个白名单文件到临时目录。若复用可信官方模型缓存，填写其快照目录。依赖版本不匹配时停止，按指南处理。")
    code('''from pathlib import Path
INPUT_DIR = Path('/content/p54-input')
MODEL_DIR = Path('/content/p54-qwen3-0.6b')
DRIVE_RUN = Path('/content/drive/MyDrive/qihu-p54/run-01')
ALLOW_OFFICIAL_MODEL_DOWNLOAD = False
TRAIN_APPROVED = False
RESUME = False
''')
    markdown("## 2 · 加载实现\n\n本格定义函数并绑定提交的配置、评估脚本和官方模型清单。")
    runtime_path = HERE / 'p54_colab_runtime.py'
    code(f"CONFIG_SHA256 = {sha('P5_4_TRAINING_CONFIG.json')!r}\nVALIDATION_SHA256 = {sha('P5_4_VALIDATION.py')!r}\n"
         f"RUNTIME_SHA256 = {hashlib.sha256(runtime_path.read_bytes()).hexdigest()!r}\n"
         f"MODEL_MANIFEST = {json.loads((ROOT / 'training/p51/model_manifest.json').read_text(encoding='utf-8'))!r}\n"
         + runtime_path.read_text(encoding='utf-8'))
    markdown("## 3 · 数据、设备与基座预检\n\n预检只校验文件、分词及环境，不启动训练。现有官方快照缺失时，需手动将允许下载开关设为 True 后重跑第 1 节与本节。")
    code("prepared = preflight()\nprint('预检通过。正式训练尚未开始。最大训练 token 数', prepared['max_tokens'])\n")
    markdown("## 4 · 仅在再次批准后训练或恢复\n\n收到批准后，重跑第 1 节把 `TRAIN_APPROVED` 设为 True。首次使用新 Drive 目录，恢复时使用原目录并设 `RESUME=True`。保持 Drive 目录私有。同一目录同时只能有一个运行时。")
    code("if TRAIN_APPROVED is not True:\n    print('训练锁定。已执行 0 次正式更新。')\nelse:\n    from google.colab import drive\n    drive.mount('/content/drive')\n    train(prepared)\n")
    markdown("## 5 · 导出\n\n检查点和结果会持续写到 Drive。验证结束后可下载小体积结果 ZIP。训练恢复使用 Drive 的带校验值检查点，不使用结果 ZIP。")
    code("from google.colab import files\nif (DRIVE_RUN / 'result.zip').is_file():\n    files.download(str(DRIVE_RUN / 'result.zip'))\nelse:\n    print('结果尚未导出；可在 Drive 查看已提交的检查点和验证文件。')\n")
    notebook = dict(cells=cells, metadata={"accelerator": "GPU", "colab": {"provenance": []},
                                            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
                    nbformat=4, nbformat_minor=5)
    (ROOT / "P5_4_COLAB_T4_LORA_TRAIN.ipynb").write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
