# P2.6 家属照护支持索引报告

2026-11-25 · 第一版已发布，待验收。

| 知识库 | 正式片段 | 当前发布 |
| --- | ---: | --- |
| 医学知识 | 101 | `20261123T124751-adf43fb5` |
| 日常照护 | 33 | `20261124T113228-3e6b7cbf` |
| 沟通 | 31 | `20261124T120958-05a27a8e` |
| 安全照护 | 30 | `20261124T133512-adc01ae6` |
| 营养与睡眠 | 31 | `20261124T145716-6ee3133c` |
| 家属照护支持 | 36 | `20261124T153826-02f6610d` |
| 合计 | 262 | 六库联合检索 |

## 归档与发布

- 起始 0 份本地资料。27 个候选中归档 5 份官网选段，另关联 2 份前序原件。7 份来源经过审核并入库，22 项候选仅登记入口。 [资料审计](P2_CAREGIVER_SUPPORT_AUDIT_REPORT.md)
- 解析器按 PDF 物理页或网页快照段落截取审核范围。送入现有 E5 模型的文本由标题、主题和原文组成。现有模型为 `Xenova/multilingual-e5-small`，新 Chroma 集合为 `caregiver_support_p2`。
- 扫描时核对原文件指纹和规范化正文。对 36 个新片段、226 个旧片段做精确和长度包含去重，并以 5 字符片组 Jaccard 做复核，阈值 0.80，未发现重复入库的片段。跨库原件保持原路径。
- 核对 192 个开始时已登记的文件。113 个原件或占位、36 个历史评测文件、13 个片段清单和 5 个发布指针的 SHA-256 一致。最终校验有 10 个 Chroma 内部存储文件的物理哈希变化，五库按片段 ID 排序的向量和元数据组合哈希一致。 [基线校验](data/rag/processed/p26_baseline_verification.json)

## 接口与政策边界

| API | 行为 |
| --- | --- |
| `GET /api/v1/knowledge/status` | 返回 6 个分类的文件数、审核数、已入库数、片段数及主题。新库的 7 份包含 2 份已有原件。 |
| `GET /api/v1/knowledge/documents?corpus=caregiver_support` | 按页查询资料。可按分类和审核状态筛选。 |
| `GET /api/v1/knowledge/documents/{id}` | 新库 ID 以前缀 `support-` 路由。返回来源、适用地区、施行日期、许可和段落位置。 |
| `POST /api/v1/knowledge/retrieve` | `corpus=caregiver_support` 查询专库，`corpus=all` 查询六库。可使用 `category` 筛选主题。 |
| `POST /api/v1/knowledge/answer` | 原文摘录式问答，证据不足会降级。地区政策引用附适用范围、施行日、原始来源及核对提示。 |

地区政策需要显式选择 `jurisdiction`。现库接受已核验的 `CN`（中国大陆国家层面）和 `CN-BJ`（中国大陆北京市）政策正文。地区不一致、缺少该地区正文、尚未施行或已到期的条款均不供作答。其他地区在界面可被选择以获取缺证提醒。国别和地方规则分别匹配，通用查询排除地区条款。系统对个案资格、办理材料、金额和时限转介当地主管部门。英国与美国材料仅用于通用照护支持。日期字段来自官方文本，未知失效日期留空。截至核验日的适用状态以原始官方链接为准。

遇到可能伤害本人或他人的紧急风险，先引导联系能到场的真人和当地紧急服务。需要精神心理评估的提问引导联系医疗或心理健康专业人员。高风险请求不走向量检索。规则覆盖有限，测试结果见独立评测。

## 文件与复现

- 数据入口为 `backend/app/rag/caregiver_support.py`。`corpora.py`、`topic_ingestion.py`、`caregiving.py`、`retrieve.py` 和 `backend/app/api/knowledge.py` 接入分类、政策元数据和风险降级。
- 新增 `evaluate_caregiver_support.py`、三个专题题集及真实 API 测试。旧评测保留原发布范围，结果文件未覆盖。
- 前端沿用 `frontend/src/views/knowledge/MedicalKnowledge.vue` 和 `frontend/src/api/medicalKnowledge.ts`，增加第六库、地区选择及证据标签。
- 数据台账、归档、审计和正式版本均存于 `data/rag/`。评测保存于 `data/rag/eval/`。

```powershell
Set-Location backend
.venv/Scripts/python -m app.rag.caregiver_support --inventory-only
.venv/Scripts/python -m app.rag.caregiver_support
.venv/Scripts/python -m app.rag.evaluate_caregiver_support --suite holdout
.venv/Scripts/python -m app.rag.evaluate_caregiver_support --suite cross
```

构建会创建新快照。复跑同名评测前应先另存已发布结果。[本地知识库](http://127.0.0.1:4312/knowledge) · [独立评测](P2_CAREGIVER_SUPPORT_RAG_EVALUATION.md)
