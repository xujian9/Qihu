# P5.1 官方模型下载审批

2026-11-28 · 等待明确批准

| 项目 | 本轮核对 |
| --- | --- |
| 模型 | Qwen 官方 `Qwen/Qwen3-0.6B` |
| 固定修订 | `c1899de289a04d12100db370d81485cdf75e47ca` |
| 许可 | Apache-2.0 |
| 架构 | `Qwen3ForCausalLM`，28 层，hidden size 1024，16 个查询头，8 个键值头。模型名为 0.6B，官方 safetensors 元数据计 751,632,384 个 BF16 参数 |
| 权重大小 | `model.safetensors` 为 1,503,300,328 字节 |
| 完整下载范围 | 9 个白名单文件，共 **1,519,207,673 字节**，约 1.519 GB 或 1.415 GiB。含单权重、配置、分词文件、模型说明与许可 |
| 目标目录 | `D:\Projects\ML\qihu-p51\Qwen3-0.6B-c1899de` |
| 拟用训练产物目录 | `D:\Projects\ML\qihu-p51\cpu-smoke` |
| 校验 | 固定修订和文件名，逐个核对字节数。大文件查官方 LFS SHA-256，小文件核对 Git blob ID。随后复核本地模型配置 |

权重 SHA-256 为 `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b`。按官方仓库仅下载白名单文件，官网及其文件存储端点需支持 HTTPS。20 Mbps 持续净速率的理论传输约 10 分钟，100 Mbps 约 2 分钟，均不含网络重试和落盘时间。D 盘检查时剩余约 384.2 GiB。建议预留 15 GiB 给官方快照、环境和短期检查点。训练只从校验后的本地目录读取。

Transformer 类暴露 `q_proj`、`v_proj` 与必要的分类训练入口。LoRA 配置只针对这两类投影，当前核验处理到源码接口与配置元数据，PEFT 运行兼容性待安装并验证。模型库许可文件随所提议的快照保存。

本轮只读取了 Hugging Face API 元数据与 726 字节模型配置，目标目录未发现权重。需批准的范围为以上 9 个官方文件及之后的本机四步 CPU 实验。数据质量复读的抽查清单已经交付，独立人工复核仍有待完成。

[固定修订的官方模型仓库](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca) · [下载接口说明](https://huggingface.co/docs/huggingface_hub/package_reference/file_download) · [本地校验清单](training/p51/model_manifest.json)
