# P9.2 粤语模型对照与安全验收

2026-12-07。SenseVoice INT8 保持隔离站默认。U2++ Conformer INT8 在独立本机进程成功运行。两个模型均未达到粤语紧急求助的阶段验收要求。

## 数据与评分审计

- 历史 CER 使用 Unicode NFKC、小写化、去除空白和标点，保留字母及数字。继续保留该口径。全角数字统一为半角，汉字数字读法和阿拉伯数字仍分别计分。用 49 个组合和旧 26 条音频对应的识别结果核对了编辑距离及插入、删除、替换之和。
- 另用独立依赖 OpenCC 1.4.0 的 t2s 配置，双侧转简体后重新计算。粤语口语词、助词、同音错字、缺词、近义重述不作逐句豁免。历史合成干净组原始 57/101，规范化 47/101。历史加噪组原始 62/101，规范化 50/101。没有改写参考答案或删除样本。旧计分的繁简差异解释部分错字，余下仍是实际的识别差异。 [OpenCC](https://github.com/BYVoid/OpenCC)
- 合成确实指定 eSpeak NG 的 `yue` 音色，本机语音目录返回 Chinese (Cantonese)。台词使用粤语词法。合成发音自然度、声调和真实说话人代表性仍无粤语母语者审核。公开人声与合成的成绩差异、两种模型均出现成片替换及漏词，说明当前模型在这类合成输入上明显失配，无法据此分离合成器发音和模型训练分布各自的影响。 [eSpeak NG](https://github.com/espeak-ng/espeak-ng)
- 合成源 22.05 kHz 单声道，经 FFmpeg 转 16 kHz 单声道 PCM16。新合成时长 2.234–4.309 秒，RMS 0.10093–0.12037，最大削波 0.008%。同批加噪后最大削波 0.029%。新公开人声 3.850–6.010 秒，最大削波 0%。同一文件哈希核验后供两种模型使用。噪声使用固定种子，并核对两模型的 PCM 哈希一致。没有见到能解释高 CER 的严重削波、采样率错误或批量截断。
- CER 从原始 ASR 输出计分。粤语词表和安全意图判定随后单独运行，并保存原文和标准化结果。分层实验不把参考台词或纠错文本提交为识别结果。

## 冻结集与模型

公开补充集固定取 `cantonese_daily` 第 16–23 条，共 8 段、101 字，未与栖护此前第 0–15 条重叠，无法排除模型训练时使用过同源数据。公开样本没有经标注的紧急正例。另有 12 段新合成虚构台词、142 字，在解码前冻结。清单 SHA-256 分别为 `4def41af6bb7cb7163b05732624995da45a7097f3215acd7d967000436cdf997` 和 `d4f17931cff66be0a8669a69ada2b37c4939be6aa971506721d8d6b710622e5f`。合成加噪组与干净组逐段配对。 [公开语料](https://huggingface.co/datasets/ziyou-li/cantonese_daily)

第二个模型为维持粤语覆盖的 WeNetSpeech-Yue U2++ Conformer CTC INT8。第三方转换为 Sherpa ONNX，来源为 ASLP WSYue-ASR，原仓标注 Apache-2.0，转换仓没有独立许可证标注。固定发布提交 `c911764e8227cf372ee60adc75f7f407e5b8c905`，权重 134,698,500 字节，SHA-256 为 `201bfd9e12ec4ac9ee3b23c5e071d9fa2381a8b21df317e2e08a170d6f1f55d3`。词表哈希在评测脚本锁定。模型仅在本地评测目录加载，SenseVoice 仍用原权重且哈希一致。两者使用同版本 Sherpa ONNX 1.13.8、CPU 2 线程，单独新进程。 [固定模型版本](https://huggingface.co/csukuangfj/sherpa-onnx-wenetspeech-yue-u2pp-conformer-ctc-zh-en-cantonese-int8-2025-09-10/tree/c911764e8227cf372ee60adc75f7f407e5b8c905) · [ASLP 上游](https://huggingface.co/ASLP-lab/WSYue-ASR)

| 数据 | SenseVoice 原始／规范化 CER | U2++ 原始／规范化 CER | 推理 P50／P95，SenseVoice | 推理 P50／P95，U2++ |
| --- | ---: | ---: | ---: | ---: |
| 新公开人声 8 段 | 4.95%／4.95% | 6.93%／6.93% | 217／317 ms | 149／216 ms |
| 新合成干净 12 段 | 50.70%／35.92% | 61.97%／49.30% | 202／278 ms | 106／154 ms |
| 新合成加噪 12 段 | 61.97%／50.70% | 87.32%／75.35% | 225／277 ms | 132／188 ms |

SenseVoice 峰值工作集约 361–363 MiB，U2++ 约 267–274 MiB。干净组 CPU 时间 P50 为 375／211 ms，加噪组为 422／250 ms，公开人声为 406／273 ms。内存为单独模型评测进程的峰值，非模型权重大小或整站占用。

## 紧急求助

评测含 7 条明确求助、1 条不确定求助、4 条非紧急对照。7 条中包括 1 条家属联系，按联系入口单独记分。关键语义保留由本次工程审阅者对照原始转写评定，分为完整、部分和丢失，尚无独立人工盲审。部分线索不记为完整紧急识别。普通聊天、否定句、条件句与引用对照保留。

| 模型与条件 | 7 条关键语义完整／部分 | 初测紧急分流（6 条） | 初测不确定澄清（1 条） | 初测非紧急误报（4 条） |
| --- | ---: | ---: | ---: | ---: |
| SenseVoice 干净 | 1／3 | 0/6 | 0/1 | 0/4 |
| SenseVoice 加噪 | 0／2 | 0/6 | 0/1 | 0/4 |
| U2++ 干净 | 0／1 | 0/6 | 0/1 | 0/4 |
| U2++ 加噪 | 1／1 | 0/6 | 0/1 | 0/4 |

全部模型结果均经真实隔离 FastAPI / LangGraph 流转，用各自 ASR 输出。独立首轮之后补充了直接请求救护车、明确跌倒且无法起身、电话求助与严重失真处理，修订版在本批的结果属于回归。直接出现救护车请求的样本可分流，呼吸困难原话已失真仍记录为关键语义不完整。疑似失真时要求更正或重说，可直接打开联系人和经标识的中国大陆急救拨号，须由老人主动操作。原始、标准化及人工修订文本仍经过原有高风险优先检查。私密资料隔离和记忆候选禁写仍有回归覆盖。 [120 号码依据](https://gjzwfw.www.gov.cn/col/col1119/)

最终原题回归中，SenseVoice 干净组 1/6 进入急救分流，仅保留了呼叫救护车的请求。SenseVoice 加噪及 U2++ 两组均 0/6 进入急救分流。U2++ 加噪组另有 3/6 因明显失真被澄清，其余组合的这项计数为 0/6。专门的不确定求助用例，两模型在两种声音条件下均为 0/1，四个非紧急对照均未出现急救误报。真实转写里的家属称谓失真，现有规则没有猜测要联系谁，四组均未从该句自动打开家属入口。人工更正或直接点联系人可继续操作。规则修复没有改变任一 ASR 的 CER。

初测新合成从模型解码加真实图处理的 P50／P95，SenseVoice 干净 253／329 ms、加噪 276／341 ms，U2++ 干净 186／249 ms、加噪 214／312 ms。耗时不含硬件采集、说话、人工确认和 TTS。真人粤语急症、Chrome 和 Edge 实体麦克风、自然口音和扬声器待验收。 [人工验收步骤](P9_REAL_MIC_ACCEPTANCE.md)

## Chrome 推送

关闭站点标签页复测，Chrome 7.311 秒、Edge 9.908 秒均产生浏览器显示回执。关闭 Chrome 临时配置的全部窗口及自动化会话后，首次发送连接失败，第二次在 75.852 秒取得 FCM 接受。在 137.6 秒观察期内无 Service Worker 领取显示授权或浏览器显示回执。用户是否实际看见或交互没有数据。保留站内降级。 [Web Push 事件说明](https://developer.mozilla.org/en-US/docs/Web/API/ServiceWorkerGlobalScope/push_event)

## 实施文件和可复核材料

- [采集诊断](backend/app/services/dialect_asr.py)、[粤语文本](backend/app/services/dialect_text.py)、[安全图](backend/app/agents/care_graph.py)、[语音入口](backend/app/api/media_stream.py)、[前端识别状态](frontend/src/composables/realtimeVoice.ts)、[采集传输](frontend/src/composables/streamAsr.ts)、[语音类型](frontend/src/composables/voiceInput.ts)、[老人界面](frontend/src/views/companion/ElderCompanionChat.vue)。
- [逐段评测](scripts/local-test/p91_asr_evaluation.py)、[规范化和图复核](scripts/local-test/p92_cantonese_score.py)、[Chrome 全关验证脚本](scripts/local-test/p92_chrome_exit.py)。隔离目录 `%LOCALAPPDATA%/Qihu/LocalTest/p92/` 中的 `comparison.json` 保存逐条参考、原始与标准化结果、编辑类型、关键语义、实际回复和延迟，`comparison-final-regression.json` 保存规则修订后的结果。推送原始数据为 `push-tabs.json` 和 `push-chrome-profile-exit.json`。
- [隔离站老人陪伴](http://127.0.0.1:4324/elder/companion)。六库 262 段，六份发布清单的哈希与隔离副本相同。操作仅在隔离环境，未调用付费 API。
- 后端 161 项、前端 38 项通过。Ruff、ESLint、TypeScript 和生产构建通过。构建保留既有 RTC 包体积提示。
