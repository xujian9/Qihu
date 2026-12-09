# P2.5 营养与睡眠索引报告

2026-11-24 · 第一版已发布，待验收。

| 知识库 | 片段数 | 当前发布 |
| --- | ---: | --- |
| 医学知识 | 101 | `20261123T124751-adf43fb5` |
| 日常照护 | 33 | `20261124T113228-3e6b7cbf` |
| 沟通 | 31 | `20261124T120958-05a27a8e` |
| 安全照护 | 30 | `20261124T133512-adc01ae6` |
| 营养与睡眠 | 31 | `20261124T145716-6ee3133c` |
| 合计 | 226 | 五库可联合检索 |

## 发布及基线验证

- 首次为 31 个片段生成向量。修正 NHS 睡眠资料的原始发布页后创建第二版，复用全部 31 个向量，当前指针指向第二版。模型继续使用 `Xenova/multilingual-e5-small`，修订 `761b726dd34fb83930e26aab4e9ac3899aa1fa78`，Chroma 集合为 `nutrition_sleep_p2`。
- 扫描 6 份新归档及 4 份已有原件。SHA-256 与规范化段落去重通过，只纳入台账标记的范围。能追溯 PDF 物理页或网页归档段落、原始文件、发布机构、来源链接及使用许可。
- 核对任务开始时登记的 165 个已有文件。107 个原件或占位、30 个历史评测文件、4 个发布指针、4 个片段清单的 SHA-256 一致。Chroma 查询过程改写了 12 个底层存储文件，原四库有序的 ID、向量字节和元数据组合 SHA-256 全部一致。 [基线校验结果](data/rag/processed/p25_baseline_verification.json)

## 接口和页面

| 接口 | 支持 |
| --- | --- |
| `GET /api/v1/knowledge/status` | 返回第五库状态、文件数、已审核数、已入库数、片段数和八个主题。显示的 10 份资料含 4 份关联原件。 |
| `GET /api/v1/knowledge/documents?corpus=nutrition_sleep` | 真实文档列表，可按主题和审核状态筛选。仅候选链接保留在独立审计台账。 |
| `GET /api/v1/knowledge/documents/{id}` | 通过 `diet-` 标识获取来源、准入核对、许可与段落位置。 |
| `POST /api/v1/knowledge/retrieve` | `corpus=nutrition_sleep` 专库查询；`corpus=all` 五库联合。支持八个独立主题标签以及已存在的权限校验。 |
| `POST /api/v1/knowledge/answer` | 原文证据问答，标明文件和页码或段落；证据不足返回 `insufficient`。 |

高风险查询先经过固定规则。正在窒息或疑似严重脱水会引导联系当地急救服务。个体增稠粉配比、限液补水量、助眠药剂量和强行喂食会转向专业评估。两类降级均不进入向量检索，不附加可能引导自行处理的证据。规则无法覆盖所有自由文本。资料供一般照护教育使用，具名临床复核和商业部署许可仍待确认。

Vue 3 沿用专业 RAG 页面，新增营养睡眠库卡片和选择项。可以查看来源弹窗、机构、许可及 PDF 页码。桌面 1440、平板 768、手机 390 CSS 像素下完成 Chrome 回归。

## 主要文件

- 新增 `backend/app/rag/nutrition_sleep.py` 和 `backend/app/rag/evaluate_nutrition_sleep.py`，新增专库入口、风险边界和专用评测。
- 更新 `backend/app/rag/corpora.py`、`backend/app/rag/retrieve.py`、`backend/app/rag/evaluate_safety.py` 和 `backend/app/api/knowledge.py`。安全照护评测脚本仍固定原四库。
- 更新 `backend/tests/test_p1.py`，新增三组 `backend/tests/fixtures/nutrition_sleep_*.jsonl`。
- 更新 `frontend/src/api/medicalKnowledge.ts`、`frontend/src/views/knowledge/MedicalKnowledge.vue` 和 `data/rag/README.md`。
- 本地资料、准入 JSON、候选 CSV、采集日志、审计清单、分片和快照存于 `data/rag/`。归档的授权范围和原件关联见 [资料审计](P2_NUTRITION_SLEEP_AUDIT_REPORT.md)。

## 复现命令

```powershell
Set-Location backend
.venv/Scripts/python -m app.rag.nutrition_sleep --inventory-only
.venv/Scripts/python -m app.rag.nutrition_sleep
.venv/Scripts/python -m app.rag.evaluate_nutrition_sleep --suite validation
```

索引发布命令会生成新快照。历史结果需先另存再复跑有相同输出路径的评测。本次验证使用现有 Docker Compose 的 FastAPI、MySQL、Redis 及 Vite 的真实 API 入口。页面入口为 [专业 RAG 知识库](http://127.0.0.1:4312/knowledge)。测试明细见 [评测报告](P2_NUTRITION_SLEEP_RAG_EVALUATION.md)。
