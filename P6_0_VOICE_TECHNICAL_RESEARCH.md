# P6.0 语音技术调研

2026-11-29 · 栖护老人端

## 现状核查

- 老人端 `/elder/companion` 已有文字草稿、3 种快捷话题、回复依据及独立记忆选项。首页原入口为「我想打字」。家属方言页面已有 `MediaRecorder` 本地回听与预置示例，陪伴页已有照片本机朗读能力。
- 文字消息由 `personal.turn` 发送到 FastAPI 的 `POST /api/v1/elders/{elder_id}/conversations/{conversation_id}/turns`。服务端校验会话归属和对象权限后运行 LangGraph，安全节点可优先分流。专业问题调用六库 RAG，记忆查询走现有已确认事实与授权范围校验，响应前复查记忆版本和权限。
- 隔离启动脚本使用独立 MySQL、Redis、RAG 工作副本及个人记忆目录，明确清空云模型配置。已访问实际 readiness 接口并复核状态。专业请求实测返回依据，普通聊天实测返回模型关闭提示。 [FastAPI 对话入口](backend/app/api/companion.py) · [LangGraph 工作流](backend/app/agents/care_graph.py) · [隔离启动配置](scripts/local-test/serve.py)

## 方案取舍

| 方案 | 本轮用法 |
| --- | --- |
| Web Speech API 的 `SpeechRecognition` | 使用浏览器原生 ASR，请求 `zh-CN`，支持标准和 WebKit 前缀接口。无需安装应用依赖。不同浏览器可能使用在线引擎，按键前展示此边界。接口或服务缺失时继续打字。 [Web Speech 规范](https://webaudio.github.io/web-speech-api/) · [识别兼容性和数据处理](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition) |
| `MediaRecorder` | 可生成本机音频 Blob，适合将来接离线 ASR。当前老人端直接让浏览器识别，不额外录制或保存 Blob。 [MediaRecorder API](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder) |
| 设备端 ASR | 浏览器端 `processLocally` 需要浏览器实现及可用语言包。离线 Whisper 需要模型和部署评测。本轮没有触发语言包或模型下载。 [浏览器设备端识别](https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API/Using_the_Web_Speech_API#on-device_speech_recognition) · [Whisper 官方仓库](https://github.com/openai/whisper) |
| `SpeechSynthesis` | 复用本地中文音色和播放控制。只选择浏览器标记为 `localService` 的音色，缺少音色时保留文字。 [语音合成 API](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesis) · [本地音色标志](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisVoice/localService) |

ASR、TTS 在前端分别封装。日后可替换 ASR，只需交付确认前的转写字符串。TTS 接收已显示的回复正文。两者共用现有确认发送和权限链路。实际普通话识别按设备验证，当前自动化没有取得非空原生转写；方言能力未验收。
