# P1 测试报告

日期 2026-11-23。账号、姓名、文本、活动与测试图片均为虚构内容。

| 验收项 | 实测结果 |
| --- | --- |
| Docker Compose | WSL2 Ubuntu 的 `docker compose up -d --build --wait` 成功，API、MySQL、Redis 均报告 healthy。 |
| FastAPI | `/api/v1/health/live`、`/api/v1/health/ready` 和 `/openapi.json` 可访问。 |
| MySQL | 容器实际版本 8.4.13，就绪接口识别为 `mysql`。 |
| Alembic | `alembic current` 为 `20261123_01 (head)`。`alembic check` 未发现待迁移差异。 |
| Redis | 实际版本 7.4.12，`redis-cli ping` 返回 `PONG`。验证退出后重放旧会话 Cookie 返回 401。 |
| 认证与隔离 | 两组家庭和老人账号完成注册、登录、档案访问、单次邀请码使用及撤销。跨家庭档案、工作区、提醒和照片内容访问返回 404。老人创建家属提醒返回 403。 |
| 老人档案、提醒、事件、预警 | 验证档案增查改删、提醒 CRUD、当日完成状态、活动趋势累计、风险预警产生及人工确认。 |
| 照片和记忆 | 拒绝内容与声明格式不一致的图片。测试照片未展示及跨家庭访问均受限，确认并设为首页后老人可读。记忆待核验不可见、核验可见、撤销立即移除照片关联并支持删除。 |
| 自动化测试 | 同一套 3 组后端测试通过本机 SQLite／fakeredis 和真实 HTTP／MySQL／Redis。前端 17 项 Vitest 通过，TypeScript、ESLint、P1 生产构建及后端 Ruff 通过。 |
| 浏览器联调 | 在 4312 端口用 Vue 页面完成注册登录、新建档案、创建并完成提醒、刷新验证持久化、登记并确认事件。Dashboard 显示真实写入的 27 分钟活动、1 项已完成提醒和 0 项待确认预警，另有 AI 演示标签。退出后受保护页面跳转登录。 |

## 复查命令

```powershell
docker compose ps
docker compose exec -T api alembic current
docker compose exec -T api alembic check
docker compose exec -T redis redis-cli ping
cd backend
uv venv .venv --python 3.13
uv pip install --python .venv/Scripts/python.exe -r requirements-dev.txt
.venv/Scripts/ruff.exe check .
.venv/Scripts/python.exe -m pytest -q
$env:QIHU_TEST_URL='http://127.0.0.1:4312'
.venv/Scripts/python.exe -m pytest -q
Remove-Item Env:QIHU_TEST_URL
cd ../frontend
npm run typecheck
npm run lint
npm run build:api
npm run test
```

HTTP 验收指向已启动的 P1 本机测试实例，会创建虚构账号及测试记录。截图保存在 `docs/screenshots/p1-dashboard-api.jpg`。

## 已处理及保留事项

- Docker Hub 连接超时，通过官方镜像的公共 ECR 分发路径拉取后验证成功。
- WSL 空闲后曾停止后台 API。采用前台 Compose 会话重新启动，保留 MySQL／Redis 数据卷与服务端口。
- Windows 测试解释器缺少时区库，已将 `tzdata` 纳入依赖。SQLite 测试使用内存连接，避开 Windows 临时目录权限问题。
- Starlette 的 TestClient 对 `httpx` 后端发出弃用提示，测试仍通过。后续可将测试客户端迁移到其推荐后端。
- 测试覆盖本机业务及权限，范围不包含生产备份清除、外部邮件投递、实体设备或任何真实 AI 推理。
