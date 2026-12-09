# P3.0 分阶段实施计划与待确认事项

截至 2026-11-25，P3.0 交付限七份 Markdown。以下是需用户明确批准的未来改动。阶段以本次任务书编号为准。根目录统一任务书 V2 仍以 P3 RAG、P4 Anima Brain、P6 LangGraph 记述旧安排，本轮保留原文并在方案中明确对应关系。

## 阶段、验收与停止点

| 阶段 | 范围 | 完成条件 |
| --- | --- | --- |
| P3.1 文字与隐私门禁 | 审查 Alpha 快照、Python 3.13 依赖及 SQLite FTS5；修复同档案家属可见老人私密会话的权限缺口。实现文字回合、来源绑定、人审候选、事实撤销、可靠投影。用虚构老人/家属与替代 Provider 先验收。 | 本人和授权家属可按用途读写，跨家庭与同档案越权测试覆盖列表、详情、导出、引用和迟到响应；候选未确认不可检索；拒绝/撤销即时生效；重启后仍可恢复，撤销条目不会复活；无故障时能在 Vue 演示文字闭环。获批凭据与真实模型数据措施后再增加模型连通性实测。 |
| P3.1 后续验证 | 测中英文词法召回、源引用、冲突、时间、权限恢复、删除、导出与 DB 迁移，再决定是否启用个人 Embedding；基线禁用上游自动维护和概括。 | 按模型版本和真实响应区别标示，登记召回、来源准确率、隐私失败和 P50/P95，P2 用原契约与哈希基线回归。建议首次验证用固定数据，明确生产迁移和回滚预案。 |
| P4 LangGraph 对接 | Coordinator 分发陪伴、认知与记忆、日常照护、安全分支。个人记忆与专业工具各有独立契约，证据缺失/高风险优先回人工。 | 双工具分域、撤销即时、无越权转交、重放安全；安全节点测试不得把语言模型推断当警报。 |
| P5 Qwen 适配 | 通过已有 `ModelProvider` 按版本换模型，评估兼容 API、JSON 字段与本地部署路径；微调任务另验收。 | 结构化数据校验、错误和延迟测试，训练数据与家庭隐私隔离。 |
| P6 多模态语音 | 优先实时普通 AI 声音；用独立契约比较豆包和 FunASR + TTS。按需开放 C 头像与 D 单帧视觉，逐项征得授权。 | 统计首字幕、首音、打断与挂断时延及方言 CER，测试静音、弱网、后台、拒绝权限、路由、重连、取消和供应商关闭。可关闭语音或摄像头并继续文字。 |
| P7 个性化与情绪交互 | 将用户明确表达、用户偏好、模型观察和 AI 的表现风格分别标记。无确认情绪标注时使用低推断的话术；真人家属快捷入口与 AI 标识持久可见。 | 用户知晓自己与 AI 互动；真人录音和合成音区分，支持实时授权撤销和人工复核，高风险问题保留真人帮助。 |
| P8 部署和评测 | 本地存储 + 容器 FastAPI/MySQL/Redis；经批准的非敏感或受权推理按需部署，媒体可隔离。 | 合成负载、备份恢复、设备矩阵、供应商可退出预案、费用限额、缓存和隔离验收；标记可用性数据与临床边界。 |

## 未来文件清单

| 动作 | 路径 | 职责 |
| --- | --- | --- |
| 修改 | `backend/app/api/memory.py`、`backend/app/repositories/ownership.py` | 会话隐私策略、候选与事实的用途和审阅权限，继承现有对象级检查。 |
| 修改 | `backend/app/models/entities.py`、`backend/app/schemas/contracts.py` | 受众、来源和事实修订、授权版本、撤销事件与 API 契约。 |
| 新增 | `backend/migrations/versions/<revision>_personal_memory_scope.py` | Alembic 升级、旧会话默认私有、出站事件与索引映射，提供明确回退及数据备份。 |
| 新增 | `backend/app/services/personal_memory.py`、`backend/app/repositories/personal_memory.py` | 候选、确认、召回、来源、导出、删除、投影幂等和权限状态。 |
| 新增 | `backend/app/integrations/anima_adapter.py` | SDK 初始化、版本固定、每老人 vault 管理、显式事实投影、查询与清理。 |
| 新增 | `backend/app/api/companion.py`、`backend/app/services/companion_service.py`、`backend/app/integrations/model_provider.py` | 同一会话多轮陪伴、结构化候选、真实或替代 Provider、证据和风险路由。 |
| 修改 | `backend/app/agents/contracts.py`、`backend/app/main.py`、`backend/app/core/config.py` | 结构化个人事实工具契约、注入、功能开关、独立存储路径、失效、关闭和超时。 |
| 条件修改 | `backend/requirements.txt`、`backend/Dockerfile`、`compose.yaml`、`.env.example` | 仅在依赖与运行环境验收后固定审查版本，设置专用卷、容器 UID/权限、超时和开关；不提交供应商密钥。 |
| 修改 | `frontend/src/views/companion/Companion.vue`、`frontend/src/api/index.ts`、`frontend/src/stores/session.ts` | 保留主页和联系家人，支持真实多轮、开关、状态、错误回退及授权变化清缓存。 |
| 修改 | `frontend/src/views/memory/Memory.vue`、`frontend/src/views/memory/FamilyMemoryChat.vue`、`frontend/src/api/care.ts`、`frontend/src/domain/memory.ts` | 接真实候选、原话最小摘录、确认/拒绝/冲突/撤销，保留 Mock 和真实入口的明确区分。 |
| 新增 | `frontend/src/api/companion.ts`、`backend/tests/test_personal_memory.py`、`backend/tests/test_companion_privacy.py` | 共享受权请求结构、修复回归、事务重试、授权撤销、导出和两层删除测试。 |
| 后续新增 | `backend/app/api/live_sessions.py`、`backend/app/services/live_session.py`、`backend/app/integrations/speech_providers.py`、`frontend/src/composables/useLiveCall.ts` | 后续语音 WS、状态机、短时会话、供应商音频；覆盖断网回收和明确 AI 标识。 |
| 后续新增 | `backend/app/integrations/avatar_provider.py`、`backend/app/integrations/vision_provider.py`、`frontend/src/components/ai/ElderCallPanel.vue` | 独立开关启用头像或相机单帧处理，最小授权、真实设备测试和降级。 |

## 本轮完成范围

已阅读官方源码快照、例程、测试和本地实现并核对服务商文档。模型真实兼容性、云成本、媒体端到端、用户授权能力、项目上线和临床效果属于未来验证。既有 P2 工程结果保留，真实生成质量依然未测试。P3.1 需要用户明确批准后开启。

[源码证据](P3_ANIMA_BRAIN_SOURCE_REVIEW.md) · [本项目模块映射](P3_ANIMA_BRAIN_FEATURE_MAPPING.md) · [架构与接口](P3_ANIMA_BRAIN_PROPOSED_ARCHITECTURE.md) · [四案比较](P3_ANIMA_BRAIN_INTEGRATION_OPTIONS.md)。
