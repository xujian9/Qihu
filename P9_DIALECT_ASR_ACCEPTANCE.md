# P9 粤语识别实施与隔离验收

2026-12-06。粤语首版使用真实本机模型完成录音回放、转写核对、LangGraph 对话与普通话朗读。粤语实体麦克风、老年人口音、真实环境噪声及紧急语音召回仍待验收。

## 选型与许可

| 方案 | 支持和许可 | 本轮结论 |
| --- | --- | --- |
| Vosk small-cn 0.22 | 中文普通话基线，Apache-2.0 | 保留现有流式转写和断句。 [官方模型表](https://alphacephei.com/vosk/models) |
| SenseVoiceSmall 粤语微调版 | 西工大 ASLP 的 WSYue-ASR 粤语微调，模型卡标注 Apache-2.0。SenseVoice 源码为 MIT，原模型适用 FunASR Model License 1.1，发布前应一并核查底座和转换产物条款 | 选用 sherpa-onnx INT8，固定 `yue`，CPU 运行。 [微调模型](https://huggingface.co/ASLP-lab/WSYue-ASR) · [转换文档](https://k2-fsa.github.io/sherpa/onnx/sense-voice/pretrained.html) · [SenseVoice](https://github.com/QwenAudio/SenseVoice#license) · [底座模型条款](https://raw.githubusercontent.com/modelscope/FunASR/main/MODEL_LICENSE) · [sherpa-onnx 许可证](https://github.com/k2-fsa/sherpa-onnx/blob/master/LICENSE) |
| Qwen3-ASR-0.6B | Apache-2.0，官方说明覆盖四川话等方言 | 四川话候选。此轮未安装和运行，CPU 内存、延迟和 GPU 预算待基准实测。 [模型卡](https://huggingface.co/Qwen/Qwen3-ASR-0.6B) · [四川话语料项目](https://github.com/ASLP-lab/WenetSpeech-Chuan) |

隔离站加载 sherpa-onnx 1.13.8。在 [固定模型版本](https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09/tree/355f4d4884d8afd08aef04b9007a8556d7b463b2) 校验 ONNX 权重和词表。权重 237,115,547 字节，SHA-256 为 `12ca1a2ae7ecf3e0019ef2822307ee0b5cadc9196569e379b4c4026f8205276d`。词表按 Git blob SHA-1 校验，值为 `2cfc92fc2ff26aaa690b7c01fd96b41109413881`。

## 业务链路

- 老人从现有陪伴页选择粤语或普通话。粤语点“说完了”后本机解码，页面显示原始转写和可编辑的发送用文字。修改或确认由老人完成。粤语为逐轮离线识别。普通话沿用 Vosk 增量转写和静音结束。
- 术语标准化通过版本化、最长短语优先的映射处理照护用语。词表之外保留原文，覆盖有限。转写和更正稿均进入现有安全预检，随后按正常权限调用 LangGraph、P2 和 P3。发现紧急表述可先显示求助指引，粤语对话始终需要确认，语音结果无权创建记忆或触发外部模型及视频提交。
- 双端复用既有语言偏好。家属可在权限范围内协助设置和查看识别计数，统计仅含有结果、空结果、不可用次数。家属无录音权限。Redis 统计滚动保留 7 天，不写入音频和转写。服务以 16 kHz 单声道 PCM 接收单轮音频，最多 30 秒，结束或异常时释放识别与录音资源。退出当前聊天会话时原话随本地会话界面状态清除。
- 回复复用屏幕正文和本机普通话 TTS。粤语模型不可用、麦克风失败或转写为空时，可以重试、切普通话或使用文字聊天。切回文字或核对时掉线均保留原话和更正稿，恢复网络不会自行发送。

## 真实模型与浏览器结果

| 项目 | 测试结果 | 解释 |
| --- | --- | --- |
| 粤语公开人声 | 8 段，84 个参考字，2 个替换，CER 2.38%，逐句全对 6/8 | 选数据集前 8 条后逐条运行，去标点和空白，不统一繁简和近音字。 [固定版本语料，CC BY-NC-ND 4.0](https://huggingface.co/datasets/ziyou-li/cantonese_daily/tree/5afed41d76630d835d06ba58a290693027b2e604) |
| 人工加噪 | 相同 8 段叠加约 10 dB 信噪比白噪声，CER 2.38% | 以同一份数据直接对比 Provider，只作压力检查。没有取得真实环境录音。 |
| 普通话 Vosk | 现有固定合成音频 1 段，CER 0/6 | 静音断句和输出正常，无人声样本对照成绩。 |
| 粤语浏览器多轮 | Chrome 与 Edge 各 3/3 轮完成 | 通过浏览器虚拟麦克风回放真实录音，核对时修改为预设陪伴请求。校验未确认不发送、每轮一次、原话随请求保留、实际后端文字回复及普通话朗读。 |
| 粤语意图文本 | 首次 13/14，修复后原题回归 14/14，混合任务 1/1 | 预设文本走真实标准化、安全与路由代码。粤语职业问法“做咩工”原先错落入陪伴，补充词表后归入个人回忆。回归成绩属于开发集。 |
| 紧急意图文本 | 召回 5/5，两个明确否定样本均未分流 | 包含胸痛、呼吸困难、语言障碍、跌倒伴晕厥与走失。另有 5 个测试确认更正为普通句后，危险原话仍进入安全分流。公开音频中缺少紧急求助，实际语音召回无数据。 |

真实录音的两个替换分别为“噶→嘎”和“易→而”。样本只有 8 条，尚无依据确认与模型训练语料的独立性，也缺少不同年龄、地区和认知障碍人群的覆盖。

延迟在 Windows、Intel Core Ultra 5 225H、14 逻辑处理器、约 31.5 GiB 内存的机器记录。CPU 推理使用 2 线程、单槽并发、无 GPU。模型校验与加载 2.21 秒，整套 API 进程峰值工作集约 645 MiB，包含 Vosk 和应用依赖。8 段干净音频批量发送的 WebSocket 总耗时 P50 217 ms、P95 249 ms，单轮服务端解码约 122–181 ms。加噪直接测试的 CPU 时间约 203–359 ms。双浏览器 6 轮中，点停止至最终转写 237–361 ms，确认至收到回复 78–166 ms，确认至实际朗读 921–1,521 ms。以上耗时不包含老人说话和核对时长，普通话静音等待与粤语手动结束的耗时依据不同。

## 文件与复测入口

- 后端 [Provider](backend/app/services/dialect_asr.py)、[标准化](backend/app/services/dialect_text.py)、[语音端点](backend/app/api/media_stream.py)、[统一对话](backend/app/api/companion.py)、[请求字段](backend/app/schemas/contracts.py)、[安全图](backend/app/agents/care_graph.py)、[偏好与统计端点](backend/app/api/experience.py)、[质量计数](backend/app/services/dialect_metrics.py)。
- 前端 [老人陪伴](frontend/src/views/companion/ElderCompanionChat.vue)、[家属设置](frontend/src/components/common/CompanionSettings.vue)、[会话状态机](frontend/src/composables/realtimeVoice.ts)、[音频连接](frontend/src/composables/streamAsr.ts)、[语音接口](frontend/src/composables/voiceInput.ts)、[记忆 API](frontend/src/api/personalMemory.ts)、[媒体 API](frontend/src/api/experience.ts)、[聊天状态](frontend/src/stores/elderChat.ts)。
- 工程 [隔离启动](scripts/local-test/serve.py)、[音频评测脚本](scripts/local-test/p9_asr_eval.py)、[后端用例](backend/tests/test_p9_dialect.py)、[前端用例](frontend/src/composables/realtimeVoice.test.ts)。原始测量位于 `%LOCALAPPDATA%/Qihu/LocalTest/p9/`，文件为 `asr-evaluation.json`、`browser-results.json`、`text-intents.json` 和 `text-intents-retest.json`。语料与权重留在隔离运行目录。
- [老人陪伴](http://127.0.0.1:4324/elder/companion) · [家属语音设置](http://127.0.0.1:4324/family/voice-consents)。MySQL、Redis 健康端点返回正常。P2 发布清单六份与隔离目录哈希一致，各库数量 101、36、33、31、31、30，共 262 段。
- 隔离站从项目根目录执行 `powershell -ExecutionPolicy Bypass -File scripts/local-test/launcher.ps1 -Action start`。复测脚本接受隔离运行目录参数和环境变量 `QIHU_TEST_USER`、`QIHU_TEST_PASS`。没有调用付费 API。
- 完整后端回归 141 项通过，包括隔离 RAG 用例。前端 37 项通过。Ruff、ESLint、TypeScript 和生产构建通过，构建仍提示已有的 RTC 大资源包。

下一种方言建议采用四川话独立 Provider。先复核模型和指定评测子集的许可，冻结说话人分离的样本、照护意图和紧急阳性与否定对照，再测本机 CPU 峰值及热态延迟。方言 TTS 待有合法、可运行的模型并通过母语者验收后另行启用。
