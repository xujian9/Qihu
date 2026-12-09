# 栖护 P0 前端架构与设计规范

## 页面与组件

- `layouts/WorkspaceLayout.vue` 负责桌面侧栏、移动抽屉、页面搜索、主题切换、账号入口和页面加载边界。
- `views/dashboard` 组织居家状态、提醒、预警、陪伴、趋势和快捷操作。卡片读取同一份工作区状态。
- `views/companion` 使用独立的大字界面。首页有语音和文字入口，以及安排、家人、记忆三个功能入口。
- `views/elders`、`sensors`、`agents`、`knowledge`、`memory`、`training`、`voices`、`alerts` 为按领域划分的路由页面。研究页面的写操作要求管理员身份。
- `components/common` 提供页面标题、面板、状态标签、弹窗、空态、提醒表单、筛选和分页。`components/charts` 封装可响应主题的 ECharts 趋势图。`components/ai` 渲染可选节点工作流。
- `stores` 管理 Pinia 登录会话、共享数据、异步状态和主题；`composables` 处理列表和本地语音。
- `api/index.ts` 负责 Axios 与 Mock 切换。`mocks` 提供确定性的样例数据和命令处理。`types/index.ts` 定义跨页面数据与命令。

## 设计 Token

| 项目 | 规则 |
| --- | --- |
| 工作台配色 | 墨蓝文字 `#182747`、靛蓝重点色 `#4d5bb9`、冷雾蓝背景 `#e9eef7`、浅蓝灰面板 `#edf2fa` |
| 状态 | 正常用柔和绿，提醒用琥珀，优先风险用红，信息用冷蓝。状态同时以文本标记 |
| 字体 | HarmonyOS Sans SC、苹方、微软雅黑或系统可用中文无衬线字体 |
| 布局 | 以 8px 为基础间距。工作台面板使用约 19px 圆角、细描边和双向柔光阴影。紧凑控件使用约 10px 圆角，输入框与分段切换采用内凹阴影 |
| 工作台主题 | 默认浅色，支持持久化深色主题。ECharts 轴线、系列、提示随主题更新 |
| 老人端 | 使用浅色背景和高对比文字，保留大字语音入口和宽触控区域 |
| 动效 | 页面与控件使用短过渡。数字、进度和年度使用面板响应系统减少动态效果设置 |

全局变量定义在 `frontend/src/styles/tokens.css`。Element Plus 仅承担弹窗、消息和加载骨架等基础职责，页面与可用状态由产品样式控制。
