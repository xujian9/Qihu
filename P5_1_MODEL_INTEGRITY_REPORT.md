# P5.1 模型完整性校验

2026-11-28

根据固定修订的官方文件清单，普通文件检查长度及 Git blob SHA-1，大文件检查长度及官方 LFS SHA-256。公式为 `SHA1("blob " + 字节长度 + NUL + 文件字节)`。配置字段须指向 `qwen3` 和 `Qwen3ForCausalLM`。

目前八个模型卡、许可、配置和分词器文件均匹配官方记录，参数文件待续传完成后再核对。

| 文件 | 官方 SHA-256 | 当前结果 |
| --- | --- | --- |
| `model.safetensors` | `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b` | 待完成 |
| `tokenizer.json` | `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` | 本地匹配 |

文件清单、长度和校验值集中在项目的固定修订校验清单。可用 `python training/p51/cpu_lora_smoke.py --verify-model --model-dir <本地目录>` 复测，仅执行本机校验。

[固定修订校验清单](training/p51/model_manifest.json) · [官方下载记录](P5_1_MODEL_DOWNLOAD_REPORT.md)
