# P5.2 Colab T4 LoRA 工程验收

验收日期 2026-11-30（北京时间）。**四步工程冒烟通过。独立盲审、正式数据验收与模型质量验收仍为 `pending`。**

## 原始证据与逐步核验

| 检查项 | 核验结果 |
| --- | --- |
| 结果包 | 本地读取 `qihu-p52-repaired-a2c6963a54-results-eecd5af4.zip`，17,886,598 字节，SHA-256 `bf2e0c0133879be75523e4b8eb5cbb31592274cec2a10b12e36be802eeba8418`。这是本地实算的完整包哈希，尚无独立渠道提供的完整包哈希作对照 |
| 归档完整性 | ZIP 共 27 个条目。CRC 全部通过，`SHA256SUMS` 覆盖其余 26 个文件并全部匹配。原 ZIP 以只读方式打开，归档前后哈希一致 |
| 训练范围 | 固定基座 `Qwen/Qwen3-0.6B`，修订 `c1899de289a04d12100db370d81485cdf75e47ca`。计划、环境和逐步记录一致，Tesla T4、CUDA 13.0、FP16、适配器 FP32。每步 8 条，实际日志中的 32 个 ID 与锁定抽样顺序一致，结果包无冻结测试文件 |
| 更新日志 | 4 组 `intent`、`done` 与 `updates.jsonl` 一致，各记录一次优化器调用，AdamW 和调度器步号为 1–4。Loss、梯度范数和改变量有限，每步都有正的 LoRA 参数改变量 |
| 第 2 步断点 | 断点绑定同一计划，`complete.json`、哈希清单及恢复记录一致；日志写明从第 3 步、样本索引 16 继续。恢复时间在第 2、3 步之间。单独导出的断点 ZIP 也通过 CRC，其 11 个成员与结果包对应文件逐字节相同 |
| 本地读取 | 用 Safetensors 库成功读出初始、第 2 步和最终适配器。每份 112 个 FP32 张量，合计 1,146,880 个标量，层名、形状、张量偏移和有限值核验通过 |
| 运行时恢复和重载 | Colab 的 `resume-loaded.json`、`result.json` 报告了断点恢复和最终重载成功。本地复核了断点容器结构、哈希及训练前后张量。独立 GPU 重放与完整模型前向未执行 |

单独下载的断点包 `qihu-p52-repaired-a2c6963a54-step2-resume-d8411777.zip` 的本地 SHA-256 为 `3eb6e6d4d15873d50f16cfbf4e136aa88b6f650fccf571fbb424941f87de6bc3`。第 2 步 `state.pt` 的 SHA-256 为 `eb6a397c8c69fd65898cb9b07e58d9a6fb6de32429456939366f0c650d4e5b37`，与检查点和恢复记录匹配。

| 步 | 训练 Loss | 日志记录的 LoRA 最大绝对改变量 | 用时 s |
| ---: | ---: | ---: | ---: |
| 1 | 2.16661 | 0.000100000 | 3.394 |
| 2 | 1.70784 | 0.000100136 | 2.674 |
| 3 | 1.34754 | 0.000100361 | 3.421 |
| 4 | 0.90130 | 0.000100674 | 2.624 |

从 safetensors 实际数值重新计算，初始到第 2 步的 112 个张量均变化，最大绝对差 `0.0002001355`，L2 距离 `0.1600379`。第 2 步到最终的 112 个张量也均变化，最大绝对差 `0.0002010346`，L2 距离 `0.1748908`。这两段差异均覆盖全部 1,146,880 个标量。逐步的 4 次更新由运行日志支持，归档没有第 1、3 步独立快照。

日志记录优化器循环合计 12.112 s，两阶段墙钟分别 9.436 s、11.596 s，含阶段内工作。显存峰值为 PyTorch 的分配值 1.186 GiB、预留值 1.219 GiB，不含完整 Colab 会话或所有系统显存。成功路径未见非有限 Loss 或 OOM。归档保留了一次早期失败，`attach_lora` 在第 1 步之前因 `torchao 0.10.0` 版本不兼容而中止。正式环境预检应核对这个依赖。训练 Loss 来自 4 个不同微批集合的更新窗口，尚无验证集结果可以判断泛化。

## 适配器归档与加载检查

最终适配器、原始 PEFT JSON 和模型卡原样归档在独立训练目录，逐文件重算 SHA-256 与压缩包核对。`state.pt` 只被视为 ZIP 容器验证结构、CRC 和哈希，未调用 `torch.load`，未反序列化 `data.pkl`，也未导出到加载目录。 [归档 SHA256SUMS](D:/Projects/ML/qihu-p51/cloud-runs/p52-eecd5af4/SHA256SUMS) · [只读核验结果](D:/Projects/ML/qihu-p51/cloud-runs/p52-eecd5af4/verification.json)

| 文件 | SHA-256 |
| --- | --- |
| `adapter_model.safetensors` | `48a1cce45b1bb4538f0bbd78522e6b66d5f05b25bdc0e3020a77e20e44f61968` |
| `adapter_config.json` | `a47ae7128a07f7f3a472fbebe6fc9528eafddb68ea6e8392e58b1e8fb1ddcd9c` |
| `README.md` | `6b75aa880c9425781d47eb3e367dbc9caa313750fe7475685a65626e0d6d066e` |

断点与最终配置相同，LoRA 使用 `q_proj`、`v_proj`，rank 8、alpha 16、dropout 0.05。配置无自定义自动映射。原配置记录 Colab 路径 `/content/qwen3-0.6b-c1899de`，`revision` 字段为空，因此未来加载应先显式校验并加载计划中指定的本地基座，再传入已验证的适配器。使用 `local_files_only=True`、基座 `trust_remote_code=False`、`use_safetensors=True`，推理加载适配器时 `is_trainable=False`。当前约定的本地基座目录未发现完整 `model.safetensors`，完整 PEFT 本地加载标为未测试。基座权重 SHA-256 由固定模型清单和运行计划记录。 [官方固定修订](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca) · [PEFT 检查点格式](https://huggingface.co/docs/peft/developer_guides/checkpoint)

既有人工对照复核记录 32/32 一致，文件哈希与运行计划一致。原审核状态保持 `pending`。本轮本地费用为 0，未重跑训练或调用 GPU 服务。P5.3 从固定官方基座开始，P5.2 适配器作为独立工程证据留存。
