# 栖护 P1–P11 功能盘点与实际验收范围

从本机工作区源码、既有逐轮记录和隔离站就绪检查核对。2026-12-15 的隔离站健康接口实际返回 MySQL 与 Redis 正常。下表的真实验收限于相应记录覆盖的账户、设备、模型及场景。测试替身和实机输入单列。

| 阶段 | 状态与可查证据 | 业务断点与下一步 |
| --- | --- | --- |
| P1 双端与数据 | 已实现并通过真实验收。在 Vue 路由、`backend/app/main.py`、业务 API 和 Alembic 迁移中核实。已有 Chrome 双端、账号/老人归属、隔离 MySQL 与 Redis 验收。 | 本轮回归后需要做全流程重复操作与异常恢复。 |
| P2 专业 RAG | 已实现并通过真实验收。`backend/app/rag/`、`api/knowledge.py`、Chroma，六库 262 片段；见 `P2_FINAL_RAG_ACCEPTANCE_REPORT.md`。联合测试可返回原始来源和定位。 | 部分复杂跨主题问题缺直接证据，部分中文解释仍待人工审核。 |
| P3 记忆 | 已实现并通过真实验收。`services/personal_memory.py`、`anima_index.py`、`api/memory.py`；Anima Brain/SQLite 与业务库分工。既有确认、分享、更正、撤销和真实照片权限证据。 | 再次跑通老人操作到家属授权页面与撤销后的已展示内容。 |
| P4 多智能体与安全 | 已实现并通过真实验收。`agents/care_graph.py`、`api/companion.py`；LangGraph 配合独立高风险规则，`P4_3_ACCEPTANCE_REPORT.md` 与 P11 场景记录有隔离联调证据。 | 包括粤语紧急表达在内的输入质量有边界；不因语音丢失线索而判断为安全。 |
| P5 基座聊天与 LoRA | 已实现并通过真实验收。`services/companion_text.py`、`intent_shadow.py` 与 `scripts/local-test/start-chat4b.ps1`；Qwen3-4B 基座 llama.cpp/Vulkan；LoRA 只提供影子候选。P5.6 已实测 32 轮、排队取消、原生进程故障恢复。 | LoRA 安全召回 7/8，继续保留影子；独立验证整机恢复和长时间负载。 |
| P6 普通话语音 | 固定音频的 Vosk、真实浏览器确认、后端回复与 Windows TTS 已通过真实验收；实体麦克风及扬声器的连续对话已实现但尚未验收。`api/media_stream.py`、`services/local_asr.py`、`realtimeVoice.ts`。 | P11.5 的语音轮次主要验证规则、RAG 与只读安排；本轮补现代 4B 真生成、语音请求取消。 |
| P7 视觉与媒体 | SmolVLM 图片问答与照片权限已实现并通过有限场景的真实验收；`services/local_vision.py`、`photo_storage.py`。摄像头实时采集端到端尚未验收。RTC 和授权音色部分实现，已验收的托管数字人和亲属克隆音色未实现。 | 复验照片、撤销、权限与不确定结果；摄像头与外部服务另行核验。 |
| P8 家属照护 | 计划创建确认、提醒、站内恢复已实现并通过真实验收。`services/care_planning.py`、`care_notifications.py`、`views/elders/CarePlans.vue`。系统通知展示部分实现，Edge 有实际收据，Chrome 完全退出后的展示未证实。 | 实际浏览器检查家属授权到老人处理，以及家属状态回读与撤销。 |
| P9 粤语 | SenseVoice INT8、固定粤语音频、初稿核对与发送已通过真实验收；`services/dialect_asr.py`、`dialect_text.py`。粤语紧急语音与实体设备仍待真实验收。 | 保留原始错字、低可信提示与手动求助；单独记录首次识别、确认更正后的分流。 |
| P10 生成与证据 | 已实现并通过有限场景真实验收。`services/grounded_reply.py` 与 `companion_quality.py`；本机 0.6B 历史实测，本机 4B 普通陪伴已复验。独立人类盲评部分实现。 | 对更复杂生成继续逐条核验证据与未知事实；真实模型和证据摘录需分别记账。 |
| P11 融合与追踪 | 图片与文本、语音与 RAG、记忆与安排已通过隔离实测；`multimodal_context.py`、`session_trace.py`、`docs/P11_5_SCENARIO_ACCEPTANCE.md`。同轮多输入和实体设备联合测试仅部分覆盖。 | 补 4B 真实语音、视觉回归、同会话来源追踪、跨端撤销及业务全闭环。 |

本机 Windows、Chrome/Edge、MySQL、Redis、Chroma、Vosk、SenseVoice、SmolVLM、Windows TTS 与本地 llama.cpp 的验证顺序为语音、视觉、多模态、家属工作台、长期记忆、系统稳定性。人工设备条件和外部服务条件分别列出。P5 冻结资产、训练结果和安全授权保持原有边界。
