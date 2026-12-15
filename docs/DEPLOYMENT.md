# 栖护（Qihu）本地部署与运行说明

## 1. 本地全栈启动（Windows）

```powershell
# 启动隔离测试环境（MySQL 13324 + Redis 16324 + FastAPI 8024 + Qwen3-4B 8075 + SmolVLM 8073 + Vue 4324）
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\local-test\launcher.ps1 -Action start

# 查看本地测试账号
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\local-test\show-demo-login.ps1

# 停止全部服务
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\local-test\launcher.ps1 -Action stop
```

访问地址：`http://127.0.0.1:4324`

## 2. 可选本地 Breeze-TTS 2 语音服务

若需启用本地亲情音色合成（`http://127.0.0.1:8080`），启动 Breeze-TTS 2 Vulkan 服务并加载 `breeze-tts-2-q4_k.gguf`；未启动时系统自动回退 Windows SAPI 朗读。

## 3. 工程验收命令

```powershell
# 后端全量测试与代码检查
backend\.venv\Scripts\pytest.exe backend\tests -q
backend\.venv\Scripts\ruff.exe check backend\app backend\tests

# 前端类型检查、Lint、单测与生产构建
Set-Location frontend
npm run typecheck
npm run lint
npm run test
npm run build
```

## 4. 数据备份与隔离恢复

```powershell
backend\.venv\Scripts\python.exe scripts\ops\backup_restore.py --help
```
