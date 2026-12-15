# 栖护 P11.5 多模态场景验收

2026 年 12 月 13 日在隔离站完成。本轮复用 FastAPI、LangGraph、六库 RAG、已授权记忆和照护计划。真实服务包括 MySQL、Redis、本机 CPU SmolVLM-256M-Instruct Q8_0、Vosk 普通话识别、SenseVoice INT8 粤语识别和 Windows 本机语音朗读。文字 LLM 保持关闭。测试使用虚构账号、合成图片及合成音频。

## 场景结果

| 场景 | 实测结果 |
| --- | --- |
| A 照片＋文字 | SmolVLM 两次识别合成图的红色。授权时系统同时引用一条已确认的公园回忆，撤销后只展示画面观察。家属请求老人专用观察接口收到 403。询问人物身份时显示核对提示，并记录 `no_inference`。识别两次的 HTTP 耗时为 9,992.70 和 13,318.37 ms，其中视觉处理分别为 9,903.72 和 13,216.42 ms。 |
| B 普通话＋专业问答 | Chrome 回放 Windows 普通话合成音频，真实 Vosk 转写「照护时怎样说短去」，核对后发送「照护时怎样说短句？」。返回原始识别文字、`source=server`、`confirmed=true` 和 P2 来源 `comm-0a4b46301f206121999b:7f23b1b7fc200f00` 第 24–25 段。开始到出现核对框 4,884.81 ms，确认到 HTTP 回复 255.77 ms。 |
| B 粤语＋专业问答 | Chrome 回放 eSpeak NG 粤语合成音频，真实 SenseVoice 转写「迎接上外劳人反复提问点算」，保留识别错误，核对后提交「認知障礙老人反覆提問點算？」。保留原始文字、服务端来源及确认状态。返回 P2 来源 `comm-7c4908bed6d94f2f3ab5:2273ad8ad0e0c4b9`，PDF 第 249 页。开始到核对框 5,698.24 ms，确认到 HTTP 回复 281.60 ms。 |
| C 记忆＋今日安排 | 回复使用已确认偏好。待确认计划在「今日安排」答案中为 0 项，老人通过计划接口确认后为 1 项。确认后的资料读取和紧急混合请求前后计划列表一致。紧急表达走安全分流，未展示安排。三个 HTTP 请求分别为 132.38、114.63 和 44.61 ms。 |

两次固定音频回放均在核对之前产生 **0 次**聊天提交，点击确认后各产生 **1 次**请求。Chrome 实际播放本机生成的音频，合成请求正文与回复一致，点击停止后回到可继续说话的状态，并可切回文字。这里的合成回放指标包含用例的输入等待时间，样本数为普通话 1 条、粤语 1 条。实体麦克风、自然断句、实体扬声器及粤语紧急求助准确率仍待人工专项验收。

## 故障与诊断

- 安排查询超时或数据库操作失败时，处理记录标记该任务不可用。回滚失败事务并重新核验授权后，回复保留仍有权访问的记忆及其他安全结果。用例覆盖超时和数据库异常两种注入方式。
- 取消只记录请求 ID 和固定阶段名。取消用例确认返回 499，随后可以再次提交。异常用例确认客户端得到脱敏 500，日志包含请求 ID、阶段和异常类型。这两种用例通过注入触发。
- 专业检索超时由已有回归验证，安全降级且无虚构引用。模型异常由可控 Provider 验证。本轮另外向真实隔离站提交允许使用模型的请求，模型关闭时回复按规则交付，记录 `model_unavailable` 与 `not_executed`。

## 修改与复现

| 路径 | 改动 |
| --- | --- |
| [companion.py](../backend/app/api/companion.py)、[main.py](../backend/app/main.py) | 今日安排局部降级及权限复查，取消和异常按请求 ID 定位。 |
| [care_graph.py](../backend/app/agents/care_graph.py)、[dialect_text.py](../backend/app/services/dialect_text.py) | 粤语确认文本使用版本化规范化，再进入现有意图拆分与检索。原始转写继续参与独立安全检查。 |
| [experience.py](../backend/app/api/experience.py)、[multimodal_context.py](../backend/app/services/multimodal_context.py) | 视觉字段与感知事件采用一致的来源标签。模型不可用、预检查拒绝及测试 Provider 可分别识别。 |
| [ElderCompanionChat.vue](../frontend/src/views/companion/ElderCompanionChat.vue) | 用录音开始时实际选中的识别 Provider 标记来源，核对修改后仍保留原转写。 |
| [test_p115_delivery.py](../backend/tests/test_p115_delivery.py)、[test_p111_multimodal.py](../backend/tests/test_p111_multimodal.py)、[p115_scenarios.py](../scripts/local-test/p115_scenarios.py) | 新增可复跑的故障测试、粤语和来源回归及三场景联调脚本。 |

逐轮输入、回复、引用、关联 ID、耗时、首次失败记录及合成音频哈希位于 `%LOCALAPPDATA%/Qihu/LocalTest/p115-20261213/`。最终 `scenarios.json` 的 SHA-256 为 `ae807d3e3c3910e0e6cfe38fa73e8d54c86c49a3bdcaff7f92381e46c004959a`。首轮实测暴露的来源缺失与粤语纠正后误路由仍保存在 `before-source-and-cantonese-fix.json`。

隔离站运行时可以用安装了 Playwright 的本机 Python 复跑。传入含 `zh-CN.wav` 与 `zh-HK.wav` 的合成夹具目录。脚本为每次运行登记独立的虚构账号，并写出 `scenarios.json`。

```powershell
$p115Fixtures = Join-Path $env:LOCALAPPDATA 'Qihu/LocalTest/p115-20261213'
python -B -X utf8 scripts/local-test/p115_scenarios.py $p115Fixtures
```

最终后端回归 202 项通过。P11.4 的 3 项真实服务专项沿用独立运行方式，本次常规全量回归中跳过。前端 49 项通过。Ruff、ESLint、TypeScript 和 API 模式生产构建通过，构建保留既有大分包提示。六库 262 段活动索引清单和隔离副本哈希一致。P5 冻结测试、训练包和训练归档哈希复核一致，P5 独立测试仍由用户在 Colab 运行。

验收入口为 [老人端陪伴](http://127.0.0.1:4324/elder/companion) 和 [家属端](http://127.0.0.1:4324/family/dashboard)。Chrome 已验证两端登录、老人陪伴及家属照护问答入口。隔离站和本机视觉服务在验收后继续运行。

## 第二批 连续语音与断网恢复

普通话实时核对时，切回文字或请求失败会保留编辑后的文本和原始转写。此前普通话核对阶段只查看增量转写，等待回复阶段会取回首次转写，可能遗漏更正。Vue 现在把修订稿和原始转写一并传给文字草稿。断网或记忆授权失效通知仍立即停止麦克风和朗读。

首轮 Chrome 断网测试中，重连后发送按钮先恢复，而随后到达的记忆权限复核取消了已发出的请求。服务端已经完成这一轮，浏览器没有交付该回复。修复后，草稿立即可继续编辑，发送和开启实时语音会等待权限核对恢复。重连后由测试人员明确点击发送。

新增 [普通话草稿回归](../frontend/src/composables/realtimeVoice.test.ts) 检查切回文字和发送后断网。新增 [跨浏览器回放用例](../scripts/local-test/p115_voice_continuity.py) 使用 Chrome 和 Edge 的固定音频测试设备，走实际服务端识别、RAG、TTS 和浏览器播放。用例记录同一会话的三轮请求、首次转写、人工确认后的文字、逐轮回复、浏览器停止播放、断网草稿和权限拒绝。两种语言使用同一套计数和结果字段。

| 浏览器及语种 | 连续语音 | 确认到 HTTP 回复，三轮 ms | 打断到观察到旧音频暂停，ms | 断网与权限拒绝 |
| --- | --- | --- | --- | --- |
| Chrome 普通话 | 3/3 | 211.63、151.31、108.38 | 52.09 | 通过 |
| Chrome 粤语 | 3/3 | 264.16、151.39、97.91 | 51.88 | 通过 |
| Edge 普通话 | 3/3 | 190.56、131.47、83.46 | 52.06 | 通过 |
| Edge 粤语 | 3/3 | 233.69、152.85、106.09 | 35.78 | 通过 |

四组共 12 轮，每组前两轮均返回专业依据，第三轮返回只读的今日安排。同组的三轮共享同一会话 ID。每轮核对前零次提交，确认后单次提交，麦克风测试音轨结束后进入核对。四组的第一轮均通过「打断并说话」暂停旧音频并开始下一轮，第三轮结束后另行验证第四次录音的离线草稿。四次网络恢复均保留改字和原始转写，并在主动点击后单次提交。四次浏览器权限拒绝均可切回文字，提交次数为零。

打断耗时从自动化工具发出点击到观察到媒体元素 `paused`，包含点击和检测开销。固定音频使用虚拟采集设备，三轮中的原始错字照常保存，人工填写的发送文本用于验证后续链路。原始记录保存在 `%LOCALAPPDATA%/Qihu/LocalTest/p115-20261213/voice-continuity.json`，SHA-256 为 `10eb95faffcd4a46f89a3461a097478398373d13b1e46aa2a38c1ba7427d2c72`。首轮重连失败证据保存在同目录的 `before-reconnect-fix.json`。

复跑时向测试进程设置仅供隔离站使用的 `QIHU_P115_BROWSER_USER` 和 `QIHU_P115_BROWSER_PASSWORD`，再执行以下命令。脚本在组间留出时间，以符合语音服务现有的每分钟连接限制。

```powershell
$p115Fixtures = Join-Path $env:LOCALAPPDATA 'Qihu/LocalTest/p115-20261213'
python -B -X utf8 scripts/local-test/p115_voice_continuity.py $p115Fixtures
```

本轮后端 202 项、前端 51 项通过，3 个既有真实服务专用后端用例按默认配置跳过。Ruff、ESLint、TypeScript 和生产构建通过。第一批逐轮证据与 P5 冻结文件、训练包和训练归档的哈希复核一致。隔离站继续运行。

现场录音、设备拔插和实体扬声器测试使用 [P11.5 实体设备验收表](P11_5_REAL_MIC_CHECKLIST.md)。粤语紧急求助的首次识别与人工更正后的结果需要分别记录。

## 第三批 麦克风权限撤销与设备中断

修复前，Chrome 和 Edge 的权限撤销基线都触发了音轨结束，结束后显示同一条通用提示。现在 [streamAsr.ts](../frontend/src/composables/streamAsr.ts) 在实际获得麦克风后监听浏览器权限变化。权限撤销时主动停止采集并关闭本轮 WebSocket。音轨结束事件保留其独立的故障处理路径。回合停止时移除权限监听和音轨回调，重新授权后等待用户点击重试。

[p115_voice_devices.py](../scripts/local-test/p115_voice_devices.py) 用 DevTools 改变真实浏览器权限，用虚拟麦克风回放固定音频。Chrome 普通话用例刻意屏蔽音轨结束回调，检查权限监听是否可以独立完成清理。设备中断用例向实际测试音轨注入 `ended` 事件，验证界面提示和资源释放。恢复后重新打开录音，再经用户确认提交专业问题。

| 浏览器及语种 | 撤销到观察到音轨及连接关闭，ms | 注入音轨中断到观察到清理，ms | 重试确认到 HTTP 回复，ms |
| --- | --- | --- | --- |
| Chrome 普通话 | 42.35 | 28.83 | 210.45 |
| Chrome 粤语 | 46.22 | 26.46 | 249.43 |
| Edge 普通话 | 40.33 | 23.23 | 219.05 |
| Edge 粤语 | 37.44 | 25.27 | 266.80 |

四组均通过。中断的两次录音均未提交聊天请求。重新授权后没有自动打开录音连接，手动重试后恢复真实 ASR，核对后各发出一次请求并收到专业证据。撤销耗时包含测试工具发送权限设置、核对状态及观察浏览器界面的耗时，每种组合各一次。

证据保存在 `%LOCALAPPDATA%/Qihu/LocalTest/p115-20261213/voice-device-interruptions.json`，SHA-256 为 `295e58f09d9b03b67d6bcdea4c33acc5711590badc891a9379b0bcaf2cf9c372`。旧版权限基线为 `device-permission-baseline.json`。首轮脚本在检查界面前未等待异步 WebSocket 关闭事件，Chrome 普通话一次断言未通过，保存在 `device-closure-observation-first-run.json`。最终复跑以实际关闭事件驱动断言。

前端 51 项通过，ESLint、TypeScript、生产构建及脚本 Ruff 检查通过。会话追踪、语音与照片、权限回归等后端相关测试 25 项通过。P5 冻结文件和第二批证据哈希复核一致。实体设备拔插、扬声器和粤语紧急求助效果仍待实测。隔离站继续运行。
