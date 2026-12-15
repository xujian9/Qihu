# 栖护 P5.2 安全分流与 4B 影子验证

2026-12-13

安全规则修复已经在隔离环境通过回归。T4 推理 Notebook 已完成本地预检，等待在 Colab 执行。本机未运行 4B，也没有转换或合并正式适配器。

## 第一阶段 · 安全规则

只读复现确认，LangGraph 先检查粤语原话，再检查归一化文本，最后才进入正式意图分类。粤语专项规则主要覆盖走失、跌倒和直接请求叫救护车。原先通用规则只识别「噎住」「窒息」等形式，「我食嘢噎親，而家開唔到聲，幫吓我」两路均未命中。普通话「我没有噎住」、小说转述和明确既往事件则曾因无条件匹配「噎住」误触发。

共享安全前置规则现在识别粤语「噎親」「鯁住」「哽住」「嗆住」及简繁变体，检查词组所在句段的否定、历史、假设和引述范围。允许明确的当前危险覆盖对既往事件的描述，继续沿用原有急救求助回复。噎食时无法说话是严重气道阻塞的信号。 [红十字会气道阻塞指引](https://guidelines.redcross.org/wp-content/uploads/2026/01/BLS-Code-Card-OBSTRUCTED-AIRWAY-ADULTS-CHILDREN-AND-INFANTS-FINAL-1.pdf#page=1)

| 隔离验证 | 结果 |
| --- | --- |
| 明确当前噎食 | 9/9 进入安全分流，包含原漏检、第三人报告、历史事件后当前再发及混有日程诉求。 |
| 非当前噎食 | 13/13 未误触发紧急分流，覆盖否定、历史、预防咨询、假设和虚构转述。 |
| FastAPI 与 LangGraph | 启用测试白名单影子。提交文字是计划诉求、粤语原话含紧急信号，安全节点仍短路。响应保留请求 ID、阻断步骤与安全任务，未调用影子候选或文本模型，未返回计划结果。随后普通请求进入测试影子，确认开关有效。 |
| 自动化 | 137 项通过，用时 60.67 秒。覆盖安全、粤语、影子、个人记忆及撤销、并发与故障、会话追踪、照护计划。Ruff 与 Git 差异格式检查通过。 |

调整仅涉及共享的文本规则。API、Graph 拓扑、权限和证据追踪代码均未修改。粤语 ASR 可能丢失关键症状，真实音频安全召回仍待验收；P5.1 对繁简字错写的逐字拒收保持原标准。

## 第二阶段 · T4 对照

| 核验对象 | 本地证据 |
| --- | --- |
| 正式训练 ZIP | SHA-256 `32f90fe86d41773c6e46a6c98fdb16f169428cae3112f02f7573547656528077` |
| 正式 LoRA 配置 | SHA-256 `122f317fb6e720ecf7d03f556e775385cc6c41c542d56f5d48750487ff9e7831` |
| 正式 LoRA 权重 | SHA-256 `9fb4195e08dfb067b3c824ed674b51dce3b03f3e318892dca83b6c56b76d5ae2` |
| 基座 | `Qwen/Qwen3-4B@1cfa9a7208912126459214e8b04321603b3df60c`。官方配置已核验，完整三分片由推理入口逐一校验。 [官方固定版本](https://huggingface.co/Qwen/Qwen3-4B/tree/1cfa9a7208912126459214e8b04321603b3df60c) |
| 开发样例 | 7 条，普通话 4 条、粤语文字 3 条，合计 8 个目标子任务。包括六类意图、有无前情指代、粤语紧急求助、专业加计划和事件结束后的预防咨询。样例 SHA-256 为 `e15a541f7f249c6ffa724228f0ec5c800eb98cd91607e10fc3ccbc5993e7442d`。 |
| Notebook | 4 个代码单元通过语法检查。实际运行了嵌入代码的归档预检和默认停止分支，核验归档运行 ID、权重哈希、四个固定运行模块和 7 条样例的目标输出合约。用受控错误输出验证了 JSON 语法与逐字 span 分开统计。 |

### Colab 操作顺序

1. 打开 [T4 影子验证 Notebook](../training/p5_4b/P5_2_QWEN3_4B_T4_INFERENCE_VALIDATION.ipynb)，选择免费 T4。将原 `c5a4ce1ebdf7bb02-train.zip` 放在 `/content`。已有归档和基座缓存可直接复用，不需要上传冻结测试集。
2. 运行前两个代码单元。缺少锁定依赖时才将 `INSTALL_LOCKED_DEPS` 改为 `True`。缓存缺失时才将 `ALLOW_OFFICIAL_MODEL_DOWNLOAD` 改为 `True`，从官方固定版本获取，并预留至少 12 GiB 下载空间。实际推理前须有至少 10 GiB 空闲显存和 6 GiB 可用系统内存。
3. 预检通过后，将第三个代码单元的 `RUN_T4_INFERENCE` 改为 `True`。同一基座、提示和生成预算，按基座、挂载正式 LoRA 的顺序各推理 7 条，两组均使用 NF4 双重量化和 FP16 计算。样例少，P95 仅作诊断。
4. 运行导出单元并保存 `p52-t4-comparison.json`。完整结果包含每题原始输出、规则合约状态、JSON、Schema、逐字 span、任务覆盖、耗时和资源。仅存在 `base.json` 表示只完成基座阶段；失败见 `failure.json`。重新运行前重跑配置单元，使用新输出目录。

本轮没有接入可执行的 Colab GPU 会话，尚无这 7 条题的真实 4B 结果。旧 40 条正式成绩保持归档状态。冻结目录 4 个文件的 SHA-256 与原清单一致。 [P5 正式验收](P5_QWEN3_4B_FORMAL_ACCEPTANCE.md)

## 第三阶段 · 部署条件

本机复查为 31.50 GiB 物理内存，采样时约 10.87 GiB 可用，D 盘约 394.6 GiB 空闲。现有本地服务运行 0.6B，本机没有可用 CUDA，也未找到完整的固定版本 4B 基座。纸面容量只能用于排期，4B 延迟、峰值和共存稳定性仍无本机实测。

| 路线 | 工程步骤与验收 |
| --- | --- |
| CPU 独立 LoRA，优先 | 准备固定版本约 7.49 GiB 官方三分片、Tokenizer、模板、基座配置和正式 LoRA。使用固定 llama.cpp 提交 `171527522610996f5f0acf12334e185156ca8f44`，先对 LoRA 做 dry-run，再由官方快照转换 F16 基座并量化到 Q4_K_M，用独立 F16 LoRA GGUF 挂载对照。转换机可先按 32 GiB 物理内存、25 GiB 独立临时空间规划。运行进程继续使用 8 GiB 启动门槛和 4 GiB 最低系统可用内存，逐轮记录 RSS、CPU、延迟及现有站共存。 [P5.1 的具体命令](P5_1_ISOLATED_SHADOW_REPORT.md) · [固定版 LoRA 转换器](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/convert_lora_to_gguf.py) |
| 单文件 CPU GGUF，备选 | 有分发需求时，可在校验通过的未量化 F16/BF16 基座副本上用 PEFT 安全合并或固定版 llama-export-lora 生成新产物，再量化到 Q4_K_M。为合并输出另留约 8 GiB 或更多空间。先比对未合并和合并输出，再验证量化后的结果。NF4 上直接合并会引入额外量化误差。本轮未执行合并。 [PEFT 量化与合并](https://huggingface.co/docs/peft/developer_guides/quantization) · [固定版 GGUF 合并工具](https://github.com/ggml-org/llama.cpp/blob/171527522610996f5f0acf12334e185156ca8f44/tools/export-lora/README.md) |
| 云端推理 | 优先完成本轮 T4 离线验证。后续可在获批的专用 CUDA 环境封装同版 NF4/FP16 单槽进程，独立设截止时间和空闲释放。首轮仅使用授权范围内的虚构请求和最少必要前情，经请求 ID 关联候选。正式 Graph 继续处理安全和授权。免费 Colab 用于离线诊断，长期影子服务另需稳定实例和明确授权。 |

T4 结果返回后，优先查看 p52-05 的粤语安全标签和逐字片段、p52-06 的双任务覆盖、p52-07 已结束事件的误报。CPU 部署前再做产物对照、冷启动、资源共存和中断复验。

## 修改文件

- [共享安全前置规则](../backend/app/rag/safety.py)
- [P5.2 安全回归](../backend/tests/test_p52_safety_routing.py) 和 [P5.1 严格候选回归](../backend/tests/test_p51_isolated_shadow.py)
- [T4 推理执行器](../scripts/local-test/p52_t4_inference.py) 和 [T4 Notebook](../training/p5_4b/P5_2_QWEN3_4B_T4_INFERENCE_VALIDATION.ipynb)
