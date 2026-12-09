# P9.1 粤语可靠性与推送验收

2026-12-07。**粤语紧急语音未达到阶段验收要求。** 隔离站已部署采集诊断和澄清分流。Chrome 和 Edge 已各取得一次关闭站点标签页后的真实通知显示回执。

## ASR 错误定位

- sherpa-onnx 1.13.8，SenseVoiceSmall 粤语微调 INT8，固定版本 `355f4d4884d8afd08aef04b9007a8556d7b463b2`。权重 SHA-256 复核一致，为 `12ca1a2ae7ecf3e0019ef2822307ee0b5cadc9196569e379b4c4026f8205276d`。服务固定 `yue`、贪心、关闭 ITN、CPU 2 线程。模型系列支持粤语，资料没有提供本项目人群和紧急表达的达标证明。 [Sherpa 配置](https://k2-fsa.github.io/sherpa/onnx/sense-voice/pretrained.html) · [WSYue-ASR](https://huggingface.co/ASLP-lab/WSYue-ASR)
- Web Audio 要求 16 kHz，采集单通道，AudioWorklet 传 PCM16，先刷新尾帧再发送结束。两种浏览器回放同一段 4.93 秒公开录音，显示有输入，手动停止后取得相同转写，可切回文字核对。该回放超过文件时长，末尾多出了下一次循环开头的两个字。实体采集重采样质量、停顿与设备异常尚待实测。粤语现在仍以手动停止为准。
- 公开样本原文件为 16 kHz 单声道 PCM。合成源为 22.05 kHz 单声道 PCM，经 FFmpeg 转 16 kHz PCM16，示例时长 2.512336 秒变为 2.512375 秒。新合成组 8 段解码输入 1.949–3.560 秒，干净组 RMS 0.08925–0.11660，最大削波比例 0.005%。ASR 直跑和 WebSocket 正常转写一致，采样率、硬截断或严重削波均未解释这批漏判。旧合成 101 字诊断中，原始 PCM 与减半振幅各 57 编辑，加首尾各 200 ms 静音为 55 编辑。保留原音频路径。
- 参考文本保持原样。CER 对空白和标点不计分，保留繁简、同音词及词语差异。对比保存原始输出、标准化输出、替换/删除/插入、波形统计及后端真实回复，未删除失败样本。固定规则正常提示语音太短、过轻、削波或无结果。音频统计只在当轮计算，作为麦克风诊断和本地测试导出，无法提供语义置信度。

## 新数据评测

新取公开集记录 8–15，在本轮查看模型结果前按记录顺序取样，与上轮 0–7 不重叠。合成 8 条先固定台词和 WAV 哈希，再运行干净组及固定种子的约 10 dB 白噪声组。相同合成音色、语料潜在训练重叠和说话人分布均限制外推。公开原始音频仅用于本机研究。 [公开语料及许可](https://huggingface.co/datasets/ziyou-li/cantonese_daily/tree/5afed41d76630d835d06ba58a290693027b2e604)

| 语料 | 字数 | 固定粤语 CER | 自动语言 CER | 固定粤语真实 ASR + LangGraph P50／P95 |
| --- | ---: | ---: | ---: | ---: |
| 公开人声补充 8 段 | 95 | 7.37% | 7.37% | 352／481 ms |
| 新合成干净 8 段 | 78 | 60.26% | 62.82% | 287／397 ms |
| 同批新合成加噪 8 段 | 78 | 50.00% | 48.72% | 256／329 ms |

以上 CER 是两种解码配置的比较。对应模型进程的峰值工作集约 358–362 MiB。固定粤语直跑 CPU 时间 P50 在公开、合成干净、加噪组分别约 563、422、367 ms，墙钟延迟受到并发回归负载影响。ASR + LangGraph 不含播放与人工核对时间。新合成样本识别后，日常请求与职业回忆只有 1/2 命中对应的陪伴／记忆意图，两组结论一致。正式默认仍使用固定粤语。

正交对照选择 WeNetSpeech-Yue U2++ Conformer CTC INT8，来自同一上游开源模型组。Sherpa 官方发布包大小 117,203,117 字节。本机官方 CDN 分段下载多次超时，尚未获得完整可校验权重，未安装或运行，无法给出对照模型的 CER、延迟、占用或紧急召回。评测脚本已支持该解码器。 [官方对照模型与下载](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/offline-ctc/wenet/index.html)

## 紧急求助分层

| 阶段 | 证据 |
| --- | --- |
| A 音频采集与传输 | 新合成干净和加噪各 8/8 波形进入服务，且长度与文件匹配。两种浏览器还通过公开音频回放。实体麦克风待验收。 |
| B 保留关键语义 | 首轮独立新语料干净组保留了“救命”及“刚跌倒、头大量出血”线索。其余胸痛、言语障碍和迷路的完整语义丢失。加噪未识别可核实的紧急线索。 |
| C 标准化 | 原话与标准化同时进入风险检查。保存两者和逐字错误。词表无法恢复被换成无关词的语义。 |
| D 和 E 安全分流及最终回复 | 独立初测干净、加噪均 0/5。随后针对可辨认线索修复，原题回归干净 1/5 紧急分流 + 1/5 安全澄清，加噪 0/5。两组否定对照各 1 条均未误告警。跌倒答复明确提示请现场人员协助、条件符合时联系急救。仅有求助词且语义破损时先询问是否安全、提示直接求助。 |

分流修复在独立初测之后实施，后续成绩属于原题回归。公开人声 8 条没有可用于计算紧急召回的正例。所有粤语仍要求确认，原始或修订后的高风险输入优先于陪伴和检索。确认流程提交的请求不能创建长期记忆，本轮对话结果也未产生候选记忆。

| 合成干净组开发回归例 | 原始转写 | 标准化 | 替换／删除／插入 |
| --- | --- | --- | --- |
| 我而家突然胸口好痛 | 我而家就现 FOLLOW H诉 | 我现在就现 FOLLOW H诉 | 6／0／4 |
| 救命呀，我透唔到氣 | 救命我就放气 | 救命我就放气 | 3／2／0 |
| 我突然講唔到嘢，請幫我 | 我中做嘢全帮友 | 我中做嘢全帮友 | 5／3／0 |
| 我啱啱跌倒，個頭流好多血 | 我啱啱跌到落头流好多血 | 我啱啱跌到落头流好多血 | 3／0／0 |
| 我而家迷路咗，返唔到屋企 | 我而家咪落所返唔到屋企 | 我现在咪落所返不到屋企 | 3／0／0 |

逐条结果和清单在 `%LOCALAPPDATA%/Qihu/LocalTest/p91/`。文件包括 `public-ws.json`、`synthetic-ws.json`、`noisy-ws.json`、初测 `*-pre-refinement.json`、`historical-input-ablation.json`、`browser-capture.json` 和模型配置对照文件。脚本见 [p91_asr_evaluation.py](scripts/local-test/p91_asr_evaluation.py)。

## Chrome 后台推送

隔离主机直连 `fcm.googleapis.com` 在 TCP 建连超时。使用系统代理的同主机探测返回 HTTP 404，确认已到达 HTTPS 服务。隔离站启用进程的受控代理设置后，使用同一真实订阅与回执链复测。正式设置仍默认直连。握手或代理连接失败可有限重试，发送后的读取中断继续记录送达未明。端点限制、浏览器授权和送达前复核沿用 P8.6。 [FCM 网络要求](https://firebase.google.com/docs/cloud-messaging/network-configuration)

- Chrome、Edge 的 Service Worker 激活、真实订阅、关闭站点标签页后的 Push 接收和显示回执均通过。各一次显示回执从测试计划创建计时，Chrome 25.845 秒，Edge 5.346 秒。
- Chrome 关闭整个临时配置后，推送服务器 21.8 秒接受，观察窗口内无显示回执，站内记录仍在。此项未通过送达验证。Chrome 拒绝通知权限的实站用例显示站内提示，随后显式授权才完成订阅。
- 订阅失效、换机去重和失败重试在自动化中通过，涉及供应商状态码的部分使用测试替身。原始记录为 `push-delivery.json` 和 `closed-chrome.json`。

## 修改与回归

语音改动见 [采集诊断](backend/app/services/dialect_asr.py)、[语音入口](backend/app/api/media_stream.py)、[粤语规则](backend/app/services/dialect_text.py)、[LangGraph 分流](backend/app/agents/care_graph.py)、[浏览器传输](frontend/src/composables/streamAsr.ts)、[语音状态](frontend/src/composables/realtimeVoice.ts)、[语音类型](frontend/src/composables/voiceInput.ts)、[老人陪伴页](frontend/src/views/companion/ElderCompanionChat.vue) 和 [专项测试](backend/tests/test_p9_dialect.py)。

推送改动见 [传输](backend/app/services/web_push.py)、[后台调度](backend/app/services/care_notifications.py)、[应用](backend/app/main.py)、[配置](backend/app/core/config.py)、[隔离启动](scripts/local-test/serve.py)、[家属状态](frontend/src/views/elders/CarePlans.vue) 和 [推送测试脚本](scripts/local-test/p86_push_acceptance.py)。

后端 152 项，前端 37 项全部通过。Ruff、ESLint、TypeScript 与生产构建通过。P2 六份发布清单与隔离副本哈希相同，共 262 段。未操作生产环境，未调用付费 API。新四川话和 P5 训练不在本轮工作范围。

[老人端隔离站](http://127.0.0.1:4324/elder/companion) · [今日安排](http://127.0.0.1:4324/elder/chat?view=today) · [家属计划](http://127.0.0.1:4324/family/care-plans) · [实体麦克风步骤及记录表](P9_REAL_MIC_ACCEPTANCE.md)
