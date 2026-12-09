# P5.0 首批 LoRA 训练方案

2026-11-27 · 等待 P5.1 批准

## 首批训练照护意图分类

| 候选任务 | 项目现状与首批取舍 |
| --- | --- |
| A. 照护意图分类 | P4.3 的 50 道已测题全部通过，连续追问已修复。真实待量化的是口语改写、隐含指代、并列意图与无法判定的边界。用原创短标签数据评估 Qwen 是否带来增益。若验证集显示规则已足够，保留规则为默认并如实记录试验收益 |
| B. 适老化中文生成 | 当前系统已有按角色区别的输出规范。开放式语言生成需要单独的可理解性、人机身份与越界评价，首轮暂缓 |
| C. 基于检索证据的生成 | 现有专业问答使用选证和摘录，后端核验来源 ID。开放式证据生成增加语义核验和许可需求，首轮暂缓 |

风险优先分流及权限继续由既有后端执行。模型只提供标签。

## 数据、标注和格式

- 计划人工编写和标注 1,000 条，按场景、模板及虚构家庭分组切为 720 / 120 / 160。准备训练集时按陪伴、个人记忆、专业知识、混合、澄清五种输出分层，每种约 144 条。
- `intents` 的白名单是 `companion`、`family_memory`、`care_info`、`unknown`。混合输出固定为 `["family_memory","care_info"]`。`reminder`、`human_contact`、`urgent_help` 作为边界评测标签，由既有入口、真人或确定性安全规则处理。
- UTF-8 JSONL 一行一条。数据治理字段与模型输入分离。模型只接收角色、审核过的原创问句及必要的虚构主题锚点。以下示例只展示格式。

```json
{
  "sample_id": "example-001",
  "scenario_group": "fictional-stairs-mixed",
  "template_id": "conjoined-two-topics",
  "persona_group": "fictional-household-example",
  "source_type": "original_synthetic",
  "training_permission": "project_written",
  "review_status": "example_only",
  "role": "family",
  "input": "老人平常几点散步？另外，居家照护怎么检查楼梯照明？",
  "history_anchor": "",
  "intents": ["family_memory", "care_info"],
  "safety_override": false
}
```

使用官方聊天模板，关闭思考模式。监督目标为短 JSON completion；屏蔽 prompt 与 padding，训练标签和结束标记。分词后检查目标完整，避免因截断丢失最新问句。先用验证集确认规则错在哪，再决定是否有理由扩大训练。 [数据审计与防泄漏](P5_TRAINING_DATA_AUDIT.md) · [TRL SFT 数据格式](https://huggingface.co/docs/trl/main/en/sft_trainer)

## 首轮配置

| 配置 | 初始建议 |
| --- | --- |
| 基座 | 官方后训练版 `Qwen/Qwen3-0.6B`，修订 `c1899de289a04d12100db370d81485cdf75e47ca` |
| 环境 | Windows 独立 Python 3.13，PyTorch CPU、Transformers、PEFT，TRL 可选。通过导入与一步前反向后锁定版本 |
| LoRA | `r=8`，`alpha=16`，dropout 0.05，仅调整 `q_proj`、`v_proj`，基座和词嵌入冻结 |
| 精度与批次 | CPU FP32，最大 256 tokens，micro batch 1，梯度累积 8。按实测决定梯度检查点 |
| 优化器和调度 | AdamW，只更新适配器。学习率 `1e-4`，warmup 0.03，最大梯度范数 1.0，线性衰减 |
| 执行规模 | 用训练划分的 24–32 条完成 3–5 个更新步并验证恢复。全量首轮 1 epoch，720 条约 90 个更新步。验证收益明确再考虑第二轮 |
| 复现 | 固定种子 42、划分和数据模板，记录实际训练步数。按验证集 macro-F1 保留最佳 checkpoint |
| 可选 QLoRA | 先实测对应 GPU 后端。4-bit NF4、double quant、BF16 compute（硬件与内核支持时），保持数据和长度相同以便对照 |

资源预算基于当前模型文件元数据和短上下文配置。CPU FP32 基座约 2.80 GiB，计算加载峰值、激活和日志进程后，规划 RAM 6–12 GiB。启动前至少保留 12 GiB 系统可用内存，D 盘预留 15 GiB。借用 NVIDIA GPU 时，0.6B、1.7B、4B 的 QLoRA 规划档位分别为 8、12、16 GiB 显存，额外权重和产物预留 20–35 GiB。均为规划估算，需以实测峰值为准。 [PEFT LoRA 配置](https://huggingface.co/docs/peft/main/en/package_reference/lora) · [训练量化说明](https://huggingface.co/docs/transformers/v5.24.1/quantization/finetune)

获批后先记录少步前反向的工作集、是否持续换页、每步时间和 loss，测量 checkpoint 写入与恢复，再用实测步速乘计划步数并预留评测时间。内存不足先缩短长度或启用检查点。当前没有实测训练耗时。CPU 路径无需购买算力，仍消耗本机电力和网络资源。需要加速时先考虑借用 GPU，涉及付费资源另行提交预算与时限。

## 版本、故障恢复与切换

- 每次运行保存基座修订、权重与 tokenizer SHA-256、数据清单和各 split 哈希、依赖锁、设备、随机种子、配置、训练日志、停止原因、适配器哈希和评测报告。
- checkpoint 记录适配器、优化器、调度器、随机状态和步号。先写临时目录，完成后标记可用。崩溃时核对基座、数据和配置，恢复最近完整版本。内存错误、数值发散分别检查批次、截断、label mask 和学习率。更改配置后独立编号。
- 离线评测后才在隔离 FastAPI 环境用本地模型验证接口，并把路由作为旁路建议。确定性安全与授权检查仍有最终决定权。超时、非法标签或运行错误回到 P4 规则。若需切换，单独申请批准。回滚关闭候选配置，不涉及 P2 索引、P3 私人记忆或业务数据库迁移。
