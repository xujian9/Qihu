# P6.2 老人端实时语音架构

日期 2026-11-30。适用页面 `/elder/companion`。

## 接口与边界

老人主动点击 → 浏览器 `SpeechRecognition`（`zh-CN`、`interimResults=true`、`continuous=false`）→ 页面展示增量转写 → 本轮停止收音并收到最终结果 → 已登录的 `personal.open` / `personal.turn` → FastAPI 权限校验与 LangGraph → 页面显示回复和单独的依据 → 本机中文 `SpeechSynthesis` 朗读回复正文。

- `AsrProvider` 提供 `start`、`stop`、`cancel` 和能力探测。`AsrEvents` 定义 `partialTranscript`、`finalTranscript`、`speechEnded`、`error`。收音反馈与可停止状态由 Provider 提供。默认 Provider 兼容 Web Speech 的标准和 `webkit` 构造器。
- 流式识别以浏览器增量事件呈现。浏览器 `speechend` 可结束一轮，用户也可以选择「说完了」。在识别会话 `end` 之后才提交最终文字，保证转写完整与麦克风释放。多个结果事件只更新本轮草稿。
- 文字和语音共用老人账户、原会话 ID 和前一轮问题。FastAPI 继续执行老人档案、会话、个人记忆和撤销校验。LangGraph 继续执行风险优先分流、P2 检索与 P3 记忆召回。语音提交 `allow_model=false` 和 `propose_memory=false`。
- 朗读使用 `SafeChatMarkdown` 渲染后的正文文本。专业依据和记忆依据仍在界面分开展示。浏览器语音不可用时保留可阅读的回复。语音合成仅选 `localService=true` 的中文声音。

## 状态及切换

| 状态 | 进入条件 | 可用操作和离开条件 |
| --- | --- | --- |
| `IDLE` | 初始、结束会话、或本轮朗读结束 | 主动开始或继续；麦克风关闭 |
| `LISTENING` | 用户点击开始、继续或重试 | 先显示权限请求；收到音频事件后显示收音；主动结束或浏览器检测到说话结束 |
| `TRANSCRIBING` | 用户停止、本机语音结束、或浏览器结束采集 | 等待最终转写；可结束会话或切回文字 |
| `THINKING` | 收到有效最终转写并发起现有 `turns` 请求 | 等待回复；支持取消、超时和网络掉线 |
| `SPEAKING` | 收到后端回复，准备本机朗读 | 按 TTS `start` 区分准备与正式朗读；可停止或打断后开启下一轮 |
| `INTERRUPTED` | 用户取消当前朗读 | 可继续说话或回文字 |
| `ERROR` | 权限拒绝或撤销、空白、识别服务或网络异常、工具或播放超时 | 显示具体提示及可展开的错误码；支持重试或切回文字 |

一次只维护一个识别实例、一个请求和一个朗读。轮次标记使过期的完成事件失效，`AbortController` 向现有 FastAPI 请求传播取消。切后台、路由离开、结束会话和账号切换均清理资源。用户可以在浏览器权限支持的情况下撤销授权并立即停止本轮，其他情况依赖原生错误、停止和超时。结束后每轮都须主动重新开启麦克风。

## 指标与扩展

会话内使用 `performance.now()` 记录说完到最终转写、转写到回复、回复到原生朗读开始、从点击到本轮完成或打断的时间、打断到发出取消指令。指标只在当前页面展示。浏览器若未报告结束事件，则该项耗时省略。

后续可通过 Provider 契约引入本地或云端 ASR、WebSocket 传输或独立 VAD。朗读回调为后续流式 TTS 留出接入点。方言、授权亲属声音及虚拟形象需要独立验证和授权。

浏览器接口兼容性和事件语义参考 [Web Speech API 规范](https://webaudio.github.io/web-speech-api/)、[增量结果接口](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition/interimResults) 和 [语音合成取消](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesis/cancel)。
