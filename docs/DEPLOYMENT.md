# 本地部署

## 环境

Windows PowerShell 7、Python 3.13、Node.js 20.19+ 或 22.12+、npm、Docker Compose。Windows 隔离启动器调用 WSL Ubuntu 内的 Docker；普通 Compose 路径可用其他兼容 Docker 环境。

```powershell
py -3.13 -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r backend/requirements-rag.txt -r backend/requirements-dev.txt
npm --prefix frontend ci
```

RAG 原始资料、已发布的 Chroma 索引、嵌入模型、本地对话和语音视觉权重，以及用户数据库均独立于 Git。专业检索前，按[语料清单](../data/rag/source_manifest.csv)及[数据约定](../data/rag/README.md)准备合法版本，将授权的发布索引放到 `data/rag/indexes`、处理后证据放到 `data/rag/processed`。空目录不能提供六库服务。

## 常规 API 与前端

1. 从 [配置模板](../.env.example)复制本地 `.env`。填入随机且独立的 MySQL 用户密码、MySQL root 密码和 JWT 密钥。模板里的示例值仅供理解字段。
2. 在仓库根目录执行以下命令。Compose 将 MySQL、Redis 保持在内部网络。API 容器启动时执行 Alembic 迁移，并从独立卷读取个人记忆。运行中的实例应先确认 Compose 项目名与环境配置的归属。
3. 启动前端的 API 模式，在 `http://127.0.0.1:4312/login` 使用本地账号。普通 Compose 配置默认走规则与证据路径，GPU 及 Windows 语音需独立配置。

```powershell
docker compose up -d --build --wait
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
npm --prefix frontend run dev:api -- --host 127.0.0.1 --port 4312
```

停止前端开发服务器后执行 `docker compose stop`。前端生产构建执行 `npm --prefix frontend run build:api`。将 `frontend/dist` 交给静态服务器时配置 SPA 回退，并代理 `/api/v1`（包括 WebSocket）。公网部署前还需独立的 TLS、Cookie、安全和备份验收。

## Windows 隔离站和本机模型

```powershell
pwsh -NoProfile -File scripts/local-test/launcher.ps1 -Action start
Invoke-RestMethod http://127.0.0.1:4324/api/v1/health/ready
```

隔离站使用自己的 MySQL 13324、Redis 16324、FastAPI 8024 和 Vue 4324。运行时资料位于 `%LOCALAPPDATA%/Qihu/LocalTest`，启动器单独生成数据库密码和 JWT 密钥；所用 RAG 索引从本地授权目录复制到隔离区。确认 API 就绪后进入老人端 `/elder/companion` 或家属端 `/family/dashboard`。模型服务日志也保存在运行时目录。

停止隔离站使用 `pwsh -NoProfile -File scripts/local-test/launcher.ps1 -Action stop`。

Qwen3-4B 聊天需当前工作区中通过验收的 `scripts/local-test/start-chat4b.ps1`、`chat4b_supervisor.py` 与 Job Object 辅助脚本，这组后期源码仍待按功能单独入库。取得合法的 Windows llama.cpp 二进制以及官方 Qwen3-4B 基座 `1cfa9a7208912126459214e8b04321603b3df60c`，由该基座导出未合并的 Q4_K_M GGUF。在独立目录计算并记录 `Get-FileHash -Algorithm SHA256`。模型准备步骤与复现实测见工作区 `docs/P5_3_STAGE3_WINDOWS_4B_ACCEPTANCE.md`。

- 在运行时目录创建 `chat-4b.json`。字段为 `model`、`revision`、`kind`、`quantization`、`sha256`、`server`、`gguf`、可选 `device`。依次使用 `Qwen/Qwen3-4B`、上述固定修订、`unmerged-base`、`Q4_K_M`、经过核验的小写哈希、Windows 模型服务可执行文件和 GGUF 的绝对路径。
- `device` 根据本机 `llama-server.exe --list-devices` 获取。省略该字段以 CPU 启动。当前已验证的 Arc 130T 运行方式使用 Vulkan。
- 启动脚本验证模型 SHA-256、预留 6 GiB 可用物理内存、监听本机 8075，并为服务生成临时密钥。监督进程会处理原生子进程退出；更换 Vulkan/CPU 由管理员调整配置后重启。
- 正式 LoRA 合并 GGUF 是独立影子候选，需要独立配置和工作区对应影子进程脚本。它不替换聊天基座。禁止把两种模型文件共用同一配置。
- 普通话 Vosk、粤语 SenseVoice INT8、SmolVLM 与 Windows 朗读分别按 [隔离服务入口](../scripts/local-test/serve.py) 所检测的本地文件配置。缺少权重时，界面保留可用的输入方式和降级提示。

## 可选百炼 Qwen-Plus

隔离启动器的 `-CloudText` 选择 Qwen-Plus；使用基座本地优先时，`-AllowCloudChoice` 只开放明确选择的云端通道。两者都需要从安全的本机配置注入 `DASHSCOPE_API_KEY`，并满足隔离账号白名单。部署前确认账户费用和授权。百炼预算与本地资源限制分别配置；本地异常不会自动改发到云端。

## 数据备份、SHA-256 校验与隔离恢复

使用仓库内置的 [backup_restore.py](../scripts/ops/backup_restore.py) 执行 MySQL 逻辑备份与 Anima Brain 个人记忆 SQLite 在线备份（WAL 安全），并通过独立临时库验证恢复一致性，**绝不覆盖正式业务库**：

```powershell
# 1. 备份 MySQL（示例为隔离站端口 13324）与个人记忆库，并生成 SHA-256 清单
backend\.venv\Scripts\python.exe scripts\ops\backup_restore.py backup-mysql `
  --host 127.0.0.1 --port 13324 --user root --password <MYSQL_ROOT_PWD> `
  --database qihu_local_test --memory-dir "$env:LOCALAPPDATA\Qihu\LocalTest\personal-memory" `
  --out "D:\Backups\qihu-20261215"

# 2. 校验备份包所有文件 SHA-256 完整性
backend\.venv\Scripts\python.exe scripts\ops\backup_restore.py verify --backup-dir "D:\Backups\qihu-20261215"

# 3. 隔离恢复至临时验证库并逐表核对行数（验证通过后自动清理临时库）
backend\.venv\Scripts\python.exe scripts\ops\backup_restore.py restore-mysql `
  --backup-dir "D:\Backups\qihu-20261215" --host 127.0.0.1 --port 13324 `
  --user root --password <MYSQL_ROOT_PWD> --target-database qihu_restore_verify --drop-after-verify
```

整机重启后恢复流程与实体音视频外设验收步骤见 [人工硬件与整机重启验收清单](MANUAL_HARDWARE_ACCEPTANCE.md)。
