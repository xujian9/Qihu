# 栖护 P7.8 Vidu S2 Component 与托管 RTC

## 上游源码与验证依据

本轮审查公共源码树 `54b915b58624151495ed2be2043df6dbe1dafdaa`。栖护运行时继续使用已有的 Companion Engine 0.6.0（固定提交 `1acd8d1b537ed32a9d6181759188edc6e905e305`）。审查副本与已安装包的 `call_providers.py` SHA-256 一致，均为 `79d4753a8d4315874a57453c101b3e7e0d856c80dadc3be862287f9851c09546`。

| 主题 | 审查位置与结论 |
| --- | --- |
| SDK 会话、ASR、TTS、字幕事件 | `calls.py` 的 `CallSession` 管理状态、轮次、转写、取消和收据。示例将 16 kHz 麦克风 PCM 送给豆包 ASR，再调用 Companion Engine 和豆包 TTS。生成的 24 kHz PCM 按实时节奏推送给数字人。 [SDK 会话](https://github.com/spearsheep/anima-brain/blob/54b915b58624151495ed2be2043df6dbe1dafdaa/src/companion_engine/calls.py) |
| Vidu S2 Component | `call_providers.py` 的 `ViduAvatar` 建会时请求火山引擎托管 RTC、关闭录制。服务端用 Vidu 会话密钥连接 WS，完成初始化，发送回复字幕事件、PCM、打断和挂断，最后查询服务端结束状态。 [Provider 源码](https://github.com/spearsheep/anima-brain/blob/54b915b58624151495ed2be2043df6dbe1dafdaa/src/companion_engine/call_providers.py) |
| 浏览器接收音画与资源清理 | `liveCall.ts` 使用火山引擎 Web SDK 加入房间并订阅远端音视频。首个解码帧才算准备好，停帧后关闭。视频由远端媒体流提供音频，客户端停用平行 PCM 播放。 `CallOverlay.tsx` 管理字幕、打断、挂断。 [示例前端](https://github.com/spearsheep/anima-brain/blob/54b915b58624151495ed2be2043df6dbe1dafdaa/examples/showcase/src/liveCall.ts) |
| 验证入口 | `examples/call_from_wav.py` 提供固定 WAV 输入，`examples/showcase/tests/calls.mjs` 覆盖示例调用，`docs/verification.md` 报告已接真实 Vidu、Chrome 解码 1024×1024、前后帧计数及挂断查询为 ended。这是上游报告。 [上游验证记录](https://github.com/spearsheep/anima-brain/blob/54b915b58624151495ed2be2043df6dbe1dafdaa/docs/verification.md) |

## 栖护适配

- FastAPI 先建立栖护侧会话，再经专有端点进入托管 RTC。Redis 会话按登录会话、操作者、老人和会话 ID 隔离。检查老人角色及档案访问权。建会返回前、外发前和播放期间复核授权。客户端只拿到入房资料，Vidu API Key 和 WebSocket 密钥留在服务端。浏览器 SDK 仅接收音视频。
- 真实适配直接导入上游 `ViduAvatar`。栖护继续用 Vosk 识别输入、现有 LangGraph 形成最终回复、Windows 本机 TTS 生成普通话 PCM24k。供应商仅接收允许外发的普通陪伴回复文本和合成音频。私人记忆、情感线索、由偏好改变的回复、医学分流及专业证据继续由栖护本地展示或朗读。
- 合照处复用现有视频区域，托管 RTC 使用 SDK 的远端播放器。首帧后才可以送回复。字幕按栖护的回复 ID 与推送阶段联动，挂断和打断时清空。字幕时间基于服务端 PCM 推送进度，真实 RTC 网络延迟和口型同步尚无实测。挂断、超时、失联和播放故障恢复合照。仅确知尚未向供应商发送音频时自动回退同条本地朗读，其他失败显示正文并保留手动朗读，避免同一回复播放两遍。
- 开关默认关闭。隔离试验以单实例运行，Redis 限一次建会尝试/24 小时，默认会话时长 120 秒，尝试失败也占用额度。成功或失败均使用上游关闭和状态核对。若建会反馈丢失或无法确认结算，需要到 Vidu 控制台核对，不能把本机时长直接当作供应商账单上限。生产化前仍需跨进程会话持久化和费用核对。

主要实现为 [Vidu 适配](backend/app/services/vidu_video.py)、[会话权限](backend/app/services/video_session.py)、[FastAPI 建会](backend/app/api/experience.py)、[回复交付](backend/app/api/companion.py)、[托管 RTC 客户端](frontend/src/composables/managedVideoRtc.ts) 和 [老人端](frontend/src/views/companion/ElderCompanionChat.vue)。

## 开通前确认

| 条件 | 说明 |
| --- | --- |
| 服务账户 | 经授权的 Vidu S2 Avatar **Component** 可用账户与服务端 API Key，确认账户地区及托管 `volcengine` 可用。境内外地址分别为 `https://api.vidu.cn`、`https://api.vidu.com`。 |
| 测试形象 | 一张具有外部服务处理授权、Vidu 可访问的 HTTPS 单人物图。首轮使用有授权的虚构形象，栖护首页合照继续只用于页面展示。 |
| 启用范围 | 隔离环境本地普通话 TTS、指定虚构老人 ID、账户预算、允许向对应服务发送测试回复及音频。覆盖真实首帧、扬声器出声、字幕偏差、打断、关闭回执与账单后再评估是否扩大使用。 |
| 隔离配置 | 可向本机受控的 `%LOCALAPPDATA%/Qihu/LocalTest/settings.env` 提供 `QIHU_TEST_VIDU_VIDEO_ENABLED`、`QIHU_TEST_VIDU_API_KEY`、`QIHU_TEST_VIDU_BASE_URL`、`QIHU_TEST_VIDU_AVATAR_IMAGE_URL`、`QIHU_TEST_VIDU_ELDER_IDS`（JSON 数组）、`QIHU_TEST_VIDU_MAX_SECONDS`。凭证以受控方式交接。 |

官方国际价格页列出 Component 为 **US$0.01/秒**。组件参数文档给出 **1 积分/秒（人民币 ¥0.03125/秒）**，低于 45 积分无法启动，托管 RTC 不另加收费项。两分钟按公布单价约为 US$1.20 或 ¥3.75，最终适用费率、实际计费时段与账户授权以服务控制台为准。栖护试验使用本地 ASR/TTS，不要求另开豆包。 [国际价格页](https://platform.vidu.com/pricing) · [组件参数和计费](https://platform.vidu.com/vidu-stream/doc/s2-avatar/component/parameters)

## 当前验收

- 本地真实通过：Chrome、Edge 打开已启动的隔离站，合照区域在视频未配置时保持展示，入口明确显示「视频暂未开放」，直接尝试建会返回 HTTP 503。本机 Windows 合成的 WAV 经验证为 24 kHz 单声道 PCM16。双浏览器固定音频本地 Vosk 到 TTS 通过，包含打断。固定音频属于工程验证。
- 离线 Mock 通过：覆盖栖护 FastAPI、LangGraph 权限及安全分流、音频分帧和额度限制。另用实际 Anima Brain ViduAvatar 代码连接模拟 HTTP/WS，验证类型 1/10/7/5、PCM 和结束状态查询。前端用 SDK 替身验证只接收、首帧判定、静音、退房。Chrome、Edge 注入建会失败时均从同一合照区域恢复照片，本地语音入口可见。已有 SDP Provider 回归通过。
- 真实 Vidu 和火山 RTC **受凭证与预算确认限制**。本轮未发现可启用的 Vidu 凭证，没有创建付费房间或调用推理接口。供应商视频首帧、真实口型、字幕偏差、音频无重复及账单尚待真实验收。
- 产物包含 Anima Brain MIT 许可和第三方声明、火山引擎 RTC SDK 4.69.5 BSD-3-Clause、EventEmitter3 MIT。前端 SDK 按需加载，其构建产物约 2.10 MB（gzip 约 641 kB）。

后端 127 项、前端 32 项全部通过。Ruff、ESLint、TypeScript、生产构建通过。构建报告 RTC 延迟加载包超出 500 kB 警告阈值。

[老人端陪伴](http://127.0.0.1:4324/elder/companion) · [家属端](http://127.0.0.1:4324/family/memories)。浏览器记录、合照截图及语音记录存于 `%LOCALAPPDATA%/Qihu/LocalTest/p78`。

## 2026-12-06 复验

通过 `git ls-remote` 确认上游 HEAD 仍为 `54b915b58624151495ed2be2043df6dbe1dafdaa`。复核此版本公开源码及本机保存的同版文件。上游 `ViduAvatar.open()` 向 Vidu 创建 Component 会话，在服务端建立 WebSocket、完成 `conn_init` 并返回浏览器订阅凭证。`signal()`、`send()` 和 `close()` 分别负责控制消息、PCM 帧和挂断核验。语音侧 `DoubaoASR` 和 `stream_speech()` 描述的是上游，栖护采用本机 Vosk 和 Windows TTS。 [Vidu、ASR 和 TTS 源码](https://github.com/spearsheep/anima-brain/blob/54b915b58624151495ed2be2043df6dbe1dafdaa/src/companion_engine/call_providers.py)

上游 `call_endpoint()` 在自有 WebSocket 转发音频与事件。`CallSession.read_asr()` 处理转写，`run_turns()` 编排对话，`play()` 供给语音和数字人，`interrupt()`、`close()` 取消轮次并释放资源。浏览器 `LiveCall.start()` 捕获音频，`avatar()` 加入托管 RTC、绑定远端视频并检测首帧，`CallOverlay.handle()` 展示转写字幕和会话状态。`call_from_wav.py` 验证固定音频输入，上游真实首帧及挂断记录来自其 `docs/verification.md`。 [WebSocket](https://github.com/spearsheep/anima-brain/blob/54b915b58624151495ed2be2043df6dbe1dafdaa/src/companion_engine/call_http.py) · [会话编排](https://github.com/spearsheep/anima-brain/blob/54b915b58624151495ed2be2043df6dbe1dafdaa/src/companion_engine/calls.py) · [浏览器 SDK](https://github.com/spearsheep/anima-brain/blob/54b915b58624151495ed2be2043df6dbe1dafdaa/examples/showcase/src/liveCall.ts) · [字幕组件](https://github.com/spearsheep/anima-brain/blob/54b915b58624151495ed2be2043df6dbe1dafdaa/examples/showcase/src/CallOverlay.tsx) · [固定音频入口](https://github.com/spearsheep/anima-brain/blob/54b915b58624151495ed2be2043df6dbe1dafdaa/examples/call_from_wav.py)

栖护播放器按火山 RTC 发布事件分别订阅音视频，去重后等待两种媒体就绪且浏览器已解码画面。订阅权限过期、连接丢失、远端撤流和停帧均收敛至同一清理流程。清理时先静音，退房最多等待 3 秒，然后销毁实例。播放权限被拒绝时保留手动恢复入口。服务端合并重复打断，在停止指令送出之前拒绝下一次入队。前端打断时取消等待中的回复，且已交给供应商的回复不会因为页面先关掉播放器而自动重复朗读。新增回归覆盖分离发布、重复订阅、连接丢失、自动播放拒绝、退房超时、重复建会和打断竞态。 [播放器](frontend/src/composables/managedVideoRtc.ts) · [老人端](frontend/src/views/companion/ElderCompanionChat.vue) · [打断与下发](backend/app/services/vidu_video.py)

| 验收层级 | 复验结果 |
| --- | --- |
| A 源码适配 | 完成。实际调用上游 ViduAvatar，栖护保留认证、Vosk、LangGraph、专业证据、记忆权限及本地 TTS。普通陪伴的可外发回复可经适配器下发。 |
| B RTC 接口及播放器 Mock | 通过。服务端离线协议、浏览器 SDK 替身及 Chrome、Edge 建会错误注入均覆盖。重复连接拦截、账号隔离和结束清理按自动化用例验证。 |
| C 真实 RTC 播放 | 受服务配置及费用授权限制。隔离配置中没有 Vidu 配置项。Chrome 和 Edge 实际站点均显示默认合照，真实关闭态建会各返回 503。连接成功率与供应商首帧无样本。 |
| D 真实数字人同步 | 未验证。字幕跟随本地回复轮次和 PCM 发送阶段，真实音画差、字幕差及远端停声耗时无样本。 |
| E 实体麦克风三轮 | 待人工验收。自动化在 Chrome 和 Edge 各使用一轮固定 WAV，实际跑通本机转写、LangGraph、普通话 TTS 和停止指令。 |

固定 WAV 从转写到回复耗时 Chrome 179 ms、Edge 212 ms，回复到本机播放开始分别为 1545 ms、1080 ms。两次停止指令均在 1 ms 发出，该数值为本机指令延迟。详细记录见隔离目录 `rtc-followup-browser.json`、`rtc-followup-voice.json` 及双浏览器截图。后端含六库用例 129 项、前端 34 项通过。Ruff、ESLint、TypeScript 和 API 模式生产构建通过，构建仍提示 RTC 包体积。隔离站 FastAPI 就绪检查确认 MySQL 和 Redis 正常。

Vidu 官方还公布面向部分新账号的 2,000 积分限量试用活动。账号资格、剩余额度以及是否适用于 Component 须以实际控制台为准。首次实测需要合法 Component Key、可外部处理的单人测试图、允许的虚构老人 ID，以及用户明确批准最多一次真实会话的费用和测试数据范围。隔离环境继续使用托管火山 RTC，入房凭证由 Vidu 签发。首次建会后记录首帧、音画与字幕、打断、结束状态和实际账单。 [试用活动](https://platform.vidu.com/docs/digital-human) · [组件接口与计费](https://platform.vidu.com/vidu-stream/doc/s2-avatar/component/parameters)
