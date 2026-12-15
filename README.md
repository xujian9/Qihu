# 栖护

**面向认知障碍老人的多模态感知与多智能体协同照护系统**

栖护面向认知障碍老人的居家陪伴与家庭照护。老人可用文字或语音交流、查看今日安排并管理自己的长期记忆。家属可以在获授权的范围内协作照护。系统用于陪伴和信息辅助，不提供医学诊断或紧急救援服务。

## 能力概览

- Vue 3 双端页面连接 FastAPI，提供陪伴、相册、专业问答、个人记忆、照护计划和提醒。
- LangGraph 按照安全、授权记忆、专业知识和陪伴任务编排。六库 RAG 保留原始来源并在服务端检查引用。
- 本机隔离站已验证 Qwen3-4B 基座真实对话。LoRA 意图模型提供影子候选。百炼 Qwen-Plus 需要显式配置，默认不参与本机聊天。
- 普通话 Vosk、粤语 SenseVoice、本机普通语音朗读与 SmolVLM 图片问答各有实测证据。粤语紧急求助、动态视频、亲属音色和实体设备的验收边界见功能清单。

[功能与验收状态](docs/FEATURE_STATUS.md) · [架构](docs/ARCHITECTURE.md) · [部署](docs/DEPLOYMENT.md) · [测试](docs/TESTING.md) · [安全](docs/SECURITY.md)

## 工程目录

| 路径 | 职责 |
| --- | --- |
| `frontend/` | Vue 3、TypeScript、Vite、Element Plus，含双端界面和显式演示模式 |
| `backend/` | FastAPI、SQLAlchemy、Alembic、LangGraph、服务与测试 |
| `data/rag/` | 专业语料来源清单与目录约定；本地语料及索引单独准备 |
| `scripts/local-test/` | Windows 隔离站、模型及测试运行脚本 |
| `training/` | 受版本管理的实验代码与清单；权重及冻结测试资产单独管理 |
| `docs/` | 部署、验收与发布说明 |
| `compose.yaml` | 常规 API、MySQL、Redis 容器配置 |

## 本地运行

需要 Windows PowerShell 7、Python 3.13、Node.js 20.19+ 或 22.12+ 与 npm。容器和隔离站另需 Docker Compose；Windows 原生模型隔离站使用 WSL Ubuntu 内的 Docker。先按[部署文档](docs/DEPLOYMENT.md)安装依赖、准备本地配置，再启动。

| 模式 | 老人端 | 家属端 |
| --- | --- | --- |
| Windows 隔离站 | [/elder/companion](http://127.0.0.1:4324/elder/companion) | [/family/dashboard](http://127.0.0.1:4324/family/dashboard) |
| 常规 Compose + API 前端 | [/elder/companion](http://127.0.0.1:4312/elder/companion) | [/family/dashboard](http://127.0.0.1:4312/family/dashboard) |

`npm run dev` 为前端演示。真实联调使用 `npm run dev:api` 或 Windows 隔离启动器。标准 Git 检出无法提供私人相册、发布索引及本地模型权重。补齐资源的步骤和当前待提交代码范围见[部署](docs/DEPLOYMENT.md)与[功能状态](docs/FEATURE_STATUS.md)。

## 测试与后续工作

后端运行 pytest 和 Ruff，前端运行 Vitest、ESLint、TypeScript 及 `build:api`。真实模型、规则处理与测试替身分别记账。下一步优先完成干净检出复现与发布资产授权核验、实体麦克风和粤语安全专项、长时间本机运行测试。

第三方来源与许可证见[第三方声明](P7_THIRD_PARTY_NOTICES.md)及[前端许可证](frontend/public/licenses/)。照片示例使用 Leon Hu 的茶桌摄影。[原图及授权说明](https://unsplash.com/photos/two-cups-of-tea-on-a-wooden-table-outdoors-f6JIuEcOh7g)
