# P2 医学 RAG 资料复核报告

2026 年 11 月 23 日复核了全部 37 份资料。此前暂缓的 31 份中，1 份正式行政文件获准收录指定正文，30 份继续暂缓。28 份暂缓文件可追溯到权威或专业机构，具体待核事项包括索引用途、译本权利、版本和正文范围。另 2 份为引用权威来源的本地非官方概要，需要核实概要自身的作者、许可与医学审校记录。

## 六项审核维度

| 维度 | 复核规则 |
| --- | --- |
| 来源权威性 | 记录实际发布机构或被引用机构。专业机构署名、第三方译文和非官方概要分别核对。 |
| 原始网址可验证性 | 区分正式原文、政府正式转发、相关官方主题页及仅能验证的参考来源。遇到访问受限时记录替代核对链接。 |
| 文档完整性 | 记录可提取正文、原始页码、空白页和缺失章节。DOCX 以段落结构定位。 |
| 医学内容时效性 | 分开记录网页日期、副本标注的审核日期、正式发文日期、实施日期与版本。药品、检测和统计数据单独核对。 |
| 版权与使用许可 | 记录公开领域正文、行政文件正文、有限摘录、须书面许可和译本权利待核。 |
| RAG 索引准入 | 核实用途、正文范围、完整性、时效与关联文件 SHA-256，记录暂缓理由、解除条件及批准页范围。 |

37 份原件全部保留，36 份 PDF 和 1 份 DOCX 的 SHA-256 复核一致。3 份协会 PDF 各有 1 个空白页。WHO《老年人精神健康》DOCX 缺少官网最后的世卫组织应对章节和参考文献。未发现文件哈希或规范化正文完全相同的资料。发布时也检查跨文档的规范化片段重复。跨语言及局部内容重叠纳入人工审查。

## 来源及许可依据

- WHO 中文页面《痴呆》和《老年人精神健康》的页面日期分别是 2026-10-26 和 2026-07-20。本地副本日期仍未确认。网站条款明确覆盖研究或私人学习的摘录，当前全文索引和向应用用户展示片段的用法需确认适用许可。[痴呆事实清单](https://www.who.int/zh/news-room/fact-sheets/detail/dementia/) · [老年人精神健康事实清单](https://www.who.int/zh/news-room/fact-sheets/detail/mental-health-of-older-adults) · [WHO 网站条款](https://www.who.int/about/policies/terms-of-use) · [WHO 出版物版权政策](https://www.who.int/about/policies/publishing/copyright)
- Alzheimer’s Association 是专业发布机构。23 份本地中文网页打印版均可定位相应英文主题页面，中文版本和译本授权仍需核验。协会条款要求复用取得许可，并明确翻译、改编审批条件。[协会使用条款](https://www.alz.org/about/terms-of-use)
- NIA 允许复用适用公开领域政策的自有正文。两份暂缓文件对应英文原文，本地中文译者、译本权利及医学表达仍须核实。[NIA 复用政策](https://www.nia.nih.gov/about/policies) · [轻度认知障碍](https://www.nia.nih.gov/alzheimers/topics/mild-cognitive-impairment) · [路易体痴呆](https://www.nia.nih.gov/health/what-lewy-body-dementia)
- WS/T 875—2026 的本地 PDF 与官版字节不同，7 页规范化抽取文本逐页一致。标准自 2026-09-01 实施。推荐性行业标准附件的全文索引和证据展示使用范围仍待确认。[卫健委标准通告](https://www.nhc.gov.cn/cms-search/xxgk/getManuscriptXxgk.htm?id=bc137ea10a084a9e87ed57902be81cb5)
- 国卫老龄发〔2024〕42 号由 15 部门联合印发，按《著作权法》第五条第一项的行政文件依据收录可核对的政策正文。选取 PDF 第 2、3、4、7、8、9 页指定段落，规范化对照中国政府网转发文本均匹配。网站版式、图表和跨页残句未收录。[中国政府网正式转发](https://app.www.gov.cn/govdata/gov/202501/04/523309/article.html) · [国家版权局《著作权法》](https://www.ncac.gov.cn/xxfb/flfg/flfg_532/202103/t20210309_50530.html)

## 增量索引与验收

从 6 份／95 段增至 7 份／101 段。增量发布复用 95 个向量，只为获准政策正文计算 6 个新向量。其后的元数据更新复用全部 101 个向量。政策证据用于政策意图或用户显式选择「卫生政策」的查询，普通医学检索保留原语料范围。

Ruff、TypeScript、ESLint 和 API 模式构建通过，后端真实接口 6 项、前端 17 项测试通过。浏览器验证了 WHO 来源权威和暂缓准入可以同时展示，政策答案可追溯到原始 PDF 第 4 页。详细评测包含原有题集的前后对比和新增的政策题。

[37 份审计 CSV](data/rag/processed/medical_knowledge_audit.csv) · [审计 JSON](data/rag/processed/medical_knowledge_audit.json) · [前后评测](P2_RAG_EVALUATION_REPORT.md)

## 此前暂缓的 31 份逐件结果

### 权威或专业机构可追溯，许可或译本待核

| 序号 | 原始文件 | 前次与本次核查确认的暂缓原因 | 入库条件或本次获准范围 |
| ---: | --- | --- | --- |
| 1 | [Donanemab 获批用于治疗早期阿尔茨海默病 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/treatments/donanemab) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对适应证、批准地区、风险监测及当前监管版本。排除第 10 页空白页。 |
| 2 | [Lecanemab获批用于治疗早期阿尔茨海默病 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/treatments/lecanemab-leqembi) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对批准地区、给药规格和风险警示，保留版本日期并排除个体用药建议。 |
| 3 | [世界卫生组织 痴呆.pdf](https://www.who.int/zh/news-room/fact-sheets/detail/dementia/) | WHO 网页条款明确覆盖研究或私人学习的摘录，本项目的全文索引和用户端证据展示范围待确认。 | 确认该网页有适用许可或取得明确授权，再对照当前官方中文正文、版本与页码并裁定允许范围。核对流行病学数字对应的数据年份和一般科普段落。 |
| 4 | [世界卫生组织 老年人精神健康.docx](https://www.who.int/zh/news-room/fact-sheets/detail/mental-health-of-older-adults) | WHO 网页条款明确覆盖研究或私人学习的摘录，本项目的全文索引和用户端证据展示范围待确认。 本地 DOCX 缺少后续应对章节和参考文献。 | 确认该网页有适用许可或取得明确授权，再对照当前官方中文正文、版本与页码并裁定允许范围。核对参考文献和段落定位，只读入与本知识库主题相关的范围。 |
| 5 | [中国卫生院行业标准.pdf](https://www.nhc.gov.cn/cms-search/xxgk/getManuscriptXxgk.htm?id=bc137ea10a084a9e87ed57902be81cb5) | 正式推荐性卫生行业标准，发布日期与实施日期已核实。标准附件全文索引与证据展示的使用依据仍需单独确认。 | 取得覆盖标准附件全文索引和片段展示的明确许可或适用依据。复核官方 PDF 页序、表格与专业机构适用范围。 |
| 6 | [亚裔美国人_太平洋岛民与阿尔茨海默病 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/how-alzheimers-impacts-different-groups/asian-americans-pacific-islanders) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对调查年份、美国样本与人群定义，避免把该人群统计转用于中国老人。 |
| 7 | [亨廷顿舞蹈症（HD） _症状与治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/what-is-dementia/types-of-dementia/huntington-s-disease) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对疾病名称与遗传表述，区分症状管理和治愈。 |
| 8 | [什么是轻度认知障碍？_美国国家老龄研究所.pdf](https://www.nia.nih.gov/alzheimers/topics/mild-cognitive-impairment) | NIA 正文复用政策已定位。中文译者、译本权利及正文准确性尚未核实。 | 取得可核验的官方中文版，或核实译者、译文权利与 NIA 要求的署名声明，由具备医学能力的双语审核者复核正文。核对官网当前版本，排除网页横幅、导航和引用外部材料。 |
| 9 | [克雅氏病（CJD） _症状与治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/what-is-dementia/types-of-dementia/creutzfeldt-jakob-disease) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对疾病亚型、病程及转诊表述，排除其他疾病的推荐卡片。 |
| 10 | [后皮层萎缩（PCA） _症状与治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/what-is-dementia/types-of-dementia/posterior-cortical-atrophy) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对视觉空间症状与潜在病因的表述，区分症候群和病因。 |
| 11 | [唐氏综合征与阿尔茨海默症 _症状与治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/what-is-dementia/types-of-dementia/down-syndrome) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对年龄、风险统计口径与筛查建议，避免把关联写成个人预后。 |
| 12 | [处理他人记忆问题的10个步骤 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/10-steps) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对十步内容是否齐全，并区分美国就医和求助资源的适用范围。 |
| 13 | [帕金森病 痴呆症 _症状与治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/what-is-dementia/types-of-dementia/parkinson-s-disease-dementia) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对帕金森病痴呆与路易体痴呆的鉴别表述，排除个体诊断规则。 |
| 14 | [应对治疗方案 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/treatments/navigating-treatment-options) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对药物及可及性段落的当前版本与地域范围。排除第 11 页空白页。 |
| 15 | [正常压力脑积水（NPH） _症状与治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/what-is-dementia/types-of-dementia/normal-pressure-hydrocephalus) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对诊断评估与转诊表述，避免承诺干预可以逆转所有症状。 |
| 16 | [混合性痴呆症 _症状与治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/what-is-dementia/types-of-dementia/mixed-dementia) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对混合病理及例示，和已索引 NIA 痴呆概览去除重合片段。 |
| 17 | [痴呆症与阿尔茨海默病：有什么区别？_alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/difference-between-dementia-and-alzheimer-s) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对综合征与病因的定义边界，和已索引 NIA 疾病概览去除重合片段。 |
| 18 | [睡眠变化的治疗方法 _阿尔茨海默病协会-alz.org.pdf](https://www.alz.org/alzheimers-dementia/treatments/for-sleep-changes) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对非药物措施与药物段落，面向家属的科普只纳入审定的通用措施。 |
| 19 | [科萨科夫综合征 _症状与治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/what-is-dementia/types-of-dementia/korsakoff-syndrome) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对与硫胺素缺乏的关系和急症表述，排除自行治疗建议。 |
| 20 | [血管性痴呆 _症状与治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/what-is-dementia/types-of-dementia/vascular-dementia) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对与血管性认知障碍的用语及适用范围，与本地非官方概要和 NIA 重合内容去重。 |
| 21 | [行为治疗 _阿尔茨海默病协会-alz.org.pdf](https://www.alz.org/alzheimers-dementia/treatments/treatments-for-behavior) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对行为管理步骤，复核药物、风险与更新版本，和 NIA 行为管理段落去重。 |
| 22 | [记忆、认知及痴呆相关行为的药物 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/treatments/medications-for-memory) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。对照当前来源复核药品清单、药物警示和地区适用性，排除可被当成用药方案的段落。 |
| 23 | [路易体痴呆：病因、症状与诊断 _美国国家老龄研究所.pdf](https://www.nia.nih.gov/health/what-lewy-body-dementia) | NIA 正文复用政策已定位。中文译者、译本权利及正文准确性尚未核实。 | 取得可核验的官方中文版，或核实译者、译文权利与 NIA 要求的署名声明，由具备医学能力的双语审核者复核正文。核对官网当前版本，排除网页横幅、导航和引用外部材料。 |
| 24 | [阿尔茨海默病与痴呆症的10个早期迹象和症状 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/10_signs) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对十条迹象齐全，每条保留语境，与现有阶段和症状段落去重。 |
| 25 | [阿尔茨海默病与痴呆症诊断的医学检测 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/diagnosis/medical_tests) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。复核各类检测及批准状态的日期，区分筛查、诊断和分型。 |
| 26 | [阿尔茨海默病阶段——痴呆症早期、中期、晚期症状 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/stages) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对阶段及个体差异描述，与已索引 NIA 中文阶段资料去除重合片段。 |
| 27 | [阿杜卡努单抗已停止作为阿尔茨海默病治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/treatments/aducanumab) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。保留停用事件及日期的历史语境，复核不同地区状态。排除第 7 页空白页。 |
| 28 | [额颞叶痴呆（FTD） _症状与治疗 _alz.org-alz.org.pdf](https://www.alz.org/alzheimers-dementia/what-is-dementia/types-of-dementia/frontotemporal-dementia) | 对应协会官网英文主题。中文打印副本的版本与翻译身份未核实，缺少索引和展示书面许可。 | 取得覆盖本地向量索引和原文片段展示的书面许可，并确认中文译本获权利方批准。核对行为变异与语言亚型，和已索引 NIH 额颞叶疾病手册去除重合片段。 |

### 本地非官方概要

| 序号 | 原始文件 | 前次与本次核查确认的暂缓原因 | 入库条件或本次获准范围 |
| ---: | --- | --- | --- |
| 29 | 01_阿尔茨海默病发展阶段_中文概要_非官方.pdf | 概要不是所引用机构发布的原文。作者、版本、审校及授权没有独立依据。 | 确认原创作者和版权授权，逐条对照引用并完成具名医学审校，再去除与同主题权威原文的重合正文。 逐条核对阶段与个体差异，与已入库 NIA 官方中文阶段资料比对。 |
| 30 | 02_血管性痴呆_中文概要_非官方.pdf | 概要不是所引用机构发布的原文。作者、版本、审校及授权没有独立依据。 | 确认原创作者和版权授权，逐条对照引用并完成具名医学审校，再去除与同主题权威原文的重合正文。 核对血管性认知障碍用语，与 NIA 概览及协会相应主题去重。 |

### 本次指定正文获准

| 序号 | 原始文件 | 前次与本次核查确认的暂缓原因 | 入库条件或本次获准范围 |
| ---: | --- | --- | --- |
| 31 | [国家卫生健康委等15个部门关于联合印发《应对老年期痴呆国家行动计划（2024-2030年）》的通知.pdf](https://app.www.gov.cn/govdata/gov/202501/04/523309/article.html) | 前次已查明文号和来源，但尚未完成行政文件使用依据与索引正文范围核验。 | 已完成行政文件身份、正文版本和许可适用范围核验。仅批准第 2、3、4、7、8、9 页指定正文。已满足当前政策正文索引范围。扩大范围时逐页重新核对，网站版式和图表不在本次批准范围内。 |

