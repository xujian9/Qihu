# 栖护 P10.6 智能陪伴质量与隔离验收

日期为 2026-12-09。隔离站已启动。专业中文说明与证据绑定、子题处理和语义续接已实施。本轮结果来自开发回归。独立盲评和真人体验验收待完成。

## 工程检查点与文件清单

工作区及其上级无 Git 元数据，无法创建 Git 提交。修改前在 `%LOCALAPPDATA%/Qihu/LocalTest/p106/checkpoint-20261209-190509/` 备份了预定的 12 个修改文件及 SHA-256 清单。它覆盖主要后端和页面文件，后续纳入的共享证据组件、简短复述规则及原始结果采集器未进入该检查点。新增文件可按下表识别。

| 文件 | 改动 |
| --- | --- |
| [care_explanation.py](backend/app/services/care_explanation.py) | 新增原文、片段 ID、中文说明和审校版本的绑定 |
| [grounded_reply.py](backend/app/services/grounded_reply.py)、[companion.py](backend/app/api/companion.py) | 保留核验后的引用原句，组装中文说明及授权记忆，检测漏选和短句复读 |
| [companion_routing.py](backend/app/services/companion_routing.py)、[care_graph.py](backend/app/agents/care_graph.py) | 用户纠正、亲属指代、混合澄清、按项记忆检索和 Agent 处理状态 |
| [companion_quality.py](backend/app/services/companion_quality.py)、[companion_text.py](backend/app/services/companion_text.py) | 拦截原样复读，允许向本机模型提供限范围的已验证话题标签 |
| [personalMemory.ts](frontend/src/api/personalMemory.ts)、[TextTurnEvidence.vue](frontend/src/components/common/TextTurnEvidence.vue)、[ElderCompanionChat.vue](frontend/src/views/companion/ElderCompanionChat.vue)、[FamilyMemoryChat.vue](frontend/src/views/memory/FamilyMemoryChat.vue) | 双端证据类型和原文展开 |
| [test_p43_reliability.py](backend/tests/test_p43_reliability.py)、[p106_development.json](backend/tests/fixtures/p106_development.json) | 证据、指代和开发题 |
| [p101_text_evaluation.py](scripts/local-test/p101_text_evaluation.py)、[p102_evaluation.py](scripts/local-test/p102_evaluation.py)、[p105_blind_packet.py](scripts/local-test/p105_blind_packet.py)、[p106_review_score.py](scripts/local-test/p106_review_score.py) | 逐题保存、源码快照、匿名配对、自动及人工评分记录 |

## 英文证据与适老中文

使用服务端维护的首批审校对照表 `p106-zh-v1`。每条中文都需要公共片段 ID 及原句精确匹配。模型选证路径先进行原有完整句、出处及覆盖核验，再由服务端生成已审校的中文展示。规则路径用实际入选的支持句做同样的核对。原始片段、证据编号、链接、页段及模型选取的原文均保留。未有审校条目的英文证据只提示查看原文。中文对照表目前覆盖 2 个片段和 4 句，实测命中其中 2 句。

| P10.5 显示 | P10.6 显示 | 证据 |
| --- | --- | --- |
| speak clearly and slowly, using short sentences | 跟长辈说话时，放慢一点，吐字清楚，尽量用短句。 | `comm-efebdb519b3f9b7ff521:3fc16b5ff4837dda` |
| Turn off the TV or radio if they distract the person from eating. | 如果电视或收音机让长辈吃饭分心，可以先关掉。 | `diet-5dcf72086a6b840e34e2:7d7f9d7f1d275c4b` |

P2 六份活动索引清单与隔离副本 SHA-256 一致，基线 262 段。逐轮记录含来源、核验结果及 `professional_explanations`。假片段、原文变更或支持句为空时，单测确认不会交付该条中文说明。

## 复杂问题与多轮陪伴

开发题 SHA-256 为 `25ab647597acb3457a70d496747c60ccae546c4ba5705726bfede1f40dcb8e78`。12 条对话和 8 个记忆状态，与既往题有复用。规则和本机模型分别运行同一题面。

| 情形 | 结果 |
| --- | --- |
| 短句交流和用餐电视干扰、同会话继续追问 | 两轮各交付两条直接支持，追问保留原子题 ID |
| 用户纠正为只问用餐 | 只保留用餐证据，不沿用被纠正的短句检索 |
| 同轮重复用餐问题 | 一项状态和一项交付 |
| 一项明确加一项说不清 | 先回答明确项，另一项标记需要澄清 |
| 孤单加用餐需求 | 同轮保留陪伴回应与专业中文说明 |
| 家庭记忆加专业问题 | 分别交付授权记忆和公开来源 |
| “她叫什么？”且没有可靠上文 | 询问是哪位家人，未召回个人资料 |
| 虚构女儿指代和两项家庭问答 | 同会话指代复用原子题 ID；两项家庭问题分别交付与标记缺证；撤销后旧内容未出现 |
| 缺证和紧急对照 | 缺证明确说明；紧急优先，模型未执行 |

子题记录保持规范化 ID，新增负责 Agent 字段。记忆按子题独立召回并在交付前复核。仅当同会话服务端的有效上下文能唯一指向同一位亲属时补全指代，权限判断仍走原记忆接口。分享授权、撤销及计划确认沿用原服务流程。

普通聊天只保存受限的短期话题标签。本机生成首轮交付了虚构小故事。下一轮“继续聊”实测只得到复述，校验已拦截并交付同话题提示，模型没有续写具体情节。切换养花话题仍触发通用降级。8 个记忆状态和计划确认检查完成。开放式主语省略、多句语义拆分及真实用户觉得是否自然仍需扩大验证。

20 轮最终模式为自由生成 1、AI 选证后摘录 9、模型后降级 2、纯规则 8。实测生成和自动化测试中的 Provider 替身分别记录。付费模型 API 调用为零。

## 性能与资源

维持 P10.5 的公开索引预加载和同版本实例复用。分别用全新 Python 进程测同一双子题，单次首问和八次热查询。未清除操作系统缓存。发布库原文件未变，各次保留相同两条来源。

| 场景 | P10.5 首问／热查询平均 | P10.6 首问／热查询平均 | P10.6 服务就绪前预加载 |
| --- | ---: | ---: | ---: |
| 新进程，未预加载 | 3,992.97／35.08 ms | 4,476.50／29.03 ms | — |
| 新进程，预加载 | 25.24／24.68 ms | 34.74／33.43 ms | 3,802.68 ms |
| 重启后首次查询，预加载 | 27.64／27.26 ms | 30.91／24.99 ms | 3,811.42 ms |

P10.6 未预加载的首问中，ONNX 加载 1,686.87 ms、Chroma 初始化 2,736.21 ms、向量查询 27.54 ms、排序 1.38 ms、原文校验 0.05 ms、检索组装 0.80 ms。最终在线隔离服务的真实启动日志记录预加载 3,087.78 ms。性能有波动，未证明新版本首问更快。

12 条对话的 HTTP 平均／P95 为规则 145.36／218.78 ms、本机模型 1,138.88／1,966.74 ms。模型实际调用 9 次，模型平均／P95 为 1,334.22／1,957.40 ms。首轮双子题的服务端记录含 Agent 调度估算 23.19 ms、RAG 37.14 ms、提示求值 441.84 ms、解码 299.96 ms、交付复核 13.10 ms。本机模型 CPU 累计 40.61 秒，采样 RSS 峰值约 1.19 GiB，共 224 次。和 P10.5 的对话样本只有部分重合，此处的模型和 HTTP 结果不作同题速度提升结论。

逐轮和逐次原始文件在 `%LOCALAPPDATA%/Qihu/LocalTest/p106/`，包括 `p106-verified.json`、`p106-rule-verified.json`、`memory-reference.json`、`cold-unwarmed.json`、`cold-warmed.json` 和 `restart-warmed.json`。

## 界面、回归与待验收

Chrome 1440 px 和 Edge 390 px 使用真实隔离账号与真实 API，通过中文正文、原文展开及编号显示。页面无横向溢出，正文分别为 21 px 和 18.5 px，发送按钮实测 48 px，有家庭合照、语言选择、视频未开放状态及今日安排入口。实体语音输入与朗读反馈、紧急联系入口的真人可用性、授权视频服务和适老阅读理解仍待人工验收。

最终后端 168 项、前端 45 项通过。Ruff、ESLint、TypeScript 和生产构建通过。构建有既有 RTC 包体积提示。后端完整回归覆盖 P2、P3、P4、P7、P8、P9 和本机对话。两端网页及隔离后端就绪检查均返回 HTTP 200。 [老人端](http://127.0.0.1:4324/elder/companion) · [家属端](http://127.0.0.1:4324/family/dashboard)

独立评测工具以 12 个开发题配成 24 条匿名回答，成功保存题面、引用、检查结果及待补人工分数。尚无独立出题或评分人员，正式盲评待执行。 [独立评测说明](P10_6_BLIND_REVIEW.md)
