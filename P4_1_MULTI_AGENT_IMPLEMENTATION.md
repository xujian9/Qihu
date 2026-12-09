# P4.1 多智能体实现

2026-11-26 · 隔离开发环境

| 文件 | 修改 |
| --- | --- |
| `backend/requirements.txt` | 固定 LangGraph 1.2.24，沿用现有 Docker 依赖安装入口 |
| `backend/app/agents/care_graph.py` | 四个 Agent、条件路由、安全预检和输出检查、P2 查询超时与降级、隐私裁剪的运行记录 |
| `backend/app/api/companion.py` | 原文字接口挂接 StateGraph，复用会话访问检查、记忆确认流程、证据组装及统一 Provider |
| `backend/app/services/companion_routing.py` | 沿用原意图和追问规则，补齐居家安全、认知评估、营养支持及饮水等专业照护表述 |
| `frontend/src/api/personalMemory.ts` | 增加可选 Agent 步骤与模型执行状态的类型 |
| `frontend/src/views/memory/FamilyMemoryChat.vue` | 在现有问答框展示任务标签和模型状态，沿用来源组件 |
| `backend/tests/test_p41_graph.py` | 增加真实检索、跨 Agent、隐私权限、调用失败和规则拦截测试 |

## 接口和前端行为

- 仍使用原有会话创建、文字请求和证据读取路径。回复增加 `model_status`，取值为 `not_executed`、`executed` 或 `failed`。家属响应还可包含 `agent_trace`，步骤字段为 `agent`、`tool`、`status`、`elapsed_ms`、`evidence_count`。
- 家属端问答展示执行过的 Agent 和专业来源。老人端继续使用现有的大按钮、文字对话、来源展现及联系家人入口。
- 云模型关闭时，普通交流明确显示模型未使用。专业和记忆问题可通过现有工具返回可核对的来源。证据不足、索引故障或单项工具超时各有提示。
- 通过现有 Provider 接入可配置模型。独立的角色授权和当前轮授权在调用前检查。带证据时，现有 Provider 只返回证据 ID，由后端生成定位并展示原文。普通对话可走自然语言生成。本阶段只验证关闭模型和测试替身路径。

## 测试环境

Chrome 冒烟使用 `127.0.0.1:4315` 和 `127.0.0.1:8015` 的临时实例。独立 SQLite 文件执行 Alembic 到 head，缓存用 fakeredis。Anima Brain 使用新的临时目录。P2 API 测试使用从正式索引及处理目录复制的隔离副本，运行时无需重算向量。原 `compose.yaml` 的 API 启动命令会执行迁移并挂载项目索引，本轮只检查其配置。

使用 `backend/requirements.txt` 安装依赖后，在 `backend` 目录执行下列命令。将 `QIHU_RAG_DIR` 指到含 `indexes` 和 `processed` 的测试副本，清空 `COMPANION_LLM_BASE_URL`、`COMPANION_LLM_MODEL` 和 `COMPANION_LLM_API_KEY`，确保 `QIHU_TEST_URL` 未设置。下列命令为 PowerShell，使用唯一临时目录避开本机 pytest 默认目录的权限冲突。

```powershell
$env:QIHU_RAG_TEST='1'; $env:QIHU_CARE_RAG_TEST='1'; $env:QIHU_COMM_RAG_TEST='1'
$env:QIHU_SAFETY_RAG_TEST='1'; $env:QIHU_NUTRITION_RAG_TEST='1'
$env:QIHU_CAREGIVER_SUPPORT_RAG_TEST='1'; $env:QIHU_P27_RAG_TEST='1'
$p41Pytest = Join-Path $env:TEMP ('p41-pytest-' + [Guid]::NewGuid().ToString('N'))
.venv/Scripts/python.exe -m pytest -q -s --basetemp $p41Pytest
```

前端在 `frontend` 目录执行 `npm run typecheck`、`npm run lint`、`npm test` 和 `npm run build:api`。API 模式使用原 Vite 配置，浏览器联调用 `VITE_API_BASE_URL` 指向当前隔离 FastAPI 实例。
