# 专业照护 RAG 数据目录

| 目录 | 用途 |
| --- | --- |
| `raw/medical_knowledge/` | 用户自行收集的认知障碍、阿尔茨海默病和医学科普原件。 |
| `raw/caregiving_guides/` | 专业日常照护指南原件。 |
| `raw/communication/` | 沟通和认知支持资料原件。 |
| `raw/safety_guides/` | 居家安全和风险预防资料原件。 |
| `raw/nutrition_sleep/` | 营养、进食、饮水、吞咽评估和睡眠的许可原文快照。 |
| `raw/caregiver_support/` | 家属照护支持和已核验的地区政策选段。跨分类复用原件只登记引用。 |
| `processed/` | 医学资料逐份审计清单。 |
| `chunks/` | 通过审核的分段文本与原始页码映射，按发布版本保存。 |
| `indexes/` | 本地 E5 模型、Chroma 版本化索引和当前版本清单。 |
| `eval/` | 独立于索引的评估结果，题集在 `backend/tests/fixtures/`。 |

原件可用 PDF、HTML、DOCX、TXT、Markdown，结构化资料可用 CSV 或 JSONL。文本和清单使用 UTF-8。对每份文件填写 `source_manifest.csv` 的相对路径、来源、发布日期（已知时按 `YYYY-MM-DD`）、许可证、类别与审核状态。实际填写后的清单宜另存为 `source_manifest.local.csv`，使公开模板可保持空白。审核状态可填写「待审核」「已通过」「已退回」。

P2 首版的离线导入范围为 `raw/medical_knowledge/` 下的 PDF 与 DOCX。导入器只读原件，其他目录和格式留给后续开发。专业资料的批准规则保存在 `backend/app/rag/medical_sources.json`，绑定原件 SHA-256 和审核通过的正文范围。新增文件默认等待核验。个人病历、家庭照片、音频、亲属信息和账号凭据禁止进入专业知识库。

从项目根目录执行下列 PowerShell 命令。首次准备模型需要网络，审计、构建、检索和评估都在本地完成。

```powershell
Set-Location backend
uv pip install --python .venv/Scripts/python.exe -r requirements-rag.txt
.venv/Scripts/python -m app.rag.build scan
.venv/Scripts/python -m app.rag.build model
.venv/Scripts/python -m app.rag.build build
.venv/Scripts/python -m app.rag.evaluate
.venv/Scripts/python -m app.rag.evaluate --holdout
.venv/Scripts/python -m app.rag.evaluate --policy
```

API 容器挂载索引和清单，原件仅供离线导入器读取。构建完成后会校验片段数，然后切换当前版本。页面以当前发布版本作为资料清单和索引状态的依据。审计 CSV、正文片段、模型权重和索引文件均保存在本地。

增量构建复用与上一版模型、源标题、文档 ID 及片段文字一致的向量，只对新增或变动文字计算向量。审核维度与个别资料的待补条件见 [P2 复核报告](../../P2_RAG_AUDIT_REVIEW_REPORT.md)。可在评测命令中传入 `--release 20261123T122143-e687c190`，读取保留的首版快照进行对照。

营养与睡眠的原文准入台账为 `nutrition_sleep_sources.json`，候选和待办为 `nutrition_sleep_sources.csv`。使用 `.venv/Scripts/python -m app.rag.nutrition_sleep --inventory-only` 预检，去掉该参数发布新库。从已审核原件选择范围，支持跨类引用原件。营养睡眠库的 WHO 和香港卫生署选段仅用于当前非商业教育环境，须维持署名、许可链接及相关条款。资料来源和复现命令见 [P2.5 索引报告](../../P2_NUTRITION_SLEEP_INDEX_REPORT.md)。
