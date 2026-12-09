# 栖护 P7 多模态第二轮实现与验收

2026-12-03。隔离站地址为 127.0.0.1:4324。结论为部分通过，P7 全量验收未通过。

## 实现及范围

| 模块 | 实现与机制 | 验收边界 |
| --- | --- | --- |
| 情景巩固 | 继续使用 `episode_projections` 和异步工作循环。组别采用关键词匹配，源事实按记录时间排序。投影只存事实 ID、修订号、组别和摘要哈希。接口按当前权限读取摘录，再做规范化正文去重。确认、更正、撤销会在同一业务事务使旧投影失效，失败任务按退避策略重试。双端新增分组展示、证据摘录和关键词查询，整理中仍可读时间线。 | MySQL 真运行。关键词正例 3/3、无关检索 1/1，逐条授权后可读，撤销后立即不可读。这是功能样本，尚无大样本 Recall@K。既有冲突检查限明确冲突，不做任意语义矛盾推断。 |
| 情感陪伴 | 延续按会话加密的明示心情、可纠正和时间衰减机制。短追问根据当前话语选择继续倾听或陪伴，避免重复确认情绪。未设置熟悉话题时，只把本人近期确认的相关偏好映射到音乐或花草这类主题，原文留在业务库。 | 实测连续表达、倾听回应、陪伴请求、紧急分流。规则回复的自然程度待人工评价。 |
| 普通 TTS | 修复 Windows System.Speech 适配器的错误调用。后端按标点和长度分段合成，用 NDJSON 逐段返回序号、文本和 WAV。浏览器按序播放，停止会取消请求、释放对象 URL。中断或降级时文字保留，播放开始前失败可转设备普通朗读。 | 隔离环境真实本地合成，Chrome 与 Edge 观测到音频播放事件并能停止。两段样本首段 939 ms、第二段 1720 ms，WAV 时长分别 1.39 秒和 2.50 秒。此数据为一次测量。 |
| ASR 传输 | 建立 ASR 接口、浏览器 AudioWorklet 采样适配和后端 WebSocket。协议限制单帧、会话时长和总字节数，收到最终结果后只提交一次，截断连接时释放麦克风及音频上下文。隔离站无服务端识别引擎时，沿用浏览器语音。 | 后端用测试替身接收 PCM，验证部分结果去重、最终事件、认证、角色与来源拒绝、连接关闭。未运行真实服务端语音识别。 |
| 亲情音色 | 复用逐条授权、音色切换和撤销。试听页面增加生成等待时可取消、停止播放释放对象 URL。原有试听以固定 AI 身份文本合成，服务端在返回音频前复核授权。 | 权限、并发撤销及试听输出由离线替身验证。真实亲情音色、供应商端合成任务取消与正式声音切换未验收。 |
| 图像 | 保留图片检查与预览。新增经过本人鉴权、安全分流、权限复核及不确定性处理的图片问答入口。有测试 Provider 才显示测试提问入口。家庭照片故事读取已由家人确认的文本并校验本人可见范围。 | 图片权限、误导性身份和医疗提问、无视觉服务时降级及不确定结果已测。真实视觉语义理解未接入，图片问题独立通过现有安全节点，视觉输出未纳入主聊天的 RAG 证据生成。 |
| 视频 | 保留与最终陪伴文本关联的会话权限。新增打断和关闭状态，状态关闭后禁止继续交付，清理异常可重试。默认回退语音和文字。 | 离线替身验证会话隔离、急症不交付给视频、打断和关闭。真实 RTC、数字人画面、音画及字幕同步、实体端重连均未验收。 |

## 源码位置

- 情景分组与追溯在 `backend/app/services/episodes.py` 和 `frontend/src/components/common/MemoryEpisodes.vue`。
- 情绪与确认偏好的结合在 `backend/app/services/companion_preferences.py` 和 `backend/app/api/companion.py`。
- 音频在 `backend/app/api/media_stream.py`、`backend/app/services/local_speech.py`、`scripts/local-test/speech.ps1`、`frontend/src/composables/streamSpeech.ts`、`streamAsr.ts` 与 `pcmCapture.worklet.js`。
- 图像、视频及授权在 `backend/app/api/experience.py`、`backend/app/services/companion_media.py`、`backend/app/services/video_session.py`，交互在 `frontend/src/views/companion`。
- 新增回归在 `backend/tests/test_p7_multimodal.py`。本轮复用现有情景投影迁移。

## 测试记录

- 后端 110 项通过，启用了隔离副本的六库检索回归。前端 27 项通过。Ruff、Python 编译检查、ESLint、TypeScript 及前端 API 生产构建通过。
- 隔离 MySQL/Redis 验证了后台生成任务、检索、授权、撤销和事实失效。临时老人档案和故事在测试后清理。两浏览器验证真实普通 TTS 及停止、情景入口和双端切换。
- 确认六库分别为 101、33、31、30、31、36 片段。运行时以隔离副本检索，正式六库的 36 个活跃发布文件在联调前后 SHA-256 一致。
- 模拟组包括 ASR 传输、测试视觉 Provider、测试视频 Provider、音色权限和故障注入。真实 Provider 组目前是 Windows 普通 TTS。实体组的麦克风识别、网络环境下的流式识别、声学打断、扬声器实际听感及摄像头实机未测试。

## 外部依赖及费用

参考源码将 ASR 及 TTS 与脑服务分开，动态形象通过音频和控制消息接收已生成内容并用 RTC 交付。栖护沿用自己的权限和 LangGraph，Provider 协议及业务代码由本项目实现。上游锁定提交与 MIT 版权见 [第三方来源及许可](P7_THIRD_PARTY_NOTICES.md)。[上游实时通话说明](https://raw.githubusercontent.com/spearsheep/anima-brain/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/live-calls.md)

Vidu S2-Avatar Component 若后续启用，需要可用 API 账户、授权的角色素材、RTC 会话凭证及费用授权。官方当前列价为每秒 0.01 美元，按 60 秒计约 0.60 美元，独立 ASR、TTS 和其他费用按实际账户另计。没有采购服务或调用付费 API。视觉和服务端 ASR 也可采用本地模型，本轮未找到已配置、可直接验证的模型实例。[Vidu 官方价格](https://platform.vidu.com/pricing)

## 入口

- [老人端陪伴聊天](http://127.0.0.1:4324/elder/companion)
- [老人端情景记忆](http://127.0.0.1:4324/elder/chat?view=memory)
- [家属端记忆管理](http://127.0.0.1:4324/family/memories)
