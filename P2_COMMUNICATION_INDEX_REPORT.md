# P2.3 沟通 RAG 索引与接口报告

2026-11-24 · `20261124T120958-05a27a8e`

沟通库使用本地 multilingual-e5-small ONNX 生成 31 个 384 维向量。写入独立 `communication_p2` Chroma 集合，核对收录数量后发布指针 `data/rag/indexes/communication_active.json`。发布清单、分块及审计可分别追溯。医学索引与日常照护索引沿用既有发布版本。

| 知识分类 | 状态 | 活动发布 | 片段数 |
| --- | --- | --- | ---: |
| 医学知识 | 既有 | `20261123T124751-adf43fb5` | 101 |
| 日常照护 | 既有 | `20261124T113228-3e6b7cbf` | 33 |
| 认知障碍沟通 | P2.3 增量 | `20261124T120958-05a27a8e` | 31 |

## 重复资料与原件保护

- 《沟通》跨目录重复组关联到 `caregiving_guides/沟通 _阿尔茨海默病协会-alz.org.pdf`。两个 PDF 原件均保留，当前授权待核，新增 0 段。
- WHO iSupport PDF 与 `medical_knowledge/non_drug_care/WHO-05_iSupport_for_dementia_training_and_support_manual_for_carers_of_people_with.pdf` 的文件 SHA-256 相同。沟通审计记录指向医学目录中的同一原件。沟通库只收录基线未覆盖的 10 个限定片段。
- 入库前与医学 101 个和照护 33 个基线片段校对规范化签名与短段包含关系，并在库内做同样去重。此方法覆盖逐字和高覆盖包含关系，独立来源的语义近似资料可能仍并存。
- 94 个原目录文件和占位文件、两个基线发布指针、两份片段清单和 14 个历史评测 JSON 的 SHA-256 一致。检查期间 Chroma 更新了 4 个快照内部文件。只读检查确认医学 101 段和照护 33 段的已存正文与原清单一致，医学向量日志摘要与 P2.2 的记录一致。医学三套回归及照护回归的非耗时结论与原评测一致。文件级对照在 `data/rag/processed/p23_baseline_verification.json`。

## 查询与来源

家属或管理员可使用 `/api/v1/knowledge/status` 查看三库状态，通过 `/documents?corpus=communication` 浏览沟通资料。向 `/retrieve` 或 `/answer` 发送 `corpus=communication` 或 `corpus=all`，可选 `category` 指定沟通主题。传入其他库的主题与单库不匹配时返回 422。省略库参数沿用医学库入口。

PDF 回传实际物理页号，网页快照回传段落范围。来源包含原始文件、出版机构、官方网址、许可和归属。Vue 页面使用同一接口显示库统计、分类筛选、证据问答与来源弹窗。浏览器联调验证了 WHO 物理第 250 页引用及许可链接，1440、768、390 像素下无横向溢出。

## 发布及复跑

```powershell
Set-Location backend
.venv/Scripts/python -m app.rag.communication --inventory-only
.venv/Scripts/python -m app.rag.communication
.venv/Scripts/python -m app.rag.evaluate_communication --suite dev
.venv/Scripts/python -m app.rag.evaluate_communication --suite holdout
```
