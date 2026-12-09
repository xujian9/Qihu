# P2.4 安全照护索引与接口报告

2026-11-24 · `20261124T133512-adc01ae6`

## 发布记录

安全库写入独立的 `safety_p2` Chroma 集合。本地 multilingual-e5-small ONNX 生成 30 个 384 维向量。通过数量核验后原子切换 `data/rag/indexes/safety_active.json`。台账将批准范围与原件 SHA-256 绑定。

- 日常照护目录的 NIA 手册及 NHS 行为变化快照通过带原始路径的审计项关联。安全库新增的 5 段均位于既有照护索引未收录的页码或段落。
- WHO iSupport 在医学和沟通目录均已有原件。国家卫健委痴呆行动计划已在医学库管理。两个来源在安全候选台账中保留关联。
- 向量入库前与原有 165 段和本次候选执行规范化签名与高占比包含去重。已发布材料来自 8 个新原件和 2 个关联原件。
- 检查了 141 个任务前文件。99 个原件和占位文件、21 个历史评测 JSON、3 份片段清单及 3 个发布指针哈希一致。Chroma 查询时改写了 9 个内部文件。三个 SQLite 写入日志的片段 ID、向量及元数据组合 SHA-256 完全一致。六套历史评测复跑的非耗时结果一致。详情见 `data/rag/processed/p24_baseline_verification.json`。

## API 与安全边界

现有认证规则继续适用。家属和管理员可向 `/api/v1/knowledge/retrieve` 或 `/api/v1/knowledge/answer` 传 `corpus=safety_guides`，可再传主题 `category`。`corpus=all` 支持四库联合。返回的来源带官方链接、原始分类、文件、PDF 物理页或正文段落及许可。网页界面显示四类状态和来源弹窗。

出现已编入规则的急性异常、正在走失、自动诊断用药请求或把设备无告警当成安全结论时，接口在打开索引之前进入固定人工求助响应，证据列表为空。输出只要求用户联系当地急救、警方、现场照护者或医疗专业人员。当前 RAG 接口无自动诊断、用药、紧急事件判定或告警触发能力。语句规则的验证以具体测试题覆盖为限。

## 本地复跑

```powershell
Set-Location backend
.venv/Scripts/python -m app.rag.safety --inventory-only
.venv/Scripts/python -m app.rag.safety
.venv/Scripts/python -m app.rag.evaluate_safety --suite dev
.venv/Scripts/python -m app.rag.evaluate_safety --suite holdout
```
