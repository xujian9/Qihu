# P4.4 老人端聊天视觉重设计复验

2026-11-28

测试站使用现有独立 Vue、FastAPI、MySQL 和 Redis，健康检查通过。登录后从老人首页点「我想打字」，进入 [栖护 AI 陪伴助手](http://127.0.0.1:4324/elder/companion)。此次改动只涉及老人聊天前端和来源组件为老人端提供的可选展示，不改变家属端默认样式。

## 改动文件

| 文件 | 变更 |
| --- | --- |
| [ElderCompanionChat.vue](frontend/src/views/companion/ElderCompanionChat.vue) | 栖护 Logo、居中助手标识、联系家人、无外框欢迎状态、紧凑快捷问题、自动增高的一体式输入区及独立保存记忆选项 |
| [elder-companion.css](frontend/src/styles/elder-companion.css) | 暖白页面、1000px 消息与输入对齐、20–22px 消息正文、28–34px 欢迎标题、明暗主题、触控和焦点样式 |
| [SafeChatMarkdown.vue](frontend/src/components/common/SafeChatMarkdown.vue) | 用 Vue 文本节点渲染常见 Markdown，包括标题、强调、列表、引用、代码和 HTTP(S) 链接 |
| [TextTurnEvidence.vue](frontend/src/components/common/TextTurnEvidence.vue) | 老人端可选按个人记忆和专业资料显示来源标签，原有调用保持默认展示 |

欢迎区在首次发送时让位给真实消息。快捷问题填入输入框后等待用户发送。「看今天的安排」直接进入已有日程页。输入框随多行内容增高，达到视口限定高度后可在输入框内滚动。照片、日程、记忆及联系人仍由现有首页提供。本次在 Vue 源码、页面布局和独立浏览器实际页面中未找到右下角的固定头像或重复聊天入口，改动中没有加入此类入口。用户应用壳层中的头像来源未能确认。

## 实拍截图

| 视口 | 空会话 | 真实对话 |
| --- | --- | --- |
| 1920×1080 | [桌面空会话](docs/screenshots/p44-v2/empty-desktop.png) | [桌面有消息](docs/screenshots/p44-v2/active-desktop.png) |
| 1366×768 | [笔记本空会话](docs/screenshots/p44-v2/empty-laptop.png) | [笔记本有消息](docs/screenshots/p44-v2/active-laptop.png) |
| 390×844 | [手机空会话](docs/screenshots/p44-v2/empty-phone.png) | [手机有消息](docs/screenshots/p44-v2/active-phone.png) |

另附 [专业依据展开](docs/screenshots/p44-v2/p44-evidence.png)、[手机视口缩小](docs/screenshots/p44-v2/p44-phone-short-viewport.png) 和 [Edge 实际 200% 缩放](docs/screenshots/p44-v2/p44-zoom-200.png)。

## 验收结果

- Chrome 浏览器通过 14 组交互回归，页面错误 0 次，页面外部请求 0 次。覆盖老人登录、首页返回、快捷问题、Enter 发送和 Shift+Enter 换行、自动增高、向上阅读长消息、刷新恢复同一会话、三次追问、记忆确认和分享撤销。
- 已确认记忆和专业证据由真实服务返回。专业测试得到 PDF 第 3 页和网页第 9–12 段。混合问题返回两类证据。撤销分享后，家属的新查询未召回该记忆。演示数据分享已恢复。证据不足和安全分流正常，风险提示可进入联系人页面。
- Markdown 用浏览器注入的专用测试响应验证。加粗、列表、普通 HTTPS 链接可用，HTML 不生成节点，javascript 链接保持文字。业务截图和正常问答均使用现有真实后端。
- 普通与有消息状态在三种指定视口无全页横向溢出，发送按钮高 56px。额外检查 768×1024 平板。390px 宽移动视口模拟缩至 470px 高时，输入与发送可见，消息区仍有 164px。Edge 通过实际 200% 页面缩放后，以 683×384 有效视口发送、查询记忆，无横向溢出。
- TypeScript、ESLint、17 项 Vitest 回归及 API 模式生产构建通过。构建写入项目外隔离目录。
- 云模型保持关闭，普通闲聊显示生成能力状态。使用既有 LangGraph、六库 RAG、Anima Brain 和权限链路，正式容器、数据库和向量未作改动。

## 待实机确认

手机原生软键盘和中文输入法候选栏仍待 iOS 或 Android 真机复验。本次验证的是 Chromium 的可视视口缩小。刷新保留当前会话的续问能力，刷新前的聊天正文仍按上一轮策略不重新展示。
