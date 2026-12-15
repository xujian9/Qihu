# 功能与实际验收状态

本表审核范围为 2026-12-15 本机工作区。后期影子模型、分阶段验收、P11 跨轮追踪和 P5.6 等有本地未提交实现。仅拉取文档整理提交不会自动获得这些改动。状态限于证据覆盖的使用方式。

| 阶段 | 功能及状态 | 代码、依赖和验收证据 | 限制 |
| --- | --- | --- | --- |
| P1 | 已实现且验收通过 · 老人端和家属端基础业务 | [Vue 路由](../frontend/src/router/index.ts)、[FastAPI 装配](../backend/app/main.py)、MySQL 与 Redis。[回归记录](../P1_TEST_REPORT.md) | 用户须登录并绑定正确老人，演示模式仅用于虚构资料。 |
| P2 | 已实现且验收通过 · 6 库 537 片段（含 P2.8 认知障碍专项扩充）及来源核验 | [RAG 实现](../backend/app/rag/)、Chroma。[六库验收](../P2_FINAL_RAG_ACCEPTANCE_REPORT.md) · [P2.8 扩充报告](../P2_8_DEMENTIA_COVERAGE_EXPANSION_REPORT.md) | Git 仅保存来源清单、目录与评测集。时间定向中文细粒度原文与复杂跨库 Top-1 抽取仍有覆盖限制。 |
| P3 | 已实现且验收通过 · 本人确认、逐条分享、更正和撤销 | [记忆 API](../backend/app/api/memory.py)、Anima Brain/SQLite、业务数据库。[P3 验收](../P3_1_1_ACCEPTANCE_REPORT.md) | 撤销无法回收屏幕截图或外部副本。 |
| P4 | 已实现且验收通过 · 规则安全优先与多 Agent 协作 | [LangGraph](../backend/app/agents/care_graph.py)。[集成验收](../P4_3_ACCEPTANCE_REPORT.md) | 紧急提示不等于已联系家属或救援；生成模型无授权写入权。 |
| P5 早期 | 已实现且验收通过 · 0.6B LoRA 工程冒烟 | PEFT、Colab T4。[冒烟报告](../P5_2_FINAL_ACCEPTANCE.md) | 四步工程训练与正式数据质量审核各自独立。 |
| P5 4B | 已实现且验收通过 · 训练归档、冻结 40 条实验测试 | Qwen3-4B NF4、LoRA、独立评测；本地报告 `docs/P5_QWEN3_4B_FORMAL_ACCEPTANCE.md`。 | 路由 37/40，安全召回 7/8，严格 JSON 39/40。安全未获正式接管准入。 |
| P5.1–P5.3 | 已实现且验收通过 · 影子执行、T4 与 Windows CPU/Vulkan | [候选接口](../backend/app/services/intent_shadow.py)、llama.cpp；本地 `docs/P5_3_STAGE3_WINDOWS_4B_ACCEPTANCE.md`。 | span 不一致会拒收；4B 影子候选不参与正式决策。 |
| P5.4–P5.6 | 已实现且验收通过 · 本地基座聊天、双端多轮、队列取消和子进程恢复 | [模型客户端](../backend/app/services/companion_text.py)、[P5.6 实测](QIHU_P5_6_LONG_DIALOGUE_ACCEPTANCE.md)。 | 单执行槽、单等待槽；多 worker、长时间运行及重启机器后恢复待验证，近期源码待单独审查与入库。 |
| P6 | 已实现且验收通过 · 普通话固定音频、文字送入对话与本机朗读；已实现但待真实验证 · 实体设备的连续对话 | [媒体流](../backend/app/api/media_stream.py)、Vosk、Windows TTS。[浏览器语音回归](../P6_2_REALTIME_VOICE_TEST_REPORT.md) · [设备清单](../P6_2_REAL_MIC_ACCEPTANCE_CHECKLIST.md) | 固定或虚拟输入与实体麦克风验收分别记录。 |
| P7 | 已实现且验收通过 · 有限的本地图像问答、照片权限和记忆复核 | [视觉服务](../backend/app/services/local_vision.py)、SmolVLM。[视觉验收](../P7_6_ACCEPTANCE.md) | 低质量图片会降级，身份、关系和诊断不从视觉推断。 |
| P7 音视频 | 部分实现 · 音色授权、RTC 适配和降级；尚未实现 · 已验收的动态数字人和亲属克隆音色 | [授权语音](../backend/app/services/authorized_voice.py)、[视频会话](../backend/app/services/video_session.py)。[RTC 验收边界](../P7_8_VIDU_RTC_ACCEPTANCE.md) | 接口与离线测试完成情况不能代表托管媒体流通过。 |
| P8 | 已实现且验收通过 · 照护计划、提醒、站内恢复及授权撤销；部分实现 · 推送展示确认 | [照护计划](../backend/app/services/care_planning.py)、MySQL、Service Worker。[提醒验收](../P8_6_REMINDER_ACCEPTANCE.md) | 推送服务接收、浏览器收到和用户实际看到是不同状态。 |
| P9 | 已实现且验收通过 · SenseVoice INT8 固定音频识别及确认交互；已实现但待真实验证 · 粤语紧急语音 | [粤语 ASR](../backend/app/services/dialect_asr.py)。[安全验收](../P9_3_CANTONESE_SAFETY_ACCEPTANCE.md) · [真人验收准备](../P9_4_REAL_CANTONESE_ACCEPTANCE_PREPARATION.md) | 已知漏判；口音、噪声或词义丢失时需要确认及手动求助。 |
| P10 | 已实现且验收通过 · 本机 0.6B、事实核验、复杂子问题检索和降级；已实现但待真实验证 · 独立盲评 | [事实核验](../backend/app/services/grounded_reply.py)。[质量诊断](../P10_6_3_QUALITY_ACCEPTANCE.md) · [盲评协议](../P10_4_BLIND_EVALUATION_PROTOCOL.md) | 开发回归不是独立盲评。未审核中文草稿继续保持待审核。 |
| P11 | 已实现且验收通过 · 多模态输入统一、单轮任务和证据；部分实现 · 跨轮追踪与完整真实设备联动 | [事件上下文](../backend/app/services/multimodal_context.py)、本机 `backend/app/services/session_trace.py`。[P11.1 验收](../P11_1_MULTIMODAL_ACCEPTANCE.md) | 语音确认及授权检查继续必要，实体设备、真实媒体 Provider 和多轮综合实测待完成。 |

[阶段历史索引](../IMPLEMENTATION_STATUS.md)保留原有开发记录；第五阶段本机实测验收、延迟/恢复数据、已知限制及待外部人工硬件验收项见 [FINAL_ACCEPTANCE_REPORT.md](../FINAL_ACCEPTANCE_REPORT.md) 与 [RELEASE_CHECKLIST.md](../RELEASE_CHECKLIST.md)。
