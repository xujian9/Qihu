# P3.0 功能匹配与本项目现状

## 本项目实际入口

| 范围 | 读取结果与集成位置 |
| --- | --- |
| Vue 与导航 | `frontend/src` 中已有 `router`、`views`、`api`、`composables`、`stores`、`domain`、`mocks`。保留 `/elder/chat` 的 `Companion.vue` 与家属 `/family/memories` 的 `Memory.vue`，沿用 Axios `api/transport.ts`、Pinia `stores/session.ts` 和路由守卫。 |
| 老人首页 | `Companion.vue` 有聊天、家庭照片、提醒、识别 AI、家人联系入口和使用 `speech.ts` 的浏览器朗读。语音聊天按钮有模拟标识。真实 API 模式的 `api/index.ts::chat` 每次创建会话并写入一条人工消息，回复仍为固定演示文案。 |
| 家属记忆与相册 | `Memory.vue` 已展示候选/已核实条目，`FamilyMemoryChat.vue` 的自然语言提取为 Mock，入口在 `mockMode` 时显示。`api/care.ts` 有真实记忆写入、编辑、确认、撤销与删除。 `FamilyAlbum.vue` 与 `api/photos.py` 已有家庭照片、已确认人物、首页照片与已确认记忆关联；老人只可看已确认的首页照片。 |
| FastAPI | `backend/app/main.py` 创建应用并注入数据库、Redis，`api/elders.py` 管档案/关系，`api/memory.py` 管会话与记忆，`api/resources.py` 管声音授权和设备。现有服务边界可用 `app/agents/contracts.py` 的 `AuthorizedContext`、`PersonalMemory`、`ModelProvider`、`AsrProvider`、`TtsProvider`。 |
| MySQL 与身份 | SQLAlchemy 模型位于 `models/entities.py`，Alembic 位于 `backend/migrations`。老人档案、`FamilyRelation`、会话/消息、记忆候选/事实、照片、语音授权及审计均已有业务表。JWT 在 HttpOnly cookie 中，Redis 用 `jti` 会话键支持注销与有效期，并承担限流。 |
| 权限缺口 | `repositories/ownership.py` 按有效关系限制访问，`owner` / `manager` 可管数据，`viewer` 可读，`contact` 和管理员不能用该入口。当前 `api/memory.py` 仅对老人使用会话发起人过滤，有读取权限的同档案家属可读其对话。既有关联权限不细分私密聊天、候选和分享目的。 |
| 生成模型 | 当前 P1 陪伴聊天只有记录接口，`ModelProvider` 等为协议，未在现有陪伴和专业问答路径找到真实生成模型接入。 |
| P2 专业检索 | `api/knowledge.py` 的 `/api/v1/knowledge/retrieve`、`/answer`、`/agent-query` 已实现。真实模式的 `MedicalKnowledge.vue` 接专业 API。P2.7.2 验收记录 262 个片段，答案为证据摘录。`/agent-query` 可提供证据绑定、安全分流与缺失状态。 |
| 音视频 | `composables/localRecording.ts` 用 `getUserMedia({audio:true})` / MediaRecorder 本地录音，`views/dialect/Dialect.vue` 用样例模拟 ASR，`speech.ts` 使用浏览器朗读，亲属真实录音展示与授权记录已有雏形。未定位到老人端实时语音 WS、WebRTC 摄像头采集、真实方言 ASR、远程虚拟形象或视觉推理链。 |
| 部署 | 根 `compose.yaml` 有 MySQL、Redis、API 及健康检查，默认 Python 3.13 镜像。Chroma 与处理资料在 `data/rag` 挂载，处理资料为只读卷。生产老人端 HTTPS、独立记忆卷、多进程、云媒体线路均为后续设计。 |

本地依据见 [路由](frontend/src/router/index.ts#L25)、[老人端](frontend/src/views/companion/Companion.vue)、[家庭记忆](frontend/src/views/memory/Memory.vue#L81)、[聊天 API 客户端](frontend/src/api/index.ts#L83)、[会话 API](backend/app/api/memory.py#L21)、[对象级授权](backend/app/repositories/ownership.py#L39)、[会话鉴权](backend/app/dependencies/security.py#L44)、[数据库模型](backend/app/models/entities.py#L97)、[Agent 契约](backend/app/agents/contracts.py)、[知识 API](backend/app/api/knowledge.py#L263)、[P2.7.2 验收](P2_7_2_ACCEPTANCE_REPORT.md)、[部署](compose.yaml)。

## 能力映射

| 需求 | 上游原生能力 | 本项目需要的适配或实现 |
| --- | --- | --- |
| 自然对话事实 | `chat` 接 Provider 输出结构化 `MemoryDraft`，带来源引文，经提交校验。 | 长期存储和确认分开。把经历、习惯、兴趣、偏好、家庭成员、事件、熟悉人物/地点/活动建立受限分类；评估中文、否定、转述、说话人、时间。 |
| 新增 / 查询 | `remember` 支持显式断言，`memories` / Engine / MCP 支持列表与搜索。 | 结合 `elder_id`、可见范围及已确认条件。检索输出用业务事实 ID。 |
| 语义召回 | FTS、可选配置 Embedding 和混合检索。 | 中文切分与中英查询实测，默认可先用词法。只向量化授权的已确认内容，个人索引单独存放。 |
| 更新 / 更正 | Engine/MCP `correct_memory` 和 `expected_revision`，保留修订历史。 | MySQL 业务版本、家属意见冲突和编辑授权；同一亲属/事项使用稳定键。 |
| 删除与导出 | 单条删除会失效衍生内容，原始会话仍保留；Engine/MCP 有角色导出及整角色遗忘。 | 按来源逐级清理消息、摘要、向量、媒体和恢复副本，导出前重验权限。 |
| 确认 / 可信状态 | 角色 `automatic` / `review` / `off`，有待审回合以及 `approve(retain=...)`。 | 按候选逐条审批、拒绝、修改、撤销；由业务校验确认者、用途与可见范围。提取置信仅作提示。 |
| 冲突与历史 | 同关键词条冲突、修订、历史、跨键冲突建议和时态查询。 | 建立显式人员关系、来源可信级别和冲突审核，禁止自动覆盖重要事实。 |
| 来源追溯 | 支持原话、回合、媒体观察引用、笔记和历史。 | 保留范围内的原始消息位置、确认者和时间；有读权限方可查看原话，家属可见信息使用最小摘录。 |
| 隔离 / 交给真人 | owner/character 是上游存储作用域，回执及字符 ACL 有单信任用户前提。 | 复用真实家属联系入口并自建租户鉴权、授权委托、任务转交和人类复核。 |
| P4–P8 | SDK 有替换语言模型的边界，语音工厂和 RTC 有可阅读参考，情绪连续性服务角色表达。 | LangGraph 通过业务服务调用；语音、视觉、照护规则、隐私、跨设备及持久化需单独开发验证。 |

上游证据见 [SDK](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/sdk.md)、[写入与引文校验](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/engine.py#L823)、[记忆检索与冲突](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/retrieval.py)、[全量记忆测试](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/tests/test_full_memory.py)。
