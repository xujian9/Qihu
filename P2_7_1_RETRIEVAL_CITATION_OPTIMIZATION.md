# P2.7.1 检索与引用专项优化

运行配置为 `p2.7.1-citation-v3`。专项仍使用原有 E5 编码器与 Chroma 六库。设计目标是让已有直接证据支持对应问题，减少按主题相似度选中宽泛段落。

## 查询与证据计划

1. 原始查询和已识别子问题继续经过高风险、证据不足和政策适用范围检查。政策查询沿用原条文范围、时效条件和适用地验证。
2. 联合入口对具有并列问法的查询分项处理。明确关系可确定检索类别，普通单库查询保留原候选检索及排序。
3. 单库引用验证与检索排序独立。识别到明确关系时，先从当前候选中寻找包含所需内容的段落。初始池缺少匹配时，通过同库改写查询查找一个有明确内容要求的候选，原单库 Top-K 保持原顺序。
4. 联合检索在各子问题的候选池验证具体要求，按子问题轮流合并。使用规范化正文去重，保留原索引的证据 ID、原始文件和定位。同一来源的不同段落仍可分别提供证据。
5. 抽取整段已发布原文和原有编号。已识别关系需要在该段中匹配必要内容，例如同时出现语言和数学能力才可作为相应测验问题的依据。某个已识别细节缺少支持时，该子问题可返回证据不足。仍保留原有宽泛问题证据选择作为回退，因此语义误配依然可能发生。

`citation_rules.py` 定义依赖关系和内容检验，`unified.py` 组装证据计划、按子问题选择和摘录。评测对原文、原始证据 ID、文件、来源和定位做一致性验证。运行未引入生成模型及新的提示词，跟踪中的 LLM 上下文与输出字段为空。

## 冻结与兼容

前序代码、检索配置、题集、预测和服务日志归档在 `data/rag/processed/p271/baseline/`。本轮校验 210 个保护文件、90 个快照文件及六库全部 262 条逻辑记录，均一致。向量未重算。前端沿用原页面和引用弹窗，Agent 继续采用同一请求和响应契约。

`evaluate_citations.py` 用同一代码读取、评分和追踪 V1、V2、V3。完整流水可回看每次分库查询、候选 ID 和相关度、合并顺序、规则校验结果及实际引用原文。复现时从 `backend` 目录运行。当前报告的文件应先保留，再运行同名输出的命令。

```powershell
.venv/Scripts/python -m app.rag.evaluate_citations --suite blind --version v1
.venv/Scripts/python -m app.rag.evaluate_citations --suite blind --version v2
.venv/Scripts/python -m app.rag.evaluate_citations --suite blind --version v3
```

[基线和快照哈希](data/rag/processed/p271/baseline.json) · [完整性复核](data/rag/processed/p271/verification.json) · [配置与题集冻结](data/rag/processed/p271/blind_freeze.json)
