# 测试与验收

## 自动化

从项目根目录准备[环境及依赖](DEPLOYMENT.md)后运行。

```powershell
$testFolder = Join-Path $env:TEMP ('qihu-pytest-' + [guid]::NewGuid())
backend/.venv/Scripts/python.exe -m pytest -q backend --basetemp $testFolder
backend/.venv/Scripts/ruff.exe check backend
npm --prefix frontend run test
npm --prefix frontend run typecheck
npm --prefix frontend run lint
npm --prefix frontend run build:api
git diff --check
```

使用独立的 pytest 临时目录，以免 Windows 临时目录遗留的 ACL 或旧测试进程影响夹具。默认测试包含 SQLite / FakeRedis 与测试替身；依赖已发布 RAG 和隔离服务的测试会按条件跳过。只有准备好授权的发布索引后，才对照各测试的环境条件启用额外 RAG 用例。使用隔离库测试实际 MySQL / Redis，禁止将现有生产库作为测试目标。

## 当前工作区结果

2026-12-15 的 P5.6 最终后端回归为 262 通过、18 跳过。前端 51 项通过，ESLint、TypeScript、API 生产构建通过。生产构建的 RTC/渲染 chunk 仍有大小告警。P5.6 改动通过 Ruff，完整后端扫描在既有本地 `backend/tests/test_p52_safety_routing.py:1` 发现导入排序问题。

[长对话验收](QIHU_P5_6_LONG_DIALOGUE_ACCEPTANCE.md)记录真实 Chrome 双端、34 轮原始推理指标、实际音频播放、显式取消和故障注入结果。规则、安全及授权回复分开记录。真实音频的固定样本、浏览器替身和实体设备是不同验证类别。

## 复验实际模型

隔离站就绪后为测试脚本提供新的项目外输出目录。当前长对话脚本依赖现有 Playwright 与本机 Chrome，资源与模型均就绪时运行。

```powershell
$longOutput = Join-Path $env:TEMP ('qihu-long-' + [guid]::NewGuid())
$queueOutput = Join-Path $env:TEMP ('qihu-queue-' + [guid]::NewGuid())
python -X utf8 scripts/local-test/qihu_p56_acceptance.py $longOutput
python -X utf8 scripts/local-test/qihu_p56_queue_acceptance.py $queueOutput
```

仅在独占隔离站时追加 `--fault`；该选项会故意结束经过归属核验的本机模型子进程。调查故障时记录真实的来源、延迟和退出状态。独立盲评及冻结集的原始答案由保管流程单独保存。测试脚本及相关后期源码目前有工作区改动，文档提交不包含这些改动。设备验收见[麦克风清单](../P6_2_REAL_MIC_ACCEPTANCE_CHECKLIST.md)。
