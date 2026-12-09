# 栖护 · 居家智能照护

认知障碍老人居家陪伴与家庭照护系统。P1 真实业务联调与 P0 本机演示可以独立启动。

## P1 后端联调

启动、配置和验收见 [P1 实现报告](P1_IMPLEMENTATION_REPORT.md)。本机接口文档在 [Swagger UI](http://127.0.0.1:8000/docs)，前端真实业务入口通过 `npm run dev:api -- --host 127.0.0.1 --port 4312` 启动。以下是 P0 演示方式。

## 启动

在项目根目录运行。需要 Node.js 20.19+ 或 22.12+ 与 npm。

```bash
cd frontend
npm install
npm run dev
```

打开终端显示的地址。默认进入家属照护总览。右上角可以进入老人端预览或通过账户菜单切换身份。演示登录页面可以直接选家属、老人或管理员，无需账号密码。

```bash
npm run typecheck
npm run lint
npm run test
npm run build
npm run preview
```

静态部署时，将前端路径回退到 `index.html`，把 `/api/v1` 转发给后端服务。环境变量见 [frontend/.env.example](frontend/.env.example)。

## 页面

| 入口 | 页面与主要操作 |
| --- | --- |
| 家属工作台 | 总览 `/family/dashboard`、老人档案 `/family/elders/lin`、生活提醒 `/family/reminders`、多模态感知 `/family/sensors`、AI 照护 `/family/agents`、智能预警 `/family/alerts` |
| 老人陪伴 | `/elder/chat`，模拟语音问答、文字聊天、字幕朗读、日程确认、家庭记忆、联系家人 |
| AI 与数据 | RAG `/knowledge`、长期记忆 `/family/memories`、模型训练 `/admin/models`、Agent 实验 `/admin/experiments`、方言识别中心 `/family/dialect`。管理员可以上传演示文档和配置训练任务 |
| 亲情声音 | `/family/voice-consents`，试听普通 AI 声音、管理真实录音与授权申请、查看陪伴记录 |
| 系统 | 登录 `/login`、隐私与设置 `/settings/privacy`、管理员账号管理 `/admin/users` 与操作日志 `/admin/logs` |

## 建议演示顺序

1. 家属添加一条提醒，在长期记忆页核实「女儿来访」。
2. 切换老人端，问「我女儿叫什么名字？」或「女儿什么时候回来？」，在今日安排中确认提醒。
3. 切回家属端，在多模态感知页注入一次模拟事件并在预警中心填入人工确认结果。
4. 在亲属声音页撤销一条模拟授权。进入管理员身份，使用专业知识库检索「照护沟通」，保存一份 QLoRA 训练配置。
5. 在长期记忆打开「和 AI 说家里的事」，提交一条日常习惯并核对候选。确认后可在老人端的认知辅助查看。

## 演示数据与后端接入

- 本机演示使用浏览器存储。同一浏览器和站点地址下，各身份共享样例数据。重置演示可使用独立站点地址，或一并清除本机演示的 `qihu-p0-workspace-v1` 与 `qihu-p0-workspace-v2`。v1 家庭资料仍留在原缓存，当前专业库只读取专业来源。
- 模拟语音输入通过选择示例句子触发。普通朗读使用浏览器提供的本地中文语音。设备没有中文音色时，页面保留字幕并提示。
- 方言识别中心可回放预置文本与释义，并保存默认方言和朗读音色。可选的本机录音仅供回听，实际录音依赖浏览器麦克风权限。
- 声音申请初始为待授权。P0 支持授权撤销以及经许可的真实录音播放。模型训练、传感器监测和 Agent 评测页面显示演示状态。
- `VITE_API_MODE=mock` 为默认模式。`VITE_API_MODE=real` 通过 Axios 请求已配置的 `VITE_API_BASE_URL`。该模式需要 P1 服务，接口失败时显示错误。
- 后端契约草案见 [docs/p0-api.yaml](docs/p0-api.yaml)，组件和设计规范见 [docs/p0-design.md](docs/p0-design.md)，验收记录见 [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md)。

老人端茶桌实景摄影由 Leon Hu 拍摄。 [Unsplash 原图及授权](https://unsplash.com/photos/two-cups-of-tea-on-a-wooden-table-outdoors-f6JIuEcOh7g)

