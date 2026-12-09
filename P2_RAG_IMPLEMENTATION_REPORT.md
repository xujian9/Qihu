# P2 医学知识 RAG 实现报告

## 2026 年 11 月 23 日审核策略更新

当前版本为 `20261123T124751-adf43fb5`。37 份资料均保留在审计清单，索引包含 6 份医学科普和 1 份卫生政策的 101 个片段。初次增量复用 95 个向量并计算 6 个新向量，其后的清单补充复用全部 101 个向量。此前暂缓的 31 份已逐件复核，1 份准入，30 份仍暂缓。

审核新增来源权威性、官方网址可验证性、完整性、时效、许可及准入六项记录。知识库的来源详情可查看核对地址、原始版本、已收录页、准入原因和待补条件。此次修改涉及 `backend/app/rag/{review,build,retrieve,evaluate}.py`、`medical_sources.json`、`backend/app/api/knowledge.py` 及 Vue 知识库来源详情。政策证据仅用于政策主题检索或显式选择卫生政策分类。

[逐件复核报告](P2_RAG_AUDIT_REVIEW_REPORT.md) · [前后评测](P2_RAG_EVALUATION_REPORT.md)

## 首版历史记录

2026 年 11 月 23 日。本地发布版本 `20261123T122143-e687c190`，包含 6 份医学科普资料的 95 个片段。家属和研究管理端可从现有「RAG 知识库」入口查看文档、索引状态、检索结果和原始来源。

## 原始资料审计

| 检查 | 结果 |
| --- | --- |
| 扫描范围 | `data/rag/raw/medical_knowledge/` 含子目录。36 份 PDF 和 1 份 DOCX 均提取到文本。 |
| 原件完整性 | 37 份原件的 SHA-256 均与审计清单一致。原件全程以只读方式处理。 |
| 扫描和异常 | 未发现疑似扫描页、空白整份文档或解析失败。三份 PDF 各含一个空白页，具体页码在逐份清单。DOCX 读取正文段落、表格和文档链接。 |
| 重复检测 | 文件 SHA-256 和规范化正文完全匹配两种检测均未发现重复件。跨语言复本、局部转载和版本改写仍需人工比对。 |
| 入库决定 | 6 份通过首版来源、权限和正文范围审核。25 份因全文许可或翻译复用范围不明确保留审核记录，另有 6 份待核验。 |
| 元数据 | 每份记录来源、机构、日期及其含义、语言、许可、审核状态、主分类和文件校验值。2 份非官方摘要的机构与原始来源待核对，29 份本地副本的日期尚未确认。 |
| 分类 | 疾病基础 3、痴呆类型 13、症状 3、诊断 2、发展阶段 3、治疗科普 8、风险降低 3、医学指南 2。分类数量包含所有审计记录。 |

批准范围仅限可追溯的 NIH/NIA 医学科普正文，包括 1 份官方简体中文资料和 5 份英文资料。离线审核规则绑定文件路径、SHA-256 和页码或正文锚点。治疗资料仅保留行为症状与非药物管理原则，排除交错的药物表格、用药项和状态信息。审计通过用于本地医学科普演示。当前没有已入库的医学指南。

Alzheimer’s Association 的中文网页副本记录对应机构的英文主题链接，译文版本及使用许可仍待确认。WHO 的两份文件保留官方来源和条款记录。国家卫生健康委的两份资料已定位发布源，索引用途的许可范围仍待核验。[NIA 复用政策](https://www.nia.nih.gov/about/policies) · [NIA 官方简体中文资料](https://www.nia.nih.gov/health/alzheimers-and-dementia/alzheimers-disease-fact-sheet-simplified-chinese) · [Alzheimer’s Association 使用条款](https://www.alz.org/about/terms-of-use) · [WHO 网站使用条款](https://www.who.int/about/policies/terms-of-use)

[逐份审计 CSV](data/rag/processed/medical_knowledge_audit.csv) · [逐份审计 JSON](data/rag/processed/medical_knowledge_audit.json)

## 本地索引与问答

- 文本规范化后清理导览、页码和页眉，按原始 PDF 页码以及句段边界切分。每段关联稳定的文档 ID、段落顺序和主分类。来源回溯使用原始文件页码。
- 使用 multilingual-e5-small 的固定量化 ONNX 版本在 CPU 计算 384 维向量，Chroma 持久化存储并执行余弦近邻搜索。中文查询可通过双语术语扩展检索英文来源。术语只用于排序，提供给用户的证据取自批准正文。[E5 模型卡](https://huggingface.co/intfloat/multilingual-e5-small) · [量化模型版本](https://huggingface.co/Xenova/multilingual-e5-small/tree/761b726dd34fb83930e26aab4e9ac3899aa1fa78)
- 每次构建先写入独立索引并校验片段数量，再切换 `active.json`。线上 API 读取已发布的清单。只执行审计时，已有发布版本继续提供检索。
- 科普问答采用抽取式 RAG。系统从检索结果中选择符合分数和问题要点条件的原文片段，附上来源，证据不足时提示不确定。个人诊断和用药问题回退为就医提示。该版本无需生成式 LLM，英文证据按原文呈现。
- 检索器通过 `Retrieval` 协议接入问答，后续可扩展 BM25、混合排序、Reranker 或替换 Embedding。用户资料、家庭记忆和其它知识目录均处于本次导入范围之外。

## 接口与页面

接口前缀为 `/api/v1/knowledge`。沿用 P1 的会话认证，家属和研究管理端可访问。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/status` | 发布版本、当前索引状态、模型、文档数、片段数和分类。 |
| GET | `/documents` | 分页资料清单。支持按分类和审核状态筛选。 |
| GET | `/documents/{document_id}` | 查看来源地址、机构、日期、许可和审核说明。 |
| POST | `/retrieve` | 提交 `query`、可选 `category` 和 `top_k`。返回来源片段、标题、页码、机构、分数和耗时。 |
| POST | `/answer` | 返回原文证据、证据不足状态或个人问题就医提示。 |

真实业务模式在原有 `/knowledge` 路由显示索引状态、审核列表、检索与问答、来源弹窗和空状态。Dashboard 读取真实医学索引摘要。P0 离线演示入口仍使用有标识的演示数据。

## 文件清单

| 文件 | 内容 |
| --- | --- |
| `backend/app/rag/{extract,build,embedding,queries,retrieve,settings}.py` | 资料审计、文本和页码处理、向量构建、术语匹配、本地检索与问答。 |
| `backend/app/rag/medical_sources.json` | 逐份审核规则与官方来源绑定。 |
| `backend/app/api/knowledge.py`、`backend/app/main.py` | REST 接口、请求验证、访问控制和路由注册。 |
| `backend/requirements-rag.txt`、`backend/Dockerfile`、`compose.yaml` | 解析和向量依赖，API 容器挂载发布产物。 |
| `frontend/src/api/{index,medicalKnowledge}.ts`、`frontend/src/router/index.ts` | Axios 接入及保留原路由。 |
| `frontend/src/views/knowledge/MedicalKnowledge.vue`、`frontend/src/views/dashboard/AiCareStatus.vue` | 医学知识库页面和 Dashboard 真实状态。 |
| `backend/app/rag/evaluate.py`、`backend/tests/fixtures/medical_*.jsonl`、`backend/tests/{test_p1,test_rag}.py` | 双语问题集、评估、真实会话接口与证据筛查测试。 |
| `data/rag/README.md`、`data/rag/{processed,chunks,indexes,eval}/` | 操作说明、实际审计、片段、索引和评估产物。原件和生成的数据仍在仓库忽略范围内。 |

## 本机启动与验证

本工作区已有 P1 的本地环境配置和已发布索引。若需重建，按 [RAG 目录操作说明](data/rag/README.md) 安装依赖、准备模型和构建。在项目根目录启动 Compose，并在另一个 PowerShell 终端启动 Vue。

```powershell
wsl -d Ubuntu -u root --cd /mnt/d/Projects/Apps/zhihuiyanglao -- docker compose up --build
```

```powershell
Set-Location frontend
npm run dev:api -- --host 127.0.0.1 --port 4312
```

打开 [专业知识库](http://127.0.0.1:4312/knowledge) 或 [OpenAPI 文档](http://127.0.0.1:8000/docs)。本机验证了 FastAPI、MySQL、Redis、登录权限、真实检索接口、Vue 页面、来源弹窗、无结果分类和证据不足流程。TypeScript、ESLint、Vue API 模式构建、17 个前端测试以及容器联调测试均通过。覆盖与局限见 [评估报告](P2_RAG_EVALUATION_REPORT.md)。
