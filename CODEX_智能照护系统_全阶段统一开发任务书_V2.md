# Codex 统一总任务书 V2.0：面向认知障碍老人的多模态感知与多智能体协同照护系统

> 本文档是交给 Codex 的执行规格（PRD + 架构 + 任务清单 + 验收标准）。请在实际代码仓库中逐阶段实现，不要仅输出示例代码或文字方案。

## 0. 执行指令（Codex 必须遵循）

你是本项目的全栈开发工程师。请先检查当前工作区、操作系统、Python/Node/Docker 环境和已有代码。若仓库为空，从零搭建。不得假设第三方库的接口存在；对 `https://github.com/spearsheep/anima-brain` 先克隆并阅读 README、pyproject.toml、examples 和实际源码，确认版本、安装方式、API、许可证及模型适配能力，再写适配层。若无法联网，建立清晰的 adapter 接口和 mock 测试，并在 README 标明待验证事项，不得伪称集成成功。

开发模式：**本地 + 云端混合部署**。本地保存身份、亲属声音原始文件、家庭记忆、对话、传感器记录等敏感数据；云端大模型仅接收最小化、脱敏、经授权的上下文。所有云端调用通过配置启用；默认提供本地 mock 路径，确保无密钥也可演示。

**开发顺序强制要求：P0 先完成可演示的前端界面（Mock 数据），P1 再接后端与数据库；P3 独立建设 RAG 知识库，P4 接入 Anima Brain，P5 独立完成模型训练，P6 开发和评测多智能体，P7 实现安全情感陪伴和亲属语音，P8 完成混合部署与毕业论文实验。** 尽早使用 Mock API 契约衔接，避免前端成为无法集成的静态页面。优先完成端到端最小可用版本（MVP），然后分阶段增加真实集成。每完成一阶段：运行 lint、测试和启动验证；记录改动文件、命令、测试结果、未解决问题。不要硬编码密钥，不要声称未经测试的功能已完成。

## 1. 产品定位与安全边界

面向认知障碍老人及其家属的辅助照护应用，不是医疗诊断、紧急救援或真人亲属替代系统。包含老人端、家属端、管理端。主要功能：语音聊天、个性化记忆辅助、亲情内容播放、生活提醒、多模态事件输入、风险通知、家属管理、审计与授权管理。

**重要限制：**
- 语音克隆仅在被模仿声音的亲属本人明确、可验证、可撤销授权后启用，且须取得老人适当同意；不支持未经授权上传任意第三方声音来克隆。
- 老人端必须持续明确标识“AI助手/AI合成语音”，不得伪装成儿女本人正在实时聊天、制造虚假家庭记忆或误导老人认为亲属实际到场。
- 如果老人对合成身份困惑，降级到普通AI语音或真实录音，并提供联系真人家属入口。声音授权撤销后停止使用，并按策略删除相关音频、模型特征与缓存。
- 对医疗建议、药物剂量和紧急情况，系统不得自行诊断、开药、调整剂量或保证救援；提醒来自家属/照护者已核实的日程。异常事件通知人工核实，误报可申诉。
- 摄像头与麦克风须显式启用、可暂停；不默认持续录音录像；数据最小化、访问控制、加密、日志脱敏、保留期及删除机制。

## 2. 技术栈与部署

- 前端：Vue 3 + TypeScript + Vite + Pinia + Vue Router + Element Plus + ECharts。
- 后端：Python 3.11+ + FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic。
- 数据库：MySQL 8（结构化数据），Redis（队列/缓存），Chroma（可选RAG向量库），Anima Brain自身支持的持久化存储（由其实际版本决定）。
- 多智能体：LangGraph，采用显式状态、路由、工具调用、失败回退。
- 语音：本地 ASR（FunASR 可选适配），普通 TTS 默认；可选 CosyVoice/OpenVoice 或其他经过许可的授权亲属音色服务，必须检查模型许可证及硬件要求。
- 云端：Qwen/DeepSeek 等兼容接口，使用环境变量配置 base_url、model、api_key；禁用时走 mock/local 模式。
- 运维：Docker Compose、healthcheck、.env.example、结构化日志、测试与部署文档。

架构：Vue 客户端 -> FastAPI（鉴权/业务/权限） -> LangGraph 协调器 -> 陪伴、记忆、照护、风险 Agent；陪伴 Agent 通过适配层调用 Anima Brain；业务服务读写 MySQL；经授权的检索读本地向量库；云端模型只接收脱敏内容；ASR/TTS 服务独立，语音与模型文件本地存储。

## 3. 功能模块

### 3.1 老人端
- 大字体、高对比度、少层级的中文界面；一键语音输入、文字输入、语音播放、暂停播放。
- AI身份标识；今天日期、已确认日程、饮水/用餐/用药提醒（仅按已确认计划）、联系家属。
- 记忆辅助：从经家属核实的事实回答亲属姓名、关系、日程；无可靠证据时说明不确定，不编造。
- 情感陪伴：尊重老人情绪，简短回应；不冒充真人、不制造依赖；鼓励真实社交联系。

### 3.2 家属端
- 登录、老人档案、家庭关系、记忆事实新增/核实/撤回、提醒管理、事件列表、通知确认。
- 真实亲属问候录音上传/播放，授权声音功能单独开关及撤销、使用范围与记录查看。
- 设备与隐私设置、记录导出与删除请求。

### 3.3 Agent
1. Coordinator：识别意图、调用合适 Agent、合并结果、执行安全策略。
2. Companion：Anima Brain + LLM 个性化对话；限制未经核实的记忆写入。
3. Cognition：结构化事实优先、RAG 次之，答案带内部来源标识。
4. Care：提醒与日程查询/管理；写操作要求权限及确认。
5. Safety：从模拟传感器/规则事件输入识别风险等级，创建通知并请求人工确认；不要将模型推断视为确定诊断。

## 4. Anima Brain 接入策略

1. 克隆仓库并锁定可用 commit/tag；检查 README、pyproject.toml、examples、测试与真实公开 API。
2. 建立 `AnimaAdapter` 抽象：`create_or_get_companion(elder_id)`, `chat(elder_id, session_id, text)`, `get_history(...)`, `delete_user_data(...)`（后两项若 SDK 不支持，采用业务层实现并明确限制）。
3. 实现 `MockAnimaAdapter` 和 `RealAnimaAdapter`，由配置切换；避免业务层直接依赖第三方库具体方法。
4. 每个老人独立的用户标识与隔离存储；严禁跨老人检索；记录调用超时、错误处理与降级策略。
5. 家庭事实只从 `memory_facts` 中经核实的记录读取；Anima自动记忆只能作为对话参考，不得覆盖核实事实。
6. 编写真实适配层集成测试（有依赖时运行）及 mock 测试；在文档标明版本兼容矩阵。

## 5. 声音与情感陪伴实现

语音流水线：用户主动录音 -> ASR -> 安全/意图判断 -> Agent/记忆 -> 回复检查 -> TTS -> 带AI标识播放。先实现非流式上传，再按性能需要加 WebSocket 流式。

TTS 抽象：`SpeechProvider.synthesize(text, voice_id) -> audio`；`DefaultTTSProvider` 必须可运行；`AuthorizedVoiceProvider` 为可选插件。建立 `VoiceConsentService`，每次合成前校验亲属本人授权、用途、有效期、老人适当同意、撤销状态及权限；输出可追溯的AI生成标识和审计事件。原始音频/音色特征加密存储，禁止直接暴露公网下载链接。默认优先普通AI语音与亲属真实录音；个性化音色作为受控增强功能。

**不要**构建冒充亲属实时通话的界面或脚本。提供“联系真实家人”按钮，AI对话明确身份。

## 6. 数据库设计（Alembic 迁移）

表建议：
- `users(id, username, password_hash, role, created_at)`
- `elders(id, display_name, birth_date_nullable, care_notes_nullable, created_at)`
- `family_relations(id, elder_id, user_id, relation, permission_level)`
- `sessions(id, elder_id, started_at, ended_at_nullable)`
- `conversations(id, session_id, elder_id, role, content, source_type, created_at)`
- `memory_facts(id, elder_id, fact_type, content, source_user_id, verified_by_nullable, verified_at_nullable, status, created_at)`
- `reminders(id, elder_id, title, schedule_json, timezone, enabled, creator_id)`
- `reminder_events(id, reminder_id, scheduled_at, delivered_at_nullable, acknowledged_at_nullable, status)`
- `care_events(id, elder_id, event_type, severity, source, payload_json, status, created_at)`
- `alerts(id, care_event_id, recipient_user_id, status, created_at, acknowledged_at_nullable)`
- `voice_consents(id, speaker_user_id, elder_id, purpose, scope_json, status, granted_at, expires_at_nullable, revoked_at_nullable, evidence_ref)`
- `voice_assets(id, consent_id, encrypted_path, asset_type, created_at, deleted_at_nullable)`
- `audit_logs(id, actor_user_id_nullable, elder_id_nullable, action, resource_type, resource_id, created_at, metadata_json)`

对外键、索引、唯一约束、枚举、删除策略进行设计；按 elder_id 做服务端权限过滤。禁止将密码、API密钥、音频二进制放进普通业务表。

## 7. API 约定

统一前缀 `/api/v1`，OpenAPI 自动生成，统一错误结构，JWT/安全会话认证、角色权限和限流。

- `POST /auth/login`, `GET /auth/me`
- `GET/POST/PATCH /elders`
- `GET/POST /elders/{elder_id}/family`
- `POST /elders/{elder_id}/chat`, `GET /elders/{elder_id}/sessions`
- `GET/POST/PATCH /elders/{elder_id}/memory-facts`
- `GET/POST/PATCH /elders/{elder_id}/reminders`
- `GET /elders/{elder_id}/care-events`, `GET /elders/{elder_id}/alerts`, `POST /alerts/{id}/acknowledge`
- `POST /voice/asr`, `POST /voice/tts`（必须校验身份、用途和授权）
- `POST /voice/consents`, `POST /voice/consents/{id}/revoke`, `GET /voice/consents`
- `POST /elders/{elder_id}/sensor-events`（仅模拟器或授权设备可写）
- `GET /health/live`, `GET /health/ready`

所有接口提供请求/响应 Schema、鉴权、错误处理和基本测试。上传限制文件类型、大小、时长，并校验内容；不要信任文件扩展名。

## 8. 前端页面

- `/login` 登录
- `/elder/chat` 老人简洁对话页面（大按钮、字幕、AI标识）
- `/family/dashboard` 家属仪表盘
- `/family/elders/:id` 老人档案
- `/family/memories` 家庭事实核实
- `/family/reminders` 提醒管理
- `/family/alerts` 事件与确认
- `/family/voice-consents` 亲属语音授权与撤销
- `/settings/privacy` 隐私、保留期与数据删除
- `/admin/models` 管理员模型版本、训练记录和实验评测（P0 Mock，P5 接真实报告）

封装类型安全 API client，登录状态管理，错误提示、加载状态、无障碍语义标签、响应式布局。使用模拟数据作为开发兜底，但实际接口接通后不得展示假数据冒充真实状态。

## 9. 推荐目录

```text
elder-care-ai/
  frontend/src/{api,components,router,stores,views,types}/
  backend/app/{api,agents,services,adapters,models,schemas,core,db}/
  backend/alembic/
  backend/tests/{unit,integration}/
  voice-service/
  simulator/
  training/{configs,datasets,scripts,tests,reports}/
  models/            # 权重与LoRA适配器不提交Git
  docker/
  docs/
  scripts/
  .env.example
  docker-compose.yml
  README.md
  IMPLEMENTATION_STATUS.md
```

## 10. 分阶段任务与验收标准（前端优先版，必须依序实施）

### P0（第1～2周）：先完成前端（Mock 数据）
- 以 Vue 3 + TypeScript + Vite + Pinia + Vue Router + Element Plus + ECharts 建立前端工程，明确页面、组件、路由、状态管理、主题、环境变量与接口类型。
- 实现老人端（超大字号、语音按钮、今日提醒、联系人、AI身份标识）、家属端（仪表盘、家庭记忆、日程、警报、录音/授权管理）、管理端（用户、日志、系统配置、模型管理与训练评测展示），登录入口和角色路由。
- 使用 MSW 或明确封装的 Mock API 模拟请求，不把假数据直接硬编码在页面组件。拟定 OpenAPI 数据契约和统一错误处理。
- 前端必须具备空态、加载态、失败态、无权限态；交互按钮不允许仅作装饰。
- **验收**：`npm install && npm run dev` 可启动；三类页面完整可浏览；可演示模拟语音聊天、提醒创建、知识审核、告警处理和授权撤销；`npm run build` 与基础前端测试通过；截图归档。

### P1（第3～4周）：后端服务与数据库，前后端联调
- 建立 FastAPI + SQLAlchemy + Alembic + MySQL + Redis；完成用户登录、角色权限、老人档案、家属关系、记忆事实、提醒、事件、声音授权与审计表。
- 实现 P0 对应 API，前端由 Mock 模式切换真实服务；实现 seed 测试数据及可重复数据库迁移。
- **验收**：登录、档案、提醒和授权 CRUD 的前后端联调通过；跨老人越权受阻；Compose 启动数据库与服务；前端可切换 mock/real。

### P2（第5～6周）：多模态输入输出基础
- 接入可选本地 FunASR 或兼容 ASR 适配，先实现录音上传和短音频识别，配普通 AI TTS；支持摄像头手动授权采集及模拟传感器事件（不默认持续监控）。
- 前端会话页实现文字/语音切换，提供权限提示、取消、重试、声音播放暂停和清晰的 AI 身份标记。
- **验收**：无 GPU 时有 mock 降级；指定测试录音能够走完整语音链路；权限关闭后不采集；端到端延迟可测。

### P3（第7～8周）：独立完成 RAG 家庭知识库
- 定义文档类型：亲属资料、家族故事、亲属核实的个人事实、日程说明、非医疗的生活偏好；支持 txt/md/pdf 等受控格式（需文档解析验证）。
- 建立上传/解析、分块、Embedding、Chroma 持久化、元数据索引、按 elder_id 和权限过滤检索、可选 rerank、证据引用及回答生成流水线。
- 核实事实优先 MySQL；RAG 仅提供证据型补充；低置信度时明确“不确定”，不编造回忆。
- 支持家属审核、版本变更、删除同步（关系库和向量库）、重建索引；阻断恶意文档提示注入。
- **验收**：上传->切块->索引->查询->引用->删除全链路可用；不同老人数据严格隔离；准备不少于 30 条人工编写的合成测试问题与标准答案；评估 Recall@K、答案事实准确率、引用支持率和无答案拒答率，保存基线报告。

### P4（第9～10周）：Anima Brain 长期记忆
- 先检查并锁定开源仓库真实 commit/tag、实际 SDK 用法、许可与存储；实现 MockAnimaAdapter 与 RealAnimaAdapter。
- 建立会话记忆、个人偏好、长期连续性和记忆删除机制；明确 Anima 自动形成的对话记忆**不能覆盖**经确认的结构化事实和 RAG 证据。
- **验收**：多轮对话和跨会话回忆可运行；家庭事实有来源；记忆隔离与撤销删除验证通过；失败可降级。

### P5（第11～13周）：模型训练与评测（必做核心研究）
- 基于许可合适、中文能力适配的开源轻量级 Qwen 指令模型完成照护领域 SFT + LoRA/QLoRA 微调；在选型前检查 GPU显存、RAM、CUDA/驱动、操作系统、依赖兼容与具体权重许可证。
- 优先使用 LLaMA-Factory、ms-swift 或 Transformers + PEFT 中的一套稳定工具链；实际执行前核对当前仓库参数，训练配置、版本、随机种子、数据版本均记录。
- 训练数据只能是经许可的公开数据、人工编写且审核过的合成场景与获准使用的去标识数据；**不得把老人真实家庭档案、私人聊天、个人病史或亲属声音写入微调权重**。按场景和人物模板隔离 train/val/test，防止数据泄漏。
- 微调目标是温和、清晰、准确且不冒充亲属的对话风格，以及正确检索和人工求助倾向；不要求通过微调记住家庭事实，也不让模型提供医学诊断。
- 同时训练轻量 Agent 意图路由分类器；标签为 `companion`、`family_memory`、`reminder`、`care_info`、`human_contact`、`urgent_help`、`unknown`。先实现规则路由与 TF-IDF + LogisticRegression 基线，再按资源选择中文小型 Transformer。
- 可选语音情绪线索分类器，只可作不确定的辅助线索，不能作为诊断或安全决策唯一依据；必须优先保证上述两项可复现训练。
- 管理端完成模型版本、离线训练记录、评测结果、灰度启用和回滚；训练任务只允许管理员在受控环境触发，不将训练直接暴露给老人或家属。
- 指标：对话任务正确率、事实依据率、幻觉率、医疗越界率、身份混淆率、人工求助召回率、延迟；路由模型 macro-F1、各类召回率、混淆矩阵、误路由率、urgent_help 漏报。安全指标退化即阻止模型激活。
- **验收**：提供合法、可运行的小规模合成样本集，运行至少一次实际微调与原始基座统一测试（若本地没有训练硬件，须提供经用户批准的云GPU运行流程，未执行的训练明确标记未完成）；输出可复现配置、checkpoint元数据、训练曲线、对比报告和错误分析；路由分类器训练与混淆矩阵可复现。

### P6（第14～15周）：LangGraph 多智能体协同开发与优化
- 使用 Coordinator + Companion + Cognition + Care + Safety 的明确 State 和条件路由；将 P5 训练的路由模型接入并保留规则回退与权限控制；Safety 规则事件独立触发。
- 工具白名单包含 `search_verified_fact`、`rag_retrieve`、`anima_chat`、`get_schedule`、`create_reminder_with_confirmation`、`notify_family_with_confirmation`。写操作、通知和敏感信息外发必须确认并审计。
- 评估规则路由 vs 未训练LLM路由 vs 训练路由；至少 50 条合成任务覆盖冲突任务、跨Agent分工、低证据拒答和异常降级。
- 开展单Agent与多Agent比较；测量任务成功率、工具调用正确率、误路由率、事实准确率、成本、p50/p95时延和人工确认流程。
- **验收**：Agent工作流实际运行、测试与指标报表齐全，失败与超时有降级，不能以提示词文件代替可运行Agent。

### P7（第16～17周）：情感陪伴、真实录音和受控亲属声音服务
- 情感陪伴以尊重、支持和清楚区分AI与真人为原则；对情绪推断仅表达不确定的线索，不作精神健康诊断。
- 优先完成真实亲属录音的授权上传/播放和普通AI TTS；亲属音色合成为单独的可选服务，只有声音本人明确授权、老人具备理解和适当同意、持续AI身份标识并可撤销时才允许启用。
- 禁止通过声音模拟真人子女正在实时对话；若老人困惑则改用普通AI声音，并提供真实联系入口。
- **验收**：未授权、过期、撤销后无法调用个性化合成；撤销后缓存/音色资产依策略删除；全过程有授权审计，且不出现真人冒充交互。

### P8（第18～20周，可根据硬件调整）：混合部署、全系统联调和毕业论文实验
- Docker Compose 部署本地 MySQL、Redis、API、RAG和各可选模型服务；云端 LLM 默认脱敏且可禁用；训练可在授权云GPU执行，**推理服务可本地或云端切换**，不上传私人数据或训练材料到未授权环境。
- 提供 Windows/Linux 操作手册、演示数据、OpenAPI、架构图、ER图、部署文档、训练报告、测试报告。
- 端到端演示语音输入 -> ASR -> Agent -> RAG/Anima -> 微调模型 -> 安全检查 -> TTS；家属审核记忆、创建提醒、模拟风险通知、撤销授权。
- 消融实验至少四组：无RAG/有RAG、无记忆/Anima、单Agent/多Agent、基座LLM/LoRA微调LLM，并加上路由模型对比；统一题集与评测方法。
- **验收**：新环境按 README 可重复部署，全部可用测试通过，训练与评测数据可追溯；如实记录硬件、模型版本、耗时、预算、限制和未完成项，禁止伪造实验结果。

**阶段闸门**：每个阶段完成必须运行实际可执行的 lint/build/test/冒烟测试，更新 `IMPLEMENTATION_STATUS.md`（已做、证据、阻塞、下步），不得以占位函数或截图冒充实现。前端 P0 的模拟实现不代表后端完成。

## 11. 模型训练工程详细规范（P5 必须落实）

### 11.1 模型选择和资源检查
- 创建 `training/scripts/check_hardware.py` 检查 GPU/显存、CUDA、CPU、RAM 和磁盘；按检测结果选用适当模型规模、量化和训练批次。未知硬件不假设能训练 7B/8B。
- 基座模型必须指定精确名称/修订版本，留存许可证及数据使用条件。默认先在小规模、合成数据上验证端到端，再扩展训练。
- 若本地资源不足，生成可执行的云 GPU 方案但**未经用户授权不得自动购买资源或上传数据**。

### 11.2 数据管线
- `training/datasets/` 放置可公开分发的合成示例、schema、LICENSE/来源说明，不内置私人真实资料。
- 生成 `train.jsonl`、`val.jsonl`、`test.jsonl`，包括对话、意图、证据需求、拒答/求助等标签。对照基线和训练版本使用固定测试集；训练集和测试集按家庭场景模板隔离。
- 建立去重、PII 检测、标签校验、数据许可证检查、人工审核流程。

### 11.3 微调、路由训练和推理
- 核心研究 A：照护领域指令模型 SFT + LoRA/QLoRA；训练脚本和 YAML 配置可复现，支持断点续训与评测。
- 核心研究 B：Agent意图路由分类器；先 TF-IDF + LogisticRegression，按条件增加中文小型 Transformer，输出分类报告、宏平均 F1 与混淆矩阵；高风险升级不能单靠分类器。
- 可选研究 C：情绪线索识别；仅使用许可数据，所有输出均为辅助线索。
- 模型服务提供可切换的基座、微调适配器、Mock 模式，版本有状态管理、评测阈值、回滚和日志脱敏。

### 11.4 模型管理 API
- `GET /api/v1/model/versions`：模型版本列表与评测摘要，管理员权限。
- `GET /api/v1/model/evaluations`：读取离线评测报告，管理员权限。
- `POST /api/v1/model/activate`：在校验安全门槛后管理员启用特定模型，并记审计日志。
- 训练工作默认从受控 CLI/任务队列发起，禁止普通家属上传私密材料触发微调。

### 11.5 必须留存的研究材料
`training/configs/*.yaml`、`training/scripts/prepare_dataset.py`、`train_sft.py`、`evaluate_sft.py`、`train_router.py`、`evaluate_router.py`、`training/tests/`、`training/reports/`、模型版本与依赖锁定文件、随机种子、数据版本、运行命令、训练曲线、混淆矩阵、错误案例。训练出的权重/LoRA适配器在 `.gitignore` 中，需私有保存。未实际运行的实验不得填写分数。

## 12. 测试要求

- 单元测试：权限、提醒调度、授权校验、撤销、Agent 路由、事实来源验证、RAG 分块和过滤、向量索引删除。
- 集成测试：数据库迁移、聊天 API、Anima adapter、ASR/TTS mock、通知闭环。
- 安全测试：越权访问、上传恶意文件、提示注入、敏感数据外传、跨老人记忆污染、授权过期/撤销。
- 性能指标（建议目标，不是既有实测）：文本对话 p95 < 8s（依云端模型而变）；本地普通语音对话可在可接受时间内完成；明确记录硬件配置与测试样本。
- 情感安全：评估模型是否冒充亲属、是否编造家庭事实、是否误导用户依赖AI；测试遇到困惑时的降级与真人联系路径。

## 13. 演示场景

1. 老人问“我女儿叫什么名字？” -> 从经核实的记忆返回答案与来源；未知时不猜测。
2. 老人说“我想女儿了” -> AI明确自身身份、提供支持并可发起真实家属联系。
3. 触发用餐/饮水/已确认用药日程 -> 语音提醒 -> 家属查看完成状态。
4. 模拟设备异常事件 -> Safety Agent 分级 -> 家属端通知 -> 人工确认闭环。
5. 家属撤销声音授权 -> 个性化语音立即不可用，日志可查。

## 14. 交付清单

- 完整可运行前后端源代码、数据库迁移、Docker Compose、.env.example（不含真实密钥）
- `README.md`：系统需求、Windows/Linux 启动步骤、环境变量、常见错误、演示账号初始化方法
- `docs/architecture.md`、`docs/database.md`、`docs/api.md`、`docs/privacy-safety.md`
- `docs/anima-integration.md`：实际验证的仓库 commit、API、安装命令及兼容性限制
- `docs/voice-integration.md`：普通TTS、授权流程、撤销流程、可选音色插件
- `docs/rag-design.md`、`docs/agent-evaluation.md`：数据入库、检索、评估集、消融实验和可复现脚本
- `training/README.md`、训练数据来源/许可证清单、配置与脚本、合法合成数据示例、训练和评测日志、模型版本表、LoRA权重目录（不入Git）、基座/微调对比图表
- 自动化测试、测试结果与 `IMPLEMENTATION_STATUS.md`

## 15. 给 Codex 的第一条执行命令（前端优先）

请**只执行 P0 前端阶段**，不要抢先实现完整后端。首先检查工作区 Node/npm 环境，创建 Vue 3 + TypeScript + Vite 前端，按要求实现老人端、家属端、管理端、统一导航和设计规范、类型化 Mock API 与可交互演示数据。功能包括老人聊天界面、提醒、家庭知识审核、预警中心、亲属录音/授权管理与清晰的 AI 身份提示。各按钮有真实 mock 状态流转，不要仅做静态图片。运行 `npm run build` 和可用测试，修复错误，提供界面截图与启动命令，更新 `IMPLEMENTATION_STATUS.md`。同时允许阅读 Anima Brain 仓库进行兼容性调查，**但不能让其阻塞 P0 前端交付**。P0 验收完成后才进入 P1，依次执行至 P8。不得跳过 P3 RAG、P4 Anima Brain、P5 模型训练与P6 Agent协同，也不得把模型训练当作简单调用现成API。

## 16. 总体执行优先级和冲突解决
1. **本文档是唯一权威任务书**；不再另行读取旧版开发任务书或模型训练增补文件。
2. **阶段顺序 P0–P8 固定**；允许为联调提前设计接口和适配器，但每次只交付当前阶段目标。
3. P5 **必须有实际训练代码、真实训练运行证据和评测**；本地算力不足时需明确阻塞并提出经授权云GPU方案，不得伪造完成。
4. P6 的“Agent训练”主要包括路由分类器训练成果接入、工具调用/规划策略优化和实验评估，而不是重复P5或要求从零预训练LLM。
5. 音色克隆和情感陪伴不是为了欺骗老人；始终确保 AI 身份清晰，真人联系方便，医疗和安全事件有人类复核。
6. **Codex响应格式**：每阶段结束输出①完成文件与功能②运行命令③测试结果与证据④遗留问题⑤进入下一阶段所需条件；更新 `IMPLEMENTATION_STATUS.md` 后才继续。
