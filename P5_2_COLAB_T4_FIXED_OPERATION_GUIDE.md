# P5.2 Colab T4 修复版操作指南

使用 [修复版 Notebook](P5_2_COLAB_T4_LORA_SMOKE_FIXED.ipynb)。这是 32 条虚构样本、最多 4 次更新的工程冒烟测试。人工对照为 32/32，独立盲审和正式数据验收仍为 `pending`。仅上传 Notebook，冻结测试集和原始数据留在本机。

## 当前 Colab 会话还在

1. 确认打开的是文件名带 `FIXED` 的版本。在免费运行时选择 **T4 GPU**。若仍连接原 GPU 运行时，保留其文件并停用旧 Notebook 的运行单元格。打开新 Notebook 后用第 2 格检查实际文件，旧 Notebook 的输出无法证明新 Notebook 已连接到同一个文件系统。
2. 顺序运行第 1、2 格。第 1 格集中定义库、参数和实验对象，第 2 格核对 T4、CUDA、FP16、空闲显存、模型文件哈希和样本。请等待显示「官方基座文件和 32 条样本已通过自检」。当前版本需要至少 8 GiB 空闲显存。
3. 第 2 格会只读查看 `/content/qihu-p52-a2c6963a54`。仅有旧的 `stage_1_2.started` 或 `stage_1_2.interrupted_*` 时，会提示 `no_step_evidence`。这些文件可以留在原处，修复版写入 `/content/qihu-p52-fixed-a2c6963a54`。若发现更新日志、适配器、检查点或其他训练痕迹，先保留并核对更新记录，确认没有重复训练的风险后再决定是否继续。
4. 第 2 格检查 `/content/qwen3-0.6b-c1899de`。全部文件匹配时无需重新下载。缺失或哈希错误时，界面列出需要从官方固定 Revision 获取的文件。若临时目录被清空，将重新下载约 1.52 GB。更新前会重做完整校验。

## 运行与导出

| 代码格 | 操作 | 预期结果 |
| --- | --- | --- |
| 1 | 初始化，保持 `IMPORT_STEP2 = False` | 加载声明，不用 GPU 更新参数 |
| 2 | 环境与模型准备 | 校验完成并打印运行状态 |
| 3 | 从 `not_started` 执行第 1、2 步 | 出现两条 Loss 和非零 LoRA 变化，检查点完整 |
| 4 | 导出第 2 步检查点 | 下载 `*-step2-resume-*.zip`，同时保存屏幕输出的 SHA-256 |
| 5 | 恢复并执行第 3、4 步 | 读取第 2 步状态，完成后重载最终适配器 |
| 6 | 导出结果 | 下载 `*-results-*.zip`，失败时也可导出已有日志 |

如果浏览器没有自动下载，从 Colab 左侧「文件」打开 `/content`，找到对应 ZIP 文件并手动下载。Windows 本机可用 `Get-FileHash -Algorithm SHA256 -LiteralPath <已下载ZIP路径>` 对照 Colab 输出。确认文件已保存后再断开运行时。 [Colab 临时运行时说明](https://research.google.com/colaboratory/faq.html#resource-limits)

## 中断后继续

- **第 3 格在首次更新前失败。** 修正报错后，从第 1、2 格重新初始化同一个目录。只有显示 `not_started` 才重跑第 3 格。初始化失败详情见 `phase.json`。
- **完整第 2 步检查点仍在，且第 3 步没有优化器调用意图。** 同一运行时重跑第 1、2 格后，应看到 `checkpoint_ready`。跳过第 3 格，按第 4、5、6 格继续。
- **运行时丢失，已事先下载修复版第 2 步 ZIP，且能确认此前未尝试第 3、4 步。** 新运行时使用相同 T4、CUDA 和依赖版本。在第 1 格设 `IMPORT_STEP2 = True`，第 2 格按提示上传已核对 SHA-256 的 ZIP。看到 `checkpoint_ready` 后跳过第 3 格，继续第 4、5、6 格。不要上传旧版格式的 ZIP 或来源不明的文件。
- **出现 `interrupted_or_incomplete`，或有 `step-N.intent.json` 而没有匹配的 `step-N.done.json`。** 该步可能已经调用过优化器。停止更新并通过第 6 格导出日志。若前两步明确完成但检查点未保存或不完整，同样保留日志与目录，无法按本方案续训。
- **已有 `four_updates_recorded`。** 不再运行训练格，直接导出结果。若缺少成功状态，四步已记录，但最终适配器校验可能未完成。

本次采用独立目录复用，旧中断标记已经备份的无需继续操作。确需在旧目录归档残留的 `stage_1_2.started` 时，先用第 2 格确认结果为 `no_step_evidence`，将该文件重命名为一个未使用的时间戳文件名，保留原有备份。修复版本身不会移动或删除旧文件。

## 怎样确认成功

查看结果包的 `result.json` 和 `updates.jsonl`。成功需同时有 `engineering_smoke_passed`、4 次实际优化器更新、32 条样本、`step_2_restored=true` 和 `final_adapter_loaded=true`。日志应只有 1–4 四条更新，AdamW 与调度器步序一致，每步有有限 Loss 和非零 LoRA 参数变化。 `resume-loaded.json` 应显示从第 2 步恢复，第 3 步开始消费原先第 17 条样本。日志还包含优化器循环耗时与 PyTorch 显存峰值。冻结测试集没有参与此次运行。
