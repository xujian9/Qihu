# P4.5 当前架构审计

2026-11-29 · 栖护 · 开发前只读检查

当前工作目录没有 Git 元数据，`git status --short --branch` 无法读取分支或未提交状态。以现有文件与隔离站为检查范围。

| 状态 | 当前证据 |
| --- | --- |
| 已实现并可核对 | FastAPI 对话路由经过身份和会话归属校验，LangGraph 依次执行规则安全分流、规则路由、按需记忆与 P2 检索、陪伴输出与末端安全检查。隔离站 readiness 返回 MySQL 和 Redis 正常。P2 历史报告记录六库 262 片段。P3 查询确认状态、分享关系、当前版本及家属模型使用权，在回复前复查。 |
| 已实现且有缺口 | 历史隔离实测 Qwen-Plus 曾生成普通陪伴文字。专业、个人和混合输出由模型选 ID，再由服务端提供原文。现有 Provider 有 HTTP 超时和基础错误映射，缺少默认关闭的独立配置、测试账号白名单、共享预算、用量采集和可中止 HTTP 请求。 |
| 演示路径 | Vue Mock 模式有本机样例对话。P6.1 的语音界面复用原对话接口，测试替身触发的转写只覆盖事件链路。实体麦克风验收未完成。 |
| 尚待开发和验证 | 有证据约束的自然语言生成、结构化声明校验、模型用量与预算闸门、双端模型状态和取消。真实费用与本轮生成质量仍需独立批准后实测。 |

开发依据包括 [P2 来源验收](P2_7_2_ACCEPTANCE_REPORT.md)、[P3 真实模型边界](P3_1_1_ACCEPTANCE_REPORT.md)、[P4 规则与并发验收](P4_3_ACCEPTANCE_REPORT.md)、[对话路由](backend/app/api/companion.py)、[Provider](backend/app/services/companion_text.py) 及 [语音状态](P6_1_REAL_MIC_ACCEPTANCE_REPORT.md)。隔离启动器显式清空模型 URL、名称和密钥。未连接正式业务库。
