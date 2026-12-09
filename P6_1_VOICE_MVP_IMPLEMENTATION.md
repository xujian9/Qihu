# P6.1 老人端按键语音 MVP

2026-11-29 · 独立测试环境

## 使用流程

1. 老人登录后，在首页点「我想聊聊天」。
2. 阅读浏览器服务提示，点「按键说话」。浏览器可能要求选择允许使用麦克风。录音期间可点「取消录音」，也可以在录完后点「停止并转写」。
3. 转写写入可编辑文本框，原先输入的文字保留在前面。核对文字后点「发送」。语音草稿模式下按 Enter 不提交，手动输入仍可用原快捷方式。
4. 点击真实回复下的「听这条回复」，可随时「停止朗读」。朗读只使用页面上可见的回复正文。引用和记忆来源继续由原有展开界面呈现。

最多录音 30 秒。切走标签页、离开聊天或切换会话身份时取消录音和朗读。麦克风未授权、服务断线、无结果或缺少浏览器接口均显示说明并保留键盘入口。ASR 由浏览器提供，浏览器可能将声音交给其在线语音服务。栖护不创建音频文件，不接收或保存音频。转写只进入当前文本草稿，自动复位「请帮我记下这句话」和文字模型授权。若用户之后手动勾选记忆，后端依旧使用原候选及确认机制。

## 修改文件

| 文件 | 作用 |
| --- | --- |
| [voiceInput.ts](frontend/src/composables/voiceInput.ts) | 浏览器 ASR 接口、录音状态机、错误、超时和取消 |
| [speech.ts](frontend/src/composables/speech.ts) | 复用本机中文音色，补充缺失 API 和播放报错时的文字反馈 |
| [ElderCompanionChat.vue](frontend/src/views/companion/ElderCompanionChat.vue) | 录音与确认流程、原回复朗读、隐私生命周期、保留原对话调用 |
| [Companion.vue](frontend/src/views/companion/Companion.vue) | 老人首页聊天入口 |
| [elder-companion.css](frontend/src/styles/elder-companion.css) | 延用现有配色，大触控按钮及窄屏布局 |

## 独立站启动与体验

测试时沿用已运行的隔离站，地址为 [老人端登录](http://127.0.0.1:4324/login?role=elder) 与 [陪伴页](http://127.0.0.1:4324/elder/companion)。现有虚构老人测试账号的凭据由项目外 DPAPI 文件保存。

从项目根目录运行以下命令。若站点已经可以打开，无需重复启动。

```powershell
pwsh -NoProfile -File scripts/local-test/launcher.ps1 start
pwsh -NoProfile -File scripts/local-test/show-demo-login.ps1
```

如需停止本地测试站，使用 `pwsh -NoProfile -File scripts/local-test/launcher.ps1 stop`。启动脚本使用测试专用数据库、Redis 与 RAG 副本，监听 127.0.0.1。本轮未调用付费服务，也未下载模型。云文字模型保持关闭，朗读现有返回。普通话实体麦克风听写、移动端设备实测、离线 ASR、方言、全双工、声音克隆和视频未验收或未纳入本轮。 [测试报告](P6_1_VOICE_TEST_REPORT.md)
