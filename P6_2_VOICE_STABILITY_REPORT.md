# P6.2 实时语音稳定性与回归报告

日期 2026-11-30。隔离测试站 [栖护老人端](http://127.0.0.1:4324/elder/companion) 已重启并可访问。FastAPI 就绪检查确认 MySQL 和 Redis 正常。使用现有虚构老人测试账号。

## 修复及验证

- ASR 开始时绑定轮次，旧增量、结束、转写和错误事件均被丢弃。实际浏览器识别会话仍以实例作为第二层校验。空结果不会发请求。检测到浏览器停止收音后，即使「说话结束」事件迟到，也会进入有超时保护的转写等待。单轮语音结束由浏览器判定；自然停顿截断需用实体设备量测。 [Web Speech API 事件顺序](https://webaudio.github.io/web-speech-api/#speechreco-events)
- 「打断并说话」撤销上一轮回调和语音队列后才开启麦克风。浏览器有效播放开始后，双端各连续打断八次，从系统接口观测播放停止、下一轮可收音。页面隐藏、离开、切回文字和网络断开会清理活动资源。已转写且等待回复时切回文字可保留草稿，本轮无自动重发。
- 拒绝权限、权限撤销、空转写、声音服务不可用和掉线有明确状态。TTS 缺少可用本机中文声音或出现设备错误时保留书面回复，并给出独立提示。基本页面不展示模型错误或诊断代码；错误码和耗时在折叠诊断区。
- 切换到新会话验证了独立的会话 ID 和上下文；语音不会自动保存候选记忆。同一页面内连按、重复识别结果不会重复发送。这里验证的是前端单轮闭锁与真实接口表现，API 未引入跨客户端的幂等令牌。网络中断可能发生在服务端已收到请求之后，本轮客户端不会自动重试，也不会为普通语音写聊天消息表。

## 测试覆盖

Chrome 158（1366×768）和 Edge 158（390×844）均实际启动浏览器，在隔离站使用真实登录、FastAPI／LangGraph 和本机中文 TTS。ASR 用可控事件，浏览器授权通过虚拟设备另行检查。每端 9 条语音成功路径各有一条 POST 和一次原生朗读开始，验证了正文逐条与 TTS 输入一致。另复验了原有按键说话人工确认、浏览器不支持的文字回退、TTS 故障、退出和权限撤销。

| 检查 | 实际结果 |
| --- | --- |
| TypeScript、ESLint、API 模式生产构建 | 通过 |
| Vitest | 24 项通过，其中实时语音状态机 7 项 |
| 后端完整回归（开启六库各自及联合测试） | 62 项通过，无跳过。覆盖 P4.5 离线 Provider、P3 权限及 P2 六库 |
| Chrome、Edge 双浏览器 | 用户指定的 8 条输入和补充的 RAG 问题均通过；原生朗读核对每端 9 条 |
| 本机付费调用 | 0 次，新增费用 0 |

热启动单次浏览器样本中，专业问答从转写到真实回复为 Chrome 311 ms、Edge 145 ms，从回复到本机 `start` 事件为 Chrome 48 ms、Edge 21 ms。ASR 事件来自测试替身，本轮没有据此估算普通话识别耗时。扬声器实际静音、麦克风硬件行为、准确率和自然停顿效果均待人工实测。

## 修改文件

- 前端 `frontend/src/composables/voiceInput.ts`、`realtimeVoice.ts`、`speech.ts`、`realtimeVoice.test.ts`，页面 `frontend/src/views/companion/ElderCompanionChat.vue` 及 `frontend/src/styles/elder-companion.css`。
- 后端 `backend/app/api/companion.py`、`backend/app/agents/care_graph.py`、`backend/app/rag/safety.py`、`backend/app/services/companion_fallback.py`、`backend/tests/test_p62_companion.py`。
- 正式 `qihu-p1`、真实数据、P2 索引、P5 Colab 任务和模型文件未操作。

[接口和真实调用日志](P6_2_P4_5_INTEGRATION_REPORT.md) · [实体麦克风验收表](P6_2_REAL_MIC_ACCEPTANCE_CHECKLIST.md)
