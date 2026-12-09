# P5.1 训练环境检查

2026-11-29 19:36（北京时间）。环境检查为只读。本轮交付 32 条人工复核材料，复核人、人工标签及结论仍为空。训练进度 **0/4**。

## 模型文件

检查目录 `D:\Projects\ML\qihu-p51\Qwen3-0.6B-c1899de`。文件依据 [固定修订清单](training/p51/model_manifest.json) 逐项核对。Git blob 校验对带长度的 Git 对象头和原始文件做 SHA-1。该列用于说明与锁定版本比对的依据，所有已完整文件的本机 SHA-256 也已记录。

| 文件 | 本机大小（字节） | 本机 SHA-256 | 固定清单核验 |
| --- | ---: | --- | --- |
| LICENSE | 11,343 | `832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e` | 大小、Git blob 匹配 |
| README.md | 13,965 | `1ab64a26fcb3b461423b89a433a8c858f1bf8d4086f979cbb3ff878d47cf20e9` | 大小、Git blob 匹配 |
| config.json | 726 | `660db3b73d788119c04535e48cf9be5f55bc3100841a718637ae695b442f27dd` | 大小、Git blob 匹配 |
| generation_config.json | 239 | `2325da0f15bb848e018c5ae071b7943332e9f871d6b60e2ed22ca97d4cb993d2` | 大小、Git blob 匹配 |
| merges.txt | 1,671,853 | `8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5` | 大小、Git blob 匹配 |
| tokenizer.json | 11,422,654 | `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` | 大小、清单 SHA-256 匹配 |
| tokenizer_config.json | 9,732 | `d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101` | 大小、Git blob 匹配 |
| vocab.json | 2,776,833 | `ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910` | 大小、Git blob 匹配 |
| model.safetensors | 仅有 1,310,720,000 字节的 .incomplete 缓存 | `51db839b6b5c8fcab0e8b732c010349598ac93f3180a54025dded7dc829f3681` | 完整文件缺失。此 SHA-256 仅用于识别当前残件 |

完整配套文件共 **8 个、15,907,345 字节**。权重预期 **1,503,300,328 字节**，按缓存文件长度估算仍差 **192,580,328 字节（约 183.66 MiB）**。实际下载量取决于客户端能否复用残件。完整权重预期 SHA-256 为 `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b`，须等完整文件落盘后核对。本轮没有续传或修改残件。

## 训练环境

| 检查项 | 当前结果 |
| --- | --- |
| CPU | Intel Core Ultra 5 225H，14 核 14 线程 |
| Windows 全局 Python | `D:\Python313\python.exe`，3.13.12 |
| PyTorch | 2.14.0+cpu，离线导入成功，CUDA 构建字段为空 |
| Transformers | 5.19.0，离线导入成功，`Qwen3Config` 可导入。未加载权重 |
| PEFT | 全局 Python 和 FastAPI 虚拟环境均未安装 |
| 其他依赖 | 全局 Accelerate 1.15.0、safetensors 0.8.0 |
| 虚拟环境 | 后端已有 `backend/.venv`，缺少上述训练依赖。在约定的 `D:\Projects\ML\qihu-p51` 下未发现独立训练虚拟环境 |
| 系统内存 | 31.50 GiB 可见，检查时可用 **8.33 GiB**。这是系统读数，训练峰值未测 |
| D 盘 | 剩余 411,188,318,208 字节，约 382.95 GiB |
| 训练输出 | 计划路径 `D:\Projects\ML\qihu-p51\cpu-smoke` 尚未创建。检查模型工作目录及训练目录，未找到适配器、更新日志或训练结果 |

8.33 GiB 低于既有计划建议的 12 GiB 启动余量。等独立复核完成且获批后，可关闭无需运行的应用、重新测量可用内存，在约定独立环境补齐 PEFT，并用完整校验过的模型继续。按现有脚本，新实验由 `--out` 创建新的输出目录。 [硬件预算](P5_LORA_TRAINING_PLAN.md) · [输出路径](P5_1_MODEL_DOWNLOAD_APPROVAL.md)

原训练集、验证集和冻结测试集 SHA-256 与清单一致。本轮没有安装依赖、下载、加载模型、训练、调用付费接口或接触真实业务数据，新增外部费用 0。

[人工复核表](P5_1_HUMAN_REVIEW_FORM.md) · [原标签对照](P5_1_LABEL_COMPARISON.md) · [待填写的签核模板](training/p51/review/review_record.template.json)
