# P6.2 老人端实时语音实现记录

日期 2026-11-30。隔离试用入口 [老人端 AI 陪伴](http://127.0.0.1:4324/elder/companion)。

## 现状核查与实现

| 核查对象 | 实际发现与处理 |
| --- | --- |
| P6.1 和老人端页面 | 同页已有单次按键说话、停止、转写确认及朗读按钮。保留原有入口，新增显眼的「开始语音会话」，主动点击后才进入自动提交的单轮模式 |
| P6.1 浏览器兼容 | 既有验收只记录虚拟设备、权限拒绝、文本后端链和朗读；实体麦克风与普通话的完整链仍待验证 |
| FastAPI 与 LangGraph | `backend/app/api/companion.py` 的 `execute_turn` 调用 `run_graph`。接口继续使用登录身份和同一老人会话，老人端隐藏内部 Agent 轨迹 |
| P2 专业知识与 P3 记忆 | 服务端工具继续检索六库，个人记忆返回前再次验证修订与授权。语音不生成待确认记忆 |
| P4.5 文本模型 | 已有可配置 Provider。当前隔离启动器关闭外部模型，语音模式请求同时关闭模型授权。朗读照护资料、确认记忆、风险分流等实际返回内容 |

## 修改文件

| 文件 | 变更 |
| --- | --- |
| `frontend/src/composables/voiceInput.ts` | 浏览器 ASR 契约、增量与最终事件、实际收音指示、权限撤销、旧事件清理。保持 P6.1 的人工确认路径 |
| `frontend/src/composables/realtimeVoice.ts` | 语音状态机、异步去重、取消、故障降级和本轮耗时 |
| `frontend/src/composables/speech.ts` | 原生本机中文合成增加实际播放开始、结束与失败回调 |
| `frontend/src/views/companion/ElderCompanionChat.vue` | 大按钮、实时文字、错误详情和结束、重试、切回文字、打断。复用同一 FastAPI 调用和回复渲染 |
| `frontend/src/styles/elder-companion.css` | 沿用语义色与圆角，加入响应式语音面板和收音指示 |
| `frontend/src/composables/realtimeVoice.test.ts` | 增加状态机自动化用例 |
| `P6_2_REALTIME_VOICE_*.md`、`IMPLEMENTATION_STATUS.md` | 交付记录、测试边界和项目进度 |

新增能力通过组合函数和同页语音面板实现，无新增后端依赖、接口、表或路由。捕获最长 30 秒，等待权限 20 秒，转写等待 12 秒，等待后端 30 秒，等待朗读开始 10 秒，朗读保护上限 120 秒。这些计时器用于超时和资源保护，提交及完成取决于真实事件。超过 300 字的转写保留为待核对的文字草稿。掉线或回复超时也会保留已识别文字。

## 隔离启动

当前测试站复用独立 MySQL、Redis 和 RAG 副本，仅绑定回环地址。已有站点运行时可直接访问。需要启动或停止时，从项目根目录执行对应命令。

```powershell
& .\scripts\local-test\launcher.ps1 start
& .\scripts\local-test\launcher.ps1 stop
```

网页 `127.0.0.1:4324`，FastAPI `127.0.0.1:8024`。使用已有虚构老人测试账号。
