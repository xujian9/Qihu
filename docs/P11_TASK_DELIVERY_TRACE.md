# P11 第三阶段 任务与回复来源关联

## API 与交付

沿用现有对话、上传图片问答和相册观察端点。LangGraph 产生子任务，FastAPI 完成权限、证据和计划读取的最终校验后生成交付关联。模型调用日志可显示尝试过的节点，回复来源只包含最终获准交付的部分。第一阶段与第二阶段的字段继续可读。

| 响应字段 | 含义 |
| --- | --- |
| `context.reply.id` | 与本次 `X-Request-Id` 相同，可定位这条回复。 |
| `context.reply.status`、`delivery` | 最终业务状态及交付方式，包括事实撤销后的备用回复和图像冲突后的核对提示。 |
| `context.reply.task_ids` | 最终纳入该回复的任务 ID，包括需要确认、证据不足和安全分流等未完成业务动作。 |
| `context.tasks[].request_event_ids` | 关联提出任务的文字或转写事件。它表示输入来源，不能作为专业结论或个人事实。敏感内容被拦截时不关联该输入。 |
| `observation_event_ids` | 只关联真正展示为回答依据的视觉观察。测试输出、不可用、被拦截或在冲突处理中隐藏的观察均不进入该字段。 |
| `comparison_event_ids` | 只有实际完成颜色比较时才关联两侧事件。比较结果可用于提示核对，不能用来确认个人事实。 |
| `evidence_ids` | 按任务意图与本轮仍可展示的个人记忆或专业资料交集计算。撤销或未查到证据的任务为无可用依据。 |
| `plan_item_ids` | 对读取任务只关联最终授权展示的已确认安排。创建或变更等待确认时不附已执行事项。 |

已核实的相册回忆和视觉观察各归到独立任务。视觉答案未通过安全检查时保留安全任务，隐藏被拒绝的视觉依据。同一会话有请求在处理时，普通重叠请求继续返回 409，明确风险可在重新验权后直接交付可追溯的安全提示。对相同输入单独发起新请求仍有独立回复 ID。本阶段不增加跨请求幂等或持久化追踪。

前端复用双端「本轮处理」，展示任务结果、输入和画面来源，以及实际可查阅依据及安排的数量。家属端沿用记忆撤销信号清除旧回复的机制。原证据展开入口继续提供可获授权的原文或引用。

## 本轮验证

- 后端全量回归 191 项通过，启用六库本地检索。最终边界调整后，照片语音、安全与并发、旁路、记忆、原 P11 回合等专项 78 项通过。Ruff 和差异格式检查通过。
- 前端 Vitest 48 项通过，ESLint、TypeScript 和 API 模式构建通过。构建保留大分包提示。
- Chrome 老人端用合成风险文本实测，HTTP 回复 ID、交付任务 ID 和展开后的安全提示一致。家属端用虚构的已分享记忆验证成功查询，老人撤销后旧回复在浏览器清除，再次查询显示无可用依据。浏览器使用真实 Vue、FastAPI 和临时 SQLite、FakeRedis，模型生成关闭。
- 图像颜色观察、比较冲突、测试视觉、降级与安全拦截的关联通过自动化。本轮未重新测量真实视觉或语音识别效果。第二阶段的真实模型联调结果按原样保留在独立报告中。

## 文件与边界

- 后端交付与任务状态分别位于 [multimodal_context.py](../backend/app/services/multimodal_context.py)、[care_graph.py](../backend/app/agents/care_graph.py)、[companion.py](../backend/app/api/companion.py) 和 [experience.py](../backend/app/api/experience.py)。
- 前端字段与呈现位于 [perception.ts](../frontend/src/domain/perception.ts)、[PerceptionSummary.vue](../frontend/src/components/common/PerceptionSummary.vue) 和 [FamilyMemoryChat.vue](../frontend/src/views/memory/FamilyMemoryChat.vue)。
- P5 冻结文件及训练包只读校验，路由仍由现有规则和 LangGraph 执行。交付追踪限当前请求。生产环境发布、实体麦克风和粤语紧急语音专项待验收。
