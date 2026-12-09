# P5.2 修复版执行与核验

2026-11-30 · 工程冒烟测试 · 真实 GPU 运行待执行

使用 [修复版 Notebook](P5_2_COLAB_T4_LORA_SMOKE_REPAIRED.ipynb)。默认写入 `/content/qihu-p52-repaired-a2c6963a54`。旧 Notebook、结果 ZIP、训练及冻结测试数据保留。原模型仍为 Qwen3-0.6B、固定修订 `c1899de289a04d12100db370d81485cdf75e47ca`。继续使用原 32 条训练样本、FP16 基座、FP32 LoRA 参数、1 条微批、累积 8、最多 4 次更新。人工对照已有记录，独立审核和正式验收继续为 pending。 [FP16 训练接口](https://docs.pytorch.org/docs/2.14/amp.html) · [PEFT 存储格式](https://huggingface.co/docs/peft/developer_guides/checkpoint)

## 操作顺序

| 代码格 | 操作及判定 |
| --- | --- |
| 1 | 上传 `REPAIRED.ipynb`，连接免费 Tesla T4，初始化。首次保持 `IMPORT_STEP2=False`。 |
| 2 | 运行环境及数据自检。会核对旧目录是否出现真实更新的迹象，核对固定模型和 32 条样本，校验通过的基座直接复用。显示 `not_started` 时可以继续第 3 格。 |
| 3 | 执行第 1、2 步。观察每步的 Loss 和 LoRA 变化。只有状态为 `completed_2`、`checkpoint_saved=true` 时才进入下一步。 |
| 4 | 导出第 2 步检查点，保存 ZIP 及 SHA-256。若浏览器无法下载，请保留当前运行时。 |
| 5 | 重新加载第 2 步的适配器、AdamW、恒定调度器、GradScaler 和随机状态。核对词元前向与状态后执行第 3、4 步。可从第 17 条样本的批次开始续训。 |
| 6 | 下载结果包或诊断包。若下载失败，记下 Colab 输出的路径及 SHA-256，留在当前运行时使用只读检查脚本。 |

如果临时运行时丢失，只有已保存本版第 2 步 ZIP 且确认过去未执行第 3、4 步时，才能在同版本环境用 `IMPORT_STEP2=True` 和原 `CHECKPOINT_ZIP_SHA256` 导入。第 2 格显示 `checkpoint_ready` 后跳过第 3 格。如果出现某步只有 `intent` 没有 `done`，或两步已完成但没有有效检查点，按异常处理并保存诊断，避免重复优化器更新。

## 确认真正更新及完成

- **更新证据**来自每一步的独立 `step-N.done.json`。文件在优化器实际调用、更新步序一致、CUDA 同步、LoRA 张量发生有限非零变化后原子写入。包含 `global_step`、学习率、Loss、显存当前与峰值、耗时、变化量、微批条数和实际样本 ID。导出的 `updates.jsonl` 从这些文件生成。
- **第 2 步检查点**应有 `adapter_config.json`、`adapter_model.safetensors`、`state.pt` 和 `complete.json`。写盘后读取并核对权重、优化器步序与调度器、缩放器、随机状态及校验清单。恢复前确认 AdamW 的矩张量形状、精度、设备及有限性，并记录 `resume-loaded.json`。
- **四步完成**需看到第 1–4 步各一份完成证据、32 条训练样本顺序、有效恢复日志、最终适配器和检查点张量的差异。最终适配器独立重载并通过有限值前向后，才提交 `completed_4` 和 `engineering_smoke_passed`。
- **出现失败**时，Notebook 将重抛异常并输出脱敏的 `error_type`、`location.operation`、步号、微批号及堆栈位置。若第 2 格失败，优先复制这项输出。若第 3 或第 5 格失败，使用第 6 格导出 `diagnostics`。未确认任何更新时不创建空的 `updates.jsonl`。

结果 ZIP 会包含已存在的第 2 步检查点、初始适配器、最终适配器、SHA-256 清单和日志。更新后的 [只读检查脚本](P5_2_COLAB_RESULT_INSPECT.py) 支持原版和修复版格式。检查新 ZIP 时，把脚本开头三项换成第 6 格输出的路径、修复版运行目录和新的预期 SHA-256。详细用法见 [只读核验指南](P5_2_COLAB_RESULT_INSPECTION_GUIDE.md)。

## 本地验证与边界

Notebook JSON、6 个代码格编译、新内核初始化、错序运行提示及 Ruff 未定义变量检查通过。模型清单、Revision、32 条内置样本及原有划分哈希全部匹配。使用本地临时文件测试了模拟的基座加载失败、异常传播与脱敏落盘、仅导出排错包、阻断未知进度续训、阻断超过四步及修复版逐步日志被只读检查器读取。测试没有执行真实模型参数更新。

尚未在免费 T4 实测前后向、真实检查点读取续训、最终重载、Loss、显存和耗时。外部 API 调用 0 次，新增费用 0 元。旧运行保持有证据的 0/4。
