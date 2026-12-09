# P3.1.1 模型接入报告

2026-11-26。隔离环境通过阿里云百炼 OpenAI 兼容 Chat Completions 接通真实 `qwen-plus`。响应仅返回模型 ID，未提供独立快照版本。隔离进程用 `COMPANION_LLM_BASE_URL`、`COMPANION_LLM_MODEL`、`COMPANION_LLM_API_KEY` 配置，凭据未写入源码、实际部署环境或报告。 [百炼接口](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions) · [结构化输出](https://help.aliyun.com/zh/model-studio/qwen-structured-output)

两端共用 `POST /api/v1/elders/{elder_id}/conversations/{conversation_id}/turns`。普通聊天由模型生成。专业、个人和混合问答由模型选择证据 ID，服务端校验后显示原文、来源与定位。P2 原有 `/knowledge/answer` 和 `/knowledge/agent-query` 保持摘录体制。老人端优先短答，家属可查看更多证据。上一轮问题支持简单追问，证据型追问重新检索并鉴权，完整历史不进入上下文。

个人记忆须经确认，并通过服务端对象、版本和权限校验。家属查看权与模型处理权分别授予。两端每轮主动选择是否调用模型，输入按专业、个人和混合意图路由。风险或证据不足时走原有安全分流或缺证反馈。模型返回后再次核对登录、事实版本和授权，撤销中的迟到结果会丢弃。规则型路由可能误判复杂语句，已发出的云请求无法撤回。

| 主要文件 | 变更 |
| --- | --- |
| `backend/app/api/companion.py`、`services/companion_routing.py` | 双端路由、证据绑定、回退和复核 |
| `backend/app/services/companion_text.py`、`agents/contracts.py` | 复用模型适配器，记录模型与耗时，规范模型故障 |
| `backend/app/api/memory.py`、`services/personal_memory.py`、`models/entities.py`、`schemas/contracts.py` | 模型分享授权和查询范围 |
| `backend/migrations/versions/20261125_02_memory_model_scope.py` | 模型处理权限默认关闭 |
| `frontend/src/views/companion/Companion.vue`、`ElderMemory.vue`、`frontend/src/views/memory/FamilyMemoryChat.vue`、`components/common/TextTurnEvidence.vue`、`api/personalMemory.ts` | 双端问答、模型同意、来源展示、家属授权 |
| `backend/tests/test_p311_provider.py`、`test_p31_memory.py` | 故障、权限、引用与追问回归 |
