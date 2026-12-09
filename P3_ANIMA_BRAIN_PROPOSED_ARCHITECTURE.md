# P3.0 推荐架构

推荐从 FastAPI 进程内 Python SDK 适配开始，保留现有 API、路由及授权入口。先实现文字陪伴、候选审核与可控检索。只在语音并发、CPU/GPU 隔离、进程重启影响通话或多机吞吐有实际需求时再评估独立服务。

```mermaid
flowchart LR
    Elder["Vue 老人端 · 文字陪伴"]
    Family["Vue 家属端 · 家庭记忆审核"]
    API["FastAPI · 现有同源会话"]
    ACL["业务授权 · 对象、用途、分享范围"]
    Companion["陪伴服务 · 回合、证据、风险规则"]
    Memory["个人记忆服务 · 管理、查询、审计"]
    SQL[("MySQL · 权威记录与 outbox")]
    Redis[("Redis · 会话 / 限流")]
    Adapter["Anima Python SDK 适配器"]
    SQLite[("每位老人独立 SQLite · 可重建投影")]
    P2["P2 专业知识工具 · 来源 / 风险 / 缺失"]
    Chroma[("六库 Chroma · 262 段基线")]
    Provider["文字模型 Provider · 独立配置"]
    Media["后续 WSS/RTC · 各自授权"]
    Graph["后续 LangGraph · Agent 协调"]
    Elder --> API
    Family --> API
    API --> ACL
    API --> Redis
    ACL --> Companion
    ACL --> Memory
    Companion --> Memory
    Companion --> P2
    Companion --> Provider
    Memory --> SQL
    Memory --> Adapter
    Adapter --> SQLite
    P2 --> Chroma
    Elder -. 用户选择语音或视频 .-> Media
    Media -. 文本回合 .-> API
    Graph -. 授权的个人工具 .-> Memory
    Graph -. 现有专业工具 .-> P2
```

## 层与持久化

- `api/memory.py` 保留业务入口并以用途隔离会话、候选、事实。新增陪伴回合与个人检索的服务边界。会话 API 按老人/家属实际授权读取，模型执行在数据库事务之外。入站限制长度和速率，出站校验证据、状态与引用映射。保留老人首页、相册和家属审核路径。
- `app/services/personal_memory.py` 管候选、事实、审计及投影，`app/integrations/anima_adapter.py` 统一对接公开 SDK/Engine。以明确的最小接口包住 SDK 版本。优先评估 `CompanionBrain.remember`、Engine 修订和词法检索；上游方法不接受业务事实 ID 作为 API 事实 ID，保存独立映射。切勿把 `CompanionBrain.chat` 当作隐私门禁。它即使在读/写受限策略下仍可能持久化回合和回执，个人索引仅接收明确确认的最少事实。首版由业务回合服务调用文本 Provider，Anima 提取规则可作参考，结构化提取器单独写候选。若确需评估 SDK 的 review 提取，先在隔离的临时测试环境验证来源、草稿持久化和关闭时删除，业务上线须再次确认。
- `MySQL` 以 `elder_id`、`fact_id`、`revision`、`source_message_id`、`actor_id`、`consent_revision` 保持可追溯。作用域从数据库关系和用途生成。一个老人映射一个随机存储名与上游 owner/character 对。不同家属使用不同授权访问同一事实记录。私密原文不进入共享投影；必要时按可见性进一步拆分投影或只走 MySQL。禁止后端向未授权调用方泄露上游 ID、相似度、原话或路径。
- `Redis` 保留会话和限流，可辅助手持幂等键、租约以及失效通知，原文和权威状态归 MySQL。outbox 同事务写入，按用户与业务版本防重复/旧消息反转，失败可重试和重建；SQLite 使用受限专用卷与进程管理、单主写者边界，先证明备份恢复、WAL 清理、压力及释放文件锁。同一个 SDK 实例有锁，阻塞调用走受控线程池，取消等待仍需防迟到结果写回。
- P2 独立资料、许可台账、Chroma、Embedding 和版本均按现有架构使用。专业调用只传脱敏问题，沿用证据 ID、定位、地区适用、缺证和风险状态；个人事实用单独命名空间，界面显示“家庭记忆”与“专业资料”。后续 P4 只能授权调用各自工具，风险优先，检查点也仅持久化本轮所需 ID 和状态。

## 提议契约

| 能力 | 未来入口 | 约束 |
| --- | --- | --- |
| 陪伴回合 | `POST /api/v1/elders/{elder_id}/conversations/{conversation_id}/turns` | `request_id` 防重；返回 `turn_id`、`ai_label`、答案、可见证据、`risk_status`、`memory_status` 和家属联系建议；前端不会接触模型密钥。 |
| 个人记忆查询 | 扩展 `PersonalMemory.verified_recall`，前端走授权 API | 输入可信 `AuthorizedContext`、问题、查询上限与用途；输出个人事实 ID、版本、来源类别、可见定位和状态 `ok/insufficient/unavailable`。拒绝和未授权按业务安全响应处理。 |
| 候选提取与审核 | 受权会话消息 → `PersonalMemory.propose` → 复用 `memory-candidates` 路由 | `source_message_id` 由服务端绑定；单条确认、冲突和撤回可重入。 |
| 专业知识 | P2 `agent-query` 契约或保留行为的内部入口 | 保留原证据标识与来源，使用授权服务身份，不向模型转发整个老人会话。 |
| 后续语音 | `POST …/live-sessions`、同源 WSS；服务端 `StreamingAsr` / `StreamingTts` | 同意范围和序号、文本及状态事件、超时、取消、禁止默认存储原始音频；可平滑转文字。 |
| 后续头像 | `AvatarProvider.open/interrupt/close`，Vue 订阅最小 RTC 凭据 | 仅 AI 标识头像，独立封顶预算，退出回收，出错转语音。 |
| 后续视觉 | 单帧 `VisionProvider.observe` 并独立 `camera_share` 授权 | 返回低信任观察及 TTL，只在本轮使用。不给人物身份、不能作为诊断或告警唯一依据。 |

[现有 Agent 协议](backend/app/agents/contracts.py) · [现有 P2 工具规格](P2_RAG_AGENT_TOOL_SPEC.md) · [记忆与权限设计](P3_ANIMA_BRAIN_MEMORY_DESIGN.md) · [拟变更文件](P3_ANIMA_BRAIN_IMPLEMENTATION_PLAN.md) · [LangGraph 官方架构](https://docs.langchain.com/oss/python/langgraph/overview)。
