# P1 实现报告

验收日期 2026-11-23。P1 在现有 Vue 项目中增加了 FastAPI 业务后端、MySQL 持久化、Redis 会话以及专业 RAG 数据目录。业务模式与 P0 演示模式可独立启动。

## 交付范围

- 从注册到创建老人档案、邀请所属家人或老人、记录提醒与照护事件、确认预警的闭环。
- 独立的家庭相册和个人记忆候选、核验事实、撤销及删除。照片内容调用服务端鉴权，验证文件大小、MIME 与解码，删除时同步移除关联。
- 设备配置、授权申请及撤销、用户操作审计、统一错误、CORS、分页筛选、健康检查和 OpenAPI。
- Vue 保留原有页面与导航。P1 的档案、提醒、预警、照护记录、活动统计、家庭照片、记忆与语音授权使用后端业务数据。专业 RAG 样例、Agent 回放、方言样例、模型训练和评测仍带演示标识。陪伴的人类输入可保存，页面的陪伴回复为本机演示。
- `data/rag` 的原始分类和产物目录已创建。本次仅添加占位文件、空白来源登记表和说明，目录中用户放入的原始材料保持原样。

## 文件

| 位置 | 内容 |
| --- | --- |
| `backend/app/main.py`、`core/`、`dependencies/`、`repositories/` | 应用工厂、配置、依赖、JWT／Redis、日志与访问控制。 |
| `backend/app/models/entities.py`、`schemas/contracts.py` | 18 张业务表与 Pydantic 契约。 |
| `backend/app/api/`、`services/` | 认证、照护、家庭、文件、记忆、设备、声音、时间与工作区投影。 |
| `backend/app/admin.py`、`agents/contracts.py` | 显式创建研究管理员，以及阶段化 AI 接口。 |
| `backend/migrations/`、`alembic.ini`、`tests/test_p1.py` | 初始迁移、迁移环境、可运行在本机及实际 HTTP 的测试。 |
| `backend/requirements*.txt`、`pyproject.toml`、`Dockerfile`、`.dockerignore`、根目录 `compose.yaml` 和 `.env.example` | 依赖、校验与本地服务环境。 |
| `frontend/src/api/{index,transport,care,familyAlbum}.ts`、`types/index.ts` | Axios 客户端、业务与文件适配、独立演示数据。 |
| `frontend/src/App.vue`、`stores/session.ts`、`router/index.ts`、`layouts/WorkspaceLayout.vue`、`components/common/ElderSetup.vue` | 登录恢复、退出、老人档案创建或绑定及切换。 |
| `frontend/src/views/` | 登录、Dashboard、老人档案、老人端、相册、感知、方言、预警、Agent 状态和知识库接入调整。 |
| `frontend/package.json`、`vite.config.ts` | P1 模式命令及 `/api/v1` 同源代理。 |
| `data/rag/`、`.gitignore` | 空目录结构、来源模板和数据忽略策略。 |

## 启动

首次启动根据 `.env.example` 配置根目录 `.env`。填写 `MYSQL_PASSWORD`、`MYSQL_ROOT_PASSWORD` 和 `JWT_SECRET` 为不同的随机值。当前工作区已有本地生成的随机配置，Git 忽略该文件。

```powershell
docker compose up -d --build --wait
cd frontend
npm install
npm run dev:api -- --host 127.0.0.1 --port 4312
```

本机 Docker 安装在 WSL Ubuntu 中。直接从 Windows 启动时，保留下面这个前台终端，并在另一个终端启动 Vue。本机曾在 WSL 空闲时停止后台容器，持续挂接的 Compose 会话可保持本地 API 可用。Docker Hub 超时时，`.env` 的 `MYSQL_IMAGE`、`REDIS_IMAGE`、`PYTHON_BASE_IMAGE` 可配置到 `public.ecr.aws/docker/library/` 上的同名镜像及标签，本次使用该配置。

```powershell
wsl -d Ubuntu -u root --cd /mnt/d/Projects/Apps/zhihuiyanglao -- docker compose up --build
```

前端登录页可自行注册虚构家属账号。老人端使用家属从档案联系人生成的一次性邀请。研究管理员由 `docker compose exec api python -m app.admin <用户名>` 交互式创建。P0 可继续用 `npm run dev` 打开，真实接口构建使用 `npm run build:api`。

## 范围与后续工作

- 真实 ASR、专业 RAG、Anima Brain、LangGraph、模型训练、TTS 服务和授权亲属合成均为后续阶段。本机语音播放使用浏览器能力。
- P1 实现声音授权申请、撤销与删除。声音本人在线确认、音频存储和合成运行未接入。物理采集与邮件通知仍待接入。
- 老人档案删除、权限撤销和部分设备／对话管理可通过 REST 操作，当前 Vue 沿用 P0 对应页面范围。研究管理员的建设接口以命令行和演示工作台为主。
- 本地开发使用 HTTP 与环回端口绑定。生产部署时需配置 HTTPS、Secure Cookie、备份保留与销毁、存储保护。

接口、表结构和结果分别见 `P1_API_DOCUMENTATION.md`、`P1_DATABASE_DESIGN.md`、`P1_TEST_REPORT.md`。
