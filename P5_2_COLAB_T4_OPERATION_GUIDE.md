# P5.2 Colab Tesla T4 操作指南

适用文件：[P5_2_COLAB_T4_LORA_SMOKE.ipynb](P5_2_COLAB_T4_LORA_SMOKE.ipynb)

这是照护意图分类的工程冒烟测试。Notebook 已内置原 P5.1 脚本用 seed 42 抽取的 **32 条虚构样本**。人工对照核查 32/32 一致，独立盲审和正式数据验收仍为 **pending**。4 步结果只验证训练、恢复与重载链路。

## 第一次运行

1. 打开 [Google Colab](https://colab.research.google.com/)，选择「文件 → 上传笔记本」，上传 `P5_2_COLAB_T4_LORA_SMOKE.ipynb`。仅上传这一个文件并保持私有。原始训练、验证和冻结测试文件都留在本机。原文件 SHA-256 已写入 Notebook 用于追溯。
2. 在「运行时 → 更改运行时类型」选择 **T4 GPU**，然后连接。使用免费运行时。若免费 T4 暂时不可用，请等资源恢复。 [Colab 免费资源限制](https://research.google.com/colaboratory/faq.html#resource-limits)
3. 从上到下点击代码格左侧的 ▶。先执行第 1 格，确认输出含 `Tesla T4`、计算能力 `[7, 5]`、CUDA 版本和空闲显存。按你提供的运行时实测数据，总显存约 14.56 GiB、空闲约 14.46 GiB。每次连接以该格新读数为准。
4. 执行第 2 格。它从 Hugging Face 官方下载约 1.52 GB 的固定版本，逐文件检查大小与哈希。预留充足的临时磁盘和等待时间。无需登录模型站点或填写密钥。 [Qwen3-0.6B 固定修订](https://huggingface.co/Qwen/Qwen3-0.6B/tree/c1899de289a04d12100db370d81485cdf75e47ca)
5. 执行第 3 格初始化运行目录。初次运行保持第 1 格的 `RESUME_STEP2 = False`。执行第 4 格开始训练，看到第 1、2 步的 Loss 及非零参数变化。保存断点成功后，从左侧「文件」打开 `/content`，找到输出中显示的 `*-step2-resume.zip`，用文件菜单下载。浏览器下载完成后保存该格显示的 SHA-256。
6. 执行第 5 格。它重新加载断点并完成第 3、4 步，然后从磁盘重新加载最终适配器并检查前向结果。看到 `engineering_smoke_passed` 且步数为 4，才表示这次工程冒烟成功。
7. 执行第 6 格下载 `*-results.zip`，记录显示的 SHA-256。若浏览器未自动下载，从左侧文件栏同样可下载。确认本机文件可解压、哈希匹配后，再从「运行时」断开并删除临时运行时。

| 项目 | 配置 |
| --- | --- |
| 基座 | `Qwen/Qwen3-0.6B`，`c1899de289a04d12100db370d81485cdf75e47ca` |
| 精度 | FP16 基座和 CUDA autocast，FP32 适配器参数与交叉熵，GradScaler 缩放梯度 |
| LoRA | `q_proj` 和 `v_proj`，rank 8，alpha 16，dropout 0.05 |
| 批量 | 每个微批 1 条，累计 8 个微批才更新一次，总计最多 4 次真实更新 |
| 产物 | 仅适配器、日志、哈希和工程结果。本轮验证集指标为未运行 |

Notebook 复用 Colab 已安装的 PyTorch、Transformers、PEFT、Accelerate 等依赖。T4 路径固定为 FP16。 [PyTorch AMP 文档](https://docs.pytorch.org/docs/2.14/amp.html)

## 从第 2 步恢复

- **同一运行时仍连接**且第 4 格成功，直接运行第 5 格。它总会从已保存的第 2 步重载。每个训练阶段都有执行标记，避免误点导致同一次运行重复更新。
- **第 5 格尚未开始时运行时丢失**，重新连接免费 T4 并确保依赖版本一致。调整第 1 格 `RESUME_STEP2 = True`，执行第 1–4 格，在上传框选择自己已核对 SHA-256 的 `*-step2-resume.zip`。第 4 格会导入和校验断点。再执行第 5、6 格完成后两步和导出。
- **第 5 格已开始且结果不确定**，先保留 `events.jsonl`、`updates.jsonl` 或页面报错。若不确定第 3 或第 4 步是否已执行，停止该次实验，避免重复更新。恢复包仅用于第 5 格明确尚未开始的情况。只使用自己生成并校验过的恢复包。

## 读结果和排查

| 文件或现象 | 怎么看 |
| --- | --- |
| `plan.json` 和 `environment.json` | 查看固定模型、样本哈希、审核状态、实际 GPU 和依赖版本。 |
| `result.json` | 成功时包含 4 次真实更新、32 条样本、重载状态、初末适配器 SHA-256、每步 Loss、训练循环耗时和显存峰值。若第 1–2 步失败，记录优化器已经返回的调用次数。 |
| `updates.jsonl` 和 `events.jsonl` | 前者记录成功更新并通过数值检查的步，包括微批 Loss、梯度范数和最大参数变化。后者记录断点、优化器调用开始与返回、失败原因。只有开始记录时，更新是否发生仍需确认。 |
| `stage_1_2_resources.json`、`stage_3_4_resources.json` | 分段记录加载、训练、保存及重载耗时，以及 PyTorch 已分配峰值和预留峰值。此读数与 GPU 整机显存口径不同。 |
| `adapter-final/` | `adapter_config.json` 和 `adapter_model.safetensors` 是 PEFT 加载所需文件。以同版本基座配合离线加载并核对 `SHA256SUMS`。恢复包含优化器和 RNG，只用于续训。 [PEFT 检查点格式](https://huggingface.co/docs/peft/developer_guides/checkpoint) |
| CUDA 不可用、设备型号不符 | 检查是否连到免费 T4，重新运行第 1 格。 |
| 依赖导入或版本失败 | 保留第 1 格报错和依赖版本。Notebook 无自动安装步骤，避免意外替换 Colab 的 CUDA PyTorch。优先检查当前运行时是否正确。 |
| 权重下载失败或哈希不符 | 确认 Colab 能访问官方源且临时磁盘可用。训练前可重跑第 2 格以复用官方缓存。损坏的完整快照可换新临时运行时重新下载。 |
| NaN、Inf、OOM 或运行中断 | 停在当前阶段。先执行第 6 格导出现有日志，再保留 Colab 报错。故障分支不自动重试更新。 |

## 本地核对记录

本地已检查 Notebook 结构，6 个代码单元格均通过 Python 编译。32 条样本的顺序、内容和分词结果与原 CPU 脚本一致，最长 168 tokens，三份数据的原始 SHA-256 均匹配。使用测试文件核验了恢复 ZIP 的导入、路径限制和篡改拒绝。CUDA 运行、训练 Loss、实际步数、显存峰值及适配器重载仍待在 Colab 验证。创建 Notebook 时未调用云 GPU、未上传数据、未执行训练，进度为 **0/4**。
