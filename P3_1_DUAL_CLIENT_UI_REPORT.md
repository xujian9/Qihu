# P3.1 老人与家属双端前端

- 老人端保留 `/elder/chat`、AI 标识、家庭相册、提醒和联系家人。真实 API 模式主入口显示“和 AI 聊天”，使用现有大字和组件。当前轮的记忆提取和发送给文字模型分别选择，默认关闭。个人记忆来源、确认时间和专业来源分开显示。
- “认知辅助”增加“我的记忆”，老人可亲自确认、拒绝、更正、删除、停止使用、向指定已绑定家属分享和撤销。需要删除或停止使用时有确认。成功或失败有可读反馈。
- 家属端保留 `/family/memories`。自然语言输入在 API 模式直接进入实际候选服务，已核实的列表与检索结果仅限老人分享的条目。具备查看本人的候选、编辑与撤回流程。页面重新获得焦点时刷新分享列表并清空搜索详情。
- 相关文件为 `frontend/src/views/companion/Companion.vue`、`ElderMemory.vue`、`frontend/src/views/memory/Memory.vue`、`FamilyMemoryChat.vue`、`frontend/src/api/personalMemory.ts`、`api/index.ts`、`types/index.ts`、`styles/elder.css`。现有离线 Mock 模式继续标明演示。

## 实际浏览器测试

Playwright 驱动本机 Chrome，Vite 的 API 模式通过 HTTP 连接隔离 FastAPI、MySQL、Redis 和真实 Anima SQLite。1440 像素执行家属候选提交及老人文字弹窗，390 像素执行老人候选→确认→分享→撤销→回忆，以及家属布局。两端核对针对条目的共享权限。等待响应式布局稳定后检查页面滚动宽度，无横向溢出，浏览器未捕获异常为零。手机通过 Chrome 窗口模拟，实体移动设备未测。TypeScript、ESLint、Vitest 17 项和 API 模式生产构建通过。
