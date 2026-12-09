# P2.2 日常照护下载与质检报告

2026 年 11 月 23 日。原有 **19 份**，候选 **27 份**，新增落盘 **13 份**。候选中复用已有或不适用 **6 份**，待授权核实 **5 份**，下载失败 **2 份**，质检未保留 **1 份**。

## 实际落盘

| 编号 | 格式 | 解析 | 文件位置 |
| --- | --- | --- | --- |
| HK-01 | TXT | 授权正文完整提取为 UTF-8 | [HK-01_认知障碍症-生活之道.txt](data/rag/raw/caregiving_guides/routines_and_independence/HK-01_认知障碍症-生活之道.txt) |
| HK-02 | TXT | 授权正文完整提取为 UTF-8 | [HK-02_认知障碍症之处理行为问题.txt](data/rag/raw/caregiving_guides/behavior_and_refusal/HK-02_认知障碍症之处理行为问题.txt) |
| HK-03 | TXT | 授权正文完整提取为 UTF-8 | [HK-03_长者的餵食.txt](data/rag/raw/caregiving_guides/mealtime_help/HK-03_长者的餵食.txt) |
| HK-04 | PDF | PDF 原件可打开，双解析器结构校验 | [HK-04_護老小劇場-個人衞生篇-文字內容.pdf](data/rag/raw/caregiving_guides/personal_care/HK-04_護老小劇場-個人衞生篇-文字內容.pdf) |
| HK-05 | TXT | 授权正文完整提取为 UTF-8 | [HK-05_认识小便失禁.txt](data/rag/raw/caregiving_guides/toileting_and_continence/HK-05_认识小便失禁.txt) |
| NHS-01 | TXT | 授权正文完整提取为 UTF-8 | [NHS-01_Looking-after-someone-with-dementia.txt](data/rag/raw/caregiving_guides/personal_care/NHS-01_Looking-after-someone-with-dementia.txt) |
| NHS-02 | TXT | 授权正文完整提取为 UTF-8 | [NHS-02_Coping-with-dementia-behaviour-changes.txt](data/rag/raw/caregiving_guides/behavior_and_refusal/NHS-02_Coping-with-dementia-behaviour-changes.txt) |
| NHS-03 | TXT | 授权正文完整提取为 UTF-8 | [NHS-03_Living-well-with-dementia.txt](data/rag/raw/caregiving_guides/routines_and_independence/NHS-03_Living-well-with-dementia.txt) |
| NHS-04 | TXT | 授权正文完整提取为 UTF-8 | [NHS-04_How-to-help-someone-you-care-for-keep-clean.txt](data/rag/raw/caregiving_guides/personal_care/NHS-04_How-to-help-someone-you-care-for-keep-clean.txt) |
| NHS-05 | TXT | 授权正文完整提取为 UTF-8 | [NHS-05_How-to-support-someone-you-care-for-with-eating.txt](data/rag/raw/caregiving_guides/mealtime_help/NHS-05_How-to-support-someone-you-care-for-with-eating.txt) |
| CDC-01 | PDF | PDF 原件可打开，双解析器结构校验 | [CDC-01_Caregiving-Care-Plan-Form.pdf](data/rag/raw/caregiving_guides/care_planning/CDC-01_Caregiving-Care-Plan-Form.pdf) |
| CDC-02 | TXT | 授权正文完整提取为 UTF-8 | [CDC-02_Steps-for-Creating-and-Maintaining-a-Care-Plan.txt](data/rag/raw/caregiving_guides/care_planning/CDC-02_Steps-for-Creating-and-Maintaining-a-Care-Plan.txt) |
| VA-01 | PDF | PDF 原件可打开，双解析器结构校验 | [VA-01_Managing-Distress-Behaviors-in-Dementia.pdf](data/rag/raw/caregiving_guides/behavior_and_refusal/VA-01_Managing-Distress-Behaviors-in-Dementia.pdf) |

原版 PDF 3 份，授权网页 TXT 10 份。网页文字按原语言保存，并增加出处、版本说明和许可头。保留的 PDF 同时用 PyMuPDF 抽取和 pypdf 结构检查。抽样渲染了香港卫生署个人卫生资料第 2 页，核对如厕段落的可读性。版权核查与医学审校分开，新增资料全部标为待审。

## 失败、复用或暂缓

| 编号 | 结果 | 核查情况 | 关联原件 |
| --- | --- | --- | --- |
| HK-06 | 不适用 | 院舍操作含专业感染控制和移动，作为后续核验参考，优先收家庭来源。 | — |
| VA-02 | 质检未保留 | 取得 HTTP 200 的 PDF 响应，正文未能核实 VA 为作品制作方，许可证适用范围待核；未保存。 | — |
| VA-03 | 未取得原文 | Windows HTTPS 证书链验证失败；WSL DNS 解析失败。已保持正常证书校验。 | — |
| NIA-01 | 未取得原文 | 405 https://www.nia.nih.gov/health/alzheimers-and-dementia/tips-living-alone-early-stage-dementia curl: (22) The requested URL returned error: 405 | — |
| NIA-02 | 复用已有 | 相同标题原版手册已在照护目录，按主题标签引用。 | caregiving_guides/Caring for a Person With Alzheimer’s Disease.pdf |
| NIA-03 | 复用已有 | 同源译文候选，登记官方英文链接，不制造第二文件。 | caregiving_guides/阿尔茨海默病护理：洗澡、穿衣与梳理 _美国国家老龄研究所.pdf |
| WHO-01 | 复用已有 | 目录已有官方手册，新增照护标签，模块章节需审核。 | medical_knowledge/non_drug_care/WHO-05_iSupport_for_dementia_training_and_support_manual_for_carers_of_people_with.pdf |
| WHO-02 | 复用已有 | 主题与本地 iSupport 同一日常照护模块重叠，优先引用原手册。 | medical_knowledge/non_drug_care/WHO-05_iSupport_for_dementia_training_and_support_manual_for_carers_of_people_with.pdf |
| REF-01 | 待授权核实 | 所需书面复制许可待核。突出拒绝清洁和尊严。 | — |
| REF-02 | 待授权核实 | 复用申请待授权 | — |
| REF-03 | 待授权核实 | 复用申请待授权。PDF 路径月份不视作当前修订日期。 | — |
| REF-04 | 待授权核实 | 医院网站需单核，不能自动套用 nhs.uk OGL | — |
| REF-05 | 待授权核实 | 标准正文的机器索引、加工和展示权限待核。公开标准目录可核。推荐性地方标准正文复用及分块许可尚待确认。 | — |
| REF-06 | 复用已有 | 原目录已有对应中文网页打印本，复用原件主题标签。 | caregiving_guides/每日护理计划 _阿尔茨海默病协会-alz.org.pdf |

## 完整性与正式入库状态

- 对原目录 77 份资料和本次新增文件比较 SHA-256。用规范化四词组检查近似，Jaccard 达 0.65，或有至少 120 个公共四词组且较短文档包含率达 0.85 时暂缓落盘。该定量方法不判定跨语言改写或版次重叠；同源案例另由链接和标题核对。
- 对采集前全部 77 份原始文件复核 SHA-256，其中照护 19 份。新文件和旧文件哈希无交集。现有 Chroma 版本 20261123T124751-adf43fb5 保持 101 片段。活动清单、发布索引文件、历史分块及评测 JSON 共 21 项的 SHA-256 均一致。
- 真实日志记录每次网络请求、失败、重试、同源复用、落盘哈希与最终校验。PDF 图表、正文边界、风险表述及地域服务仍待逐份临床和用途审核。

[来源和授权台账](data/rag/caregiving_guides_sources.csv) · [真实执行日志](data/rag/caregiving_guides_collection_log.jsonl)
