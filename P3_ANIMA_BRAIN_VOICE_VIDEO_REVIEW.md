# P3.0 实时语音、虚拟形象与视觉调研

## 实时语音

| 问题 | 分类 | 核验结论 |
| --- | --- | --- |
| ASR | 源码已实现 | Doubao ASR WebSocket，使用 `/api/v3/sauc/bigmodel`、模型资源和 ASR 密钥。浏览器采集经 AudioWorklet 重采样为 16 kHz PCM。服务端分别处理 interim 与识别完成结果。 |
| TTS | 源码已实现 | 通话固定走 Doubao HTTP 流式语音，24 kHz PCM、分包与音频播放或头像转发。独立 `speak()` 的 ElevenLabs/MiniMax/Doubao 选项不能直接替代通话 TTS。 |
| 实时流式 | 源码已实现 | 浏览器与服务端 WS 音频和状态事件是持续的。回合先生成并提交完整结构化答案，随后才开始合成，首声延时包含 ASR、上下文检索/生成与 TTS。 |
| 连续多轮 | 源码已实现 | `CallSession` 按最终转写逐轮处理并保留同一引擎会话脉络；上游 review 策略遇到需审阅的回合会结束通话，直接移植会打断老人体验。 |
| 打断 | 源码已实现 | 有显式 interrupt；客户端在播放期间用持续音量门限启发式触发打断，服务端取消播放并通知头像；已启动的模型线程与已发音频没有通用的撤回语义。回执记录已生成、已送出、打断等状态，无法据此证明已听到哪些文字。 |
| 端点与 VAD | 源码已实现 / 独立 VAD 待接 | ASR 请求含 `end_window_size=650`，浏览器持续音量判定用于打断。未找到独立可训练的本地 VAD 或声纹识别。 |
| 麦克风管理 | 源码已实现 / 部分需自建 | 显式授权、麦克风 mute、回声消除请求、挂断清轨道、关闭音频上下文。完整设备枚举、主动切麦、音频路由与恢复需实现和实测。 |
| Web SDK | 源码有参考 | 有 React showcase 中相对独立的 TypeScript 媒体控制器和火山 RTC SDK，没有核实到本库独立发布的 Vue/Web 通话客户端。 |
| Vue 3 | 可适配 | 复用事件、状态机和浏览器 API 思路。Vue 用自己的 composable、状态和模板；FastAPI 用同源 HTTPS/WSS、主体和用途授权。 |
| 云服务 | 源码已确认 | 现成通话依赖豆包 ASR、豆包 TTS 及配置的模型。视频额外需要 Vidu 和托管 RTC。默认无凭据。 |
| 本地部署 | 部分已实现 / 音视频需适配 | 记忆内核可本机运行，文本可接同机模型或注入 Provider。现成 CallSession 仍依赖云 ASR/TTS，FunASR 和本地 TTS 需要重新接入音频管线；未确认 Vidu Avatar 能私有部署。 |
| 中文普通话 | 接口有支持，质量待验证 | 默认 `zh-CN`，选项还有 `en-US`、`ja-JP`。普通话实际转写、长者口音与合成清晰度待测。 |
| 中文方言 | 官方文档能力 / 上游未验证 | 火山新流式接口文档列有若干中文方言；Anima 当前通话只接上述语言枚举，且使用的具体 ASR 端点与新文档所列的快照版本可能不同。需验证资源、区域、方言路由及模型，不能从供应商能力推定项目已支持。 |

源码及官方文档见 [音频会话](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/calls.py)、[提供方适配](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/call_providers.py)、[本地 WS](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/call_http.py)、[浏览器控制器](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/examples/showcase/src/liveCall.ts)、[实时通话文档](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/live-calls.md)、[火山流式识别](https://docs.volcengine.com/docs/doubao-voice/access-must-read-1-1?lang=zh)。

## 视频的五种能力

| 能力 | 判断 |
| --- | --- |
| A 形象动画播放 | 能播放实时渲染的远端形象画面，也有公开演示片段；未核实内置可离线驱动的动画引擎。 |
| B 虚拟形象实时音视频 | 有真实源码。服务端创建 Vidu S2 Component 会话，上传已配置的参考图，提交 AI 回复的音频与文本；浏览器订阅托管火山引擎 RTC 的远端同步音视频。 |
| C 老人实时摄像头采集 | Web showcase 可以在用户主动开启后取摄像头实时轨道做本地预览并采样。其摄像头不会作为 RTC 连续推流给 S2。 |
| D 画面理解 | 支持单图和最近快照理解。Web showcase 按间隔约 2 秒发送宽度最多 640px 的 JPEG，服务端只在用户回合开始时选用 5 秒内的新鲜快照并调用配置的视觉模型。没有连续视频流理解与常驻观察。 |
| E 双向实时音视频和视觉理解 | 有 B 加上对话轮次的单帧视觉组合。未找到双向连续视频推拉、连续视觉推理或用于安全监测的能力。 |

## 传输、权限与生命周期

- Vidu S2 Component 负责 Avatar 渲染和音画同步，Doubao 在本链路只承担语音识别与合成，角色回复由当前语言模型生成。上游向 Vidu 提交回复 PCM 和文本，音画同步在供应商端完成。嘴型同步效果、动作稳定性和端到端视频延迟需真机测量。Web UI 只订阅 RTC 远端，并防止本地 PCM 双放音。
- 服务端发起创建，带头像参考和 `managed_rtc={provider:volcengine,enable_recording:false}`，向浏览器传 RTC app/channel/user/token。建议仅领取本次用途的订阅凭据并保持服务端会话短时可用，RTC token 实际 TTL 与撤销能力以供应商/账户为准。Vidu 文档也列出其他托管商，上游校验只接受火山。组件、账号、数据地域、参考图/肖像及云处理条款单独核验。SDK 许可证与云服务条款分别管理。 [Vidu S2 参数](https://platform.vidu.com/vidu-stream/doc/s2-avatar/component/parameters) · [上游 RTC 适配](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/call_providers.py#L203) · [依赖条款](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/THIRD_PARTY_NOTICES.md)。
- Showcase 生命周期包含用户确认、麦克风授权、建链、头像准备、首帧解码才就绪、显式挂断、Socket/RTC/媒体回收，默认 10 分钟；失败不会自动重建。未知的收费会话结果需先追踪/确认关闭后才重新建，崩溃回收用受保护的会话状态与人工复核。
- 前端需验证 Windows 的 Chrome/Edge、Android Chrome、iOS/iPadOS Safari 和目标国产浏览器。HTTPS、权限拒绝、自动播放、页面后台、音频路由、WebView 和弱网均单测。官方 RTC SDK 的最低浏览器版本只覆盖单个供应商 SDK，不能替代 Vue、AudioWorklet 和综合链实测。 [火山 RTC 浏览器兼容](https://docs.volcengine.com/docs/real-time-communication/web-sdk-browser-compatibility-known-issues?lang=en) · [浏览器媒体授权](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)。
- 源码有视觉观察进入回合并可能记入来源历史。与用户陈述不同，视觉观察只能被标记为模型观察。项目首选默认无相机，先单独授权一次画面分享，收回同意、挂断或离开即关闭轨道并清帧，不默认录制、落盘或保存图像引用。必要时由老人/被授权人员明确核实后仅保存人工确认的事实。视觉辅助不能用于单独做身份识别、医学诊断或判定紧急事件。[快照与隐私](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/docs/live-calls.md#L71) · [视觉输入参数](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/src/companion_engine/brain.py#L46) · [图片归因测试](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/tests/test_sdk_multimodal.py#L127)。

## 后续适老交互

首页保持“和 AI 说话”大按钮；进入可选视频时用“和 AI 视频聊天”明确身份，固定展示“AI 陪伴助手”和文字字幕。只要出现真人家属联系，需要由老人发起明确动作并标“联系家人”。显示“正在连接”“我在听”“AI 正在说话”“已断开”及麦克风/相机状态；摄像头单独授权并可随时关闭。高对比度，少步骤，大字“大按钮”，显著“结束通话”。网络中断先停止采集，明确提供“重新连接”“继续语音”“改用文字”“联系家人”，恢复只由用户触发。拒绝麦克风不影响文字；摄像头拒绝或关闭不影响头像和语音。

## FunASR、Qwen、TTS 边界

采用 `StreamingAsr`、`StreamingTts` 与 `ReplyProvider` 三个可替换契约，保持格式、回合 ID、打断、取消及限流，隔离厂商回执。FunASR 官方有 Paraformer 流式模型和 FSMN-VAD，可选本地部署验证，具体方言覆盖、模型许可、硬件及老人语音 CER 待核验。Qwen 可通过阿里云 OpenAI-compatible Chat API 或本地自定义 adapter；逐型号验证 JSON object / 非思考模式、字段长度、错误和超时。普通 TTS 优先，亲属音色另行授权且始终揭示合成，依赖既有语音授权业务。

官方依据见 [FunASR 模型库](https://github.com/modelscope/FunASR/blob/main/model_zoo/modelscope_models.md)、[百炼兼容 Chat API](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions)、[百炼结构化输出](https://help.aliyun.com/zh/model-studio/qwen-structured-output)、[上游通话测试](https://github.com/spearsheep/anima-brain/blob/1acd8d1b537ed32a9d6181759188edc6e905e305/tests/test_calls.py)。
