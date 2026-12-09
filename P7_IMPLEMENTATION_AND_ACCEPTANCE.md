# 栖护 P7 实现与隔离验收

## 本轮可操作功能

| 阶段 | 真实实现 | 尚待实现或验收 |
| --- | --- | --- |
| P7.1 心情反馈 | 老人主动启用后，识别有限的第一人称明示心情。支持更正、清除、关闭；普通陪伴的简短续答可使用本会话线索。 | 人工评价、口语召回率与错误推断率尚未测量。 |
| P7.2 陪伴偏好 | 支持称呼、语气、朗读速度、长短、熟悉或少谈话题、语言、家人提醒和活动。老人可授权指定家属协助并撤销、恢复默认。普通本地回复、浏览器 ASR 语言和 TTS 语言/速度使用相应设置。 | 语言选项能配置浏览器，实际粤语识别、英语回复质量与真人体验未验收。 |
| P7.3–P7.4 情景记忆 | 从用户主动提交的话语提取有限的事件候选。确认时检测规范化重复，同一通用标题可容纳不同故事。时间线从当前已确认故事、习惯及来源时间生成。聊天支持具体事件的回忆查询，缺少明确事件线索时不给出猜测。更正和撤回继续使用既有索引重建和逐条权限机制。 | 独立事件存储、确认事件日期、向量融合、周期巩固和摘要、邻近原始对话扩展未实现。 |
| P7.5 亲情音色 | 普通设备 TTS。授权申请可关联声音本人账号；仅本人可登记 Provider 核验过的音色 ID。可选已授权音色并用固定 AI 身份文本试听，支持停止、过期与撤销。 | 真实音色 Provider、完整对话换声、录音建模与实时换声未开放。已经返回给浏览器的试听数据在当前浏览器内只能由本地播放控制清理，服务端无法回收已交付字节。 |
| P7.6 语音交互 | 复用 P6 浏览器半双工语音事件、最终转写去重、正文朗读及打断，接入语言与朗读速度偏好。 | 服务端流式 ASR、VAD、流式 TTS 和分段播放队列未实现。实体麦克风、实际断句、朗读首包和声学打断待验。 |
| P7.7 视频 | 定义测试 Provider 接口、会话开启/关闭及带权限校验的 LangGraph 交付点；离线替身只接收普通陪伴正式回复。用户页面提供视频未配置状态与语音、文字入口。 | 未接入真实动态形象、RTC、视频播放、同步、字幕、静音和媒体重连。 |
| P7.8 图像 | 老人主动选择图片；设备支持时可唤起相机进行一次性拍照。FastAPI 验证对象归属、格式、解码、尺寸并关闭上传资源，页面可移除本地预览。家庭照片与已确认故事沿用现有功能。 | 语义描述、图文联合问答、图像生成与编辑均未上线，手机实机拍照待验。 |
| P7.9–P7.10 联动和双端 | 沿用四 Agent，安全分流、专业证据、个人记忆复权和取消逻辑。老人端新增设置、心情清除、媒体入口和情景时间线。家属端新增代设偏好、共享情景与音色服务状态。 | 尚无生产容器切换或真实外部媒体 Provider 验收。 |

## 核心实现

- 心情仅保存 `mood`、`source`、`observed_at`。Redis 的会话键吸收登录会话、账号、老人和对话 ID，内容使用 Fernet 加密，最长保留 15 分钟，4 分钟半衰期，低于 0.25 时不用于表达。关闭功能增加版本并立即阻止旧线索被读，旧密文由 TTL 回收。更正和清除与会话轮次共用互斥租约。没有保存原始情绪原文或自动生成长期记忆。默认关闭。
- MySQL 沿用 `elders.settings` JSON 存储 `companion_preferences` 和 `authorized_voice_ids`，使用老人行锁更新。无新增 Alembic 迁移。旧工作台序列化只向客户端输出原有支持的通用偏好字段，家属看不到老人的心情开关、记录、未授权偏好或音色 ID。
- 情景时间线基于 `MemoryFact` 的当前修订和 `MemoryCandidate.source_at`。家属只能看到逐条分享、修订号匹配的记录。时间线不引用私人聊天，不持久化派生摘要。时间字段表示记录或确认时间；未从“昨天”等相对日期推断事件的绝对日期。原索引使用 FTS5 候选加 SQL 当前权限过滤。
- 视频测试句柄绑定登录会话、用户和老人，Redis 有效期 10 分钟。普通最终文本经原有输出校验和会话状态验证才交付给测试 Provider。带个人证据、专业证据、安全分流或带心情线索的回复只保留屏幕渠道。服务端没有向第三方发出媒体请求。
- 语音继续执行 P6 自带的分阶段客户端计时，包括说完到最终转写、最终转写到回复、回复到朗读开始、整轮及打断取消命令。服务端 LangGraph 脱敏轨迹另保留 RAG 工具时间。浏览器朗读开始事件不等于服务端流式 TTS 首包。

## 新增 API

统一前缀为 `/api/v1/elders/{elder_id}`。除特别注明外，权限规则由现有会话和老人档案校验执行。

| 方法和路径 | 请求及返回 |
| --- | --- |
| GET、PUT、DELETE `/companion-preferences` | PUT 接收枚举化 `CompanionPreferences`。返回 `preferences`，老人本人另可读情绪开关及授权关系 ID。DELETE 本人恢复默认并撤销设置授权。 |
| PUT `/companion-preferences/delegate` | `{relation_id: string 或 null}`，本人授权或撤销。 |
| PUT `/companion-preferences/emotion` | `{enabled: boolean}`，本人开启或关闭。 |
| PUT、DELETE `/conversations/{conversation_id}/emotion` | PUT 接收 `{mood}` 并返回纠正后的线索。DELETE 清除线索。 |
| GET `/memory-timeline` | 分页条目，含事实 ID、当前版本、标题、描述、记录时间和确认时间。 |
| GET `/companion-media`、`/companion-media/voices`、`/companion-media/my-voice-requests` | 服务状态、老人可用授权试听列表、声音本人的授权申请。 |
| PUT `/voice-consents/{id}/voice-id` | `{voice_id, agreed_to_ai_preview: true}`，仅已关联的声音本人可提交，要求配置并通过 Provider 核验。 |
| POST `/voice-consents/{id}/preview` | 返回最多 15 秒的有效 WAV，响应禁止缓存。授权在 Provider 返回后再次校验。 |
| POST `/companion-image` | 接收 multipart `file`，JPEG、PNG 或 WebP，最大 4 MiB、1200 万像素。返回格式、尺寸、方向。 |
| POST `/companion-media/video-sessions`、DELETE `/companion-media/video-sessions/{id}` | 仅老人本人。现有厂商 Provider 未配置；测试注入时返回 `session_id` 和 `mode=test_provider`。既有 `/turns` 可带可选 `video_session_id`。 |

## 修改文件

- 后端新增 `backend/app/api/experience.py`、`backend/app/services/companion_preferences.py`、`companion_media.py` 和 `video_session.py`。修改现有应用注册、对话、记忆、老人设置、语音授权、工作台、输入 Schema 和会话短时上下文，均在 `backend/app`。
- 前端新增 `frontend/src/api/experience.ts`、`components/common/CompanionSettings.vue`、`components/common/MemoryEpisodes.vue`、`views/companion/ElderMedia.vue`。修改老人首页及聊天、家属记忆和语音管理、仪表盘文案、路由、API 类型及现有语音 composable。
- 回归用例 `backend/tests/test_p7_experience.py`，用虚构数据及离线音色视频替身。上游审计和许可另有独立文件。

## 验证结论

- Ruff、ESLint、TypeScript、API 模式生产构建通过。后端全量 95 项通过，启用隔离副本六库测试。前端 Vitest 27 项通过。
- 测试覆盖心情衰减、关闭后再次开启仍不可召回旧线索、家属不能读设情绪、偏好权限撤销、更正后分享失效、跨老人时间线隔离、伪图拒绝，以及试听过程中声音授权被撤销后拦截返回。离线视频替身验证普通回复交付、急症只展示于屏幕、跨老人句柄拒绝、挂断后句柄失效。
- Chrome 桌面 1366×768 和 Edge 移动视口 390×844 均通过登录、无密码切换、心情清除、急症优先分流、视频服务未配置提示和媒体页无横向溢出。Edge 另通过设置开启、心情更正、真实 PNG 解码并移除预览、故事时间线和家属声音管理页面。两次点击到心情标签可见分别为 459 ms、321 ms，仅为单次浏览器冒烟数据。
- P2 在真实隔离站确认发布片段数为 101、33、31、30、31、36，合计 262。浏览器回归前后比较六个活跃发布目录及清单 36 个文件的 SHA-256，一致。
- 情感实验目前为确定性功能对比，功能测试中启用和停用时回复有可核验差异，且明确否定、猜测和第三人称不会生成新线索。样本规模不足以推断使用者满意度或错误率。时间线核验的是访问控制与版本，没有新 Recall@K、个性化主观分或临床指标。语音 WER、实体延迟、视频同步和视觉语义正确率未测。
- 本轮没有调用付费 API、开启 Qwen-Plus 或启动训练。验证使用隔离 MySQL、Redis 和 RAG 副本，未切换正式实例。

## 访问

- [老人端 AI 陪伴](http://127.0.0.1:4324/elder/companion)
- [老人端图片与视频状态](http://127.0.0.1:4324/elder/media)
- [家属端个人长期记忆](http://127.0.0.1:4324/family/memories)
- [家属端声音管理](http://127.0.0.1:4324/family/voice-consents)

本轮达到本地功能工程验证，P7 全量验收仍待完成。下一轮可分别评估经人工审核的情景检索与摘要，再用获得授权的语音、视觉和视频 Provider 做真实设备验证。
