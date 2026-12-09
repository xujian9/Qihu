# P5.4 Colab 免费 T4 操作指南

## 1. 打开 Notebook 和上传白名单文件

在 Google Colab 选择上传 `P5_4_COLAB_T4_LORA_TRAIN.ipynb`。在「运行时 → 更改运行时类型」选择 T4 GPU，确认仍在免费方案。如果免费 T4 当前不可用，暂停。默认 `TRAIN_APPROVED=False`。

| 放到 `/content/p54-input/` 的文件 | 本机来源 |
| --- | --- |
| `train.jsonl` 与 `validation.jsonl` | `training/p51/data/` |
| `P5_4_TRAINING_CONFIG.json` 和 `P5_4_VALIDATION.py` | 项目根目录 |
| `P5_3_LABEL_DISAGREEMENTS.csv` | 项目根目录，训练／验证共 79 条虚构条目 |

预检只需要上表五个文件。冻结 `test.jsonl`、整个数据目录、账户密钥和业务数据留在本机。Notebook 本身不包含样本。

## 2. 只做预检

按顺序运行第 1–3 节。基座默认目录 `/content/p54-qwen3-0.6b`，可改为仍存在的完整 P5.2 官方快照目录。要下载官方固定修订时，由你将 `ALLOW_OFFICIAL_MODEL_DOWNLOAD=True`，再重跑第 1、3 节。若先前已将 Hub 设为离线而下载失败，重启运行时再按顺序执行。基座会按固定清单校验。

预检要求 Tesla T4、CUDA 构建 13.0、至少 8 GiB 空闲显存，并校验数据、依赖和分词。工作台当前的 Colab 版本可能与 P5.2 不同。版本有差异就记录输出，请先核对兼容环境，尤其是 `torchao`。Notebook 不会自动安装或卸载依赖。免费运行时可能被回收。 [Colab 官方 FAQ](https://research.google.com/colaboratory/faq.html)

## 3. 仅在获得确认后训练或恢复

收到你对 720 条规模工程实验的再次确认后，在第 1 节把 `TRAIN_APPROVED=True`。首次保留 `RESUME=False`，`DRIVE_RUN` 指向 Google Drive 的新建私有子目录；同一目录只用一个运行时。执行第 4 节并允许 Drive 挂载。代码保存基座验证和第 0 步检查点，随后才执行更新。首次验证 120 条和训练探针 72 条需要时间，期间保持页面以便观察。

断线后重开同一份 Notebook、重新上传白名单文件并复用或下载已确认的固定基座，重跑第 1–3 节。用同一 Drive 路径，设置 `TRAIN_APPROVED=True`、`RESUME=True`，再执行第 4 节。每 15 步提交一次。恢复时忽略未提交目录，并重新执行最后一个有效断点之后尚未持久化的工作。若最新已提交目录发生哈希错误，先保留现场，在可信副本里从先前已验证步恢复；原运行目录与检查点不覆盖。跨运行时恢复需使用同一锁定环境。第 4 节停止时若 Colab 显示异常，仅以提交标记及哈希确认已保存进度。

## 4. 导出和离线评分

完成或早停后，第 5 节可下载 `result.zip`。浏览器下载失败时从 Drive 文件栏打开该目录。结果包含 `run-spec.json`、各 `evaluation-*.json`、最终进度、最后和最佳适配器（若有）以及 `SHA256SUMS`。以 SHA-256 核验下载结果。正式训练、显存、最终生成分数以本次 Colab 日志为准。

需要重新评分时，把验证预测导出为 `sample_id` 和 `completion` 两个字段的 JSONL，再执行以下命令。省略预测文件可只运行输入检查。评估脚本只接收固定 120 条验证预测。

```powershell
python -B P5_4_VALIDATION.py --data training/p51/data --disagreements P5_3_LABEL_DISAGREEMENTS.csv --predictions validation_predictions.jsonl
```
