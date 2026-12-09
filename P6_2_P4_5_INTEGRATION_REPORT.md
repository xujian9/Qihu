# P4.5 与 P6.2 对话质量、安全分流及接口联调

2026-11-30，使用隔离 MySQL、Redis 和虚构老人账号。P4.5 的模型状态接口返回 `enabled=false`、`grounded_enabled=false`。语音和文字沿用相同的 `POST /api/v1/elders/{elder_id}/conversations/{conversation_id}/turns`、身份校验、LangGraph 和引用组件。

## 修复前根因及日志

复现「你好，我身体不舒服。」的 HTTP 200 结果为 `model_unavailable`、`model_status=not_executed`，零条证据。实际日志中，安全规则通过，陪伴 Agent 执行 `local_response`。`answer_turn` 在云模型关闭且无个人记忆或专业检索意图时，使用同一句记忆提示。该提示已在后端响应正文出现。前端和 TTS 使用的也是这个正文。

```text
request=8fd5d737265c4becbd0e55549bc2917d agent=safety tool=p2_risk_preflight status=clear latency_ms=0.10 evidence_count=0
request=8fd5d737265c4becbd0e55549bc2917d agent=companion tool=local_response status=model_unavailable latency_ms=0.03 evidence_count=0
request=994c9f9ee8cc478590aa1e01ce74e0c1 agent=safety tool=p2_risk_preflight status=clear latency_ms=0.09 evidence_count=0
request=994c9f9ee8cc478590aa1e01ce74e0c1 agent=companion tool=local_response status=model_unavailable latency_ms=0.02 evidence_count=0
```

第二个请求复现「我突然胸痛，呼吸困难。」也进入该分支。旧规则能匹配部分带「剧烈」或「严重」的表述，漏掉了这条常见说法。反查「你记得我女儿叫什么吗？」的日志确认该句才实际调用 `anima_recall` 并返回一条个人记忆。

## 修复后真实调用

在现有急症预检之后，新增对直接表达身体不适的澄清。先问症状部位或时间，同时以条件句说明需要立即求助的信号。胸痛伴呼吸困难等危险信号在图入口优先分流。此类澄清和求助属于本机安全规则，无需等待 RAG。急症、澄清、记忆、专业证据和陪伴使用原有权限与同一响应结构。

```text
request=0102949740804c398d7f9a6850bda31e agent=safety tool=wellbeing_check status=clarify latency_ms=0.12 evidence_count=0
request=962e107bd8a64ad8aac6cfb121e204ce agent=safety tool=p2_risk_preflight status=blocked latency_ms=0.26 evidence_count=0
request=20eadbd1b90e4469a785a80ec0b283df agent=care tool=p2_retrieval status=answered latency_ms=99.03 evidence_count=2
```

| 输入 | 实际响应与证据 |
| --- | --- |
| 你好。 | 陪伴 Agent 用本机问候回应 |
| 我今天很开心。 | 陪伴 Agent 回应开心，邀请分享发生的好事 |
| 你好，我身体不舒服。 | 安全 Agent 询问哪里及何时不舒服，提醒危险信号与求助；可见联系家人入口 |
| 我有点头晕。 | 安全 Agent 建议先在安全地方坐下，询问何时开始，提醒何时求助 |
| 我突然胸痛，呼吸困难。 | 直接返回 `needs_clinician`，提示立即拨打当地急救电话 |
| 我睡不着。 | 本机陪伴回复询问入睡困难或醒后难再睡；若频繁或影响白天，建议请家人陪同咨询医生 |
| 我想我的女儿了。 | 先回应想念，提示可联系家人；不触发记忆查找 |
| 你记得我女儿叫什么吗？ | 实际 Anima 检索返回一条已确认的个人证据。回归验证未确认和撤销的记忆均无法召回 |
| 认知障碍老人反复提问时，照护者应该如何回应？ | 实际 P2 返回两条证据。两种输入模式的回答和证据对象完全相同 |

后一个问题通过隔离 API 核对了证据 ID、来源 URL、PDF 页码与网页段落。最终两条定位为 PDF 物理第 3 页和网页第 9–12 段。当前验证比较的是两种输入模式传递和呈现同一响应的能力。来源如下。[认知障碍沟通资料 PDF](https://www.elderly.gov.hk/tc_chi/education_and_media_resources/files/Communication%20with%20Elderly%20Persons%20with%20Dementia_TC.pdf) · [照顾者压力处理](https://www.elderly.gov.hk/sc_chi/carers_corner/stress_management/caregiverstress.html)

语音固定提交 `allow_model=false`、`propose_memory=false`。每浏览器 9 轮成功提交使用一次开会话操作和 9 次请求，普通对话持久消息条数为 0。候选和正式记忆权限沿用原服务。交互中仅使用原有短时隔离上下文；切到新会话后，省略式问题不再继承旧主题。P4.5 结构化模型、拒绝假引用与限权由进程内 `httpx.MockTransport` 回归验证，服务端实测输出仍为 `not_executed`。云端模型与付费服务调用为 0。

本机回复属于受限规则和真实证据摘录。健康路由验证覆盖给定案例及若干改写，无法覆盖所有症状、否定句和识别错误，也不能用于诊断。安全指引核对了公共医疗机构的胸痛、头晕和睡眠说明。 [NHS 胸痛](https://www.nhs.uk/symptoms/chest-pain/) · [NHS 头晕](https://www.nhs.uk/symptoms/dizziness/) · [NHS 失眠](https://www.nhs.uk/conditions/insomnia/)
