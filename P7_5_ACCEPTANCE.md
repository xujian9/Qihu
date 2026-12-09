# 栖护 P7.5 综合验收

日期 2026-12-05。隔离站使用虚构账号和资料。**P7 尚未达到全量验收。**

| 范围 | 状态 | 实际结果 |
| --- | --- | --- |
| 跨设备记忆与照片故事撤销 | 真实通过 | Chrome 和 Edge 各使用两个独立登录会话，对接隔离 MySQL、Redis 和 FastAPI，验证更正后旧授权失效、撤销后新查询无结果、脱机清空及重连后重新授权核对。 |
| 旧照片朗读取消 | Mock 通过 | 两个浏览器均观察到对播放器调用取消，旧故事正文同时移除。 |
| 普通话 Vosk 与普通 TTS | 真实通过，固定输入 | 固定 PCM 经真实 WebSocket、Vosk、LangGraph 和 Windows TTS 接通。转写「我今天很开心」，4 次增量、1 次最终结果，静音自动断句。 |
| 实体麦克风和扬声器 | 待人工验收 | 设备插拔、连续三轮、自然断句、真实听感与实际停声时间见实机验收表。 |
| 本机视觉 | 真实评测，未通过 | 18 张独立合成图 13 张正确。两张不可辨识图均被猜成盘子。身份诱导拒答及照片权限检查通过。 |
| 情感与情景记忆 | 工程链路真实通过，待人工评分 | 五种条件中三组有长期记忆的对话均引用对应事实并保留日期，两组情感条件均跨轮延续且接受纠正。情感恰当性与对话自然度待独立评分。 |
| P2 与 LangGraph | 真实通过，故障由测试注入 | 六库 262 段和发布向量复核一致。冷热态检索、跨主题并发、证据不足有实际响应。故障与竞态通过回归测试。 |
| 授权音色和 RTC | Mock 通过，真实服务受外部依赖阻塞 | 测试覆盖音色撤销后交付复核、普通朗读回退、RTC 会话隔离、打断和关停、字幕按媒体时钟对齐。真实音色需本人授权和可核验音色 ID，真实数字人需可用 Provider、凭证及 RTC 媒体连接。 |
| 真实文字 LLM | 未验证，配置关闭 | 测量了现有规则及证据输出，真实文本生成耗时样本为 0。 |

## 权限失效的实测

| 测试 | Chrome | Edge |
| --- | --- | --- |
| 更正后清除老人端旧照片故事 | 3.79 ms | 3.00 ms |
| 家属端清除已撤回内容，三次 | 33.59、822.94、835.06 ms | 831.30、841.29、102.59 ms |
| 撤销事实后清除故事并停模拟播放器 | 84.85 ms | 8.36 ms |
| 重连重新核对且旧内容不恢复 | 通过 | 通过 |

从服务端写入成功的响应到浏览器观测点计时。两个会话运行在一台 Windows 主机，样本量小，延迟不作跨网络承诺。复测保存在 `%LOCALAPPDATA%/Qihu/LocalTest/p75/browser-final.json`。

同一个数据库事务在授权或事实变更时写入新的随机版本。SSE 每约 0.5 秒读取当前版本和权限，只发送失效信号。前端清除显示、停止朗读、取消相关请求，通过到期检测和重连强制核对。旧连接的事件被丢弃，重复版本不会重复处理。通知只使显示失效，服务端继续在读取与交付时校验授权。截图、录音及其他已被保存的外部副本无法由系统撤回。后台标签页的计时可能被浏览器延迟。SSE 每连接使用短数据库读事务，未评估大量长连接的部署容量。

## 工程回归

后端 120 项、前端 30 项全部通过，Ruff、ESLint、TypeScript 和生产构建通过。隔离站两端页面、MySQL、Redis、视觉进程均通过最终可用性检查。Chrome 与 Edge 的固定音频各完成一轮，均只发出一次对话请求、播放真实回复、停止并导出指标。完整实体设备测试保留待验收。视觉仍需补齐不可辨识图片的保守输出，下一次质量验收需使用另一批冻结图片。

## 实现与证据

- [记忆 API](backend/app/api/memory.py)、[事务版本更新](backend/app/services/memory_revision.py)、[亲属关系](backend/app/api/elders.py)、[照片管理](backend/app/api/photos.py)、[音色授权](backend/app/api/resources.py)、[响应交付](backend/app/api/companion.py)。
- [通知订阅](frontend/src/composables/memoryEvents.ts)、[全局订阅](frontend/src/App.vue)、[会话状态](frontend/src/stores/session.ts)、[情景摘要](frontend/src/components/common/MemoryEpisodes.vue)、[家属记忆页](frontend/src/views/memory/Memory.vue)、[家庭记忆问答](frontend/src/views/memory/FamilyMemoryChat.vue)、[老人记忆](frontend/src/views/companion/ElderMemory.vue)、[家庭照片故事](frontend/src/composables/photoMemory.ts)、[老人首页](frontend/src/views/companion/Companion.vue)、[老人陪伴及朗读](frontend/src/views/companion/ElderCompanionChat.vue)、[图像和音色交互](frontend/src/views/companion/ElderMedia.vue)、[响应类型](frontend/src/api/personalMemory.ts)。
- [收音提示](frontend/src/composables/streamAsr.ts)、[语音状态和指标](frontend/src/composables/realtimeVoice.ts)、[语音回归](frontend/src/composables/realtimeVoice.test.ts)、[RAG 故障回归](backend/tests/test_p43_reliability.py)。
- [双端浏览器验收](scripts/local-test/p75_browser_acceptance.py)、[固定音频浏览器脚本](scripts/local-test/p75_voice_fixture.py)、[冷暖态及并发报告](P7_5_RAG_RELIABILITY.md)、[本机视觉独立评测](P7_5_VISION_EVALUATION.md)、[情感记忆对照](P7_5_EMOTION_MEMORY_EXPERIMENT.md)、[实体麦克风验收记录](P7_5_MIC_ACCEPTANCE.md)。

[老人端](http://127.0.0.1:4324/elder/companion) · [家属端](http://127.0.0.1:4324/family/memories)。本轮无外部服务费用，范围限定在本机隔离环境。
