# 栖护（Qihu）功能完成状态清单

**更新日期：** 2026-12-15

| 模块 | 状态 | 真实性标记 | 备注 |
|---|---|---|---|
| 老人端/家属端/管理端身份认证与跨户隔离 | 已完成并通过验收 | `REAL_BACKEND` | Cookie + CSRF + Redis 会话即时失效 |
| 普通话/粤语独立安全分流与脱敏告警 | 已完成并通过验收 | `RULE_RESPONSE` | 优先于 LLM，模型故障时仍 100% 生效 |
| LangGraph 多智能体路由 + Qwen3-4B Vulkan 对话 | 已完成并通过验收 | `REAL_MODEL` | 含 `chat4b_supervisor.py` 故障恢复与 `LocalTurnQueue` |
| 六库专业 RAG（537 权威片段） | 已完成并通过验收 | `REAL_RAG` | 与个人长期记忆完全隔离 |
| P6.1 个人长期记忆增强（Anima Brain 独立 SQLite） | 已完成并通过验收 | `REAL_MEMORY` + `REAL_MODEL` | 10 类记忆、提取与否定/敏感词拦截、多轮偏好召回、老人时间线纠错/撤销/分享、家属授权隔离 |
| P6.2 图片多轮视觉理解与个人记忆融合 | 已完成并通过验收 | `REAL_MODEL` + `REAL_MEMORY` | 原「图片与音色」弹窗修复、SmolVLM → Qwen3-4B、`image_id` 连续追问、相机确认、照片故事转待确认回忆与跨会话召回/撤销 |
| P6.3 个性化 AI 角色与 Breeze-TTS 2 音色/语速配置 | 已完成并通过验收 | `REAL_MODEL` | AI/老人称呼、温和/耐心慢聊风格、3 档已验证 Breeze-TTS 音色、慢速指令+0.85x 等音高播放与实时试听 |
| P6.4 实时语音对话与语音+内联图片多模态融合 | 已完成（实体麦/摄像头待实机复核） | `REAL_MODEL` + `RULE_RESPONSE` | Vosk 普通话真流式 + SenseVoice 粤语分段 ASR、连续语音状态机与打断、暂停/继续播放、语音直聊内联照片、认知障碍专项与安全优先 |
| 语音识别（Vosk/SenseVoice）与 Breeze-TTS 2 朗读 | 已完成（外设需实机复核） | `REAL_MODEL` | 支持按句分段流式播报、暂停/恢复及 Windows SAPI 回退 |
| 家属端照护计划、提醒、相册与告警闭环 | 已完成并通过验收 | `REAL_BACKEND` | MySQL 持久化 + 备份恢复脚本 |
| 3D 手指康复操（`/elder/finger-exercise`） | 已完成 | `REAL_FRONTEND` | Three.js + MediaPipe Hands |
| 视频陪伴（Vidu / Managed RTC） | 未启用外部服务 | `UNCONFIGURED` | 留作 P6.6 阶段 |
| 科研/训练/实验演示页（`Experiments`/`Training`/`Sensors`） | 演示/占位 | `MOCK` / `HYBRID` | 与正式业务页严格区分 |
